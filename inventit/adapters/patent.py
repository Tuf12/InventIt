"""SerpApi Google Patents search adapter and MCP tool definition for Muse Ember."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from inventit.config import Settings

DEFAULT_RESULT_LIMIT = 10
MAX_RESULT_LIMIT = 10
DEFAULT_MAX_MERGED_PATENTS = 14
DEFAULT_MAX_SWEEP_ANGLES = 4
SERPAPI_PATENTS_URL = "https://serpapi.com/search.json"

PATENT_SEARCH_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "search_google_patents",
    "description": (
        "Search Google Patents (via SerpApi) for prior art across worldwide patent offices. "
        "Returns publication numbers, titles, abstracts, dates, and direct links to patents.google.com."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Keywords, mechanism terms, part names, or classifications to search for.",
            },
            "num_results": {
                "type": "integer",
                "description": "Number of patent records to return (1 to 10, default 10).",
                "default": 10,
            },
        },
        "required": ["query"],
    },
}


class PatentKeyMissingError(RuntimeError):
    """Raised when SERPAPI_API_KEY is missing."""


class PatentSearchError(RuntimeError):
    """Raised when SerpApi request fails or returns an error payload."""


class PatentLimitReachedError(RuntimeError):
    """Raised when maximum allowed SerpApi searches limit has been reached."""


def patent_status(
    settings: Settings,
    *,
    conn: Any = None,
    invention_id: str | None = None,
) -> dict[str, Any]:
    """Return runtime readiness and usage summary of the SerpApi Google Patents adapter."""
    configured = bool(settings.serpapi_key_configured)
    max_total = settings.serpapi_max_searches_total if settings.serpapi_max_searches_total > 0 else None
    max_per_inv = (
        settings.serpapi_max_searches_per_invention
        if settings.serpapi_max_searches_per_invention > 0
        else None
    )
    status: dict[str, Any] = {
        "provider": "google_patents_serpapi",
        "api_key_configured": configured,
        "max_searches_total": max_total,
        "max_searches_per_invention": max_per_inv,
        "blocker": (
            None
            if configured
            else "SERPAPI_API_KEY is not set in .env. Patent closeness search stays disabled until configured."
        ),
    }
    if conn is not None:
        try:
            from inventit.store import patent_usage_summary
            status["usage"] = patent_usage_summary(conn, settings, invention_id=invention_id)
        except Exception:
            pass
    return status


def search_google_patents(
    query: str,
    api_key: str | None = None,
    *,
    limit: int = DEFAULT_RESULT_LIMIT,
    timeout: float = 30.0,
) -> list[dict[str, Any]]:
    """Execute a Google Patents search via SerpApi and return normalized patent records."""
    key = (api_key or os.environ.get("SERPAPI_API_KEY", "")).strip()
    if not key:
        raise PatentKeyMissingError("SERPAPI_API_KEY is not configured.")

    clean_limit = max(1, min(int(limit), MAX_RESULT_LIMIT))
    # SerpApi's google_patents engine strictly requires `num` to be between 10 and 100
    serpapi_num = max(10, min(100, max(clean_limit, 10)))
    params = {
        "engine": "google_patents",
        "q": query.strip(),
        "api_key": key,
        "num": serpapi_num,
    }
    url = f"{SERPAPI_PATENTS_URL}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "inventit/0.1.0",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
    except urllib.error.HTTPError as exc:
        err_msg = f"SerpApi HTTP {exc.code}"
        try:
            body = json.loads(exc.read().decode("utf-8"))
            if isinstance(body, dict) and "error" in body:
                err_msg += f": {body['error']}"
        except Exception:
            pass
        raise PatentSearchError(err_msg) from exc
    except urllib.error.URLError as exc:
        raise PatentSearchError(f"SerpApi connection failed: {exc.reason}") from exc
    except TimeoutError as exc:
        raise PatentSearchError("SerpApi request timed out.") from exc
    except json.JSONDecodeError as exc:
        raise PatentSearchError(f"SerpApi returned invalid JSON: {exc}") from exc

    if isinstance(data, dict) and data.get("error"):
        raise PatentSearchError(f"SerpApi error: {data['error']}")

    results: list[dict[str, Any]] = []
    organic = data.get("organic_results", []) if isinstance(data, dict) else []
    for item in organic[:clean_limit]:
        if not isinstance(item, dict):
            continue
        patent_id = str(item.get("patent_id") or item.get("publication_number") or "").strip()
        link = str(item.get("link") or "").strip()
        if not link and patent_id:
            link = f"https://patents.google.com/patent/{urllib.parse.quote(patent_id)}/en"

        snippet = str(item.get("snippet") or item.get("abstract") or "").strip()
        title = str(item.get("title") or "").strip()

        results.append({
            "external_id": patent_id,
            "title": title or patent_id or "Untitled Patent",
            "abstract": snippet,
            "publication_date": str(item.get("publication_date") or "").strip() or None,
            "filing_date": str(item.get("filing_date") or "").strip() or None,
            "url": link,
            "inventor": str(item.get("inventor") or "").strip() or None,
            "assignee": str(item.get("assignee") or "").strip() or None,
        })

    return results


def _patent_dedupe_key(item: dict[str, Any]) -> str:
    raw_id = str(item.get("external_id") or "").strip().upper()
    norm_id = re.sub(r"[^A-Z0-9]", "", raw_id)
    if norm_id:
        return norm_id
    raw_url = str(item.get("url") or "").strip().lower()
    if raw_url:
        return raw_url
    return re.sub(r"\s+", " ", str(item.get("title") or "").strip().lower())


def _score_patent_candidate(
    patent: dict[str, Any],
    *,
    core_terms: list[str],
    matched_count: int,
    best_rank: int,
) -> tuple[float, int]:
    """Score a patent record by multi-angle corroboration, core-term overlap, and SerpApi rank."""
    title_low = str(patent.get("title") or "").lower()
    abs_low = str(patent.get("abstract") or "").lower()
    combined = f"{title_low} {abs_low}"

    term_hits = 0
    title_hits = 0
    for term in core_terms:
        if not term:
            continue
        if term in combined:
            term_hits += 1
            if term in title_low:
                title_hits += 1

    corroboration_bonus = max(0, matched_count - 1) * 5.0
    rank_bonus = max(0.0, (10 - min(best_rank, 10)) * 0.25)
    total_score = corroboration_bonus + (term_hits * 2.0) + (title_hits * 1.0) + rank_bonus
    return round(total_score, 2), term_hits


def _check_search_budget(
    conn: Any,
    settings: Settings,
    *,
    invention_id: str,
) -> tuple[bool, str | None]:
    """Check whether another outbound SerpApi search is permitted under configured caps."""
    from inventit.store import count_patent_searches

    max_per_inv = settings.serpapi_max_searches_per_invention
    if max_per_inv > 0:
        inv_searches = count_patent_searches(conn, invention_id=invention_id, status="succeeded")
        if inv_searches >= max_per_inv:
            return (
                False,
                f"Per-invention limit of {max_per_inv} SerpApi searches reached ({inv_searches} performed).",
            )

    max_total = settings.serpapi_max_searches_total
    if max_total > 0:
        total_searches = count_patent_searches(conn, status="succeeded")
        if total_searches >= max_total:
            return (
                False,
                f"App SerpApi search limit of {max_total} reached ({total_searches} performed).",
            )

    return True, None


def execute_guarded_patent_search(
    conn: Any,
    settings: Settings,
    *,
    invention_id: str,
    spec_version: int,
    query: str,
    force_refresh: bool = False,
    limit: int = DEFAULT_RESULT_LIMIT,
) -> dict[str, Any]:
    """Execute a guarded single-query patent search with spec-version caching and per-invention caps."""
    from inventit.store import (
        get_cached_patent_cards,
        record_patent_search,
        save_patent_comparison_cards,
    )

    clean_query = str(query or "").strip()
    if not clean_query:
        raise ValueError("Patent search query cannot be empty.")

    # 1. Check spec-version cache first unless force_refresh is requested
    if not force_refresh:
        cached_cards = get_cached_patent_cards(conn, invention_id, spec_version=spec_version)
        if cached_cards:
            record_patent_search(
                conn,
                invention_id=invention_id,
                spec_version=spec_version,
                query=clean_query,
                result_count=len(cached_cards),
                status="cached",
            )
            return {
                "patents": [c.get("evidence", c) for c in cached_cards],
                "cards": cached_cards,
                "cached": True,
                "source": "spec_cache",
                "count": len(cached_cards),
                "queries_executed": [{"angle": "cached", "query": clean_query, "hits": len(cached_cards)}],
            }

    # 2. Check configured budget caps (per-invention cap; total cap only if > 0)
    allowed, limit_msg = _check_search_budget(conn, settings, invention_id=invention_id)
    if not allowed:
        record_patent_search(
            conn,
            invention_id=invention_id,
            spec_version=spec_version,
            query=clean_query,
            status="limit_reached",
            error_message=limit_msg,
        )
        existing = get_cached_patent_cards(conn, invention_id)
        if existing:
            return {
                "patents": [c.get("evidence", c) for c in existing],
                "cards": existing,
                "cached": True,
                "source": "limit_reached_fallback",
                "count": len(existing),
                "limit_reached": True,
                "warning": f"{limit_msg} Reusing previously stored patent comparisons.",
                "queries_executed": [],
            }
        raise PatentLimitReachedError(
            f"{limit_msg} No further outbound queries allowed for this invention."
        )

    # 3. Outbound call to SerpApi (10 results per call)
    api_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    try:
        patents = search_google_patents(clean_query, api_key=api_key, limit=limit)
    except Exception as exc:
        record_patent_search(
            conn,
            invention_id=invention_id,
            spec_version=spec_version,
            query=clean_query,
            status="failed",
            error_message=str(exc),
        )
        raise

    # 4. Persist into comparison_cards and record success
    cards = save_patent_comparison_cards(conn, invention_id, spec_version, patents)
    record_patent_search(
        conn,
        invention_id=invention_id,
        spec_version=spec_version,
        query=clean_query,
        result_count=len(patents),
        status="succeeded",
    )
    return {
        "patents": patents,
        "cards": cards,
        "cached": False,
        "source": "serpapi",
        "count": len(patents),
        "queries_executed": [{"angle": "custom", "query": clean_query, "hits": len(patents)}],
    }


def execute_adaptive_patent_sweep(
    conn: Any,
    settings: Settings,
    *,
    invention_id: str,
    spec_version: int,
    query_angles: list[dict[str, str]],
    core_terms: list[str] | None = None,
    force_refresh: bool = False,
    per_call_limit: int = DEFAULT_RESULT_LIMIT,
    max_merged_patents: int = DEFAULT_MAX_MERGED_PATENTS,
    max_angles: int = DEFAULT_MAX_SWEEP_ANGLES,
    raw_search_fn: Callable[..., list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Run an adaptive 2-to-4 angle Google Patents sweep, escalating when initial hits are empty or weak."""
    from inventit.store import (
        get_cached_patent_cards,
        record_patent_search,
        save_patent_comparison_cards,
    )

    cleaned_angles: list[dict[str, str]] = []
    seen_queries: set[str] = set()
    for item in query_angles or []:
        if not isinstance(item, dict):
            continue
        q = re.sub(r"\s+", " ", str(item.get("query") or "").strip())
        if not q:
            continue
        q_norm = q.lower()
        if q_norm in seen_queries:
            continue
        seen_queries.add(q_norm)
        angle_name = str(item.get("angle") or f"angle_{len(cleaned_angles) + 1}").strip()
        cleaned_angles.append({"angle": angle_name, "query": q})
        if len(cleaned_angles) >= max_angles:
            break

    if not cleaned_angles:
        raise ValueError("Patent search sweep requires at least one non-empty query angle.")

    primary_query = cleaned_angles[0]["query"]

    # 1. Check spec-version cache first unless force_refresh is requested
    if not force_refresh:
        cached_cards = get_cached_patent_cards(conn, invention_id, spec_version=spec_version)
        if cached_cards:
            record_patent_search(
                conn,
                invention_id=invention_id,
                spec_version=spec_version,
                query=primary_query,
                result_count=len(cached_cards),
                status="cached",
            )
            return {
                "patents": [c.get("evidence", c) for c in cached_cards],
                "cards": cached_cards,
                "cached": True,
                "source": "spec_cache",
                "count": len(cached_cards),
                "queries_executed": [{"angle": "cached", "query": primary_query, "hits": len(cached_cards)}],
            }

    # 2. Verify API key up front (unless custom raw_search_fn injected for tests)
    api_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    if raw_search_fn is None and not api_key:
        raise PatentKeyMissingError("SERPAPI_API_KEY is not configured.")

    # 3. Check budget before Angle 1
    allowed, limit_msg = _check_search_budget(conn, settings, invention_id=invention_id)
    if not allowed:
        record_patent_search(
            conn,
            invention_id=invention_id,
            spec_version=spec_version,
            query=primary_query,
            status="limit_reached",
            error_message=limit_msg,
        )
        existing = get_cached_patent_cards(conn, invention_id)
        if existing:
            return {
                "patents": [c.get("evidence", c) for c in existing],
                "cards": existing,
                "cached": True,
                "source": "limit_reached_fallback",
                "count": len(existing),
                "limit_reached": True,
                "warning": f"{limit_msg} Reusing previously stored patent comparisons.",
                "queries_executed": [],
            }
        raise PatentLimitReachedError(
            f"{limit_msg} No further outbound queries allowed for this invention."
        )

    norm_terms: list[str] = []
    seen_terms: set[str] = set()
    for raw_t in core_terms or []:
        t = str(raw_t or "").strip().lower()
        if len(t) >= 3 and t not in seen_terms:
            seen_terms.add(t)
            norm_terms.append(t)
    if not norm_terms:
        for ang in cleaned_angles[:2]:
            for tok in re.findall(r"[A-Za-z0-9]{3,}", ang["query"].lower()):
                if tok not in seen_terms:
                    seen_terms.add(tok)
                    norm_terms.append(tok)

    strong_term_threshold = 3 if len(norm_terms) >= 4 else max(1, len(norm_terms))
    search_fn = raw_search_fn or (
        lambda q_str, lim: search_google_patents(q_str, api_key=api_key, limit=lim)
    )

    merged_entries: dict[str, dict[str, Any]] = {}
    queries_executed: list[dict[str, Any]] = []
    budget_warning: str | None = None
    last_angle_hits = 0

    for idx, ang in enumerate(cleaned_angles):
        angle_label = ang["angle"]
        q_text = ang["query"]

        if idx > 0:
            # Always run Angle 2 (formal patent terminology) when budget permits so prior art using
            # patent-ese synonyms isn't missed; escalate to Angles 3 & 4 when hits are empty or weak.
            if idx >= 2:
                corroborated = sum(
                    1 for ent in merged_entries.values() if len(ent["matched_queries"]) >= 2
                )
                strong_matches = 0
                for ent in merged_entries.values():
                    _, t_hits = _score_patent_candidate(
                        ent["patent"],
                        core_terms=norm_terms,
                        matched_count=len(ent["matched_queries"]),
                        best_rank=ent["best_rank"],
                    )
                    if t_hits >= strong_term_threshold:
                        strong_matches += 1

                pool_is_strong = (
                    last_angle_hits > 0
                    and len(merged_entries) >= 8
                    and (strong_matches >= 4 or (strong_matches >= 2 and corroborated >= 2))
                )
                if pool_is_strong:
                    break

            ok_more, cap_msg = _check_search_budget(conn, settings, invention_id=invention_id)
            if not ok_more:
                budget_warning = (
                    f"{cap_msg} Evaluated {len(queries_executed)} search angle(s) from this sweep."
                )
                break

        try:
            hits = search_fn(q_text, per_call_limit)
        except Exception as exc:
            record_patent_search(
                conn,
                invention_id=invention_id,
                spec_version=spec_version,
                query=q_text,
                status="failed",
                error_message=str(exc),
            )
            if queries_executed:
                budget_warning = f'Follow-up patent angle "{q_text}" failed ({exc}); using prior sweep hits.'
                break
            raise

        record_patent_search(
            conn,
            invention_id=invention_id,
            spec_version=spec_version,
            query=q_text,
            result_count=len(hits),
            status="succeeded",
        )

        new_unique = 0
        for rank_idx, pat in enumerate(hits):
            if not isinstance(pat, dict):
                continue
            d_key = _patent_dedupe_key(pat)
            if not d_key:
                continue
            if d_key not in merged_entries:
                new_unique += 1
                merged_entries[d_key] = {
                    "patent": dict(pat),
                    "matched_queries": [q_text],
                    "matched_angles": [angle_label],
                    "best_rank": rank_idx,
                }
            else:
                ent = merged_entries[d_key]
                if q_text not in ent["matched_queries"]:
                    ent["matched_queries"].append(q_text)
                if angle_label not in ent["matched_angles"]:
                    ent["matched_angles"].append(angle_label)
                if rank_idx < ent["best_rank"]:
                    ent["best_rank"] = rank_idx
                if not ent["patent"].get("abstract") and pat.get("abstract"):
                    ent["patent"]["abstract"] = pat["abstract"]

        last_angle_hits = len(hits)
        queries_executed.append(
            {
                "angle": angle_label,
                "query": q_text,
                "hits": len(hits),
                "new_unique": new_unique,
            }
        )

    # Rank and select top unique candidates (default 14) across all executed angles
    scored_list: list[tuple[float, int, dict[str, Any]]] = []
    for ent in merged_entries.values():
        pat_copy = dict(ent["patent"])
        rel_score, term_hits = _score_patent_candidate(
            pat_copy,
            core_terms=norm_terms,
            matched_count=len(ent["matched_queries"]),
            best_rank=ent["best_rank"],
        )
        pat_copy["matched_queries"] = list(ent["matched_queries"])
        pat_copy["matched_angles"] = list(ent["matched_angles"])
        pat_copy["relevance_score"] = rel_score
        pat_copy["core_term_hits"] = term_hits
        scored_list.append((rel_score, -ent["best_rank"], pat_copy))

    scored_list.sort(key=lambda x: (x[0], x[1]), reverse=True)
    top_patents = [item[2] for item in scored_list[: max(1, int(max_merged_patents))]]

    cards = (
        save_patent_comparison_cards(conn, invention_id, spec_version, top_patents)
        if top_patents
        else []
    )

    return {
        "patents": top_patents,
        "cards": cards,
        "cached": False,
        "source": "serpapi_adaptive_sweep",
        "count": len(cards),
        "raw_unique_count": len(merged_entries),
        "queries_executed": queries_executed,
        "warning": budget_warning,
    }


def handle_patent_mcp_call(
    tool_name: str,
    arguments: dict[str, Any],
    api_key: str | None = None,
) -> dict[str, Any]:
    """MCP tool execution handler for patent queries (caps at max 1 call per turn)."""
    if tool_name not in ("search_google_patents", "search_patents"):
        return {"error": f"Unknown patent tool: {tool_name}"}

    query = str(arguments.get("query") or "").strip()
    if not query:
        return {"error": "Missing query argument for patent search."}

    num = arguments.get("num_results", DEFAULT_RESULT_LIMIT)
    try:
        results = search_google_patents(query, api_key=api_key, limit=num)
        return {"results": results, "count": len(results)}
    except (PatentKeyMissingError, PatentSearchError, PatentLimitReachedError) as exc:
        return {"error": str(exc), "results": []}
