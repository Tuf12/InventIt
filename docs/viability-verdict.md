# Viability verdict investigation

Once **`Define & Show`** locks in what the invention actually is, **`Viability Verdict`** answers whether the idea is worth pursuing.

Rather than burying research inside chat scrollback or making the inventor click five disconnected research tools, clicking **Run Viability Investigation** executes a single disciplined pipeline where each check informs the next, anchored on the Confirmed Spec ([invention-spec.md](invention-spec.md)) and Invention Memory ([invention-memory.md](invention-memory.md)):

```text
1. USPTO Patent Closeness (api.uspto.gov)
       ↓
2. Real Need vs. Market Bloat (Ember web_search + inventor URLs)
       ↓
3. Ease of Bringing to Market & Likely Troubles
       ↓
4. Who Actually Needs It & Demand Reality
       ↓
5. Two-Pass Challenged Viability Score (rating.md)
```

Every card on **`Viability Verdict`** shows sourced, readable prose and links—not decorative analytics charts—and includes a **Discuss / Challenge in Chat →** action to push back or refine the design in `Define & Show`. Individual sections can also be refreshed after editing the spec or adding a competitor URL.

---

## 1. Patent closeness (USPTO)

Runs first against the free USPTO Open Data Portal (`api.uspto.gov`) so later market checks start from real technical terminology and known prior-art boundaries rather than model guesswork. Full endpoint and key details live in [patent-search.md](patent-search.md).

- Displays real application numbers, titles, closeness to this mechanism, the specific mechanical fork where this invention parts from each patent, and clickable public USPTO links.
- Trimmed records live in `comparison_cards`, and key mechanical forks are distilled as `distinction` guardrails so Ember never renames a prior-art mechanism into the user's invention.

---

## 2. Real need vs. market bloat (existing products)

The inventor's blunt commercial question: **Are we solving a meaningful problem in a better way, or just adding more bloat where a cheap existing product already does the job?**

### How products are gathered
- **Ember's built-in `web_search`** finds candidate product listings, aimed by the Confirmed Spec and the USPTO patent terms.
- **Inventor URLs:** The inventor can add or remove specific competitor URLs directly on the card and re-run.
- **Strict URL rule:** Every stored candidate in `comparison_cards` requires a verified URL. Unsourced model recollections are discarded; thin or empty results stay explicitly marked unknown rather than pretending the field is empty. There is no headless browser scraper and no third-party retail API.

### What the card separates
1. **Functional overlap vs. lookalikes:** Which existing products genuinely solve the same job, which ones only look superficially similar, and where this invention differs.
2. **Bloat vs. meaningful need verdict:** Weighing that overlap against real asking prices and review/feedback signals:
   - Calls out **market bloat risk** plainly when a low-cost product already solves almost the entire pain point.
   - Names the **meaningful gap** when existing options fail on power, size, durability, cost, or workflow in a way this mechanism directly fixes.

---

## 3. Ease of bringing to market & likely troubles

Evaluates **the mechanism the inventor actually drew and confirmed** (using `video_grounding` kinematics, material/process `rejection` guards, and mid-reasoning `recall_invention`), refusing to grade a neighbor product's simple shell in its place:

1. **Build & manufacturing reality:** How hard this specific mechanism looks to prototype and manufacture, and what drives that difficulty (custom tooling, moving-part tolerances, sealing, materials, or assembly).
2. **Realistic paths to market:** Only routes supported by the evidence—such as a small direct CNC/printed batch, a kit, partnering with a shop already producing neighbor hardware, or licensing the mechanism to an existing brand on that shelf.
3. **Likely troubles & engineering traps:** Concrete wear points, physics bottlenecks, unit-cost squeezes, or regulatory/safety hurdles the inventor is likely to hit. Unverified assumptions flagged by Ember's `concept_lock` self-check surface here explicitly as open risks to test.

---

## 4. Who actually needs it & demand reality

Runs after the market-bloat and path-to-market checks so Ember does not casually swap in the mass-market buyer of a lookalike gadget:

1. **Who truly needs this (and adoption friction):** Stays locked on the person and workflow in the Confirmed Spec, notes how the chosen market path (e.g., direct batch vs. licensing) shapes the first buyer, and names why a user might hesitate to switch from their current habit.
2. **Directional demand signal:** Reads competitor prices and review activity from `comparison_cards` strictly as an indicator that people spend money on this problem—never presenting review counts as a headcount census. Thin product data stays labeled as a thin signal.

---

## 5. Overall verdict & challenged score

Synthesizes all gathered evidence into the top summary card on **`Viability Verdict`** using the eight weighted criteria, confidence formula, and two-pass **Challenge Pass** defined in [rating.md](rating.md):

- **Potential Score (`0–100`)** and **Evidence Confidence (`%`)**, marked **Preliminary** whenever confidence is below `75%`.
- Plain-English **Pursuit Takeaway** (*Worth pursuing*, *Proceed with caution*, or *Needs a rethink*), **Strongest Advantage**, **Biggest Risk / Dealbreaker**, **Critical Unknown**, and **Best Next Step**.
- Full 8-criterion breakdown where unsupported criteria remain blank and any criterion can be disputed in chat (recording a `drift_correction` / `rationale` guardrail for future runs).
