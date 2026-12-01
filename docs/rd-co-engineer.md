# R&D Co-Engineer Workshop (Brain 3 — Closed-Loop Design & Dial-In)

Raw inventions arrive with critical technical gaps: missing mechanical dimensions, unspecified materials, unknown manufacturing processes, and unaddressed patent or lookalike overlap. 

InventIt organizes intelligence across **three distinct AI brains or personalities**. While Brain 1 anchors the inventor's authentic concept and Brain 2 ruthlessly audits it, **Brain 3 (The R&D Co-Engineer)** acts as an inventive Design-for-Manufacturing (DFM) and prototyping partner. It collaborates with the inventor to troubleshoot weaknesses, calculate trade-offs, and dial in the engineering details needed to turn low viability scores into build-ready, patent-defensible products.

---

## The Tri-Brain Architecture

InventIt enforces a strict separation of concerns across its three AI personalities so that creative brainstorming never contaminates confirmed ground truth:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        BRAIN 2: THE SKEPTICAL JUDGE                    │
│                        (inventit/verdict.py)                           │
│  - Audits for optimism bias, lookalike substitution, & missing facts. │
│  - Delivers candid 0–10 criterion scores, critical unknowns, & risks. │
│  - DIAGNOSIS: Identifies exact technical and commercial weaknesses.    │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                         (Exposes specific gaps)
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                     BRAIN 3: THE R&D CO-ENGINEER                       │
│                       (inventit/engineer.py)                           │
│  - Mindset: Inventive mechanical engineer, materials & DFM consultant. │
│  - Grounded via live `web_search` (real standards) & `recall_invention`│
│  - Brainstorms options: standard dimensions, resin grades, tolerances. │
│  - SOLUTION: Presents concrete trade-offs with "Adopt to Live Spec".   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                 (Inventor tweaks & clicks [Adopt to Live Spec])
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        BRAIN 1: THE ANCHOR & SCRIBE                    │
│                   (inventit/chat.py & video_watch.py)                  │
│  - Guards against drift; resists familiar lookalikes.                  │
│  - Stages adopted options as Live Spec proposals.                      │
│  - Once accepted, anchors confirmed points into SQLite hybrid memory.  │
│  - GROUND TRUTH: Maintains immutable spec for this invention.         │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                 (Spec now contains concrete engineering data)
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        BRAIN 2: RE-EVALUATION                          │
│  - Re-evaluates previously unscored or low criteria.                   │
│  - Verifies build feasibility, realistic unit economics, & defenses.   │
│  - RESULT: Potential Score increases with higher evidence confidence!  │
└────────────────────────────────────────────────────────────────────────┘
```

| Brain / Personality | Primary Goal | Mindset & Tone | Tools & Grounding | Modifies Confirmed Spec? |
| --- | --- | --- | --- | --- |
| **Brain 1: The Anchor & Scribe** | Protect the invention concept; prevent drift; maintain the Live Spec. | Conservative, methodical, inquiring. Waits for the user before committing facts. | `recall_invention` (guardrails, distinctions, rejections) + Video kinematics. | Proposes updates (`spec_proposals`); commits only on user **Accept**. |
| **Brain 2: The Skeptical Judge** | Audit idea-stage viability, challenge optimism bias & lookalike substitution, deliver reality checks without penalizing missing downstream traction (quotes/pilots/physical prototypes). | Candid, calibrated, objective, commercial. Zero optimism bias on bloat/physics, zero late-stage gatekeeping. | SerpApi Google Patents + `web_search` + two-pass calibrated challenge pass. | **Read-only**. Evaluates confirmed facts against external market/patent reality. |
| **Brain 3: The R&D Co-Engineer** | Solve engineering gaps, materials, DFM, patent design-arounds, plus target beachhead wedges & BOM unit economics on paper. | Creative, collaborative, pragmatic, solution-oriented R&D & commercialization partner. | Native `web_search` (standard sizes, material specs, competitor prices) + `recall_invention`. | **Indirect**. Generates options with `[Adopt to Live Spec]` & `[Edit & Adopt]`. |

---

## Why a 3rd Brain is Necessary

Inventors are rarely all-in-one industrial designers, mechanical engineers, patent attorneys, and tooling specialists. When an early-stage concept (e.g. an HVAC floor register blocker) is tested:

1. **The Judge rightly penalizes unknowns:** Brain 2 assigns a low score (or leaves criteria `null`) citing missing thermal ratings, unknown manufacturing methods, or close overlap with existing register covers.
2. **Brain 1 cannot invent the solution:** Brain 1 is strictly instructed *not* to hallucinate engineering details from familiar products, because doing so risks overwriting the inventor's authentic concept.
3. **The Inventor gets stuck:** Knowing that an invention has "unspecified thermal properties and high tooling risk" does not tell the inventor *which resin to use* or *how to design for low-volume injection molding*.

Brain 3 steps into this vacuum as an active R&D collaborator, turning critical diagnostic feedback into concrete engineering choices.

---

## User Experience: The Slide-Out "R&D Workshop" Drawer

To avoid modal pop-ups that block the screen or full-page navigation that destroys context, the R&D Co-Engineer lives in a **slide-out drawer** that slides in from the right over the workspace.

### 1. Dual Entry Points: Automated Triage vs. Manual Dispatch

#### A. Automated Verdict Gap Triage (Proactive)
When opened, the R&D Drawer automatically scans the latest SQLite assessment and generates clickable **High-Impact Action Chips** across four weakness categories:

* **Unscored / Low Criteria:** Any criterion scoring $< 7$ or marked `null` (e.g. `[🔴 Solve: Feasibility (Missing Material & Process)]`).
* **Critical Unknowns:** Extracted directly from Step 5's `critical_unknown` (e.g. `[🟠 Dial In: Airflow seal against warped wood registers]`).
* **Biggest Risks / Dealbreakers:** Extracted from Step 5's `biggest_risk` (e.g. `[🟡 Reduce: High initial tooling cost for custom mold]`).
* **Patent & Lookalike Overlaps:** Extracted from Step 1 & Step 2 (e.g. `[🔵 Design-Around: Patent US9,123,456 mechanical latch]`).

Clicking any action chip opens a **Side Verdict Issue View Window** right beside the R&D Drawer (without touching the chat input), displaying the evaluated verdict rationale, Pass 2 skeptical auditor note, and proposed engineering direction. From there, the inventor decides whether to close it (`Not Now`), customize the question in the composer (`✎ Edit in Prompt`), or immediately dispatch it to Brain 3 (`⚡ Send to R&D Chat →`).

#### B. Contextual Scorecard Triggers (Manual)
Every section of the **Viability Score** and **Evidence Deep Dive** includes a direct dispatch button:
* Next to each criterion on the scorecard: `[🛠️ Dial in in R&D]`
* Next to each Google Patent comparison card: `[🛠️ Design-Around in R&D]`
* Next to each competitor product card: `[🛠️ Troubleshoot in R&D]`

Clicking any trigger opens the drawer alongside the Side Issue View Window pre-populated with that finding's full rationale.

#### C. Freeform R&D Composer
The inventor can also ask open-ended questions at any time (e.g. *"What is the cheapest way to prototype 50 of these to test with local contractors?"* or *"Can we make the perimeter seal collapsible for compact retail packaging?"*).

---

## The "Adopt & Edit" Option Bridge

To prevent AI hallucinations from quietly creeping into ground truth, Brain 3 structures its engineering solutions into discrete, comparative **Option Cards**:

```text
┌────────────────────────────────────────────────────────────────────────┐
│ OPTION A: Injection-Molded Flame-Retardant ABS (UL 94 V-0)             │
│ - Operating Temp: Continuous up to 185°F (HVAC air max ~140°F)         │
│ - Wall Thickness: 2.2 mm with internal stiffening ribs                │
│ - Perimeter Seal: Co-molded TPE gasket                                │
│ - Tooling / Unit Cost: ~$3,800 aluminum MUD tooling; $1.15/unit @ 2.5K │
│ - Patent Avoidance: Circumvents US9,123,456 by using gravity detent    │
│                                                                        │
│   [⚡ Adopt to Live Spec]              [✎ Edit & Adopt]                 │
└────────────────────────────────────────────────────────────────────────┘
```

### The Two-Tier Adoption Safety Net:
1. **Direct Adoption:** Clicking **`[⚡ Adopt to Live Spec]`** stages the option directly into the Live Spec (`spec_entries`) as a `proposed` entry under `key_constraints` or `concept_mechanism`.
2. **Inline Edit & Adopt:** Clicking **`[✎ Edit & Adopt]`** opens an inline editor right inside the drawer, allowing the inventor to tweak dimensions or details (e.g. changing wall thickness from `2.2 mm` to `2.5 mm`) before staging.
3. **Final Spec Confirmation:** Once staged, the proposal appears in the Live Spec panel ("What Ember Understands") with the familiar **Accept**, **Reject**, and **Edit** controls. Brain 1 anchors it into memory only when the inventor clicks **Accept**.

---

## Tooling & Grounding

Brain 3 is granted specific tool access through the Meta Model API:

### 1. Real-World Grounding via `web_search`
When consulting on materials, manufacturing, or commercial standards, Brain 3 uses Muse Ember's native `web_search` tool (`search_context_size: "medium"`):
* Standard architectural dimensions (e.g. US residential floor register openings: 4"×10", 4"×12", 6"×12").
* Resin data sheets (heat deflection temperature under load, UL flammability ratings, food contact compliance).
* Off-the-shelf component sizing (standard rare-earth magnet pull forces, silicone durometer ratings, fastener thread pitches).
* Estimated tooling and job-shop machining price ranges.

### 2. Guardrail Grounding via `recall_invention`
Before suggesting a solution, Brain 3 queries SQLite memory via `recall_invention`:
* It inspects active `rejected_paths` and `rejection` guardrails.
* *Example:* If the inventor previously ruled out electrical power (*"No batteries, no wall power"*), Brain 3's recall tool intercepts this constraint and prevents it from recommending a motorized servo damper.

---

## Data Isolation & Token Budget

### Dedicated SQLite Storage (`rd_messages`)
Brain 3's conversations live in a dedicated SQLite table (`rd_messages`), scoped strictly to `invention_id`:
* Brain 1's `messages` thread stays clean and focused on walkthroughs and spec confirmation.
* Brain 3's `rd_messages` thread preserves the technical back-and-forth, calculations, and option comparisons.

### Context Window & Token Leanliness
To maintain InventIt's lean spend profile ($< $0.001 per turn):
* **Verbatim Tail:** Keeps the last **8 messages (4 full turns)** verbatim to allow for deeper multi-step engineering iterations.
* **Semantic Retrieval:** Pulls up to 3 older relevant exchanges from `rd_messages` via Ollama `nomic-embed-text` embeddings.
* **Identity Frame:** Injects only the compact Confirmed Spec Identity Frame at the cache boundary.
* **Input Token Budget:** Stays strictly between **1,200 and 1,800 tokens per turn**, safely below the $8 contest warning threshold.
