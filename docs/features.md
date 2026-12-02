# Features

InventIt helps an inventor figure out how viable an invention actually is—and whether it is worth pursuing over their other ideas.

First, InventIt builds an environment where `muse-ember-1.0` genuinely understands what is being built (**`Define & Show`**). Then it gathers real patent and market evidence to deliver a candid, structured assessment and score (**`Viability Verdict`**): *Are we fulfilling a meaningful need or just adding market bloat? How close are existing patents and products? How hard is this to manufacture and bring to market? What troubles will we run into, and who actually needs it?*

## Invention list & Portfolio relative ranking

Every invention under consideration lives in one list, opened one at a time so chat, sketches, spec, memory, and research never leak across ideas. Once viability checks run, the list shows each idea's **Potential Score**, **Confidence**, and **Preliminary** status.

Beyond isolated scores, the **Portfolio Stack-Rank & Strategy Advisor** ([portfolio-ranking.md](portfolio-ranking.md)) compares vetted inventions head-to-head using zero-token SQLite dossier capsules. Muse Ember calibrates relative rank across score bands (e.g. accounting for why a simpler low-overhead invention should outrank a patent-congested, regulatory-heavy device with similar isolated points) and answers macro-portfolio allocation questions without cross-contaminating individual invention specs.

## `Define & Show`: Teaching Ember the invention

### Show the idea (Draw first, then record walkthrough)

The invention usually does not exist yet, and showing it visually + verbally is the fastest way to get an AI off generic assumptions. Recording video *while* trying to draw creates hesitant, messy clips; instead, the inventor **draws first at their own pace** across optional patent-style views (`Perspective`, `Front`, `Side`, `Top`, `How it moves`), and **then records a crisp spoken walkthrough** pointing through the finished views—or uploads a video they already made. `ffmpeg` strips silence, dead stretches, excess resolution, and unchanged frames while keeping the voiceover intact. There is no footage-generation service and no video API key.

Muse Ember watches the edited MP4 and proposes updates directly onto the live spec. Other cheap frontier models also accept video—Gemini 2.5 Flash-Lite at the same list input price, and Qwen3.7 Flash below it—with Qwen especially strong on some agentic video suites (AgentVQA). Measured composite and document scores still favor Ember for narrated sketch clips plus downstream agent work (AA Intelligence Index, PerceptionBench, GDP.pdf); see the comparison table in [MuseEmber.md](../MuseEmber.md). Haiku and Luna at Ember’s price read photos and PDFs, not native video.

The full writeup is [show-the-idea.md](show-the-idea.md).

### Persistent invention chat

Each invention has one continuous conversation with Muse Ember. Discussing the sketch, answering clarifying questions, challenging a patent comparison, or rethinking a troublesome part all happen in this thread. The inventor sees the whole history; each Ember turn receives a cache-safe spec prefix, targeted guardrails, and a short verbatim chat tail plus retrieved older exchanges.

### Live invention spec ("What Ember understands")

Right beside the chat sits a compact four-block spec—**Concept & mechanism**, **How it differs / Not this**, **Key constraints**, and **Rejected paths**—replacing a sprawling multi-tab wiki. Ember's takeaways appear inline as **Proposed** items with one-click **Accept**, **Reject**, and **Edit** controls. Only **Confirmed** items become ground truth for viability checks.

The full writeup is [invention-spec.md](invention-spec.md).

### Invention memory & mid-reasoning recall

Left alone, an LLM drifts toward the nearest familiar product in its training weights. Invention memory ([invention-memory.md](invention-memory.md)) stores five per-invention record kinds in local SQLite (`sqlite-vec` + `FTS5` with Ollama `nomic-embed-text`): `distinction`, `rejection`, `drift_correction`, `rationale`, and `video_grounding`.

The Confirmed Spec sits at the front of every request so the prefix caches; targeted guardrails follow. Inside reasoning on `POST /v1/responses`, Ember calls `recall_invention` before guessing a part, constraint, or buyer—pausing the turn, searching only this `invention_id`, replaying `reasoning.encrypted_content` with the result (or an explicit miss), and showing that Recall Pause beat in the thread. Accepted/edited/rejected spec items sync memory deterministically at zero extra LLM cost, and unaccepted proposals are never indexed as truth.

---

## `Viability Verdict`: Deciding whether to pursue it

Once the spec captures the idea, running the **Viability Investigation** gathers outside evidence and produces a structured, candid readout:

### Patent closeness (Google Patents via SerpApi)

Queries Google Patents via SerpApi—never ungrounded `web_search` guesses—for real patent publications, compares them against the Confirmed Spec and Invention Memory, names exact publication numbers and mechanical forks, and links straight to each public Google Patents page. See [patent-search.md](patent-search.md).

### Real need vs. market bloat

Aimed by the patent neighborhood and the Confirmed Spec, Ember uses built-in `web_search` (plus any URLs the inventor adds) to find real existing products. Candidates without a verified URL are discarded. Ember separates **functional overlap vs. lookalikes** from a candid **Real Need vs. Market Bloat** verdict: does a cheap product already solve 95% of this pain, or is there a meaningful gap? See [viability-verdict.md](viability-verdict.md).

### Ease of bringing to market & likely troubles

Evaluates the actual mechanism shown in the spec and walkthrough video (not a neighbor product's shell) across three practical questions: **how hard it is to build/manufacture**, **realistic paths to market** (small batch, kit, shop partner, licensing), and **likely troubles & engineering/cost traps** the inventor will hit. See [viability-verdict.md](viability-verdict.md).

### Who actually needs it & demand reality

Identifies **who truly needs this invention** (resisting lookalike-buyer substitution), highlights **adoption friction**, and reads competitor pricing and review volume as an honest directional signal rather than a fake headcount. See [viability-verdict.md](viability-verdict.md).

### Challenged viability score & verdict

Calculates a `0–100` **Potential Score** and separate **Evidence Confidence** across eight weighted criteria ([rating.md](rating.md)), leaving unsupported criteria blank instead of guessing. A second skeptical `muse-ember-1.0` **Challenge Pass** audits Pass 1 against `drift_correction`, `rejection`, and unverified assumptions before finalizing the score, pursuit takeaway, strongest advantage, biggest risk, critical unknown, and next action.

---

## `R&D Workshop`: Dialing in the Engineering (Brain 3)

The Viability Verdict often exposes critical technical gaps—unspecified materials, unknown dimensions, unverified manufacturing methods, and close patent overlaps. While Brain 1 anchors the spec and Brain 2 audits it, **Brain 3 (The R&D Co-Engineer)** acts as an inventive Design-for-Manufacturing (DFM) and prototyping collaborator ([rd-co-engineer.md](rd-co-engineer.md)).

### The Tri-Brain Closed Reinforcement Loop

InventIt operates across three coordinated AI personalities:
1. **Brain 1: The Anchor & Scribe** (`chat.py` & `video_watch.py`) — Locks the concept, resists lookalikes, stages Live Spec proposals, and anchors confirmed facts into SQLite hybrid memory.
2. **Brain 2: The Skeptical Judge** (`verdict.py`) — Audits viability with zero optimism bias, scores criteria ($0–10$), and uncovers critical unknowns and risks.
3. **Brain 3: The R&D Co-Engineer** (`engineer.py`) — Brainstorms engineering solutions, calculates trade-offs, specifies standard dimensions, and formulates design-arounds.

Together they form a closed reinforcement loop: **Diagnose (Judge) → Solve & Dial In (Co-Engineer) → Adopt & Edit → Commit to Spec (Scribe) → Re-evaluate (Judge)**.

### Slide-out R&D Workshop Drawer

Accessible via the workspace header or contextual triggers on the Scorecard and Deep Dive cards (`[⚡ Dial in with Co-Engineer]`), the R&D Drawer provides:
- **Automated Verdict Gap Triage:** Scans SQLite for unscored/low criteria ($<7$), critical unknowns, biggest risks, and close patents, presenting them as clickable **Action Chips** (e.g. `[🔴 Solve: Feasibility (Missing Material)]`).
- **Real-World & Memory Grounding:** Employs native `web_search` for standard dimensions (e.g. standard HVAC register openings, fastener pitches) and resin thermal specs, while querying `recall_invention` to strictly respect previously ruled-out paths.
- **The "Adopt & Edit" Option Bridge:** Delivers structured comparative **Option Cards** (materials, tolerances, DFM processes, tooling costs, and patent avoidance) with **`[⚡ Adopt to Live Spec]`** and **`[✎ Edit & Adopt]`** action buttons. Adopted options stage safely into the Live Spec for final review.
- **Data Isolation & 8-Turn History:** Conversations live in a dedicated `rd_messages` table with an 8-turn verbatim tail plus semantic retrieval, keeping discussions deep yet token-lean (<1,800 tokens/turn).

---

## `Export PDF`: Invention Handoff Brief

When an invention is ready to take outside the app—to a patent attorney, a machine shop / contract manufacturer, or a partner—**Export PDF** ([handoff-export.md](handoff-export.md)) compiles confirmed SQLite records into a clean, print-ready brief (`@media print` → Save as PDF) with zero extra PDF library dependencies:
- **Audience Presets & Toggles:** Choose **Patent Attorney Disclosure**, **Manufacturer / Prototype RFQ**, or **Full Invention Dossier**, with checkboxes to hide internal viability scores or rejected paths when sharing externally.
- **Auto-Populated Ground Truth:** Pulls confirmed-only `spec_entries` (never unaccepted proposals), multi-view sketches, clickable Google Patents cards, and adopted R&D DFM parameters at $0 LLM cost.
- **Optional Q&A + Draft with Ember:** Answer or skip audience-specific follow-up questions (e.g., conception/disclosure dates, target batch volume, core point of novelty), with **`Draft with Ember`** available to synthesize grounded suggestions from existing project facts without fabricating personal or legal details.

---

## Out of scope for the product

- Decorative analytics chart dashboards with no grounded spec or evidence workflow.
- Mixing two inventions in one chat or memory scope.
- Headless browser scraping or extra third-party retail/search APIs.
- Medical, nutrition, hiring, education-coach, personality, or sports-coach advice.
- Any model other than `muse-ember-1.0` on a user-facing step.
