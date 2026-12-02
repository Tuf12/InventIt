# InventIt implementation plan

This plan builds the streamlined working app defined in [structure.md](structure.md), [screens.md](screens.md), and the feature docs: an invention list and a clean **two-view workspace per invention**—**`Define & Show`** (draw-first walkthrough video + persistent chat + compact 4-block Live Spec + mid-reasoning recall) and **`Viability Verdict`** (Google Patents via SerpApi, Real Need vs. Market Bloat, Ease of Bringing to Market & Likely Troubles, Who Needs It, and the two-pass Challenged Potential Score).

The app starts empty with no seeded sample invention and no mock mode. Submission for the Meta Muse Ember Hackathon is due **December 2, 2026 at 9:00 PM ET / 8:00 PM CT** ([contest.md](contest.md)).

## Locked decisions

- **Two-view navigation (no double sidebars).** Clicking an invention in the left rail opens it with a two-stage top switcher: **`Define & Show`** and **`Viability Verdict`**. There is no nested rail submenu and no separate multi-tab wiki.
- **Compact Live Spec ("What Ember Understands").** Four inline blocks beside the chat—`Concept & mechanism`, `How it differs / Not this`, `Key constraints`, and `Rejected paths`—with one-click **Accept**, **Reject**, and **Edit** ([invention-spec.md](invention-spec.md)).
- **Draw first, then record walkthrough (`Show the idea`).** The inventor sketches first on optional sheet views (`Perspective`, `Front`, `Side`, `Top`, `How it moves`) with the mic off and no clock pressure, then clicks **Record explanation** to narrate and point over the finished drawings—or uploads an existing video ([show-the-idea.md](show-the-idea.md)). `ffmpeg` trims silence and static stretches, scales frames down, drops unchanged frames, checks `POST /v1/responses/input_tokens` (`<= 200K`), and sends the MP4 to `muse-ember-1.0`. No video-generation API.
- **Invention memory and recall.** Local SQLite hybrid store (`sqlite-vec` + `FTS5` with Ollama `nomic-embed-text`) holding `distinction`, `rejection`, `drift_correction`, `rationale`, and `video_grounding`, plus isolated `comparison_cards` ([invention-memory.md](invention-memory.md)). On `POST /v1/responses` (`include: ["reasoning.encrypted_content"]`), `recall_invention` runs inside Ember's reasoning loop (max 3 per turn), replays `encrypted_content`, and renders a visible Recall Pause in chat.
- **Guided Viability Verdict.** Patent closeness comes from Google Patents via SerpApi (`SERPAPI_API_KEY`). Existing-product discovery (Real Need vs. Market Bloat) uses Ember's built-in `web_search` plus URLs the inventor adds/removes ([viability-verdict.md](viability-verdict.md)). Candidates without a verified URL are discarded.
- **Spend & live calls.** Every call is a live `muse-ember-1.0` request logged from returned token counts. Missing `MODEL_API_KEY` shows a clear error without fabricating output. Through **December 2, 2026 at 9:00 PM ET**, a non-blocking warning appears across the app once computed spend reaches `$8` (staying safely under the `$10` disqualification cap).

## Product invariants

1. Every invention owns its chat, spec entries, walkthrough video assets, memory items, comparison cards, viability verdict sections, assessments, and usage rows (`invention_id` scoped on every read/write).
2. Confirmed Spec entries change only when the inventor writes/edits them or clicks **Accept** on an inline proposal. Rejecting a proposal leaves the Confirmed Spec untouched and writes an active `rejection` guardrail.
3. Unaccepted Ember proposals are never indexed into Invention Memory as truth. Editing or replacing a Spec entry automatically marks its prior `rationale` / `video_grounding` rows `superseded`.
4. External patent and product claims require a real source (patent publication number or verified URL). Unsourced claims stay unknown.
5. Each Ember response (including each `recall_invention` continuation) records model id, input tokens, cached tokens, output tokens, and reasoning tokens. Missing counts stay `unknown` and mark the dollar total incomplete rather than guessing.
6. Missing keys, missing `ffmpeg`, or offline Ollama embeddings explain their state clearly without fabricating data.

---

## Phases

### Phase 0 — Clean runtime baseline

**Target: Immediate cleanup pass.**

- Remove leftover mock mode, video-generation settings, eBay settings, `DEMO_INVENTION`, and `INVENTIT_BUDGET_USD` hard-stop leftovers from `inventit/`, replacing with `INVENTIT_SPEND_WARN_USD=8.0`.
- Verify `/health` reports `MODEL_API_KEY` presence, `SERPAPI_API_KEY` presence, `ffmpeg` (libx264 + AAC) availability, and local Ollama `nomic-embed-text` reachability.
- Confirm empty starting state and live `POST /v1/responses` probe.

**Exit gate**
- Server starts cleanly on `127.0.0.1:8787`, `/health` has zero mock/eBay/video-gen leftovers, and missing-key states report honestly.

### Phase 1 — Database schema & two-view app shell

**Target: November 29.**

- SQLite migrations creating `inventions`, `messages`, `spec_entries`, `memory_items`, `vec_memory_items` (`sqlite-vec`), `fts_memory_items` (`FTS5`), `comparison_cards`, `vec_conversation_turns`, `video_assets`, `verdict_reports`, `assessments`, and `usage_events`.
- Camera-ready UI shell ([screens.md](screens.md)): left rail (`All inventions`, invention rows with scores, spend meter + `$8` banner, `Settings`), purposeful empty list with 1-sentence creation flow, and the open-invention header switching cleanly between **`Define & Show`** and **`Viability Verdict`**.

**Exit gate**
- Creating two inventions, reloading the server, and switching between them isolates every view and state cleanly.

### Phase 2 — Live Ember `/v1/responses`, Live Spec, and Invention Memory

**Target: November 29–30.**

- Server-side `muse-ember-1.0` client on `POST /v1/responses` with `include: ["reasoning.encrypted_content"]`, usage ledger calculation, and `$8` contest-window warning.
- Cache-safe prompt builder ([invention-memory.md](invention-memory.md)): static Reasoning Anchor Protocol + Confirmed Spec Identity Frame at the front; hybrid `sqlite-vec` + `FTS5` `<invention_guardrails>` + chat tail + current ask after the cache boundary.
- `recall_invention(query, scope)` tool loop (max 3 per turn, `encrypted_content` replay, explicit `NO_RECORD_IN_INVENTION` miss, visible Recall Pause beat in chat, fallback stripping of any literal `<recall>` tags).
- Structured turn parsing (`concept_lock`, `reply`, `spec_proposals`, `inventor_stated_guards`) and deterministic zero-token memory sync on inline **Accept**, **Reject**, **Edit**, and **Delete** across the 4-block Live Spec (`Concept & mechanism`, `How it differs / Not this`, `Key constraints`, `Rejected paths`).

**Exit gate**
- Live chat turns persist and log real cached/uncached/output/reasoning token costs.
- Inline Spec Accept/Reject/Edit updates `spec_version`, writes `rationale` or `rejection` rows, and supersedes replaced `rationale` rows.
- Live `recall_invention` pauses show in the thread, isolate strictly by `invention_id`, and replay `reasoning.encrypted_content`.

### Phase 3 — `Show the idea`: Draw first, record walkthrough, `ffmpeg` cut, Ember watch

**Target: November 30.**

- Multi-view sketch canvas (`Perspective`, `Front`, `Side`, `Top`, `How it moves`) with pen, line, arrow, and eraser—draw freely with mic off.
- **Record explanation** mode capturing audio + live pointer/callout overlay and view switches over the finished drawings (plus MP4/video upload path), with preview and re-record explanation without wiping drawings.
- `ffmpeg` pipeline: convert to MP4 if needed, strip silence and static stretches, scale down, reduce frame rate to visual changes, and verify `POST /v1/responses/input_tokens` stays `<= 200K`.
- Send edited MP4 to `muse-ember-1.0`; display clip in chat, land takeaways as inline `Proposed` items on the Live Spec, and index `video_grounding` anchors when accepted (retiring unaccepted proposals on a new take).

**Exit gate**
- Both an in-app draw-then-explain take and an uploaded video produce a trimmed MP4, pass `input_tokens` check, and return inline Spec proposals from Ember.

### Phase 4 — Guided `Viability Verdict` & Challenged Score

**Target: November 30–December 1.**

- **Patent Check:** Google Patents via SerpApi query (or MCP tool) from Confirmed Spec + distinctions; trimmed records saved in `comparison_cards` with working public Google Patents links; Ember closeness & mechanical-fork analysis + `distinction` guard distillation.
- **Real Need vs. Market Bloat:** Ember `web_search` + inventor URL add/remove; verified-URL enforcement; functional overlap vs. lookalikes + candid bloat-vs-meaningful-need verdict.
- **Ease to Market & Likely Troubles + Who Needs It:** Structured evaluation of build difficulty, realistic paths to market, concrete engineering/cost/adoption troubles (incorporating `concept_lock` unknowns), target buyer lock, and directional demand signals.
- **Two-pass Viability Score ([rating.md](rating.md)):** Pass 1 criterion scoring + Pass 2 skeptical `muse-ember-1.0` Challenge Pass (armed with `drift_correction`, `rejection`, and `unverified_assumptions`); deterministic Python calculation of Potential Score (`0–100`) and Confidence (`%` + `Preliminary` mark); score delta tracking; criterion dispute button and **Discuss in Chat →** jumps; list-wide check runner.

**Exit gate**
- Running **Viability Investigation** populates all five `Viability Verdict` cards with working patent and product URLs, honest unknown handling, and verified score/confidence math, and updates the `All inventions` comparison list.

### Phase 5 — Portfolio Relative Ranking & Cross-Invention Strategy

**Target: December 1.**

- Deterministic zero-token dossier capsule builder extracting compact summary briefs (~150–200 tokens per invention) from SQLite (`spec_entries`, `comparison_cards`, `verdict_reports`, `assessments`).
- Neighborhood & cohort calibration engine: compare items in score bands (±7 points) or user cohorts, sending dossiers to `muse-ember-1.0` to adjust relative rank based on execution friction (tooling, FCC/regulatory, patent congestion, incumbent moats) without overwriting objective criteria scores.
- Portfolio Strategy Advisor chat endpoint on `POST /v1/responses` with `muse-ember-1.0`: macro-level questions (*"I have $3,000 and 10 hours a week, which of my 3 vetted ideas should I build first?"*) under strict token limits (<1,500 input tokens).
- UI additions on `All Inventions`: toggle between Card Grid and Stack-Rank Leaderboard (rank deltas, patent freedom, build complexity, market crowding, top advantage vs. primary risk), plus interactive Portfolio Advisor drawer.

**Exit gate**
- Comparing two scored inventions (e.g., Bluetooth Walkie Talkie vs. Freeze Tag Game) produces an Ember-calibrated rank adjustment with plain-English execution rationales, and Portfolio Chat answers multi-invention strategy queries under 2K tokens per turn.

### Phase 6 — R&D Co-Engineer Workshop (Brain 3 — Closed-Loop Design & Dial-In)

**Target: December 1–2.**

Phase 6 introduces **Brain 3 (The R&D Co-Engineer)**—an inventive DFM and prototyping partner that collaborates with the inventor to resolve the technical and commercial weaknesses flagged by the Viability Verdict ([rd-co-engineer.md](rd-co-engineer.md)). To ensure reliable execution and incremental verification, Phase 6 is divided into three focused chunks:

#### Chunk 6A: Backend Foundation & Engine (Schema, Prompts, Triage & Chat APIs)
- **Database schema & migration:** Add `006_rd_engineer.sql` creating the `rd_messages` table (`id`, `invention_id`, `role`, `content`, `options_json`, `metadata_json`, `created_at`) scoped by `invention_id` with indexing, completely separated from Brain 1's `messages` table.
- **R&D Co-Engineer orchestration engine (`inventit/engineer.py`):**
  - System prompt for Senior R&D Mechanical Engineer, Materials & DFM Consultant.
  - JSON schema returning conversational prose plus discrete, comparative engineering `options` (`option_id`, `title`, `description`, `materials`, `dimensions`, `dfm_process`, `unit_cost_estimate`, `patent_avoidance`, `target_spec_block`).
  - Tool integration: native `web_search` (`search_context_size: "medium"`) for standard dimensions and resin/machining specs + `recall_invention` to respect active constraints and ruled-out paths.
  - Context window management: 8-turn verbatim tail (4 full turns) + up to 3 hybrid-retrieved older turns via `nomic-embed-text` embeddings, keeping input tokens lean (<1,800 tokens/turn).
- **Automated Gap Triage Scanner (`inventit/engineer.py`):**
  - Logic to inspect the latest SQLite assessment and return high-impact gap summaries for criteria $< 7$ or null, `critical_unknown`, `biggest_risk`, and close patents from Step 1.
- **FastAPI Endpoints (`inventit/app.py`):**
  - `GET /api/inventions/{id}/rd/triage`: Returns active action chips/gaps for the invention.
  - `GET /api/inventions/{id}/rd/messages`: Fetches R&D conversation history.
  - `POST /api/inventions/{id}/rd/chat`: Runs an R&D turn with `web_search` and `recall_invention`.
  - `POST /api/inventions/{id}/rd/adopt`: Staging endpoint to convert an option directly into a `spec_entries` proposal.

*Exit Gate 6A:* Server boots migration cleanly; calling `/api/inventions/{id}/rd/triage` returns detected gaps for an existing scored invention; running a test turn on `/api/inventions/{id}/rd/chat` returns grounded option cards with token usage logged in SQLite.

#### Chunk 6B: Slide-Out Drawer UI & Interactive Chat
- **Slide-out drawer shell:** Add slide-out drawer DOM to `index.html` and styles to `styles.css` (mirroring the low-friction Portfolio Advisor pattern), accessible across both `Define & Show` and `Viability Verdict` views.
- **Header & Gap Triage Bar:** Render the drawer header with invention scope and clickable **Action Chips** (e.g. `[🔴 Solve: Feasibility (Missing Material)]`, `[🟠 Dial In: Airflow Seal]`) populated dynamically from the triage API.
- **Contextual launch triggers:** Add `[⚡ Dial in with Co-Engineer]` launch buttons directly to Scorecard criteria cards, Decision Pillar boxes, and Deep Dive competitor/patent cards.
- **Chat thread & composer:** Responsive message thread displaying R&D exchanges, recall pauses, web search grounding badges, and a freeform composer with quick-prompt chips.

*Exit Gate 6B:* Clicking any contextual button or topbar icon slides the drawer open pre-seeded with the target problem; clicking a triage action chip triggers an R&D turn; conversation renders smoothly with live status feedback.

#### Chunk 6C: The "Adopt & Edit" Bridge & Full Loop Verification
- **Comparative Option Cards UI:** Render structured option cards inside the chat thread displaying materials, standard dimensions, DFM estimates, and patent avoidance notes.
- **"Adopt & Edit" controls:**
  - `[⚡ Adopt to Live Spec]` button: One-click stages the option as a pending proposal in `spec_entries`.
  - `[✎ Edit & Adopt]` button: In-drawer form allowing the inventor to tweak numbers or text (e.g. adjust wall thickness or resin grade) before staging.
- **Live Spec synchronization:** Staged proposals immediately reflect in the Live Spec panel ("What Ember Understands") with the existing **Accept**, **Reject**, and **Edit** controls. Brain 1 anchors accepted options into hybrid memory.
- **Full Closed-Loop Verification:**
  - Run the loop on an invention with low feasibility/material scores (e.g. flooring vent blocker).
  - Triage highlights missing thermal material $\rightarrow$ Brain 3 proposes high-temp UL 94 V-0 ABS $\rightarrow$ Inventor adopts $\rightarrow$ Spec accepts $\rightarrow$ Re-run Viability Verdict.
  - Verify that the Challenged Potential Score measurably increases with the newly confirmed engineering facts.

*Exit Gate 6C (PASSED):* End-to-end demonstration completed on the vent blocker (`inv_c6fb0fd88ce9`). Missing material and tooling gaps were triaged, Brain 3 proposed heat-stabilized PP injection molding with concrete dimensions and tolerances, options were adopted and confirmed into Live Spec v31, and Step 5 re-scoring verified that the Potential Score increased from 53.3 to 54.4 with Differentiation and Practical Advantage raised.

### Phase 7 — Invention Handoff Brief & PDF Export

**Target: December 2.**

Phase 7 turns an invention's confirmed Live Spec, multi-view sketches, Google Patents prior-art comparisons, R&D engineering parameters, and optional Q&A into a shareable, print-ready PDF brief for a patent attorney, contract manufacturer / machine shop, or partner ([handoff-export.md](handoff-export.md)).

- **Schema & persistence (`007_handoff_export.sql` + `inventit/export.py`):**
  - Store saved per-invention handoff Q&A drafts and audience preset preferences (`export_briefs` table keyed by `(invention_id, preset)`), strictly isolated by `invention_id`.
  - Deterministic zero-token brief assembler (`build_handoff_brief`) compiling confirmed-only `spec_entries` (excluding pending `proposed` items), non-empty sketch views from `video_assets` (`SKETCH_SHEET_SENTINEL`), `comparison_cards` (Google Patents + verified product URLs), `verdict_reports`, `assessments`, and adopted/confirmed engineering details.
- **Grounded "Draft with Ember" Q&A assist (`inventit/export.py` + FastAPI routes):**
  - `GET /api/inventions/{id}/export/brief`: Returns the assembled SQLite brief + saved optional Q&A answers for the chosen audience preset (`patent_attorney`, `manufacturer`, `full_dossier`).
  - `PUT /api/inventions/{id}/export/answers`: Saves the inventor's edited optional answers (any skipped question stays blank and is omitted from print).
  - `POST /api/inventions/{id}/export/draft`: Calls `muse-ember-1.0` on `POST /v1/responses` to draft answers for selected optional questions strictly from Confirmed Spec, prior-art forks, and R&D context—flagging personal/legal unknowns (dates, names, budgets) as `"Needs your input"` without hallucinating and logging token usage to `usage_events`.
- **Export Modal & Print-Ready PDF Sheet (`inventit/static/`):**
  - Topbar **`Export PDF`** trigger in the open-invention header.
  - Audience preset selector (`Patent Attorney Disclosure`, `Manufacturer / Prototype RFQ`, `Full Invention Dossier`) with per-section checkboxes (so internal viability scores or rejected paths can be hidden when sending an RFQ).
  - Optional Q&A form with per-field **`Draft with Ember`** and **`Pre-fill Suggestions with Ember`** actions.
  - Dedicated print-ready brief view (`@page` + `@media print` CSS + `window.print()`) rendering vector multi-view sketches, structured spec blocks, clickable Google Patents links, and answered Q&A cleanly to PDF with zero extra Python dependencies.

**Exit gate**
- Opening **Export PDF** on a vetted invention auto-populates confirmed spec, sketches, and patent links at $0 LLM cost; skipping all optional questions exports cleanly; clicking **Draft with Ember** populates grounded technical drafts (never inventing personal dates/names) with usage logged; and **Save as PDF / Print** produces a clean multi-section PDF with internal app chrome hidden.

### Phase 8 — Recording polish & hackathon submission

**Target: December 2 (well ahead of 9:00 PM ET / 8:00 PM CT).**

- Run end-to-end across at least two real inventions to verify isolation, visual clarity on camera, and total spend well under `$10`.
- Reconcile local usage ledger against `https://dev.meta.ai/usage`.
- Finalize public GitHub repo (no secrets), README setup guide, usage screenshot, prompt/token trace, and the `<= 3 minute` demo video.

---

## Critical path

```text
Phase 0: Clean runtime & health checks
   ↓
Phase 1: SQLite schema + left rail + 2-view shell (Define & Show / Viability Verdict)
   ↓
Phase 2: Live /v1/responses + usage ledger + 4-block Live Spec + Invention Memory
   ↓
Phase 3: Draw-first sketch studio + walkthrough recorder + ffmpeg cut + Ember watch
   ↓
Phase 4: Viability Verdict pipeline (Patents → Bloat vs. Need → Market/Troubles → Challenged Score)
   ↓
Phase 5: Portfolio Relative Ranking & Cross-Invention Strategy (Dossiers → Cohorts → Macro Chat)
   ↓
Phase 6: R&D Co-Engineer Workshop (Brain 3 — Closed-Loop Design & Dial-In)
   ↓
Phase 7: Invention Handoff Brief & Print-Ready PDF Export (Optional Q&A + Ember Draft Assist)
   ↓
Phase 8: Camera polish, live multi-invention run, usage trace, <=3m contest video
```
