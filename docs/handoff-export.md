# Invention Handoff Brief & PDF Export

Defining an invention in **`Define & Show`**, validating it in **`Viability Verdict`**, and dialing in tolerances with the **`R&D Co-Engineer`** leaves the inventor with high-signal engineering and prior-art facts scattered across the workspace. When the inventor is ready to take the next real-world step—sending an invention disclosure to a **patent attorney**, requesting a quote (RFQ) from a **contract manufacturer / machine shop**, or sharing an executive brief with a **partner**—copying and pasting from chat logs loses structure and risks leaking unverified drafts or internal risk scores.

The **Invention Handoff Brief & PDF Export** turns one invention's confirmed SQLite records—plus optional, audience-tailored Q&A—into a clean, print-ready PDF brief without leaving InventIt or adding heavy server-side PDF/Cairo dependencies.

---

## Design goals

1. **Zero-cost core assembly:** Everything InventIt already knows (`spec_entries`, multi-view sketches, `comparison_cards`, `verdict_reports`, `assessments`, and adopted `rd_messages` specs) is compiled deterministically from SQLite at **$0 LLM cost**.
2. **Audience-aware presets (don't over-share by default):** A patent attorney needs conception/disclosure history, point of novelty, and closest prior art; a machine shop needs dimensions, materials, tolerances, and target batch size—not your internal "Low Viability Score" or "Biggest Risk" critique.
3. **Optional Q&A with grounded Ember drafting:** Inventors can answer extra handoff questions, skip any question freely, or click **Draft with Ember** (`muse-ember-1.0`) to synthesize a candidate answer strictly from confirmed project facts—flagging personal or legal unknowns as *"Needs your input"* instead of guessing.
4. **Print-ready HTML → Save as PDF (`@media print`):** Uses native browser print-to-PDF styling (`window.print()`) on a dedicated formatted brief sheet, rendering vector multi-view sketches cleanly and preserving clickable Google Patents URLs with zero new Python dependencies.

---

## Audience presets & section toggles

When opening **Export Handoff Brief** from the invention workspace header (available on both `Define & Show` and `Viability Verdict`), the inventor chooses a preset and can toggle individual sections on or off:

| Preset | Intended recipient | Included by default | Excluded by default |
| --- | --- | --- | --- |
| **Patent Attorney Disclosure** | Registered patent attorney or IP counsel | Concept & mechanism, How it differs / Not this, Key constraints, Rejected paths (as alternative/ruled-out embodiments), Multi-view sketches, Google Patents prior-art table (with clickable URLs & mechanical forks), Patent Q&A | Internal Viability Score, Competitor bloat commentary, R&D unit-cost chatter |
| **Manufacturer / Prototype RFQ** | Machine shop, industrial designer, or contract manufacturer | Concept & mechanism, Key constraints (materials, dimensions, thermal/safety rules), Multi-view sketches, Build/DFM notes from `ease_and_troubles` & adopted R&D specs, Manufacturer Q&A | Patent legal posture, Internal Viability Score, Market bloat critique |
| **Full Invention Dossier** | Co-founder, advisor, accelerator, or personal archive | All confirmed spec blocks, sketches, Google Patents table, verified competitor products, Viability Verdict & Challenged Score, R&D engineering summary, Q&A | Unaccepted `proposed` spec items (never included) |

Individual checkboxes let the inventor override any default (for instance, toggling **Rejected paths** or **Viability Score & Challenges** on or off before previewing).

---

## Auto-populated brief sections (from SQLite)

Every section reads strictly from `invention_id`-scoped SQLite tables:

1. **Header & Metadata:** Invention name, starter summary, active `spec_version`, export date, and audience label.
2. **Visual Diagrams (`video_assets` sketch sheet):** Renders all non-empty views from the invention's `SKETCH_SHEET_SENTINEL` record (`Perspective`, `Front`, `Side`, `Top`, `How it moves`) in a clean multi-panel diagram grid. Empty views are omitted automatically.
3. **Confirmed Invention Spec (`spec_entries`):**
   - **Concept & mechanism** (`status = 'confirmed'`)
   - **How it differs / Not this** (`status = 'confirmed'`)
   - **Key constraints** (`status = 'confirmed'`)
   - **Rejected paths** (`status = 'rejected'`, optional toggle—useful for patent attorneys to document ruled-out approaches or alternative embodiments)
   - *Invariant:* Pending `proposed` entries are **never** exported as confirmed fact. If pending proposals exist, the modal shows a clear notice offering to review them first.
4. **Prior Art & Differentiation (`comparison_cards`):**
   - `kind = 'patent'`: Publication number, title, shared function, mechanical fork from this invention, and clickable public Google Patents link.
   - `kind = 'product'`: Verified product title, URL, price/signal notes, and functional difference (included when Market section is checked).
5. **Engineering, Materials & Build Notes (`verdict_reports` + `rd_messages`):**
   - Build difficulty, realistic manufacturing paths, and known engineering/regulatory traps from `ease_and_troubles`.
   - Any concrete DFM parameters (resins, wall thicknesses, tolerances, tooling estimates) adopted or discussed in Brain 3 (`rd_messages`).
6. **Optional Viability Summary (`assessments` + `verdict_reports`):**
   - Potential Score (`0–100`), Evidence Confidence (`%`), `Preliminary` badge if `<75%`, Pursuit Takeaway, Strongest Advantage, Biggest Risk, Critical Unknown, and the 8-criterion scorecard.

---

## Optional Handoff Q&A + "Draft with Ember"

Below the section toggles sits a concise set of audience-specific questions. **Every question is optional**—leaving any field blank cleanly omits that row from the exported PDF (or keeps it out of clutter).

### Patent Attorney questions
- **Inventor(s) & Contact Info:** Name, email/phone, and whether any co-inventors contributed.
- **Conception & Documentation Date:** When the idea was first conceived or sketched.
- **Prior Public Disclosures / Sales / Demos:** Any public posts, pitches, beta tests, or sales dates (critical for 1-year US statutory bar / foreign absolute novelty rules).
- **Prototype & Reduction to Practice:** Current build status (sketch only, bench mock-up, working prototype) and any test results.
- **Core Point of Novelty (What to Claim):** The specific mechanical/functional feature the inventor believes is new over the listed prior art.
- **Alternative Embodiments & Variations:** Backup configurations, materials, or mechanisms worth covering in claims.

### Manufacturer / Prototype RFQ questions
- **Target Batch & Annual Volume:** Prototype quantity (e.g., 5–25 units), pilot run (100–500), and expected annual volume.
- **Target Landed Unit Cost & Retail Price:** Cost ceiling to keep unit economics viable.
- **Materials, Critical Dimensions & Tolerances:** Preferred resins/alloys, mating part sizes, and tight-tolerance interfaces.
- **Operating Environment & Certifications:** Temperature range, moisture/chemical exposure, UL/FCC/FDA/ASTM requirements.
- **Requested Engagement & Timeline:** NDA before CAD, DFM feedback, soft-tooling vs. 3D-printed/CNC quote, and target delivery window.

### How "Draft with Ember" works
Next to technical/synthesis questions (such as *Core Point of Novelty*, *Alternative Embodiments*, *Materials & Critical Dimensions*, *Operating Environment & Certifications*, or *Prototype Summary*), a **`[✨ Draft with Ember]`** button—plus a single **`[✨ Pre-fill Suggestions with Ember]`** button at the top—calls `muse-ember-1.0` via `POST /v1/responses`:

- **Input context:** Confirmed Spec Identity Frame + `comparison_cards` patent forks + `ease_and_troubles` / `who_needs_it` summaries + recent R&D engineering notes (`rd_messages`), staying lean (`<= 2,000` input tokens).
- **Strict non-hallucination guardrail:** Ember is instructed never to invent dates, personal names, legal disclosure histories, budgets, or unverified test metrics. Fields that require personal/business input (e.g., *Inventor Contact*, *Conception Date*, *Prior Public Disclosures*, *Target Timeline*) are never fabricated—Ember either skips them or returns an explicit placeholder marker (`Needs your input: ...`) that is **not** printed unless the inventor replaces it.
- **Human-in-the-loop editing:** Drafts land directly in editable textareas inside the Export Drawer. They are saved per invention (`export_briefs` table or JSON metadata) so the inventor can refine them across sessions, and they never mutate `spec_entries` or `memory_items`.
- **Usage logging:** Every Ember drafting call logs exact `input_tokens`, `cached_tokens`, `output_tokens`, and `reasoning_tokens` into `usage_events`.

---

## Print-ready sheet & PDF export flow

1. Click **`Export PDF`** in the invention workspace topbar (beside `Define & Show` / `Viability Verdict` / `R&D Co-Engineer`).
2. Select an **Audience Preset** (`Patent Attorney`, `Manufacturer / RFQ`, or `Full Dossier`) and adjust section checkboxes.
3. Optionally answer any questions—using **`Draft with Ember`** where helpful—and save edits automatically.
4. Click **`Preview & Save PDF`**:
   - Renders a dedicated clean print sheet (`#handoff-print-sheet`) styled with `@page { size: letter; margin: 0.6in; }` and `@media print` rules that hide the app rail, buttons, and drawers while preserving crisp typography, page-break control (`break-inside: avoid` on sketch panels, spec cards, and patent rows), and live Google Patents hyperlinks.
   - Displays an on-screen preview overlay with **`Save as PDF / Print`** (`window.print()`) and **`Back to Edit`**.

---

## Invariants

1. **Strict `invention_id` isolation:** Exports read only the active invention's rows—never another invention's spec, sketches, patents, or Q&A answers.
2. **Confirmed-only spec export:** Pending `proposed` entries are excluded so unverified AI suggestions cannot slip into an attorney disclosure or manufacturing RFQ.
3. **Zero-token fallback:** Generating, previewing, editing, and exporting the PDF works completely at **$0 LLM cost** if the inventor writes or skips the optional Q&A without invoking Ember drafting.
4. **Spend & key honesty:** If `MODEL_API_KEY` is missing, the manual Q&A and PDF export still work cleanly; clicking **Draft with Ember** surfaces an honest key-missing notice rather than fabricating a draft.
