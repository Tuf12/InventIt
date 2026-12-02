# Structure

InventIt is organized around one invention at a time, moving cleanly from **understanding the concept** to **judging its viability**. The local server is the Python package `inventit`.

## Two-view workspace

The left rail lists **All inventions** at the top, every invention with its latest score in the middle, and usage + **Settings** at the bottom. Opening an invention shows two top-level views ([screens.md](screens.md)) plus an on-demand slide-out engineering drawer ([rd-co-engineer.md](rd-co-engineer.md)):

1. **`Define & Show`** — Draw-first sketch studio + spoken walkthrough recorder (`ffmpeg`-trimmed MP4), persistent Invention Chat with `muse-ember-1.0`, and the inline four-block **Live Spec ("What Ember Understands")**.
2. **`Viability Verdict`** — Structured, sourced viability readout (**Overall Verdict & Challenged Score**, **Real Need vs. Market Bloat**, **Patent Closeness**, **Ease of Bringing to Market & Likely Troubles**, and **Who Actually Needs It**), with one-click jumps back into chat to dispute or refine any point.
3. **`R&D Workshop Drawer` (Brain 3)** — Slide-out engineering studio accessible across both views to dial in technical gaps (materials, manufacturing, dimensions, patent avoidance) and stage options into the Live Spec.

## Core parts

- **Invention record.** List item holding title, one-sentence starter, latest Potential Score, Confidence, Preliminary flag, and previous score delta.
- **Live invention spec.** Compact four-block source of truth (`Concept & mechanism`, `How it differs / Not this`, `Key constraints`, `Rejected paths`). Items are `Confirmed`, `Proposed`, or `Rejected`, controlled inline via Accept / Reject / Edit ([invention-spec.md](invention-spec.md)).
- **Idea walkthrough video.** Draw first on optional patent-sheet views (`Perspective`, `Front`, `Side`, `Top`, `How it moves`) with no clock pressure, then record a spoken walkthrough with pointer/callout overlays—or upload an existing video. `ffmpeg` removes silence and static stretches, scales frames down, checks `POST /v1/responses/input_tokens` (`<= 200K`), and sends the compact MP4 to Ember ([show-the-idea.md](show-the-idea.md)).
- **Invention chat (Brain 1).** One continuous thread per invention, displaying messages, watched clips, and mid-reasoning `recall_invention` pause beats.
- **Invention memory.** Local SQLite store (`sqlite-vec` + `FTS5` with Ollama `nomic-embed-text`) holding `distinction`, `rejection`, `drift_correction`, `rationale`, and `video_grounding`, plus isolated `comparison_cards` ([invention-memory.md](invention-memory.md)). Synced deterministically to `spec_entry_id` and `spec_version`.
- **Viability investigation & rating (Brain 2).** Guided pipeline ([viability-verdict.md](viability-verdict.md)) gathering Google Patents applications via SerpApi ([patent-search.md](patent-search.md)) and `web_search` product candidates, analyzing build/market paths, trouble spots, and buyer reality, and running a two-pass scored + challenged assessment ([rating.md](rating.md)).
- **R&D Co-Engineer Workshop (Brain 3).** Dedicated DFM, materials, and prototyping studio living in an isolated slide-out drawer ([rd-co-engineer.md](rd-co-engineer.md)). Employs automated gap triage, native `web_search`, `recall_invention`, and an "Adopt & Edit" bridge to turn low scores into confirmed specs. Conversations persist in `rd_messages`.
- **Invention Handoff Brief & PDF Export.** Audience-aware brief builder (`Patent Attorney`, `Manufacturer / RFQ`, `Full Dossier`) compiling confirmed specs, multi-view sketches, Google Patents links, R&D specs, and optional inventor Q&A (with optional `muse-ember-1.0` drafting) into a print-ready PDF sheet ([handoff-export.md](handoff-export.md)).
- **Usage ledger.** Logs model id, input tokens, cached tokens, output tokens, and reasoning tokens from every `muse-ember-1.0` response and computes real USD spend.

## Cache-safe packet assembly

Every `muse-ember-1.0` call on `POST /v1/responses` follows the same ordering so repeated turns hit cached input pricing (`$0.004/M` vs. `$0.10/M`):

| Position | Contents | Cache behavior |
| --- | --- | --- |
| **1. Front prefix** | Static instructions + Reasoning Anchor Protocol + deterministic **Identity Frame** (all `Confirmed` entries in `Concept & mechanism`, `How it differs / Not this`, and `Key constraints` for this `invention_id`). | Cached across turns until `spec_version` changes. |
| **2. Dynamic guardrails** | Hybrid-retrieved `<invention_guardrails>` (`0.70 * sqlite-vec + 0.30 * FTS5`): up to 3 active `drift_correction` / `rejection` / `distinction` guards + up to 2 `rationale` / `video_grounding` anchors. | Per-turn, after cache boundary. |
| **3. Step context & chat** | Sourced patent or `comparison_cards` records (when running Viability Verdict steps), 3-turn verbatim chat tail + up to 3 retrieved exchanges, and the current ask. | Per-turn, after cache boundary. |

## How the Viability Investigation lines up

Running **`Viability Verdict`** executes a disciplined sequence where each step sharpens the next instead of letting Ember guess from an empty prompt:

1. **Patent Check** runs first against Google Patents (via SerpApi), anchoring the mechanical neighborhood and recording key `distinction` forks.
2. **Real Need vs. Market Bloat** uses those patent terms + the Confirmed Spec to run Ember `web_search` (plus any inventor-supplied URLs), keeping only verified-URL products in `comparison_cards` and separating functional overlap from an honest bloat-vs-meaningful-need verdict.
3. **Ease of Bringing to Market & Likely Troubles** evaluates build difficulty, realistic market routes, and concrete engineering/cost traps for *this* mechanism (using `video_grounding` and `rejection` guards).
4. **Who Actually Needs It** locks onto the spec's real user, adoption friction, and directional demand signals from sourced neighbor products.
5. **Score + Skeptical Challenge Pass** scores the 8 criteria from the gathered evidence, runs a second `muse-ember-1.0` Challenge Pass armed with `drift_correction`, `rejection`, and `unverified_assumptions`, and computes the final Potential Score + Confidence in Python.

Individual cards can also be refreshed after editing the spec or adding a competitor URL.

## Model boundary and budget

- **Model:** `muse-ember-1.0` only, called via `POST /v1/responses` with `include: ["reasoning.encrypted_content"]`.
- **Mid-reasoning recall:** `recall_invention` runs inside Ember's reasoning loop (max 3 per turn), replaying `encrypted_content` with local SQLite hits or an explicit miss, and rendering the Recall Pause beat in chat.
- **200K input ceiling:** Requests stay at or under 200K input tokens to avoid long-context rates.
- **Spend formula:**
  `cost = (input_tokens - cached_tokens) * $0.10 / 1,000,000 + cached_tokens * $0.004 / 1,000,000 + output_tokens * $0.50 / 1,000,000`
  Reasoning tokens are already included inside `output_tokens` for billing and stored separately for the hackathon trace. Missing usage counts stay `unknown` (marking the total incomplete rather than guessing). Through December 2, 2026 at 9:00 PM ET, the app displays a `$8` spend warning without blocking calls.

## Build order

Detailed phases and exit gates live in [implementation-plan.md](implementation-plan.md):

1. Clean Phase 0 leftovers, SQLite schema, left rail + empty/populated list, and the 2-view invention shell (`Define & Show` and `Viability Verdict`) + `Settings`.
2. Live `POST /v1/responses` Ember service, usage ledger + `$8` warning, 4-block Live Spec inline controls, and Invention Memory (`sqlite-vec` + `FTS5` + `recall_invention`).
3. Draw-first sketch board + spoken walkthrough recorder, `ffmpeg` silence/stillness cutter, `input_tokens` check, and Ember video watch into inline Spec proposals.
4. Viability Investigation pipeline: Google Patents check, `web_search` Real Need vs. Market Bloat, Ease to Market & Likely Troubles, Who Needs It, and the two-pass Challenged Viability Score.
5. Portfolio Relative Ranking & Macro Strategy Advisor: zero-token SQLite dossiers, neighborhood calibration, and macro portfolio chat.
6. R&D Co-Engineer Workshop (Brain 3): slide-out engineering studio, automated gap triage, `web_search` + `recall_invention` tooling, and "Adopt & Edit" proposal bridge.
7. Invention Handoff Brief & Print-Ready PDF Export: audience presets, confirmed-only SQLite brief assembly, optional Q&A with Ember drafting, and `@media print` Save-as-PDF sheet.
8. Camera-ready visual polish, full multi-invention live run, usage reconciliation, and <=3-minute contest recording.
