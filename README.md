# InventIt

**Turn raw notebook inventions into locked engineering specs, candid patent & market verdicts, closed-loop DFM designs, and handoff-ready briefs—without AI flattery or model drift.**

InventIt is a local-first invention workbench and portfolio triage studio built on **Meta Muse Ember (**`muse-ember-1.0`**)** via the Meta Model API (`POST /v1/responses`, `POST /v1/files`, and `POST /v1/responses/input_tokens`) for the **Meta Muse Ember Hackathon**.

### 🎬 Hackathon Demo Video

**[▶ Watch the 3-Minute InventIt Demo on YouTube (](https://youtu.be/B8d42SeMj2c)**`https://youtu.be/B8d42SeMj2c`**[)](https://youtu.be/B8d42SeMj2c)**

---

## Why InventIt Exists

Independent builders and solo inventors rarely have just one idea—they have a notebook full of them. Today, vetting those ideas forces a choice between two broken options:

1. **Spend thousands too early** on patent searches, CAD contractors, or shop prototypes before knowing if a `$12` product already solves 95% of the problem.
2. **Ask a standard AI chatbot**, which flatters weak ideas and suffers from **model drift**: because a true invention does not exist in training weights, a general LLM silently substitutes the nearest familiar product or patent archetype and evaluates *that* stand-in instead of what you actually designed.

InventIt solves both problems:

- It locks `muse-ember-1.0` onto **one strictly isolated invention at a time** using draw-first narrated video walkthroughs, a human-gated Live Spec, and mid-reasoning encrypted-state recall.
- Because `muse-ember-1.0` combines native multimodal perception, reasoning, built-in `web_search`, and `$0.004/M` cached input pricing (`$0.10/M` uncached input, `$0.50/M` output), InventIt can run full multi-step patent, market, DFM, and portfolio evaluations across **an entire notebook of inventions for pennies per idea**.

---

## Core Architecture & Features

### 1. The Tri-Brain Closed Engineering Loop

Instead of a single generic chat prompt, each invention workspace coordinates three specialized `muse-ember-1.0` roles around a shared, human-gated SQLite source of truth:

1. **Brain 1 — The Anchor & Scribe (**`Define & Show` **·** `inventit/chat.py`**,** `inventit/video_watch.py`**):** Watches your narrated sketch walkthrough, asks targeted engineering questions, resists lookalike substitution via a structured `concept_lock` self-check, and stages inline proposals onto the **Live Spec**.
2. **Brain 2 — The Skeptical Judge (**`Viability Verdict` **·** `inventit/verdict.py`**):** Audits the confirmed spec with zero optimism bias against real Google Patents publications and verified commercial products, running a two-pass **Challenged Viability Score**.
3. **Brain 3 — The R&D Co-Engineer (**`R&D Workshop Drawer` **·** `inventit/engineer.py`**):** Triages weaknesses exposed by the Verdict (missing resin grades, tolerances, DFM tooling, or close patent claims), searches real-world engineering specs, and proposes concrete **Option Cards** that stage straight back into the Live Spec so you can re-score and watch viability climb on earned engineering changes.

```text
Define & Show (Brain 1) ──► Viability Verdict (Brain 2) ──► Gap Triage & R&D Workshop (Brain 3)
        ▲                                                                  │
        └────────── Adopt & Confirm into Live Spec ◄───────────────────────┘
```

### 2. Epistemic Memory & Mid-Reasoning Encrypted Replay (Beyond Static "Story Bibles" or Basic RAG)

Standard apps try to stop LLM drift by stuffing a growing "story bible" into the system prompt (which busts prompt caching and mixes rejected ideas or competitor prior art with confirmed truth) or by watching visible text tokens *after* private chain-of-thought reasoning has already finished and drifted.

InventIt uses a three-layer architecture on Meta's **Responses API** ([docs/invention-memory.md](docs/invention-memory.md)):

- **Byte-Stable Cache Prefix (**`prompt_cache_key`**):** Static Reasoning Anchor rules plus the deterministic `<invention_identity>` frame (`Confirmed` spec entries only) sit at the front of every request, hitting Meta's **25× prompt cache discount (**`$0.004/M`**)** across turns until `spec_version` changes.
- **Human-Gated Contrastive Guardrails (**`sqlite-vec` **+** `FTS5`**):** Unaccepted AI guesses never enter memory. Only human `Accept`, `Edit`, `Reject`, or `Dispute` actions write per-invention records (`distinction`, `rejection`, `drift_correction`, `rationale`, `video_grounding`) at zero extra LLM cost, with superseded rationales retired automatically and a `+0.08` retrieval boost prioritizing negative boundaries (`drift_correction`, `rejection`, `distinction`).
- **Mid-Reasoning** `recall_invention` **+** `reasoning.encrypted_content` **Replay (**`inventit/adapters/ember.py`**):** Every call requests `include: ["reasoning.encrypted_content"]`. When `muse-ember-1.0` hits an uncertain mechanism detail, dimension, or rejected branch *inside its private reasoning loop*, it emits `recall_invention(query, scope)` (capped at 3 recalls/turn). InventIt queries only that `invention_id`'s hybrid SQLite vault and **replays the opaque** `reasoning.encrypted_content` **blob alongside the tool result**, allowing Ember to resume its exact private chain of thought—and surfacing a visible **Recall Pause** pill in the UI.

### 3. Draw-First Multi-View Sketch Studio & `ffmpeg` Walkthrough Pipeline

Recording video *while* trying to draw produces slow, hesitant footage. In `Define & Show` ([docs/show-the-idea.md](docs/show-the-idea.md)):

- Sketch freely first with the microphone off across five patent-style sheet views (`Perspective`, `Front`, `Side`, `Top`, `How it moves`).
- Click **Record explanation** to narrate and point over your finished drawings (supporting pause/resume multi-part takes), or upload an existing clip (`.mp4`, `.webm`, `.mov`, `.mkv`, `.m4v`).
- `ffmpeg` automatically strips silence and static stretches, downscales frames, verifies preflight token size via `POST /v1/responses/input_tokens` (`<= 200K` ceiling), uploads via `POST /v1/files`, and hands the compact MP4 natively to `muse-ember-1.0` to stage grounded spec proposals.
- *Model selection note:* Several low-cost frontier models accept native video alongside `muse-ember-1.0` (including Gemini 2.5 Flash-Lite and Qwen3.7 Flash, while Haiku 5.5 and GPT-6 Luna at similar text pricing take images/PDFs only; see [MuseEmber.md](MuseEmber.md)). InventIt standardizes on `muse-ember-1.0` end-to-end for composite perception + reasoning across narrated clips and downstream tool-calling turns.

### 4. Guided 5-Step `Viability Verdict` & Skeptical Challenge Pass

Running a **Viability Investigation** executes a disciplined evidence pipeline ([docs/viability-verdict.md](docs/viability-verdict.md), [docs/rating.md](docs/rating.md)):

1. **Patent Closeness (**`inventit/adapters/patent.py`**):** Queries real patent publications on **Google Patents via SerpApi** (never hallucinated patent numbers), links directly to public Google Patents pages, analyzes exact mechanical forks against the Confirmed Spec, and records `distinction` guardrails.
2. **Real Need vs. Market Bloat:** Uses Ember's built-in `web_search` (`web_search_call.results`) plus inventor-supplied URLs—strictly discarding any candidate without a verified URL—to separate lookalikes from true functional overlap and judge whether cheap existing gear already solves 95% of the job.
3. **Ease of Bringing to Market & Likely Troubles:** Evaluates manufacturing complexity, realistic go-to-market routes (small batch, kit, shop partner, licensing), and concrete engineering or certification traps.
4. **Who Actually Needs It:** Locks onto the real buyer, adoption friction, and directional pricing/demand signals from verified products.
5. **Two-Pass Challenged Score (**`0–100` **Potential + Evidence Confidence):** Pass 1 scores 8 weighted criteria (leaving unsupported criteria `null` rather than guessing); Pass 2 runs an adversarial `muse-ember-1.0` **Challenge Pass** armed with `drift_correction`, `rejection`, and `unverified_assumptions` before deterministic Python math computes the final score, delta, and confidence. Any benchmark mismatch can be challenged via **Dispute** or **Discuss in Chat →**.

### 5. Portfolio Stack-Rank & Macro Strategy Advisor

Evaluating ideas in isolation isn't enough when choosing where to spend scarce nights, weekends, and prototype dollars ([docs/portfolio-ranking.md](docs/portfolio-ranking.md)):

- **Zero-Token SQLite Dossier Capsules:** Compiles compact (~150–200 token) briefs per vetted invention from confirmed SQLite state without reading private chat histories or mutating individual specs.
- **Cohort & Neighborhood Calibration (**`inventit/portfolio.py`**):** Compares inventions head-to-head across incumbent price floors, regulatory/FCC/UL gates, patent crowding, and prototype-to-first-dollar friction (`±15` priority adjustment) in both Card Grid and **Stack-Rank Leaderboard** views.
- **Portfolio Strategy Advisor Drawer:** Answers cross-portfolio allocation questions (*"I have $3,000 and 10 hours a week—which of my vetted ideas should I prototype first?"*) under `<1,500` input tokens per turn.

### 6. Invention Handoff Brief & Pure-Python PDF Export

When an idea survives the gauntlet and is ready for the real world, **Export PDF** ([docs/handoff-export.md](docs/handoff-export.md)) packages confirmed SQLite records at `$0` baseline LLM cost:

- **Three Audience Presets + Section Toggles:** `Patent Attorney Disclosure`, `Manufacturer / Prototype RFQ`, and `Full Invention Dossier`, with checkboxes to hide internal scores or rejected paths when sharing externally.
- **Optional Q&A + Grounded** `Draft with Ember` **Assist:** Synthesizes technical drafts strictly from confirmed spec, prior-art forks, and R&D decisions while explicitly marking personal/legal unknowns (dates, names, budgets) as `"Needs your input"`.
- **Dual Export Engine (**`inventit/pdf_writer.py`**):** Downloads a multi-page US Letter PDF directly from a zero-dependency pure-Python PDF 1.4 writer (complete with embedded `/DCTDecode` JPEG multi-view sketches, tables, shaded callouts, and clickable `/URI` patent/competitor links) or prints cleanly via `@media print` CSS.

### 7. Live Token & Dollar Usage Ledger

Every `muse-ember-1.0` response—across chat, mid-reasoning `recall_invention` continuations, video watch, patent/market steps, Challenge Pass, R&D Co-Engineer turns, portfolio calibration, and export drafting—is logged in SQLite `usage_events` with exact `response_id`, `step_kind`, `input_tokens`, `cached_tokens`, `output_tokens`, and `reasoning_tokens`:

```text
cost_usd = (input_tokens - cached_tokens) * $0.10 / 1M
         + cached_tokens                  * $0.004 / 1M
         + output_tokens                  * $0.50 / 1M
```

*(Reasoning tokens are billed inside* `output_tokens` *and tracked separately for complete trace transparency.)* Through the contest window, the UI surfaces a live Usage Ledger modal and warns at `$8.00` to keep experimentation safely inside the `$10.00` hackathon credit cap.

---

## Running Locally

### Prerequisites

- **Python 3.12+**
- `ffmpeg` **+** `ffprobe` on `PATH` (with `libx264` and `aac` for walkthrough video trimming; verified automatically at `/health`)
- `MODEL_API_KEY` from the [Meta Model API](https://developer.meta.com/ai/products/meta-model-api/) (every AI call is a live `muse-ember-1.0` request; there is no mock mode)
- `SERPAPI_API_KEY` *(required for Step 1 Google Patents search; create at [serpapi.com](https://serpapi.com))*
- **- Invention Memory: Powered by fast, zero-AI SQLite FTS5 (BM25) full-text indexing and Meta's native** `recall_invention` **mid-reasoning encrypted replay. 100% of all AI reasoning runs on** `muse-ember-1.0`**.**

### Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set MODEL_API_KEY=... (and SERPAPI_API_KEY=... for Google Patents checks)

python -m inventit
```

- Starts FastAPI + Uvicorn on **http://127.0.0.1:8787**, runs numbered SQLite migrations (`001`–`007`) automatically into `data/inventit.db`, and opens the workbench in your browser.
- Do **not** open `inventit/static/index.html` directly as a `file://` URL—use `http://127.0.0.1:8787` so `/api/`* and media streaming routes resolve properly.
- Check runtime readiness (`MODEL_API_KEY`, `SERPAPI_API_KEY`, `ffmpeg`, `sqlite-vec`, Ollama embeddings, and live token ledger) anytime at **http://127.0.0.1:8787/health** or in the in-app **Settings** panel.

### Low-Cost Connectivity Probe

To verify your `MODEL_API_KEY` with a single minimal-effort `muse-ember-1.0` call on `POST /v1/responses` (printing usage counts without exposing your key):

```bash
python -m inventit.probe
```

---

## Repository Layout

```text
inventit/
├── __main__.py              # Entrypoint (`python -m inventit`)
├── app.py                   # FastAPI routes, lifecycle, and API orchestration
├── config.py                # Environment configuration & contest window settings
├── migrate.py               # Automatic numbered SQLite migration runner
├── store.py                 # SQLite CRUD, spec versioning, usage ledger, isolation guards
├── memory.py                # Cache-safe Identity Frame, sqlite-vec + FTS5 hybrid recall
├── chat.py                  # Brain 1: Define & Show chat, concept_lock, spec proposals
├── topic_context.py         # Grounded topic evidence injection for "Discuss in Chat"
├── video_watch.py           # Sketch sheet storage, input_tokens preflight, Ember video watch
├── verdict.py               # Brain 2: 5-step Viability Verdict + skeptical Challenge Pass
├── engineer.py              # Brain 3: R&D Co-Engineer triage, DFM options, Adopt & Edit
├── portfolio.py             # Zero-token dossier capsules, cohort ranking, Strategy Advisor
├── export.py                # Audience-tailored Handoff Brief builder & Ember Q&A draft assist
├── pdf_writer.py            # Pure-Python PDF 1.4 generator (embedded sketches + clickable URLs)
├── probe.py                 # Minimal live `muse-ember-1.0` connectivity & usage probe
├── adapters/
│   ├── ember.py             # `/v1/responses` client, `/v1/files`, encrypted reasoning replay
│   ├── video.py             # `ffmpeg` silence/stillness trimmer & multi-part stitcher
│   ├── patent.py            # SerpApi Google Patents adapter + per-invention safety caps
│   └── embeddings.py        # Local Ollama `nomic-embed-text` adapter
├── migrations/              # 001_init.sql through 007_handoff_export.sql
└── static/                  # Vanilla HTML/CSS/JS single-page workbench (`index.html`, `app.js`, `styles.css`)
```

---

## Design & Specification Docs

- **Product & Workflow:** [Features Overview](docs/features.md) · [Architecture & Packet Assembly](docs/structure.md) · [Screen Layout](docs/screens.md) · [Implementation Plan](docs/implementation-plan.md)
- **Stage 1 (**`Define & Show`**):** [Live Invention Spec](docs/invention-spec.md) · [Invention Memory & Mid-Reasoning Recall](docs/invention-memory.md) · [Draw-Then-Explain Video Studio](docs/show-the-idea.md)
- **Stage 2 (**`Viability Verdict`**):** [Viability Verdict Pipeline](docs/viability-verdict.md) · [Google Patents Search](docs/patent-search.md) · [Challenged Scoring & Confidence](docs/rating.md)
- **Stage 3 & Output (**`Engineer, Rank & Export`**):** [R&D Co-Engineer Workshop (Brain 3)](docs/rd-co-engineer.md) · [Portfolio Stack-Rank & Strategy Advisor](docs/portfolio-ranking.md) · [Invention Handoff Brief & PDF Export](docs/handoff-export.md)
- **Hackathon & Model Reference:** [Contest Checklist](docs/contest.md) · [Participant Guide](MetaEventDetails.md) · [Muse Ember Notes](MuseEmber.md) · [Model Comparison](MetaModelCompare.md) · [Meta Reasoning Reference](MetaReasoning.md)

---

## License

Released under the [MIT License](LICENSE).

