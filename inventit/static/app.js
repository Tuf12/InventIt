(() => {
  "use strict";

  const SPEC_BLOCK_META = [
    {
      key: "concept_mechanism",
      title: "1. Concept & mechanism",
      hint: "What the invention is, the problem it solves, and how it physically operates.",
      addPlaceholder: "Add a confirmed mechanism or operating detail…",
      needsReason: false,
    },
    {
      key: "how_it_differs",
      title: "2. How it differs / Not this",
      hint: "Explicit boundaries separating this idea from familiar products or lookalikes.",
      addPlaceholder: "e.g., Not a motorized valve—actuated solely by float buoyancy…",
      needsReason: false,
    },
    {
      key: "key_constraints",
      title: "3. Key constraints",
      hint: "Target user, environment, materials, power/cost limits, and non-negotiables.",
      addPlaceholder: "e.g., Zero batteries or electronics; must tolerate hydrocarbon solvent…",
      needsReason: false,
    },
    {
      key: "rejected_paths",
      title: "4. Rejected paths",
      hint: "Ruled-out branches paired with why they were killed so Ember never re-offers them.",
      addPlaceholder: "Ruled-out part, material, or approach…",
      needsReason: true,
    },
  ];

  const CRITERIA_META = [
    { key: "problem_need", label: "Problem / need", weight: 15 },
    { key: "differentiation", label: "Differentiation", weight: 15 },
    { key: "patentability", label: "Patentability", weight: 10 },
    { key: "feasibility", label: "Feasibility", weight: 15 },
    { key: "market_potential", label: "Market potential", weight: 15 },
    { key: "economic_viability", label: "Economic viability", weight: 10 },
    { key: "practical_advantage", label: "Practical advantage", weight: 10 },
    { key: "development_readiness", label: "Development readiness", weight: 10 },
  ];

  const state = {
    runtime: null,
    usage: null,
    inventions: [],
    activeInventionId: null,
    activeDetail: null,
    subview: "define", // "define" | "verdict"
    screen: "list",    // "list" | "invention" | "settings"
    studioCollapsed: false,
    openAddBlock: null,
    editingEntryId: null,
  };

  const $ = (id) => document.getElementById(id);

  function escapeHtml(value) {
    const str = value == null ? "" : String(value);
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showError(msg) {
    const banner = $("global-error-banner");
    $("global-error-text").textContent = msg;
    banner.classList.remove("hidden");
  }

  function clearError() {
    $("global-error-banner").classList.add("hidden");
  }

  async function apiFetch(url, options = {}) {
    const opts = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    const resp = await fetch(url, opts);
    let data = null;
    try {
      data = await resp.json();
    } catch (_) {
      data = null;
    }
    if (!resp.ok) {
      const detail = (data && (data.detail || data.error)) || `Request failed (${resp.status})`;
      throw new Error(detail);
    }
    return data;
  }

  // --- Routing ---

  function navigateHash(hash) {
    if (window.location.hash === hash) {
      handleRoute();
    } else {
      window.location.hash = hash;
    }
  }

  async function handleRoute() {
    clearError();
    const raw = (window.location.hash || "#/list").replace(/^#/, "");
    const parts = raw.split("/").filter(Boolean);

    if (parts[0] === "settings") {
      state.screen = "settings";
      state.activeInventionId = null;
      renderAll();
      return;
    }

    if (parts[0] === "inventions" && parts[1]) {
      const invId = parts[1];
      const sub = parts[2] === "verdict" ? "verdict" : "define";
      state.screen = "invention";
      state.subview = sub;
      if (state.activeInventionId !== invId || !state.activeDetail) {
        try {
          state.activeInventionId = invId;
          state.openAddBlock = null;
          state.editingEntryId = null;
          state.activeDetail = await apiFetch(`/api/inventions/${encodeURIComponent(invId)}`);
        } catch (err) {
          showError(err.message);
          state.screen = "list";
          state.activeInventionId = null;
          state.activeDetail = null;
          window.location.hash = "#/list";
          renderAll();
          return;
        }
      }
      renderAll();
      return;
    }

    state.screen = "list";
    state.activeInventionId = null;
    renderAll();
  }

  async function refreshBootstrap() {
    const data = await apiFetch("/api/bootstrap");
    state.runtime = data.runtime;
    state.usage = data.usage;
    state.inventions = data.inventions || [];
  }

  // --- Renderers ---

  function renderSpendAndRail() {
    const usage = state.usage || {
      call_count: 0,
      total_usd: 0,
      incomplete: false,
      threshold_usd: 8.0,
      warn_active: false,
    };
    const runtime = state.runtime;

    $("rail-invention-count").textContent = String(state.inventions.length);
    $("nav-all-inventions").classList.toggle("active", state.screen === "list");
    $("nav-settings").classList.toggle("active", state.screen === "settings");

    // Rail inventions list
    const listEl = $("rail-invention-list");
    if (state.inventions.length === 0) {
      listEl.innerHTML = `<div class="rail-empty-note">No inventions yet</div>`;
    } else {
      listEl.innerHTML = state.inventions
        .map((inv) => {
          const isSelected = state.screen === "invention" && state.activeInventionId === inv.id;
          const ass = inv.latest_assessment;
          const hasScore = ass && ass.potential_score != null;
          const scoreLabel = hasScore
            ? `${Math.round(ass.potential_score)}${ass.is_preliminary ? "*" : ""}`
            : "—";
          const nextSub = state.screen === "invention" ? state.subview : "define";
          return `
            <button type="button" class="rail-inv-item ${isSelected ? "active" : ""}" data-open-inv="${escapeHtml(inv.id)}" data-open-sub="${escapeHtml(nextSub)}">
              <span class="rail-inv-name">${escapeHtml(inv.name)}</span>
              <span class="rail-score-pill ${hasScore ? "scored" : ""}" title="${hasScore && ass.is_preliminary ? "Preliminary score" : "Potential score"}">${scoreLabel}</span>
            </button>
          `;
        })
        .join("");
    }

    // Spend box & $8 warning
    const usdStr = `$${Number(usage.total_usd || 0).toFixed(4)}${usage.incomplete ? " (incomplete)" : ""}`;
    $("rail-spend-amount").textContent = usdStr;
    const pct = Math.min(100, (Number(usage.total_usd || 0) / 10.0) * 100);
    $("rail-spend-fill").style.width = `${pct.toFixed(1)}%`;
    $("rail-spend-meta").textContent = `${usage.call_count} call${usage.call_count === 1 ? "" : "s"} · $${Number(usage.threshold_usd || 8).toFixed(2)} warn / $10 cap`;
    $("rail-spend-box").classList.toggle("warn", Boolean(usage.warn_active));

    const warnBanner = $("global-spend-warning");
    if (usage.warn_active) {
      $("global-spend-warning-text").textContent = `Computed Muse Ember spend is ${usdStr} (warn threshold $${Number(usage.threshold_usd).toFixed(2)}, contest limit $10.00). Calls remain enabled.`;
      warnBanner.classList.remove("hidden");
    } else {
      warnBanner.classList.add("hidden");
    }

    // Health dot
    const emberOk = runtime && runtime.ember && runtime.ember.api_key_configured;
    const ffmpegOk = runtime && runtime.video && runtime.video.ffmpeg && runtime.video.ffmpeg.available;
    $("rail-health-dot").classList.toggle("warn", !(emberOk && ffmpegOk));
  }

  function renderListScreen() {
    const isEmpty = state.inventions.length === 0;
    $("list-empty-state").classList.toggle("hidden", !isEmpty);
    $("list-populated-state").classList.toggle("hidden", isEmpty);

    if (isEmpty) return;

    const grid = $("invention-cards-grid");
    grid.innerHTML = state.inventions
      .map((inv) => {
        const ass = inv.latest_assessment;
        const hasScore = ass && ass.potential_score != null;
        const scoreText = hasScore ? Math.round(ass.potential_score) : "—";
        const confPct = ass ? Math.round(Number(ass.confidence || 0) * 100) : 0;
        const prelimBadge =
          hasScore && ass.is_preliminary
            ? `<span class="badge badge-prelim">Preliminary</span>`
            : hasScore
            ? `<span class="badge badge-confirmed">High Confidence</span>`
            : `<span>Not rated yet</span>`;

        const deltaNote =
          ass && ass.previous_score != null
            ? `Previously ${Math.round(ass.previous_score)}${ass.moved_criterion ? ` · ${escapeHtml(ass.moved_criterion)}` : ""}`
            : `Spec v${inv.spec_version}`;

        const propNote =
          inv.pending_proposals > 0
            ? `<span class="badge badge-proposed">${inv.pending_proposals} proposal${inv.pending_proposals === 1 ? "" : "s"}</span>`
            : "";

        return `
          <article class="inv-card" data-open-inv="${escapeHtml(inv.id)}" data-open-sub="define" tabindex="0" role="button">
            <div class="inv-card-top">
              <div>
                <h3>${escapeHtml(inv.name)}</h3>
                <p class="inv-card-desc">${escapeHtml(inv.starter_sentence)}</p>
              </div>
              <div class="score-ring ${hasScore ? "has-score" : ""}" title="Potential Score">${scoreText}</div>
            </div>
            <div class="inv-card-foot">
              <div>${hasScore ? `${confPct}% confidence ` : ""}${prelimBadge} ${propNote}</div>
              <span>${deltaNote}</span>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function renderInventionScreen() {
    const detail = state.activeDetail;
    if (!detail) return;

    const inv = detail.invention;
    const runtime = state.runtime || {};
    const emberOk = runtime.ember && runtime.ember.api_key_configured;
    const ffmpegOk = runtime.video && runtime.video.ffmpeg && runtime.video.ffmpeg.available;
    const usptoOk = runtime.uspto && runtime.uspto.api_key_configured;

    $("inv-title").textContent = inv.name;
    $("inv-spec-version").textContent = `Spec v${inv.spec_version}`;

    const totalMem = Object.values(detail.memory_counts || {}).reduce((a, b) => a + b, 0);
    $("inv-memory-summary").textContent = `${totalMem} active memory guardrail${totalMem === 1 ? "" : "s"}`;

    // Two-view tabs
    const isDefine = state.subview === "define";
    $("tab-define").classList.toggle("active", isDefine);
    $("tab-define").setAttribute("aria-selected", String(isDefine));
    $("tab-verdict").classList.toggle("active", !isDefine);
    $("tab-verdict").setAttribute("aria-selected", String(!isDefine));

    const pending = Number(detail.pending_proposals || 0);
    const propPill = $("tab-define-proposals");
    propPill.textContent = String(pending);
    propPill.classList.toggle("hidden", pending === 0);

    // Score chip
    const ass = detail.latest_assessment;
    const scoreChip = $("inv-header-score");
    if (ass && ass.potential_score != null) {
      const conf = Math.round(Number(ass.confidence || 0) * 100);
      scoreChip.innerHTML = `
        <span class="chip-score-num">${Math.round(ass.potential_score)}</span>
        <div>
          <strong>Potential Score</strong>
          <div style="font-size:11.5px;color:var(--ink-muted)">${conf}% confidence ${ass.is_preliminary ? "· Preliminary" : ""}</div>
        </div>
      `;
    } else {
      scoreChip.innerHTML = `<span style="color:var(--ink-muted);font-weight:600">Unrated · Lock spec first</span>`;
    }

    // Missing MODEL_API_KEY banner
    $("missing-ember-key-callout").classList.toggle("hidden", Boolean(emberOk));

    $("subview-define").classList.toggle("hidden", !isDefine);
    $("subview-verdict").classList.toggle("hidden", isDefine);

    // Studio status
    $("studio-ffmpeg-pill").textContent = ffmpegOk ? "ffmpeg (libx264 + AAC) ready" : "ffmpeg missing on PATH";
    $("studio-body").classList.toggle("hidden", state.studioCollapsed);
    $("toggle-studio-body-btn").textContent = state.studioCollapsed ? "Expand Studio" : "Collapse Studio";

    renderChatPanel(detail, emberOk);
    renderSpecPanel(detail);
    renderVerdictView(detail, emberOk, usptoOk);
  }

  function renderChatPanel(detail, emberOk) {
    const thread = $("chat-thread");
    const messages = detail.messages || [];

    if (messages.length === 0) {
      thread.innerHTML = `
        <div class="chat-empty">
          <strong>Conversation scoped to "${escapeHtml(detail.invention.name)}"</strong>
          <p style="margin:8px 0 0">Record a spoken walkthrough above or clarify how your mechanism operates and how it differs from familiar products.</p>
        </div>
      `;
    } else {
      thread.innerHTML = messages
        .map((m) => {
          if (m.role === "recall") {
            const q = (m.metadata && m.metadata.query) || "memory lookup";
            return `
              <div class="recall-beat">
                <strong>Recall Pause · ${escapeHtml(q)}</strong>
                <div>${escapeHtml(m.content)}</div>
              </div>
            `;
          }
          const who = m.role === "inventor" ? "You" : m.role === "ember" ? "Muse Ember" : m.role;
          return `
            <div class="chat-msg ${escapeHtml(m.role)}">
              <span class="chat-msg-meta">${escapeHtml(who)}</span>
              <div class="chat-bubble">${escapeHtml(m.content)}</div>
            </div>
          `;
        })
        .join("");
      thread.scrollTop = thread.scrollHeight;
    }

    $("chat-composer-status").textContent = emberOk
      ? "Live muse-ember-1.0 · Cache-safe Confirmed Spec prefix"
      : "MODEL_API_KEY missing — live calls refused until configured in .env";
  }

  function renderSpecPanel(detail) {
    const container = $("spec-blocks-container");
    const spec = detail.spec || {};

    container.innerHTML = SPEC_BLOCK_META.map((meta) => {
      const entries = spec[meta.key] || [];
      const isAdding = state.openAddBlock === meta.key;

      const entriesHtml =
        entries.length === 0
          ? `<div style="font-size:12.8px;color:var(--ink-muted);font-style:italic">None recorded yet.</div>`
          : entries
              .map((entry) => {
                if (state.editingEntryId === entry.id) {
                  return `
                    <form class="spec-inline-form" data-save-edit="${escapeHtml(entry.id)}">
                      <textarea name="text" rows="3" required>${escapeHtml(entry.text)}</textarea>
                      ${
                        meta.needsReason || entry.reason
                          ? `<input type="text" name="reason" placeholder="Reason / why…" value="${escapeHtml(entry.reason || "")}">`
                          : ""
                      }
                      <div class="spec-inline-btns">
                        <button type="button" class="btn btn-secondary btn-sm" data-cancel-edit>Cancel</button>
                        <button type="submit" class="btn btn-primary btn-sm">Save Confirmed</button>
                      </div>
                    </form>
                  `;
                }

                const badgeClass =
                  entry.status === "confirmed"
                    ? "badge-confirmed"
                    : entry.status === "proposed"
                    ? "badge-proposed"
                    : "badge-rejected";

                const conflictHtml = entry.target_text
                  ? `<div class="spec-conflict-box"><strong>Replaces current:</strong> ${escapeHtml(entry.target_text)}</div>`
                  : "";

                const reasonHtml = entry.reason
                  ? `<p class="spec-entry-reason"><strong>Why:</strong> ${escapeHtml(entry.reason)}</p>`
                  : "";

                const actionsHtml =
                  entry.status === "proposed"
                    ? `
                      <div class="spec-proposal-actions">
                        <button type="button" class="btn btn-primary btn-sm" data-accept-prop="${escapeHtml(entry.id)}">Accept</button>
                        <button type="button" class="btn btn-secondary btn-sm" data-reject-prop="${escapeHtml(entry.id)}">Reject</button>
                        <button type="button" class="btn-ghost" data-start-edit="${escapeHtml(entry.id)}">Edit</button>
                      </div>
                    `
                    : `
                      <div>
                        <button type="button" class="btn-ghost" data-start-edit="${escapeHtml(entry.id)}">Edit</button>
                        <button type="button" class="btn-ghost" data-delete-entry="${escapeHtml(entry.id)}">Remove</button>
                      </div>
                    `;

                return `
                  <article class="spec-entry-card ${entry.status === "proposed" ? "proposed" : ""}">
                    <div class="spec-entry-top">
                      <span class="badge ${badgeClass}">${escapeHtml(entry.status)}</span>
                      <span class="spec-entry-source">${escapeHtml(entry.source)} · v${entry.spec_version}</span>
                    </div>
                    ${conflictHtml}
                    <p class="spec-entry-text">${escapeHtml(entry.text)}</p>
                    ${reasonHtml}
                    ${actionsHtml}
                  </article>
                `;
              })
              .join("");

      const addFormHtml = isAdding
        ? `
          <form class="spec-inline-form" data-submit-add="${escapeHtml(meta.key)}">
            <textarea name="text" rows="2" required placeholder="${escapeHtml(meta.addPlaceholder)}"></textarea>
            ${
              meta.needsReason
                ? `<input type="text" name="reason" placeholder="Why was this ruled out?" required>`
                : ""
            }
            <div class="spec-inline-btns">
              <button type="button" class="btn btn-secondary btn-sm" data-cancel-add>Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm">Add</button>
            </div>
          </form>
        `
        : "";

      return `
        <div class="spec-block">
          <div class="spec-block-head">
            <span class="spec-block-title">${escapeHtml(meta.title)}</span>
            <button type="button" class="btn-ghost" data-open-add="${escapeHtml(meta.key)}">+ Add</button>
          </div>
          <p class="spec-block-hint">${escapeHtml(meta.hint)}</p>
          <div class="spec-entry-list">${entriesHtml}</div>
          ${addFormHtml}
        </div>
      `;
    }).join("");
  }

  function renderVerdictView(detail, emberOk, usptoOk) {
    $("verdict-uspto-pill").textContent = usptoOk
      ? "USPTO Open Data key ready"
      : "USPTO_API_KEY missing";

    const ass = detail.latest_assessment;
    const reports = detail.verdict_reports || {};
    const comparisons = detail.comparisons || { patent: [], product: [] };

    // 1. Overall Verdict & Score card
    const criteriaCells = CRITERIA_META.map((c) => {
      const cData = ass && ass.criteria && ass.criteria[c.key];
      const ratingVal = cData && cData.score != null ? `${cData.score} / 10` : "Unknown";
      return `
        <div class="criterion-box">
          <div class="criterion-top">
            <span>${escapeHtml(c.label)}</span>
            <span class="criterion-score">${escapeHtml(ratingVal)}</span>
          </div>
          <span class="criterion-weight">Max weight: ${c.weight} pts</span>
          ${cData && cData.rationale ? `<p style="margin:4px 0 0;font-size:12.5px;color:var(--ink-secondary)">${escapeHtml(cData.rationale)}</p>` : ""}
          <div style="margin-top:4px">
            <button type="button" class="btn-ghost" data-discuss-topic="Criterion '${escapeHtml(c.label)}': ">Dispute / Discuss in Chat →</button>
          </div>
        </div>
      `;
    }).join("");

    const overallBody = ass
      ? `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:12px">
          <div><strong>Takeaway:</strong> ${escapeHtml(ass.verdict_label || "Preliminary")}</div>
          <div><strong>Strongest advantage:</strong> ${escapeHtml(ass.strongest_attribute || "—")}</div>
          <div><strong>Biggest risk / trouble:</strong> ${escapeHtml(ass.biggest_risk || "—")}</div>
          <div><strong>Critical unknown:</strong> ${escapeHtml(ass.critical_unknown || "—")}</div>
          <div><strong>Best next step:</strong> ${escapeHtml(ass.next_action || "—")}</div>
        </div>
      `
      : `<p class="verdict-empty-note">${
          emberOk
            ? "No viability assessment has run yet for this invention. Lock your Spec in Define & Show, then click Run Viability Investigation."
            : "Configure MODEL_API_KEY in .env to run the two-pass Challenged Viability Assessment."
        }</p>`;

    const renderSectionBody = (secKey, fallbackMsg) => {
      const rep = reports[secKey];
      if (!rep || !rep.summary_text) {
        return `<p class="verdict-empty-note">${escapeHtml(fallbackMsg)}</p>`;
      }
      return `<div style="white-space:pre-wrap;font-size:14.2px">${escapeHtml(rep.summary_text)}</div>`;
    };

    const patentsNote = !usptoOk
      ? "USPTO_API_KEY is missing in .env — patent portal search explains its state and will not guess patents from memory."
      : `Not checked yet (${comparisons.patent.length} stored USPTO applications).`;

    $("verdict-stack").innerHTML = `
      <section class="verdict-card">
        <div class="verdict-card-head">
          <div>
            <h3>1. Overall Verdict &amp; Challenged Potential Score</h3>
            <span class="panel-sub">Calculated in Python from challenged criteria · Unsupported criteria remain blank</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-discuss-topic="Regarding the overall viability verdict: ">Discuss in Chat →</button>
        </div>
        ${overallBody}
        <div class="criteria-grid">${criteriaCells}</div>
      </section>

      <section class="verdict-card">
        <div class="verdict-card-head">
          <div>
            <h3>2. Real Need vs. Market Bloat</h3>
            <span class="panel-sub">Are we solving a meaningful gap, or duplicating a cheap existing product? (Verified URLs required)</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-discuss-topic="Regarding Real Need vs. Market Bloat: ">Challenge in Chat →</button>
        </div>
        ${renderSectionBody("market_bloat", `Not checked yet (${comparisons.product.length} verified competitor URLs stored).`)}
      </section>

      <section class="verdict-card">
        <div class="verdict-card-head">
          <div>
            <h3>3. Patent Closeness (USPTO Open Data Portal)</h3>
            <span class="panel-sub">Real applications from api.uspto.gov compared against your Confirmed Spec</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-discuss-topic="Regarding USPTO patent closeness: ">Discuss in Chat →</button>
        </div>
        ${renderSectionBody("patents", patentsNote)}
      </section>

      <section class="verdict-card">
        <div class="verdict-card-head">
          <div>
            <h3>4. Ease of Bringing to Market &amp; Likely Troubles</h3>
            <span class="panel-sub">Build difficulty of your drawn mechanism, realistic market routes, and concrete engineering/cost traps</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-discuss-topic="Regarding manufacturing & likely troubles: ">Discuss in Chat →</button>
        </div>
        ${renderSectionBody("ease_and_troubles", "Not checked yet — runs after Patent Closeness and Market Bloat.")}
      </section>

      <section class="verdict-card">
        <div class="verdict-card-head">
          <div>
            <h3>5. Who Actually Needs It &amp; Demand Reality</h3>
            <span class="panel-sub">Target buyer locked to your spec, adoption friction, and directional demand signals</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-discuss-topic="Regarding who actually needs this invention: ">Discuss in Chat →</button>
        </div>
        ${renderSectionBody("who_needs_it", "Not checked yet — runs after market paths are established.")}
      </section>
    `;
  }

  function renderSettingsScreen() {
    const rt = state.runtime || {};
    const usage = state.usage || { events: [], total_usd: 0 };

    const ember = rt.ember || {};
    const ffmpeg = (rt.video && rt.video.ffmpeg) || {};
    const emb = rt.embeddings || {};
    const uspto = rt.uspto || {};

    const connRow = (title, detail, ok, badgeLabel) => `
      <div class="conn-row">
        <div>
          <strong>${escapeHtml(title)}</strong>
          <small>${escapeHtml(detail)}</small>
        </div>
        <span class="badge ${ok ? "badge-confirmed" : "badge-prelim"}">${escapeHtml(badgeLabel)}</span>
      </div>
    `;

    $("settings-connections-list").innerHTML = [
      connRow(
        `Muse Ember (${ember.model || "muse-ember-1.0"})`,
        ember.blocker || "MODEL_API_KEY configured · Live POST /v1/responses active.",
        Boolean(ember.api_key_configured),
        ember.api_key_configured ? "Connected" : "Key Missing"
      ),
      connRow(
        "USPTO Open Data Portal (api.uspto.gov)",
        uspto.blocker || "USPTO_API_KEY configured on server.",
        Boolean(uspto.api_key_configured),
        uspto.api_key_configured ? "Configured" : "Key Missing"
      ),
      connRow(
        "ffmpeg Media Cutter",
        ffmpeg.detail || "Required for trimming walkthrough MP4s.",
        Boolean(ffmpeg.available && ffmpeg.libx264 && ffmpeg.aac),
        ffmpeg.available ? "Available" : "Missing"
      ),
      connRow(
        `Local Semantic Embeddings (${emb.model || "nomic-embed-text:latest"})`,
        emb.blocker || `Reachable at ${emb.base_url} · Model ready for 768-d sqlite-vec recall.`,
        Boolean(emb.model_ready),
        emb.model_ready ? "Ready" : emb.available ? "Pull Model" : "Offline (FTS5 fallback)"
      ),
    ].join("");

    const totalText = `$${Number(usage.total_usd || 0).toFixed(4)}${usage.incomplete ? " · Incomplete" : ""}`;
    $("settings-total-pill").textContent = totalText;

    $("settings-ledger-summary").innerHTML = `
      <div class="stat-tile"><span>Recorded Calls</span><strong>${usage.call_count || 0}</strong></div>
      <div class="stat-tile"><span>Input Tokens</span><strong>${Number(usage.total_input_tokens || 0).toLocaleString()}</strong></div>
      <div class="stat-tile"><span>Cached Input</span><strong>${Number(usage.total_cached_tokens || 0).toLocaleString()}</strong></div>
      <div class="stat-tile"><span>Output Tokens</span><strong>${Number(usage.total_output_tokens || 0).toLocaleString()}</strong></div>
      <div class="stat-tile"><span>Reasoning Tokens</span><strong>${Number(usage.total_reasoning_tokens || 0).toLocaleString()}</strong></div>
      <div class="stat-tile"><span>Contest Warn ($8)</span><strong>${usage.warn_active ? "ACTIVE" : "Clear"}</strong></div>
    `;

    const events = usage.events || [];
    const tbody = $("settings-ledger-tbody");
    if (events.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--ink-muted);padding:22px">No Muse Ember calls recorded yet.</td></tr>`;
    } else {
      tbody.innerHTML = events
        .map((ev) => {
          const costCell = ev.cost_usd == null ? "unknown" : `$${Number(ev.cost_usd).toFixed(5)}`;
          const invLabel = ev.invention_name ? `${ev.invention_name} · ${ev.step_kind}` : ev.step_kind;
          const outCell =
            ev.output_tokens == null
              ? "unknown"
              : `${Number(ev.output_tokens).toLocaleString()} (${ev.reasoning_tokens == null ? "?" : Number(ev.reasoning_tokens).toLocaleString()})`;
          return `
            <tr>
              <td>${escapeHtml(ev.created_at)}</td>
              <td>${escapeHtml(invLabel)}</td>
              <td><code>${escapeHtml(ev.model)}</code></td>
              <td class="num">${ev.input_tokens == null ? "unknown" : Number(ev.input_tokens).toLocaleString()}</td>
              <td class="num">${ev.cached_tokens == null ? "unknown" : Number(ev.cached_tokens).toLocaleString()}</td>
              <td class="num">${escapeHtml(outCell)}</td>
              <td class="num"><strong>${escapeHtml(costCell)}</strong></td>
            </tr>
          `;
        })
        .join("");
    }
  }

  function renderAll() {
    renderSpendAndRail();
    $("screen-list").classList.toggle("hidden", state.screen !== "list");
    $("screen-invention").classList.toggle("hidden", state.screen !== "invention");
    $("screen-settings").classList.toggle("hidden", state.screen !== "settings");

    if (state.screen === "list") renderListScreen();
    if (state.screen === "invention") renderInventionScreen();
    if (state.screen === "settings") renderSettingsScreen();
  }

  // --- Event Wiring ---

  async function submitNewInvention(name, starterSentence) {
    clearError();
    const detail = await apiFetch("/api/inventions", {
      method: "POST",
      body: JSON.stringify({ name, starter_sentence: starterSentence }),
    });
    await refreshBootstrap();
    state.activeInventionId = detail.invention.id;
    state.activeDetail = detail;
    navigateHash(`#/inventions/${detail.invention.id}/define`);
  }

  function bindEvents() {
    window.addEventListener("hashchange", () => {
      handleRoute();
    });

    $("dismiss-error-btn").addEventListener("click", clearError);
    $("nav-all-inventions").addEventListener("click", () => navigateHash("#/list"));
    $("nav-settings").addEventListener("click", () => navigateHash("#/settings"));
    $("warning-open-ledger").addEventListener("click", () => navigateHash("#/settings"));

    $("rail-new-btn").addEventListener("click", () => {
      navigateHash("#/list");
      if (state.inventions.length > 0) {
        $("inline-create-form").classList.remove("hidden");
        $("inline-name-input").focus();
      } else {
        $("empty-name-input").focus();
      }
    });

    $("toggle-inline-create-btn").addEventListener("click", () => {
      const form = $("inline-create-form");
      form.classList.toggle("hidden");
      if (!form.classList.contains("hidden")) $("inline-name-input").focus();
    });

    $("cancel-inline-create-btn").addEventListener("click", () => {
      $("inline-create-form").classList.add("hidden");
    });

    $("empty-create-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await submitNewInvention($("empty-name-input").value, $("empty-sentence-input").value);
        e.target.reset();
      } catch (err) {
        showError(err.message);
      }
    });

    $("inline-create-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await submitNewInvention($("inline-name-input").value, $("inline-sentence-input").value);
        e.target.reset();
        $("inline-create-form").classList.add("hidden");
      } catch (err) {
        showError(err.message);
      }
    });

    // Delegated clicks across workspace & rail
    document.body.addEventListener("click", async (e) => {
      const openInvEl = e.target.closest("[data-open-inv]");
      if (openInvEl) {
        const id = openInvEl.getAttribute("data-open-inv");
        const sub = openInvEl.getAttribute("data-open-sub") || "define";
        navigateHash(`#/inventions/${id}/${sub}`);
        return;
      }

      const gotoEl = e.target.closest("[data-goto]");
      if (gotoEl && gotoEl.getAttribute("data-goto") === "settings") {
        navigateHash("#/settings");
        return;
      }

      const tabEl = e.target.closest("[data-subview]");
      if (tabEl && state.activeInventionId) {
        const sub = tabEl.getAttribute("data-subview");
        navigateHash(`#/inventions/${state.activeInventionId}/${sub}`);
        return;
      }

      const discussEl = e.target.closest("[data-discuss-topic]");
      if (discussEl && state.activeInventionId) {
        const prefix = discussEl.getAttribute("data-discuss-topic") || "";
        navigateHash(`#/inventions/${state.activeInventionId}/define`);
        setTimeout(() => {
          const input = $("chat-input");
          if (input) {
            if (!input.value.startsWith(prefix)) input.value = prefix + input.value;
            input.focus();
          }
        }, 40);
        return;
      }

      // Spec inline actions
      const openAdd = e.target.closest("[data-open-add]");
      if (openAdd) {
        state.openAddBlock = openAdd.getAttribute("data-open-add");
        state.editingEntryId = null;
        renderSpecPanel(state.activeDetail);
        return;
      }

      if (e.target.closest("[data-cancel-add]")) {
        state.openAddBlock = null;
        renderSpecPanel(state.activeDetail);
        return;
      }

      const startEdit = e.target.closest("[data-start-edit]");
      if (startEdit) {
        state.editingEntryId = startEdit.getAttribute("data-start-edit");
        state.openAddBlock = null;
        renderSpecPanel(state.activeDetail);
        return;
      }

      if (e.target.closest("[data-cancel-edit]")) {
        state.editingEntryId = null;
        renderSpecPanel(state.activeDetail);
        return;
      }

      const delBtn = e.target.closest("[data-delete-entry]");
      if (delBtn && state.activeInventionId) {
        const entryId = delBtn.getAttribute("data-delete-entry");
        try {
          state.activeDetail = await apiFetch(
            `/api/inventions/${encodeURIComponent(state.activeInventionId)}/spec/${encodeURIComponent(entryId)}`,
            { method: "DELETE" }
          );
          await refreshBootstrap();
          renderAll();
        } catch (err) {
          showError(err.message);
        }
        return;
      }

      const accBtn = e.target.closest("[data-accept-prop]");
      if (accBtn && state.activeInventionId) {
        const entryId = accBtn.getAttribute("data-accept-prop");
        try {
          state.activeDetail = await apiFetch(
            `/api/inventions/${encodeURIComponent(state.activeInventionId)}/spec/${encodeURIComponent(entryId)}/accept`,
            { method: "POST" }
          );
          await refreshBootstrap();
          renderAll();
        } catch (err) {
          showError(err.message);
        }
        return;
      }

      const rejBtn = e.target.closest("[data-reject-prop]");
      if (rejBtn && state.activeInventionId) {
        const entryId = rejBtn.getAttribute("data-reject-prop");
        try {
          state.activeDetail = await apiFetch(
            `/api/inventions/${encodeURIComponent(state.activeInventionId)}/spec/${encodeURIComponent(entryId)}/reject`,
            { method: "POST", body: JSON.stringify({ reason: "" }) }
          );
          await refreshBootstrap();
          renderAll();
        } catch (err) {
          showError(err.message);
        }
      }
    });

    // Spec inline form submissions
    $("spec-blocks-container").addEventListener("submit", async (e) => {
      const addForm = e.target.closest("[data-submit-add]");
      if (addForm && state.activeInventionId) {
        e.preventDefault();
        const block = addForm.getAttribute("data-submit-add");
        const text = addForm.querySelector("[name='text']").value;
        const reasonInput = addForm.querySelector("[name='reason']");
        const reason = reasonInput ? reasonInput.value : "";
        try {
          state.activeDetail = await apiFetch(
            `/api/inventions/${encodeURIComponent(state.activeInventionId)}/spec`,
            { method: "POST", body: JSON.stringify({ block, text, reason }) }
          );
          state.openAddBlock = null;
          await refreshBootstrap();
          renderAll();
        } catch (err) {
          showError(err.message);
        }
        return;
      }

      const editForm = e.target.closest("[data-save-edit]");
      if (editForm && state.activeInventionId) {
        e.preventDefault();
        const entryId = editForm.getAttribute("data-save-edit");
        const text = editForm.querySelector("[name='text']").value;
        const reasonInput = editForm.querySelector("[name='reason']");
        const reason = reasonInput ? reasonInput.value : null;
        try {
          state.activeDetail = await apiFetch(
            `/api/inventions/${encodeURIComponent(state.activeInventionId)}/spec/${encodeURIComponent(entryId)}`,
            { method: "PATCH", body: JSON.stringify({ text, reason }) }
          );
          state.editingEntryId = null;
          await refreshBootstrap();
          renderAll();
        } catch (err) {
          showError(err.message);
        }
      }
    });

    $("goto-verdict-btn").addEventListener("click", () => {
      if (state.activeInventionId) {
        navigateHash(`#/inventions/${state.activeInventionId}/verdict`);
      }
    });

    $("toggle-studio-body-btn").addEventListener("click", () => {
      state.studioCollapsed = !state.studioCollapsed;
      renderInventionScreen();
    });

    $("refresh-settings-btn").addEventListener("click", async () => {
      try {
        await refreshBootstrap();
        renderAll();
      } catch (err) {
        showError(err.message);
      }
    });

    $("chat-composer-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const emberOk = state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured;
      if (!emberOk) {
        showError("MODEL_API_KEY is missing in .env. Live muse-ember-1.0 chat refuses to fabricate mock answers.");
        return;
      }
      showError("Live /v1/responses chat & recall_invention streaming connects in Phase 2.");
    });

    $("run-verdict-btn").addEventListener("click", () => {
      const emberOk = state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured;
      if (!emberOk) {
        showError("MODEL_API_KEY is missing in .env. Viability investigation requires live muse-ember-1.0 access.");
        return;
      }
      showError("Guided Viability Verdict pipeline connects in Phase 4.");
    });

    $("check-all-btn").addEventListener("click", () => {
      const emberOk = state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured;
      if (!emberOk) {
        showError("MODEL_API_KEY is missing in .env. Ready checks require live muse-ember-1.0 access.");
        return;
      }
      showError("List-wide ready check connects in Phase 4.");
    });
  }

  async function init() {
    bindEvents();
    try {
      await refreshBootstrap();
      await handleRoute();
    } catch (err) {
      showError(`Failed to initialize InventIt: ${err.message}`);
    }
  }

  init();
})();
