# Portfolio relative ranking & comparative strategy

InventIt scores each invention on its own merits in **`Viability Verdict`** (0–100 Potential Score + Evidence Confidence). However, absolute scoring in a silo has an inherent blind spot: two inventions can achieve nearly identical isolated scores (e.g., a *Bluetooth Walkie Talkie* scoring **45** and a *Freeze Tag Active Game* scoring **44**), yet their real-world commercial viability differs vastly.

The Walkie Talkie faces dense patent thickets, RF certification, multi-layer PCBs, and cheap commodity competitors. The Freeze Tag game enjoys clear patent whitespace, single-cavity injection molding, and only two weak incumbents. In real life, the Freeze Tag game is significantly more viable to build and sell.

**Portfolio Relative Ranking** and the **Portfolio Strategy Advisor** provide macro-level calibration across vetted inventions without leaking chats, sketches, or low-level memory records between ideas.

---

## The two levels of reasoning in InventIt

| Level | Where it lives | What Muse Ember reads | Purpose |
| --- | --- | --- | --- |
| **Micro (Per-Invention)** | `Define & Show` & `Viability Verdict` | Raw sketches, walkthrough video MP4, per-invention chat, 4-block Live Spec, isolated `sqlite-vec` + `FTS5` memory, SerpApi patent cards, competitor URLs. | Genuine mechanical grounding and isolated viability scoring without cross-contamination. |
| **Macro (Portfolio)** | `All Inventions` | Compact **Invention Dossiers** (confirmed spec summary + viability verdict brief + criteria breakdown). | Cross-invention calibration, relative stack-ranking, trade-off analysis, and capital allocation strategy. |

---

## Zero-token SQLite Dossier Capsule

Never dump raw chat transcripts, video frames, or vector chunks into the portfolio context window. Instead, InventIt generates a deterministic, high-signal **Invention Dossier** directly from existing SQLite tables at **$0 LLM cost**:

```yaml
Invention: Bluetooth Walkie Talkie (Isolated Score: 45, Confidence: 85%)
- Concept & Mechanism: Short-range 2.4GHz mesh transceiver with push-to-talk collar clip.
- Key Constraints: Sub-50ms latency, water-resistant housing, rechargeable LiPo.
- Patent Landscape: 6 close publications; US1049281 crowds antenna/pairing mechanism.
- Competitor Density: 14+ direct products ($15-$45 range, high review volume).
- Ease to Market & Troubles: FCC Part 15 compliance required, RF calibration, multi-layer PCB.
- Real Need vs. Market Bloat: High bloat; commodity imports dominate price floor.
- Strongest Advantage vs. Biggest Risk: Reliable local mesh / Extreme margin compression.

Invention: Freeze Tag Active Game (Isolated Score: 44, Confidence: 80%)
- Concept & Mechanism: Inertial motion sensor with mechanical lock-out latch and chest strap.
- Key Constraints: Child-safe materials, drop-proof, sub-$5 Bill of Materials.
- Patent Landscape: 1 loose patent (expired 2018); clear mechanical whitespace.
- Competitor Density: 2 niche products ($29-$39, low review volume, fragile latches).
- Ease to Market & Troubles: Single-cavity plastic injection mold, off-the-shelf coin cell.
- Real Need vs. Market Bloat: Real gap for durable physical group game.
- Strongest Advantage vs. Biggest Risk: Clear patent path & low tooling / Retail distribution friction.
```

Each dossier is only **~150–200 tokens**. Ten fully vetted inventions consume under **2,000 input tokens**—costing less than **$0.0005** per turn.

---

## Cohort & neighborhood comparison ("The Bubble Bracket")

Evaluating 30+ inventions all at once in one prompt is wasteful and dilutes reasoning. InventIt structures macro-comparisons into two modes:

### 1. Neighborhood calibration (±7 Points)
When a new invention is rated, it enters the ranking ladder against its immediate score neighbors (e.g., scores within ±7 points). Muse Ember performs a head-to-head calibration:
- Evaluates relative execution hurdles: capital needed, tooling complexity, regulatory barriers (e.g. FCC/FDA vs. passive mechanical), patent congestion, and incumbent entrenchment.
- Re-orders the pair or triad with an explicit 2-sentence rationale, adjusting the **Effective Portfolio Rank** without erasing the underlying objective criteria score.

### 2. User-driven cohorts
The inventor can select specific cohorts from the `All Inventions` list:
- **By Category/Domain:** Compare all hardware gadgets vs. outdoor gear.
- **Top Contenders:** Compare the top 5 highest-confidence ideas.
- **Capital Constraints:** "Rank my top 8 ideas by speed-to-market assuming a $2,500 prototype budget."

---

## Portfolio Strategy Chat with Muse Ember

Beside or below the Stack-Ranked Leaderboard in `All Inventions`, the inventor has direct access to the **Portfolio Strategy Advisor**:

### Capabilities
- **Capital & Resource Allocation:** *"I have $5,000 and 10 hours a week. Which of my 4 scored inventions should I fund first, and why?"*
- **Head-to-Head Showdowns:** *"Compare the Freeze Tag Game and Bluetooth Walkie Talkie on defensibility and time-to-first-dollar."*
- **Portfolio Gap Analysis:** *"Across my 6 inventions, which one has the cleanest patent moat, and which is an engineering trap?"*
- **Pivot & Synergies:** *"Could the sensor mechanism from the Freeze Tag game be repurposed into my Bike Canopy locking latch?"*

### Privacy and isolation invariants
1. Portfolio Chat turns read **only confirmed specs and finalized verdict reports**; they never inspect private per-invention chat messages or rejected exploratory proposals.
2. Decisions made in Portfolio Chat do not unilaterally rewrite an invention's individual spec; changes are routed back to that invention's `Define & Show` workspace as an inventor-reviewed update.

---

## UI: The Portfolio Stack-Rank View

Inside `All Inventions`, a toggle switches between the **Card Grid** (overview) and the **Stack-Rank Leaderboard**:

| Rank | Invention | Potential Score & Conf. | Patent Freedom | Build Complexity | Market Crowding | Top Advantage vs. Primary Dealbreaker | Action |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- | :---: |
| **#1** | **Freeze Tag Active Game** | **44** (80% Conf) <br>*Rank Adj: ↑ +8* | High (Clean whitespace) | Low (Single-cavity mold) | Low (2 weak incumbents) | High durability gap / Retail discovery | [Open →] |
| **#2** | **Bluetooth Walkie Talkie** | **45** (85% Conf) <br>*Rank Adj: ↓ -4* | Low (Crowded US1049281) | High (FCC + RF PCB) | Severe ($15 Amazon floor) | Mesh convenience / Capital & margin squeeze | [Open →] |

Clicking **"Calibrate Ranks with Ember"** runs the comparative evaluation pass across scored items and updates the relative standings with Ember's written justification for each rank movement.
