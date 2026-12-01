# Invention potential score

The rating is the viability. It is not a guess that an invention is worth a fortune, and it is not one number Muse Ember invents at the end. Each criterion is scored from the work already done. The total is calculated. Confidence is separate, so a high score with thin evidence does not look like a finished result.

The list sorts on this score when confidence is strong enough to compare. An invention with a low confidence stays marked preliminary. The inventor can still see it next to the others.

## The criteria

Each criterion is 0 to 10. The weight is the most that criterion can contribute to a 100-point score. An 8 out of 10 on a 20-point criterion contributes 16 points.

| Criterion | Weight | What it reads |
| --- | --- | --- |
| Problem / need | 15 | How real, painful, frequent, and costly the problem is, from the Confirmed Spec and the walkthrough video. |
| Differentiation | 15 | Whether it solves the job in a meaningfully distinct way rather than adding market bloat, from Real Need vs. Market Bloat and the defined differences. |
| Patentability | 10 | How close the patent records are. This is a reading of those records, not a legal opinion. |
| Feasibility | 15 | Whether the actual mechanism can be built reliably without fatal physics or assembly traps, from Ease to Market & Build Reality. |
| Market potential | 15 | Whether real people actively need this and spend money solving the pain, from Who Needs It & Demand Reality. Review counts are a signal, not a census. |
| Economic viability | 10 | Whether unit cost, selling price, and paths to market line up, from competitor pricing, build difficulty, and realistic market paths. |
| Practical advantage | 10 | Whether it is meaningfully better, cheaper, easier, safer, or faster than what people already use today, from Real Need vs. Market Bloat. |
| Spec & engineering clarity | 10 | How clearly the mechanism, materials, key dimensions, DFM path, and target wedge are locked in *on paper* to start a prototype, from the Confirmed Spec (including R&D Co-Engineer specs) and walkthrough video—never requiring an already-built physical prototype. |

The weights sum to 100. They can be tuned later. Patentability is its own criterion because a close patent is a different fact from a similar product on a shelf.

### Idea-stage calibration contract

InventIt evaluates **early-stage invention ideas** to answer whether the concept is inherently worth bringing to market if executed. Neither Pass 1 nor the Skeptical Challenge Pass may dock scores because the inventor lacks signed buyers/pilots, formal vendor RFQ quotes, or completed physical lab/wear tests. Instead, the score grades **intrinsic pain, competitive differentiation, patent separation across the checked Google Patents sample, physics/DFM plausibility, BOM-vs-retail unit economics on paper, and spec clarity**—so locking concrete engineering and beachhead-wedge specs via the R&D Co-Engineer directly earns higher scores while genuine product/market bloat still scores low.

## How the total is calculated

Ember does not choose the total. For every criterion that has evidence:

`points = (rating / 10) × weight`

Unscored criteria are left unknown. They are not given a middling number to fill the gap.

The potential score uses only the criteria that were scored, renormalized to 100:

`score = sum(points) / sum(weights of scored criteria) × 100`

Confidence is how much of the weight was actually scored:

`confidence = sum(weights of scored criteria) / 100`

An invention can show a high score and a low confidence when only a few criteria have evidence. Another can show a lower score and a high confidence when the patents, the products, the build, and the audience have all been checked. Those are different situations, and both numbers are shown.

Confidence bands are:

- **Low**, under 0.40. Most of the weight is still unknown.
- **Medium**, from 0.40 up to 0.75.
- **High**, 0.75 and above.

A score with low or medium confidence is labeled preliminary.

## What else is shown

The number is one of four outputs.

- **Potential score.** How promising the concept looks on the evidence in hand.
- **Confidence.** How much of the score is supported.
- **Strongest attribute, largest risk, and critical unknown.** The best-supported strength, the finding that most threatens the idea, and the question that would most change the score.
- **Next action.** The one step that would improve the invention or the evidence, not a generic suggestion to do more research.

## How a score gets made

1. **Preliminary spec check (optional early check).** Ember can score what the Confirmed Spec and walkthrough video alone support (`Problem / need`, `Spec & engineering clarity`), leaving external-evidence criteria unscored (`Preliminary`).
2. **Full Viability Investigation.** After Patent Closeness (Google Patents), Real Need vs. Market Bloat, Ease of Bringing to Market & Likely Troubles, and Who Actually Needs It have run, Ember scores every supported criterion citing those findings. A cheap existing product that already solves the pain lowers differentiation and practical advantage even if feasibility is high.
3. **Challenge pass.** A second `muse-ember-1.0` pass critiques Pass 1's scores—specifically checking for optimism bias, overlooked engineering/market troubles, and neighbor-product substitution using active `drift_correction` and `rejection` records plus Pass 1's `unverified_assumptions` ([invention-memory.md](invention-memory.md)). The contest build never calls another model to grade Ember.
4. **Verdict calculation.** Python calculates the normalized Potential Score and Evidence Confidence from the challenged criterion numbers, and displays them at the top of **`Viability Verdict`** alongside a candid written takeaway: **Worth pursuing / Proceed with caution / Needs a rethink**, Strongest Attribute, Biggest Risk/Trouble, Critical Unknown, and Next Action.

## A living assessment

When the inventor changes the spec, replaces the idea video, or a search is run again, the score is recalculated. The previous score is kept. The inventor can see the number move, and which criterion moved it. A jump from 42 to 58 to 71 is useful because the reason is on the criterion that changed.

The inventor can disagree with a criterion score. That disagreement stays in this invention's chat and writes a `drift_correction` / `rationale` memory record, so the next assessment still sees it.
