# Screens

InventIt avoids nested sidebars and scattered tabs. A single left rail lists every invention (with its score) plus **All inventions** at the top and **Settings** at the bottom. Clicking an invention opens it directly—there is no nested sub-menu in the rail.

Inside an open invention, a clean two-view switch sits at the top beside the invention's name, Potential Score, and Confidence badge:

1. **`Define & Show`** — Build shared understanding: sketch the idea first, record a tight spoken walkthrough, talk with Muse Ember, and confirm the live **Invention Spec ("What Ember Understands")** inline.
2. **`Viability Verdict`** — Decide whether it is worth pursuing: run the guided viability investigation and read Ember's candid, sourced assessment of **Real Need vs. Market Bloat**, **Patent Closeness**, **Ease of Bringing to Market**, **Likely Troubles**, **Who Actually Needs It**, and the **Challenged Score**.

A gimmick board of decorative charts is still out of scope. **`Viability Verdict`** is a structured engineering and market brief backed by real patent links, real product URLs, and an honest score calculation—giving the inventor a clear answer without making them dig through chat scrollback.

---

## List (`All inventions`)

The list is the starting screen. Each card/row shows one invention:

- Name and one-sentence concept summary.
- Potential score (`0–100`) and evidence confidence (`%`).
- A **Preliminary** badge whenever confidence is under `75%`.
- Previous score and the criterion that moved it, once rated more than once.

High-confidence inventions sort by score; preliminary ones stay visible and clearly marked.

An empty list asks only for a **name** and **one sentence**. Submitting creates the invention, seeds `Concept & mechanism`, and opens **`Define & Show`**. From the list, one action can also run/refresh the viability check across inventions one at a time; during the contest window, if computed spend reaches `$8`, the warning banner appears while calls remain available.

### Stack-Rank Leaderboard & Portfolio Strategy Advisor

At the top of `All inventions`, a view toggle switches between the **Card Grid** and the **Portfolio Stack-Rank Leaderboard** ([portfolio-ranking.md](portfolio-ranking.md)):

- **Stack-Rank Matrix:** Compares scored inventions across Potential Score, Confidence, Relative Rank Adjustments (e.g. *↑ +8* or *↓ -4*), Patent Freedom, Build Complexity, and Market Crowding.
- **Calibrate with Ember:** Runs a macro-calibration pass across score-neighbor cohorts (e.g. ±7 points) where Ember evaluates relative execution friction (FCC/regulatory hurdles, tooling costs, patent congestion) and explains why one idea outranks another.
- **Portfolio Strategy Chat:** A high-level advisor drawer powered by `muse-ember-1.0` and low-overhead SQLite dossiers (<1,500 input tokens/turn), letting the inventor ask capital allocation and cross-invention trade-off questions (*"With $4,000 and 10 hrs/week, which should I build first?"*).

---

## View 1: `Define & Show` (Build understanding)

`Define & Show` keeps everything needed to teach Ember the invention in one calm workspace—no tab-hopping to accept proposals:

### 1. Idea walkthrough stage (collapsible top/main studio)

Recording video *while* struggling to draw produces slow, messy clips. InventIt splits drawing from presenting (`show-the-idea.md`):

- **Step A — Draw first (mic off, no timer).** Optional view slots (`Perspective`, `Front`, `Side`, `Top`, `How it moves`) with pen, line, arrow, and eraser. Drawing even one view is enough; unused slots stay out of the way.
- **Step B — Record explanation (mic + capture on).** Clicking **Record explanation** starts the timer over the finished drawings. The inventor flips through their drawn views and uses a live pointer / callout highlight to explain what each part is and how it moves. **Stop** previews the walkthrough; the inventor can replay, re-record the voice walkthrough without losing their drawings, or upload an existing MP4/video instead.
- **Step C — Compact `ffmpeg` cut & token check.** Before sending, the app strips silence and unchanged stretches, scales frames down, counts exact input tokens via `POST /v1/responses/input_tokens` (keeping the turn under 200K tokens), plays back the tight cut Ember will actually watch, and sends it on click.

### 2. Persistent Invention Chat + Live Spec side-by-side

Below (or beside) the studio sit two columns that work together:

- **Left/Main — Invention Chat:** One continuous conversation with `muse-ember-1.0` for this invention. Shows the watched walkthrough clip, back-and-forth refinement, and any mid-reasoning **`recall_invention` Pause** beats (displaying the exact question Ember asked its memory and the guardrail/rationale that came back, or an explicit miss).
- **Right — Live Spec ("What Ember Understands"):** Four compact blocks ([invention-spec.md](invention-spec.md)):
  1. **Concept & mechanism**
  2. **How it differs / Not this**
  3. **Key constraints**
  4. **Rejected paths**
  
  When Ember watches the video or answers in chat, proposed spec updates appear **inline right on those blocks** with one-click **Accept**, **Reject**, and **Edit** buttons. Once the Live Spec reads right, a prominent **Run Viability Verdict →** button moves straight to View 2.

---

## View 2: `Viability Verdict` (Should I pursue it?)

`Viability Verdict` answers the questions an inventor actually cares about before sinking time and money into building a prototype.

At the top sits **Run Viability Investigation** (or **Refresh Verdict** after spec edits), which steps visibly through the evidence pipeline—**Google Patents → Real Need vs. Market Bloat → Ease to Market & Likely Troubles → Who Needs It → Skeptical Challenge Pass**—and populates five clear cards:

| Verdict section | What the inventor sees |
| --- | --- |
| **1. Overall Verdict & Score** | Calculated Potential Score (`0–100`), Confidence (`%` + `Preliminary` mark if `<75%`), plain-English pursuit takeaway, **Strongest Advantage**, **Biggest Risk / Dealbreaker**, **Critical Unknown**, and **Best Next Step**, followed by the 8 challenged criteria ([rating.md](rating.md)). Unknown criteria stay blank. Clicking any criterion lets the inventor dispute it in chat. |
| **2. Real Need vs. Market Bloat** | Blunt assessment of whether this solves a meaningful problem or duplicates a cheap existing product ([viability-verdict.md](viability-verdict.md)). Lists sourced competitor products with verified URLs and prices/review signals, plus an input to add/remove competitor URLs and re-run. |
| **3. Patent Closeness (Google Patents)** | Real publications from Google Patents (via SerpApi): publication number, title, closeness summary, mechanical fork from this invention, and clickable public Google Patents links ([patent-search.md](patent-search.md)). |
| **4. Ease of Bringing to Market & Likely Troubles** | Build/manufacturing difficulty for the actual drawn mechanism, realistic paths to market (small batch, shop partner, kit, licensing), and concrete engineering, cost, or regulatory troubles likely to come up ([viability-verdict.md](viability-verdict.md)). |
| **5. Who Actually Needs It** | Who the real buyer is (locked to the spec rather than swapped for a lookalike's buyer), adoption friction, and directional demand signals ([viability-verdict.md](viability-verdict.md)). |

Every card includes a **Discuss / Challenge in Chat →** button that opens `Define & Show` with that finding referenced, so pushing back or adjusting the mechanism continues the same invention thread.

---

## Slide-Out R&D Co-Engineer Workshop Drawer (Brain 3)

The R&D Workshop Drawer slides out from the right over both **`Define & Show`** and **`Viability Verdict`** without modal pop-ups or screen transitions ([rd-co-engineer.md](rd-co-engineer.md)):

### 1. Launch triggers
- **Workspace Topbar:** Quick-launch `[🛠️ R&D Co-Engineer]` button available at any time.
- **Scorecard Criteria:** Next to any criterion score (especially low or `null` scores): `[⚡ Dial in with Co-Engineer]`.
- **Decision Pillars:** Beside **Critical Unknown** or **Biggest Risk**: `[⚡ Solve Unknown]`.
- **Deep Dive Evidence Cards:** Beside Google Patent records (`[⚡ Design-Around in R&D]`) and competitor lookalikes (`[⚡ Troubleshoot Against This]`).

### 2. Drawer layout
- **Header & Scope Bar:** Names the invention, active Live Spec version, and indicates active tool access (`Ember web_search` + `recall_invention`).
- **Verdict Gap Triage Bar & Side Issue View Window:** High-impact clickable action chips surfaced from low criteria, critical unknowns, and patent overlaps. Selecting a chip opens a **Side Issue View Window** just to the left of the R&D Drawer showing the full verdict finding and skeptical auditor note so the inventor can inspect the issue before choosing `Not Now`, `✎ Edit in Prompt`, or `⚡ Send to R&D Chat →`.
- **Interactive Solution Thread:**
  - Back-and-forth technical conversation with the R&D Co-Engineer (Brain 3).
  - Comparative **Option Cards** displaying mechanical trade-offs: Materials, Standard Dimensions, DFM & Tooling Estimates, and Patent Workarounds.
  - **`[⚡ Adopt to Live Spec]`** button: Directly stages the option as a proposal into the Live Spec.
  - **`[✎ Edit & Adopt]`** button: Expands an inline form in the drawer allowing the inventor to tweak numbers or text before staging into the Live Spec.
- **R&D Composer:** Freeform multi-line input for asking open-ended prototyping, dimensioning, or manufacturing questions.

---

## Export Handoff Brief Modal (`Export PDF`)

Accessible from the open-invention topbar on both **`Define & Show`** and **`Viability Verdict`** ([handoff-export.md](handoff-export.md)):

- **Audience Preset & Toggles:** Switch between **Patent Attorney Disclosure**, **Manufacturer / Prototype RFQ**, and **Full Invention Dossier**, with checkboxes for each section (Sketches, Confirmed Spec, Rejected Paths, Prior Art Patents, R&D / DFM Notes, Viability Score).
- **Optional Handoff Q&A:** Short audience-tailored questions (all optional—blank fields are omitted from the export) with **`Draft with Ember`** buttons to synthesize grounded candidate answers from confirmed project facts.
- **Print-Ready Brief Preview:** Opens a clean formatted sheet (`#handoff-print-sheet`) displaying vector sketches, confirmed spec blocks, clickable Google Patents links, and answered Q&A, with **`Save as PDF / Print`** (`window.print()`).

---

## Settings

Settings covers connections and spend for the whole app:

- **Muse Ember (`muse-ember-1.0`):** Live status (`MODEL_API_KEY` present or missing). No mock mode.
- **Google Patents (SerpApi):** Available or key missing (key stays server-side).
- **`ffmpeg`:** Available on `PATH` or missing.
- **Local semantic embeddings (`nomic-embed-text` on Ollama):** Available or offline. If offline, chat still runs and `FTS5` lexical recall operates without fabricating semantic hits.
- **Ember usage ledger:** Every call's returned input, cached, output, and reasoning tokens plus computed USD cost. Shows the `$8` warning through December 2, 2026 at 9:00 PM ET without blocking calls.

---

## How it has to look for the 3-minute contest recording

On camera, a viewer has to grasp the app in seconds—high-contrast typography, generous canvas space, clear Recall Pause beats, and scores that read without squinting:
1. Empty list → create an invention from **a name and one sentence**.
2. **`Define & Show`** → sketch a clean diagram, hit **Record explanation** to walk through how it moves, watch `ffmpeg` cut the clip down, send to Ember, watch proposals land inline on **What Ember Understands**, and accept/reject right there (with a visible `recall_invention` pause beat in chat).
3. **`Viability Verdict`** → run the investigation and reveal the structured readout: **Real Need vs. Market Bloat** with real links, clickable **Google Patents** records, **Ease to Market & Likely Troubles**, and the **Challenged Potential Score**.
4. Return to **All inventions** (with a second invention alongside it) so scores, confidence, and strict per-invention separation read clearly at a glance.
