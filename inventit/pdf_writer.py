"""Zero-dependency pure-Python PDF 1.4 generator for Invention Handoff Briefs.

Produces multi-page US Letter PDFs with accurate Helvetica WinAnsi text wrapping,
section dividers, shaded cards, tables, embedded baseline JPEG sketch diagrams
(/DCTDecode), clickable /URI link annotations, and Page X of Y footers.
"""

from __future__ import annotations

import base64
import re
import struct
import zlib
from typing import Any

PAGE_W = 612.0  # US Letter width in pt
PAGE_H = 792.0  # US Letter height in pt
MARGIN_L = 42.0
MARGIN_R = 42.0
MARGIN_T = 46.0
MARGIN_B = 48.0
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R

# Approximate Helvetica (Regular / Bold) character width ratios (per 1000 em) for WinAnsi
_NARROW_CHARS = set(" iIljtfr.,;:'|!1()[]{}")
_MEDIUM_NARROW_CHARS = set(" abcdeghknopqsuvxyz023456789-_/\\?*+$%\"<>=")
_WIDE_CHARS = set("mwMWABCDEFGHKNOQRUVWXYZ@#&")

_UNICODE_REPLACEMENTS = {
    "\u2192": "->",
    "\u2190": "<-",
    "\u2194": "<->",
    "\u2265": ">=",
    "\u2264": "<=",
    "\u2248": "~",
    "\u00d7": "x",
    "\u00f7": "/",
    "\u2713": "[x]",
    "\u2714": "[x]",
    "\u2715": "x",
    "\u2022": "*",
    "\u25cf": "*",
    "\u2014": "--",
    "\u2013": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2026": "...",
    "\u00a0": " ",
}


def sanitize_pdf_text(text: Any) -> str:
    """Normalize text cleanly into WinAnsi (cp1252) without raw emoji artifacts."""
    if text is None:
        return ""
    s = str(text)
    for src, dst in _UNICODE_REPLACEMENTS.items():
        s = s.replace(src, dst)
    # Collapse unusual control characters except newlines/tabs
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)
    # Encode to cp1252 dropping unsupported glyphs cleanly, then decode back
    return s.encode("cp1252", errors="ignore").decode("cp1252")


def _pdf_escape_literal(s: str) -> bytes:
    """Escape a cp1252 string for a PDF literal string (...)."""
    raw = sanitize_pdf_text(s).encode("cp1252", errors="ignore")
    out = bytearray()
    for b in raw:
        if b in (0x28, 0x29, 0x5C):  # '(', ')', '\'
            out.append(0x5C)
            out.append(b)
        elif b < 0x20 or b > 0x7E:
            out.extend(f"\\{b:03o}".encode("ascii"))
        else:
            out.append(b)
    return bytes(out)


def _measure_text_width(text: str, font_size: float, *, bold: bool = False) -> float:
    clean = sanitize_pdf_text(text)
    if not clean:
        return 0.0
    scale = 1.05 if bold else 1.0
    total = 0.0
    for ch in clean:
        if ch in _NARROW_CHARS:
            w = 278.0
        elif ch in _WIDE_CHARS:
            w = 722.0
        elif ch in _MEDIUM_NARROW_CHARS:
            w = 540.0
        elif ch.isupper():
            w = 667.0
        else:
            w = 556.0
        total += w * scale
    return (total / 1000.0) * font_size


def wrap_text(text: str, max_width: float, font_size: float, *, bold: bool = False) -> list[str]:
    """Word-wrap text into lines fitting within max_width pt."""
    clean = sanitize_pdf_text(text)
    if not clean:
        return []
    paragraphs = clean.splitlines()
    lines: list[str] = []
    for para in paragraphs:
        p = para.strip()
        if not p:
            lines.append("")
            continue
        words = p.split()
        cur = ""
        for word in words:
            candidate = f"{cur} {word}".strip() if cur else word
            if _measure_text_width(candidate, font_size, bold=bold) <= max_width:
                cur = candidate
            else:
                if cur:
                    lines.append(cur)
                # Break oversized single tokens (e.g. long URLs)
                if _measure_text_width(word, font_size, bold=bold) > max_width:
                    chunk = ""
                    for ch in word:
                        if _measure_text_width(chunk + ch, font_size, bold=bold) <= max_width:
                            chunk += ch
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    cur = chunk
                else:
                    cur = word
        if cur:
            lines.append(cur)
    return lines


def parse_jpeg_info(raw_bytes: bytes) -> tuple[int, int, int] | None:
    """Return (width, height, num_components) for a baseline/extended JPEG, else None."""
    if len(raw_bytes) < 4 or raw_bytes[0:2] != b"\xff\xd8":
        return None
    i = 2
    n = len(raw_bytes)
    while i + 1 < n:
        if raw_bytes[i] != 0xFF:
            i += 1
            continue
        while i < n and raw_bytes[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = raw_bytes[i]
        i += 1
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if i + 2 > n:
            break
        seg_len = struct.unpack(">H", raw_bytes[i : i + 2])[0]
        if seg_len < 2 or i + seg_len > n:
            break
        if marker in (0xC0, 0xC1, 0xC2):
            if seg_len >= 8:
                height, width, comps = struct.unpack(">HHB", raw_bytes[i + 3 : i + 8])
                if width > 0 and height > 0 and comps in (1, 3):
                    return (width, height, comps)
            return None
        i += seg_len
    return None


def decode_data_url_jpeg(data_url: str) -> tuple[bytes, int, int, int] | None:
    """Decode a data:image/jpeg;base64,... string into raw JPEG bytes + dimensions."""
    if not isinstance(data_url, str) or not data_url.startswith("data:image/jpeg;base64,"):
        return None
    b64 = data_url.split(",", 1)[1].strip()
    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception:
        return None
    info = parse_jpeg_info(raw)
    if not info:
        return None
    w, h, comps = info
    return (raw, w, h, comps)


class PdfCanvasDoc:
    """Imperative multi-page PDF document builder using top-down coordinates."""

    def __init__(self, title: str = "Invention Handoff Brief") -> None:
        self.title = sanitize_pdf_text(title)
        self.pages: list[list[str]] = [[]]
        self.page_annots: list[list[dict[str, Any]]] = [[]]
        self.images: list[dict[str, Any]] = []
        self.y = MARGIN_T

    @property
    def current_page_idx(self) -> int:
        return len(self.pages) - 1

    def _cmd(self, s: str) -> None:
        self.pages[self.current_page_idx].append(s)

    def _pdf_y(self, top_y: float) -> float:
        return PAGE_H - top_y

    def new_page(self) -> None:
        self.pages.append([])
        self.page_annots.append([])
        self.y = MARGIN_T

    def ensure_space(self, needed_h: float) -> None:
        if self.y + needed_h > (PAGE_H - MARGIN_B):
            self.new_page()

    def draw_rect(
        self,
        x: float,
        top_y: float,
        w: float,
        h: float,
        *,
        fill_rgb: tuple[float, float, float] | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        line_width: float = 0.75,
    ) -> None:
        py = self._pdf_y(top_y + h)
        parts = ["q"]
        if fill_rgb is not None:
            parts.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            parts.append(f"{line_width:.2f} w")
            parts.append(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        parts.append(f"{x:.2f} {py:.2f} {w:.2f} {h:.2f} re")
        if fill_rgb is not None and stroke_rgb is not None:
            parts.append("B")
        elif fill_rgb is not None:
            parts.append("f")
        else:
            parts.append("S")
        parts.append("Q")
        self._cmd(" ".join(parts))

    def draw_line(
        self,
        x1: float,
        top_y1: float,
        x2: float,
        top_y2: float,
        *,
        rgb: tuple[float, float, float] = (0.82, 0.80, 0.75),
        line_width: float = 0.8,
    ) -> None:
        py1 = self._pdf_y(top_y1)
        py2 = self._pdf_y(top_y2)
        self._cmd(
            f"q {line_width:.2f} w {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG "
            f"{x1:.2f} {py1:.2f} m {x2:.2f} {py2:.2f} l S Q"
        )

    def draw_text_line(
        self,
        x: float,
        top_baseline_y: float,
        text: str,
        *,
        size: float = 10.0,
        font: str = "F1",
        rgb: tuple[float, float, float] = (0.08, 0.10, 0.09),
        link_url: str | None = None,
    ) -> None:
        clean = sanitize_pdf_text(text)
        if not clean:
            return
        py = self._pdf_y(top_baseline_y)
        lit = _pdf_escape_literal(clean).decode("latin1")
        self._cmd(
            f"BT /{font} {size:.2f} Tf {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg "
            f"1 0 0 1 {x:.2f} {py:.2f} Tm ({lit}) Tj ET"
        )
        if link_url:
            w = _measure_text_width(clean, size, bold=(font == "F2"))
            self.page_annots[self.current_page_idx].append(
                {
                    "rect": (x, py - 2.0, x + max(w, 20.0), py + size + 1.0),
                    "url": link_url,
                }
            )

    def draw_wrapped(
        self,
        x: float,
        text: str,
        *,
        max_width: float,
        size: float = 10.0,
        leading: float = 14.0,
        font: str = "F1",
        rgb: tuple[float, float, float] = (0.12, 0.14, 0.13),
        link_url: str | None = None,
    ) -> None:
        lines = wrap_text(text, max_width, size, bold=(font == "F2"))
        for idx, line in enumerate(lines):
            if not line:
                self.y += leading * 0.55
                continue
            self.ensure_space(leading)
            self.draw_text_line(
                x,
                self.y + size,
                line,
                size=size,
                font=font,
                rgb=rgb,
                link_url=link_url if idx == 0 else None,
            )
            self.y += leading

    def add_section_heading(self, title: str) -> None:
        self.ensure_space(34.0)
        self.y += 6.0
        self.draw_text_line(
            MARGIN_L,
            self.y + 11.0,
            title.upper(),
            size=10.5,
            font="F2",
            rgb=(0.08, 0.10, 0.09),
        )
        self.y += 15.0
        self.draw_line(
            MARGIN_L,
            self.y,
            PAGE_W - MARGIN_R,
            self.y,
            rgb=(0.82, 0.80, 0.75),
            line_width=0.9,
        )
        self.y += 8.0

    def register_jpeg(self, raw_bytes: bytes, w: int, h: int, comps: int) -> str:
        name = f"Im{len(self.images) + 1}"
        self.images.append(
            {
                "name": name,
                "data": raw_bytes,
                "width": w,
                "height": h,
                "color_space": "/DeviceRGB" if comps == 3 else "/DeviceGray",
            }
        )
        return name

    def draw_image(self, image_name: str, x: float, top_y: float, draw_w: float, draw_h: float) -> None:
        py = self._pdf_y(top_y + draw_h)
        self._cmd(f"q {draw_w:.2f} 0 0 {draw_h:.2f} {x:.2f} {py:.2f} cm /{image_name} Do Q")

    def to_bytes(self) -> bytes:
        total_pages = len(self.pages)
        # Stamp footer page numbers onto every page
        for idx in range(total_pages):
            footer_text = f"InventIt Handoff Brief  |  Page {idx + 1} of {total_pages}"
            lit = _pdf_escape_literal(footer_text).decode("latin1")
            fy = 24.0
            self.pages[idx].append(
                f"q 0.5 w 0.86 0.85 0.80 RG {MARGIN_L:.2f} 36.00 m {PAGE_W - MARGIN_R:.2f} 36.00 l S Q"
            )
            self.pages[idx].append(
                f"BT /F1 8.50 Tf 0.45 0.48 0.46 rg 1 0 0 1 {MARGIN_L:.2f} {fy:.2f} Tm ({lit}) Tj ET"
            )

        objects: list[bytes] = []

        def add_obj(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        # 1: Catalog (placeholder updated below), 2: Pages (placeholder), 3-5: Fonts
        catalog_id = add_obj(b"")
        pages_id = add_obj(b"")
        f1_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        f3_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique /Encoding /WinAnsiEncoding >>")

        # Image XObjects
        img_obj_ids: dict[str, int] = {}
        for img in self.images:
            header = (
                f"<< /Type /XObject /Subtype /Image /Width {img['width']} /Height {img['height']} "
                f"/ColorSpace {img['color_space']} /BitsPerComponent 8 /Filter /DCTDecode "
                f"/Length {len(img['data'])} >>\nstream\n"
            ).encode("ascii")
            footer = b"\nendstream"
            img_obj_ids[img["name"]] = add_obj(header + img["data"] + footer)

        xobj_dict = ""
        if img_obj_ids:
            entries = " ".join(f"/{name} {oid} 0 R" for name, oid in img_obj_ids.items())
            xobj_dict = f" /XObject << {entries} >>"

        resources_str = (
            f"<< /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R /F3 {f3_id} 0 R >>{xobj_dict} >>"
        )

        page_ids: list[int] = []
        for idx, cmds in enumerate(self.pages):
            stream_raw = ("\n".join(cmds)).encode("latin1")
            compressed = zlib.compress(stream_raw, level=6)
            content_id = add_obj(
                f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
                + compressed
                + b"\nendstream"
            )

            annot_ids: list[int] = []
            for ann in self.page_annots[idx]:
                x1, y1, x2, y2 = ann["rect"]
                url_escaped = _pdf_escape_literal(ann["url"]).decode("latin1")
                annot_id = add_obj(
                    (
                        f"<< /Type /Annot /Subtype /Link /Rect [{x1:.2f} {y1:.2f} {x2:.2f} {y2:.2f}] "
                        f"/Border [0 0 0] /A << /Type /Action /S /URI /URI ({url_escaped}) >> >>"
                    ).encode("latin1")
                )
                annot_ids.append(annot_id)

            annots_str = f" /Annots [{' '.join(f'{aid} 0 R' for aid in annot_ids)}]" if annot_ids else ""
            page_id = add_obj(
                (
                    f"<< /Type /Page /Parent {pages_id} 0 R "
                    f"/MediaBox [0 0 {PAGE_W:.0f} {PAGE_H:.0f}] "
                    f"/Resources {resources_str} /Contents {content_id} 0 R{annots_str} >>"
                ).encode("latin1")
            )
            page_ids.append(page_id)

        kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")
        objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

        title_lit = _pdf_escape_literal(self.title).decode("latin1")
        info_id = add_obj(
            f"<< /Title ({title_lit}) /Producer (InventIt PDF Exporter) >>".encode("latin1")
        )

        # Assemble final PDF with accurate xref offsets
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for idx, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("ascii"))
            out.extend(body)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R /Info {info_id} 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)


def render_handoff_brief_pdf(
    brief: dict[str, Any],
    *,
    sections: dict[str, bool] | None = None,
    answers: dict[str, str] | None = None,
    sketch_images: dict[str, str] | None = None,
) -> bytes:
    """Render a complete InventIt Handoff Brief dict into binary PDF bytes."""
    inv = brief.get("invention") or {}
    meta = brief.get("preset_meta") or {}
    sec = sections if isinstance(sections, dict) else (brief.get("sections") or {})
    ans = answers if isinstance(answers, dict) else (brief.get("answers") or {})
    data = brief.get("data") or {}
    conf = data.get("confirmed_spec") or {}
    rejected = data.get("rejected_paths") or []
    patents = data.get("patents") or []
    products = data.get("products") or []
    reports = data.get("verdict_reports") or {}
    assessment = data.get("latest_assessment")
    rd = data.get("rd_highlights") or {}
    questions = brief.get("questions") or []
    sketches_meta = data.get("sketches") or {}

    doc = PdfCanvasDoc(title=f"{inv.get('name', 'Invention')} - {meta.get('label', 'Handoff Brief')}")

    # --- Header Banner ---
    eyebrow = f"INVENTION HANDOFF BRIEF  |  {meta.get('label', 'Brief')}"
    doc.draw_text_line(MARGIN_L, doc.y + 8.0, eyebrow.upper(), size=8.5, font="F2", rgb=(0.78, 0.31, 0.14))
    doc.y += 14.0

    start_y = doc.y
    doc.draw_wrapped(
        MARGIN_L,
        str(inv.get("name") or "Untitled Invention"),
        max_width=CONTENT_W - 135.0,
        size=18.0,
        leading=22.0,
        font="F2",
        rgb=(0.08, 0.10, 0.09),
    )
    meta_right_x = PAGE_W - MARGIN_R - 125.0
    gen_date = str(brief.get("generated_at") or "")[:10]
    doc.draw_text_line(meta_right_x, start_y + 10.0, f"Spec Version: v{inv.get('spec_version', 1)}", size=9.0, font="F2", rgb=(0.28, 0.32, 0.30))
    doc.draw_text_line(meta_right_x, start_y + 22.0, f"Audience: {meta.get('short_label', '')}", size=9.0, font="F1", rgb=(0.28, 0.32, 0.30))
    doc.draw_text_line(meta_right_x, start_y + 34.0, f"Exported: {gen_date}", size=9.0, font="F1", rgb=(0.28, 0.32, 0.30))

    doc.y = max(doc.y + 4.0, start_y + 38.0)
    if inv.get("starter_sentence"):
        doc.draw_wrapped(
            MARGIN_L,
            str(inv["starter_sentence"]),
            max_width=CONTENT_W,
            size=10.5,
            leading=14.5,
            font="F1",
            rgb=(0.24, 0.28, 0.26),
        )
    doc.y += 4.0
    doc.draw_line(MARGIN_L, doc.y, PAGE_W - MARGIN_R, doc.y, rgb=(0.08, 0.10, 0.09), line_width=1.4)
    doc.y += 10.0

    # --- 1. Visual Diagrams (Sketches) ---
    non_empty_views = sketches_meta.get("non_empty_views") or []
    view_labels = {
        "perspective": "1. Perspective",
        "front": "2. Front",
        "side": "3. Side",
        "top": "4. Top",
        "how_it_moves": "5. How It Moves",
    }
    decoded_imgs: list[tuple[str, str, int, int]] = []
    if sec.get("sketches") and isinstance(sketch_images, dict):
        ordered_keys = [k for k in non_empty_views if k in sketch_images] + [
            k for k in sketch_images.keys() if k not in non_empty_views
        ]
        for vkey in ordered_keys:
            parsed = decode_data_url_jpeg(sketch_images.get(vkey, ""))
            if parsed:
                raw_jpg, jw, jh, comps = parsed
                im_name = doc.register_jpeg(raw_jpg, jw, jh, comps)
                decoded_imgs.append((vkey, im_name, jw, jh))

    if decoded_imgs:
        doc.add_section_heading("Visual Diagrams")
        col_gap = 12.0
        card_w = (CONTENT_W - col_gap) / 2.0
        for idx in range(0, len(decoded_imgs), 2):
            pair = decoded_imgs[idx : idx + 2]
            row_heights: list[float] = []
            for _, _, jw, jh in pair:
                img_h = card_w * (jh / max(1, jw))
                row_heights.append(18.0 + img_h)
            row_h = max(row_heights)
            doc.ensure_space(row_h + 10.0)
            row_top = doc.y
            for col_idx, (vkey, im_name, jw, jh) in enumerate(pair):
                cx = MARGIN_L + col_idx * (card_w + col_gap)
                img_h = card_w * (jh / max(1, jw))
                doc.draw_rect(
                    cx,
                    row_top,
                    card_w,
                    18.0 + img_h,
                    fill_rgb=(0.99, 0.99, 0.97),
                    stroke_rgb=(0.84, 0.83, 0.78),
                    line_width=0.7,
                )
                doc.draw_rect(cx, row_top, card_w, 18.0, fill_rgb=(0.96, 0.95, 0.92), stroke_rgb=(0.84, 0.83, 0.78), line_width=0.6)
                doc.draw_text_line(
                    cx + 7.0,
                    row_top + 12.5,
                    view_labels.get(vkey, vkey.title()),
                    size=8.5,
                    font="F2",
                    rgb=(0.20, 0.24, 0.22),
                )
                doc.draw_image(im_name, cx + 1.0, row_top + 18.0, card_w - 2.0, img_h - 1.0)
            doc.y = row_top + row_h + 10.0

    # --- 2. Confirmed Spec ---
    if sec.get("confirmed_spec"):
        spec_blocks = [
            ("concept_mechanism", "Concept & Mechanism"),
            ("how_it_differs", "How It Differs / Not This"),
            ("key_constraints", "Key Constraints & Guardrails"),
        ]
        has_any_spec = any(conf.get(k) for k, _ in spec_blocks)
        if has_any_spec:
            doc.add_section_heading("Confirmed Invention Specification")
            for bkey, btitle in spec_blocks:
                items = conf.get(bkey) or []
                if not items:
                    continue
                doc.ensure_space(28.0)
                doc.draw_text_line(MARGIN_L, doc.y + 11.0, btitle, size=10.5, font="F2", rgb=(0.08, 0.10, 0.09))
                doc.y += 16.0
                for item in items:
                    txt = str(item.get("text") or "").strip()
                    reason = str(item.get("reason") or "").strip()
                    bullet_line = f"* {txt}" + (f" -- {reason}" if reason else "")
                    doc.draw_wrapped(
                        MARGIN_L + 10.0,
                        bullet_line,
                        max_width=CONTENT_W - 12.0,
                        size=9.8,
                        leading=13.5,
                        font="F1",
                        rgb=(0.14, 0.17, 0.16),
                    )
                doc.y += 4.0

    # --- 3. Rejected Paths ---
    if sec.get("rejected_paths") and rejected:
        doc.add_section_heading("Ruled-Out Paths & Alternative Boundaries")
        for item in rejected:
            txt = str(item.get("text") or "").strip()
            reason = str(item.get("reason") or "").strip()
            line = f"* {txt}" + (f" (Why ruled out: {reason})" if reason else "")
            doc.draw_wrapped(
                MARGIN_L + 10.0,
                line,
                max_width=CONTENT_W - 12.0,
                size=9.8,
                leading=13.5,
                font="F1",
                rgb=(0.18, 0.21, 0.20),
            )
        doc.y += 4.0

    # --- 4. Prior Art Patents ---
    if sec.get("patents") and patents:
        doc.add_section_heading("Prior Art Patents (Google Patents)")
        for p in patents:
            ev = p.get("evidence") or {}
            pub = str(p.get("external_id_or_url") or "")
            title = str(p.get("title") or "")
            closeness = str(ev.get("closeness") or "CHECKED").upper()
            url = str(ev.get("patent_url") or (f"https://patents.google.com/patent/{pub}/en" if pub else ""))

            # Measure card height
            card_lines: list[tuple[str, str, tuple[float, float, float], str | None]] = []
            card_lines.append((f"{pub}  |  {title}  [{closeness}]", "F2", (0.08, 0.10, 0.09), None))
            if p.get("shared_function"):
                card_lines.append((f"Overlap: {p['shared_function']}", "F1", (0.18, 0.21, 0.20), None))
            if p.get("how_invention_differs"):
                card_lines.append((f"Mechanical Fork: {p['how_invention_differs']}", "F1", (0.14, 0.17, 0.16), None))
            if url:
                card_lines.append((url, "F1", (0.11, 0.36, 0.75), url))

            wrapped_groups = [
                (wrap_text(txt, CONTENT_W - 18.0, 9.5, bold=(font == "F2")), font, rgb, lurl)
                for txt, font, rgb, lurl in card_lines
            ]
            total_lines = sum(max(1, len(w)) for w, _, _, _ in wrapped_groups)
            card_h = 12.0 + total_lines * 13.0
            doc.ensure_space(card_h + 6.0)
            card_top = doc.y
            doc.draw_rect(MARGIN_L, card_top, CONTENT_W, card_h, fill_rgb=(0.98, 0.98, 0.96), stroke_rgb=(0.86, 0.85, 0.80))
            doc.y = card_top + 7.0
            for wlines, font, rgb, lurl in wrapped_groups:
                for idx, wl in enumerate(wlines):
                    doc.draw_text_line(
                        MARGIN_L + 9.0,
                        doc.y + 9.5,
                        wl,
                        size=9.5,
                        font=font,
                        rgb=rgb,
                        link_url=lurl if idx == 0 else None,
                    )
                    doc.y += 13.0
            doc.y = card_top + card_h + 7.0

    # --- 5. Engineering, Materials & DFM Notes ---
    ease_rep = reports.get("ease_and_troubles") or {}
    ease_payload = ease_rep.get("payload") if ease_rep.get("status") == "succeeded" else None
    adopted_opts = rd.get("adopted_options") or []
    if sec.get("engineering") and (ease_payload or adopted_opts):
        doc.add_section_heading("Engineering, Materials & DFM Notes")
        for opt in adopted_opts:
            bits = [
                f"Materials: {opt['materials']}" if opt.get("materials") and opt["materials"] != "N/A" else "",
                f"Dimensions: {opt['dimensions']}" if opt.get("dimensions") and opt["dimensions"] != "N/A" else "",
                f"DFM: {opt['dfm_process']}" if opt.get("dfm_process") and opt["dfm_process"] != "N/A" else "",
                f"Cost Est: {opt['unit_cost_estimate']}" if opt.get("unit_cost_estimate") and opt["unit_cost_estimate"] != "N/A" else "",
                f"Patent Avoidance: {opt['patent_avoidance']}" if opt.get("patent_avoidance") and opt["patent_avoidance"] != "N/A" else "",
            ]
            detail_str = " | ".join(b for b in bits if b)
            doc.draw_wrapped(MARGIN_L, f"{opt.get('title', 'Adopted R&D Spec')} [Adopted R&D]", max_width=CONTENT_W, size=10.0, leading=13.5, font="F2")
            if opt.get("summary"):
                doc.draw_wrapped(MARGIN_L + 8.0, str(opt["summary"]), max_width=CONTENT_W - 8.0, size=9.5, leading=13.0)
            if detail_str:
                doc.draw_wrapped(MARGIN_L + 8.0, detail_str, max_width=CONTENT_W - 8.0, size=9.2, leading=12.8, rgb=(0.25, 0.29, 0.27))
            doc.y += 5.0

        if ease_payload:
            diff = str(ease_payload.get("difficulty_level") or "").strip()
            prose = str(ease_payload.get("build_and_manufacturing") or ease_rep.get("summary_text") or "").strip()
            if diff:
                doc.draw_wrapped(MARGIN_L, f"Build & Manufacturing Assessment (Difficulty: {diff})", max_width=CONTENT_W, size=10.0, leading=13.5, font="F2")
            if prose:
                doc.draw_wrapped(MARGIN_L, prose, max_width=CONTENT_W, size=9.5, leading=13.2)
            for tr in (ease_payload.get("likely_troubles") or [])[:5]:
                if isinstance(tr, dict):
                    doc.draw_wrapped(
                        MARGIN_L + 10.0,
                        f"* {tr.get('title', 'Risk')}: {tr.get('detail', '')}",
                        max_width=CONTENT_W - 10.0,
                        size=9.3,
                        leading=13.0,
                    )
            doc.y += 4.0

    # --- 6. Verified Competitors ---
    if sec.get("competitors") and products:
        doc.add_section_heading("Verified Market & Competitor References")
        for prod in products:
            ev = prod.get("evidence") or {}
            price = ev.get("price_signal") if ev.get("price_signal") and ev.get("price_signal") != "unknown" else ""
            head = f"{prod.get('title') or prod.get('external_id_or_url')}" + (f" [{price}]" if price else "")
            doc.draw_wrapped(MARGIN_L, head, max_width=CONTENT_W, size=9.8, leading=13.2, font="F2")
            if prod.get("shared_function"):
                doc.draw_wrapped(MARGIN_L + 8.0, f"Overlap: {prod['shared_function']}", max_width=CONTENT_W - 8.0, size=9.3, leading=12.8)
            if prod.get("how_invention_differs"):
                doc.draw_wrapped(MARGIN_L + 8.0, f"Differentiation: {prod['how_invention_differs']}", max_width=CONTENT_W - 8.0, size=9.3, leading=12.8)
            url = str(prod.get("external_id_or_url") or "")
            if url:
                doc.draw_wrapped(MARGIN_L + 8.0, url, max_width=CONTENT_W - 8.0, size=9.0, leading=12.5, rgb=(0.11, 0.36, 0.75), link_url=url)
            doc.y += 4.0

    # --- 7. Internal Viability Score ---
    if sec.get("viability_score") and assessment:
        doc.add_section_heading("Internal Viability Assessment")
        pscore = "—" if assessment.get("potential_score") is None else f"{float(assessment['potential_score']):.1f} / 100"
        conf_pct = f"{round(float(assessment.get('confidence') or 0) * 100)}%" + (" (Preliminary)" if assessment.get("is_preliminary") else "")
        vlabel = str(assessment.get("verdict_label") or "Evaluated")
        doc.draw_wrapped(
            MARGIN_L,
            f"Potential Score: {pscore}   |   Confidence: {conf_pct}   |   Verdict: {vlabel}",
            max_width=CONTENT_W,
            size=10.2,
            leading=14.0,
            font="F2",
        )
        for lbl, key in (
            ("Strongest Advantage", "strongest_attribute"),
            ("Biggest Risk", "biggest_risk"),
            ("Critical Unknown", "critical_unknown"),
        ):
            val = str(assessment.get(key) or "").strip()
            if val:
                doc.draw_wrapped(MARGIN_L, f"{lbl}: {val}", max_width=CONTENT_W, size=9.5, leading=13.2)
        doc.y += 4.0
        for crit in assessment.get("criteria_list") or []:
            sc = "Unscored" if crit.get("score") is None else f"{float(crit['score']):.1f}/10"
            doc.draw_wrapped(
                MARGIN_L + 8.0,
                f"* {crit.get('label')} ({crit.get('weight')}%): {sc} -- {crit.get('rationale') or ''}",
                max_width=CONTENT_W - 8.0,
                size=9.2,
                leading=12.8,
            )
        doc.y += 4.0

    # --- 8. Optional Handoff Q&A ---
    if sec.get("qa"):
        answered = [
            (q.get("label") or q.get("key"), str(ans.get(q["key"]) or "").strip())
            for q in questions
            if str(ans.get(q["key"]) or "").strip()
        ]
        if answered:
            doc.add_section_heading("Inventor Handoff Notes & Q&A")
            for q_label, q_ans in answered:
                doc.ensure_space(32.0)
                doc.draw_line(MARGIN_L + 2.0, doc.y + 2.0, MARGIN_L + 2.0, doc.y + 15.0, rgb=(0.78, 0.31, 0.14), line_width=2.5)
                doc.draw_wrapped(MARGIN_L + 10.0, str(q_label), max_width=CONTENT_W - 10.0, size=10.0, leading=13.5, font="F2")
                doc.draw_wrapped(MARGIN_L + 10.0, q_ans, max_width=CONTENT_W - 10.0, size=9.6, leading=13.2, rgb=(0.18, 0.21, 0.20))
                doc.y += 5.0

    return doc.to_bytes()
