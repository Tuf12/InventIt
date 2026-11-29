# Live invention spec ("What Ember understands")

The **Invention Spec** is the compact, living source of truth for one invention. It sits right beside the chat inside **`Define & Show`** so the inventor can verify—at a glance, without leaving the conversation—that Muse Ember genuinely understands what they are building before any viability check runs.

The chat holds the back-and-forth discussion. Compressing a chat transcript into an automatic summary drifts and sneaks in assumptions the inventor never agreed to. Instead, Ember *proposes* changes to the spec, and only what the inventor writes or accepts becomes confirmed truth.

An invention starts from a name and one sentence. That sentence becomes the initial **Concept & mechanism** entry. There is no multi-page intake form to fill out first.

## The four spec blocks

The live spec keeps four focused blocks visible beside the chat:

| Spec block | What it holds |
| --- | --- |
| **1. Concept & mechanism** | What the invention is, the problem it solves, and how it physically or functionally operates. |
| **2. How it differs / Not this** | Explicit boundaries separating this idea from the nearest familiar products, mechanisms, or lookalikes. |
| **3. Key constraints** | Non-negotiables: target person/environment, limits, materials, power/cost rules, and must-haves. |
| **4. Rejected paths** | Approaches, parts, materials, or buyer assumptions that were ruled out, paired with a short reason so Ember does not suggest them again. |

External findings—prior art patents, competitor products, market-bloat checks, build/market paths, trouble spots, and scores—stay out of this spec and live in **`Viability Verdict`** ([viability-verdict.md](viability-verdict.md), [screens.md](screens.md)) as sourced external evidence.

## Entry statuses and inline control

Every item on the spec has one of three statuses:

| Status | Meaning |
| --- | --- |
| **Confirmed** | Stated, edited, or accepted by the inventor. Treated as ground truth on every turn. |
| **Proposed** | Suggested by Ember from the walkthrough video or chat. Highlighted inline with **Accept** and **Reject** buttons; never treated as truth until accepted. |
| **Rejected** | Turned down by the inventor (listed in **Rejected paths** and indexed as an active guardrail). |

Inline actions:

- **Accept:** Confirms the proposed item (or updates the targeted entry when Ember proposes refining an existing item) and increments `spec_version`.
- **Reject:** Dismisses the proposal without changing the active spec, and automatically records it in **Rejected paths** and Invention Memory (`rejection`) so Ember stops pushing that direction.
- **Direct edit / Add / Delete:** Writes immediately as **Confirmed** and increments `spec_version`.

When a proposal targets an existing **Confirmed** entry, both the current wording and the proposed wording appear on that card until the inventor clicks **Accept** or **Reject**.

## How every Ember call reads the spec

Because the spec is compact and curated (only confirmed facts and explicit boundaries, separated from external research reports), the **Confirmed Spec** forms the deterministic **Identity Frame** at the front of every `muse-ember-1.0` request:

1. **Front cacheable prefix:** Static instructions + Reasoning Anchor Protocol + the Confirmed Spec (`Concept & mechanism`, `How it differs / Not this`, `Key constraints`). Because this prefix only changes when `spec_version` increments, consecutive turns hit Meta's cached input rate (`$0.004/M` instead of `$0.10/M`).
2. **After the cache boundary:** Targeted `<invention_guardrails>` retrieved from [invention-memory.md](invention-memory.md) (`distinction`, `rejection`, `drift_correction`, `rationale`, `video_grounding`), any outside evidence for the current step, the 3-turn verbatim chat tail, and the current ask.

Whenever a confirmed spec entry is edited, replaced, or deleted, its linked `rationale` or `video_grounding` record in Invention Memory automatically flips to `status = 'superseded'` so an older version of the mechanism is never retrieved back into context.

## How Ember proposes updates

A single `muse-ember-1.0` turn answers in chat and returns structured `spec_proposals` (`add`, `replace`, or `reject_branch`). Ember never runs a background rewrite of the spec on its own.

- After watching the **Show the idea** walkthrough ([show-the-idea.md](show-the-idea.md)), Ember proposes initial items across `Concept & mechanism`, `How it differs / Not this`, and `Key constraints`. Sending a new video take retires still-pending proposals from the previous take while leaving confirmed entries untouched.
- When a card on **`Viability Verdict`** surfaces a patent overlap or engineering trap that makes the inventor want to adjust the design, clicking **Discuss / Challenge in Chat →** brings that finding into `Define & Show` so Ember can propose a concrete spec update for the inventor to accept or reject.
