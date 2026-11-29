# Invention memory

Invention memory keeps `muse-ember-1.0` anchored on a novel invention while it reasons.

Left to its own weights, a model completes an unfamiliar mechanism toward the nearest product it already knows: a gravity latch becomes a spring latch, a passive thermal valve becomes a solenoid, and a niche industrial tool gets graded against a consumer gadget's buyer. That drift gets worse once patent abstracts and competitor pages enter the prompt, because most of the context window is suddenly describing *other* products.

Standard agent episodic memory—storing past task trajectories ("1 past success + 1 past failure") and watching visible output streams for recall tags—misfires on inventions, conflicts with the Live Invention Spec ([invention-spec.md](invention-spec.md)), and runs too late for how `muse-ember-1.0` executes private reasoning on the Meta Model API. This document specifies the memory architecture built specifically for InventIt.

---

## 1. Why standard agent episodic memory misfires on inventions

Task-runner agents remember **how a discrete job succeeded** (commands run, exit codes, pitfalls). InventIt has to maintain **what a non-existent thing is—and is not—across iterative design and adversarial research**. Six differences force a purpose-built design:

| Where generic episodic memory fails | Typical task-agent approach | Why that misfires in InventIt |
| --- | --- | --- |
| **1. Recipes vs. evolving identity** | Retrieves 1 "Golden Path Success" + 1 "Pitfall" from past completed episodes. | An invention pivots. If turn 2 used a spring latch and turn 6 switched to a magnetic detent, retrieving turn 2's "Golden Path Success" puts an obsolete design back into the prompt alongside the current spec. |
| **2. Auto-indexing turns poisons truth** | Indexes every finished turn's summary and key actions automatically. | In InventIt, Ember only *proposes* (`Proposed`); the inventor *confirms* (`Confirmed`). Indexing Ember's own reply before the inventor accepts it turns unaccepted guesses into "memories" on the next turn. |
| **3. Private reasoning runs before streaming** | Watches visible output streams for `<recall>...</recall>`, kills the stream, splices text into an assistant prefix, and restarts. | On Meta's Model API (`MetaReasoning.md`), raw chain-of-thought is private (`reasoning_content` is redacted to empty for external keys) and finishes **before** the first visible token streams. Waiting for `<recall>` in visible text fires *after* Ember has already reasoned—and drifted—without that memory, and aborting mid-stream discards `reasoning.encrypted_content` and breaks structured JSON output. |
| **4. Split-brain with the Invention Spec** | Stores a separate static brief and unlinked `decisions` table. | InventIt already maintains a live four-block Invention Spec ([invention-spec.md](invention-spec.md)). An unlinked brief and decisions store will contradict the Spec whenever an entry is edited or replaced. |
| **5. Prompt-cache invalidation** | Injects dynamic `<episodic_context>` into the system prompt on every turn. | Mutating the leading system prefix on every turn busts Meta prompt caching (`$0.10/M` uncached vs. `$0.004/M` cached—a 25× difference). |
| **6. Dense vectors blur exact mechanics** | Relies on dense embeddings alone or shell-command entities. | Dense embeddings blur dimensions (`18°`, `0.4 mm`), materials (`nitinol`, `PTFE`), coined part names (`flex-throat`), and patent publication numbers (`US20240123456A1`). |

---

## 2. Division of labor: Spec vs. Memory vs. Comparisons vs. Chat

InventIt keeps four distinct layers scoped by `invention_id`. No layer is allowed to impersonate another:

| Layer | Question it answers | Source of truth? | How it enters an Ember request |
| --- | --- | --- | --- |
| **1. Identity frame (Confirmed Spec)** | *What is this invention right now, how does it differ, and what are its key constraints?* | **Yes.** Assembled deterministically by `invention_id` from the live Confirmed Spec (`Concept & mechanism`, `How it differs / Not this`, `Key constraints`). Never similarity-searched. | At the front of the request right after static instructions, so the prefix caches across turns. |
| **2. Invention memory (Guardrails & lineage)** | *Why does this mechanism work this way? What did we rule out? Where did Ember previously drift toward a lookalike? What motion did the walkthrough video show?* | **Guardrail & rationale.** Subordinate to `Confirmed` Spec entries; linked to `spec_entry_id` and `spec_version` so replaced claims auto-retire. | Dynamic `<invention_guardrails>` block placed *after* the cacheable prefix, plus mid-reasoning `recall_invention` tool lookups. |
| **3. Comparison shelf (Patents & products)** | *What exists in the field, what job does it share, and where does this invention part from it?* | **External evidence only** (cited source). Stored in its own table so searching for "valve seal" never returns a patent claim as if it were this invention's design. | Included only in Viability Verdict steps or when `recall_invention` queries `scope="comparisons"`. |
| **4. Conversation history** | *What did the inventor and Ember say?* | **Discussion only.** Raw chat is never treated as confirmed spec until accepted into the Spec. | Verbatim tail (last 3 inventor + 3 Ember messages) plus up to 3 retrieved older exchanges labeled `discussion_not_confirmed`. |

InventIt stores all four in its own local SQLite database (`data/inventit.db` + vector/FTS tables). Embeddings run locally on CPU via Ollama `nomic-embed-text:latest` (`768-d`).

---

## 3. What Invention Memory stores (the five concept records)

Instead of procedural task episodes, Invention Memory stores five atomic record kinds designed to hold a novel concept steady under Nearest-Neighbor Gravity:

### 3.1 `distinction` — Contrastive anti-attractor

Models hold onto unfamiliar concepts best **contrastively**: naming the exact familiar archetype the model's weights want to snap to, and naming the mechanical or functional fork where this invention diverges.

- **Shape:** `attractor` (the familiar product/mechanism) + `fork` (how this invention works instead) + `never_assume` (properties of the attractor that do not apply here).
- **Example:** *"Attractor: peristaltic dosing pump. Fork: fluid advances by passive thermal expansion of a sealed wax plug during wash cycles, not a motor-driven roller. Never assume: wiring, battery, motor stall torque, or electronic flow rate control."*
- **Created when:** The inventor states "this is not X", corrects a comparison in chat, or completes Patent Search / Semantic Product Discovery.

### 3.2 `rejection` — Killed branch + reason

Every ruled-out part, material, manufacturing path, or buyer segment, paired with *why* it was killed.

- **Shape:** `rejected_claim` + `reason`.
- **Example:** *"Rejected: silicone check-valve flap. Reason: swells in hydrocarbon solvent; requirement mandates fluoropolymer or metal-only wetted path."*
- **Created when:** Automatically written whenever the inventor clicks **Reject** on a Spec proposal, moves an entry to `Rejected`, or explicitly rules out an option in chat.

### 3.3 `drift_correction` — Caught model substitution

The highest-priority warning in the store: a record of a moment where Ember silently substituted a standard part, wrong physics, or a lookalike's customer, and was corrected.

- **Shape:** `wrong_assumption` + `correction`.
- **Example:** *"Drift caught: treated target buyer as home kitchen consumers because candidate coffee grinders sell to them. Correction: spec is strictly for mobile field soil-sampling rigs."*
- **Created when:** The inventor corrects Ember in chat, rejects a proposal with a correction note, or disputes a criterion score on the Rating screen.

### 3.4 `rationale` — Causal "why" behind an accepted mechanism

The Live Spec holds *what* is confirmed; `rationale` holds *why* that choice stands so Ember does not optimize away load-bearing physics when evaluating manufacturing or proposing changes later.

- **Shape:** `claim` + `because` + `spec_entry_id` + `created_version`.
- **Example:** *"Claim: scraper blade sits at 18° to the drum tangent. Because: steeper angles jam wet clay in the throat without a second auger."*
- **Lifecycle rule:** Every `rationale` row is tied to `spec_entry_id`. If that Spec entry is edited, replaced, or deleted, the old `rationale` row is immediately marked `status = 'superseded'`. Active retrieval never serves superseded rationales as current design truth.

### 3.5 `video_grounding` — Spatial and kinematic anchors from "Show the idea"

Ember watches the edited walkthrough MP4 (recorded over the inventor's finished sketch sheet: `perspective`, `front`, `side`, `top`, `how it moves`) once on the video turn (`show-the-idea.md`). Re-sending a large video on every later text turn would burn the $10 contest budget and risk crossing the 200K long-context pricing cliff.

- **Shape:** `view` + `moving_parts` + `motion_sequence` + `spoken_constraint`, linked to the accepted video-sourced `spec_entry_id` and `asset_id`.
- **Example:** *"View: how it moves + side. Sequence: collar slides down 12 mm first to unlock the jaws, then torsion bar rotates the head 90°; housing stays fixed to the rail."*
- **Created when:** Spec proposals from an idea-video watch are **accepted** by the inventor (retired automatically if superseded by a later edit or accepted replacement).

---

## 4. Guiding `muse-ember-1.0` through reasoning

Because `muse-ember-1.0` runs its private chain of thought *before* emitting visible text (`MetaReasoning.md`), concept guidance cannot wait until visible tokens stream out. InventIt guides Ember at **three checkpoints**: before reasoning starts, inside the reasoning tool loop, and at structured output commit.

```text
Inventor turn / task step (scoped to invention_id)
  │
  ├─ Checkpoint 1: Pre-reasoning assembly
  │    ├─ [Cached Prefix] Static instructions + Reasoning Anchor Protocol
  │    ├─ [Cached Prefix] Deterministic Identity Frame (Confirmed Spec)
  │    ├─ [Dynamic] Step evidence (patent records / web_search product candidates)
  │    ├─ [Dynamic] Targeted <invention_guardrails> (hybrid sqlite-vec + FTS5 on this ask)
  │    └─ [Dynamic] Verbatim chat tail (3 turns) + retrieved chat context + current ask
  │
  ├─ Checkpoint 2: Mid-reasoning active recall (/v1/responses tool loop)
  │    └─ Ember private reasoning runs (effort set per step)
  │         │
  │         └─ Uncertain about a constraint, part, prior rejection, or comparison?
  │              ├─ Emits function_call: recall_invention(query, scope) + encrypted_content
  │              ├─ Server searches ONLY this invention_id locally (vec + FTS5)
  │              ├─ Thread UI shows the Recall Pause beat (question + hit or explicit miss)
  │              └─ Server replays encrypted_content + tool output (max 3 recalls/turn)
  │                   └─ Ember resumes reasoning WITH the boundary in context
  │
  └─ Checkpoint 3: Structured commit & Concept Lock check
       ├─ concept_lock: governing difference, neighbor resisted, unverified assumptions
       ├─ visible reply / verdict section output
       ├─ spec_proposals (validated; never auto-applied to Confirmed entries)
       └─ inventor_stated_guards (only explicit boundaries/corrections the inventor stated)
```

### 4.1 Checkpoint 1 — Cache-safe prompt layout and targeted pre-fetch

To take advantage of Meta prompt caching (`$0.004/M` cached vs. `$0.10/M` uncached) while still adapting to each turn:

1. **Front prefix (stable across turns until `spec_version` changes):**
   - System instructions and the **Reasoning Anchor Protocol** (instructing Ember to treat the Identity Frame as hard physics/spec, treat everything outside `Confirmed` Spec entries as unverified or proposed, and call `recall_invention` before guessing).
   - **Identity Frame** loaded by primary key (`invention_id`), never by vector search:
     - `Concept & mechanism` (`Confirmed` entries).
     - `How it differs / Not this` (`Confirmed` entries).
     - `Key constraints` (`Confirmed` entries).
2. **Dynamic turn context (after the cacheable prefix):**
   - Step-specific evidence (e.g., trimmed patent hits or `comparison_cards` during the Viability Verdict pipeline).
   - `<invention_guardrails>` retrieved locally for `query = step_type + current_ask + mentioned_parts` (`WHERE invention_id = ? AND status = 'active'`):
     - **Guardrails (up to 3):** Highest-scoring `drift_correction`, `rejection`, and task-specific `distinction` rows above the hybrid threshold.
     - **Mechanism & kinematic anchors (up to 2):** Highest-scoring active `rationale` and `video_grounding` rows explaining parts touched by this turn.
   - If no active rows clear the minimum relevance floor, `<invention_guardrails>` is omitted rather than padded with weak matches. Never backfill from another invention.

### 4.2 Checkpoint 2 — Mid-reasoning recall via `/v1/responses` tool loop

InventIt calls `muse-ember-1.0` on the **Responses API** (`POST /v1/responses`) with `include: ["reasoning.encrypted_content"]`.

Instead of relying solely on text-stream interruption after private reasoning is already over, InventIt exposes a local tool to Ember:

```json
{
  "type": "function",
  "name": "recall_invention",
  "description": "Look up this invention's rejected branches, distinctions from lookalikes, mechanism rationales, video kinematics, or comparison cards BEFORE assuming a part, material, power source, buyer, or claim.",
  "parameters": {
    "type": "object",
    "properties": {
      "query": {
        "type": "string",
        "description": "Specific part, constraint, mechanism question, or patent/product identifier."
      },
      "scope": {
        "type": "string",
        "enum": ["guardrails", "mechanism", "comparisons", "chat", "all_invention"]
      }
    },
    "required": ["query", "scope"],
    "additionalProperties": false
  }
}
```

Why this works with `muse-ember-1.0`'s reasoning model rather than against it:

1. **Fires inside reasoning, before drift hardens.** Ember decides during its internal reasoning pass that it needs to verify whether a battery, seal material, or buyer was already discussed or rejected, emits `recall_invention`, and pauses before generating its final answer.
2. **Preserves private reasoning state.** Replaying the returned `reasoning` item's `encrypted_content` alongside the `function_call_output` lets Ember continue its chain of thought with the recalled fact in hand, rather than throwing away its reasoning and starting cold.
3. **Keeps structured outputs intact.** Because the final assistant output arrives after tool resolution, structured JSON validation for `spec_proposals`, viability findings, and `concept_lock` works cleanly without stitched partial text.
4. **Visible Recall Pause in the UI (`screens.md`).** When `recall_invention` fires on the stream, `Define & Show` renders the pause beat in the chat thread: the question Ember asked and the memory record returned (or an explicit miss).
5. **Explicit miss rule.** When nothing matches inside this `invention_id`, the tool returns:
   ```text
   NO_RECORD_IN_INVENTION: No confirmed entry, rejection, or rationale matched "<query>".
   Do not fill the gap from a familiar product. Treat it as an open unknown, ask the inventor, or list it under Likely Troubles & Unknowns.
   ```
6. **Hard cap and spend logging.** At most **3 recalls** run in a single turn. After the 3rd recall, `tool_choice` is locked to `"none"` so Ember must conclude. Every round-trip is its own `/v1/responses` call and is logged individually in the usage ledger from the returned token counts.
7. **Stream markup safety.** If Ember ever writes a literal `<recall>...</recall>` tag in visible text instead of invoking the tool, the stream reader strips the tag, runs the same local lookup if budget remains in the 3-recall cap, and never leaks raw XML tags into the chat thread.

### 4.3 Checkpoint 3 — `concept_lock` self-check and the Challenge Pass

Because `muse-ember-1.0` is tuned for fast execution (`MuseEmber.md`), schema structure reinforces prompt instructions. Every substantive turn's structured response includes a compact `concept_lock` object generated right before `reply` / findings and `spec_proposals`:

- `governing_distinction`: One sentence naming the confirmed property of *this* invention that governed the response.
- `neighbor_resisted`: Which familiar product or patent archetype Ember avoided conflating with this invention on this step (or `null` if none applied).
- `unverified_assumptions`: Any assumption touched during reasoning that is *not* yet `Confirmed` in the Spec. In `Define & Show` these surface as clarifying questions or `Proposed` constraints; in `Viability Verdict` they feed **Likely Troubles & Unknowns** rather than sneaking in as established truth.

During the **Viability Score** step (`rating.md`), Pass 2 (the **Challenge Pass** on `muse-ember-1.0`) automatically receives all active `drift_correction` and `rejection` records plus `unverified_assumptions` from Pass 1, specifically checking whether Pass 1 accidentally scored the neighbor product's feasibility, differentiation, or audience instead of this invention's.

---

## 5. How memory behaves across `Define & Show` and `Viability Verdict`

| Workflow step | What pre-turn retrieval prioritizes | What gets written back (and when) |
| --- | --- | --- |
| **New invention (1 sentence)** | Identity Frame only (the initial `Concept & mechanism` sentence). Memory store is empty; nothing is fabricated. | None until further clarification or edits. |
| **Show the idea (Walkthrough video)** | Identity Frame + active `distinction` / `rejection` guards so Ember reads the drawn views and voiceover as *this* idea, not a generic object. | Inline `spec_proposals` appear on the Live Spec. **On Accept**, `video_grounding` and `rationale` rows are indexed and linked to `spec_entry_id`. |
| **Dialing in the Spec & Chat** | Guards + rationales matching mentioned parts and constraints. | **Direct edit / Accept:** indexes `rationale` (or `distinction`), supersedes replaced entry's old row. **Reject:** moves to `Rejected paths` and indexes a `rejection` guard. |
| **Patent check (Google Patents / SerpApi)** | Confirmed mechanism + `distinction` + `rejection` terms aim the search query and stop Ember from renaming a familiar patent mechanism into this invention. | Trimmed patent hits go to `comparison_cards`. Key mechanical forks ("US2024... uses X; we use Y") become `distinction` guards. |
| **Real Need vs. Market Bloat** | Patent `distinction` guards + `video_grounding` + `rejection` rows aim `web_search` and separate cheap lookalikes from products that genuinely solve the same need. | Sourced URLs go to `comparison_cards`. Functional forks sharpen `distinction` guards; bloat/need verdict populates `Viability Verdict`. |
| **Ease to Market & Likely Troubles** | `video_grounding` (the hard motion shown on the sheet), material/process `rejection` rows, and buyer `distinction` / `drift_correction` guards so Ember grades *this* build and *this* buyer. | Structured findings populate `Viability Verdict` without overwriting the Confirmed Spec. |
| **Score + Challenge pass** | Pass 1 reads Spec + verdict findings + active guards. Pass 2 (Challenge) pulls `drift_correction`, `rejection`, and `unverified_assumptions` to audit Pass 1. | Score disagreement by the inventor writes a `drift_correction` / `rationale` record so future assessments keep that critique in view. |

---

## 6. Write-back discipline and Spec sync

InventIt keeps memory clean and under the $10 contest credit with four write rules:

1. **Zero extra Ember calls for memory extraction.**
   - UI actions (**Accept**, **Reject**, **Direct Edit**, **Delete**, **Criterion Disagreement**) write structured memory records deterministically in Python at **zero LLM token cost**.
   - On chat turns where the inventor states a hard negative or corrects Ember in plain text (*"no, there is no pump—gravity feeds the chamber"*), Ember's existing structured turn response emits an `inventor_stated_guards` item (`rejection`, `distinction`, or `drift_correction`) in the same call (~40–100 output tokens, zero extra round-trips).
2. **Never index unaccepted Ember proposals as truth.**
   - Ember cannot write `rationale` or `video_grounding` rows on its own. Those are created **only** when the inventor writes/edits a `Confirmed` Spec entry or clicks **Accept** on an inline proposal.
3. **Automatic superseding on Spec edits (no stale-concept resurrection).**
   - When Spec entry `E1` is edited, replaced, or deleted at `spec_version = V_new`, any `rationale` or `video_grounding` row linked to `E1` immediately flips to `status = 'superseded'`, and the updated text is embedded at `V_new`.
4. **Local deduplication on write (no background LLM consolidator needed).**
   - Before inserting a new `memory_items` row, InventIt embeds the text locally with `nomic-embed-text` and checks active rows of the same `(invention_id, kind)`. If an active row has cosine similarity `> 0.88`, the new row supersedes the older row cleanly in SQLite without spending model tokens.

---

## 7. Hybrid retrieval, isolation, and local storage schema

### 7.1 Hybrid search: `sqlite-vec` + SQLite `FTS5`

Pure dense embeddings catch conceptual paraphrases (*"power source"* ↔ *"passive wax thermal expansion"*), while `FTS5` BM25 catches exact part names, numbers, materials, and application IDs (*"18°"*, *"PTFE"*, *"flex-throat"*, *"18/204,991"*).

Every lookup runs strictly inside `invention_id` and blends both scores:

```text
final_score = 0.70 * cosine_similarity(vec) + 0.30 * normalized_bm25(fts5) + kind_boost
```

- `drift_correction` and `rejection` receive a `+0.08` priority boost on guardrail queries so known traps beat generic notes when similarity is close.
- If Ollama is down or `nomic-embed-text` is unavailable:
  - `/health` and **Settings** mark local semantic embeddings as down (`screens.md`).
  - Chat still runs. Semantic vector search is skipped without fabricating hits; exact `FTS5` keyword lookups inside this invention still work and are labeled `lexical_only` (or return an explicit empty semantic recall when no exact keyword matches).

### 7.2 Isolation invariants

- Every table carries `invention_id NOT NULL` indexed on every query.
- `Identity Frame`, `rationale`, `video_grounding`, `distinction`, `rejection`, `drift_correction`, `comparison_cards`, and `messages` **never** cross inventions in normal turns.
- `Cross-invention lookup is off.` Even if two inventions share a word like `"hinge"` or `"solar"`, Invention A never sees Invention B's Spec, chat, memory items, or comparisons.
- Comparison rows (`comparison_cards`) live in their own table and are searched **only** when `scope="comparisons"` or when assembling Patent / Similar Product packets. They are always wrapped in `<external_comparison source="...">` with `why_this_invention_differs` attached so Ember cannot mistake prior art for the user's spec.

### 7.3 SQLite schema

```sql
-- Atomic concept-holding records (guardrails, rationales, video kinematics)
CREATE TABLE memory_items (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN (
        'distinction',
        'rejection',
        'drift_correction',
        'rationale',
        'video_grounding'
    )),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'superseded')),
    summary_text TEXT NOT NULL,          -- concise distilled text that gets embedded + FTS indexed
    detail_json TEXT NOT NULL,           -- structured fields (attractor/fork, claim/because, view/motion)
    source_type TEXT NOT NULL,           -- inventor | accepted_proposal | rejected_proposal | video | chat_correction | patent_diff | product_diff | rating_dispute
    spec_entry_id TEXT,                  -- nullable; links rationale/video_grounding to live Spec entry
    asset_id TEXT,                       -- nullable; links video_grounding to the watched take
    created_version INTEGER NOT NULL,
    superseded_version INTEGER,
    superseded_by_id TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_memory_items_lookup
    ON memory_items(invention_id, status, kind);
CREATE INDEX idx_memory_items_spec_entry
    ON memory_items(spec_entry_id) WHERE spec_entry_id IS NOT NULL;

-- 768-d local nomic-embed-text vectors via sqlite-vec
CREATE VIRTUAL TABLE vec_memory_items USING vec0(
    memory_id TEXT PRIMARY KEY,
    invention_id TEXT PARTITION KEY,
    embedding float[768]
);

-- Exact mechanical terms, dimensions, materials, coined part names
CREATE VIRTUAL TABLE fts_memory_items USING fts5(
    memory_id UNINDEXED,
    invention_id UNINDEXED,
    kind UNINDEXED,
    summary_text,
    tokenize = 'porter unicode61'
);

-- Isolated external evidence (prior art patents & candidate products — never mixed into concept memory)
CREATE TABLE comparison_cards (
    id TEXT PRIMARY KEY,
    invention_id TEXT NOT NULL REFERENCES inventions(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('patent', 'product')),
    external_id_or_url TEXT NOT NULL,    -- patent publication number or verified product URL
    title TEXT NOT NULL,
    shared_function TEXT NOT NULL,       -- semantic overlap: what job both do
    how_invention_differs TEXT NOT NULL, -- explicit fork keeping the invention separate
    evidence_json TEXT NOT NULL,         -- dates, claims, price, review count, source link
    created_rev INTEGER NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_comparison_cards_invention
    ON comparison_cards(invention_id, kind, archived);

-- Older chat exchanges for this invention (last 3 turns stay verbatim; older turns searched here)
CREATE VIRTUAL TABLE vec_conversation_turns USING vec0(
    turn_id TEXT PRIMARY KEY,
    invention_id TEXT PARTITION KEY,
    embedding float[768]
);
```

---

## 8. Reasoning Anchor Protocol (system prompt contract)

The static prefix on every `muse-ember-1.0` request includes this compact contract before the Identity Frame:

```text
INVENTION ANCHOR PROTOCOL:
1. You are working on ONE novel invention that does not exist in your training weights.
   Never complete missing details from the nearest familiar product, patent, or industry norm.
2. AUTHORITY ORDER:
   (a) Confirmed Spec entries in <invention_identity> are current truth.
   (b) <invention_guardrails> list rejected branches, caught drift, and distinctions from lookalikes. Do not re-propose rejected branches unless the inventor explicitly asks to reopen them.
   (c) <external_comparison> records describe OTHER people's patents or products—never copy their parts, buyers, or claims into this invention.
   (d) Chat history and unconfirmed assumptions are discussion/hypotheses, not confirmed spec.
3. BEFORE ASSUMING: If you are uncertain about a mechanism detail, power source, material, dimension, target user, or whether an idea was already rejected, call `recall_invention` before committing to your answer.
4. UNKNOWN STAYS UNKNOWN: If `recall_invention` returns NO_RECORD_IN_INVENTION and the Confirmed Spec does not state it, keep it unknown, ask in chat, or surface it under Likely Troubles & Unknowns. Never state an unconfirmed guess as a fact about the invention.
```
