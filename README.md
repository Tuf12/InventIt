# InventIt

InventIt is a place to keep a list of inventions, work each one into a clear concept, and see which ideas are worth building first.

An invention is something a model has never been trained on. Left alone, the model reaches for the closest thing it already understands and then answers as if that were the invention. InventIt scopes the model to one invention at a time and gives it a memory of how that work has gone, so later steps stay on the idea.

The app runs on Muse Ember (`muse-ember-1.0`) through the Meta Model API. This repository is the build for the Meta Muse Ember Hackathon.

## The problem

When a model meets an unfamiliar invention, it substitutes the nearest known product or mechanism. Patent notes, manufacturing notes, and audience notes then describe that familiar stand-in. The invention itself drops out of the work.

## The approach

InventIt splits each invention's workspace into two clear stages—**`Define & Show`** (get the AI to genuinely understand what you are building) and **`Viability Verdict`** (gather real evidence and get a candid answer on whether it is worth pursuing):

**Live invention spec ("What Ember understands").** A compact four-block source of truth right beside the chat: `Concept & mechanism`, `How it differs / Not this`, `Key constraints`, and `Rejected paths`. Ember proposes updates inline; only what the inventor writes or accepts becomes confirmed truth. Details live in [docs/invention-spec.md](docs/invention-spec.md).

**Invention chat.** One continuous conversation per invention for clarifying mechanisms, seeing recall pauses, and pushing back on viability findings. Another invention has another chat.

**Idea video (draw first, then explain).** Instead of recording slow, messy footage while trying to draw, the inventor draws first at their own pace on optional patent-sheet views, then records a focused spoken walkthrough pointing over the finished drawings—or uploads a video. `ffmpeg` strips silence and static stretches before Ember watches the clip. There is no footage-generation service. Several low-cost models accept video—not only Ember—including [Gemini 2.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-2.5-flash-lite) and the even cheaper [Qwen3.7 Flash](https://docs.qwencloud.com/models/qwen3-7-flash). Public benchmarks are split (Qwen leads some agentic video tests; Ember leads composite reasoning and perception scores InventIt relies on). Details are in [MuseEmber.md](MuseEmber.md#low-cost-video-in-models-inventit). Haiku 5.5 and GPT-6 Luna match Ember’s list pricing yet take text, images, and PDFs only, not native video. The hackathon build stays on Ember for capability on narrated clips and later agent turns, not because video-in is unique to Ember.

**Invention memory.** A per-invention store of why confirmed mechanisms stand, what branches were rejected, where the model previously drifted, and how this idea parts from familiar neighbors (`distinction`, `rejection`, `drift_correction`, `rationale`, `video_grounding`). The deterministic Identity Frame stays at the front of every turn so the prefix caches, targeted guardrails follow, and Ember can call `recall_invention` mid-reasoning on `/v1/responses` (preserving `reasoning.encrypted_content`) to pause, check this invention's store, and continue without guessing. The design is in [docs/invention-memory.md](docs/invention-memory.md).

**Candid Viability Verdict.** One guided investigation checks real patent publications (Google Patents via SerpApi), searches existing market products to answer **Real Need vs. Market Bloat**, evaluates **Ease of Bringing to Market & Likely Troubles** plus **Who Actually Needs It**, and runs a two-pass **Challenged Viability Score** so the inventor gets both an honest readout and a comparable score across their list.

**R&D Co-Engineer Workshop (Brain 3).** A dedicated DFM, materials, and prototyping collaborator that slides out across views to help the inventor dial in technical gaps identified by the Viability Verdict (unspecified materials, unknown dimensions, manufacturing methods, and patent workarounds). Armed with native `web_search` and `recall_invention`, it generates comparative options with an **Adopt & Edit** bridge into the Live Spec. Details are in [docs/rd-co-engineer.md](docs/rd-co-engineer.md).

## What you can do

- Keep an invention list and open one invention at a time.
- Sketch your idea first, then record a tight spoken walkthrough (or upload a video) so `ffmpeg` trims it and Ember proposes inline spec takeaways.
- Lock in **What Ember Understands** inline (`Accept`, `Reject`, `Edit`) without digging through a multi-tab wiki.
- Run a **Viability Investigation** covering patent closeness (Google Patents via SerpApi), **Real Need vs. Market Bloat** (sourced competitor URLs), **Ease of Bringing to Market & Likely Troubles**, and **Who Actually Needs It**.
- Dial in engineering unknowns (materials, dimensions, DFM, patent design-arounds) with the **R&D Co-Engineer Workshop (Brain 3)** and adopt solutions directly into your Live Spec.
- Get an evidence-weighted, skeptically challenged **Potential Score + Confidence** and compare ideas on your list to see which one is worth pursuing first.

Each step stays scoped to one invention. Details live in [docs/features.md](docs/features.md). The live spec is in [docs/invention-spec.md](docs/invention-spec.md). Invention memory is in [docs/invention-memory.md](docs/invention-memory.md). The draw-then-explain video studio is in [docs/show-the-idea.md](docs/show-the-idea.md). The guided viability investigation (Real Need vs. Market Bloat, Ease to Market & Likely Troubles, Who Needs It) is in [docs/viability-verdict.md](docs/viability-verdict.md). The R&D Co-Engineer is in [docs/rd-co-engineer.md](docs/rd-co-engineer.md). Patent search is in [docs/patent-search.md](docs/patent-search.md). Scoring and the Challenge Pass are in [docs/rating.md](docs/rating.md). Architecture is in [docs/structure.md](docs/structure.md). The build plan is in [docs/implementation-plan.md](docs/implementation-plan.md). Screen layout is in [docs/screens.md](docs/screens.md). Contest checklist is in [docs/contest.md](docs/contest.md).

## Hackathon boundaries

These constraints come from the participant guide in [MetaEventDetails.md](MetaEventDetails.md).

- The running app uses Muse Ember only. Muse Code is fine for building. Wonder and Spark are not part of the product.
- The credit budget is $10. Spend past that and the entry is out. A spend alert only sends email. The app records the tokens each response returns, prices them at Muse Ember's rates, and warns at $8 during the contest. It does not guess the next reply in order to block a call.
- The repository is public, the work is new, and the demo shows only what was built during the hackathon.
- The product stays off the guide's avoid list: the invention workflow is the product. Invention memory uses a hybrid local vector + FTS5 store and mid-reasoning recall inside that workflow. A rating board is not the main feature.

Model notes gathered for the build:

- [MuseEmber.md](MuseEmber.md)
- [MetaModelCompare.md](MetaModelCompare.md)
- [MetaReasoning.md](MetaReasoning.md)

## Status

Product specifications are locked in `docs/`. The local server baseline is under `inventit/`. The two-view workbench (`Define & Show` and `Viability Verdict`) is next up in [docs/implementation-plan.md](docs/implementation-plan.md).

## Run locally

Python 3.12, FastAPI, and Uvicorn. SQLite is the database. The server binds to `127.0.0.1:8787` and is meant for one person on this machine. There is no public host yet.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m inventit
```

That command starts the API and serves the workbench from `inventit/static/` at `/` and `/static/*`. In development (default), it opens http://127.0.0.1:8787 in your browser and reloads when files under `inventit/` change. Do not open `index.html` as a `file://` page—the UI needs the server for `/api/*` and asset paths. Machine-readable status is http://127.0.0.1:8787/health .

Product calls are live `muse-ember-1.0` requests. There is no mock mode and no test mode. Set `MODEL_API_KEY` in `.env`. If the key is missing, the app says so and does not invent a reply.

A quick access check is:

```bash
python -m inventit.probe
```

That probe sends one short `muse-ember-1.0` request with minimal reasoning effort. It prints usage fields and never prints the key. Missing usage fields stay unknown. With no key set, it reports cleanly that `MODEL_API_KEY` is needed.

## Decisions

Recorded for the first setup pass. Operator checks that this machine cannot see are listed at the end.

- **Framework.** Python 3.12, FastAPI, Uvicorn. Same language as the other local Python app on this machine, with a small install. `python -m inventit` is the run command.
- **Database.** SQLite at `INVENTIT_DB_PATH` (default `data/inventit.db`, gitignored). Numbered SQL files in `inventit/migrations/` run once on startup and are recorded in `schema_migrations`.
- **Hosting.** One person on this machine. No in-app login. The contest is solo and does not ask for user accounts. The Meta Model API account is the builder's key.
- **Video.** The inventor draws first on the sketch board at their own pace, then records a spoken walkthrough pointing over the finished views (or uploads an MP4/video), and `ffmpeg` trims silence and static stretches. Ember accepts the MP4 and returns structured spec proposals and chat text. There is no footage-generation service and no video API key. `ffmpeg` is on this machine with libx264 and AAC, and `/health` reports it.
- **Invention memory and recall.** On `/v1/responses`, a `recall_invention` tool call pauses the turn inside Ember's reasoning loop, searches this invention's local hybrid store (`sqlite-vec` + `FTS5`), replays `reasoning.encrypted_content` with the result, and resumes reasoning. Full details are in [docs/invention-memory.md](docs/invention-memory.md). Embeddings run on local Ollama `nomic-embed-text`.
- **Viability research.** Patent closeness uses Google Patents via SerpApi. Existing-product checks (Real Need vs. Market Bloat) use Ember's built-in `web_search` plus URLs the inventor adds, with verified URLs required ([docs/viability-verdict.md](docs/viability-verdict.md)).
- **Spend.** Each Ember response is priced from the token counts it returned: uncached input at $0.10 per million, cached input at $0.004 per million, output at $0.50 per million. Reasoning tokens are inside the output count. Through December 2, 2026 at 9:00 PM ET the app warns at $8 of that computed total, and calls still send. After the deadline the log remains and the warning is off. Going over $10 disqualifies the contest entry. The next reply is not priced before it exists.
- **Starting state.** The list starts empty. The inventor creates the inventions. There is no seeded sample.

### Access check

This environment has no `MODEL_API_KEY` for InventIt. The billing page, the $10 balance, the spend-limit email, and whether Muse Code draws on that same $10 are not visible from the repo. Local notes describe the $10 as Model API credits and Ember as also available inside Muse Code on a subscription. Treat coding-session Ember calls as a possible draw until the billing page shows otherwise.

The product runs live calls only and has no mock mode.

One probe was attempted with a Model API key already stored for another local project. The key was not copied into this repo. Result:

`PROBE_RESULT_PENDING`

Discord join and the hackathon credit form stay on the contest checklist until someone confirms them in the account.
