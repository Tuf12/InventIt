(() => {
  "use strict";

  const SPEC_BLOCK_META = [
    {
      key: "concept_mechanism",
      title: "1. Concept & Mechanism",
      icon: "⚙️",
      themeClass: "theme-distinction",
      badge: "Core Mechanism",
      category: "mechanism",
      hint: "What the invention is, the problem it solves, and how it physically operates.",
      addPlaceholder: "Add a confirmed mechanism or operating detail…",
      needsReason: false,
    },
    {
      key: "how_it_differs",
      title: "2. How It Differs / Not This",
      icon: "⚡",
      themeClass: "theme-resisted",
      badge: "Boundaries",
      category: "mechanism",
      hint: "Explicit boundaries separating this idea from familiar products or lookalikes.",
      addPlaceholder: "e.g., Not a motorized valve—actuated solely by float buoyancy…",
      needsReason: false,
    },
    {
      key: "key_constraints",
      title: "3. Key Constraints & Guardrails",
      icon: "🛡️",
      themeClass: "theme-guards",
      badge: "Guardrails",
      category: "guards",
      hint: "Target user, environment, materials, power/cost limits, and non-negotiables.",
      addPlaceholder: "e.g., Zero batteries or electronics; must tolerate hydrocarbon solvent…",
      needsReason: false,
    },
    {
      key: "rejected_paths",
      title: "4. Rejected Paths & Assumptions",
      icon: "❓",
      themeClass: "theme-assumptions",
      badge: "Ruled-Out",
      category: "assumptions",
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
    { key: "development_readiness", label: "Spec & engineering clarity", weight: 10 },
  ];

  const SHEET_VIEWS = [
    { key: "perspective", label: "1. Perspective", banner: "VIEW 1: PERSPECTIVE" },
    { key: "front", label: "2. Front", banner: "VIEW 2: FRONT" },
    { key: "side", label: "3. Side", banner: "VIEW 3: SIDE" },
    { key: "top", label: "4. Top", banner: "VIEW 4: TOP" },
    { key: "how_it_moves", label: "5. How it moves", banner: "VIEW 5: HOW IT MOVES" },
  ];

  const VERDICT_STEPS_META = [
    { key: "patents", num: 1, label: "Google Patents", short: "Patents" },
    { key: "market_bloat", num: 2, label: "Real Need vs. Bloat", short: "Market Bloat" },
    { key: "ease_and_troubles", num: 3, label: "Ease & Troubles", short: "Ease & Troubles" },
    { key: "who_needs_it", num: 4, label: "Who Needs It", short: "Buyer Reality" },
    { key: "score", num: 5, label: "Challenge Score", short: "Challenge Score" },
  ];

  function emptyViewsMap() {
    return {
      perspective: [],
      front: [],
      side: [],
      top: [],
      how_it_moves: [],
    };
  }

  const state = {
    runtime: null,
    usage: null,
    inventions: [],
    activeInventionId: null,
    activeDetail: null,
    subview: "define", // "define" | "score" | "evidence"
    defineMode: "split", // "split" | "studio" | "chat"
    specFilter: "all", // "all" | "mechanism" | "guards" | "assumptions"
    criteriaFilter: "all", // "all" | "scored" | "unscored"
    evidenceSection: "all", // "all" | "patents" | "market_bloat" | "ease_and_troubles" | "who_needs_it"
    screen: "list",    // "list" | "invention" | "settings"
    studioCollapsed: false,
    openAddBlock: null,
    editingEntryId: null,
    chatSending: false,
    pendingUserMessage: "",
    activeDiscussTopic: null,
    videoWatching: false,
    verdictRunning: false,
    verdictRunningStep: null,
    verdictInventionId: null,
    disputingCriterionKey: null,
    showCustomPatentQuery: false,
    customPatentQueryDraft: "",
    listRunnerActive: false,
    listRunnerStopRequested: false,
    listRunnerLabel: "",
    // Phase 5: Portfolio Stack-Rank & Strategy Advisor
    portfolio: null,
    listView: "cards", // "cards" | "leaderboard"
    calibrationMode: "neighborhood", // "neighborhood" | "top_contenders" | "selected"
    selectedCohortIds: [],
    calibratingPortfolio: false,
    lastCalibrationUsage: null,
    advisorOpen: false,
    portfolioChatSending: false,
    pendingPortfolioMessage: "",
    // Phase 6: R&D Co-Engineer Workshop (Brain 3)
    rdDrawerOpen: false,
    rdTriage: null,
    rdMessages: [],
    rdChatSending: false,
    rdPendingMessage: "",
    rdInspectedGap: null,
    rdActiveGapFocus: null,
    rdEditingOptionId: null,
    rdAdoptingOptionId: null,
    rdToast: null,
    highlightedSpecEntryId: null,
    // Phase 7: Invention Handoff Brief & PDF Export
    exportModalOpen: false,
    exportMode: "edit", // "edit" | "preview"
    exportPreset: "patent_attorney",
    exportBrief: null,
    exportSections: {},
    exportAnswers: {},
    exportDraftingKey: null, // null | "__all__" | question_key
    exportSaveStatus: "Ready",
    exportSaveTimer: null,
  };

  const studio = {
    loadedInventionId: null,
    activeView: "perspective",
    views: emptyViewsMap(),
    undoStacks: emptyViewsMap(),
    redoStacks: emptyViewsMap(),
    preDragSnapshot: null,
    hasModifiedInDrag: false,
    lastErasePos: null,
    tool: "pen",        // "pen" | "line" | "arrow" | "eraser"
    color: "#151a18",
    width: 4.5,
    isPointerDown: false,
    draftStroke: null,
    saveTimer: null,
    saveLabel: "Mic off · Draw freely",

    // Live explanation recording state
    recording: false,
    recStartMs: 0,
    recTimerId: null,
    rafId: null,
    mediaRecorder: null,
    micStream: null,
    canvasStream: null,
    recChunks: [],
    recCancelled: false,
    hasMicAudio: false,
    pointerPos: null,
    activeCallout: null,
    calloutTrails: [],

    // ffmpeg prepare / preview state
    preparing: false,
    preparedAsset: null,
    dismissedAssetId: null,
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
      stopActiveRecordingCleanup(true);
      state.screen = "settings";
      state.activeInventionId = null;
      renderAll();
      return;
    }

    if (parts[0] === "inventions" && parts[1]) {
      const invId = parts[1];
      let sub = parts[2] || "define";
      if (sub === "verdict") sub = "score";
      if (!["define", "score", "evidence"].includes(sub)) sub = "define";
      if (state.activeInventionId && state.activeInventionId !== invId) {
        stopActiveRecordingCleanup(true);
      }
      state.screen = "invention";
      state.subview = sub;
      if (state.activeInventionId !== invId || !state.activeDetail) {
        try {
          state.activeInventionId = invId;
          state.openAddBlock = null;
          state.editingEntryId = null;
          state.disputingCriterionKey = null;
          state.showCustomPatentQuery = false;
          state.rdInspectedGap = null;
          state.rdActiveGapFocus = null;
          state.rdToast = null;
          state.highlightedSpecEntryId = null;
          closeExportModal();
          state.activeDetail = await apiFetch(`/api/inventions/${encodeURIComponent(invId)}`);
          loadStudioForDetail(state.activeDetail);
          fetchRDTriage(invId);
          if (state.rdDrawerOpen) {
            fetchRDMessages(invId);
          }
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

    stopActiveRecordingCleanup(true);
    closeRDDrawer();
    closeExportModal();
    state.screen = "list";
    state.activeInventionId = null;
    renderAll();
  }

  async function refreshBootstrap() {
    const data = await apiFetch("/api/bootstrap");
    state.runtime = data.runtime;
    state.usage = data.usage;
    state.inventions = data.inventions || [];
    state.portfolio = data.portfolio || { scored: [], unscored: [], messages: [], last_calibration: null };
    const validIds = new Set(state.inventions.map((x) => x.id));
    state.selectedCohortIds = state.selectedCohortIds.filter((id) => validIds.has(id));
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
          const pr = inv.portfolio_ranking;
          const hasScore = ass && ass.potential_score != null;
          const rankPrefix = pr && !pr.stale && pr.effective_rank ? `#${pr.effective_rank} ` : "";
          const scoreLabel = hasScore
            ? `${Math.round(ass.potential_score)}${ass.is_preliminary ? "*" : ""}`
            : "—";
          const nextSub = state.screen === "invention" ? state.subview : "define";
          const pillTitle =
            pr && !pr.stale
              ? `Portfolio Rank #${pr.effective_rank} · Isolated Score ${Number(ass.potential_score).toFixed(1)}`
              : hasScore && ass.is_preliminary
              ? "Preliminary score"
              : "Potential score";
          return `
            <button type="button" class="rail-inv-item ${isSelected ? "active" : ""}" data-open-inv="${escapeHtml(inv.id)}" data-open-sub="${escapeHtml(nextSub)}">
              <span class="rail-inv-name">${escapeHtml(rankPrefix + inv.name)}</span>
              <span class="rail-score-pill ${hasScore ? "scored" : ""}" title="${escapeHtml(pillTitle)}">${scoreLabel}</span>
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

    const portfolio = state.portfolio || { scored: [], unscored: [], messages: [], last_calibration: null };
    const scoredItems = portfolio.scored || [];
    const portfolioMsgs = portfolio.messages || [];

    const runnerBanner = $("list-runner-banner");
    if (runnerBanner) {
      runnerBanner.classList.toggle("hidden", !state.listRunnerActive);
      if (state.listRunnerActive) {
        $("list-runner-text").textContent = state.listRunnerLabel || "Running sequential viability checks…";
      }
    }
    const checkAllBtn = $("check-all-btn");
    if (checkAllBtn) {
      checkAllBtn.disabled = state.listRunnerActive || state.verdictRunning || state.calibratingPortfolio;
      checkAllBtn.textContent = state.listRunnerActive
        ? "Running List Checks…"
        : "Run Ready Check Across List";
    }

    // View mode switcher & macro toolbar
    const cardsBtn = $("list-view-cards-btn");
    const lbBtn = $("list-view-leaderboard-btn");
    if (cardsBtn) cardsBtn.classList.toggle("active", state.listView === "cards");
    if (lbBtn) lbBtn.classList.toggle("active", state.listView === "leaderboard");

    const scoredCountEl = $("leaderboard-scored-count");
    if (scoredCountEl) scoredCountEl.textContent = String(scoredItems.length);

    const msgCountEl = $("portfolio-msg-count");
    if (msgCountEl) {
      const turnPairs = portfolioMsgs.filter((m) => m.role === "ember").length;
      msgCountEl.textContent = String(turnPairs);
      msgCountEl.classList.toggle("hidden", turnPairs === 0);
    }

    const toggleAdvBtn = $("toggle-portfolio-advisor-btn");
    if (toggleAdvBtn) {
      toggleAdvBtn.classList.toggle("btn-primary", state.advisorOpen);
      toggleAdvBtn.classList.toggle("btn-secondary", !state.advisorOpen);
    }

    const quickCalBtn = $("quick-calibrate-btn");
    if (quickCalBtn) {
      quickCalBtn.disabled = state.calibratingPortfolio || scoredItems.length < 2;
      quickCalBtn.textContent = state.calibratingPortfolio
        ? "⚡ Calibrating Ranks…"
        : "⚡ Calibrate Ranks with Ember";
    }

    const gridWrap = $("portfolio-workspace-grid");
    if (gridWrap) {
      gridWrap.classList.toggle("advisor-open", Boolean(state.advisorOpen));
    }

    const grid = $("invention-cards-grid");
    const lbWrap = $("portfolio-leaderboard-view");
    grid.classList.toggle("hidden", state.listView !== "cards");
    if (lbWrap) lbWrap.classList.toggle("hidden", state.listView !== "leaderboard");

    const advDrawer = $("portfolio-advisor-drawer");
    if (advDrawer) advDrawer.classList.toggle("hidden", !state.advisorOpen);

    // Card Grid rendering
    grid.innerHTML = state.inventions
      .map((inv) => {
        const ass = inv.latest_assessment;
        const pr = inv.portfolio_ranking;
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

        let rankBadgeHtml = "";
        if (pr && !pr.stale && pr.effective_rank) {
          const rDelta = Number(pr.rank_delta || 0);
          const arrow = rDelta > 0 ? `↑ +${rDelta}` : rDelta < 0 ? `↓ ${rDelta}` : "Calibrated";
          rankBadgeHtml = `<div class="card-rank-badge ${pr.effective_rank === 1 ? "rank-one" : ""}">Rank #${pr.effective_rank} · ${escapeHtml(arrow)}</div>`;
        }

        return `
          <article class="inv-card" data-open-inv="${escapeHtml(inv.id)}" data-open-sub="${hasScore ? "score" : "define"}" tabindex="0" role="button">
            <div class="inv-card-top">
              <div>
                ${rankBadgeHtml}
                <h3>${escapeHtml(inv.name)}</h3>
                <p class="inv-card-desc">${escapeHtml(inv.starter_sentence)}</p>
              </div>
              <div class="score-ring ${hasScore ? "has-score" : ""}" title="${hasScore ? `Isolated Potential Score: ${Number(ass.potential_score).toFixed(1)}` : "Not scored yet"}">${scoreText}</div>
            </div>
            <div class="inv-card-foot">
              <div>${hasScore ? `${confPct}% confidence ` : ""}${prelimBadge} ${propNote}</div>
              <span>${deltaNote}</span>
            </div>
          </article>
        `;
      })
      .join("");

    if (state.listView === "leaderboard") {
      renderPortfolioLeaderboard(portfolio);
    }
    if (state.advisorOpen) {
      renderPortfolioAdvisor(portfolio);
    }
  }

  function renderPortfolioLeaderboard(portfolio) {
    const scored = portfolio.scored || [];
    const unscored = portfolio.unscored || [];
    const lastCal = portfolio.last_calibration;

    document.querySelectorAll("[data-cal-mode]").forEach((btn) => {
      const m = btn.getAttribute("data-cal-mode");
      btn.classList.toggle("active", m === state.calibrationMode);
    });

    const selCountEl = $("cal-selected-count");
    if (selCountEl) selCountEl.textContent = String(state.selectedCohortIds.length);

    const clearSelBtn = $("clear-cohort-selection-btn");
    if (clearSelBtn) {
      clearSelBtn.classList.toggle("hidden", state.selectedCohortIds.length === 0);
    }

    const runCalBtn = $("run-calibrate-btn");
    if (runCalBtn) {
      const needMoreSelected = state.calibrationMode === "selected" && state.selectedCohortIds.length < 2;
      runCalBtn.disabled = state.calibratingPortfolio || scored.length < 2 || needMoreSelected;
      runCalBtn.textContent = state.calibratingPortfolio
        ? "⚡ Calibrating Cohort with Muse Ember…"
        : state.calibrationMode === "selected"
        ? `⚡ Calibrate Selected (${state.selectedCohortIds.length})`
        : "⚡ Calibrate Ranks with Ember";
    }

    const bannerEl = $("portfolio-calibration-banner");
    if (bannerEl) {
      if (lastCal && lastCal.cohort_takeaway) {
        const u = state.lastCalibrationUsage;
        const tokNote =
          u && u.input_tokens != null
            ? ` · ${Number(u.input_tokens).toLocaleString()} in tok ($${Number(u.cost_usd || 0).toFixed(5)})`
            : "";
        bannerEl.classList.remove("hidden");
        bannerEl.innerHTML = `
          <div class="calibration-banner-top">
            <strong>Muse Ember Relative Calibration (${escapeHtml(lastCal.cohort_mode || "neighborhood")})</strong>
            <span>Updated ${escapeHtml((lastCal.updated_at || "").slice(0, 19).replace("T", " "))}${escapeHtml(tokNote)}</span>
          </div>
          <p class="calibration-takeaway-prose">${escapeHtml(lastCal.cohort_takeaway)}</p>
        `;
      } else {
        bannerEl.classList.add("hidden");
        bannerEl.innerHTML = "";
      }
    }

    const container = $("portfolio-leaderboard-container");
    if (!container) return;

    let html = "";
    if (scored.length === 0) {
      html += `
        <div class="panel" style="padding:28px;text-align:center;">
          <h3>No Scored Inventions Yet</h3>
          <p style="color:var(--ink-secondary);max-width:540px;margin:8px auto 16px;">
            Run <strong>Viability Investigation</strong> (or a <strong>Preliminary Spec Check</strong>) on at least two inventions to compare patent freedom, build complexity, and Ember-calibrated relative rank.
          </p>
        </div>
      `;
    } else {
      const rowsHtml = scored
        .map((item) => {
          const isChecked = state.selectedCohortIds.includes(item.id);
          const hasCal = Boolean(item.calibration && !item.calibration_stale);
          const rDelta = Number(item.rank_delta || 0);
          const adjNum = Number(item.priority_adjustment || 0);
          const adjSign = adjNum > 0 ? `+${adjNum.toFixed(1)}` : adjNum.toFixed(1);

          let deltaPill = `<span class="rank-delta-pill flat" title="Sorted by isolated score (click Calibrate Ranks with Ember for head-to-head execution ranking)">Unranked</span>`;
          if (hasCal) {
            if (rDelta > 0) {
              deltaPill = `<span class="rank-delta-pill up" title="Moved up ${rDelta} spot(s) from isolated baseline #${item.baseline_rank} (${adjSign} priority pts)">↑ +${rDelta} (${adjSign})</span>`;
            } else if (rDelta < 0) {
              deltaPill = `<span class="rank-delta-pill down" title="Moved down ${Math.abs(rDelta)} spot(s) from isolated baseline #${item.baseline_rank} (${adjSign} priority pts)">↓ ${rDelta} (${adjSign})</span>`;
            } else {
              deltaPill = `<span class="rank-delta-pill flat" title="Held rank #${item.effective_rank} (${adjSign} priority pts)">= (${adjSign})</span>`;
            }
          } else if (item.calibration_stale) {
            deltaPill = `<span class="rank-delta-pill flat" title="Isolated score changed since last calibration">Stale</span>`;
          }

          const scoreRounded = Math.round(Number(item.potential_score || 0));
          const scoreExact = Number(item.potential_score || 0).toFixed(1);
          const confPct = Math.round(Number(item.confidence || 0) * 100);
          const confBadge = item.is_preliminary
            ? `<span class="badge badge-prelim">Prelim ${confPct}%</span>`
            : `<span class="badge badge-confirmed">${confPct}% Conf</span>`;

          const patTone = (item.patent_summary && item.patent_summary.tone) || "neutral";
          const bldTone = (item.build_summary && item.build_summary.tone) || "neutral";
          const mktTone = (item.market_summary && item.market_summary.tone) || "neutral";

          const rationaleHtml =
            hasCal && item.calibration_rationale
              ? `<div class="lb-ember-rationale"><strong>Ember Rank Rationale:</strong> ${escapeHtml(item.calibration_rationale)}</div>`
              : "";

          const advSnippet = item.strongest_attribute
            ? `<div class="lb-adv-risk"><strong>+ Edge:</strong> ${escapeHtml(item.strongest_attribute.slice(0, 135))}${item.strongest_attribute.length > 135 ? "…" : ""}</div>`
            : "";
          const riskSnippet = item.biggest_risk
            ? `<div class="lb-adv-risk"><strong>− Risk:</strong> ${escapeHtml(item.biggest_risk.slice(0, 145))}${item.biggest_risk.length > 145 ? "…" : ""}</div>`
            : "";

          return `
            <tr class="${isChecked ? "row-selected" : ""}">
              <td>
                <div class="lb-rank-cell">
                  <input type="checkbox" class="lb-check" data-select-cohort="${escapeHtml(item.id)}" ${isChecked ? "checked" : ""} title="Select for custom cohort calibration or Portfolio Advisor query">
                  <div class="lb-rank-stack">
                    <span class="lb-rank-num ${item.effective_rank === 1 ? "top-one" : ""}">#${item.effective_rank}</span>
                    ${deltaPill}
                  </div>
                </div>
              </td>
              <td>
                <a href="#/inventions/${encodeURIComponent(item.id)}/score" class="lb-inv-title" data-open-inv="${escapeHtml(item.id)}" data-open-sub="score">${escapeHtml(item.name)}</a>
                <p class="lb-inv-hook">${escapeHtml(item.starter_sentence)}</p>
              </td>
              <td>
                <div class="lb-score-box">
                  <span class="lb-score-main" title="Isolated Potential Score: ${escapeHtml(scoreExact)} / 100">${scoreRounded}<small style="font-size:12px;font-weight:600;color:var(--ink-muted)">.${scoreExact.split(".")[1]}</small></span>
                  <div>${confBadge}</div>
                  ${hasCal ? `<span class="lb-score-sub">Priority idx: ${Number(item.effective_priority_score).toFixed(1)}</span>` : ""}
                </div>
              </td>
              <td>
                <span class="tone-pill ${escapeHtml(patTone)}" title="${escapeHtml((item.patent_summary && item.patent_summary.detail) || "")}">${escapeHtml(item.patent_display)}</span>
              </td>
              <td>
                <span class="tone-pill ${escapeHtml(bldTone)}" title="${escapeHtml((item.build_summary && item.build_summary.detail) || "")}">${escapeHtml(item.build_display)}</span>
              </td>
              <td>
                <span class="tone-pill ${escapeHtml(mktTone)}" title="${escapeHtml((item.market_summary && item.market_summary.detail) || "")}">${escapeHtml(item.market_display)}</span>
              </td>
              <td>
                <div class="lb-rationale-cell">
                  ${rationaleHtml}
                  ${advSnippet}
                  ${riskSnippet}
                </div>
              </td>
              <td>
                <div class="lb-actions-col">
                  <button type="button" class="btn btn-primary btn-sm" data-open-inv="${escapeHtml(item.id)}" data-open-sub="score">Scorecard →</button>
                  <button type="button" class="btn btn-secondary btn-sm" data-open-inv="${escapeHtml(item.id)}" data-open-sub="define">Define &amp; Show</button>
                </div>
              </td>
            </tr>
          `;
        })
        .join("");

      html += `
        <div class="leaderboard-table-card">
          <table class="leaderboard-table">
            <thead>
              <tr>
                <th>Rank</th>
                <th>Invention</th>
                <th>Isolated Score</th>
                <th>Patent Freedom</th>
                <th>Build Complexity</th>
                <th>Market Crowding</th>
                <th>Advantage vs. Dealbreaker &amp; Rationale</th>
                <th>Workspace</th>
              </tr>
            </thead>
            <tbody>
              ${rowsHtml}
            </tbody>
          </table>
        </div>
      `;
    }

    if (unscored.length > 0) {
      html += `
        <div class="unscored-section-card" style="margin-top:14px;">
          <div class="eyebrow" style="margin-bottom:6px;">UNSCORED DRAFTS (${unscored.length}) — NOT YET IN RANKING LADDER</div>
          ${unscored
            .map(
              (u) => `
              <div class="unscored-row">
                <div>
                  <strong>${escapeHtml(u.name)}</strong>
                  <span style="color:var(--ink-secondary);margin-left:8px;">${escapeHtml(u.starter_sentence.slice(0, 110))}${u.starter_sentence.length > 110 ? "…" : ""}</span>
                </div>
                <button type="button" class="btn btn-secondary btn-sm" data-open-inv="${escapeHtml(u.id)}" data-open-sub="define">Open &amp; Define →</button>
              </div>
            `
            )
            .join("")}
        </div>
      `;
    }

    container.innerHTML = html;
  }

  function renderPortfolioAdvisor(portfolio) {
    const scopeEl = $("portfolio-advisor-scope");
    const allDossiers = [...(portfolio.scored || []), ...(portfolio.unscored || [])];
    const selectedSet = new Set(state.selectedCohortIds);
    const activeDossiers =
      selectedSet.size > 0
        ? allDossiers.filter((d) => selectedSet.has(d.id)).slice(0, 6)
        : allDossiers.slice(0, 6);
    const estTok = activeDossiers.reduce((acc, d) => acc + Number(d.estimated_tokens || 170), 0);

    if (scopeEl) {
      const modeText =
        selectedSet.size > 0
          ? `Selected Cohort: <strong>${activeDossiers.length}</strong> dossier${activeDossiers.length === 1 ? "" : "s"}`
          : `Auto Top Cohort: <strong>${activeDossiers.length}</strong> dossier${activeDossiers.length === 1 ? "" : "s"}`;
      scopeEl.innerHTML = `
        <span>${modeText} (~${estTok.toLocaleString()} dossier tokens)</span>
        <span class="badge badge-confirmed">&lt; 1.5K tok cap</span>
      `;
    }

    const sendBtn = $("portfolio-chat-send-btn");
    if (sendBtn) {
      sendBtn.disabled = state.portfolioChatSending || allDossiers.length === 0;
      sendBtn.textContent = state.portfolioChatSending ? "Thinking…" : "Ask Ember →";
    }

    const threadEl = $("portfolio-chat-thread");
    if (!threadEl) return;

    const msgs = portfolio.messages || [];
    const rendered = [];

    if (msgs.length === 0 && !state.portfolioChatSending) {
      rendered.push(`
        <div style="padding:18px 14px;color:var(--ink-secondary);font-size:13px;line-height:1.5;">
          <strong style="color:var(--ink);display:block;margin-bottom:4px;">Ask Muse Ember across your portfolio</strong>
          Each turn sends compact, zero-LLM-cost SQLite dossiers (Confirmed Spec + Patents + Market Bloat + Build Hurdles + Score) with zero private chat leakage between ideas. Click a starter chip above or ask your own question below.
        </div>
      `);
    }

    for (const m of msgs) {
      if (m.role === "inventor") {
        rendered.push(`
          <div class="chat-msg inventor">
            <span class="chat-msg-meta">You · Portfolio Strategy</span>
            <div class="chat-bubble">${escapeHtml(m.content)}</div>
          </div>
        `);
      } else {
        const meta = m.metadata || {};
        const highlights = Array.isArray(meta.highlights) ? meta.highlights : [];
        const u = meta.usage || {};
        const recName = meta.recommended_first_name;
        const recId = meta.recommended_first_id;

        const recBanner =
          recName && recId
            ? `<div style="margin-bottom:8px;"><span class="badge badge-confirmed">★ Top Pick: ${escapeHtml(recName)}</span></div>`
            : "";

        const hlHtml =
          highlights.length > 0
            ? `<div class="advisor-highlight-list">${highlights
                .map(
                  (h) => `
                  <div class="advisor-highlight-card">
                    <div class="advisor-highlight-top">
                      <a href="#/inventions/${encodeURIComponent(h.invention_id)}/score" data-open-inv="${escapeHtml(h.invention_id)}" data-open-sub="score" style="font-weight:750;color:var(--ink);text-decoration:underline;">${escapeHtml(h.invention_name || h.invention_id)}</a>
                      <span class="badge badge-proposed">${escapeHtml(h.tag || "Takeaway")}</span>
                    </div>
                    <div>${escapeHtml(h.summary || "")}</div>
                  </div>
                `
                )
                .join("")}</div>`
            : "";

        const usageLine =
          u.input_tokens != null
            ? `<span class="advisor-usage-pill">${Number(u.input_tokens).toLocaleString()} in tok · ${Number(u.output_tokens || 0).toLocaleString()} out · $${Number(u.cost_usd || 0).toFixed(5)}</span>`
            : "";

        rendered.push(`
          <div class="chat-msg ember">
            <span class="chat-msg-meta">Muse Ember · Portfolio Advisor</span>
            <div class="chat-bubble">
              ${recBanner}
              <div style="white-space:pre-wrap;">${escapeHtml(m.content)}</div>
              ${hlHtml}
              ${usageLine}
            </div>
          </div>
        `);
      }
    }

    if (state.portfolioChatSending) {
      if (state.pendingPortfolioMessage) {
        rendered.push(`
          <div class="chat-msg inventor">
            <span class="chat-msg-meta">You · Portfolio Strategy</span>
            <div class="chat-bubble">${escapeHtml(state.pendingPortfolioMessage)}</div>
          </div>
        `);
      }
      rendered.push(`
        <div class="chat-thinking" role="status">
          <strong>Muse Ember comparing SQLite dossiers…</strong>
          <span>Evaluating patent freedom, certifications, competitor moats &amp; build capital</span>
        </div>
      `);
    }

    threadEl.innerHTML = rendered.join("");
    threadEl.scrollTop = threadEl.scrollHeight;
  }

  function renderInventionScreen() {
    const detail = state.activeDetail;
    if (!detail) return;

    const inv = detail.invention;
    const runtime = state.runtime || {};
    const emberOk = runtime.ember && runtime.ember.api_key_configured;
    const ffmpegOk = runtime.video && runtime.video.ffmpeg && runtime.video.ffmpeg.available;
    const patentOk = runtime.patent && runtime.patent.api_key_configured;

    $("inv-title").textContent = inv.name;
    $("inv-spec-version").textContent = `Spec v${inv.spec_version}`;

    const totalMem = Object.values(detail.memory_counts || {}).reduce((a, b) => a + b, 0);
    $("inv-memory-summary").textContent = `${totalMem} active memory guardrail${totalMem === 1 ? "" : "s"}`;

    // Three-view tabs
    const sub = state.subview || "define";
    const tabDef = $("tab-define");
    const tabSco = $("tab-score");
    const tabEvi = $("tab-evidence");
    if (tabDef) {
      tabDef.classList.toggle("active", sub === "define");
      tabDef.setAttribute("aria-selected", String(sub === "define"));
    }
    if (tabSco) {
      tabSco.classList.toggle("active", sub === "score");
      tabSco.setAttribute("aria-selected", String(sub === "score"));
    }
    if (tabEvi) {
      tabEvi.classList.toggle("active", sub === "evidence");
      tabEvi.setAttribute("aria-selected", String(sub === "evidence"));
    }

    const pending = Number(detail.pending_proposals || 0);
    const propPill = $("tab-define-proposals");
    if (propPill) {
      propPill.textContent = String(pending);
      propPill.classList.toggle("hidden", pending === 0);
    }

    // Score chip
    const ass = detail.latest_assessment;
    const scoreChip = $("inv-header-score");
    if (scoreChip) {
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
    }

    // Missing MODEL_API_KEY banner
    $("missing-ember-key-callout").classList.toggle("hidden", Boolean(emberOk));

    const sDef = $("subview-define");
    const sSco = $("subview-score");
    const sEvi = $("subview-evidence");
    if (sDef) sDef.classList.toggle("hidden", sub !== "define");
    if (sSco) sSco.classList.toggle("hidden", sub !== "score");
    if (sEvi) sEvi.classList.toggle("hidden", sub !== "evidence");

    // Studio status & canvas
    $("studio-ffmpeg-pill").textContent = ffmpegOk ? "ffmpeg (libx264 + AAC) ready" : "ffmpeg missing on PATH";
    $("studio-body").classList.toggle("hidden", state.studioCollapsed);
    $("toggle-studio-body-btn").textContent = state.studioCollapsed ? "Expand Studio" : "Collapse Studio";
    if (studio.loadedInventionId !== inv.id) {
      loadStudioForDetail(detail);
    }
    renderStudioControls(detail, emberOk, ffmpegOk);
    renderSketchCanvas();

    renderDefineMode(detail);
    renderChatPanel(detail, emberOk);
    renderSpecPanel(detail);
    renderScoreView(detail, emberOk);
    renderEvidenceView(detail, emberOk, patentOk);

    renderRDTriageBadge();
    if (state.rdDrawerOpen) {
      renderRDDrawer();
    }
  }

  // --- Sketch Studio & Walkthrough Recorder Engine ---

  function loadStudioForDetail(detail) {
    if (!detail || !detail.invention) return;
    const invId = detail.invention.id;
    studio.loadedInventionId = invId;
    const nextViews = emptyViewsMap();
    const rawSheet = detail.sketch_sheet || {};
    let firstPopulatedView = null;
    for (const v of SHEET_VIEWS) {
      if (Array.isArray(rawSheet[v.key])) {
        nextViews[v.key] = rawSheet[v.key].slice();
        if (!firstPopulatedView && nextViews[v.key].length > 0) {
          firstPopulatedView = v.key;
        }
      }
    }
    studio.views = nextViews;
    studio.undoStacks = emptyViewsMap();
    studio.redoStacks = emptyViewsMap();
    studio.preDragSnapshot = null;
    studio.hasModifiedInDrag = false;
    studio.lastErasePos = null;
    studio.activeView = firstPopulatedView || "perspective";
    studio.draftStroke = null;
    studio.calloutTrails = [];
    studio.pointerPos = null;
    studio.saveLabel = "Mic off · Draw freely";

    // Restore latest ready (unwatched) video cut for this invention if present
    const readyTake = (detail.video_assets || []).find(
      (a) => a.status === "ready" && a.has_edited_mp4 && a.id !== studio.dismissedAssetId
    );
    studio.preparedAsset = readyTake || null;
    studio.previewPartIndex = 1;
  }

  function scheduleSketchSave(immediate = false) {
    if (!state.activeInventionId) return;
    const targetInvId = state.activeInventionId;
    if (studio.saveTimer) {
      clearTimeout(studio.saveTimer);
      studio.saveTimer = null;
    }

    const doSave = async () => {
      studio.saveLabel = "Saving sheet…";
      const el = $("studio-save-state");
      if (el && !studio.recording) el.textContent = studio.saveLabel;
      try {
        await apiFetch(`/api/inventions/${encodeURIComponent(targetInvId)}/sketch-sheet`, {
          method: "PUT",
          body: JSON.stringify({ views: studio.views }),
        });
        if (state.activeDetail && state.activeInventionId === targetInvId) {
          state.activeDetail.sketch_sheet = JSON.parse(JSON.stringify(studio.views));
        }
        studio.saveLabel = "Saved · Mic off";
      } catch (_) {
        studio.saveLabel = "Local draft";
      }
      if (el && !studio.recording) el.textContent = studio.saveLabel;
    };

    if (immediate) {
      return doSave();
    }
    studio.saveTimer = setTimeout(doSave, 450);
    return Promise.resolve();
  }

  function formatDuration(sec) {
    const total = Math.max(0, Math.floor(Number(sec) || 0));
    const mm = String(Math.floor(total / 60)).padStart(2, "0");
    const ss = String(total % 60).padStart(2, "0");
    return `${mm}:${ss}`;
  }

  function distToSegment(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1;
    const dy = y2 - y1;
    const lenSq = dx * dx + dy * dy;
    if (lenSq === 0) return Math.hypot(px - x1, py - y1);
    const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
    return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
  }

  function getEraserRadius() {
    if (studio.width <= 1.8) return 6;
    if (studio.width <= 3.0) return 11;
    if (studio.width <= 5.5) return 18;
    return 28;
  }

  function pushUndoSnapshot(viewKey, snapshotJson) {
    if (!studio.undoStacks[viewKey]) {
      studio.undoStacks[viewKey] = [];
    }
    const stack = studio.undoStacks[viewKey];
    if (stack.length > 0 && stack[stack.length - 1] === snapshotJson) {
      return;
    }
    stack.push(snapshotJson);
    if (stack.length > 50) {
      stack.shift();
    }
    if (studio.redoStacks[viewKey]) {
      studio.redoStacks[viewKey] = [];
    }
  }

  function performUndo(viewKey) {
    if (studio.recording || studio.preparing || state.videoWatching) return;
    const undoStack = studio.undoStacks[viewKey];
    const currentList = studio.views[viewKey] || [];
    if (!undoStack || undoStack.length === 0) {
      if (currentList.length > 0) {
        if (!studio.redoStacks[viewKey]) studio.redoStacks[viewKey] = [];
        studio.redoStacks[viewKey].push(JSON.stringify(currentList));
        currentList.pop();
        scheduleSketchSave(false);
        renderInventionScreen();
      }
      return;
    }

    const prevJson = undoStack.pop();
    if (!studio.redoStacks[viewKey]) studio.redoStacks[viewKey] = [];
    studio.redoStacks[viewKey].push(JSON.stringify(currentList));

    try {
      studio.views[viewKey] = JSON.parse(prevJson);
    } catch (_) {}
    scheduleSketchSave(false);
    renderInventionScreen();
  }

  function performRedo(viewKey) {
    if (studio.recording || studio.preparing || state.videoWatching) return;
    const redoStack = studio.redoStacks[viewKey];
    if (!redoStack || redoStack.length === 0) return;

    const nextJson = redoStack.pop();
    if (!studio.undoStacks[viewKey]) studio.undoStacks[viewKey] = [];
    studio.undoStacks[viewKey].push(JSON.stringify(studio.views[viewKey] || []));

    try {
      studio.views[viewKey] = JSON.parse(nextJson);
    } catch (_) {}
    scheduleSketchSave(false);
    renderInventionScreen();
  }

  function eraseLineOrArrowWithCircle(stroke, cx, cy, r) {
    const effR = Math.max(r, r + (Number(stroke.width) || 4.5) * 0.35);
    const x1 = stroke.x1, y1 = stroke.y1, x2 = stroke.x2, y2 = stroke.y2;
    const dx = x2 - x1;
    const dy = y2 - y1;
    const a = dx * dx + dy * dy;
    if (a < 1e-9) {
      const d = Math.hypot(x1 - cx, y1 - cy);
      return d <= effR ? [] : [stroke];
    }
    const vx = x1 - cx;
    const vy = y1 - cy;
    const b = 2 * (vx * dx + vy * dy);
    const c = vx * vx + vy * vy - effR * effR;
    const disc = b * b - 4 * a * c;
    if (disc < 0) {
      const d = Math.hypot(x1 - cx, y1 - cy);
      return d <= effR ? [] : [stroke];
    }
    const sqrtDisc = Math.sqrt(disc);
    const t1 = (-b - sqrtDisc) / (2 * a);
    const t2 = (-b + sqrtDisc) / (2 * a);
    const tInStart = Math.max(0, t1);
    const tInEnd = Math.min(1, t2);
    if (tInStart >= tInEnd - 1e-4) {
      const d = Math.hypot(x1 - cx, y1 - cy);
      return d <= effR ? [] : [stroke];
    }

    const out = [];
    if (tInStart > 1e-4) {
      const endX = Math.round((x1 + tInStart * dx) * 10) / 10;
      const endY = Math.round((y1 + tInStart * dy) * 10) / 10;
      if (Math.hypot(endX - x1, endY - y1) >= 2) {
        out.push({
          ...stroke,
          type: "line",
          x1,
          y1,
          x2: endX,
          y2: endY,
        });
      }
    }

    if (tInEnd < 1 - 1e-4) {
      const startX = Math.round((x1 + tInEnd * dx) * 10) / 10;
      const startY = Math.round((y1 + tInEnd * dy) * 10) / 10;
      if (Math.hypot(x2 - startX, y2 - startY) >= 2) {
        out.push({
          ...stroke,
          x1: startX,
          y1: startY,
          x2,
          y2,
        });
      }
    }

    return out;
  }

  function erasePenStrokeWithCircle(stroke, cx, cy, r) {
    const points = stroke.points;
    if (!Array.isArray(points) || points.length === 0) return [];
    const effR = Math.max(r, r + (Number(stroke.width) || 4.5) * 0.35);

    if (points.length === 1) {
      const d = Math.hypot(points[0][0] - cx, points[0][1] - cy);
      return d <= effR ? [] : [stroke];
    }

    const subPolylines = [];
    let currentPoly = [];

    for (let i = 0; i < points.length - 1; i += 1) {
      const [x1, y1] = points[i];
      const [x2, y2] = points[i + 1];

      const dx = x2 - x1;
      const dy = y2 - y1;
      const a = dx * dx + dy * dy;

      if (a < 1e-9) {
        const d = Math.hypot(x1 - cx, y1 - cy);
        if (d > effR) {
          if (currentPoly.length === 0) currentPoly.push([x1, y1]);
        } else {
          if (currentPoly.length >= 2) subPolylines.push(currentPoly);
          currentPoly = [];
        }
        continue;
      }

      const vx = x1 - cx;
      const vy = y1 - cy;
      const b = 2 * (vx * dx + vy * dy);
      const c = vx * vx + vy * vy - effR * effR;
      const disc = b * b - 4 * a * c;

      if (disc < 0) {
        const d = Math.hypot(x1 - cx, y1 - cy);
        if (d > effR) {
          if (currentPoly.length === 0) currentPoly.push([x1, y1]);
          currentPoly.push([x2, y2]);
        } else {
          if (currentPoly.length >= 2) subPolylines.push(currentPoly);
          currentPoly = [];
        }
        continue;
      }

      const sqrtDisc = Math.sqrt(disc);
      const t1 = (-b - sqrtDisc) / (2 * a);
      const t2 = (-b + sqrtDisc) / (2 * a);
      const tInStart = Math.max(0, t1);
      const tInEnd = Math.min(1, t2);

      if (tInStart >= tInEnd - 1e-4) {
        const d = Math.hypot(x1 - cx, y1 - cy);
        if (d > effR) {
          if (currentPoly.length === 0) currentPoly.push([x1, y1]);
          currentPoly.push([x2, y2]);
        } else {
          if (currentPoly.length >= 2) subPolylines.push(currentPoly);
          currentPoly = [];
        }
        continue;
      }

      if (tInStart > 1e-4) {
        const enterX = Math.round((x1 + tInStart * dx) * 10) / 10;
        const enterY = Math.round((y1 + tInStart * dy) * 10) / 10;
        if (currentPoly.length === 0) currentPoly.push([x1, y1]);
        currentPoly.push([enterX, enterY]);
        if (currentPoly.length >= 2) subPolylines.push(currentPoly);
        currentPoly = [];
      } else {
        if (currentPoly.length >= 2) subPolylines.push(currentPoly);
        currentPoly = [];
      }

      if (tInEnd < 1 - 1e-4) {
        const exitX = Math.round((x1 + tInEnd * dx) * 10) / 10;
        const exitY = Math.round((y1 + tInEnd * dy) * 10) / 10;
        currentPoly = [[exitX, exitY], [x2, y2]];
      }
    }

    if (currentPoly.length >= 2) {
      subPolylines.push(currentPoly);
    }

    const validPolies = subPolylines.filter((poly) => {
      if (poly.length < 2) return false;
      let len = 0;
      for (let i = 0; i < poly.length - 1; i += 1) {
        len += Math.hypot(poly[i + 1][0] - poly[i][0], poly[i + 1][1] - poly[i][1]);
      }
      return len >= 1.5;
    });

    return validPolies.map((pts) => {
      const cleanPts = [pts[0]];
      for (let i = 1; i < pts.length; i += 1) {
        if (Math.hypot(pts[i][0] - cleanPts[cleanPts.length - 1][0], pts[i][1] - cleanPts[cleanPts.length - 1][1]) > 0.5) {
          cleanPts.push(pts[i]);
        }
      }
      return {
        ...stroke,
        points: cleanPts,
      };
    });
  }

  function eraseStrokesAt(viewKey, cx, cy, r) {
    const list = studio.views[viewKey] || [];
    if (!list.length) return false;

    let modified = false;
    const nextList = [];

    for (const stroke of list) {
      if (stroke.type === "pen") {
        const res = erasePenStrokeWithCircle(stroke, cx, cy, r);
        if (res.length !== 1 || res[0] !== stroke) {
          modified = true;
        }
        for (const s of res) nextList.push(s);
      } else if (stroke.type === "line" || stroke.type === "arrow") {
        const res = eraseLineOrArrowWithCircle(stroke, cx, cy, r);
        if (res.length !== 1 || res[0] !== stroke) {
          modified = true;
        }
        for (const s of res) nextList.push(s);
      } else {
        nextList.push(stroke);
      }
    }

    if (modified) {
      studio.views[viewKey] = nextList;
      return true;
    }
    return false;
  }

  function drawArrowhead(ctx, x1, y1, x2, y2, width, color) {
    const angle = Math.atan2(y2 - y1, x2 - x1);
    const headLen = Math.max(12, width * 3.1);
    ctx.save();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - headLen * Math.cos(angle - Math.PI / 6.5), y2 - headLen * Math.sin(angle - Math.PI / 6.5));
    ctx.lineTo(x2 - headLen * Math.cos(angle + Math.PI / 6.5), y2 - headLen * Math.sin(angle + Math.PI / 6.5));
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  function drawSingleStroke(ctx, s) {
    if (!s) return;
    const color = s.color || "#151a18";
    const width = Number(s.width) || 4.5;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    if (s.type === "pen" && Array.isArray(s.points) && s.points.length > 0) {
      ctx.beginPath();
      ctx.moveTo(s.points[0][0], s.points[0][1]);
      for (let i = 1; i < s.points.length; i += 1) {
        ctx.lineTo(s.points[i][0], s.points[i][1]);
      }
      if (s.points.length === 1) {
        ctx.lineTo(s.points[0][0] + 0.5, s.points[0][1] + 0.5);
      }
      ctx.stroke();
    } else if (s.type === "line" || s.type === "arrow") {
      ctx.beginPath();
      ctx.moveTo(s.x1, s.y1);
      ctx.lineTo(s.x2, s.y2);
      ctx.stroke();
      if (s.type === "arrow" && Math.hypot(s.x2 - s.x1, s.y2 - s.y1) > 4) {
        drawArrowhead(ctx, s.x1, s.y1, s.x2, s.y2, width, color);
      }
    }
    ctx.restore();
  }

  function renderSketchCanvas() {
    const canvas = $("sketch-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const W = canvas.width;
    const H = canvas.height;

    // 1. Patent drafting sheet background + grid
    ctx.fillStyle = "#fdfcf8";
    ctx.fillRect(0, 0, W, H);

    ctx.strokeStyle = "#f0ede3";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let x = 32; x < W; x += 32) {
      ctx.moveTo(x, 0);
      ctx.lineTo(x, H);
    }
    for (let y = 32; y < H; y += 32) {
      ctx.moveTo(0, y);
      ctx.lineTo(W, y);
    }
    ctx.stroke();

    // 2. Crisp sheet header baked into frames so muse-ember-1.0 sees the active view name
    const viewMeta = SHEET_VIEWS.find((v) => v.key === studio.activeView) || SHEET_VIEWS[0];
    const invTitle = (state.activeDetail && state.activeDetail.invention && state.activeDetail.invention.name) || "Invention";
    ctx.fillStyle = "rgba(245, 243, 236, 0.92)";
    ctx.fillRect(14, 12, Math.min(W - 28, 520), 28);
    ctx.strokeStyle = "#dedbd0";
    ctx.lineWidth = 1;
    ctx.strokeRect(14, 12, Math.min(W - 28, 520), 28);
    ctx.fillStyle = "#49534e";
    ctx.font = "700 12px Inter, ui-sans-serif, system-ui, sans-serif";
    const bannerText = `${viewMeta.banner}  ·  ${invTitle.slice(0, 48)}`;
    ctx.fillText(bannerText, 24, 30);

    // 3. Committed vector strokes for active view
    const strokes = studio.views[studio.activeView] || [];
    if (strokes.length === 0 && !studio.draftStroke && !studio.recording) {
      ctx.fillStyle = "#959e99";
      ctx.font = "500 14px Inter, ui-sans-serif, system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(
        `Sketch "${viewMeta.label}" here with Pen, Line, or Arrow — mic stays off while you draw.`,
        W / 2,
        H / 2
      );
      ctx.textAlign = "start";
    } else {
      for (const s of strokes) {
        drawSingleStroke(ctx, s);
      }
    }

    // 4. Live drag preview in Draw mode
    if (!studio.recording && studio.draftStroke) {
      drawSingleStroke(ctx, studio.draftStroke);
    }

    // 5. Live Pointer & Callout Spotlight overlay during Record Explanation mode
    if (studio.recording) {
      const now = performance.now();
      studio.calloutTrails = studio.calloutTrails.filter((t) => now - t.createdAt < 2800);

      for (const trail of studio.calloutTrails) {
        if (trail.view !== studio.activeView || trail.points.length < 2) continue;
        const age = (now - trail.createdAt) / 2800;
        const alpha = Math.max(0, 0.85 * (1 - age));
        ctx.save();
        ctx.strokeStyle = `rgba(200, 80, 36, ${alpha.toFixed(3)})`;
        ctx.lineWidth = 6;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.beginPath();
        ctx.moveTo(trail.points[0][0], trail.points[0][1]);
        for (let i = 1; i < trail.points.length; i += 1) {
          ctx.lineTo(trail.points[i][0], trail.points[i][1]);
        }
        ctx.stroke();
        const n = trail.points.length;
        if (Math.hypot(trail.points[n - 1][0] - trail.points[0][0], trail.points[n - 1][1] - trail.points[0][1]) > 18) {
          drawArrowhead(
            ctx,
            trail.points[Math.max(0, n - 4)][0],
            trail.points[Math.max(0, n - 4)][1],
            trail.points[n - 1][0],
            trail.points[n - 1][1],
            5,
            `rgba(200, 80, 36, ${alpha.toFixed(3)})`
          );
        }
        ctx.restore();
      }

      if (studio.activeCallout && studio.activeCallout.points.length > 1) {
        ctx.save();
        ctx.strokeStyle = "rgba(200, 80, 36, 0.92)";
        ctx.lineWidth = 6;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.beginPath();
        ctx.moveTo(studio.activeCallout.points[0][0], studio.activeCallout.points[0][1]);
        for (let i = 1; i < studio.activeCallout.points.length; i += 1) {
          ctx.lineTo(studio.activeCallout.points[i][0], studio.activeCallout.points[i][1]);
        }
        ctx.stroke();
        ctx.restore();
      }

      if (studio.pointerPos) {
        const [px, py] = studio.pointerPos;
        ctx.save();
        ctx.beginPath();
        ctx.arc(px, py, studio.isPointerDown ? 18 : 13, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(200, 80, 36, 0.22)";
        ctx.fill();
        ctx.lineWidth = 2.5;
        ctx.strokeStyle = "#c85024";
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(px, py, 4, 0, Math.PI * 2);
        ctx.fillStyle = "#c85024";
        ctx.fill();
        ctx.restore();
      }
    }

    // 6. Eraser cursor preview ring (when hovering or dragging with eraser in Draw mode)
    if (!studio.recording && studio.tool === "eraser" && studio.pointerPos) {
      const [ex, ey] = studio.pointerPos;
      const r = getEraserRadius();
      ctx.save();
      ctx.beginPath();
      ctx.arc(ex, ey, r, 0, Math.PI * 2);
      ctx.fillStyle = studio.isPointerDown ? "rgba(200, 80, 36, 0.16)" : "rgba(200, 80, 36, 0.08)";
      ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = studio.isPointerDown ? "#c85024" : "rgba(73, 83, 78, 0.65)";
      ctx.setLineDash([4, 3]);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(ex, ey, 2, 0, Math.PI * 2);
      ctx.fillStyle = "#c85024";
      ctx.fill();
      ctx.restore();
    }
  }

  function renderStudioControls(detail, emberOk, ffmpegOk) {
    // Sheet view tabs + stroke presence dots
    document.querySelectorAll("[data-sheet-view]").forEach((btn) => {
      const key = btn.getAttribute("data-sheet-view");
      btn.classList.toggle("active", key === studio.activeView);
      const dot = btn.querySelector("[data-slot-dot]");
      if (dot) {
        const hasStrokes = Array.isArray(studio.views[key]) && studio.views[key].length > 0;
        dot.classList.toggle("hidden", !hasStrokes);
      }
    });

    // Tool, color, width active states
    document.querySelectorAll("[data-draw-tool]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-draw-tool") === studio.tool);
    });
    document.querySelectorAll("[data-draw-color]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-draw-color") === studio.color);
    });
    document.querySelectorAll("[data-draw-width]").forEach((btn) => {
      btn.classList.toggle("active", Number(btn.getAttribute("data-draw-width")) === studio.width);
    });

    const undoBtn = $("studio-undo-btn");
    const redoBtn = $("studio-redo-btn");
    const viewKey = studio.activeView;
    const canUndo = (studio.undoStacks[viewKey] && studio.undoStacks[viewKey].length > 0) ||
                    (studio.views[viewKey] && studio.views[viewKey].length > 0);
    const canRedo = studio.redoStacks[viewKey] && studio.redoStacks[viewKey].length > 0;

    if (undoBtn) undoBtn.disabled = !canUndo || studio.recording || studio.preparing;
    if (redoBtn) redoBtn.disabled = !canRedo || studio.recording || studio.preparing;

    const toolbar = $("studio-draw-toolbar");
    if (toolbar) {
      toolbar.classList.toggle("locked", studio.recording || studio.preparing || state.videoWatching);
    }

    const frame = $("studio-canvas-frame");
    if (frame) frame.classList.toggle("is-recording", studio.recording);
    const hud = $("studio-recording-hud");
    if (hud) hud.classList.toggle("hidden", !studio.recording);

    const saveEl = $("studio-save-state");
    if (saveEl) {
      saveEl.textContent = studio.recording
        ? studio.hasMicAudio
          ? "● Recording Mic + Pointer Overlay"
          : "● Recording Pointer Overlay (No Mic Detected)"
        : studio.saveLabel;
    }

    const recBtn = $("studio-record-btn");
    const stopBtn = $("studio-stop-btn");
    const cancelBtn = $("studio-cancel-rec-btn");
    const uploadLabel = $("studio-upload-label");
    const uploadInput = $("studio-upload-input");

    if (recBtn) {
      recBtn.classList.toggle("hidden", studio.recording);
      recBtn.disabled = !ffmpegOk || studio.preparing || state.videoWatching;
      recBtn.textContent = studio.preparedAsset ? "● Record New Explanation" : "● Record Explanation";
    }
    if (stopBtn) stopBtn.classList.toggle("hidden", !studio.recording);
    if (cancelBtn) cancelBtn.classList.toggle("hidden", !studio.recording);
    if (uploadLabel) {
      uploadLabel.classList.toggle("hidden", studio.recording);
      if (uploadInput) uploadInput.disabled = !ffmpegOk || studio.preparing || state.videoWatching;
    }

    const capStatus = $("studio-capture-status");
    if (capStatus) {
      if (!ffmpegOk) {
        capStatus.textContent = "ffmpeg is unavailable on PATH — video conversion is paused without faking output.";
      } else if (studio.preparing) {
        capStatus.textContent = "Running 2-pass ffmpeg silence + stillness cut and checking <=200K input tokens…";
      } else if (state.videoWatching) {
        capStatus.textContent = "Muse Ember is watching your compact MP4 and staging Live Spec proposals…";
      } else if (studio.recording) {
        capStatus.textContent = "Point or drag on the drawing to spotlight mechanisms · Click 1–5 tabs above to switch views live.";
      } else {
        const drawnCount = SHEET_VIEWS.filter((v) => (studio.views[v.key] || []).length > 0).length;
        capStatus.textContent =
          drawnCount > 0
            ? `${drawnCount} view${drawnCount === 1 ? "" : "s"} drawn · Click Record Explanation (or upload a video) whenever you're ready.`
            : "Draw 1 or more views with mic off, then click Record Explanation — or upload an existing video.";
      }
    }

    // Preview card for prepared compact MP4
    const stageGrid = $("studio-stage-grid");
    const previewCard = $("studio-preview-card");
    const asset = studio.preparedAsset;
    if (!asset || studio.recording) {
      if (stageGrid) stageGrid.classList.remove("has-preview");
      if (previewCard) previewCard.classList.add("hidden");
      return;
    }

    if (stageGrid) stageGrid.classList.add("has-preview");
    if (previewCard) previewCard.classList.remove("hidden");

    const vMeta = asset.views || {};
    const parts = Array.isArray(vMeta.parts) && vMeta.parts.length > 0 ? vMeta.parts : null;
    const hasMultipleParts = parts && parts.length > 1;

    const curPartIdx = hasMultipleParts ? Math.min(Math.max(1, studio.previewPartIndex || 1), parts.length) : 1;
    studio.previewPartIndex = curPartIdx;

    const partsBar = $("studio-preview-parts-bar");
    if (partsBar) {
      if (hasMultipleParts) {
        partsBar.classList.remove("hidden");
        partsBar.innerHTML = parts
          .map((p) => {
            const isActive = p.part_index === curPartIdx;
            const durStr = formatDuration(p.duration_sec);
            const tokStr =
              p.estimated_input_tokens != null ? ` · ${Number(p.estimated_input_tokens).toLocaleString()} tok` : "";
            return `
              <button type="button" class="preview-part-btn ${isActive ? "active" : ""}" data-switch-part="${p.part_index}">
                Part ${p.part_index} of ${p.part_count} (${durStr}${tokStr})
              </button>
            `;
          })
          .join("");
      } else {
        partsBar.classList.add("hidden");
        partsBar.innerHTML = "";
      }
    }

    const streamUrl = `/api/inventions/${encodeURIComponent(detail.invention.id)}/video/${encodeURIComponent(asset.id)}/stream?part=${curPartIdx}`;
    const videoEl = $("studio-preview-video");
    const activeStreamKey = `${asset.id}_part${curPartIdx}`;
    if (videoEl && videoEl.getAttribute("data-stream-key") !== activeStreamKey) {
      videoEl.setAttribute("data-stream-key", activeStreamKey);
      videoEl.src = streamUrl;
    }

    const activePartInfo = hasMultipleParts ? parts[curPartIdx - 1] : null;
    const stats = (activePartInfo && activePartInfo.trim_stats) || vMeta.trim_stats || {};
    const withinBudget = vMeta.within_budget !== false;
    const estTokens = (activePartInfo && activePartInfo.estimated_input_tokens) || asset.estimated_input_tokens;

    $("studio-preview-title").textContent = hasMultipleParts
      ? asset.source_kind === "upload"
        ? `Trimmed Upload Ready (${parts.length} parts)`
        : `Trimmed Walkthrough Ready (${parts.length} parts)`
      : asset.source_kind === "upload"
      ? "Trimmed Upload Ready"
      : "Trimmed Walkthrough Ready";

    const tokBadge = $("studio-token-badge");
    if (hasMultipleParts) {
      tokBadge.className = "badge badge-confirmed";
      tokBadge.textContent = `Split into ${parts.length} parts (each <= 200K tokens) ✓`;
    } else if (estTokens != null) {
      if (withinBudget) {
        tokBadge.className = "badge badge-confirmed";
        tokBadge.textContent = `${Number(estTokens).toLocaleString()} / 200K tokens ✓`;
      } else {
        tokBadge.className = "badge badge-danger";
        tokBadge.textContent = `${Number(estTokens).toLocaleString()} > 200K limit`;
      }
    } else if (!emberOk) {
      tokBadge.className = "badge badge-prelim";
      tokBadge.textContent = "Tokens: Needs MODEL_API_KEY";
    } else {
      tokBadge.className = "badge badge-prelim";
      tokBadge.textContent = "Tokens verified at send";
    }

    const rawSec = stats.raw_duration_sec != null ? `${stats.raw_duration_sec}s` : "?";
    const cutSec =
      (activePartInfo ? activePartInfo.duration_sec : asset.duration_sec) != null
        ? `${activePartInfo ? activePartInfo.duration_sec : asset.duration_sec}s`
        : `${stats.edited_duration_sec || "?"}s`;
    const totalSecNote = hasMultipleParts ? ` · Total all parts: ${asset.duration_sec || "?"}s` : "";
    const trimmedSec = stats.trimmed_sec ? ` (-${stats.trimmed_sec}s cut)` : "";
    const dims = stats.width && stats.height ? ` · ${stats.width}×${stats.height}` : "";
    const kb =
      activePartInfo && activePartInfo.trim_stats && activePartInfo.trim_stats.size_bytes
        ? ` · ${Math.max(1, Math.round(activePartInfo.trim_stats.size_bytes / 1024))} KB`
        : stats.edited_bytes
        ? ` · ${Math.max(1, Math.round(stats.edited_bytes / 1024))} KB MP4`
        : "";
    const partNote = hasMultipleParts
      ? `<div><strong>Viewing:</strong> Part ${curPartIdx} of ${parts.length} (${cutSec})</div>`
      : "";
    const errLine = asset.error_detail
      ? `<div style="color:var(--red);margin-top:4px;font-weight:600">${escapeHtml(asset.error_detail)}</div>`
      : "";
    $("studio-preview-telemetry").innerHTML = `
      ${partNote}
      <div><strong>Cut:</strong> Raw ${escapeHtml(rawSec)} → Part ${escapeHtml(cutSec)}${escapeHtml(trimmedSec)}${escapeHtml(totalSecNote)}</div>
      <div><strong>Format:</strong> H.264${stats.has_audio ? " + AAC voice" : " (silent)"}${escapeHtml(dims)}${escapeHtml(kb)}</div>
      ${errLine}
    `;

    const sendEmberBtn = $("studio-send-ember-btn");
    if (sendEmberBtn) {
      sendEmberBtn.disabled = !withinBudget || !emberOk || state.videoWatching || studio.preparing;
      sendEmberBtn.textContent = state.videoWatching
        ? "Muse Ember Watching Walkthrough…"
        : hasMultipleParts
        ? `Send Walkthrough (${parts.length} parts) to Muse Ember →`
        : "Send Walkthrough to Muse Ember →";
    }
  }

  function stopActiveRecordingCleanup(cancel = false) {
    if (studio.recTimerId) {
      clearInterval(studio.recTimerId);
      studio.recTimerId = null;
    }
    if (studio.rafId) {
      cancelAnimationFrame(studio.rafId);
      studio.rafId = null;
    }
    if (cancel) {
      studio.recCancelled = true;
    }
    if (studio.mediaRecorder && studio.mediaRecorder.state !== "inactive") {
      try {
        studio.mediaRecorder.stop();
      } catch (_) {
        // ignore stop error
      }
    }
    if (studio.micStream) {
      studio.micStream.getTracks().forEach((t) => t.stop());
      studio.micStream = null;
    }
    if (studio.canvasStream) {
      studio.canvasStream.getTracks().forEach((t) => t.stop());
      studio.canvasStream = null;
    }
    studio.recording = false;
    studio.activeCallout = null;
    studio.pointerPos = null;
  }

  function pickRecorderMime(hasAudio) {
    if (typeof MediaRecorder === "undefined") return "";
    const candidates = hasAudio
      ? [
          "video/webm;codecs=vp8,opus",
          "video/webm;codecs=vp9,opus",
          "video/webm",
          "video/mp4",
        ]
      : ["video/webm;codecs=vp8", "video/webm", "video/mp4"];
    for (const mime of candidates) {
      if (MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(mime)) {
        return mime;
      }
    }
    return "";
  }

  async function startExplanationRecording() {
    if (studio.recording || studio.preparing || !state.activeInventionId) return;
    clearError();
    const canvas = $("sketch-canvas");
    if (!canvas || typeof canvas.captureStream !== "function" || typeof MediaRecorder === "undefined") {
      showError("This browser does not support HTML5 canvas MediaRecorder capture. You can still upload a video file.");
      return;
    }

    await scheduleSketchSave(true);

    let micStream = null;
    let hasMic = false;
    if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      try {
        micStream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true },
          video: false,
        });
        hasMic = micStream.getAudioTracks().length > 0;
      } catch (_) {
        micStream = null;
        hasMic = false;
      }
    }

    const canvasStream = canvas.captureStream(15);
    const combinedTracks = [...canvasStream.getVideoTracks()];
    if (micStream) {
      combinedTracks.push(...micStream.getAudioTracks());
    }
    const combinedStream = new MediaStream(combinedTracks);
    const mimeType = pickRecorderMime(hasMic);
    const recorder = mimeType
      ? new MediaRecorder(combinedStream, { mimeType })
      : new MediaRecorder(combinedStream);

    studio.micStream = micStream;
    studio.canvasStream = canvasStream;
    studio.hasMicAudio = hasMic;
    studio.mediaRecorder = recorder;
    studio.recChunks = [];
    studio.recCancelled = false;
    studio.recording = true;
    studio.recStartMs = Date.now();
    studio.calloutTrails = [];

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) {
        studio.recChunks.push(ev.data);
      }
    };

    recorder.onstop = async () => {
      const wasCancelled = studio.recCancelled;
      const chunks = studio.recChunks.slice();
      const recMime = recorder.mimeType || mimeType || "video/webm";
      stopActiveRecordingCleanup(false);
      renderInventionScreen();
      if (wasCancelled || chunks.length === 0) return;

      const blob = new Blob(chunks, { type: recMime });
      const ext = recMime.includes("mp4") ? "mp4" : "webm";
      await prepareVideoBlob(blob, `walkthrough.${ext}`, "walkthrough");
    };

    recorder.start(250);
    $("studio-rec-timer").textContent = "00:00";
    studio.recTimerId = setInterval(() => {
      const sec = (Date.now() - studio.recStartMs) / 1000;
      const el = $("studio-rec-timer");
      if (el) el.textContent = formatDuration(sec);
    }, 250);

    const tickCanvas = () => {
      if (!studio.recording) return;
      renderSketchCanvas();
      studio.rafId = requestAnimationFrame(tickCanvas);
    };
    studio.rafId = requestAnimationFrame(tickCanvas);
    renderInventionScreen();
  }

  async function prepareVideoBlob(blobOrFile, filename, sourceKind) {
    if (!state.activeInventionId) return;
    clearError();
    const targetInvId = state.activeInventionId;
    studio.preparing = true;
    studio.dismissedAssetId = null;
    renderInventionScreen();

    const fd = new FormData();
    fd.append("file", blobOrFile, filename);
    fd.append("source_kind", sourceKind);
    fd.append("views_json", JSON.stringify(studio.views));
    const noteEl = $("studio-watch-note");
    if (noteEl && noteEl.value.trim()) {
      fd.append("note", noteEl.value.trim());
    }

    try {
      const resp = await fetch(`/api/inventions/${encodeURIComponent(targetInvId)}/video/prepare`, {
        method: "POST",
        body: fd,
      });
      let data = null;
      try {
        data = await resp.json();
      } catch (_) {
        data = null;
      }
      if (!resp.ok) {
        throw new Error((data && (data.detail || data.error)) || `Video preparation failed (${resp.status})`);
      }
      studio.preparing = false;
      if (state.activeInventionId === targetInvId) {
        state.activeDetail = data.detail;
        studio.preparedAsset = data.asset;
      }
      await refreshBootstrap();
      renderAll();
    } catch (err) {
      studio.preparing = false;
      renderAll();
      showError(err.message);
    }
  }

  async function sendPreparedVideoToEmber() {
    if (!state.activeInventionId || !studio.preparedAsset || state.videoWatching) return;
    clearError();
    const targetInvId = state.activeInventionId;
    const assetId = studio.preparedAsset.id;
    const noteEl = $("studio-watch-note");
    const note = noteEl ? noteEl.value.trim() : "";

    state.videoWatching = true;
    renderInventionScreen();

    try {
      const res = await apiFetch(
        `/api/inventions/${encodeURIComponent(targetInvId)}/video/${encodeURIComponent(assetId)}/watch`,
        {
          method: "POST",
          body: JSON.stringify({ note, reasoning_effort: "low" }),
        }
      );
      state.videoWatching = false;
      if (noteEl) noteEl.value = "";
      if (state.activeInventionId === targetInvId) {
        studio.preparedAsset = null;
        state.activeDetail = res.detail;
      }
      state.usage = res.usage;
      await refreshBootstrap();
      renderAll();
    } catch (err) {
      state.videoWatching = false;
      try {
        await refreshBootstrap();
      } catch (_) {
        // ignore secondary error
      }
      renderAll();
      showError(err.message);
    }
  }

  function renderChatPanel(detail, emberOk) {
    const thread = $("chat-thread");
    const messages = detail.messages || [];

    if (messages.length === 0 && !state.chatSending && !state.videoWatching) {
      thread.innerHTML = `
        <div class="chat-empty">
          <strong>Conversation scoped to "${escapeHtml(detail.invention.name)}"</strong>
          <p style="margin:8px 0 0">Record a spoken walkthrough above or clarify how your mechanism operates and how it differs from familiar products.</p>
        </div>
      `;
    } else {
      const rendered = messages.map((m) => {
        if (m.role === "recall") {
          const meta = m.metadata || {};
          const q = meta.query || "memory lookup";
          const scope = meta.scope || "all_invention";
          const roundNum = meta.round ? `#${meta.round}` : "";
          const modeLabel = meta.retrieval_mode === "hybrid" ? "hybrid vec+FTS5" : "FTS5 lexical";
          const encBadge = meta.encrypted_content_replayed
            ? `<span class="recall-tag">encrypted_content replayed</span>`
            : "";
          const hitBadge = meta.is_miss
            ? `<span class="recall-tag miss">NO_RECORD_IN_INVENTION</span>`
            : `<span class="recall-tag hit">${Number(meta.hit_count || 1)} hit${Number(meta.hit_count || 1) === 1 ? "" : "s"}</span>`;
          return `
            <div class="recall-beat ${meta.is_miss ? "is-miss" : ""}">
              <div class="recall-beat-head">
                <strong>Recall Pause ${escapeHtml(roundNum)} · <code>recall_invention("${escapeHtml(q)}", "${escapeHtml(scope)}")</code></strong>
                <div class="recall-tags">${hitBadge}<span class="recall-tag">${escapeHtml(modeLabel)}</span>${encBadge}</div>
              </div>
              <div class="recall-beat-body">${escapeHtml(m.content)}</div>
            </div>
          `;
        }

        if (m.role === "video") {
          const vMeta = m.metadata || {};
          const assetId = vMeta.asset_id || "";
          const partIdx = vMeta.part_index || 1;
          const partCnt = vMeta.part_count || 1;
          const streamSrc = assetId
            ? `/api/inventions/${encodeURIComponent(detail.invention.id)}/video/${encodeURIComponent(assetId)}/stream?part=${partIdx}`
            : "";
          const vPills = [];
          if (partCnt > 1) {
            vPills.push(`<span class="turn-pill accent">Part ${partIdx} of ${partCnt}</span>`);
          }
          if (vMeta.duration_sec != null) {
            vPills.push(`<span class="turn-pill">${escapeHtml(vMeta.duration_sec)}s MP4</span>`);
          }
          if (vMeta.trimmed_sec) {
            vPills.push(`<span class="turn-pill">-${escapeHtml(vMeta.trimmed_sec)}s trimmed</span>`);
          }
          if (vMeta.input_tokens != null) {
            vPills.push(`<span class="turn-pill">${Number(vMeta.input_tokens).toLocaleString()} in tokens</span>`);
          }
          const authorLabel =
            partCnt > 1
              ? `You · Idea Walkthrough Video (Part ${partIdx} of ${partCnt})`
              : "You · Idea Walkthrough Video";
          return `
            <div class="chat-msg video">
              <span class="chat-msg-meta">${escapeHtml(authorLabel)}</span>
              <div class="chat-video-card">
                ${streamSrc ? `<video controls preload="metadata" src="${escapeHtml(streamSrc)}"></video>` : ""}
                <div class="chat-video-caption">${escapeHtml(m.content)}</div>
                ${vPills.length ? `<div class="turn-pills-row">${vPills.join("")}</div>` : ""}
              </div>
            </div>
          `;
        }

        const who =
          m.role === "inventor"
            ? "You"
            : m.role === "ember"
            ? "Muse Ember"
            : m.role === "system"
            ? "Invention Memory · Guardrail Sync"
            : m.role;
        let metaFooter = "";
        if (m.role === "ember" && m.metadata) {
          const lock = m.metadata.concept_lock || {};
          const u = m.metadata.usage || {};
          const propCount = Number(m.metadata.proposals_count || 0);
          const retiredCount = Number(m.metadata.retired_previous_video_proposals || 0);
          const pills = [];
          if (m.metadata.video_asset_id) {
            pills.push(`<span class="turn-pill accent">Watched MP4</span>`);
          }
          if (m.metadata.topic && m.metadata.topic.label) {
            pills.push(`<span class="turn-pill highlight" title="Muse Ember answered with full evaluation context for this topic">🎯 ${escapeHtml(m.metadata.topic.label)}</span>`);
          } else if (m.metadata.topic_evidence_included) {
            pills.push(`<span class="turn-pill highlight" title="Evaluation findings provided in prompt">🎯 Topic Grounded</span>`);
          }
          if (propCount > 0) {
            pills.push(`<span class="turn-pill accent">${propCount} Spec proposal${propCount === 1 ? "" : "s"}</span>`);
          }
          if (retiredCount > 0) {
            pills.push(`<span class="turn-pill">Retired ${retiredCount} prior pending video proposal${retiredCount === 1 ? "" : "s"}</span>`);
          }
          if (u.input_tokens != null) {
            const cachedNote = u.cached_tokens ? ` (${Number(u.cached_tokens).toLocaleString()} cached)` : "";
            const costNote = u.cost_usd != null ? ` · $${Number(u.cost_usd).toFixed(5)}` : "";
            pills.push(
              `<span class="turn-pill">${Number(u.input_tokens).toLocaleString()} in${escapeHtml(cachedNote)} · ${Number(u.output_tokens || 0).toLocaleString()} out${escapeHtml(costNote)}</span>`
            );
          }
          const lockLine = lock.governing_distinction
            ? `<div class="concept-lock-line"><strong>Concept lock:</strong> ${escapeHtml(lock.governing_distinction)}${
                lock.neighbor_resisted ? ` <em>(resisted: ${escapeHtml(lock.neighbor_resisted)})</em>` : ""
              }</div>`
            : "";
          if (lockLine || pills.length > 0) {
            metaFooter = `<div class="ember-turn-foot">${lockLine}${pills.length ? `<div class="turn-pills-row">${pills.join("")}</div>` : ""}</div>`;
          }
        }

        return `
          <div class="chat-msg ${escapeHtml(m.role)}">
            <span class="chat-msg-meta">${escapeHtml(who)}</span>
            <div class="chat-bubble">${escapeHtml(m.content)}</div>
            ${metaFooter}
          </div>
        `;
      });

      if (state.chatSending) {
        if (state.pendingUserMessage) {
          rendered.push(`
            <div class="chat-msg inventor">
              <span class="chat-msg-meta">You</span>
              <div class="chat-bubble">${escapeHtml(state.pendingUserMessage)}</div>
            </div>
          `);
        }
        rendered.push(`
          <div class="chat-thinking" role="status">
            <strong>Muse Ember reasoning on <code>POST /v1/responses</code>…</strong>
            <span>Anchored to Spec v${escapeHtml(detail.invention.spec_version)} · <code>recall_invention</code> active</span>
          </div>
        `);
      }

      if (state.videoWatching) {
        rendered.push(`
          <div class="chat-thinking" role="status">
            <strong>Muse Ember watching compact MP4 on <code>POST /v1/responses</code>…</strong>
            <span>Reading visual views + spoken audio together at low reasoning effort · Staging inline Spec proposals</span>
          </div>
        `);
      }

      thread.innerHTML = rendered.join("");
      thread.scrollTop = thread.scrollHeight;
    }

    const sendBtn = $("chat-send-btn");
    const chatInput = $("chat-input");
    if (sendBtn) {
      sendBtn.disabled = state.chatSending;
      sendBtn.textContent = state.chatSending ? "Ember Reasoning…" : "Send to Ember →";
    }
    if (chatInput) {
      chatInput.disabled = state.chatSending;
    }

    const topicBanner = $("chat-topic-banner");
    if (topicBanner) {
      if (state.activeDiscussTopic) {
        topicBanner.classList.remove("hidden");
        topicBanner.innerHTML = `
          <div class="chat-topic-content">
            <span class="chat-topic-badge">🎯 Focused Topic</span>
            <span class="chat-topic-title">${escapeHtml(state.activeDiscussTopic.label || state.activeDiscussTopic.kind)}</span>
            <span class="chat-topic-note">Muse Ember is primed with this evaluation data</span>
          </div>
          <button type="button" class="chat-topic-clear-btn" id="chat-topic-clear-btn" title="Clear topic focus">✕</button>
        `;
      } else {
        topicBanner.classList.add("hidden");
        topicBanner.innerHTML = "";
      }
    }

    $("chat-composer-status").textContent = state.chatSending
      ? "Running muse-ember-1.0 with include: [\"reasoning.encrypted_content\"]…"
      : emberOk
      ? "Live muse-ember-1.0 · Cache-safe Confirmed Spec prefix · Ctrl+Enter to send"
      : "MODEL_API_KEY missing — live calls refused until configured in .env";
  }

  function renderDefineMode(detail) {
    const mode = state.defineMode || "split";
    const studioEl = $("walkthrough-studio");
    const colsEl = $("define-columns");
    const collapsedBar = $("studio-collapsed-bar");

    document.querySelectorAll("[data-define-mode]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-define-mode") === mode);
    });

    const drawnCount = SHEET_VIEWS.filter((v) => (studio.views[v.key] || []).length > 0).length;
    const hasVideo = Boolean(detail && detail.video_walkthrough && detail.video_walkthrough.mp4_url);
    const videoSecs = hasVideo ? Math.round(Number(detail.video_walkthrough.duration_sec || 0)) : 0;

    let statusText = "Mic off · Ready to sketch or chat";
    let collapsedSub = `${drawnCount} view${drawnCount === 1 ? "" : "s"} drawn`;
    if (hasVideo) {
      collapsedSub += ` · ${videoSecs}s walkthrough ready`;
      statusText = `Walkthrough ready (${videoSecs}s) · Anchored to Muse Ember`;
    } else if (drawnCount > 0) {
      statusText = `${drawnCount} view${drawnCount === 1 ? "" : "s"} sketched · Record explanation when ready`;
    }

    const statusTextEl = $("define-status-text");
    if (statusTextEl) statusTextEl.textContent = statusText;
    const collapsedSubEl = $("studio-collapsed-sub");
    if (collapsedSubEl) collapsedSubEl.textContent = collapsedSub;

    if (studioEl && colsEl && collapsedBar) {
      if (mode === "studio") {
        studioEl.classList.remove("hidden");
        colsEl.classList.add("hidden");
        collapsedBar.classList.add("hidden");
      } else if (mode === "chat") {
        studioEl.classList.add("hidden");
        colsEl.classList.remove("hidden");
        collapsedBar.classList.remove("hidden");
      } else {
        studioEl.classList.remove("hidden");
        colsEl.classList.remove("hidden");
        collapsedBar.classList.add("hidden");
      }
    }
  }

  function renderSpecPanel(detail) {
    const container = $("spec-blocks-container");
    if (!container) return;
    const spec = detail.spec || {};
    const filter = state.specFilter || "all";

    document.querySelectorAll(".spec-filter-tab").forEach((tab) => {
      tab.classList.toggle("active", tab.getAttribute("data-spec-filter") === filter);
    });

    const guardsCount = (spec.key_constraints || []).length;
    const assumptionsCount = (spec.rejected_paths || []).length;
    const guardsPill = $("spec-guards-count");
    if (guardsPill) guardsPill.textContent = String(guardsCount);
    const assumptionsPill = $("spec-assumptions-count");
    if (assumptionsPill) assumptionsPill.textContent = String(assumptionsCount);

    const visibleBlocks = SPEC_BLOCK_META.filter((m) => {
      if (filter === "all") return true;
      if (filter === "mechanism") return m.category === "mechanism";
      if (filter === "guards") return m.category === "guards";
      if (filter === "assumptions") return m.category === "assumptions";
      return true;
    });

    container.innerHTML = visibleBlocks.map((meta) => {
      const entries = spec[meta.key] || [];
      const isAdding = state.openAddBlock === meta.key;

      const entriesHtml =
        entries.length === 0
          ? `<div class="spec-empty-hint">None recorded yet in this category. Click <strong>+ Add</strong> or clarify with Ember in chat.</div>`
          : entries
              .map((entry) => {
                if (state.editingEntryId === entry.id) {
                  const reasonPlaceholder = meta.needsReason
                    ? "Why was this ruled out?"
                    : "Optional causal why / engineering rationale…";
                  return `
                    <form class="spec-inline-form" data-save-edit="${escapeHtml(entry.id)}">
                      <textarea name="text" rows="3" required>${escapeHtml(entry.text)}</textarea>
                      <input type="text" name="reason" placeholder="${escapeHtml(reasonPlaceholder)}" value="${escapeHtml(entry.reason || "")}" ${meta.needsReason ? "required" : ""}>
                      <div class="spec-inline-btns">
                        <button type="button" class="btn btn-secondary btn-sm" data-cancel-edit>Cancel</button>
                        <button type="submit" class="btn btn-primary btn-sm">Save Confirmed</button>
                      </div>
                    </form>
                  `;
                }

                const isRemoval = entry.action === "remove";
                const badgeClass =
                  entry.status === "confirmed"
                    ? "badge-confirmed"
                    : entry.status === "proposed"
                    ? (isRemoval ? "badge-remove" : "badge-proposed")
                    : "badge-rejected";

                let conflictHtml = "";
                if (isRemoval) {
                  conflictHtml = `<div class="spec-conflict-box spec-remove-box"><strong>Proposed removal:</strong> ${escapeHtml(entry.target_text || entry.text)}</div>`;
                } else if (entry.target_text) {
                  conflictHtml = `<div class="spec-conflict-box"><strong>Replaces current:</strong> ${escapeHtml(entry.target_text)}</div>`;
                }

                const reasonHtml = entry.reason
                  ? `<p class="spec-entry-reason"><strong>Why:</strong> ${escapeHtml(entry.reason)}</p>`
                  : "";

                const actionsHtml =
                  entry.status === "proposed"
                    ? isRemoval
                      ? `
                        <div class="spec-proposal-actions">
                          <button type="button" class="btn btn-danger btn-sm" data-accept-prop="${escapeHtml(entry.id)}">Accept Removal</button>
                          <button type="button" class="btn btn-secondary btn-sm" data-reject-prop="${escapeHtml(entry.id)}">Keep Note</button>
                        </div>
                      `
                      : `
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

                const badgeLabel = isRemoval ? "removal" : entry.status;
                const textHtml = isRemoval
                  ? `<p class="spec-entry-text spec-entry-removal-text"><em>Proposes removing this entry from spec</em></p>`
                  : `<p class="spec-entry-text">${escapeHtml(entry.text)}</p>`;

                const sourceLabel =
                  entry.source === "rd_co_engineer"
                    ? "🛠️ R&D Co-Engineer"
                    : entry.source;
                const isHighlighted = state.highlightedSpecEntryId === entry.id;

                return `
                  <article id="spec-entry-card-${escapeHtml(entry.id)}" class="spec-entry-card ${entry.status === "proposed" ? "proposed" : ""} ${isHighlighted ? "highlighted" : ""}">
                    <div class="spec-entry-top">
                      <span class="badge ${badgeClass}">${escapeHtml(badgeLabel)}</span>
                      <span class="spec-entry-source">${escapeHtml(sourceLabel)} · v${entry.spec_version}</span>
                    </div>
                    ${conflictHtml}
                    ${textHtml}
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
            <input type="text" name="reason" placeholder="${
              meta.needsReason ? "Why was this ruled out? (required)" : "Optional causal rationale / why this holds…"
            }" ${meta.needsReason ? "required" : ""}>
            <div class="spec-inline-btns">
              <button type="button" class="btn btn-secondary btn-sm" data-cancel-add>Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm">Add</button>
            </div>
          </form>
        `
        : "";

      return `
        <div class="spec-block ${meta.themeClass || ""}">
          <div class="spec-block-head">
            <div class="spec-block-title-row">
              <span class="spec-block-icon">${meta.icon || "•"}</span>
              <span class="spec-block-title">${escapeHtml(meta.title)}</span>
              <span class="spec-block-badge">${escapeHtml(meta.badge)}</span>
            </div>
            <button type="button" class="btn-ghost" data-open-add="${escapeHtml(meta.key)}">+ Add</button>
          </div>
          <p class="spec-block-hint">${escapeHtml(meta.hint)}</p>
          <div class="spec-entry-list">${entriesHtml}</div>
          ${addFormHtml}
        </div>
      `;
    }).join("");
  }

  function _verdictLabelBadge(label) {
    const low = String(label || "").toLowerCase();
    if (low.includes("worth pursuing")) {
      return `<span class="badge badge-confirmed">${escapeHtml(label)}</span>`;
    }
    if (low.includes("rethink")) {
      return `<span class="badge badge-danger">${escapeHtml(label)}</span>`;
    }
    return `<span class="badge badge-prelim">${escapeHtml(label || "Proceed with caution")}</span>`;
  }

  function _closenessBadge(val) {
    const map = {
      clear_separation: ["Clear Separation", "badge-confirmed"],
      distant: ["Distant", "badge-confirmed"],
      moderate_overlap: ["Moderate Overlap", "badge-prelim"],
      neighbor: ["Neighbor", "badge-prelim"],
      high_overlap: ["High Overlap", "badge-danger"],
      close: ["Close Prior Art", "badge-danger"],
      unknown: ["Unknown", "badge-rejected"],
    };
    const [txt, cls] = map[val] || [val || "Unknown", "badge-rejected"];
    return `<span class="badge ${cls}">${escapeHtml(txt)}</span>`;
  }

  function _marketTagBadge(tag) {
    const map = {
      meaningful_need: ["Meaningful Need Gap", "badge-confirmed"],
      mixed_gap: ["Narrow / Mixed Gap", "badge-prelim"],
      bloat_risk: ["Market Bloat Risk", "badge-danger"],
      unknown_thin_data: ["Thin / Unknown Data", "badge-rejected"],
    };
    const [txt, cls] = map[tag] || ["Not Checked Yet", "badge-rejected"];
    return `<span class="badge ${cls}">${escapeHtml(txt)}</span>`;
  }

  function _overlapKindBadge(kind) {
    const map = {
      direct_functional_overlap: ["Direct Functional Overlap", "badge-danger"],
      partial_workaround: ["Partial Workaround", "badge-prelim"],
      superficial_lookalike: ["Superficial Lookalike", "badge-confirmed"],
    };
    const [txt, cls] = map[kind] || ["Neighbor Product", "badge-rejected"];
    return `<span class="badge ${cls}">${escapeHtml(txt)}</span>`;
  }

  function _difficultyBadge(level) {
    const map = {
      low: ["Low Build Difficulty", "badge-confirmed"],
      moderate: ["Moderate Build Difficulty", "badge-prelim"],
      high: ["High Build Difficulty", "badge-danger"],
      extreme: ["Extreme Build Difficulty", "badge-danger"],
      unknown: ["Difficulty Unknown", "badge-rejected"],
    };
    const [txt, cls] = map[level] || ["Unknown", "badge-rejected"];
    return `<span class="badge ${cls}">${escapeHtml(txt)}</span>`;
  }

  function _fitBadge(fit) {
    const map = {
      strong_fit: ["Strong Fit", "badge-confirmed"],
      viable_with_caveats: ["Viable w/ Caveats", "badge-prelim"],
      poor_fit: ["Poor Fit", "badge-rejected"],
    };
    const [txt, cls] = map[fit] || [fit || "Route", "badge-rejected"];
    return `<span class="badge ${cls}">${escapeHtml(txt)}</span>`;
  }

  function _demandBadge(sig) {
    const map = {
      strong_directional: ["Strong Directional Signal", "badge-confirmed"],
      moderate_directional: ["Moderate Directional Signal", "badge-prelim"],
      thin_or_unknown: ["Thin / Unknown Signal", "badge-rejected"],
    };
    const [txt, cls] = map[sig] || ["Thin / Unknown", "badge-rejected"];
    return `<span class="badge ${cls}">${escapeHtml(txt)}</span>`;
  }

  function _renderConceptLockFoot(payload) {
    if (!payload) return "";
    const lock = payload.concept_lock || {};
    const recalls = Array.isArray(payload.recalls) ? payload.recalls : [];
    const usage = payload.usage || {};
    const chips = [];

    if (lock.governing_distinction) {
      chips.push(
        `<span><strong>Anchored:</strong> ${escapeHtml(lock.governing_distinction)}${
          lock.neighbor_resisted ? ` <em>(resisted: ${escapeHtml(lock.neighbor_resisted)})</em>` : ""
        }</span>`
      );
    }
    if (recalls.length > 0) {
      chips.push(`<span class="turn-pill accent">${recalls.length} recall_invention check${recalls.length === 1 ? "" : "s"}</span>`);
    }
    if (usage.input_tokens != null && usage.input_tokens > 0) {
      const cachedNote = usage.cached_tokens ? ` (${Number(usage.cached_tokens).toLocaleString()} cached)` : "";
      const costNote = usage.cost_usd != null ? ` · $${Number(usage.cost_usd).toFixed(5)}` : "";
      chips.push(
        `<span class="turn-pill">${Number(usage.input_tokens).toLocaleString()} in${escapeHtml(cachedNote)} · ${Number(usage.output_tokens || 0).toLocaleString()} out${escapeHtml(costNote)}</span>`
      );
    }
    if (!chips.length) return "";
    return `<div class="verdict-foot-telemetry">${chips.join("")}</div>`;
  }

  function renderScoreView(detail, emberOk) {
    const container = $("score-view-container");
    if (!container) return;

    const inv = detail.invention;
    const ass = detail.latest_assessment;
    const reports = detail.verdict_reports || {};
    const comparisons = detail.comparisons || { patent: [], product: [] };
    const isRunningHere = state.verdictRunning && state.verdictInventionId === inv.id;

    const scoreRunBtn = $("score-run-btn");
    const scorePrelimBtn = $("score-prelim-btn");
    if (scoreRunBtn) {
      scoreRunBtn.disabled = state.verdictRunning || state.listRunnerActive;
      scoreRunBtn.textContent = isRunningHere
        ? "Running Viability Investigation…"
        : ass
        ? "↻ Refresh Viability Investigation"
        : "Run Viability Investigation";
    }
    if (scorePrelimBtn) {
      scorePrelimBtn.disabled = state.verdictRunning || state.listRunnerActive;
    }

    if (!ass) {
      container.innerHTML = `
        <section class="score-hero-card">
          <div style="text-align:center;padding:28px 16px">
            <div class="eyebrow" style="margin-bottom:6px">READY TO EVALUATE · NOT ASSESSED YET</div>
            <h2 style="margin:0 0 10px;font-size:24px">Test Whether This Invention Is Worth Pursuing</h2>
            <p style="max-width:620px;margin:0 auto 24px;font-size:14.5px;color:var(--ink-secondary);line-height:1.52">
              Your Confirmed Spec and Walkthrough drawings define what makes this idea unique. Run the Guided Viability Investigation to test it against real Google Patents, discover live market competitor products, evaluate manufacturing hurdles, and compute a two-pass Skeptical Viability Score.
            </p>
            <div style="display:flex;justify-content:center;gap:12px;flex-wrap:wrap">
              <button type="button" class="btn btn-secondary" id="score-empty-prelim-btn" ${!emberOk || state.verdictRunning ? "disabled" : ""}>Run Preliminary Spec Check (0 Searches)</button>
              <button type="button" class="btn btn-primary btn-lg" id="score-empty-run-btn" ${!emberOk || state.verdictRunning ? "disabled" : ""}>Run Full Viability Investigation (5 Steps) →</button>
            </div>
          </div>
        </section>

        <section class="pillars-card">
          <div class="section-eyebrow-head">
            <div>
              <div class="eyebrow">WHAT YOU GET</div>
              <h3>4 Core Decision Pillars &amp; Sourced Evidence</h3>
            </div>
          </div>
          <div class="pillars-grid-4">
            <div class="pillar-box pillar-advantage">
              <div class="pillar-head"><span>🌟</span><span>Strongest Advantage</span></div>
              <p>The single governing mechanical or market edge that separates your invention from familiar alternatives.</p>
            </div>
            <div class="pillar-box pillar-risk">
              <div class="pillar-head"><span>⚠️</span><span>Biggest Risk / Dealbreaker</span></div>
              <p>The engineering, physics, regulatory, or adoption hurdle most likely to kill the project early.</p>
            </div>
            <div class="pillar-box pillar-unknown">
              <div class="pillar-head"><span>❓</span><span>Critical Unknown</span></div>
              <p>The most dangerous unverified assumption that must be tested on a bench prototype first.</p>
            </div>
            <div class="pillar-box pillar-action">
              <div class="pillar-head"><span>🎯</span><span>Best Next Action</span></div>
              <p>The concrete, low-cost next step to validate or refute viability before spending serious capital.</p>
            </div>
          </div>
        </section>
      `;
      return;
    }

    // Assessed State
    const assMeta = (ass.criteria && ass.criteria._meta) || {};
    const confPct = Math.round(Number(ass.confidence || 0) * 100);
    const confBand = assMeta.confidence_band
      ? String(assMeta.confidence_band).toUpperCase()
      : confPct >= 75
      ? "HIGH"
      : confPct >= 40
      ? "MEDIUM"
      : "LOW";

    let deltaBadgeHtml = "";
    if (ass.previous_score != null && ass.potential_score != null) {
      const diff = Math.round((Number(ass.potential_score) - Number(ass.previous_score)) * 10) / 10;
      const arrow = diff > 0 ? "▲ +" : diff < 0 ? "▼ " : "● ";
      const movedTxt = ass.moved_criterion ? ` · ${ass.moved_criterion}` : "";
      deltaBadgeHtml = `<span class="turn-pill accent">${escapeHtml(`${arrow}${diff} from ${Math.round(ass.previous_score)}${movedTxt}`)}</span>`;
    }

    // Filter criteria
    const cFilter = state.criteriaFilter || "all";
    const filteredCriteria = CRITERIA_META.filter((c) => {
      const cData = ass.criteria && ass.criteria[c.key];
      const hasNum = cData && typeof cData.score === "number";
      if (cFilter === "scored") return hasNum;
      if (cFilter === "unscored") return !hasNum;
      return true;
    });

    const criteriaRowsHtml = filteredCriteria.map((c) => {
      const cData = ass.criteria && ass.criteria[c.key];
      const hasNum = cData && typeof cData.score === "number";
      const scoreVal = hasNum ? cData.score : null;
      const ratingText = hasNum ? `${cData.score} / 10` : "Unscored (unknown)";
      const ptsNote =
        hasNum && cData.points != null
          ? `${Number(cData.points).toFixed(1)} / ${c.weight} pts`
          : `Max: ${c.weight} pts`;

      let challengeChip = "";
      if (cData && typeof cData.pass1_score === "number" && hasNum && cData.pass1_score !== cData.score) {
        challengeChip = `<span class="criterion-challenge-chip">Pass 1: ${cData.pass1_score} → Challenged: ${cData.score}</span>`;
      } else if (cData && typeof cData.pass1_score === "number" && !hasNum) {
        challengeChip = `<span class="criterion-challenge-chip">Pass 1: ${cData.pass1_score} → Cleared</span>`;
      }

      const barPct = hasNum ? Math.max(5, Math.min(100, (scoreVal / 10) * 100)) : 0;
      const fillClass = scoreVal >= 7.5 ? "fill-green" : scoreVal >= 5.0 ? "fill-amber" : "";

      const isDisputing = state.disputingCriterionKey === c.key;
      const disputeFormHtml = isDisputing
        ? `
          <form class="criterion-dispute-form" data-submit-dispute="${escapeHtml(c.key)}">
            <textarea name="note" rows="2" required placeholder="State what Ember missed or substituted on '${escapeHtml(c.label)}' (writes an active drift_correction guardrail at 0 tokens)…"></textarea>
            <div class="spec-inline-btns">
              <button type="button" class="btn btn-secondary btn-sm" data-cancel-dispute>Cancel</button>
              <button type="submit" class="btn btn-secondary btn-sm" data-dispute-mode="save">Save Guardrail (0 tok)</button>
              <button type="submit" class="btn btn-primary btn-sm" data-dispute-mode="rescore" ${!emberOk || state.verdictRunning ? "disabled" : ""}>Save &amp; Re-score →</button>
            </div>
          </form>
        `
        : "";

      const discussPrompt = hasNum
        ? `Regarding criterion '${c.label}' (scored ${cData.score}/10): `
        : `Regarding criterion '${c.label}' (currently unscored): `;

      return `
        <article class="criterion-row-card ${hasNum ? "" : "unscored"}">
          <div class="criterion-row-head">
            <span class="criterion-row-title">${escapeHtml(c.label)}</span>
            <span class="criterion-row-score">${escapeHtml(ratingText)}</span>
          </div>
          <div class="criterion-bar-wrap">
            <div class="criterion-bar-track">
              <div class="criterion-bar-fill ${fillClass}" style="width: ${barPct}%"></div>
            </div>
            <span class="criterion-bar-meta">${escapeHtml(ptsNote)}</span>
          </div>
          ${challengeChip ? `<div>${challengeChip}</div>` : ""}
          ${cData && cData.rationale ? `<p class="criterion-row-prose">${escapeHtml(cData.rationale)}</p>` : ""}
          ${cData && cData.challenge_note ? `<div class="criterion-row-challenge"><strong>Skeptical Challenge:</strong> ${escapeHtml(cData.challenge_note)}</div>` : ""}
          <div class="criterion-row-footer">
            <button type="button" class="btn-ghost" data-open-dispute="${escapeHtml(c.key)}">⚑ Dispute Score</button>
            <button type="button" class="btn-ghost" data-discuss-kind="criterion" data-discuss-key="${escapeHtml(c.key)}" data-discuss-label="${escapeHtml(c.label)}" data-discuss-prompt="${escapeHtml(discussPrompt)}" data-discuss-topic="${escapeHtml(discussPrompt)}">Discuss in Chat →</button>
            <button type="button" class="btn-ghost rd-dial-in-btn" data-rd-trigger="criterion" data-rd-key="${escapeHtml(c.key)}" data-rd-label="${escapeHtml(c.label)}" data-rd-score="${escapeHtml(String(scoreVal ?? ''))}" data-rd-snippet="${escapeHtml(cData ? (cData.challenge_note || cData.rationale || '') : '')}" title="Dial in engineering solutions with R&D Co-Engineer">🛠️ Dial in in R&D</button>
          </div>
          ${disputeFormHtml}
        </article>
      `;
    }).join("");

    // Bridge 1: Patents
    const patRep = reports.patents;
    const patPayload = (patRep && patRep.payload) || {};
    const patCards = comparisons.patent || [];
    const patCloseness = patPayload.overall_closeness || (patRep ? "reviewed" : "unknown");
    const patTakeaway = patRep && patRep.summary_text
      ? patRep.summary_text.slice(0, 180) + (patRep.summary_text.length > 180 ? "…" : "")
      : "Not checked yet. Compare your mechanism against public Google Patents.";

    // Bridge 2: Market
    const mktRep = reports.market_bloat;
    const mktPayload = (mktRep && mktRep.payload) || {};
    const prodCards = comparisons.product || [];
    const mktTag = mktPayload.verdict_tag || (mktRep ? "reviewed" : "unknown");
    const mktTakeaway = mktPayload.headline_takeaway || (mktRep && mktRep.summary_text ? mktRep.summary_text.slice(0, 180) + "…" : "Not checked yet. Discover real competitor products via web search.");

    // Bridge 3: Ease & Troubles
    const easeRep = reports.ease_and_troubles;
    const easePayload = (easeRep && easeRep.payload) || {};
    const routesCount = (easePayload.realistic_paths_to_market || []).length;
    const troublesCount = (easePayload.likely_troubles || []).length;
    const easeDiff = easePayload.difficulty_level || (easeRep ? "reviewed" : "unknown");
    const easeTakeaway = easePayload.build_and_manufacturing
      ? easePayload.build_and_manufacturing.slice(0, 180) + (easePayload.build_and_manufacturing.length > 180 ? "…" : "")
      : "Not evaluated yet. Examines build difficulty, commercial routes, and engineering traps.";

    // Bridge 4: Buyer Demand
    const whoRep = reports.who_needs_it;
    const whoPayload = (whoRep && whoRep.payload) || {};
    const demandSig = whoPayload.demand_signal_strength || (whoRep ? "reviewed" : "unknown");
    const whoTakeaway = whoPayload.target_buyer_reality
      ? whoPayload.target_buyer_reality.slice(0, 180) + (whoPayload.target_buyer_reality.length > 180 ? "…" : "")
      : "Not evaluated yet. Identifies real target buyer, adoption hurdles, and price signals.";

    // Prompts and snippets for the 4 Core Decision Pillars
    const advVal = (ass.strongest_attribute || "").trim();
    const advSnippet = advVal.length > 120 ? advVal.slice(0, 117) + "…" : advVal;
    const advPrompt = advVal
      ? `Regarding our strongest advantage ('${advSnippet}'): How can we sharpen and defend this mechanical edge against existing alternatives?`
      : "Regarding our strongest advantage: ";

    const riskVal = (ass.biggest_risk || "").trim();
    const riskSnippet = riskVal.length > 120 ? riskVal.slice(0, 117) + "…" : riskVal;
    const riskPrompt = riskVal
      ? `Regarding our biggest risk ('${riskSnippet}'): How do we engineer around this trap or eliminate this failure mode?`
      : "Regarding our biggest risk: ";

    const unkVal = (ass.critical_unknown || "").trim();
    const unkSnippet = unkVal.length > 120 ? unkVal.slice(0, 117) + "…" : unkVal;
    const unkPrompt = unkVal
      ? `Regarding the critical unknown ('${unkSnippet}'): What is the lowest-cost bench test or prototype experiment to verify this?`
      : "Regarding the critical unknown: ";

    const actVal = (ass.next_action || "").trim();
    const actSnippet = actVal.length > 120 ? actVal.slice(0, 117) + "…" : actVal;
    const actPrompt = actVal
      ? `Regarding our best next action ('${actSnippet}'): Walk me step-by-step through executing this validation plan.`
      : "Regarding our best next action: ";

    container.innerHTML = `
      <!-- Hero Verdict Card -->
      <section class="score-hero-card">
        <div class="score-hero-grid">
          <div class="score-dial-box ${ass.is_preliminary ? "prelim" : ""}">
            <div class="score-dial-big">${ass.potential_score != null ? Math.round(ass.potential_score) : "—"}</div>
            <div class="score-dial-label">Potential Score</div>
            <div class="score-dial-conf">${confPct}% CONFIDENCE (${escapeHtml(confBand)})</div>
          </div>
          <div class="score-hero-details">
            <div class="score-badges-row">
              ${_verdictLabelBadge(ass.verdict_label)}
              ${
                ass.is_preliminary
                  ? `<span class="badge badge-prelim">Preliminary (&lt;75% Evidence)</span>`
                  : `<span class="badge badge-confirmed">High-Confidence Score</span>`
              }
              <span class="turn-pill">Spec v${escapeHtml(ass.spec_version)}</span>
              ${deltaBadgeHtml}
            </div>
            ${
              assMeta.pursuit_summary
                ? `<p class="score-hero-prose">${escapeHtml(assMeta.pursuit_summary)}</p>`
                : ""
            }
            ${
              assMeta.audit_summary
                ? `
                  <div class="score-challenge-box">
                    <span>🛡️</span>
                    <div><strong>Skeptical Challenge Pass:</strong> ${escapeHtml(assMeta.audit_summary)}</div>
                  </div>
                `
                : ""
            }
            <div class="score-hero-actions">
              <button type="button" class="btn btn-secondary btn-sm" data-run-step="score" ${!emberOk || state.verdictRunning ? "disabled" : ""}>↻ Re-score &amp; Challenge</button>
              <button type="button" class="btn btn-secondary btn-sm" data-discuss-kind="verdict_overall" data-discuss-key="overall" data-discuss-label="Overall Viability Verdict Score" data-discuss-prompt="Regarding the overall viability verdict score: " data-discuss-topic="Regarding the overall viability verdict score: ">Discuss in Chat →</button>
              <button type="button" class="btn btn-primary btn-sm" data-goto-evidence="all">Explore Evidence Deep Dive →</button>
            </div>
          </div>
        </div>
      </section>

      <!-- 4 Core Decision Pillars -->
      <section class="pillars-card">
        <div class="section-eyebrow-head">
          <div>
            <div class="eyebrow">DECISION MATRIX · DUAL-ACTION DEEP DIVE</div>
            <h3>4 Core Decision Pillars</h3>
          </div>
        </div>
        <div class="pillars-grid-4">
          <div class="pillar-box pillar-advantage">
            <div class="pillar-head"><span>🌟</span><span>Strongest Advantage</span></div>
            <p>${escapeHtml(ass.strongest_attribute || "—")}</p>
            <div class="pillar-actions">
              <button type="button" class="pillar-action-btn pillar-btn-evidence" data-goto-evidence="market_bloat" title="Inspect competitor and market bloat evidence">
                <span><span>🔍</span> Inspect Evidence</span><span>→</span>
              </button>
              <button type="button" class="pillar-action-btn pillar-btn-chat" data-discuss-kind="pillar" data-discuss-key="strongest_attribute" data-discuss-label="Decision Pillar: Strongest Advantage" data-discuss-prompt="${escapeHtml(advPrompt)}" data-discuss-topic="${escapeHtml(advPrompt)}" title="Discuss this advantage with Ember in Chat">
                <span><span>💬</span> Discuss in Chat</span><span>→</span>
              </button>
            </div>
          </div>
          <div class="pillar-box pillar-risk">
            <div class="pillar-head"><span>⚠️</span><span>Biggest Risk / Dealbreaker</span></div>
            <p>${escapeHtml(ass.biggest_risk || "—")}</p>
            <div class="pillar-actions">
              <button type="button" class="pillar-action-btn pillar-btn-evidence" data-goto-evidence="ease_and_troubles" title="Inspect manufacturing difficulty and identified trouble spots">
                <span><span>🔍</span> Inspect Evidence</span><span>→</span>
              </button>
              <button type="button" class="pillar-action-btn pillar-btn-chat" data-discuss-kind="pillar" data-discuss-key="biggest_risk" data-discuss-label="Decision Pillar: Biggest Risk" data-discuss-prompt="${escapeHtml(riskPrompt)}" data-discuss-topic="${escapeHtml(riskPrompt)}" title="Discuss engineering workarounds with Ember in Chat">
                <span><span>💬</span> Discuss in Chat</span><span>→</span>
              </button>
              <button type="button" class="pillar-action-btn pillar-btn-rd" data-rd-trigger="pillar" data-rd-key="biggest_risk" data-rd-label="Biggest Risk" data-rd-snippet="${escapeHtml(riskSnippet)}" title="Mitigate this risk with R&D Co-Engineer">
                <span><span>🛠️</span> Dial in in R&D</span><span>→</span>
              </button>
            </div>
          </div>
          <div class="pillar-box pillar-unknown">
            <div class="pillar-head"><span>❓</span><span>Critical Unknown</span></div>
            <p>${escapeHtml(ass.critical_unknown || "—")}</p>
            <div class="pillar-actions">
              <button type="button" class="pillar-action-btn pillar-btn-evidence" data-goto-evidence="ease_and_troubles" title="Inspect bottlenecks and unverified risks in build evidence">
                <span><span>🔍</span> Inspect Evidence</span><span>→</span>
              </button>
              <button type="button" class="pillar-action-btn pillar-btn-chat" data-discuss-kind="pillar" data-discuss-key="critical_unknown" data-discuss-label="Decision Pillar: Critical Unknown" data-discuss-prompt="${escapeHtml(unkPrompt)}" data-discuss-topic="${escapeHtml(unkPrompt)}" title="Design a validation bench test with Ember in Chat">
                <span><span>💬</span> Discuss in Chat</span><span>→</span>
              </button>
              <button type="button" class="pillar-action-btn pillar-btn-rd" data-rd-trigger="pillar" data-rd-key="critical_unknown" data-rd-label="Critical Unknown" data-rd-snippet="${escapeHtml(unkSnippet)}" title="Solve this unknown with R&D Co-Engineer">
                <span><span>🛠️</span> Dial in in R&D</span><span>→</span>
              </button>
            </div>
          </div>
          <div class="pillar-box pillar-action">
            <div class="pillar-head"><span>🎯</span><span>Best Next Action</span></div>
            <p>${escapeHtml(ass.next_action || "—")}</p>
            <div class="pillar-actions">
              <button type="button" class="pillar-action-btn pillar-btn-evidence" data-goto-evidence="ease_and_troubles" title="Inspect realistic paths to market and manufacturing routes">
                <span><span>🔍</span> Inspect Evidence</span><span>→</span>
              </button>
              <button type="button" class="pillar-action-btn pillar-btn-chat" data-discuss-kind="pillar" data-discuss-key="next_action" data-discuss-label="Decision Pillar: Best Next Action" data-discuss-prompt="${escapeHtml(actPrompt)}" data-discuss-topic="${escapeHtml(actPrompt)}" title="Plan validation execution with Ember in Chat">
                <span><span>💬</span> Discuss in Chat</span><span>→</span>
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- 8-Criteria Scorecard -->
      <section class="scorecard-card">
        <div class="section-eyebrow-head">
          <div>
            <div class="eyebrow">WEIGHTED EVALUATION</div>
            <h3>8-Pillar Scorecard (Pass 1 vs. Skeptical Challenge)</h3>
          </div>
          <div class="criteria-filter-pills" role="tablist" aria-label="Criteria filter">
            <button type="button" class="criteria-filter-btn ${cFilter === "all" ? "active" : ""}" data-criteria-filter="all">All (8)</button>
            <button type="button" class="criteria-filter-btn ${cFilter === "scored" ? "active" : ""}" data-criteria-filter="scored">Scored</button>
            <button type="button" class="criteria-filter-btn ${cFilter === "unscored" ? "active" : ""}" data-criteria-filter="unscored">Unscored</button>
          </div>
        </div>
        <div class="criteria-rows-list">${criteriaRowsHtml}</div>
      </section>

      <!-- Evidence at a Glance (4 Bridges to Deep Dive) -->
      <section class="evidence-bridges-card">
        <div class="section-eyebrow-head">
          <div>
            <div class="eyebrow">SOURCED RESEARCH · CLICK TO INSPECT</div>
            <h3>Evidence at a Glance</h3>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-goto-evidence="all">View All Evidence (4 Sections) →</button>
        </div>
        <div class="evidence-bridges-grid">
          <!-- Bridge 1: Patents -->
          <article class="bridge-card">
            <div class="bridge-card-head">
              <div class="bridge-title-group"><span>🔍</span><span>Google Patents</span></div>
              ${_closenessBadge(patCloseness)}
            </div>
            <div style="font-size:11.5px;color:var(--ink-muted);font-weight:600">${patCards.length} patent record${patCards.length === 1 ? "" : "s"} analyzed</div>
            <p class="bridge-card-prose">${escapeHtml(patTakeaway)}</p>
            <div class="bridge-card-action">
              <button type="button" class="bridge-jump-btn" data-goto-evidence="patents">Explore Patent Records (${patCards.length}) →</button>
            </div>
          </article>

          <!-- Bridge 2: Market -->
          <article class="bridge-card">
            <div class="bridge-card-head">
              <div class="bridge-title-group"><span>🛒</span><span>Market &amp; Competitors</span></div>
              ${_marketTagBadge(mktTag)}
            </div>
            <div style="font-size:11.5px;color:var(--ink-muted);font-weight:600">${prodCards.length} verified competitor URL${prodCards.length === 1 ? "" : "s"}</div>
            <p class="bridge-card-prose">${escapeHtml(mktTakeaway)}</p>
            <div class="bridge-card-action">
              <button type="button" class="bridge-jump-btn" data-goto-evidence="market_bloat">Explore Competitor Products (${prodCards.length}) →</button>
            </div>
          </article>

          <!-- Bridge 3: Ease & Troubles -->
          <article class="bridge-card">
            <div class="bridge-card-head">
              <div class="bridge-title-group"><span>⚙️</span><span>Manufacturing &amp; Build</span></div>
              ${_difficultyBadge(easeDiff)}
            </div>
            <div style="font-size:11.5px;color:var(--ink-muted);font-weight:600">${routesCount} route${routesCount === 1 ? "" : "s"} · ${troublesCount} trouble spot${troublesCount === 1 ? "" : "s"}</div>
            <p class="bridge-card-prose">${escapeHtml(easeTakeaway)}</p>
            <div class="bridge-card-action">
              <button type="button" class="bridge-jump-btn" data-goto-evidence="ease_and_troubles">Explore Build Troubles →</button>
            </div>
          </article>

          <!-- Bridge 4: Target Buyer -->
          <article class="bridge-card">
            <div class="bridge-card-head">
              <div class="bridge-title-group"><span>🎯</span><span>Target Buyer Reality</span></div>
              ${_demandBadge(demandSig)}
            </div>
            <div style="font-size:11.5px;color:var(--ink-muted);font-weight:600">Switching friction &amp; spend signals</div>
            <p class="bridge-card-prose">${escapeHtml(whoTakeaway)}</p>
            <div class="bridge-card-action">
              <button type="button" class="bridge-jump-btn" data-goto-evidence="who_needs_it">Explore Buyer Demand Reality →</button>
            </div>
          </article>
        </div>
      </section>
    `;
  }

  function renderEvidenceView(detail, emberOk, patentOk) {
    const inv = detail.invention;
    const pill = $("verdict-patent-pill");
    const pUsage = detail.patent_usage || {};
    const invUsed = pUsage.invention_searches || 0;
    const hasInvCap = pUsage.max_per_invention != null && pUsage.max_per_invention > 0;
    const invMax = hasInvCap ? pUsage.max_per_invention : 10;
    const invLimit = Boolean(pUsage.invention_limit_reached);
    if (pill) {
      pill.textContent = patentOk
        ? !hasInvCap
          ? `Google Patents (${invUsed} used)`
          : invLimit
          ? `Google Patents (${invUsed}/${invMax} max reached)`
          : `Google Patents (${invUsed}/${invMax} used)`
        : "SERPAPI_API_KEY missing";
      pill.classList.toggle("warn", invLimit || !patentOk);
    }

    const isRunningHere = state.verdictRunning && state.verdictInventionId === inv.id;
    const activeStep = isRunningHere ? state.verdictRunningStep : null;

    const runBtn = $("run-verdict-btn");
    const prelimBtn = $("run-prelim-btn");
    const ass = detail.latest_assessment;
    const reports = detail.verdict_reports || {};
    const comparisons = detail.comparisons || { patent: [], product: [] };

    if (runBtn) {
      runBtn.disabled = state.verdictRunning || state.listRunnerActive;
      if (isRunningHere && activeStep) {
        const sMeta = VERDICT_STEPS_META.find((s) => s.key === activeStep);
        runBtn.textContent = sMeta
          ? `Running ${sMeta.num}/5 · ${sMeta.short}…`
          : "Running Viability Investigation…";
      } else {
        runBtn.textContent = ass ? "↻ Refresh Viability Investigation" : "Run Viability Investigation";
      }
    }
    if (prelimBtn) {
      prelimBtn.disabled = state.verdictRunning || state.listRunnerActive;
    }

    // Stale Spec warning banner
    const staleBanner = $("verdict-stale-banner");
    if (staleBanner) {
      if (ass && Number(inv.spec_version) > Number(ass.spec_version || 1) && !isRunningHere) {
        $("verdict-stale-text").textContent = `Confirmed Spec is now v${inv.spec_version} (last scored on Spec v${ass.spec_version}). Refresh the investigation or individual cards below to recalculate.`;
        staleBanner.classList.remove("hidden");
      } else {
        staleBanner.classList.add("hidden");
      }
    }

    // 5-Step Progress Stepper
    const stepperEl = $("verdict-stepper");
    if (stepperEl) {
      stepperEl.innerHTML = VERDICT_STEPS_META.map((sm) => {
        let cls = "";
        let suffix = "";
        if (activeStep === sm.key) {
          cls = "running";
          suffix = " · Running…";
        } else if (sm.key === "score") {
          if (ass) {
            cls = "done";
            suffix = ass.potential_score != null ? ` · ${Math.round(ass.potential_score)}/100` : " · Done";
          }
        } else {
          const rep = reports[sm.key];
          if (rep && rep.status === "succeeded") {
            cls = "done";
            suffix = " · ✓";
          } else if (rep && rep.status === "failed") {
            cls = "warn";
            suffix = " · Skipped";
          }
        }
        return `
          <div class="v-step-pill ${cls}">
            <span class="v-step-num">${sm.num}</span>
            <span>${escapeHtml(sm.label)}${escapeHtml(suffix)}</span>
          </div>
        `;
      }).join("");
    }

    // Update section filter nav pills
    const curSec = state.evidenceSection || "all";
    document.querySelectorAll(".evidence-nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-evidence-section") === curSec);
    });

    const pCountEl = $("nav-count-patents");
    if (pCountEl) pCountEl.textContent = String(comparisons.patent ? comparisons.patent.length : 0);
    const mCountEl = $("nav-count-market");
    if (mCountEl) mCountEl.textContent = String(comparisons.product ? comparisons.product.length : 0);

    // Section 1: Patents
    const patRep = reports.patents;
    const patPayload = (patRep && patRep.payload) || {};
    const patentCards = comparisons.patent || [];

    const patentShelfHtml =
      patentCards.length > 0
        ? `
          <div class="evidence-shelf">
            ${patentCards
              .map((pt) => {
                const ev = pt.evidence || {};
                const pubNum = ev.external_id || pt.external_id_or_url || "Patent Record";
                const gUrl =
                  ev.url ||
                  (pubNum && !String(pubNum).startsWith("http")
                    ? `https://patents.google.com/patent/${encodeURIComponent(pubNum)}/en`
                    : "");
                const dateBits = [
                  ev.publication_date ? `Published ${ev.publication_date}` : "",
                  ev.filing_date ? `Filed ${ev.filing_date}` : "",
                  ev.assignee ? ev.assignee : "",
                  Array.isArray(ev.matched_queries) && ev.matched_queries.length > 1
                    ? `Corroborated across ${ev.matched_queries.length} search angles`
                    : "",
                ].filter(Boolean);
                return `
                  <article class="evidence-card">
                    <div class="evidence-card-top">
                      <div>
                        <code>${escapeHtml(pubNum)}</code>
                        <div class="evidence-title" style="margin-top:4px">${escapeHtml(pt.title || pubNum)}</div>
                      </div>
                      ${_closenessBadge(ev.closeness || "unknown")}
                    </div>
                    ${dateBits.length ? `<div style="font-size:11.8px;color:var(--ink-muted)">${escapeHtml(dateBits.join(" · "))}</div>` : ""}
                    ${
                      gUrl
                        ? `<a class="evidence-link" href="${escapeHtml(gUrl)}" target="_blank" rel="noopener noreferrer">Open on Google Patents (${escapeHtml(pubNum)}) ↗</a>`
                        : ""
                    }
                    ${pt.shared_function ? `<div><strong>Shared job:</strong> ${escapeHtml(pt.shared_function)}</div>` : ""}
                    ${
                      pt.how_invention_differs
                        ? `<div class="evidence-fork"><strong>Mechanical fork:</strong> ${escapeHtml(pt.how_invention_differs)}</div>`
                        : ""
                    }
                    ${
                      ev.abstract
                        ? `<div style="font-size:12px;color:var(--ink-muted)">${escapeHtml(String(ev.abstract).slice(0, 240))}${String(ev.abstract).length > 240 ? "…" : ""}</div>`
                        : `<div style="font-size:12px;color:var(--amber)">No usable abstract snippet in record — treated as unknown.</div>`
                    }
                  </article>
                `;
              })
              .join("")}
          </div>
        `
        : "";

    const customPatentQueryHtml = state.showCustomPatentQuery
      ? `
        <form class="competitor-url-bar" id="custom-patent-query-form" style="grid-template-columns:1fr auto auto">
          <input type="text" name="query" maxlength="240" required placeholder="Custom Google Patents keywords (e.g., float valve drum funnel automatic shutoff)…" value="${escapeHtml(state.customPatentQueryDraft || patPayload.query || "")}">
          <button type="button" class="btn btn-secondary btn-sm" data-cancel-patent-query>Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm" ${!emberOk || !patentOk || state.verdictRunning ? "disabled" : ""}>Search Google Patents →</button>
        </form>
      `
      : "";

    const patentsFallback = !patentOk
      ? "SERPAPI_API_KEY is missing in .env — Google Patents search explains its state honestly and will never fabricate patent numbers from memory."
      : invLimit && patentCards.length === 0
      ? `Per-invention SerpApi limit reached (${invUsed}/${invMax} used). No prior patent records stored.`
      : hasInvCap
      ? `Not checked yet (${invUsed}/${invMax} SerpApi searches used for this invention).`
      : `Not checked yet (${invUsed} SerpApi searches used for this invention).`;

    const executedAngles = Array.isArray(patPayload.queries_executed)
      ? patPayload.queries_executed.filter((q) => q && q.query && q.angle !== "cached")
      : [];
    const sweepAnglesHtml =
      executedAngles.length > 1
        ? `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px">
            ${executedAngles
              .map(
                (q, idx) =>
                  `<span class="turn-pill" title="${escapeHtml(q.angle || "")}">Angle ${idx + 1}: "${escapeHtml(
                    q.query
                  )}" (${Number(q.hits || 0)} hits)</span>`
              )
              .join("")}
          </div>`
        : "";

    const patBodyHtml =
      patRep && patRep.summary_text
        ? `
          <div class="verdict-prose-group">
            <div class="verdict-badges-row">
              ${_closenessBadge(patPayload.overall_closeness || "unknown")}
              ${
                executedAngles.length > 1
                  ? `<span class="turn-pill">Swept ${executedAngles.length} patent angles</span>`
                  : patPayload.query
                  ? `<span class="turn-pill">Query: "${escapeHtml(patPayload.query)}"</span>`
                  : ""
              }
              ${patPayload.cached_search ? `<span class="turn-pill">Cached for Spec</span>` : ""}
              <span class="turn-pill">${patentCards.length} unique patent record${patentCards.length === 1 ? "" : "s"}</span>
            </div>
            ${sweepAnglesHtml}
            ${
              patPayload.warning
                ? `<div class="verdict-audit-note">${escapeHtml(patPayload.warning)}</div>`
                : ""
            }
            <div class="verdict-subblock">
              <h4>Prior-Art Closeness &amp; Mechanical Forks</h4>
              <p>${escapeHtml(patRep.summary_text)}</p>
            </div>
          </div>
          ${patentShelfHtml}
          ${customPatentQueryHtml}
          ${_renderConceptLockFoot(patPayload)}
        `
        : `
          <p class="verdict-empty-note">${escapeHtml(patentsFallback)}</p>
          ${patentShelfHtml}
          ${customPatentQueryHtml}
        `;

    // Section 2: Market Bloat
    const mktRep = reports.market_bloat;
    const mktPayload = (mktRep && mktRep.payload) || {};
    const productCards = comparisons.product || [];

    const productShelfHtml =
      productCards.length > 0
        ? `
          <div class="evidence-shelf">
            ${productCards
              .map((pc) => {
                const ev = pc.evidence || {};
                const url = ev.url || pc.external_id_or_url || "";
                const isInventor = ev.source === "inventor";
                const priceTxt = ev.price_signal && ev.price_signal !== "unknown" ? ev.price_signal : "Price unknown";
                const revTxt = ev.review_signal && ev.review_signal !== "unknown" ? ev.review_signal : "Reviews unknown";
                return `
                  <article class="evidence-card">
                    <div class="evidence-card-top">
                      <div>
                        <div class="evidence-title">${escapeHtml(pc.title || url)}</div>
                        <div style="margin-top:4px;display:flex;gap:5px;flex-wrap:wrap">
                          ${_overlapKindBadge(ev.overlap_kind)}
                          <span class="turn-pill">${isInventor ? "Inventor URL" : "Verified web_search"}</span>
                        </div>
                      </div>
                      <button type="button" class="btn-ghost" data-remove-competitor="${escapeHtml(pc.id)}" title="Remove competitor URL">✕ Remove</button>
                    </div>
                    ${
                      url
                        ? `<a class="evidence-link" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(url)} ↗</a>`
                        : ""
                    }
                    <div style="font-size:12px;color:var(--ink-muted)"><strong>Price:</strong> ${escapeHtml(priceTxt)} · <strong>Activity:</strong> ${escapeHtml(revTxt)}</div>
                    ${pc.shared_function ? `<div><strong>Shared job:</strong> ${escapeHtml(pc.shared_function)}</div>` : ""}
                    ${
                      pc.how_invention_differs
                        ? `<div class="evidence-fork"><strong>How your invention differs:</strong> ${escapeHtml(pc.how_invention_differs)}</div>`
                        : ""
                    }
                  </article>
                `;
              })
              .join("")}
          </div>
        `
        : `<p class="verdict-empty-note" style="margin-top:10px">Zero verified competitor product URLs stored yet. Unsourced model recollections are strictly discarded.</p>`;

    const mktBodyHtml =
      mktRep && mktRep.summary_text
        ? `
          <div class="verdict-prose-group">
            <div class="verdict-badges-row">
              ${_marketTagBadge(mktPayload.verdict_tag)}
              ${
                mktPayload.web_search_calls != null
                  ? `<span class="turn-pill">${Number(mktPayload.web_search_calls)} Ember web_search call${Number(mktPayload.web_search_calls) === 1 ? "" : "s"}</span>`
                  : ""
              }
              <span class="turn-pill">${productCards.length} verified URL${productCards.length === 1 ? "" : "s"}</span>
              ${
                mktPayload.discarded_unverified_count > 0
                  ? `<span class="turn-pill">${Number(mktPayload.discarded_unverified_count)} unverified URL${Number(mktPayload.discarded_unverified_count) === 1 ? "" : "s"} discarded</span>`
                  : ""
              }
            </div>
            ${
              mktPayload.headline_takeaway
                ? `<p style="margin:2px 0 0;font-weight:700;font-size:15px">${escapeHtml(mktPayload.headline_takeaway)}</p>`
                : ""
            }
            ${
              mktPayload.bloat_vs_need_verdict
                ? `<div class="verdict-subblock"><h4>Bloat vs. Meaningful Need Verdict</h4><p>${escapeHtml(mktPayload.bloat_vs_need_verdict)}</p></div>`
                : `<div class="verdict-subblock"><p>${escapeHtml(mktRep.summary_text)}</p></div>`
            }
            ${
              mktPayload.functional_overlap_analysis
                ? `<div class="verdict-subblock"><h4>Functional Overlap vs. Superficial Lookalikes</h4><p>${escapeHtml(mktPayload.functional_overlap_analysis)}</p></div>`
                : ""
            }
          </div>
          ${productShelfHtml}
          ${_renderConceptLockFoot(mktPayload)}
        `
        : `
          <p class="verdict-empty-note">Not checked yet. Add known competitor URLs below or run the Viability Investigation so Ember searches the live web.</p>
          ${productCards.length > 0 ? productShelfHtml : ""}
        `;

    // Section 3: Ease & Troubles
    const easeRep = reports.ease_and_troubles;
    const easePayload = (easeRep && easeRep.payload) || {};
    const marketPaths = Array.isArray(easePayload.realistic_paths_to_market) ? easePayload.realistic_paths_to_market : [];
    const likelyTroubles = Array.isArray(easePayload.likely_troubles) ? easePayload.likely_troubles : [];

    const easeBodyHtml =
      easeRep && easeRep.summary_text
        ? `
          <div class="verdict-prose-group">
            <div class="verdict-badges-row">
              ${_difficultyBadge(easePayload.difficulty_level)}
              <span class="turn-pill">${marketPaths.length} market route${marketPaths.length === 1 ? "" : "s"}</span>
              <span class="turn-pill">${likelyTroubles.length} trouble spot${likelyTroubles.length === 1 ? "" : "s"}</span>
            </div>
            <div class="verdict-subblock">
              <h4>Build &amp; Manufacturing Reality (Your Drawn Mechanism)</h4>
              <p>${escapeHtml(easePayload.build_and_manufacturing || easeRep.summary_text)}</p>
            </div>
            ${
              marketPaths.length > 0
                ? `
                  <div>
                    <h4 style="margin:6px 0 8px;font-size:12.5px;text-transform:uppercase;letter-spacing:0.05em;color:var(--ink-secondary)">Realistic Paths to Market</h4>
                    <div class="paths-list">
                      ${marketPaths
                        .map(
                          (mp) => `
                            <div class="path-item">
                              <div class="evidence-card-top">
                                <strong>${escapeHtml(mp.route || "Route")}</strong>
                                ${_fitBadge(mp.fit_verdict)}
                              </div>
                              <p style="margin:0;color:var(--ink-secondary)">${escapeHtml(mp.rationale || "")}</p>
                            </div>
                          `
                        )
                        .join("")}
                    </div>
                  </div>
                `
                : ""
            }
            ${
              likelyTroubles.length > 0
                ? `
                  <div>
                    <h4 style="margin:6px 0 8px;font-size:12.5px;text-transform:uppercase;letter-spacing:0.05em;color:var(--ink-secondary)">Likely Troubles, Bottlenecks &amp; Unverified Risks</h4>
                    <div class="troubles-list">
                      ${likelyTroubles
                        .map(
                          (tr) => `
                            <div class="trouble-item">
                              <div class="evidence-card-top">
                                <strong>${escapeHtml(tr.title || "Trouble spot")}</strong>
                                <span class="turn-pill">${escapeHtml(String(tr.category || "risk").replace(/_/g, " "))}</span>
                              </div>
                              <p style="margin:0;color:var(--ink-secondary)">${escapeHtml(tr.detail || "")}</p>
                              <div style="margin-top:auto;padding-top:4px">
                                <button type="button" class="btn-ghost" data-discuss-kind="trouble" data-discuss-key="${escapeHtml(tr.title || '')}" data-discuss-label="${escapeHtml(`Likely Trouble: '${tr.title || 'Trouble'}'`)}" data-discuss-prompt="${escapeHtml(`Regarding likely trouble '${tr.title}': `)}" data-discuss-topic="${escapeHtml(`Regarding likely trouble '${tr.title}': `)}">Address / Refine in Chat →</button>
                              </div>
                            </div>
                          `
                        )
                        .join("")}
                    </div>
                  </div>
                `
                : ""
            }
          </div>
          ${_renderConceptLockFoot(easePayload)}
        `
        : `<p class="verdict-empty-note">Not checked yet — evaluates build tolerances, realistic commercialization paths, and engineering traps for your confirmed mechanism.</p>`;

    // Section 4: Who Needs It
    const whoRep = reports.who_needs_it;
    const whoPayload = (whoRep && whoRep.payload) || {};

    const whoBodyHtml =
      whoRep && whoRep.summary_text
        ? `
          <div class="verdict-prose-group">
            <div class="verdict-badges-row">
              ${_demandBadge(whoPayload.demand_signal_strength)}
            </div>
            ${
              whoPayload.target_buyer_reality
                ? `<div class="verdict-subblock"><h4>Who Truly Needs This Invention</h4><p>${escapeHtml(whoPayload.target_buyer_reality)}</p></div>`
                : `<div class="verdict-subblock"><p>${escapeHtml(whoRep.summary_text)}</p></div>`
            }
            ${
              whoPayload.adoption_friction
                ? `<div class="verdict-subblock"><h4>Adoption Friction (Why Users Hesitate to Switch)</h4><p>${escapeHtml(whoPayload.adoption_friction)}</p></div>`
                : ""
            }
            ${
              whoPayload.directional_demand_signal
                ? `<div class="verdict-subblock"><h4>Directional Demand Signal (Pricing &amp; Activity — Signal, Never a Census)</h4><p>${escapeHtml(whoPayload.directional_demand_signal)}</p></div>`
                : ""
            }
          </div>
          ${_renderConceptLockFoot(whoPayload)}
        `
        : `<p class="verdict-empty-note">Not checked yet — locks onto your spec's real user, adoption friction, and directional spend signals.</p>`;

    const stepBtnDisabled = !emberOk || state.verdictRunning || state.listRunnerActive ? "disabled" : "";

    const showAll = curSec === "all";
    const showPatents = showAll || curSec === "patents";
    const showMarket = showAll || curSec === "market_bloat";
    const showEase = showAll || curSec === "ease_and_troubles";
    const showWho = showAll || curSec === "who_needs_it";

    const stackHtml = `
      <section class="verdict-card ${activeStep === "patents" ? "is-running" : ""} ${showPatents ? "" : "hidden"}" data-evidence-card="patents">
        <div class="verdict-card-head">
          <div>
            <h3>🔍 Google Patents Closeness</h3>
            <span class="panel-sub">Published patent records compared against your Confirmed Spec with public Google Patents links</span>
          </div>
          <div class="verdict-head-actions">
            <button type="button" class="btn-ghost" data-toggle-patent-query>Custom Query</button>
            <button type="button" class="btn btn-secondary btn-sm" data-run-step="patents" ${stepBtnDisabled}>${
              activeStep === "patents" ? "Checking Patents…" : "↻ Refresh Patents"
            }</button>
            <button type="button" class="btn btn-secondary btn-sm" data-discuss-kind="verdict_section" data-discuss-key="patents" data-discuss-label="Google Patents Closeness" data-discuss-prompt="Regarding patent closeness: " data-discuss-topic="Regarding patent closeness: ">Discuss in Chat →</button>
            <button type="button" class="btn btn-secondary btn-sm rd-dial-in-btn" data-rd-trigger="verdict_section" data-rd-key="patents" data-rd-label="Google Patents Prior Art" data-rd-snippet="Prior art patent overlap" title="Design around close prior art with R&D Co-Engineer">🛠️ Design-Around in R&D</button>
          </div>
        </div>
        ${patBodyHtml}
      </section>

      <section class="verdict-card ${activeStep === "market_bloat" ? "is-running" : ""} ${showMarket ? "" : "hidden"}" data-evidence-card="market_bloat">
        <div class="verdict-card-head">
          <div>
            <h3>🛒 Real Need vs. Market Bloat</h3>
            <span class="panel-sub">Ember <code>web_search</code> + your URLs · Unsourced URLs discarded · Separates functional overlap from lookalikes</span>
          </div>
          <div class="verdict-head-actions">
            <button type="button" class="btn btn-secondary btn-sm" data-run-step="market_bloat" ${stepBtnDisabled}>${
              activeStep === "market_bloat" ? "Searching Web…" : "↻ Refresh Market Check"
            }</button>
            <button type="button" class="btn btn-secondary btn-sm" data-discuss-kind="verdict_section" data-discuss-key="market_bloat" data-discuss-label="Real Need vs. Market Bloat" data-discuss-prompt="Regarding Real Need vs. Market Bloat: " data-discuss-topic="Regarding Real Need vs. Market Bloat: ">Challenge in Chat →</button>
            <button type="button" class="btn btn-secondary btn-sm rd-dial-in-btn" data-rd-trigger="verdict_section" data-rd-key="market_bloat" data-rd-label="Real Need vs. Market Bloat" data-rd-snippet="Competitor overlap and market bloat" title="Troubleshoot competitor overlap with R&D Co-Engineer">🛠️ Troubleshoot in R&D</button>
          </div>
        </div>
        ${mktBodyHtml}
        <form class="competitor-url-bar" data-add-competitor-form>
          <input type="url" name="url" required placeholder="Add competitor product URL (https://…)">
          <input type="text" name="title" maxlength="160" placeholder="Optional product name or note…">
          <button type="submit" class="btn btn-secondary btn-sm" ${state.verdictRunning ? "disabled" : ""}>+ Add Competitor URL</button>
        </form>
      </section>

      <section class="verdict-card ${activeStep === "ease_and_troubles" ? "is-running" : ""} ${showEase ? "" : "hidden"}" data-evidence-card="ease_and_troubles">
        <div class="verdict-card-head">
          <div>
            <h3>⚙️ Ease of Bringing to Market &amp; Likely Troubles</h3>
            <span class="panel-sub">Build difficulty of your drawn mechanism, realistic market routes, and concrete engineering/cost traps</span>
          </div>
          <div class="verdict-head-actions">
            <button type="button" class="btn btn-secondary btn-sm" data-run-step="ease_and_troubles" ${stepBtnDisabled}>${
              activeStep === "ease_and_troubles" ? "Evaluating Build…" : "↻ Refresh Build &amp; Troubles"
            }</button>
            <button type="button" class="btn btn-secondary btn-sm" data-discuss-kind="verdict_section" data-discuss-key="ease_and_troubles" data-discuss-label="Manufacturing & Likely Troubles" data-discuss-prompt="Regarding manufacturing & likely troubles: " data-discuss-topic="Regarding manufacturing & likely troubles: ">Discuss in Chat →</button>
            <button type="button" class="btn btn-secondary btn-sm rd-dial-in-btn" data-rd-trigger="verdict_section" data-rd-key="ease_and_troubles" data-rd-label="Manufacturing & Likely Troubles" data-rd-snippet="Manufacturing difficulty and traps" title="Dial in materials and manufacturing with R&D Co-Engineer">🛠️ Dial in DFM</button>
          </div>
        </div>
        ${easeBodyHtml}
      </section>

      <section class="verdict-card ${activeStep === "who_needs_it" ? "is-running" : ""} ${showWho ? "" : "hidden"}" data-evidence-card="who_needs_it">
        <div class="verdict-card-head">
          <div>
            <h3>🎯 Who Actually Needs It &amp; Demand Reality</h3>
            <span class="panel-sub">Target buyer locked to your spec, adoption friction, and directional demand signals</span>
          </div>
          <div class="verdict-head-actions">
            <button type="button" class="btn btn-secondary btn-sm" data-run-step="who_needs_it" ${stepBtnDisabled}>${
              activeStep === "who_needs_it" ? "Evaluating Buyer…" : "↻ Refresh Buyer Check"
            }</button>
            <button type="button" class="btn btn-secondary btn-sm" data-discuss-kind="verdict_section" data-discuss-key="who_needs_it" data-discuss-label="Who Actually Needs This Invention" data-discuss-prompt="Regarding who actually needs this invention: " data-discuss-topic="Regarding who actually needs this invention: ">Discuss in Chat →</button>
            <button type="button" class="btn btn-secondary btn-sm rd-dial-in-btn" data-rd-trigger="verdict_section" data-rd-key="who_needs_it" data-rd-label="Target Buyer Wedge &amp; Unit Economics" data-rd-snippet="Target beachhead demographic, workflow fit, and unit economics" title="Dial in target buyer wedge and unit economics with R&D Co-Engineer">🛠️ Dial in Buyer Wedge</button>
          </div>
        </div>
        ${whoBodyHtml}
      </section>
    `;

    const stackEl = $("verdict-stack");
    if (stackEl) stackEl.innerHTML = stackHtml;
  }

  // --- Phase 6: R&D Co-Engineer Workshop (Brain 3) Functions ---

  async function fetchRDTriage(inventionId) {
    if (!inventionId) return null;
    try {
      const res = await apiFetch(`/api/inventions/${encodeURIComponent(inventionId)}/rd/triage`);
      state.rdTriage = res;
      renderRDTriageBadge();
      return res;
    } catch (err) {
      console.warn("Failed to fetch RD triage:", err);
      return null;
    }
  }

  function renderRDTriageBadge() {
    const badge = $("rd-topbar-gap-badge");
    if (!badge) return;
    const count = (state.rdTriage && state.rdTriage.gaps_count) || 0;
    if (count > 0) {
      badge.textContent = String(count);
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }
  }

  async function fetchRDMessages(inventionId) {
    if (!inventionId) return [];
    try {
      const res = await apiFetch(`/api/inventions/${encodeURIComponent(inventionId)}/rd/messages`);
      state.rdMessages = res.messages || [];
      return state.rdMessages;
    } catch (err) {
      console.warn("Failed to fetch RD messages:", err);
      return [];
    }
  }

  function resolveRichGapForContext(gapContext) {
    if (!gapContext) return null;
    const gaps = (state.rdTriage && state.rdTriage.gaps) || [];

    // 1. Try matching against detected triage gaps first
    const matched = gaps.find((g) => {
      if (gapContext.gap_id && g.gap_id === gapContext.gap_id) return true;
      if (gapContext.category === "criterion" && gapContext.criterion_key && g.criterion_key === gapContext.criterion_key) {
        return true;
      }
      if (gapContext.category === "pillar" && gapContext.criterion_key === "critical_unknown" && g.gap_id === "critical_unknown") {
        return true;
      }
      if (gapContext.category === "pillar" && gapContext.criterion_key === "biggest_risk" && g.gap_id === "biggest_risk") {
        return true;
      }
      return false;
    });
    if (matched) return matched;

    // 2. Otherwise enrich from state.activeDetail (e.g. scored criterion >= 7 or Evidence Deep Dive section)
    const detail = state.activeDetail || {};
    const ass = detail.latest_assessment || {};
    const reports = detail.verdict_reports || {};
    const key = gapContext.criterion_key || "";

    if (gapContext.category === "criterion" && key) {
      const cMeta = CRITERIA_META.find((c) => c.key === key);
      const cData = (ass.criteria && ass.criteria[key]) || {};
      const label = (cMeta && cMeta.label) || gapContext.title || key;
      const weight = cMeta ? cMeta.weight : 10;
      const sc = cData.score != null ? cData.score : null;
      return {
        gap_id: `manual_crit_${key}`,
        category: "criterion",
        category_label: "Scorecard Criterion",
        severity: sc == null || sc < 5 ? "high" : sc < 7 ? "medium" : "low",
        criterion_key: key,
        title: label,
        status_badge: sc != null ? `${sc}/10 · ${weight}% weight` : `Unscored · ${weight}% weight`,
        chip_label: gapContext.chip_label || `🛠️ ${label}`,
        issue_summary: cData.rationale || gapContext.context_snippet || "Inspect and refine this criterion in R&D.",
        auditor_note: cData.challenge_note || "",
        suggested_prompt: `Help strengthen '${label}'${sc != null ? ` (currently ${sc}/10)` : ""}: What concrete engineering, DFM, or market-wedge specifications can we lock into the Live Spec?`,
        problem_statement: gapContext.problem_statement || `Strengthen '${label}': ${cData.rationale || ""} ${cData.challenge_note || ""}`.trim(),
        context_snippet: cData.challenge_note || cData.rationale || gapContext.context_snippet || "",
      };
    }

    if (gapContext.category === "verdict_section" && key) {
      const rep = reports[key] || {};
      const payload = rep.payload || {};
      let summary = rep.summary_text || gapContext.context_snippet || "";
      let auditor = "";
      if (key === "ease_and_troubles") {
        summary = payload.build_and_manufacturing || summary;
        const troubles = Array.isArray(payload.likely_troubles) ? payload.likely_troubles : [];
        if (troubles.length > 0) {
          auditor = `Flagged trouble spots: ${troubles.slice(0, 3).map((t) => (typeof t === "string" ? t : t.trouble || t.title || "")).filter(Boolean).join("; ")}`;
        }
      } else if (key === "market_bloat") {
        summary = payload.headline_takeaway || summary;
        auditor = payload.functional_overlap_vs_lookalikes || "";
      } else if (key === "who_needs_it") {
        summary = payload.primary_buyer || summary;
        auditor = payload.adoption_friction || "";
      }
      return {
        gap_id: `manual_sec_${key}`,
        category: "verdict_section",
        category_label: "Evidence Deep Dive",
        severity: "medium",
        criterion_key: key,
        title: gapContext.title || gapContext.chip_label || key,
        status_badge: "Section Finding",
        chip_label: gapContext.chip_label || key,
        issue_summary: summary || "No section summary recorded yet. Run the Viability Investigation or ask R&D directly.",
        auditor_note: auditor,
        suggested_prompt: gapContext.suggested_prompt || `Help engineer solutions for ${gapContext.title || key}: What concrete materials, geometry, DFM, or buyer-wedge refinements should we lock into the Live Spec?`,
        problem_statement: gapContext.problem_statement || summary,
        context_snippet: summary,
      };
    }

    return {
      gap_id: gapContext.gap_id || `manual_${key || "focus"}`,
      category: gapContext.category || "custom",
      category_label: "Verdict Finding",
      severity: gapContext.severity || "medium",
      criterion_key: key,
      title: gapContext.title || gapContext.chip_label || "Selected Verdict Issue",
      status_badge: gapContext.status_badge || "Selected Issue",
      chip_label: gapContext.chip_label || "Selected Issue",
      issue_summary: gapContext.issue_summary || gapContext.context_snippet || gapContext.problem_statement || "",
      auditor_note: gapContext.auditor_note || "",
      suggested_prompt: gapContext.suggested_prompt || gapContext.problem_statement || "",
      problem_statement: gapContext.problem_statement || "",
      context_snippet: gapContext.context_snippet || "",
    };
  }

  async function openRDDrawer(gapContext = null) {
    if (!state.activeInventionId) return;
    state.rdDrawerOpen = true;
    if (gapContext) {
      state.rdInspectedGap = resolveRichGapForContext(gapContext);
    }
    const drawerEl = $("rd-workshop-drawer");
    const backdropEl = $("rd-drawer-backdrop");
    if (drawerEl) drawerEl.classList.remove("hidden");
    if (backdropEl) backdropEl.classList.remove("hidden");

    renderRDDrawer();
    await Promise.all([
      fetchRDTriage(state.activeInventionId),
      fetchRDMessages(state.activeInventionId),
    ]);
    if (gapContext) {
      state.rdInspectedGap = resolveRichGapForContext(gapContext);
    }
    renderRDDrawer();

    if (!gapContext) {
      setTimeout(() => {
        const inp = $("rd-chat-input");
        if (inp) inp.focus();
      }, 40);
    }
  }

  function closeRDDrawer() {
    state.rdDrawerOpen = false;
    state.rdInspectedGap = null;
    const drawerEl = $("rd-workshop-drawer");
    const backdropEl = $("rd-drawer-backdrop");
    const inspectorEl = $("rd-gap-inspector");
    if (drawerEl) drawerEl.classList.add("hidden");
    if (backdropEl) backdropEl.classList.add("hidden");
    if (inspectorEl) inspectorEl.classList.add("hidden");
  }

  function renderRDGapInspector() {
    const inspectorEl = $("rd-gap-inspector");
    if (!inspectorEl) return;

    if (!state.rdDrawerOpen || !state.rdInspectedGap) {
      inspectorEl.classList.add("hidden");
      inspectorEl.innerHTML = "";
      return;
    }

    const gap = state.rdInspectedGap;
    const catLabel = gap.category_label || "Verdict Gap";
    const sev = ["high", "medium", "low"].includes(gap.severity) ? gap.severity : "medium";
    const statusBadge = gap.status_badge || "";
    const title = gap.title || gap.chip_label || "Selected Verdict Issue";
    const issueSummary = gap.issue_summary || gap.context_snippet || gap.problem_statement || "No additional details recorded.";
    const auditorNote = gap.auditor_note || "";
    const suggestedPrompt = gap.suggested_prompt || gap.problem_statement || "";
    const auditorHeading =
      gap.category === "patent_avoidance"
        ? "Prior Art Distinction Status"
        : gap.category === "verdict_section"
        ? "Key Friction / Overlap Detail"
        : "Skeptical Challenge · Pass 2 Note";

    inspectorEl.classList.remove("hidden");
    inspectorEl.innerHTML = `
      <div class="rd-inspector-head">
        <div>
          <div class="rd-inspector-meta-row">
            <span class="rd-inspector-cat-pill">${escapeHtml(catLabel)}</span>
            ${statusBadge ? `<span class="rd-inspector-badge sev-${escapeHtml(sev)}">${escapeHtml(statusBadge)}</span>` : ""}
          </div>
          <h4 class="rd-inspector-title">${escapeHtml(title)}</h4>
        </div>
        <button type="button" class="btn-ghost" data-rd-close-inspector aria-label="Close issue preview" title="Close issue preview">✕</button>
      </div>

      <div class="rd-inspector-body">
        <div>
          <span class="rd-inspector-section-label">What the Verdict Flagged</span>
          <p class="rd-inspector-prose">${escapeHtml(issueSummary)}</p>
        </div>

        ${
          auditorNote
            ? `
              <div class="rd-inspector-callout">
                <span class="rd-inspector-section-label" style="color:#8c3210;">${escapeHtml(auditorHeading)}</span>
                <p>${escapeHtml(auditorNote)}</p>
              </div>
            `
            : ""
        }

        ${
          suggestedPrompt
            ? `
              <div class="rd-inspector-prompt-box">
                <span class="rd-inspector-section-label">R&amp;D Direction (if sent to chat)</span>
                <p>${escapeHtml(suggestedPrompt)}</p>
              </div>
            `
            : ""
        }
      </div>

      <div class="rd-inspector-foot">
        <button type="button" class="btn btn-ghost btn-sm" data-rd-close-inspector>Not Now</button>
        <div class="rd-inspector-foot-right">
          <button type="button" class="btn btn-secondary btn-sm" data-rd-load-gap-prompt title="Copy into the chat box so you can edit or add notes before sending">✎ Edit in Prompt</button>
          <button type="button" class="btn btn-primary btn-sm" data-rd-send-gap-chat ${state.rdChatSending ? "disabled" : ""}>${
            state.rdChatSending ? "Analyzing…" : "⚡ Send to R&D Chat →"
          }</button>
        </div>
      </div>
    `;
  }

  function renderRDDrawer() {
    const drawerEl = $("rd-workshop-drawer");
    if (!drawerEl || !state.activeDetail) return;

    renderRDGapInspector();

    const inv = state.activeDetail.invention || {};
    const scopeEl = $("rd-scope-bar");
    if (scopeEl) {
      scopeEl.innerHTML = `
        <span><strong>${escapeHtml(inv.name || "Invention")}</strong> · Spec v${escapeHtml(String(inv.spec_version || 1))}</span>
        <span class="badge badge-confirmed">🔍 web_search + recall</span>
      `;
    }

    // Triage panel
    const triageChipsEl = $("rd-triage-chips");
    const triageCountEl = $("rd-triage-count");
    const gaps = (state.rdTriage && state.rdTriage.gaps) || [];
    if (triageCountEl) {
      triageCountEl.textContent = `${gaps.length} Actionable Gap${gaps.length === 1 ? "" : "s"}`;
    }
    if (triageChipsEl) {
      if (gaps.length === 0) {
        triageChipsEl.innerHTML = `<span style="font-size:11.5px;color:var(--ink-secondary);">Scan ready · Click any criterion or ask below.</span>`;
      } else {
        triageChipsEl.innerHTML = gaps
          .map((g) => {
            const isInspected = state.rdInspectedGap && state.rdInspectedGap.gap_id === g.gap_id;
            const isActive = state.rdActiveGapFocus && state.rdActiveGapFocus.gap_id === g.gap_id;
            return `
              <button type="button" class="rd-triage-chip ${isInspected ? "inspected" : ""} ${isActive ? "active" : ""}" data-rd-chip-id="${escapeHtml(g.gap_id)}" title="Click to inspect this issue in the side panel">
                ${escapeHtml(g.chip_label)}
              </button>
            `;
          })
          .join("");
      }
    }

    // Focus banner
    const focusBanner = $("rd-focus-banner");
    const focusLabel = $("rd-focus-label");
    if (focusBanner && focusLabel) {
      if (state.rdActiveGapFocus) {
        focusBanner.classList.remove("hidden");
        focusLabel.textContent = state.rdActiveGapFocus.chip_label || state.rdActiveGapFocus.title || "Active Problem Focus";
      } else {
        focusBanner.classList.add("hidden");
      }
    }

    // In-Drawer Spec Confirmation Toast
    const toastBanner = $("rd-toast-banner");
    const toastBody = $("rd-toast-body");
    if (toastBanner && toastBody) {
      if (state.rdToast) {
        toastBanner.classList.remove("hidden");
        const jumpBtn = state.rdToast.specEntryId
          ? `<button type="button" class="btn btn-primary btn-sm" data-rd-jump-spec="${escapeHtml(state.rdToast.specEntryId)}" data-rd-jump-block="${escapeHtml(state.rdToast.block || "")}">View in Live Spec →</button>`
          : "";
        toastBody.innerHTML = `
          <span><strong>✓ Added to Live Spec:</strong> ${escapeHtml(state.rdToast.message)}</span>
          ${jumpBtn}
        `;
      } else {
        toastBanner.classList.add("hidden");
      }
    }

    // Thread
    const threadEl = $("rd-chat-thread");
    if (threadEl) {
      const prevScrollTop = threadEl.scrollTop;
      const wasNearBottom =
        threadEl.scrollHeight - threadEl.scrollTop - threadEl.clientHeight < 80;
      const msgs = state.rdMessages || [];
      const rendered = [];

      if (msgs.length === 0 && !state.rdChatSending) {
        rendered.push(`
          <div style="padding:18px 14px;color:var(--ink-secondary);font-size:13px;line-height:1.5;">
            <strong style="color:var(--ink);display:block;margin-bottom:6px;">🛠️ Senior R&D Mechanical &amp; DFM Partner</strong>
            Brain 3 works through materials, geometry tolerances, tooling quotes, and patent design-arounds. Click a <strong>Verdict Gap Chip</strong> above to view the issue in the side panel and decide if you want to send it to chat, or ask any technical question below.
          </div>
        `);
      }

      for (const m of msgs) {
        if (m.role === "inventor") {
          rendered.push(`
            <div class="chat-msg inventor">
              <span class="chat-msg-meta">You · R&amp;D Studio</span>
              <div class="chat-bubble">${escapeHtml(m.content)}</div>
            </div>
          `);
        } else if (m.role === "recall") {
          rendered.push(`
            <div class="recall-pause-box">
              <div class="recall-pause-head">
                <span class="rec-dot"></span>
                <strong>Memory Recall Pause</strong>
              </div>
              <p class="recall-pause-summary">${escapeHtml(m.content)}</p>
            </div>
          `);
        } else {
          const meta = m.metadata || {};
          const webSearches = Number(meta.web_search_calls || 0);
          const webSearchBadge = webSearches > 0
            ? `<span class="badge badge-confirmed" style="margin-bottom:6px;display:inline-block;">🔍 ${webSearches} Web Search${webSearches === 1 ? "" : "es"} Grounded</span>`
            : "";

          const conceptLock = meta.concept_lock || {};
          let lockHtml = "";
          if (conceptLock.governing_distinction || conceptLock.neighbor_resisted) {
            lockHtml = `
              <div class="concept-lock-badge" style="margin-bottom:8px;">
                ${conceptLock.governing_distinction ? `<div><strong>Governing Distinction:</strong> ${escapeHtml(conceptLock.governing_distinction)}</div>` : ""}
                ${conceptLock.neighbor_resisted ? `<div><strong>Neighbor Resisted:</strong> ${escapeHtml(conceptLock.neighbor_resisted)}</div>` : ""}
              </div>
            `;
          }

          const opts = Array.isArray(m.options) ? m.options : [];
          const optRes = meta.option_resolution || null;
          let optionsHtml = "";

          if (optRes && optRes.status === "adopted") {
            const existsInSpec = optRes.live_entry_exists !== false;
            const blockTitle = specBlockLabel(optRes.block || "key_constraints");
            const verBadge = optRes.spec_version ? ` · Spec v${escapeHtml(String(optRes.spec_version))}` : "";
            optionsHtml = `
              <div class="rd-option-resolved-card ${existsInSpec ? "" : "removed"}">
                <div class="rd-option-resolved-top">
                  <span class="badge ${existsInSpec ? "badge-confirmed" : "badge-prelim"}">
                    ${existsInSpec ? `✓ Added to Live Spec · ${escapeHtml(blockTitle)}${verBadge}` : "Removed from Live Spec"}
                  </span>
                  ${
                    existsInSpec && optRes.spec_entry_id
                      ? `<button type="button" class="btn btn-secondary btn-sm" data-rd-jump-spec="${escapeHtml(optRes.spec_entry_id)}" data-rd-jump-block="${escapeHtml(optRes.block || "")}">View Note in Spec →</button>`
                      : ""
                  }
                </div>
                <div class="rd-option-resolved-title">Selected: ${escapeHtml(optRes.title || "Engineering Option")}</div>
                <p class="rd-option-resolved-text">${escapeHtml(optRes.text || "")}</p>
              </div>
            `;
          } else if (optRes && optRes.status === "dismissed") {
            optionsHtml = `<div class="rd-option-dismissed-note">Proposed options dismissed.</div>`;
          } else if (opts.length > 0) {
            optionsHtml = `
              <div class="rd-options-container">
                <div class="rd-options-head-row">
                  <span style="font-size:11px;font-weight:800;letter-spacing:0.04em;color:var(--ink-secondary);">SELECT AN ENGINEERING OPTION TO LOCK INTO SPEC:</span>
                  <button type="button" class="rd-dismiss-opts-btn" data-rd-dismiss-msg="${escapeHtml(m.id)}" title="Dismiss all options on this turn">✕ Dismiss options</button>
                </div>
                ${opts.map((opt) => {
                  const editKey = `${m.id}:${opt.option_id}`;
                  const isEditing = state.rdEditingOptionId === editKey || state.rdEditingOptionId === opt.option_id;
                  const isAdopting = state.rdAdoptingOptionId === editKey;
                  const optBlock = opt.target_spec_block || "key_constraints";
                  const formHtml = isEditing
                    ? `
                      <form class="rd-edit-adopt-form" data-rd-save-edit="${escapeHtml(opt.option_id)}" data-rd-msg-id="${escapeHtml(m.id)}">
                        <div style="margin-bottom:8px;">
                          <label style="font-size:11px;font-weight:700;display:block;margin-bottom:3px;color:var(--ink);">Live Spec Note Text (Customize):</label>
                          <textarea name="proposal_text" rows="3" required style="width:100%;font-size:12px;padding:6px;border:1px solid var(--border-strong);border-radius:5px;box-sizing:border-box;">${escapeHtml(opt.proposal_text || opt.summary || "")}</textarea>
                        </div>
                        <div style="margin-bottom:8px;">
                          <label style="font-size:11px;font-weight:700;display:block;margin-bottom:3px;color:var(--ink);">Engineering Rationale / Why:</label>
                          <input type="text" name="proposal_reason" value="${escapeHtml(opt.proposal_reason || "")}" style="width:100%;font-size:12px;padding:5px 8px;border:1px solid var(--border-strong);border-radius:5px;box-sizing:border-box;" placeholder="Causal engineering rationale…">
                        </div>
                        <div style="margin-bottom:10px;">
                          <label style="font-size:11px;font-weight:700;display:block;margin-bottom:3px;color:var(--ink);">Target Live Spec Block:</label>
                          <select name="target_block" style="font-size:12px;padding:4px 8px;border:1px solid var(--border-strong);border-radius:5px;">
                            <option value="concept_mechanism" ${optBlock === "concept_mechanism" ? "selected" : ""}>1. Concept &amp; Mechanism</option>
                            <option value="how_it_differs" ${optBlock === "how_it_differs" ? "selected" : ""}>2. How It Differs / Not This</option>
                            <option value="key_constraints" ${optBlock === "key_constraints" ? "selected" : ""}>3. Key Constraints &amp; Guardrails</option>
                            <option value="rejected_paths" ${optBlock === "rejected_paths" ? "selected" : ""}>4. Rejected Paths &amp; Assumptions</option>
                          </select>
                        </div>
                        <div style="display:flex;justify-content:flex-end;gap:6px;">
                          <button type="button" class="btn btn-secondary btn-sm" data-rd-cancel-edit>Cancel</button>
                          <button type="submit" class="btn btn-primary btn-sm" ${isAdopting ? "disabled" : ""}>${isAdopting ? "Saving…" : "✓ Confirm & Add to Live Spec"}</button>
                        </div>
                      </form>
                    `
                    : `
                      <div class="rd-option-actions">
                        <button type="button" class="btn btn-ghost btn-sm" data-rd-start-edit="${escapeHtml(editKey)}" ${state.rdAdoptingOptionId ? "disabled" : ""}>✎ Edit &amp; Adopt</button>
                        <button type="button" class="btn btn-primary btn-sm rd-adopt-btn" data-rd-adopt-opt="${escapeHtml(opt.option_id)}" data-rd-msg-id="${escapeHtml(m.id)}" ${state.rdAdoptingOptionId ? "disabled" : ""}>${isAdopting ? "Adding…" : "⚡ Adopt to Live Spec"}</button>
                      </div>
                    `;

                  return `
                    <div class="rd-option-card" data-rd-option-id="${escapeHtml(opt.option_id)}">
                      <div class="rd-option-head">
                        <strong class="rd-option-title">${escapeHtml(opt.title)}</strong>
                        <span class="badge badge-proposed">${escapeHtml(specBlockLabel(optBlock))}</span>
                      </div>
                      <p class="rd-option-summary">${escapeHtml(opt.summary)}</p>
                      <div class="rd-option-grid">
                        <div class="rd-grid-row"><span class="rd-grid-label">Materials:</span><span class="rd-grid-val">${escapeHtml(opt.materials || "—")}</span></div>
                        <div class="rd-grid-row"><span class="rd-grid-label">Dimensions:</span><span class="rd-grid-val">${escapeHtml(opt.dimensions || "—")}</span></div>
                        <div class="rd-grid-row"><span class="rd-grid-label">DFM &amp; Tooling:</span><span class="rd-grid-val">${escapeHtml(opt.dfm_process || "—")}</span></div>
                        <div class="rd-grid-row"><span class="rd-grid-label">Unit Economics:</span><span class="rd-grid-val">${escapeHtml(opt.unit_cost_estimate || "—")}</span></div>
                        ${opt.market_wedge && opt.market_wedge !== "N/A" ? `<div class="rd-grid-row"><span class="rd-grid-label">Market Wedge:</span><span class="rd-grid-val">${escapeHtml(opt.market_wedge)}</span></div>` : ""}
                        ${opt.patent_avoidance && opt.patent_avoidance !== "N/A" ? `<div class="rd-grid-row"><span class="rd-grid-label">Avoidance:</span><span class="rd-grid-val">${escapeHtml(opt.patent_avoidance)}</span></div>` : ""}
                      </div>
                      ${formHtml}
                    </div>
                  `;
                }).join("")}
              </div>
            `;
          }

          rendered.push(`
            <div class="chat-msg ember">
              <span class="chat-msg-meta">Brain 3 · R&amp;D Co-Engineer</span>
              <div class="chat-bubble">
                ${webSearchBadge}
                ${lockHtml}
                <div style="line-height:1.52;">${escapeHtml(m.content)}</div>
                ${optionsHtml}
              </div>
            </div>
          `);
        }
      }

      if (state.rdChatSending) {
        rendered.push(`
          <div class="chat-msg inventor">
            <span class="chat-msg-meta">You · R&amp;D Studio</span>
            <div class="chat-bubble">${escapeHtml(state.rdPendingMessage)}</div>
          </div>
          <div class="chat-msg ember">
            <span class="chat-msg-meta">Brain 3 · R&amp;D Co-Engineer</span>
            <div class="chat-bubble" style="display:flex;align-items:center;gap:8px;color:var(--ink-secondary);">
              <span class="rec-dot runner-dot"></span>
              <span>Consulting DFM physics, web standards &amp; memory…</span>
            </div>
          </div>
        `);
      }

      threadEl.innerHTML = rendered.join("");
      if (state.rdChatSending || wasNearBottom || prevScrollTop === 0) {
        threadEl.scrollTop = threadEl.scrollHeight;
      } else {
        threadEl.scrollTop = prevScrollTop;
      }
    }

    // Send button status
    const sendBtn = $("rd-chat-send-btn");
    if (sendBtn) {
      sendBtn.disabled = state.rdChatSending;
      sendBtn.textContent = state.rdChatSending ? "Analyzing…" : "Ask Co-Engineer →";
    }
  }

  async function sendRDChatTurn(rawText) {
    const msg = (rawText || "").trim();
    if (!msg || state.rdChatSending || !state.activeInventionId) return;
    clearError();
    state.rdChatSending = true;
    state.rdPendingMessage = msg;
    const inputEl = $("rd-chat-input");
    if (inputEl) inputEl.value = "";
    renderRDDrawer();

    try {
      const res = await apiFetch(`/api/inventions/${encodeURIComponent(state.activeInventionId)}/rd/chat`, {
        method: "POST",
        body: JSON.stringify({
          message: msg,
          gap_context: state.rdActiveGapFocus,
          reasoning_effort: "medium",
        }),
      });
      state.rdMessages = res.rd_messages || [];
      state.usage = res.usage || state.usage;
      state.rdActiveGapFocus = null; // Clear active focus after successful turn
      await fetchRDTriage(state.activeInventionId);
    } catch (err) {
      showError(err.message);
      if (inputEl && !inputEl.value) inputEl.value = msg;
    } finally {
      state.rdChatSending = false;
      state.rdPendingMessage = "";
      renderRDDrawer();
    }
  }

  function specBlockLabel(blockKey) {
    const found = SPEC_BLOCK_META.find((b) => b.key === blockKey);
    return found ? found.title : blockKey || "3. Key Constraints & Guardrails";
  }

  async function adoptRDOption(optionId, msgId, customText = null, customReason = null, targetBlock = null) {
    if (!state.activeInventionId || !optionId || state.rdAdoptingOptionId) return;
    clearError();
    state.rdAdoptingOptionId = `${msgId || ""}:${optionId}`;
    renderRDDrawer();
    try {
      const payload = {
        option_id: optionId,
        message_id: msgId,
      };
      if (customText) payload.custom_text = customText;
      if (customReason) payload.custom_reason = customReason;
      if (targetBlock) payload.target_block = targetBlock;

      const res = await apiFetch(`/api/inventions/${encodeURIComponent(state.activeInventionId)}/rd/adopt`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      state.activeDetail = res.invention || state.activeDetail;
      if (Array.isArray(res.rd_messages)) {
        state.rdMessages = res.rd_messages;
      }
      if (res.rd_triage) {
        state.rdTriage = res.rd_triage;
      }
      state.rdEditingOptionId = null;

      const entry = res.spec_entry || {};
      const blockName = specBlockLabel(entry.block || targetBlock || "key_constraints");
      const verNum = entry.spec_version || (state.activeDetail && state.activeDetail.invention && state.activeDetail.invention.spec_version);
      state.rdToast = {
        message: `${blockName}${verNum ? ` · Spec v${verNum}` : ""}`,
        specEntryId: entry.id || null,
        block: entry.block || targetBlock || "key_constraints",
      };
      if (entry.id) {
        state.highlightedSpecEntryId = entry.id;
      }

      await refreshBootstrap();
      renderAll();
    } catch (err) {
      showError(err.message);
    } finally {
      state.rdAdoptingOptionId = null;
      renderRDDrawer();
    }
  }

  async function dismissRDMessageOptions(msgId) {
    if (!state.activeInventionId || !msgId) return;
    clearError();
    try {
      const res = await apiFetch(
        `/api/inventions/${encodeURIComponent(state.activeInventionId)}/rd/messages/${encodeURIComponent(msgId)}/dismiss-options`,
        { method: "POST" }
      );
      if (Array.isArray(res.rd_messages)) {
        state.rdMessages = res.rd_messages;
      }
      state.rdEditingOptionId = null;
      renderRDDrawer();
    } catch (err) {
      showError(err.message);
    }
  }

  function jumpToSpecEntry(specEntryId, blockKey) {
    if (!state.activeInventionId) return;
    closeRDDrawer();
    state.subview = "define";
    if (state.defineMode === "studio") {
      state.defineMode = "split";
    }
    state.specFilter = "all";
    state.highlightedSpecEntryId = specEntryId || null;
    navigateHash(`#/inventions/${state.activeInventionId}/define`);
    renderAll();

    if (specEntryId) {
      setTimeout(() => {
        const el = $(`spec-entry-card-${specEntryId}`);
        if (el) {
          el.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      }, 60);
    }
  }

  async function clearRDChat() {
    if (!state.activeInventionId) return;
    clearError();
    try {
      await apiFetch(`/api/inventions/${encodeURIComponent(state.activeInventionId)}/rd/messages`, {
        method: "DELETE",
      });
      state.rdMessages = [];
      state.rdInspectedGap = null;
      state.rdActiveGapFocus = null;
      state.rdToast = null;
      renderRDDrawer();
    } catch (err) {
      showError(err.message);
    }
  }

  function renderSettingsScreen() {
    const rt = state.runtime || {};
    const usage = state.usage || { events: [], total_usd: 0 };

    const ember = rt.ember || {};
    const ffmpeg = (rt.video && rt.video.ffmpeg) || {};
    const emb = rt.embeddings || {};
    const patent = rt.patent || {};
    const pUsage = patent.usage || {};
    const totalSearches = pUsage.total_searches != null ? pUsage.total_searches : 0;
    const rawMaxTotal =
      pUsage.max_total_searches !== undefined ? pUsage.max_total_searches : patent.max_searches_total;
    const hasTotalCap = rawMaxTotal != null && rawMaxTotal > 0;
    const totalLimit = Boolean(hasTotalCap && pUsage.total_limit_reached);
    const perInvCap =
      pUsage.max_per_invention !== undefined ? pUsage.max_per_invention : patent.max_searches_per_invention;
    const perInvText = perInvCap && perInvCap > 0 ? `max ${perInvCap}/invention` : "no per-invention cap";
    const patentDetail = patent.blocker
      ? patent.blocker
      : hasTotalCap
      ? `SERPAPI_API_KEY configured · ${totalSearches} of ${rawMaxTotal} app searches used (${Math.max(0, rawMaxTotal - totalSearches)} remaining · ${perInvText}).`
      : `SERPAPI_API_KEY configured · ${totalSearches} total searches run (no app-wide cap · ${perInvText}).`;
    const patentBadge = !patent.api_key_configured
      ? "Key Missing"
      : totalLimit
      ? "Limit Reached"
      : hasTotalCap
      ? `${totalSearches}/${rawMaxTotal} Used`
      : perInvCap && perInvCap > 0
      ? `Connected (${perInvCap}/Inv)`
      : "Connected";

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
        "Google Patents via SerpApi",
        patentDetail,
        Boolean(patent.api_key_configured && !totalLimit),
        patentBadge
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

  // --- Phase 7: Invention Handoff Brief & PDF Export ---

  function closeExportModal() {
    if (state.exportSaveTimer) {
      clearTimeout(state.exportSaveTimer);
      state.exportSaveTimer = null;
    }
    state.exportModalOpen = false;
    state.exportMode = "edit";
    state.exportDraftingKey = null;
    const backdrop = $("export-modal-backdrop");
    if (backdrop) backdrop.classList.add("hidden");
  }

  async function openExportModal(presetOverride) {
    if (!state.activeInventionId) return;
    clearError();
    state.exportModalOpen = true;
    state.exportMode = "edit";
    state.exportDraftingKey = null;
    const preset = presetOverride || state.exportPreset || "patent_attorney";
    state.exportPreset = preset;
    state.exportSaveStatus = "Loading brief…";

    const backdrop = $("export-modal-backdrop");
    if (backdrop) backdrop.classList.remove("hidden");

    try {
      const res = await apiFetch(
        `/api/inventions/${encodeURIComponent(state.activeInventionId)}/export/brief?preset=${encodeURIComponent(preset)}`
      );
      applyLoadedExportBrief(res.brief);
      state.exportSaveStatus = res.brief && res.brief.saved_updated_at ? "Saved" : "Ready";
    } catch (err) {
      showError(err.message);
      state.exportSaveStatus = "Load failed";
    }
    renderExportModal();
  }

  function applyLoadedExportBrief(brief) {
    if (!brief) return;
    state.exportBrief = brief;
    state.exportPreset = brief.preset || "patent_attorney";
    state.exportSections = { ...(brief.sections || {}) };
    state.exportAnswers = { ...(brief.answers || {}) };
  }

  async function saveExportAnswersNow() {
    if (!state.activeInventionId || !state.exportBrief) return;
    if (state.exportSaveTimer) {
      clearTimeout(state.exportSaveTimer);
      state.exportSaveTimer = null;
    }
    state.exportSaveStatus = "Saving…";
    const ind = $("export-save-indicator");
    if (ind) ind.textContent = "Saving…";
    try {
      const res = await apiFetch(
        `/api/inventions/${encodeURIComponent(state.activeInventionId)}/export/answers`,
        {
          method: "PUT",
          body: JSON.stringify({
            preset: state.exportPreset,
            sections: state.exportSections,
            answers: state.exportAnswers,
          }),
        }
      );
      if (res && res.brief) {
        state.exportBrief = res.brief;
      }
      state.exportSaveStatus = "Saved";
      if (ind) ind.textContent = "Saved";
    } catch (err) {
      state.exportSaveStatus = "Save failed";
      if (ind) ind.textContent = "Save failed";
      showError(err.message);
    }
  }

  function scheduleSaveExportAnswers() {
    state.exportSaveStatus = "Unsaved edits…";
    const ind = $("export-save-indicator");
    if (ind) ind.textContent = "Saving…";
    if (state.exportSaveTimer) clearTimeout(state.exportSaveTimer);
    state.exportSaveTimer = setTimeout(() => {
      saveExportAnswersNow();
    }, 450);
  }

  async function switchExportPreset(nextPreset) {
    if (!nextPreset || nextPreset === state.exportPreset) return;
    if (state.exportSaveTimer) {
      await saveExportAnswersNow();
    }
    await openExportModal(nextPreset);
  }

  async function draftExportAnswers(questionKeys) {
    if (!state.activeInventionId || state.exportDraftingKey) return;
    clearError();
    const isAll = !Array.isArray(questionKeys) || questionKeys.length === 0;
    state.exportDraftingKey = isAll ? "__all__" : questionKeys[0];
    state.exportSaveStatus = "Drafting with Muse Ember…";
    renderExportModal();

    try {
      const res = await apiFetch(
        `/api/inventions/${encodeURIComponent(state.activeInventionId)}/export/draft`,
        {
          method: "POST",
          body: JSON.stringify({
            preset: state.exportPreset,
            question_keys: isAll ? [] : questionKeys,
            existing_answers: state.exportAnswers,
            sections: state.exportSections,
            reasoning_effort: "low",
          }),
        }
      );
      if (res && res.brief) {
        applyLoadedExportBrief(res.brief);
      }
      if (res && res.usage) {
        state.usage = res.usage;
        renderSpendAndRail();
      }
      state.exportSaveStatus = "Ember draft saved (editable)";
    } catch (err) {
      showError(err.message);
      state.exportSaveStatus = "Draft failed";
    } finally {
      state.exportDraftingKey = null;
      renderExportModal();
    }
  }

  function renderSketchViewToDataUrl(viewKey, strokes, invTitle, mimeType = "image/png") {
    const off = document.createElement("canvas");
    off.width = 960;
    off.height = 540;
    const ctx = off.getContext("2d");
    const W = off.width;
    const H = off.height;

    ctx.fillStyle = "#fdfcf8";
    ctx.fillRect(0, 0, W, H);

    ctx.strokeStyle = "#f0ede3";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let x = 32; x < W; x += 32) {
      ctx.moveTo(x, 0);
      ctx.lineTo(x, H);
    }
    for (let y = 32; y < H; y += 32) {
      ctx.moveTo(0, y);
      ctx.lineTo(W, y);
    }
    ctx.stroke();

    const viewMeta = SHEET_VIEWS.find((v) => v.key === viewKey) || { banner: viewKey.toUpperCase() };
    ctx.fillStyle = "rgba(245, 243, 236, 0.92)";
    ctx.fillRect(14, 12, Math.min(W - 28, 520), 28);
    ctx.strokeStyle = "#dedbd0";
    ctx.lineWidth = 1;
    ctx.strokeRect(14, 12, Math.min(W - 28, 520), 28);
    ctx.fillStyle = "#49534e";
    ctx.font = "700 12px Inter, ui-sans-serif, system-ui, sans-serif";
    ctx.fillText(`${viewMeta.banner}  ·  ${String(invTitle || "Invention").slice(0, 48)}`, 24, 30);

    for (const s of strokes || []) {
      drawSingleStroke(ctx, s);
    }
    return mimeType === "image/jpeg" ? off.toDataURL("image/jpeg", 0.92) : off.toDataURL("image/png");
  }

  function formatBriefDate(isoStr) {
    if (!isoStr) return new Date().toLocaleDateString();
    try {
      return new Date(isoStr).toLocaleDateString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
    } catch (_) {
      return String(isoStr).slice(0, 10);
    }
  }

  function buildHandoffSheetHtml(brief) {
    if (!brief) return "";
    const inv = brief.invention || {};
    const meta = brief.preset_meta || {};
    const sec = state.exportSections || brief.sections || {};
    const data = brief.data || {};
    const conf = data.confirmed_spec || {};
    const rejected = data.rejected_paths || [];
    const sketches = data.sketches || {};
    const patents = data.patents || [];
    const products = data.products || [];
    const reports = data.verdict_reports || {};
    const assessment = data.latest_assessment || null;
    const rd = data.rd_highlights || {};
    const questions = brief.questions || [];
    const answers = state.exportAnswers || brief.answers || {};

    const chunks = [];
    chunks.push(`<div class="brief-doc">`);
    chunks.push(`
      <header class="brief-header">
        <div>
          <div class="brief-eyebrow">INVENTION HANDOFF BRIEF · ${escapeHtml(meta.label || "Brief")}</div>
          <h1 class="brief-title">${escapeHtml(inv.name || "Untitled Invention")}</h1>
          <p class="brief-starter">${escapeHtml(inv.starter_sentence || "")}</p>
        </div>
        <div class="brief-meta-col">
          <div><strong>Spec Version:</strong> v${escapeHtml(inv.spec_version || 1)}</div>
          <div><strong>Audience:</strong> ${escapeHtml(meta.short_label || "")}</div>
          <div><strong>Exported:</strong> ${escapeHtml(formatBriefDate(brief.generated_at))}</div>
        </div>
      </header>
    `);

    // 1. Visual Diagrams
    const nonEmptyViews = sketches.non_empty_views || [];
    if (sec.sketches && nonEmptyViews.length > 0) {
      const viewCards = nonEmptyViews
        .map((vkey) => {
          const strokes = (sketches.views && sketches.views[vkey]) || [];
          const dataUrl = renderSketchViewToDataUrl(vkey, strokes, inv.name);
          const vMeta = SHEET_VIEWS.find((v) => v.key === vkey);
          return `
            <div class="brief-sketch-card">
              <div class="brief-sketch-label">${escapeHtml(vMeta ? vMeta.label : vkey)}</div>
              <img class="brief-sketch-img" src="${dataUrl}" alt="${escapeHtml(vkey)} sketch">
            </div>
          `;
        })
        .join("");
      chunks.push(`
        <section class="brief-section">
          <h3 class="brief-section-title">Visual Diagrams</h3>
          <div class="brief-sketch-grid">${viewCards}</div>
        </section>
      `);
    }

    // 2. Confirmed Spec
    if (sec.confirmed_spec) {
      const blocks = [
        { key: "concept_mechanism", title: "Concept & Mechanism" },
        { key: "how_it_differs", title: "How It Differs / Not This" },
        { key: "key_constraints", title: "Key Constraints & Guardrails" },
      ];
      const blockHtml = blocks
        .map((b) => {
          const items = conf[b.key] || [];
          if (items.length === 0) return "";
          const lis = items
            .map((item) => {
              const reason = item.reason ? ` <span class="brief-reason">— ${escapeHtml(item.reason)}</span>` : "";
              return `<li>${escapeHtml(item.text)}${reason}</li>`;
            })
            .join("");
          return `
            <div class="brief-spec-block">
              <h4>${escapeHtml(b.title)}</h4>
              <ul class="brief-list">${lis}</ul>
            </div>
          `;
        })
        .filter(Boolean)
        .join("");
      if (blockHtml) {
        chunks.push(`
          <section class="brief-section">
            <h3 class="brief-section-title">Confirmed Invention Specification</h3>
            ${blockHtml}
          </section>
        `);
      }
    }

    // 3. Rejected Paths
    if (sec.rejected_paths && rejected.length > 0) {
      const lis = rejected
        .map((item) => {
          const reason = item.reason ? ` <span class="brief-reason">(Why ruled out: ${escapeHtml(item.reason)})</span>` : "";
          return `<li>${escapeHtml(item.text)}${reason}</li>`;
        })
        .join("");
      chunks.push(`
        <section class="brief-section">
          <h3 class="brief-section-title">Ruled-Out Paths &amp; Alternative Boundaries</h3>
          <ul class="brief-list">${lis}</ul>
        </section>
      `);
    }

    // 4. Prior Art Patents
    if (sec.patents && patents.length > 0) {
      const patentCards = patents
        .map((p) => {
          const ev = p.evidence || {};
          const pub = p.external_id_or_url || "";
          const url = ev.patent_url || (pub ? `https://patents.google.com/patent/${encodeURIComponent(pub)}/en` : "");
          const closeness = ev.closeness ? String(ev.closeness).toUpperCase() : "CHECKED";
          return `
            <div class="brief-card">
              <div class="brief-card-head">
                <span class="brief-card-title">${escapeHtml(pub)} · ${escapeHtml(p.title || "")}</span>
                <span class="brief-card-tag">${escapeHtml(closeness)}</span>
              </div>
              ${p.shared_function ? `<div><strong>Overlap:</strong> ${escapeHtml(p.shared_function)}</div>` : ""}
              ${p.how_invention_differs ? `<div><strong>Mechanical Fork / Difference:</strong> ${escapeHtml(p.how_invention_differs)}</div>` : ""}
              ${url ? `<a class="brief-link" href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(url)}</a>` : ""}
            </div>
          `;
        })
        .join("");
      chunks.push(`
        <section class="brief-section">
          <h3 class="brief-section-title">Prior Art Patents (Google Patents)</h3>
          ${patentCards}
        </section>
      `);
    }

    // 5. Engineering, Materials & DFM Notes
    const easeRep = reports.ease_and_troubles;
    const easePayload = easeRep && easeRep.status === "succeeded" ? easeRep.payload || {} : null;
    const adoptedOpts = rd.adopted_options || [];
    if (sec.engineering && (easePayload || adoptedOpts.length > 0)) {
      const engParts = [];
      if (adoptedOpts.length > 0) {
        engParts.push(
          adoptedOpts
            .map((opt) => {
              const bits = [
                opt.materials && opt.materials !== "N/A" ? `<strong>Materials:</strong> ${escapeHtml(opt.materials)}` : "",
                opt.dimensions && opt.dimensions !== "N/A" ? `<strong>Dimensions:</strong> ${escapeHtml(opt.dimensions)}` : "",
                opt.dfm_process && opt.dfm_process !== "N/A" ? `<strong>DFM / Process:</strong> ${escapeHtml(opt.dfm_process)}` : "",
                opt.unit_cost_estimate && opt.unit_cost_estimate !== "N/A" ? `<strong>Cost Est.:</strong> ${escapeHtml(opt.unit_cost_estimate)}` : "",
                opt.patent_avoidance && opt.patent_avoidance !== "N/A" ? `<strong>Patent Avoidance:</strong> ${escapeHtml(opt.patent_avoidance)}` : "",
              ].filter(Boolean);
              return `
                <div class="brief-card">
                  <div class="brief-card-head">
                    <span class="brief-card-title">${escapeHtml(opt.title)}</span>
                    <span class="brief-card-tag">Adopted R&amp;D Spec</span>
                  </div>
                  ${opt.summary ? `<div style="margin-bottom:4px">${escapeHtml(opt.summary)}</div>` : ""}
                  ${bits.length ? `<div>${bits.join(" · ")}</div>` : ""}
                </div>
              `;
            })
            .join("")
        );
      }
      if (easePayload) {
        const diff = easePayload.difficulty_level ? `Build Difficulty: ${easePayload.difficulty_level}` : "";
        const prose = easePayload.build_and_manufacturing || easeRep.summary_text || "";
        const troubles = Array.isArray(easePayload.likely_troubles) ? easePayload.likely_troubles : [];
        const troubleList = troubles
          .slice(0, 5)
          .map((t) => `<li><strong>${escapeHtml(t.title || "Trap")}:</strong> ${escapeHtml(t.detail || "")}</li>`)
          .join("");
        engParts.push(`
          <div class="brief-card">
            <div class="brief-card-head">
              <span class="brief-card-title">Manufacturing &amp; Build Considerations</span>
              ${diff ? `<span class="brief-card-tag">${escapeHtml(diff)}</span>` : ""}
            </div>
            ${prose ? `<div style="margin-bottom:6px">${escapeHtml(prose)}</div>` : ""}
            ${troubleList ? `<ul class="brief-list">${troubleList}</ul>` : ""}
          </div>
        `);
      }
      chunks.push(`
        <section class="brief-section">
          <h3 class="brief-section-title">Engineering, Materials &amp; DFM Notes</h3>
          ${engParts.join("")}
        </section>
      `);
    }

    // 6. Verified Competitor Products
    if (sec.competitors && products.length > 0) {
      const prodHtml = products
        .map((c) => {
          const ev = c.evidence || {};
          const price = ev.price_signal && ev.price_signal !== "unknown" ? ev.price_signal : "";
          return `
            <div class="brief-card">
              <div class="brief-card-head">
                <span class="brief-card-title">${escapeHtml(c.title || c.external_id_or_url)}</span>
                ${price ? `<span class="brief-card-tag">${escapeHtml(price)}</span>` : ""}
              </div>
              ${c.shared_function ? `<div><strong>Overlap:</strong> ${escapeHtml(c.shared_function)}</div>` : ""}
              ${c.how_invention_differs ? `<div><strong>Differentiation:</strong> ${escapeHtml(c.how_invention_differs)}</div>` : ""}
              <a class="brief-link" href="${escapeHtml(c.external_id_or_url)}" target="_blank" rel="noopener">${escapeHtml(c.external_id_or_url)}</a>
            </div>
          `;
        })
        .join("");
      chunks.push(`
        <section class="brief-section">
          <h3 class="brief-section-title">Verified Market &amp; Competitor References</h3>
          ${prodHtml}
        </section>
      `);
    }

    // 7. Internal Viability Score & Risk Critique
    if (sec.viability_score && assessment) {
      const pScore = assessment.potential_score == null ? "—" : Number(assessment.potential_score).toFixed(1);
      const confPct = `${Math.round(Number(assessment.confidence || 0) * 100)}%${assessment.is_preliminary ? " (Preliminary)" : ""}`;
      const rows = (assessment.criteria_list || [])
        .map((c) => {
          const sc = c.score == null ? "Unscored" : `${Number(c.score).toFixed(1)} / 10`;
          return `
            <tr>
              <td><strong>${escapeHtml(c.label)}</strong> (${c.weight}%)</td>
              <td>${escapeHtml(sc)}</td>
              <td>${escapeHtml(c.rationale || "—")}</td>
            </tr>
          `;
        })
        .join("");
      chunks.push(`
        <section class="brief-section">
          <h3 class="brief-section-title">Internal Viability Assessment</h3>
          <div class="brief-score-row">
            <div class="brief-kpi"><span class="brief-kpi-label">Potential Score</span><span class="brief-kpi-val">${escapeHtml(pScore)} / 100</span></div>
            <div class="brief-kpi"><span class="brief-kpi-label">Evidence Confidence</span><span class="brief-kpi-val">${escapeHtml(confPct)}</span></div>
            <div class="brief-kpi"><span class="brief-kpi-label">Verdict</span><span class="brief-kpi-val">${escapeHtml(assessment.verdict_label || "Evaluated")}</span></div>
          </div>
          ${assessment.strongest_attribute ? `<p><strong>Strongest Advantage:</strong> ${escapeHtml(assessment.strongest_attribute)}</p>` : ""}
          ${assessment.biggest_risk ? `<p><strong>Biggest Risk:</strong> ${escapeHtml(assessment.biggest_risk)}</p>` : ""}
          ${assessment.critical_unknown ? `<p><strong>Critical Unknown:</strong> ${escapeHtml(assessment.critical_unknown)}</p>` : ""}
          <table class="brief-criteria-table">
            <thead><tr><th>Criterion</th><th>Score</th><th>Rationale</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </section>
      `);
    }

    // 8. Optional Handoff Q&A (only answered items render)
    if (sec.qa) {
      const qaItems = questions
        .map((q) => {
          const ans = String(answers[q.key] || "").trim();
          if (!ans) return "";
          return `
            <div class="brief-qa-item">
              <div class="brief-qa-q">${escapeHtml(q.label)}</div>
              <div class="brief-qa-a">${escapeHtml(ans)}</div>
            </div>
          `;
        })
        .filter(Boolean)
        .join("");
      if (qaItems) {
        chunks.push(`
          <section class="brief-section">
            <h3 class="brief-section-title">Inventor Handoff Notes &amp; Q&amp;A</h3>
            ${qaItems}
          </section>
        `);
      }
    }

    chunks.push(`
      <footer class="brief-footer-note">
        <span>Generated by InventIt · Confirmed-spec source of truth</span>
        <span>${escapeHtml(inv.name || "")} · Spec v${escapeHtml(inv.spec_version || 1)}</span>
      </footer>
    `);
    chunks.push(`</div>`);
    return chunks.join("");
  }

  function renderExportModal() {
    if (!state.exportModalOpen) return;
    const brief = state.exportBrief;
    const configView = $("export-config-view");
    const previewView = $("export-preview-view");
    const backBtn = $("export-back-edit-btn");
    const printBtn = $("export-print-btn");
    const downloadHeadBtn = $("export-download-head-btn");
    const previewBtn = $("export-preview-btn");
    const downloadFootBtn = $("export-download-btn");
    const modalSub = $("export-modal-sub");
    const footStatus = $("export-foot-status");

    const isPreview = state.exportMode === "preview";
    if (configView) configView.classList.toggle("hidden", isPreview);
    if (previewView) previewView.classList.toggle("hidden", !isPreview);
    if (backBtn) backBtn.classList.toggle("hidden", !isPreview);
    if (printBtn) printBtn.classList.toggle("hidden", !isPreview);
    if (downloadHeadBtn) downloadHeadBtn.classList.toggle("hidden", !isPreview);
    if (previewBtn) previewBtn.classList.toggle("hidden", isPreview);
    if (downloadFootBtn) downloadFootBtn.disabled = !brief;

    if (!brief) return;

    const inv = brief.invention || {};
    if (modalSub) {
      modalSub.textContent = `${inv.name || "Invention"} · Confirmed Spec v${inv.spec_version || 1} · Strictly isolated`;
    }

    const pendingBanner = $("export-pending-banner");
    if (pendingBanner) {
      const cnt = Number(brief.pending_proposal_count || 0);
      if (cnt > 0) {
        pendingBanner.classList.remove("hidden");
        pendingBanner.innerHTML = `<strong>Note:</strong> You have <strong>${cnt} unaccepted proposed spec item${cnt === 1 ? "" : "s"}</strong> in <em>Define &amp; Show</em>. Pending proposals are excluded from exports so unverified drafts are never sent out.`;
      } else {
        pendingBanner.classList.add("hidden");
      }
    }

    const ind = $("export-save-indicator");
    if (ind) ind.textContent = state.exportSaveStatus || "Ready";

    const emberOk = Boolean(state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured);
    const prefillBtn = $("export-prefill-ember-btn");
    if (prefillBtn) {
      prefillBtn.disabled = Boolean(state.exportDraftingKey) || !emberOk;
      prefillBtn.textContent =
        state.exportDraftingKey === "__all__"
          ? "Drafting with Ember…"
          : emberOk
          ? "✨ Pre-fill Suggestions with Ember"
          : "✨ Pre-fill (MODEL_API_KEY missing)";
    }

    // Presets
    const presetGrid = $("export-preset-grid");
    if (presetGrid) {
      presetGrid.innerHTML = (brief.available_presets || [])
        .map((p) => {
          const active = p.key === state.exportPreset ? " active" : "";
          return `
            <button type="button" class="export-preset-card${active}" data-export-preset="${escapeHtml(p.key)}">
              <span class="export-preset-title">${escapeHtml(p.label)}</span>
              <span class="export-preset-aud">${escapeHtml(p.audience)}</span>
              <span class="export-preset-desc">${escapeHtml(p.summary)}</span>
            </button>
          `;
        })
        .join("");
    }

    // Section toggles
    const togglesGrid = $("export-toggles-grid");
    if (togglesGrid) {
      togglesGrid.innerHTML = (brief.section_definitions || [])
        .map((s) => {
          const checked = state.exportSections[s.key] ? " checked" : "";
          return `
            <label class="export-toggle-item">
              <input type="checkbox" data-export-section="${escapeHtml(s.key)}"${checked}>
              <span>
                <span class="export-toggle-title">${escapeHtml(s.label)}</span>
                <span class="export-toggle-desc">${escapeHtml(s.description)}</span>
              </span>
            </label>
          `;
        })
        .join("");
    }

    // Optional Q&A
    const qaList = $("export-qa-list");
    if (qaList) {
      qaList.innerHTML = (brief.questions || [])
        .map((q) => {
          const val = state.exportAnswers[q.key] || "";
          const draftingThis = state.exportDraftingKey === q.key || state.exportDraftingKey === "__all__";
          const draftBtn = q.ember_draftable
            ? `<button type="button" class="export-draft-btn" data-export-draft="${escapeHtml(q.key)}" ${
                state.exportDraftingKey || !emberOk ? "disabled" : ""
              }>${draftingThis ? "Drafting…" : "✨ Draft with Ember"}</button>`
            : "";
          return `
            <div class="export-qa-card">
              <div class="export-qa-head">
                <label class="export-qa-label" for="export-qa-${escapeHtml(q.key)}">${escapeHtml(q.label)}</label>
                ${draftBtn}
              </div>
              <div class="export-qa-hint">${escapeHtml(q.hint || "")}</div>
              <textarea
                id="export-qa-${escapeHtml(q.key)}"
                class="export-qa-textarea"
                data-export-answer="${escapeHtml(q.key)}"
                rows="${Number(q.rows) || 2}"
                maxlength="4000"
                placeholder="${escapeHtml(q.placeholder || "")}"
              >${escapeHtml(val)}</textarea>
            </div>
          `;
        })
        .join("");
    }

    if (isPreview) {
      const sheetHtml = buildHandoffSheetHtml(brief);
      const stage = $("export-preview-stage");
      const printTarget = $("handoff-print-sheet");
      if (stage) stage.innerHTML = sheetHtml;
      if (printTarget) printTarget.innerHTML = sheetHtml;
      if (footStatus) {
        footStatus.textContent = "Preview ready — click Download PDF to save to your device.";
      }
    } else if (footStatus) {
      footStatus.textContent = "Assembled from confirmed SQLite data ($0 LLM cost unless using Ember draft)";
    }
  }

  async function downloadPdfExport() {
    if (!state.activeInventionId || !state.exportBrief) return;
    clearError();
    if (state.exportSaveTimer) {
      clearTimeout(state.exportSaveTimer);
      state.exportSaveTimer = null;
    }

    const downloadBtn = $("export-download-btn");
    const downloadHeadBtn = $("export-download-head-btn");
    const footStatus = $("export-foot-status");
    if (downloadBtn) {
      downloadBtn.disabled = true;
      downloadBtn.textContent = "Generating PDF…";
    }
    if (downloadHeadBtn) {
      downloadHeadBtn.disabled = true;
      downloadHeadBtn.textContent = "Generating PDF…";
    }
    if (footStatus) footStatus.textContent = "Building PDF file…";

    try {
      const brief = state.exportBrief;
      const inv = brief.invention || {};
      const sketches = (brief.data && brief.data.sketches) || {};
      const nonEmptyViews = sketches.non_empty_views || [];
      const sketchImages = {};
      if (state.exportSections && state.exportSections.sketches) {
        for (const vkey of nonEmptyViews) {
          const strokes = (sketches.views && sketches.views[vkey]) || [];
          if (strokes.length > 0) {
            sketchImages[vkey] = renderSketchViewToDataUrl(vkey, strokes, inv.name, "image/jpeg");
          }
        }
      }

      const resp = await fetch(
        `/api/inventions/${encodeURIComponent(state.activeInventionId)}/export/pdf`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            preset: state.exportPreset,
            sections: state.exportSections,
            answers: state.exportAnswers,
            sketch_images: sketchImages,
          }),
        }
      );

      if (!resp.ok) {
        let errDetail = `PDF export failed (${resp.status})`;
        try {
          const errJson = await resp.json();
          if (errJson && (errJson.detail || errJson.error)) errDetail = errJson.detail || errJson.error;
        } catch (_) {}
        throw new Error(errDetail);
      }

      const blob = await resp.blob();
      const disp = resp.headers.get("Content-Disposition") || "";
      const match = disp.match(/filename="?([^"]+)"?/i);
      const filename = (match && match[1]) || "invention_handoff_brief.pdf";

      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);

      state.exportSaveStatus = "Saved";
      const ind = $("export-save-indicator");
      if (ind) ind.textContent = "Saved";
      if (footStatus) footStatus.textContent = `Downloaded ${filename}`;
    } catch (err) {
      showError(err.message);
      if (footStatus) footStatus.textContent = "PDF download failed";
    } finally {
      if (downloadBtn) {
        downloadBtn.disabled = false;
        downloadBtn.textContent = "⬇ Download PDF";
      }
      if (downloadHeadBtn) {
        downloadHeadBtn.disabled = false;
        downloadHeadBtn.textContent = "⬇ Download PDF";
      }
    }
  }

  function triggerPrintExport() {
    if (!state.exportBrief) return;
    const sheetHtml = buildHandoffSheetHtml(state.exportBrief);
    const printTarget = $("handoff-print-sheet");
    if (printTarget) printTarget.innerHTML = sheetHtml;
    window.print();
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
    stopActiveRecordingCleanup(true);
    const detail = await apiFetch("/api/inventions", {
      method: "POST",
      body: JSON.stringify({ name, starter_sentence: starterSentence }),
    });
    await refreshBootstrap();
    state.activeInventionId = detail.invention.id;
    state.activeDetail = detail;
    loadStudioForDetail(detail);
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

      const clearTopicBtn = e.target.closest("#chat-topic-clear-btn");
      if (clearTopicBtn) {
        state.activeDiscussTopic = null;
        renderChatPanel(
          state.activeDetail,
          Boolean(state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured)
        );
        return;
      }

      const discussEl = e.target.closest("[data-discuss-topic], [data-discuss-kind]");
      if (discussEl && state.activeInventionId) {
        const prompt = discussEl.getAttribute("data-discuss-prompt") || discussEl.getAttribute("data-discuss-topic") || "";
        const kind = discussEl.getAttribute("data-discuss-kind") || "verdict_overall";
        const key = discussEl.getAttribute("data-discuss-key") || "";
        const label = discussEl.getAttribute("data-discuss-label") || prompt.replace(/^Regarding\s+/i, "").replace(/[:\s]+$/, "");

        state.activeDiscussTopic = {
          kind,
          key,
          label,
          prompt,
        };

        navigateHash(`#/inventions/${state.activeInventionId}/define`);
        setTimeout(() => {
          const input = $("chat-input");
          if (input) {
            if (!input.value.startsWith(prompt)) input.value = prompt + input.value;
            input.focus();
          }
          renderChatPanel(
            state.activeDetail,
            Boolean(state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured)
          );
        }, 40);
        return;
      }

      // Workspace focus mode toggle in Define & Show
      const modeBtn = e.target.closest("[data-define-mode]");
      if (modeBtn) {
        state.defineMode = modeBtn.getAttribute("data-define-mode") || "split";
        renderDefineMode(state.activeDetail);
        return;
      }

      if (e.target.closest("#studio-quick-expand-btn")) {
        state.defineMode = "studio";
        renderDefineMode(state.activeDetail);
        return;
      }

      if (e.target.closest("#studio-quick-rec-btn")) {
        state.defineMode = "studio";
        renderDefineMode(state.activeDetail);
        setTimeout(() => {
          const recBtn = $("studio-record-btn");
          if (recBtn && !recBtn.disabled) recBtn.click();
        }, 60);
        return;
      }

      // Spec block category filter tabs
      const specFilterBtn = e.target.closest("[data-spec-filter]");
      if (specFilterBtn) {
        state.specFilter = specFilterBtn.getAttribute("data-spec-filter") || "all";
        renderSpecPanel(state.activeDetail);
        return;
      }

      // Score criteria filter tabs
      const critFilterBtn = e.target.closest("[data-criteria-filter]");
      if (critFilterBtn) {
        state.criteriaFilter = critFilterBtn.getAttribute("data-criteria-filter") || "all";
        const rt = state.runtime || {};
        renderScoreView(state.activeDetail, Boolean(rt.ember && rt.ember.api_key_configured));
        return;
      }

      // Evidence section filter tabs
      const evSecBtn = e.target.closest("[data-evidence-section]");
      if (evSecBtn) {
        state.evidenceSection = evSecBtn.getAttribute("data-evidence-section") || "all";
        const rt = state.runtime || {};
        renderEvidenceView(
          state.activeDetail,
          Boolean(rt.ember && rt.ember.api_key_configured),
          Boolean(rt.patent && rt.patent.api_key_configured)
        );
        return;
      }

      // Bridges from Score view into Evidence Deep Dive
      const gotoEvBtn = e.target.closest("[data-goto-evidence]");
      if (gotoEvBtn && state.activeInventionId) {
        const sec = gotoEvBtn.getAttribute("data-goto-evidence") || "all";
        state.subview = "evidence";
        state.evidenceSection = sec;
        navigateHash(`#/inventions/${state.activeInventionId}/evidence`);
        return;
      }

      // Back to Score view from Evidence
      if (e.target.closest("#goto-score-btn") && state.activeInventionId) {
        state.subview = "score";
        navigateHash(`#/inventions/${state.activeInventionId}/score`);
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

    const gotoVerdictBtn = $("goto-verdict-btn");
    if (gotoVerdictBtn) {
      gotoVerdictBtn.addEventListener("click", () => {
        if (state.activeInventionId) {
          state.subview = "score";
          navigateHash(`#/inventions/${state.activeInventionId}/score`);
        }
      });
    }

    const headerScoreBtn = $("inv-header-score");
    if (headerScoreBtn) {
      headerScoreBtn.addEventListener("click", () => {
        if (state.activeInventionId) {
          state.subview = "score";
          navigateHash(`#/inventions/${state.activeInventionId}/score`);
        }
      });
    }

    $("toggle-studio-body-btn").addEventListener("click", () => {
      state.studioCollapsed = !state.studioCollapsed;
      renderInventionScreen();
    });

    // Sketch Studio toolbar, view tabs, canvas pointer events, and recording/upload controls
    $("walkthrough-studio").addEventListener("click", (e) => {
      const viewBtn = e.target.closest("[data-sheet-view]");
      if (viewBtn) {
        const nextView = viewBtn.getAttribute("data-sheet-view");
        if (nextView && studio.views[nextView]) {
          studio.activeView = nextView;
          studio.draftStroke = null;
          studio.activeCallout = null;
          if (state.activeDetail) {
            const rt = state.runtime || {};
            renderStudioControls(
              state.activeDetail,
              Boolean(rt.ember && rt.ember.api_key_configured),
              Boolean(rt.video && rt.video.ffmpeg && rt.video.ffmpeg.available)
            );
          }
          renderSketchCanvas();
        }
        return;
      }

      const partBtn = e.target.closest("[data-switch-part]");
      if (partBtn) {
        const nextPart = Number(partBtn.getAttribute("data-switch-part")) || 1;
        studio.previewPartIndex = nextPart;
        if (state.activeDetail) {
          const rt = state.runtime || {};
          renderStudioControls(
            state.activeDetail,
            Boolean(rt.ember && rt.ember.api_key_configured),
            Boolean(rt.video && rt.video.ffmpeg && rt.video.ffmpeg.available)
          );
        }
        return;
      }

      if (studio.recording || studio.preparing || state.videoWatching) return;

      const toolBtn = e.target.closest("[data-draw-tool]");
      if (toolBtn) {
        studio.tool = toolBtn.getAttribute("data-draw-tool") || "pen";
        renderInventionScreen();
        return;
      }

      const colorBtn = e.target.closest("[data-draw-color]");
      if (colorBtn) {
        studio.color = colorBtn.getAttribute("data-draw-color") || "#151a18";
        if (studio.tool === "eraser") studio.tool = "pen";
        renderInventionScreen();
        return;
      }

      const widthBtn = e.target.closest("[data-draw-width]");
      if (widthBtn) {
        studio.width = Number(widthBtn.getAttribute("data-draw-width")) || 4.5;
        renderInventionScreen();
      }
    });

    $("studio-undo-btn").addEventListener("click", () => {
      performUndo(studio.activeView);
    });

    const redoBtn = $("studio-redo-btn");
    if (redoBtn) {
      redoBtn.addEventListener("click", () => {
        performRedo(studio.activeView);
      });
    }

    $("studio-clear-view-btn").addEventListener("click", () => {
      if (studio.recording || studio.preparing) return;
      const currentList = studio.views[studio.activeView] || [];
      if (currentList.length > 0) {
        pushUndoSnapshot(studio.activeView, JSON.stringify(currentList));
        studio.views[studio.activeView] = [];
        scheduleSketchSave(false);
        renderInventionScreen();
      }
    });

    $("studio-record-btn").addEventListener("click", async () => {
      await startExplanationRecording();
    });

    $("studio-stop-btn").addEventListener("click", () => {
      if (studio.mediaRecorder && studio.mediaRecorder.state !== "inactive") {
        studio.recCancelled = false;
        studio.mediaRecorder.stop();
      }
    });

    $("studio-cancel-rec-btn").addEventListener("click", () => {
      stopActiveRecordingCleanup(true);
      renderInventionScreen();
    });

    $("studio-upload-input").addEventListener("change", async (e) => {
      const file = e.target.files && e.target.files[0];
      e.target.value = "";
      if (!file) return;
      await prepareVideoBlob(file, file.name || "uploaded_video.mp4", "upload");
    });

    $("studio-send-ember-btn").addEventListener("click", async () => {
      await sendPreparedVideoToEmber();
    });

    $("studio-rerecord-btn").addEventListener("click", () => {
      if (studio.preparedAsset) {
        studio.dismissedAssetId = studio.preparedAsset.id;
        studio.preparedAsset = null;
      }
      renderInventionScreen();
    });

    const sketchCanvas = $("sketch-canvas");
    if (sketchCanvas) {
      const getCanvasPoint = (ev) => {
        const rect = sketchCanvas.getBoundingClientRect();
        const x = Math.round(((ev.clientX - rect.left) / Math.max(1, rect.width)) * sketchCanvas.width * 10) / 10;
        const y = Math.round(((ev.clientY - rect.top) / Math.max(1, rect.height)) * sketchCanvas.height * 10) / 10;
        return [
          Math.max(0, Math.min(sketchCanvas.width, x)),
          Math.max(0, Math.min(sketchCanvas.height, y)),
        ];
      };

      sketchCanvas.addEventListener("pointerdown", (ev) => {
        if (studio.preparing || state.videoWatching) return;
        sketchCanvas.setPointerCapture(ev.pointerId);
        const [x, y] = getCanvasPoint(ev);
        studio.isPointerDown = true;
        studio.pointerPos = [x, y];
        studio.lastErasePos = [x, y];

        if (studio.recording) {
          studio.activeCallout = { view: studio.activeView, points: [[x, y]] };
          renderSketchCanvas();
          return;
        }

        studio.preDragSnapshot = JSON.stringify(studio.views[studio.activeView] || []);
        studio.hasModifiedInDrag = false;

        if (studio.tool === "eraser") {
          const r = getEraserRadius();
          if (eraseStrokesAt(studio.activeView, x, y, r)) {
            studio.hasModifiedInDrag = true;
            scheduleSketchSave(false);
            renderInventionScreen();
          } else {
            renderSketchCanvas();
          }
          return;
        }

        if (studio.tool === "pen") {
          studio.draftStroke = {
            type: "pen",
            color: studio.color,
            width: studio.width,
            points: [[x, y]],
          };
        } else {
          studio.draftStroke = {
            type: studio.tool,
            color: studio.color,
            width: studio.width,
            x1: x,
            y1: y,
            x2: x,
            y2: y,
          };
        }
        renderSketchCanvas();
      });

      sketchCanvas.addEventListener("pointermove", (ev) => {
        const [x, y] = getCanvasPoint(ev);
        studio.pointerPos = [x, y];

        if (studio.recording) {
          if (studio.isPointerDown && studio.activeCallout) {
            const pts = studio.activeCallout.points;
            const prev = pts[pts.length - 1];
            if (!prev || Math.hypot(x - prev[0], y - prev[1]) >= 2.5) {
              pts.push([x, y]);
            }
          }
          return;
        }

        if (studio.tool === "eraser") {
          if (studio.isPointerDown) {
            const r = getEraserRadius();
            const prev = studio.lastErasePos || [x, y];
            const dist = Math.hypot(x - prev[0], y - prev[1]);
            const step = Math.max(4, r * 0.35);
            const nSteps = Math.max(1, Math.ceil(dist / step));
            let anyChange = false;
            for (let i = 1; i <= nSteps; i += 1) {
              const ix = prev[0] + (x - prev[0]) * (i / nSteps);
              const iy = prev[1] + (y - prev[1]) * (i / nSteps);
              if (eraseStrokesAt(studio.activeView, ix, iy, r)) {
                anyChange = true;
              }
            }
            studio.lastErasePos = [x, y];
            if (anyChange) {
              studio.hasModifiedInDrag = true;
              scheduleSketchSave(false);
              renderInventionScreen();
            } else {
              renderSketchCanvas();
            }
          } else {
            renderSketchCanvas();
          }
          return;
        }

        if (!studio.isPointerDown) return;

        if (!studio.draftStroke) return;
        if (studio.draftStroke.type === "pen") {
          const pts = studio.draftStroke.points;
          const prev = pts[pts.length - 1];
          if (!prev || Math.hypot(x - prev[0], y - prev[1]) >= 2.0) {
            pts.push([x, y]);
          }
        } else {
          studio.draftStroke.x2 = x;
          studio.draftStroke.y2 = y;
        }
        renderSketchCanvas();
      });

      const finishPointer = () => {
        if (!studio.isPointerDown) return;
        studio.isPointerDown = false;
        studio.lastErasePos = null;

        if (studio.recording) {
          if (studio.activeCallout && studio.activeCallout.points.length > 1) {
            studio.calloutTrails.push({
              view: studio.activeCallout.view,
              points: studio.activeCallout.points,
              createdAt: performance.now(),
            });
          }
          studio.activeCallout = null;
          return;
        }

        if (studio.tool === "eraser") {
          if (studio.hasModifiedInDrag && studio.preDragSnapshot) {
            pushUndoSnapshot(studio.activeView, studio.preDragSnapshot);
            scheduleSketchSave(false);
            renderInventionScreen();
          }
          studio.preDragSnapshot = null;
          studio.hasModifiedInDrag = false;
          renderSketchCanvas();
          return;
        }

        if (studio.draftStroke) {
          const ds = studio.draftStroke;
          studio.draftStroke = null;
          const valid =
            ds.type === "pen"
              ? ds.points.length >= 1
              : Math.hypot(ds.x2 - ds.x1, ds.y2 - ds.y1) >= 4;
          if (valid) {
            if (studio.preDragSnapshot) {
              pushUndoSnapshot(studio.activeView, studio.preDragSnapshot);
            }
            studio.views[studio.activeView].push(ds);
            scheduleSketchSave(false);
          }
          studio.preDragSnapshot = null;
          studio.hasModifiedInDrag = false;
          renderInventionScreen();
        }
      };

      sketchCanvas.addEventListener("pointerup", finishPointer);
      sketchCanvas.addEventListener("pointercancel", finishPointer);
      sketchCanvas.addEventListener("pointerleave", () => {
        if (studio.recording && !studio.isPointerDown) {
          studio.pointerPos = null;
        } else if (!studio.recording && !studio.isPointerDown) {
          studio.pointerPos = null;
          renderSketchCanvas();
        }
      });
    }

    // Keyboard shortcuts for studio drawing: Ctrl+Z (Undo) and Ctrl+Y / Ctrl+Shift+Z (Redo)
    window.addEventListener("keydown", (e) => {
      const tag = (e.target && e.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || (e.target && e.target.isContentEditable)) {
        return;
      }
      if (state.screen !== "invention" || state.subview !== "define") {
        return;
      }
      if (studio.recording || studio.preparing || state.videoWatching) return;

      const isMac = navigator.platform && navigator.platform.toUpperCase().indexOf("MAC") >= 0;
      const cmdOrCtrl = isMac ? e.metaKey : e.ctrlKey;

      if (cmdOrCtrl && (e.key === "z" || e.key === "Z")) {
        e.preventDefault();
        if (e.shiftKey) {
          performRedo(studio.activeView);
        } else {
          performUndo(studio.activeView);
        }
      } else if (cmdOrCtrl && (e.key === "y" || e.key === "Y")) {
        e.preventDefault();
        performRedo(studio.activeView);
      }
    });

    $("refresh-settings-btn").addEventListener("click", async () => {
      try {
        await refreshBootstrap();
        renderAll();
      } catch (err) {
        showError(err.message);
      }
    });

    async function submitChatMessage() {
      if (state.chatSending || !state.activeInventionId) return;
      const inputEl = $("chat-input");
      const text = (inputEl ? inputEl.value : "").trim();
      if (!text) return;

      clearError();
      const targetInvId = state.activeInventionId;
      const targetTopic = state.activeDiscussTopic;
      state.chatSending = true;
      state.pendingUserMessage = text;
      renderChatPanel(
        state.activeDetail,
        Boolean(state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured)
      );

      try {
        const payload = { message: text };
        if (targetTopic) {
          payload.topic_context = targetTopic;
        }
        const res = await apiFetch(`/api/inventions/${encodeURIComponent(targetInvId)}/chat`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        state.chatSending = false;
        state.pendingUserMessage = "";
        state.activeDiscussTopic = null;
        if (inputEl) inputEl.value = "";
        if (state.activeInventionId === targetInvId) {
          state.activeDetail = res.detail;
        }
        state.usage = res.usage;
        await refreshBootstrap();
        renderAll();
      } catch (err) {
        state.chatSending = false;
        state.pendingUserMessage = "";
        try {
          await refreshBootstrap();
        } catch (_) {
          // ignore secondary refresh error
        }
        renderAll();
        showError(err.message);
      }
    }

    $("chat-composer-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      await submitChatMessage();
    });

    $("chat-input").addEventListener("keydown", async (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        await submitChatMessage();
      }
    });

    async function executeVerdictStepsForInvention(invId, stepKeys, stepOptions = {}) {
      for (const stepKey of stepKeys) {
        state.verdictRunning = true;
        state.verdictInventionId = invId;
        state.verdictRunningStep = stepKey;
        renderAll();

        const bodyPayload = {
          force_patent_refresh: Boolean(stepKey === "patents" && stepOptions.forcePatentRefresh),
          custom_patent_query: stepKey === "patents" ? String(stepOptions.customPatentQuery || "") : "",
          preliminary_only: Boolean(stepKey === "score" && stepOptions.preliminaryOnly),
          reasoning_effort: String(stepOptions.reasoningEffort || ""),
        };

        const res = await apiFetch(
          `/api/inventions/${encodeURIComponent(invId)}/verdict/step/${encodeURIComponent(stepKey)}`,
          {
            method: "POST",
            body: JSON.stringify(bodyPayload),
          }
        );

        if (state.activeInventionId === invId) {
          state.activeDetail = res.detail;
        }
        state.usage = res.usage;
        await refreshBootstrap();
        renderAll();
      }
    }

    async function runFullVerdictForActive(opts = {}) {
      if (state.verdictRunning || state.listRunnerActive || !state.activeInventionId) return;
      const emberOk = state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured;
      if (!emberOk) {
        showError("MODEL_API_KEY is missing in .env. Viability investigation requires live muse-ember-1.0 access.");
        return;
      }
      clearError();
      const targetId = state.activeInventionId;
      try {
        await executeVerdictStepsForInvention(
          targetId,
          VERDICT_STEPS_META.map((s) => s.key),
          opts
        );
      } catch (err) {
        showError(err.message);
      } finally {
        state.verdictRunning = false;
        state.verdictRunningStep = null;
        state.verdictInventionId = null;
        try {
          await refreshBootstrap();
        } catch (_) {}
        renderAll();
      }
    }

    async function runSingleVerdictStepForActive(stepKey, opts = {}) {
      if (state.verdictRunning || state.listRunnerActive || !state.activeInventionId) return;
      const emberOk = state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured;
      if (!emberOk) {
        showError("MODEL_API_KEY is missing in .env. Viability checks require live muse-ember-1.0 access.");
        return;
      }
      clearError();
      const targetId = state.activeInventionId;
      // If refreshing an evidence card (1..4) and an assessment already exists, also re-score automatically when requested
      const steps = [stepKey];
      if (opts.alsoRescore && stepKey !== "score") {
        steps.push("score");
      }
      try {
        await executeVerdictStepsForInvention(targetId, steps, opts);
      } catch (err) {
        showError(err.message);
      } finally {
        state.verdictRunning = false;
        state.verdictRunningStep = null;
        state.verdictInventionId = null;
        try {
          await refreshBootstrap();
        } catch (_) {}
        renderAll();
      }
    }

    async function runReadyCheckAcrossList() {
      if (state.listRunnerActive || state.verdictRunning) return;
      const emberOk = state.runtime && state.runtime.ember && state.runtime.ember.api_key_configured;
      if (!emberOk) {
        showError("MODEL_API_KEY is missing in .env. Ready checks require live muse-ember-1.0 access.");
        return;
      }
      if (!state.inventions || state.inventions.length === 0) return;

      clearError();
      // Prioritize unrated or stale-spec inventions first; if all are current & non-preliminary, run across all sequentially
      let queue = state.inventions.filter((inv) => {
        const ass = inv.latest_assessment;
        if (!ass || ass.potential_score == null || ass.is_preliminary) return true;
        return Number(inv.spec_version) > Number(ass.spec_version || 1);
      });
      if (queue.length === 0) {
        queue = state.inventions.slice();
      }

      state.listRunnerActive = true;
      state.listRunnerStopRequested = false;
      renderAll();

      try {
        for (let idx = 0; idx < queue.length; idx += 1) {
          if (state.listRunnerStopRequested) break;
          const inv = queue[idx];
          for (const sm of VERDICT_STEPS_META) {
            if (state.listRunnerStopRequested) break;
            state.listRunnerLabel = `Checking ${idx + 1} of ${queue.length}: "${inv.name}" — Step ${sm.num}/5 (${sm.short})…`;
            renderAll();

            const res = await apiFetch(
              `/api/inventions/${encodeURIComponent(inv.id)}/verdict/step/${encodeURIComponent(sm.key)}`,
              {
                method: "POST",
                body: JSON.stringify({
                  force_patent_refresh: false,
                  custom_patent_query: "",
                  preliminary_only: false,
                  reasoning_effort: "",
                }),
              }
            );
            state.usage = res.usage;
            if (state.activeInventionId === inv.id) {
              state.activeDetail = res.detail;
            }
            await refreshBootstrap();
            renderAll();
          }
        }
      } catch (err) {
        showError(err.message);
      } finally {
        state.listRunnerActive = false;
        state.listRunnerStopRequested = false;
        state.listRunnerLabel = "";
        try {
          await refreshBootstrap();
        } catch (_) {}
        renderAll();
      }
    }

    $("run-verdict-btn").addEventListener("click", async () => {
      await runFullVerdictForActive();
    });

    const prelimBtnEl = $("run-prelim-btn");
    if (prelimBtnEl) {
      prelimBtnEl.addEventListener("click", async () => {
        await runSingleVerdictStepForActive("score", { preliminaryOnly: true });
      });
    }

    $("check-all-btn").addEventListener("click", async () => {
      await runReadyCheckAcrossList();
    });

    const stopRunnerBtn = $("stop-list-runner-btn");
    if (stopRunnerBtn) {
      stopRunnerBtn.addEventListener("click", () => {
        state.listRunnerStopRequested = true;
        state.listRunnerLabel = "Stopping after current step finishes…";
        renderListScreen();
      });
    }

    // Delegated clicks & forms inside #verdict-stack
    $("verdict-stack").addEventListener("click", async (e) => {
      const stepBtn = e.target.closest("[data-run-step]");
      if (stepBtn && state.activeInventionId) {
        const stepKey = stepBtn.getAttribute("data-run-step");
        const hasExistingAss = Boolean(state.activeDetail && state.activeDetail.latest_assessment);
        await runSingleVerdictStepForActive(stepKey, {
          forcePatentRefresh: stepKey === "patents",
          alsoRescore: hasExistingAss && stepKey !== "score",
        });
        return;
      }

      if (e.target.closest("[data-toggle-patent-query]")) {
        state.showCustomPatentQuery = !state.showCustomPatentQuery;
        renderInventionScreen();
        return;
      }

      if (e.target.closest("[data-cancel-patent-query]")) {
        state.showCustomPatentQuery = false;
        renderInventionScreen();
        return;
      }

      const openDisp = e.target.closest("[data-open-dispute]");
      if (openDisp) {
        const key = openDisp.getAttribute("data-open-dispute");
        state.disputingCriterionKey = state.disputingCriterionKey === key ? null : key;
        renderInventionScreen();
        return;
      }

      if (e.target.closest("[data-cancel-dispute]")) {
        state.disputingCriterionKey = null;
        renderInventionScreen();
        return;
      }

      const remComp = e.target.closest("[data-remove-competitor]");
      if (remComp && state.activeInventionId) {
        const cardId = remComp.getAttribute("data-remove-competitor");
        clearError();
        try {
          state.activeDetail = await apiFetch(
            `/api/inventions/${encodeURIComponent(state.activeInventionId)}/verdict/competitors/${encodeURIComponent(cardId)}`,
            { method: "DELETE" }
          );
          await refreshBootstrap();
          renderAll();
        } catch (err) {
          showError(err.message);
        }
      }
    });

    $("verdict-stack").addEventListener("submit", async (e) => {
      const compForm = e.target.closest("[data-add-competitor-form]");
      if (compForm && state.activeInventionId) {
        e.preventDefault();
        clearError();
        const urlVal = compForm.querySelector("[name='url']").value.trim();
        const titleVal = compForm.querySelector("[name='title']").value.trim();
        try {
          state.activeDetail = await apiFetch(
            `/api/inventions/${encodeURIComponent(state.activeInventionId)}/verdict/competitors`,
            {
              method: "POST",
              body: JSON.stringify({ url: urlVal, title: titleVal, note: titleVal }),
            }
          );
          compForm.reset();
          await refreshBootstrap();
          renderAll();
        } catch (err) {
          showError(err.message);
        }
        return;
      }

      const patForm = e.target.closest("#custom-patent-query-form");
      if (patForm && state.activeInventionId) {
        e.preventDefault();
        const qVal = patForm.querySelector("[name='query']").value.trim();
        if (!qVal) return;
        state.customPatentQueryDraft = qVal;
        state.showCustomPatentQuery = false;
        const hasExistingAss = Boolean(state.activeDetail && state.activeDetail.latest_assessment);
        await runSingleVerdictStepForActive("patents", {
          forcePatentRefresh: true,
          customPatentQuery: qVal,
          alsoRescore: hasExistingAss,
        });
        return;
      }

      const dispForm = e.target.closest("[data-submit-dispute]");
      if (dispForm && state.activeInventionId) {
        e.preventDefault();
        clearError();
        const criterionKey = dispForm.getAttribute("data-submit-dispute");
        const noteVal = dispForm.querySelector("[name='note']").value.trim();
        if (!noteVal) return;
        const submitter = e.submitter;
        const mode = (submitter && submitter.getAttribute("data-dispute-mode")) || "save";
        try {
          const res = await apiFetch(
            `/api/inventions/${encodeURIComponent(state.activeInventionId)}/verdict/dispute`,
            {
              method: "POST",
              body: JSON.stringify({ criterion_key: criterionKey, note: noteVal }),
            }
          );
          state.disputingCriterionKey = null;
          state.activeDetail = res.detail;
          await refreshBootstrap();
          renderAll();
          if (mode === "rescore") {
            await runSingleVerdictStepForActive("score");
          }
        } catch (err) {
          showError(err.message);
        }
      }
    });

    const scoreRunBtnEl = $("score-run-btn");
    if (scoreRunBtnEl) {
      scoreRunBtnEl.addEventListener("click", async () => {
        await runFullVerdictForActive();
      });
    }

    const scorePrelimBtnEl = $("score-prelim-btn");
    if (scorePrelimBtnEl) {
      scorePrelimBtnEl.addEventListener("click", async () => {
        await runSingleVerdictStepForActive("score", { preliminaryOnly: true });
      });
    }

    const scoreViewContainer = $("score-view-container");
    if (scoreViewContainer) {
      scoreViewContainer.addEventListener("click", async (e) => {
        const stepBtn = e.target.closest("[data-run-step]");
        if (stepBtn && state.activeInventionId) {
          const stepKey = stepBtn.getAttribute("data-run-step");
          await runSingleVerdictStepForActive(stepKey);
          return;
        }

        const openDisp = e.target.closest("[data-open-dispute]");
        if (openDisp) {
          const key = openDisp.getAttribute("data-open-dispute");
          state.disputingCriterionKey = state.disputingCriterionKey === key ? null : key;
          renderInventionScreen();
          return;
        }

        if (e.target.closest("[data-cancel-dispute]")) {
          state.disputingCriterionKey = null;
          renderInventionScreen();
          return;
        }

        if (e.target.closest("#score-empty-run-btn")) {
          await runFullVerdictForActive();
          return;
        }

        if (e.target.closest("#score-empty-prelim-btn")) {
          await runSingleVerdictStepForActive("score", { preliminaryOnly: true });
          return;
        }
      });

      scoreViewContainer.addEventListener("submit", async (e) => {
        const dispForm = e.target.closest("[data-submit-dispute]");
        if (dispForm && state.activeInventionId) {
          e.preventDefault();
          clearError();
          const criterionKey = dispForm.getAttribute("data-submit-dispute");
          const noteVal = dispForm.querySelector("[name='note']").value.trim();
          if (!noteVal) return;
          const submitter = e.submitter;
          const mode = (submitter && submitter.getAttribute("data-dispute-mode")) || "save";
          try {
            const res = await apiFetch(
              `/api/inventions/${encodeURIComponent(state.activeInventionId)}/verdict/dispute`,
              {
                method: "POST",
                body: JSON.stringify({ criterion_key: criterionKey, note: noteVal }),
              }
            );
            state.disputingCriterionKey = null;
            state.activeDetail = res.detail;
            await refreshBootstrap();
            renderAll();
            if (mode === "rescore") {
              await runSingleVerdictStepForActive("score");
            }
          } catch (err) {
            showError(err.message);
          }
        }
      });
    }

    // --- Phase 5: Portfolio Stack-Rank & Strategy Advisor Events ---

    async function calibratePortfolioWithEmber() {
      if (state.calibratingPortfolio) return;
      clearError();
      state.listView = "leaderboard";
      state.calibratingPortfolio = true;
      renderAll();
      try {
        const modeToSend =
          state.calibrationMode === "selected" && state.selectedCohortIds.length >= 2
            ? "selected"
            : state.calibrationMode === "selected"
            ? "neighborhood"
            : state.calibrationMode;
        const res = await apiFetch("/api/portfolio/calibrate", {
          method: "POST",
          body: JSON.stringify({
            mode: modeToSend,
            invention_ids: state.selectedCohortIds,
            band_points: 7.0,
            reasoning_effort: "medium",
          }),
        });
        state.portfolio = res.portfolio;
        state.inventions = res.inventions || state.inventions;
        state.usage = res.usage || state.usage;
        state.lastCalibrationUsage = (res.calibration && res.calibration.turn_usage) || null;
      } catch (err) {
        showError(err.message);
      } finally {
        state.calibratingPortfolio = false;
        renderAll();
      }
    }

    async function sendPortfolioChatMessage(rawText) {
      const msg = (rawText || "").trim();
      if (!msg || state.portfolioChatSending) return;
      clearError();
      state.advisorOpen = true;
      state.portfolioChatSending = true;
      state.pendingPortfolioMessage = msg;
      const inputEl = $("portfolio-chat-input");
      if (inputEl) inputEl.value = "";
      renderListScreen();
      try {
        const res = await apiFetch("/api/portfolio/chat", {
          method: "POST",
          body: JSON.stringify({
            message: msg,
            invention_ids: state.selectedCohortIds,
            reasoning_effort: "low",
          }),
        });
        state.portfolio = res.portfolio;
        state.usage = res.usage || state.usage;
      } catch (err) {
        showError(err.message);
        if (inputEl && !inputEl.value) inputEl.value = msg;
      } finally {
        state.portfolioChatSending = false;
        state.pendingPortfolioMessage = "";
        renderAll();
      }
    }

    document.body.addEventListener("click", async (e) => {
      const listViewBtn = e.target.closest("[data-list-view]");
      if (listViewBtn) {
        state.listView = listViewBtn.getAttribute("data-list-view") || "cards";
        renderListScreen();
        return;
      }

      const calModeBtn = e.target.closest("[data-cal-mode]");
      if (calModeBtn) {
        state.calibrationMode = calModeBtn.getAttribute("data-cal-mode") || "neighborhood";
        renderListScreen();
        return;
      }

      const promptChip = e.target.closest("[data-portfolio-prompt]");
      if (promptChip) {
        const promptText = promptChip.getAttribute("data-portfolio-prompt") || "";
        await sendPortfolioChatMessage(promptText);
        return;
      }

      // Phase 6: R&D Contextual Triggers & Option Actions
      const rdTriggerBtn = e.target.closest("[data-rd-trigger]");
      if (rdTriggerBtn) {
        const triggerKind = rdTriggerBtn.getAttribute("data-rd-trigger");
        const key = rdTriggerBtn.getAttribute("data-rd-key") || "";
        const label = rdTriggerBtn.getAttribute("data-rd-label") || key;
        const score = rdTriggerBtn.getAttribute("data-rd-score") || "";
        const snippet = rdTriggerBtn.getAttribute("data-rd-snippet") || "";
        const gapContext = {
          category: triggerKind,
          criterion_key: key,
          title: label,
          status_badge: score ? `${score}/10` : "",
          chip_label: `🛠️ ${label}${score ? ` (${score}/10)` : ""}`,
          suggested_prompt: `Help resolve weaknesses on '${label}'${score ? ` (scored ${score}/10)` : ""}: What concrete engineering, DFM, or market-wedge specifications should we lock into the Live Spec?`,
          problem_statement: `Address and resolve weaknesses on ${label}${score ? ` (score: ${score}/10)` : ""}: ${snippet}`,
          context_snippet: snippet,
        };
        await openRDDrawer(gapContext);
        return;
      }

      const rdChip = e.target.closest("[data-rd-chip-id]");
      if (rdChip) {
        const chipId = rdChip.getAttribute("data-rd-chip-id");
        const gaps = (state.rdTriage && state.rdTriage.gaps) || [];
        const gap = gaps.find((g) => g.gap_id === chipId);
        if (gap) {
          if (state.rdInspectedGap && state.rdInspectedGap.gap_id === gap.gap_id) {
            state.rdInspectedGap = null;
          } else {
            state.rdInspectedGap = gap;
          }
          renderRDDrawer();
        }
        return;
      }

      const closeInspectorBtn = e.target.closest("[data-rd-close-inspector]");
      if (closeInspectorBtn) {
        state.rdInspectedGap = null;
        renderRDDrawer();
        return;
      }

      const loadGapPromptBtn = e.target.closest("[data-rd-load-gap-prompt]");
      if (loadGapPromptBtn) {
        const gap = state.rdInspectedGap;
        if (gap) {
          state.rdActiveGapFocus = gap;
          state.rdInspectedGap = null;
          const inp = $("rd-chat-input");
          if (inp) {
            inp.value = gap.suggested_prompt || gap.problem_statement || "";
            inp.focus();
          }
          renderRDDrawer();
        }
        return;
      }

      const sendGapChatBtn = e.target.closest("[data-rd-send-gap-chat]");
      if (sendGapChatBtn) {
        const gap = state.rdInspectedGap;
        if (gap && !state.rdChatSending) {
          state.rdActiveGapFocus = gap;
          state.rdInspectedGap = null;
          const promptText = gap.suggested_prompt || gap.problem_statement || "";
          await sendRDChatTurn(promptText);
        }
        return;
      }

      const adoptBtn = e.target.closest("[data-rd-adopt-opt]");
      if (adoptBtn) {
        const optId = adoptBtn.getAttribute("data-rd-adopt-opt");
        const msgId = adoptBtn.getAttribute("data-rd-msg-id");
        await adoptRDOption(optId, msgId);
        return;
      }

      const startEditBtn = e.target.closest("[data-rd-start-edit]");
      if (startEditBtn) {
        state.rdEditingOptionId = startEditBtn.getAttribute("data-rd-start-edit");
        renderRDDrawer();
        return;
      }

      const cancelEditBtn = e.target.closest("[data-rd-cancel-edit]");
      if (cancelEditBtn) {
        state.rdEditingOptionId = null;
        renderRDDrawer();
        return;
      }

      const dismissOptsBtn = e.target.closest("[data-rd-dismiss-msg]");
      if (dismissOptsBtn) {
        const msgId = dismissOptsBtn.getAttribute("data-rd-dismiss-msg");
        await dismissRDMessageOptions(msgId);
        return;
      }

      const jumpSpecBtn = e.target.closest("[data-rd-jump-spec]");
      if (jumpSpecBtn) {
        const specId = jumpSpecBtn.getAttribute("data-rd-jump-spec");
        const blockKey = jumpSpecBtn.getAttribute("data-rd-jump-block") || "";
        jumpToSpecEntry(specId, blockKey);
        return;
      }
    });

    document.body.addEventListener("submit", async (e) => {
      const editForm = e.target.closest("[data-rd-save-edit]");
      if (editForm) {
        e.preventDefault();
        const optId = editForm.getAttribute("data-rd-save-edit");
        const msgId = editForm.getAttribute("data-rd-msg-id");
        const customText = editForm.querySelector("[name='proposal_text']")?.value || "";
        const customReason = editForm.querySelector("[name='proposal_reason']")?.value || "";
        const targetBlock = editForm.querySelector("[name='target_block']")?.value || "key_constraints";
        await adoptRDOption(optId, msgId, customText, customReason, targetBlock);
      }
    });

    document.body.addEventListener("change", (e) => {
      const cohortChk = e.target.closest("[data-select-cohort]");
      if (cohortChk) {
        const invId = cohortChk.getAttribute("data-select-cohort");
        if (cohortChk.checked) {
          if (!state.selectedCohortIds.includes(invId)) {
            state.selectedCohortIds.push(invId);
          }
          if (state.selectedCohortIds.length >= 2) {
            state.calibrationMode = "selected";
          }
        } else {
          state.selectedCohortIds = state.selectedCohortIds.filter((id) => id !== invId);
          if (state.selectedCohortIds.length < 2 && state.calibrationMode === "selected") {
            state.calibrationMode = "neighborhood";
          }
        }
        renderListScreen();
      }
    });

    const clearSelBtnEl = $("clear-cohort-selection-btn");
    if (clearSelBtnEl) {
      clearSelBtnEl.addEventListener("click", () => {
        state.selectedCohortIds = [];
        if (state.calibrationMode === "selected") state.calibrationMode = "neighborhood";
        renderListScreen();
      });
    }

    const quickCalBtnEl = $("quick-calibrate-btn");
    if (quickCalBtnEl) {
      quickCalBtnEl.addEventListener("click", async () => {
        await calibratePortfolioWithEmber();
      });
    }

    const runCalBtnEl = $("run-calibrate-btn");
    if (runCalBtnEl) {
      runCalBtnEl.addEventListener("click", async () => {
        await calibratePortfolioWithEmber();
      });
    }

    const toggleAdvBtnEl = $("toggle-portfolio-advisor-btn");
    if (toggleAdvBtnEl) {
      toggleAdvBtnEl.addEventListener("click", () => {
        state.advisorOpen = !state.advisorOpen;
        renderListScreen();
        if (state.advisorOpen) {
          setTimeout(() => {
            const inp = $("portfolio-chat-input");
            if (inp) inp.focus();
          }, 40);
        }
      });
    }

    const closeAdvBtnEl = $("close-portfolio-advisor-btn");
    if (closeAdvBtnEl) {
      closeAdvBtnEl.addEventListener("click", () => {
        state.advisorOpen = false;
        renderListScreen();
      });
    }

    const clearAdvBtnEl = $("clear-portfolio-chat-btn");
    if (clearAdvBtnEl) {
      clearAdvBtnEl.addEventListener("click", async () => {
        clearError();
        try {
          const res = await apiFetch("/api/portfolio/chat", { method: "DELETE" });
          state.portfolio = res.portfolio;
          renderListScreen();
        } catch (err) {
          showError(err.message);
        }
      });
    }

    const pChatForm = $("portfolio-chat-form");
    if (pChatForm) {
      pChatForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const inp = $("portfolio-chat-input");
        if (!inp) return;
        await sendPortfolioChatMessage(inp.value);
      });
    }

    const pChatInput = $("portfolio-chat-input");
    if (pChatInput) {
      pChatInput.addEventListener("keydown", async (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          await sendPortfolioChatMessage(pChatInput.value);
        }
      });
    }

    // Phase 6: R&D Workshop Drawer Listeners
    const openRDBtnEl = $("open-rd-drawer-btn");
    if (openRDBtnEl) {
      openRDBtnEl.addEventListener("click", () => {
        openRDDrawer();
      });
    }

    const closeRDBtnEl = $("close-rd-drawer-btn");
    if (closeRDBtnEl) {
      closeRDBtnEl.addEventListener("click", () => {
        closeRDDrawer();
      });
    }

    const rdBackdropEl = $("rd-drawer-backdrop");
    if (rdBackdropEl) {
      rdBackdropEl.addEventListener("click", () => {
        closeRDDrawer();
      });
    }

    const clearRDBtnEl = $("clear-rd-chat-btn");
    if (clearRDBtnEl) {
      clearRDBtnEl.addEventListener("click", async () => {
        await clearRDChat();
      });
    }

    const reopenFocusBtnEl = $("rd-reopen-focus-btn");
    if (reopenFocusBtnEl) {
      reopenFocusBtnEl.addEventListener("click", () => {
        if (state.rdActiveGapFocus) {
          state.rdInspectedGap = state.rdActiveGapFocus;
          renderRDDrawer();
        }
      });
    }

    const clearFocusBtnEl = $("rd-clear-focus-btn");
    if (clearFocusBtnEl) {
      clearFocusBtnEl.addEventListener("click", () => {
        state.rdActiveGapFocus = null;
        renderRDDrawer();
      });
    }

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (state.exportModalOpen) {
          closeExportModal();
        } else if (state.rdInspectedGap) {
          state.rdInspectedGap = null;
          renderRDDrawer();
        } else if (state.rdDrawerOpen) {
          closeRDDrawer();
        }
      }
    });

    // Phase 7: Invention Handoff Brief & PDF Export Listeners
    const openExportBtn = $("open-export-modal-btn");
    if (openExportBtn) {
      openExportBtn.addEventListener("click", () => {
        openExportModal();
      });
    }

    const closeExportBtn = $("close-export-modal-btn");
    if (closeExportBtn) {
      closeExportBtn.addEventListener("click", () => {
        closeExportModal();
      });
    }

    const cancelExportBtn = $("export-cancel-btn");
    if (cancelExportBtn) {
      cancelExportBtn.addEventListener("click", () => {
        closeExportModal();
      });
    }

    const exportBackdrop = $("export-modal-backdrop");
    if (exportBackdrop) {
      exportBackdrop.addEventListener("click", (e) => {
        if (e.target === exportBackdrop) {
          closeExportModal();
        }
      });
    }

    const exportPreviewBtn = $("export-preview-btn");
    if (exportPreviewBtn) {
      exportPreviewBtn.addEventListener("click", async () => {
        if (state.exportSaveTimer) {
          await saveExportAnswersNow();
        }
        state.exportMode = "preview";
        renderExportModal();
      });
    }

    const exportBackEditBtn = $("export-back-edit-btn");
    if (exportBackEditBtn) {
      exportBackEditBtn.addEventListener("click", () => {
        state.exportMode = "edit";
        renderExportModal();
      });
    }

    const exportPrintBtn = $("export-print-btn");
    if (exportPrintBtn) {
      exportPrintBtn.addEventListener("click", () => {
        triggerPrintExport();
      });
    }

    const exportDownloadBtn = $("export-download-btn");
    if (exportDownloadBtn) {
      exportDownloadBtn.addEventListener("click", async () => {
        await downloadPdfExport();
      });
    }

    const exportDownloadHeadBtn = $("export-download-head-btn");
    if (exportDownloadHeadBtn) {
      exportDownloadHeadBtn.addEventListener("click", async () => {
        await downloadPdfExport();
      });
    }

    const exportPrefillBtn = $("export-prefill-ember-btn");
    if (exportPrefillBtn) {
      exportPrefillBtn.addEventListener("click", async () => {
        await draftExportAnswers([]);
      });
    }

    const exportPresetGrid = $("export-preset-grid");
    if (exportPresetGrid) {
      exportPresetGrid.addEventListener("click", async (e) => {
        const card = e.target.closest("[data-export-preset]");
        if (!card) return;
        const nextPreset = card.getAttribute("data-export-preset");
        if (nextPreset) await switchExportPreset(nextPreset);
      });
    }

    const exportTogglesGrid = $("export-toggles-grid");
    if (exportTogglesGrid) {
      exportTogglesGrid.addEventListener("change", (e) => {
        const chk = e.target.closest("[data-export-section]");
        if (!chk) return;
        const skey = chk.getAttribute("data-export-section");
        if (!skey) return;
        state.exportSections[skey] = Boolean(chk.checked);
        scheduleSaveExportAnswers();
      });
    }

    const exportQaList = $("export-qa-list");
    if (exportQaList) {
      exportQaList.addEventListener("input", (e) => {
        const ta = e.target.closest("[data-export-answer]");
        if (!ta) return;
        const qkey = ta.getAttribute("data-export-answer");
        if (!qkey) return;
        state.exportAnswers[qkey] = ta.value;
        scheduleSaveExportAnswers();
      });

      exportQaList.addEventListener("click", async (e) => {
        const draftBtn = e.target.closest("[data-export-draft]");
        if (!draftBtn) return;
        const qkey = draftBtn.getAttribute("data-export-draft");
        if (qkey) await draftExportAnswers([qkey]);
      });
    }

    const dismissToastBtnEl = $("rd-dismiss-toast-btn");
    if (dismissToastBtnEl) {
      dismissToastBtnEl.addEventListener("click", () => {
        state.rdToast = null;
        renderRDDrawer();
      });
    }

    const rdChatForm = $("rd-chat-form");
    if (rdChatForm) {
      rdChatForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const inp = $("rd-chat-input");
        if (!inp) return;
        await sendRDChatTurn(inp.value);
      });
    }

    const rdChatInput = $("rd-chat-input");
    if (rdChatInput) {
      rdChatInput.addEventListener("keydown", async (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          await sendRDChatTurn(rdChatInput.value);
        }
      });
    }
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
