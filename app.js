(() => {
  "use strict";

  const STORAGE_KEY = "langyexuan_grammar_studio_v1";
  const AI_CONFIG_KEY = "langyexuan_ai_config_v1";
  const DAY_MS = 86400000;
  const SRS_INTERVALS = [1, 3, 7]; // 天

  const AI_PRESETS = {
    siliconflow: { label: "硅基流动", baseUrl: "https://api.siliconflow.cn/v1", model: "Qwen/Qwen2.5-7B-Instruct" },
    deepseek: { label: "DeepSeek", baseUrl: "https://api.deepseek.com/v1", model: "deepseek-chat" },
    openai: { label: "OpenAI", baseUrl: "https://api.openai.com/v1", model: "gpt-4o-mini" },
    custom: { label: "自定义", baseUrl: "", model: "" },
  };

  const STAGE_ORDER = [
    { key: "basic", label: "基础语法（1-10期）" },
    { key: "core", label: "核心进阶（11-24期）" },
    { key: "advanced", label: "中高阶语法（25-50期）" },
    { key: "v2", label: "v2.0 附加题" },
  ];

  // 常见缩写双向归一化表（用于判题容错）
  const CONTRACTION_MAP = [
    [/\bdon't\b/g, "do not"],
    [/\bdoesn't\b/g, "does not"],
    [/\bdidn't\b/g, "did not"],
    [/\bisn't\b/g, "is not"],
    [/\baren't\b/g, "are not"],
    [/\bwasn't\b/g, "was not"],
    [/\bweren't\b/g, "were not"],
    [/\bhaven't\b/g, "have not"],
    [/\bhasn't\b/g, "has not"],
    [/\bhadn't\b/g, "had not"],
    [/\bwon't\b/g, "will not"],
    [/\bwouldn't\b/g, "would not"],
    [/\bcan't\b/g, "cannot"],
    [/\bcouldn't\b/g, "could not"],
    [/\bshouldn't\b/g, "should not"],
    [/\bmustn't\b/g, "must not"],
    [/\bi'm\b/g, "i am"],
    [/\byou're\b/g, "you are"],
    [/\bwe're\b/g, "we are"],
    [/\bthey're\b/g, "they are"],
    [/\bhe's\b/g, "he is"],
    [/\bshe's\b/g, "she is"],
    [/\bit's\b/g, "it is"],
    [/\bthat's\b/g, "that is"],
    [/\bwhat's\b/g, "what is"],
    [/\bwho's\b/g, "who is"],
    [/\bwhere's\b/g, "where is"],
    [/\bi'll\b/g, "i will"],
    [/\byou'll\b/g, "you will"],
    [/\bhe'll\b/g, "he will"],
    [/\bshe'll\b/g, "she will"],
    [/\bwe'll\b/g, "we will"],
    [/\bthey'll\b/g, "they will"],
    [/\bi've\b/g, "i have"],
    [/\byou've\b/g, "you have"],
    [/\bwe've\b/g, "we have"],
    [/\bthey've\b/g, "they have"],
    [/\bi'd\b/g, "i would"],
    [/\bhe'd\b/g, "he would"],
    [/\bshe'd\b/g, "she would"],
    [/\bwe'd\b/g, "we would"],
    [/\bthey'd\b/g, "they would"],
    [/\blet's\b/g, "let us"],
    [/\bcannot\b/g, "can not"],
  ];

  // 常见积木干扰词对
  const DISTRACTOR_PAIRS = {
    like: ["likes", "liking"],
    likes: ["like", "liked"],
    love: ["loves"],
    loves: ["love"],
    do: ["does", "did"],
    does: ["do", "did"],
    did: ["do", "does"],
    is: ["are", "am"],
    are: ["is", "were"],
    am: ["is", "are"],
    was: ["were", "is"],
    were: ["was", "are"],
    have: ["has", "had"],
    has: ["have", "had"],
    had: ["have", "has"],
    go: ["goes", "went"],
    goes: ["go", "went"],
    went: ["go", "gone"],
    a: ["an", "the"],
    an: ["a", "the"],
    the: ["a"],
    my: ["mine"],
    mine: ["my"],
    your: ["yours"],
    his: ["him"],
    her: ["hers"],
    their: ["them"],
    them: ["they"],
    they: ["them"],
    me: ["i"],
    us: ["we"],
    we: ["us"],
    he: ["him"],
    him: ["he"],
    she: ["her"],
  };

  const state = {
    notes: [],
    units: [],
    unitMap: new Map(),
    noteMap: new Map(),
    qMap: new Map(), // qKey -> { unit, q }
    view: "practice",
    mode: "typing", // typing | blocks
    currentUnitId: null,
    currentQIdx: 0,
    queue: null, // null 或 { label, keys: [...] }
    showHints: false,
    drawerTab: "summary",
    notesFilterChapter: "all",
    reviewFilter: "due",
    collapsedWrongGroups: new Set(),
    blocksData: null, // { bank: [{id,text,used}], picked: [id] }
    progress: loadProgress(),
    aiConfig: loadAIConfig(),
    aiPanelOpen: false,
    aiChats: new Map(), // qKey -> [{ role, content, isError }]
    aiBusy: false,
  };

  function defaultAIConfig() {
    return {
      preset: "siliconflow",
      baseUrl: AI_PRESETS.siliconflow.baseUrl,
      apiKey: "",
      model: AI_PRESETS.siliconflow.model,
    };
  }

  function loadAIConfig() {
    try {
      const raw = localStorage.getItem(AI_CONFIG_KEY);
      if (!raw) return defaultAIConfig();
      const parsed = JSON.parse(raw);
      return { ...defaultAIConfig(), ...parsed };
    } catch {
      return defaultAIConfig();
    }
  }

  function saveAIConfig() {
    try {
      localStorage.setItem(AI_CONFIG_KEY, JSON.stringify(state.aiConfig));
    } catch {
      // 忽略存储超限
    }
  }

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function todayStr() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  function defaultProgress() {
    return {
      theme: "light",
      lastUnitId: null,
      lastQIdx: 0,
      mastered: {}, // qKey -> true
      wrong: {}, // qKey -> { addedAt, nextReview, stage, streak, wrongCount, graduated }
      stats: {
        attempts: 0,
        correct: 0,
        dailyCounts: {}, // YYYY-MM-DD -> number
        streak: 0,
        lastStudyDate: null,
      },
    };
  }

  function loadProgress() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return defaultProgress();
      const parsed = JSON.parse(raw);
      return {
        ...defaultProgress(),
        ...parsed,
        stats: { ...defaultProgress().stats, ...(parsed.stats || {}) },
      };
    } catch {
      return defaultProgress();
    }
  }

  function saveProgress() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state.progress));
    } catch {
      // 忽略存储超限
    }
  }

  function qKey(unitId, qNum) {
    return `${unitId}::${qNum}`;
  }

  function toast(msg) {
    const el = $("#toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => el.classList.add("hidden"), 2200);
  }

  function escapeHtml(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function highlightText(text, query) {
    const safe = escapeHtml(text);
    if (!query) return safe;
    const escapedQ = query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return safe.replace(new RegExp(`(${escapedQ})`, "gi"), `<mark class="hl">$1</mark>`);
  }

  // 归一化英文句用于容错判题
  function normalizeEn(str) {
    let s = String(str || "")
      .replace(/[’‘]/g, "'")
      .replace(/[“”]/g, '"')
      .replace(/[\u2013\u2014]/g, " ")
      .toLowerCase();
    for (const [re, rep] of CONTRACTION_MAP) {
      s = s.replace(re, rep);
    }
    s = s.replace(/[^a-z0-9\s']/g, " ").replace(/\s+/g, " ").trim();
    return s;
  }

  // 分割可能的多个等价答案（如 "A / B" 或 "A；B" 或 "A 或 B"）
  function splitCandidateAnswers(stdRaw) {
    const parts = String(stdRaw || "")
      .split(/\s*(?:====|===|\/|／|；|\b或\b|\bOR\b)\s*/i)
      .map((x) => x.trim())
      .filter((x) => /[A-Za-z]/.test(x));
    return parts.length ? parts : [String(stdRaw || "").trim()];
  }

  // LCS 逐词 Diff
  function diffWords(userNorm, stdNorm) {
    const a = userNorm ? userNorm.split(" ") : [];
    const b = stdNorm ? stdNorm.split(" ") : [];
    const m = a.length;
    const n = b.length;
    const dp = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0));
    for (let i = m - 1; i >= 0; i--) {
      for (let j = n - 1; j >= 0; j--) {
        if (a[i] === b[j]) dp[i][j] = dp[i + 1][j + 1] + 1;
        else dp[i][j] = Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
    const out = [];
    let i = 0, j = 0;
    while (i < m && j < n) {
      if (a[i] === b[j]) {
        out.push({ type: "ok", word: b[j] });
        i++; j++;
      } else if (dp[i + 1][j] >= dp[i][j + 1]) {
        out.push({ type: "extra", word: a[i] });
        i++;
      } else {
        out.push({ type: "miss", word: b[j] });
        j++;
      }
    }
    while (i < m) { out.push({ type: "extra", word: a[i++] }); }
    while (j < n) { out.push({ type: "miss", word: b[j++] }); }
    return out;
  }

  function evaluateAnswer(userInput, stdAnswer) {
    const userNorm = normalizeEn(userInput);
    const candidates = splitCandidateAnswers(stdAnswer);
    let best = null;
    for (const c of candidates) {
      const cNorm = normalizeEn(c);
      if (userNorm && userNorm === cNorm) {
        return { correct: true, userNorm, targetNorm: cNorm, diff: diffWords(userNorm, cNorm) };
      }
      const diff = diffWords(userNorm, cNorm);
      const misses = diff.filter((d) => d.type !== "ok").length;
      if (!best || misses < best.misses) {
        best = { correct: false, userNorm, targetNorm: cNorm, diff, misses };
      }
    }
    return best || { correct: false, userNorm, targetNorm: normalizeEn(stdAnswer), diff: [] };
  }

  function updateStreak() {
    const today = todayStr();
    const st = state.progress.stats;
    st.dailyCounts[today] = (st.dailyCounts[today] || 0) + 1;
    if (st.lastStudyDate === today) return;
    if (st.lastStudyDate) {
      const diffDays = Math.round((new Date(today) - new Date(st.lastStudyDate)) / DAY_MS);
      st.streak = diffDays === 1 ? st.streak + 1 : 1;
    } else {
      st.streak = 1;
    }
    st.lastStudyDate = today;
  }

  function recordResult(key, isCorrect) {
    const st = state.progress.stats;
    st.attempts += 1;
    if (isCorrect) st.correct += 1;
    updateStreak();

    const now = Date.now();
    if (isCorrect) {
      state.progress.mastered[key] = true;
      const w = state.progress.wrong[key];
      if (w && !w.graduated) {
        w.streak = (w.streak || 0) + 1;
        if (w.streak >= 2) {
          w.graduated = true;
        } else {
          const days = SRS_INTERVALS[Math.min(w.stage || 0, SRS_INTERVALS.length - 1)];
          w.stage = Math.min((w.stage || 0) + 1, SRS_INTERVALS.length - 1);
          w.nextReview = now + days * DAY_MS;
        }
      }
    } else {
      delete state.progress.mastered[key];
      const existing = state.progress.wrong[key];
      state.progress.wrong[key] = {
        addedAt: existing ? existing.addedAt : now,
        nextReview: now + DAY_MS,
        stage: 0,
        streak: 0,
        wrongCount: (existing?.wrongCount || 0) + 1,
        graduated: false,
      };
    }
    saveProgress();
    refreshGlobalCounters();
  }

  function getActiveEntry() {
    if (state.queue) {
      const key = state.queue.keys[state.currentQIdx];
      return key ? state.qMap.get(key) : null;
    }
    const unit = state.unitMap.get(state.currentUnitId);
    if (!unit) return null;
    const q = unit.questions[state.currentQIdx];
    return q ? { unit, q } : null;
  }

  function getActiveListLength() {
    if (state.queue) return state.queue.keys.length;
    const unit = state.unitMap.get(state.currentUnitId);
    return unit ? unit.questions.length : 0;
  }

  // 生成积木词块
  function buildBlocksForQuestion(q) {
    const primary = splitCandidateAnswers(q.en)[0] || q.en;
    const rawTokens = primary
      .replace(/[.?!,;:"]+$/g, "")
      .split(/\s+/)
      .map((t) => t.replace(/^["'(]+|["'),.;:?!]+$/g, ""))
      .filter(Boolean);

    const lowerSet = new Set(rawTokens.map((t) => t.toLowerCase()));
    const distractors = [];
    for (const tok of rawTokens) {
      const pool = DISTRACTOR_PAIRS[tok.toLowerCase()];
      if (!pool) continue;
      for (const d of pool) {
        if (!lowerSet.has(d) && !distractors.includes(d)) {
          distractors.push(d);
          if (distractors.length >= 2) break;
        }
      }
      if (distractors.length >= 2) break;
    }

    const bank = [...rawTokens, ...distractors].map((text, idx) => ({
      id: `blk-${idx}-${Math.random().toString(36).slice(2, 6)}`,
      text,
      used: false,
    }));
    shuffleArray(bank);
    state.blocksData = { bank, picked: [] };
  }

  function shuffleArray(arr) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
  }

  function renderBlocks() {
    if (!state.blocksData) return;
    const pickedEl = $("#selectedBlocks");
    const bankEl = $("#bankBlocks");

    if (state.blocksData.picked.length === 0) {
      pickedEl.innerHTML = `<span class="tray-placeholder">点击下方词块按顺序拼出英文句子</span>`;
    } else {
      pickedEl.innerHTML = state.blocksData.picked
        .map((id) => {
          const b = state.blocksData.bank.find((x) => x.id === id);
          return `<button type="button" class="word-chip picked" data-pick-id="${id}">${escapeHtml(b.text)}</button>`;
        })
        .join("");
    }

    bankEl.innerHTML = state.blocksData.bank
      .map(
        (b) =>
          `<button type="button" class="word-chip ${b.used ? "used" : ""}" data-bank-id="${b.id}">${escapeHtml(b.text)}</button>`
      )
      .join("");

    $$("#bankBlocks [data-bank-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.bankId;
        const b = state.blocksData.bank.find((x) => x.id === id);
        if (!b || b.used) return;
        b.used = true;
        state.blocksData.picked.push(id);
        renderBlocks();
      });
    });

    $$("#selectedBlocks [data-pick-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.pickId;
        const b = state.blocksData.bank.find((x) => x.id === id);
        if (b) b.used = false;
        state.blocksData.picked = state.blocksData.picked.filter((x) => x !== id);
        renderBlocks();
      });
    });
  }

  function renderSidebar() {
    const query = ($("#unitSearch").value || "").trim().toLowerCase();
    const listEl = $("#unitList");
    const groupsHtml = [];

    for (const st of STAGE_ORDER) {
      const units = state.units.filter((u) => {
        if (u.stage !== st.key) return false;
        if (!query) return true;
        return u.title.toLowerCase().includes(query) || u.epLabel.toLowerCase().includes(query);
      });
      if (!units.length) continue;

      const itemsHtml = units
        .map((u) => {
          const masteredCount = u.questions.filter((q) => state.progress.mastered[qKey(u.id, q.number)]).length;
          const pct = Math.round((masteredCount / Math.max(1, u.questions.length)) * 100);
          const isActive = !state.queue && state.currentUnitId === u.id && state.view === "practice";
          return `
            <button class="unit-item ${isActive ? "active" : ""}" data-unit-id="${u.id}">
              <div class="unit-item-top">
                <span class="unit-item-title">${escapeHtml(u.title)}</span>
                <span class="unit-item-count">${masteredCount}/${u.questions.length}</span>
              </div>
              <div class="progress-track">
                <div class="progress-fill" style="width:${pct}%"></div>
              </div>
            </button>
          `;
        })
        .join("");

      groupsHtml.push(`
        <div class="stage-group">
          <div class="stage-group-title">${escapeHtml(st.label)}</div>
          ${itemsHtml}
        </div>
      `);
    }

    listEl.innerHTML = groupsHtml.join("") || `<div class="empty-state">没有匹配的期数</div>`;

    $$("#unitList .unit-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.queue = null;
        state.currentUnitId = btn.dataset.unitId;
        state.currentQIdx = 0;
        state.progress.lastUnitId = state.currentUnitId;
        state.progress.lastQIdx = 0;
        saveProgress();
        switchView("practice");
        closeMobileSidebar();
      });
    });
  }

  function refreshGlobalCounters() {
    const totalQ = state.qMap.size;
    const mastered = Object.keys(state.progress.mastered).filter((k) => state.qMap.has(k)).length;
    const pct = Math.round((mastered / Math.max(1, totalQ)) * 100);
    $("#overallProgressText").textContent = `${mastered} / ${totalQ}`;
    $("#overallProgressBar").style.width = `${pct}%`;

    const wrongEntries = Object.entries(state.progress.wrong).filter(([k]) => state.qMap.has(k));
    const activeWrong = wrongEntries.filter(([, v]) => !v.graduated);
    const dueCount = activeWrong.filter(([, v]) => (v.nextReview || 0) <= Date.now()).length;

    const badge = $("#wrongBadge");
    if (activeWrong.length > 0) {
      badge.textContent = dueCount > 0 ? String(dueCount) : String(activeWrong.length);
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }

    $("#streakChip").textContent = `🔥 ${state.progress.stats.streak || 0} 天`;
    renderSidebar();
  }

  function renderPractice() {
    const entry = getActiveEntry();
    if (!entry) return;
    const { unit, q } = entry;
    const key = qKey(unit.id, q.number);
    const totalInList = getActiveListLength();

    // 头部标签
    $("#currentStageTag").textContent = unit.stageName;
    const masteredInUnit = unit.questions.filter((x) => state.progress.mastered[qKey(unit.id, x.number)]).length;
    $("#currentUnitProgressTag").textContent = state.queue
      ? `第 ${state.currentQIdx + 1} / ${totalInList} 题`
      : `${masteredInUnit} / ${unit.questions.length} 已掌握`;
    $("#currentUnitTitle").textContent = state.queue ? state.queue.label : unit.title;

    $("#queueModeTag").classList.toggle("hidden", !state.queue);
    $("#btnExitQueue").classList.toggle("hidden", !state.queue);

    // 题号圆点
    const navBar = $("#qNavBar");
    const keys = state.queue ? state.queue.keys : unit.questions.map((x) => qKey(unit.id, x.number));
    navBar.innerHTML = keys
      .map((k, idx) => {
        const isCurrent = idx === state.currentQIdx;
        const isMastered = !!state.progress.mastered[k];
        const isWrong = state.progress.wrong[k] && !state.progress.wrong[k].graduated;
        const cls = ["q-dot", isCurrent ? "current" : "", isMastered ? "mastered" : isWrong ? "wrong" : ""].filter(Boolean).join(" ");
        const label = state.queue ? idx + 1 : state.qMap.get(k).q.number;
        return `<button class="${cls}" data-qidx="${idx}">${label}</button>`;
      })
      .join("");
    $$("#qNavBar .q-dot").forEach((b) => {
      b.addEventListener("click", () => {
        state.currentQIdx = Number(b.dataset.qidx);
        if (!state.queue) {
          state.progress.lastQIdx = state.currentQIdx;
          saveProgress();
        }
        renderPractice();
      });
    });

    // 题目本体
    $("#qNumberBadge").textContent = state.queue
      ? `${unit.title} · 第 ${q.number} 题`
      : `第 ${q.number} 题 / 共 ${unit.questions.length} 题`;

    const isMastered = !!state.progress.mastered[key];
    const isWrong = state.progress.wrong[key] && !state.progress.wrong[key].graduated;
    const statusPill = $("#qStatusBadge");
    statusPill.classList.remove("hidden", "mastered", "wrong");
    if (isMastered) {
      statusPill.textContent = "已掌握";
      statusPill.classList.add("mastered");
    } else if (isWrong) {
      statusPill.textContent = "错题本";
      statusPill.classList.add("wrong");
    } else {
      statusPill.classList.add("hidden");
    }

    $("#btnToggleWrong").textContent = isWrong ? "★ 移出错题本" : "☆ 加入错题本";

    $("#qZh").textContent = q.zh;
    const hintBox = $("#qHints");
    if (q.hints) {
      $("#btnToggleHint").classList.remove("hidden");
      hintBox.textContent = `生词提示：${q.hints}`;
      hintBox.classList.toggle("hidden", !state.showHints);
      $("#btnToggleHint").textContent = state.showHints ? "🙈 隐藏生词提示" : "💡 显示生词提示";
    } else {
      $("#btnToggleHint").classList.add("hidden");
      hintBox.classList.add("hidden");
    }

    // 输入区复位
    $("#answerInput").value = "";
    buildBlocksForQuestion(q);
    renderBlocks();
    $("#typingArea").classList.toggle("hidden", state.mode !== "typing");
    $("#blocksArea").classList.toggle("hidden", state.mode !== "blocks");
    $$(".mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === state.mode));

    // 反馈区隐藏
    $("#feedbackArea").classList.add("hidden");
    $("#diffBlock").classList.add("hidden");

    // 同步 AI 面板当前题对话
    renderAIPanel();

    $("#btnPrevQ").disabled = state.currentQIdx <= 0;
    $("#btnNextQ").disabled = state.currentQIdx >= totalInList - 1;

    if (state.mode === "typing") {
      setTimeout(() => $("#answerInput").focus(), 30);
    }
  }

  function showFeedback(result, isRevealOnly = false) {
    const entry = getActiveEntry();
    if (!entry) return;
    const { q } = entry;

    $("#feedbackArea").classList.remove("hidden");
    const banner = $("#feedbackBanner");
    banner.classList.remove("correct", "wrong", "info");

    if (isRevealOnly) {
      banner.classList.add("info");
      banner.textContent = "已展开标准答案与浪叶轩原版解析";
      $("#diffBlock").classList.add("hidden");
    } else if (result.correct) {
      banner.classList.add("correct");
      banner.textContent = "回答正确！太棒了，继续保持";
      $("#diffBlock").classList.add("hidden");
    } else {
      banner.classList.add("wrong");
      banner.textContent = "和参考答案有一点出入，看看下面的逐词对比和解析";
      const diffEl = $("#diffContent");
      diffEl.innerHTML = result.diff
        .map((d) => {
          const cls = d.type === "ok" ? "diff-ok" : d.type === "miss" ? "diff-miss" : "diff-extra";
          return `<span class="diff-token ${cls}">${escapeHtml(d.word)}</span>`;
        })
        .join("");
      $("#diffBlock").classList.remove("hidden");
    }

    $("#stdAnswerText").textContent = q.en || q.enRaw || "";
    $("#explanationText").textContent = q.explanation || "（本题无额外文字解析）";
  }

  function handleSubmit() {
    const entry = getActiveEntry();
    if (!entry) return;
    const { unit, q } = entry;
    const key = qKey(unit.id, q.number);

    let userText = "";
    if (state.mode === "typing") {
      userText = $("#answerInput").value.trim();
    } else {
      userText = state.blocksData.picked
        .map((id) => state.blocksData.bank.find((b) => b.id === id)?.text || "")
        .join(" ")
        .trim();
    }

    if (!userText) {
      toast("请先输入或拼出英文句子");
      return;
    }

    const res = evaluateAnswer(userText, q.en);
    recordResult(key, res.correct);
    showFeedback(res, false);
    // 刷新顶部和题号圆点状态而不清空输入
    refreshStatusBadgesOnly();
  }

  function refreshStatusBadgesOnly() {
    const entry = getActiveEntry();
    if (!entry) return;
    const { unit, q } = entry;
    const key = qKey(unit.id, q.number);
    const isMastered = !!state.progress.mastered[key];
    const isWrong = state.progress.wrong[key] && !state.progress.wrong[key].graduated;
    const statusPill = $("#qStatusBadge");
    statusPill.classList.remove("hidden", "mastered", "wrong");
    if (isMastered) {
      statusPill.textContent = "已掌握";
      statusPill.classList.add("mastered");
    } else if (isWrong) {
      statusPill.textContent = "错题本";
      statusPill.classList.add("wrong");
    } else {
      statusPill.classList.add("hidden");
    }
    $("#btnToggleWrong").textContent = isWrong ? "★ 移出错题本" : "☆ 加入错题本";

    const masteredInUnit = unit.questions.filter((x) => state.progress.mastered[qKey(unit.id, x.number)]).length;
    if (!state.queue) {
      $("#currentUnitProgressTag").textContent = `${masteredInUnit} / ${unit.questions.length} 已掌握`;
    }
    const keys = state.queue ? state.queue.keys : unit.questions.map((x) => qKey(unit.id, x.number));
    $$("#qNavBar .q-dot").forEach((dot, idx) => {
      const k = keys[idx];
      dot.classList.toggle("mastered", !!state.progress.mastered[k]);
      dot.classList.toggle("wrong", !!(state.progress.wrong[k] && !state.progress.wrong[k].graduated));
    });
  }

  function speakText(text) {
    if (!("speechSynthesis" in window)) {
      toast("当前浏览器不支持语音朗读");
      return;
    }
    window.speechSynthesis.cancel();
    const clean = splitCandidateAnswers(text)[0] || text;
    const u = new SpeechSynthesisUtterance(clean);
    u.lang = "en-US";
    u.rate = 0.92;
    window.speechSynthesis.speak(u);
  }

  // 右侧笔记抽屉
  function openDrawer() {
    $("#drawerBackdrop").classList.remove("hidden");
    $("#noteDrawer").classList.remove("hidden");
    renderDrawerContent();
  }
  function closeDrawer() {
    $("#drawerBackdrop").classList.add("hidden");
    $("#noteDrawer").classList.add("hidden");
  }
  function renderDrawerContent() {
    const entry = getActiveEntry();
    if (!entry) return;
    const { unit } = entry;
    $("#drawerTitle").textContent = unit.title;
    $$(".drawer-tab").forEach((t) => t.classList.toggle("active", t.dataset.dtab === state.drawerTab));

    const body = $("#drawerBody");
    if (state.drawerTab === "summary") {
      body.textContent = unit.summary || "本期暂无独立要点总结，请切换到「对应系统笔记」查看完整内容。";
    } else {
      const ch = state.noteMap.get(unit.relatedNoteId);
      if (!ch) {
        body.textContent = "未关联到对应系统笔记章节。";
        return;
      }
      body.innerHTML = `<h4 style="margin:0 0 12px;color:var(--primary)">${escapeHtml(ch.title)}</h4>` +
        ch.sections
          .map(
            (sec) => `
              <div class="note-sec">
                <h4>${escapeHtml(sec.heading)}</h4>
                ${sec.paragraphs.map((p) => `<p>${escapeHtml(p)}</p>`).join("")}
              </div>`
          )
          .join("");
    }
  }

  // 系统笔记中心
  function renderNotes() {
    const q = ($("#notesSearch").value || "").trim();
    const nav = $("#notesChapterNav");
    nav.innerHTML = [
      `<button class="chapter-pill ${state.notesFilterChapter === "all" ? "active" : ""}" data-ch="all">全部章节</button>`,
      ...state.notes.map(
        (ch) =>
          `<button class="chapter-pill ${state.notesFilterChapter === ch.id ? "active" : ""}" data-ch="${ch.id}">${escapeHtml(ch.epLabel)}期</button>`
      ),
    ].join("");
    $$("#notesChapterNav .chapter-pill").forEach((b) => {
      b.addEventListener("click", () => {
        state.notesFilterChapter = b.dataset.ch;
        renderNotes();
      });
    });

    const container = $("#notesContainer");
    const ql = q.toLowerCase();
    const cards = [];

    for (const ch of state.notes) {
      if (!q && state.notesFilterChapter !== "all" && ch.id !== state.notesFilterChapter) continue;
      const matchedSections = q
        ? ch.sections.filter(
            (s) =>
              s.heading.toLowerCase().includes(ql) ||
              s.paragraphs.some((p) => p.toLowerCase().includes(ql))
          )
        : ch.sections;
      if (q && matchedSections.length === 0 && !ch.title.toLowerCase().includes(ql)) continue;

      const secToRender = matchedSections.length ? matchedSections : ch.sections;
      const firstUnit = state.units.find((u) => !u.isV2 && u.relatedNoteId === ch.id);

      cards.push(`
        <article class="card note-chapter-card">
          <div class="note-chapter-head">
            <h3>${highlightText(ch.title, q)}</h3>
            ${firstUnit ? `<button class="btn secondary small" data-jump-unit="${firstUnit.id}">去刷对应题目 →</button>` : ""}
          </div>
          ${secToRender
            .map(
              (sec) => `
                <div class="note-sec">
                  <h4>${highlightText(sec.heading, q)}</h4>
                  ${sec.paragraphs.map((p) => `<p>${highlightText(p, q)}</p>`).join("")}
                </div>`
            )
            .join("")}
        </article>
      `);
    }

    container.innerHTML = cards.join("") || `<div class="card empty-state">未搜索到包含「${escapeHtml(q)}」的笔记内容</div>`;
    $$("[data-jump-unit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.queue = null;
        state.currentUnitId = btn.dataset.jumpUnit;
        state.currentQIdx = 0;
        switchView("practice");
      });
    });
  }

  // 错题本 & SRS
  function renderReview() {
    const entries = Object.entries(state.progress.wrong)
      .filter(([k]) => state.qMap.has(k))
      .map(([k, meta]) => ({ key: k, meta, ...state.qMap.get(k) }));

    const active = entries.filter((e) => !e.meta.graduated);
    const due = active.filter((e) => (e.meta.nextReview || 0) <= Date.now());
    const graduated = entries.filter((e) => e.meta.graduated);

    $("#dueCountBtn").textContent = String(due.length);
    $("#wrongCountBtn").textContent = String(active.length);
    $("#btnStartDueReview").disabled = due.length === 0;
    $("#btnStartAllWrong").disabled = active.length === 0;

    $$(".filter-pill").forEach((p) => p.classList.toggle("active", p.dataset.rfilter === state.reviewFilter));

    const targetList = state.reviewFilter === "due" ? due : state.reviewFilter === "graduated" ? graduated : active;
    const listEl = $("#wrongList");

    if (targetList.length === 0) {
      const msg =
        state.reviewFilter === "due"
          ? "今天没有到期需要复习的错题 🎉"
          : state.reviewFilter === "graduated"
          ? "还没有毕业的错题，继续加油！"
          : "错题本空空如也！";
      listEl.innerHTML = `<div class="card empty-state">${msg}</div>`;
      return;
    }

    // 按课程章节顺序分组
    const unitOrder = new Map(state.units.map((u, idx) => [u.id, idx]));
    const groupsMap = new Map();
    for (const item of targetList) {
      if (!groupsMap.has(item.unit.id)) {
        groupsMap.set(item.unit.id, { unit: item.unit, items: [] });
      }
      groupsMap.get(item.unit.id).items.push(item);
    }

    const groups = Array.from(groupsMap.values()).sort(
      (a, b) => (unitOrder.get(a.unit.id) ?? 999) - (unitOrder.get(b.unit.id) ?? 999)
    );

    listEl.innerHTML = groups
      .map((g) => {
        const sortedItems = g.items.sort((a, b) => a.q.number - b.q.number);
        const isCollapsed = state.collapsedWrongGroups.has(g.unit.id);
        const rowsHtml = sortedItems
          .map((item) => {
            const nextDate = new Date(item.meta.nextReview || Date.now()).toLocaleDateString("zh-CN");
            return `
              <div class="wrong-row">
                <div class="wrong-row-main">
                  <div class="wrong-item-zh">
                    <span class="wrong-qnum">第 ${item.q.number} 题</span>
                    ${escapeHtml(item.q.zh)}
                  </div>
                  <div class="wrong-item-en">${escapeHtml(item.q.en)}</div>
                  <div class="wrong-item-meta">
                    错误 ${item.meta.wrongCount || 1} 次 · 连续答对 ${item.meta.streak || 0}/2
                    ${item.meta.graduated ? " · 已毕业" : ` · 下次复习 ${nextDate}`}
                  </div>
                </div>
                <div class="wrong-row-actions">
                  <button class="btn secondary small" data-review-one="${item.key}">重练</button>
                  <button class="btn ghost small" data-del-wrong="${item.key}">移除</button>
                </div>
              </div>
            `;
          })
          .join("");

        return `
          <section class="card wrong-group ${isCollapsed ? "collapsed" : ""}" data-group-id="${g.unit.id}">
            <div class="wrong-group-head" data-toggle-group="${g.unit.id}">
              <div class="wrong-group-title-wrap">
                <span class="wrong-chevron" aria-hidden="true">${isCollapsed ? "▸" : "▾"}</span>
                <span class="tag">${escapeHtml(g.unit.stageName)}</span>
                <h3 class="wrong-group-title">${escapeHtml(g.unit.title)}</h3>
                <span class="tag muted">共 ${sortedItems.length} 题</span>
              </div>
              <div class="wrong-group-actions">
                <button class="btn secondary small" data-review-group="${g.unit.id}">重练本章错题</button>
              </div>
            </div>
            <div class="wrong-group-items">
              ${rowsHtml}
            </div>
          </section>
        `;
      })
      .join("");

    $$("[data-toggle-group]").forEach((head) => {
      head.addEventListener("click", (e) => {
        if (e.target.closest("[data-review-group]")) return;
        const gid = head.dataset.toggleGroup;
        if (state.collapsedWrongGroups.has(gid)) {
          state.collapsedWrongGroups.delete(gid);
        } else {
          state.collapsedWrongGroups.add(gid);
        }
        renderReview();
      });
    });

    $$("[data-review-group]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const gid = btn.dataset.reviewGroup;
        const g = groupsMap.get(gid);
        if (!g) return;
        const keys = g.items.sort((a, b) => a.q.number - b.q.number).map((x) => x.key);
        state.queue = { label: `${g.unit.title} · 错题重练`, keys };
        state.currentQIdx = 0;
        switchView("practice");
      });
    });

    $$("[data-review-one]").forEach((b) => {
      b.addEventListener("click", () => {
        state.queue = { label: "错题单题重练", keys: [b.dataset.reviewOne] };
        state.currentQIdx = 0;
        switchView("practice");
      });
    });
    $$("[data-del-wrong]").forEach((b) => {
      b.addEventListener("click", () => {
        delete state.progress.wrong[b.dataset.delWrong];
        saveProgress();
        refreshGlobalCounters();
        renderReview();
        toast("已从错题本移除");
      });
    });
  }

  // 学习统计
  function renderStats() {
    const totalQ = state.qMap.size;
    const mastered = Object.keys(state.progress.mastered).filter((k) => state.qMap.has(k)).length;
    const st = state.progress.stats;
    const acc = st.attempts > 0 ? Math.round((st.correct / st.attempts) * 100) : 0;
    const todayCount = st.dailyCounts[todayStr()] || 0;

    $("#statMastered").textContent = String(mastered);
    $("#statMasteredSub").textContent = `/ ${totalQ} 题`;
    $("#statAttempts").textContent = String(st.attempts);
    $("#statTodaySub").textContent = `今日 ${todayCount} 题`;
    $("#statAccuracy").textContent = `${acc}%`;
    $("#statStreak").textContent = `${st.streak || 0} 天`;

    const listEl = $("#stageProgressList");
    listEl.innerHTML = STAGE_ORDER.map((stage) => {
      const units = state.units.filter((u) => u.stage === stage.key);
      let sTotal = 0;
      let sMastered = 0;
      for (const u of units) {
        sTotal += u.questions.length;
        sMastered += u.questions.filter((q) => state.progress.mastered[qKey(u.id, q.number)]).length;
      }
      const pct = Math.round((sMastered / Math.max(1, sTotal)) * 100);
      return `
        <div>
          <div class="stage-prog-head">
            <span>${escapeHtml(stage.label)}</span>
            <span>${sMastered} / ${sTotal} (${pct}%)</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style="width:${pct}%"></div>
          </div>
        </div>
      `;
    }).join("");
  }

  function switchView(view) {
    state.view = view;
    $$(".nav-tab").forEach((t) => t.classList.toggle("active", t.dataset.view === view));
    $("#viewPractice").classList.toggle("hidden", view !== "practice");
    $("#viewNotes").classList.toggle("hidden", view !== "notes");
    $("#viewReview").classList.toggle("hidden", view !== "review");
    $("#viewStats").classList.toggle("hidden", view !== "stats");
    renderSidebar();
    if (view === "practice") renderPractice();
    else if (view === "notes") renderNotes();
    else if (view === "review") renderReview();
    else if (view === "stats") renderStats();
  }

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    state.progress.theme = theme;
    $("#btnTheme").textContent = theme === "dark" ? "☀️" : "🌙";
    saveProgress();
  }

  function closeMobileSidebar() {
    $("#sidebar").classList.remove("open");
    $("#sidebarBackdrop").classList.add("hidden");
  }

  function bindEvents() {
    $$(".nav-tab").forEach((t) => t.addEventListener("click", () => switchView(t.dataset.view)));

    $("#btnTheme").addEventListener("click", () => {
      applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
    });

    $("#btnToggleSidebar").addEventListener("click", () => {
      $("#sidebar").classList.add("open");
      $("#sidebarBackdrop").classList.remove("hidden");
    });
    $("#sidebarBackdrop").addEventListener("click", closeMobileSidebar);

    $("#unitSearch").addEventListener("input", renderSidebar);
    $("#notesSearch").addEventListener("input", renderNotes);

    $$(".mode-btn").forEach((b) => {
      b.addEventListener("click", () => {
        state.mode = b.dataset.mode;
        $$(".mode-btn").forEach((x) => x.classList.toggle("active", x.dataset.mode === state.mode));
        $("#typingArea").classList.toggle("hidden", state.mode !== "typing");
        $("#blocksArea").classList.toggle("hidden", state.mode !== "blocks");
      });
    });

    $("#btnToggleHint").addEventListener("click", () => {
      state.showHints = !state.showHints;
      $("#qHints").classList.toggle("hidden", !state.showHints);
      $("#btnToggleHint").textContent = state.showHints ? "🙈 隐藏生词提示" : "💡 显示生词提示";
    });

    $("#btnToggleWrong").addEventListener("click", () => {
      const entry = getActiveEntry();
      if (!entry) return;
      const key = qKey(entry.unit.id, entry.q.number);
      const isWrong = state.progress.wrong[key] && !state.progress.wrong[key].graduated;
      if (isWrong) {
        delete state.progress.wrong[key];
        toast("已移出错题本");
      } else {
        state.progress.wrong[key] = {
          addedAt: Date.now(),
          nextReview: Date.now(),
          stage: 0,
          streak: 0,
          wrongCount: 1,
          graduated: false,
        };
        toast("已加入错题本");
      }
      saveProgress();
      refreshGlobalCounters();
      refreshStatusBadgesOnly();
    });

    $("#btnClearBlocks").addEventListener("click", () => {
      if (!state.blocksData) return;
      state.blocksData.bank.forEach((b) => (b.used = false));
      state.blocksData.picked = [];
      renderBlocks();
    });
    $("#btnShuffleBlocks").addEventListener("click", () => {
      if (!state.blocksData) return;
      state.blocksData.bank.forEach((b) => (b.used = false));
      state.blocksData.picked = [];
      shuffleArray(state.blocksData.bank);
      renderBlocks();
    });

    $("#btnSubmit").addEventListener("click", handleSubmit);
    $("#btnReveal").addEventListener("click", () => showFeedback(null, true));

    $("#btnPrevQ").addEventListener("click", () => {
      if (state.currentQIdx > 0) {
        state.currentQIdx -= 1;
        if (!state.queue) { state.progress.lastQIdx = state.currentQIdx; saveProgress(); }
        renderPractice();
      }
    });
    $("#btnNextQ").addEventListener("click", () => {
      if (state.currentQIdx < getActiveListLength() - 1) {
        state.currentQIdx += 1;
        if (!state.queue) { state.progress.lastQIdx = state.currentQIdx; saveProgress(); }
        renderPractice();
      }
    });

    $("#btnSpeak").addEventListener("click", () => {
      const entry = getActiveEntry();
      if (entry) speakText(entry.q.en);
    });

    $("#btnMarkMastered").addEventListener("click", () => {
      const entry = getActiveEntry();
      if (!entry) return;
      const key = qKey(entry.unit.id, entry.q.number);
      state.progress.mastered[key] = true;
      if (state.progress.wrong[key]) {
        state.progress.wrong[key].graduated = true;
      }
      saveProgress();
      refreshGlobalCounters();
      refreshStatusBadgesOnly();
      toast("已标为掌握 ✓");
    });

    $("#btnExitQueue").addEventListener("click", () => {
      state.queue = null;
      state.currentQIdx = Math.min(state.progress.lastQIdx || 0, getActiveListLength() - 1);
      renderPractice();
      renderSidebar();
    });

    $("#btnOpenDrawer").addEventListener("click", openDrawer);
    $("#btnCloseDrawer").addEventListener("click", closeDrawer);
    $("#drawerBackdrop").addEventListener("click", closeDrawer);
    $$(".drawer-tab").forEach((t) => {
      t.addEventListener("click", () => {
        state.drawerTab = t.dataset.dtab;
        renderDrawerContent();
      });
    });

    // 快捷键
    $("#answerInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        if (state.currentQIdx < getActiveListLength() - 1) {
          state.currentQIdx += 1;
          renderPractice();
        }
      } else if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    });

    // 错题本筛选 & 启动复习
    $$(".filter-pill").forEach((p) => {
      p.addEventListener("click", () => {
        state.reviewFilter = p.dataset.rfilter;
        renderReview();
      });
    });
    $("#btnStartDueReview").addEventListener("click", () => {
      const keys = Object.entries(state.progress.wrong)
        .filter(([k, v]) => state.qMap.has(k) && !v.graduated && (v.nextReview || 0) <= Date.now())
        .map(([k]) => k);
      if (!keys.length) return;
      state.queue = { label: "今日到期错题复习", keys };
      state.currentQIdx = 0;
      switchView("practice");
    });
    $("#btnStartAllWrong").addEventListener("click", () => {
      const keys = Object.entries(state.progress.wrong)
        .filter(([k, v]) => state.qMap.has(k) && !v.graduated)
        .map(([k]) => k);
      if (!keys.length) return;
      state.queue = { label: "全部错题强化重练", keys };
      state.currentQIdx = 0;
      switchView("practice");
    });

    // 备份导入导出
    $("#btnExportData").addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(state.progress, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `langyexuan-grammar-backup-${todayStr()}.json`;
      a.click();
      URL.revokeObjectURL(url);
      toast("已导出学习记录 JSON");
    });
    $("#inputImportData").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const text = await file.text();
        const data = JSON.parse(text);
        if (typeof data !== "object" || !data) throw new Error("格式无效");
        state.progress = {
          ...defaultProgress(),
          ...data,
          stats: { ...defaultProgress().stats, ...(data.stats || {}) },
        };
        saveProgress();
        applyTheme(state.progress.theme || "light");
        refreshGlobalCounters();
        renderStats();
        toast("学习记录导入成功！");
      } catch {
        toast("导入失败：请确认选择的是有效的备份 JSON 文件");
      } finally {
        e.target.value = "";
      }
    });
    $("#btnResetData").addEventListener("click", () => {
      if (!confirm("确定要清空所有本地学习记录和错题本吗？此操作不可撤销。")) return;
      state.progress = defaultProgress();
      saveProgress();
      refreshGlobalCounters();
      renderStats();
      toast("已清空本地记录");
    });
  }

  // ========== AI 语法私教模块 ==========
  function renderSimpleMarkdown(md) {
    let html = escapeHtml(md || "");
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    html = html.replace(/\n/g, "<br />");
    return html;
  }

  function getCurrentUserDraft() {
    if (state.mode === "typing") {
      return ($("#answerInput")?.value || "").trim();
    }
    if (state.blocksData && state.blocksData.picked.length) {
      return state.blocksData.picked
        .map((id) => state.blocksData.bank.find((b) => b.id === id)?.text || "")
        .join(" ")
        .trim();
    }
    return "";
  }

  function buildAIContextText() {
    const entry = getActiveEntry();
    if (!entry) return "";
    const { unit, q } = entry;
    const draft = getCurrentUserDraft();
    const lines = [
      `【课程单元】${unit.title}（${unit.stageName}）`,
      `【题号】第 ${q.number} 题`,
      `【中文原句】${q.zh}`,
    ];
    if (q.hints) lines.push(`【生词提示】${q.hints}`);
    lines.push(`【我的当前作答】${draft || "（尚未填写）"}`);
    lines.push(`【参考标准答案】${q.en || q.enRaw || ""}`);
    if (q.explanation) lines.push(`【原版解析】${q.explanation}`);
    if (unit.summary) lines.push(`【本期要点摘要】${unit.summary.slice(0, 600)}`);
    return lines.join("\n");
  }

  function updateAIBadge() {
    const badge = $("#aiModelBadge");
    if (!badge) return;
    if (state.aiConfig.apiKey && state.aiConfig.baseUrl) {
      badge.textContent = state.aiConfig.model || "已配置";
      badge.classList.remove("muted");
    } else {
      badge.textContent = "未配置 API";
      badge.classList.add("muted");
    }
  }

  function renderAIPanel() {
    updateAIBadge();
    const panel = $("#aiTutorPanel");
    if (!panel) return;
    panel.classList.toggle("hidden", !state.aiPanelOpen);
    if (!state.aiPanelOpen) return;

    const entry = getActiveEntry();
    if (!entry) return;
    const key = qKey(entry.unit.id, entry.q.number);
    const msgs = state.aiChats.get(key) || [];
    const box = $("#aiMessages");

    if (!msgs.length) {
      box.innerHTML = `<div class="ai-empty">可以直接点上方快捷提问，或在下方输入你的疑问。<br />AI 会自动结合这道题的中文原句、你的作答和浪叶轩原版解析来回答。</div>`;
      return;
    }

    box.innerHTML = msgs
      .map((m) => {
        const cls = m.isError ? "error" : m.role === "user" ? "user" : "assistant";
        const body = m.role === "user" ? escapeHtml(m.content) : renderSimpleMarkdown(m.content || "思考中…");
        return `<div class="ai-msg ${cls}">${body}</div>`;
      })
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  function toggleAIPanel(forceOpen) {
    state.aiPanelOpen = typeof forceOpen === "boolean" ? forceOpen : !state.aiPanelOpen;
    renderAIPanel();
    if (state.aiPanelOpen) {
      setTimeout(() => {
        $("#aiTutorPanel")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        $("#aiInput")?.focus();
      }, 60);
    }
  }

  function openAIConfigModal() {
    const cfg = state.aiConfig;
    $("#aiBaseUrl").value = cfg.baseUrl || "";
    $("#aiApiKey").value = cfg.apiKey || "";
    $("#aiModel").value = cfg.model || "";
    $$(".preset-btn").forEach((b) => b.classList.toggle("active", b.dataset.preset === cfg.preset));
    $("#aiConfigBackdrop").classList.remove("hidden");
    $("#aiConfigModal").classList.remove("hidden");
  }

  function closeAIConfigModal() {
    $("#aiConfigBackdrop").classList.add("hidden");
    $("#aiConfigModal").classList.add("hidden");
  }

  async function sendAIQuestion(userPrompt) {
    const prompt = (userPrompt || "").trim();
    if (!prompt) return;
    if (state.aiBusy) {
      toast("AI 正在回复上一条，请稍等…");
      return;
    }

    const entry = getActiveEntry();
    if (!entry) return;
    const key = qKey(entry.unit.id, entry.q.number);

    if (!state.aiConfig.apiKey || !state.aiConfig.baseUrl) {
      toast("请先配置 API Key，或点「复制上下文」粘到外部 AI");
      openAIConfigModal();
      return;
    }

    state.aiPanelOpen = true;
    const msgs = state.aiChats.get(key) || [];
    msgs.push({ role: "user", content: prompt });
    const assistantMsg = { role: "assistant", content: "" };
    msgs.push(assistantMsg);
    state.aiChats.set(key, msgs);
    renderAIPanel();

    state.aiBusy = true;
    $("#btnAISend").disabled = true;
    $("#btnAISend").textContent = "思考中…";

    const systemPrompt =
      "你是温和、耐心、表达通俗的英语语法私教，正在辅导零基础/基础薄弱的同学刷《温州浪叶轩主语法 1-50 期》。" +
      "请全程用简体中文回答，先直接给明确结论，再结合「一句一谓」等核心规则用大白话讲透，尽量简短好读。\n\n" +
      "以下是当前题目与学生的作答信息：\n" +
      buildAIContextText();

    const apiMessages = [
      { role: "system", content: systemPrompt },
      ...msgs.slice(0, -1).filter((m) => !m.isError).map((m) => ({ role: m.role, content: m.content })),
    ];

    const endpoint = `${state.aiConfig.baseUrl.replace(/\/+$/, "")}/chat/completions`;

    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${state.aiConfig.apiKey.trim()}`,
        },
        body: JSON.stringify({
          model: (state.aiConfig.model || "Qwen/Qwen2.5-7B-Instruct").trim(),
          messages: apiMessages,
          temperature: 0.4,
          stream: true,
        }),
      });

      if (!resp.ok) {
        const errText = await resp.text().catch(() => "");
        throw new Error(`HTTP ${resp.status}${errText ? "：" + errText.slice(0, 200) : ""}`);
      }

      const contentType = resp.headers.get("content-type") || "";
      if (contentType.includes("text/event-stream") && resp.body) {
        const reader = resp.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buf = "";
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const lines = buf.split("\n");
          buf = lines.pop() || "";
          for (const rawLine of lines) {
            const line = rawLine.trim();
            if (!line.startsWith("data:")) continue;
            const payload = line.slice(5).trim();
            if (payload === "[DONE]") continue;
            try {
              const json = JSON.parse(payload);
              const delta = json.choices?.[0]?.delta?.content || "";
              if (delta) {
                assistantMsg.content += delta;
                renderAIPanel();
              }
            } catch {
              // 忽略分片非 JSON 行
            }
          }
        }
        if (!assistantMsg.content) assistantMsg.content = "（接口未返回文本内容）";
      } else {
        const data = await resp.json();
        assistantMsg.content = data.choices?.[0]?.message?.content || "（接口未返回文本内容）";
      }
      renderAIPanel();
    } catch (err) {
      assistantMsg.isError = true;
      assistantMsg.content = `请求失败：${err.message}\n提示：请点击右上角「⚙️ 配置 API」检查 Base URL、API Key（注意前缀通常为 sk-）和模型名是否正确。`;
      renderAIPanel();
    } finally {
      state.aiBusy = false;
      $("#btnAISend").disabled = false;
      $("#btnAISend").textContent = "发送";
    }
  }

  function bindAIEvents() {
    $("#btnAskAI").addEventListener("click", () => toggleAIPanel());
    $("#btnAskAIFromFeedback").addEventListener("click", () => toggleAIPanel(true));
    $("#btnAIClose").addEventListener("click", () => toggleAIPanel(false));

    $("#btnAIClear").addEventListener("click", () => {
      const entry = getActiveEntry();
      if (!entry) return;
      state.aiChats.delete(qKey(entry.unit.id, entry.q.number));
      renderAIPanel();
      toast("已清空本题对话");
    });

    $("#btnAICopyCtx").addEventListener("click", async () => {
      const text = buildAIContextText() + "\n\n请用大白话帮我看看我这样写对不对，并解释本题核心语法。";
      try {
        await navigator.clipboard.writeText(text);
        toast("已复制完整题干上下文，可直接粘到外部 AI");
      } catch {
        toast("复制失败，请检查浏览器剪贴板权限");
      }
    });

    $$(".ai-quick-chip").forEach((chip) => {
      chip.addEventListener("click", () => sendAIQuestion(chip.dataset.prompt));
    });

    $("#btnAISend").addEventListener("click", () => {
      const input = $("#aiInput");
      const val = input.value.trim();
      if (!val) return;
      input.value = "";
      sendAIQuestion(val);
    });
    $("#aiInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        const val = e.target.value.trim();
        if (!val) return;
        e.target.value = "";
        sendAIQuestion(val);
      }
    });

    // 配置弹窗
    $("#btnAIConfig").addEventListener("click", openAIConfigModal);
    $("#btnCloseAIConfig").addEventListener("click", closeAIConfigModal);
    $("#btnCancelAIConfig").addEventListener("click", closeAIConfigModal);
    $("#aiConfigBackdrop").addEventListener("click", closeAIConfigModal);

    $$(".preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = btn.dataset.preset;
        $$(".preset-btn").forEach((b) => b.classList.toggle("active", b === btn));
        const info = AI_PRESETS[p];
        if (info && p !== "custom") {
          $("#aiBaseUrl").value = info.baseUrl;
          $("#aiModel").value = info.model;
        }
        state.aiConfig.preset = p;
      });
    });

    $("#btnSaveAIConfig").addEventListener("click", () => {
      const activePreset = $(".preset-btn.active")?.dataset.preset || "custom";
      state.aiConfig = {
        preset: activePreset,
        baseUrl: $("#aiBaseUrl").value.trim(),
        apiKey: $("#aiApiKey").value.trim(),
        model: $("#aiModel").value.trim(),
      };
      saveAIConfig();
      updateAIBadge();
      closeAIConfigModal();
      toast("AI 配置已保存到当前浏览器");
    });

    $("#btnClearAIConfig").addEventListener("click", () => {
      state.aiConfig = defaultAIConfig();
      localStorage.removeItem(AI_CONFIG_KEY);
      updateAIBadge();
      closeAIConfigModal();
      toast("已清除 API Key");
    });
  }

  async function init() {
    applyTheme(state.progress.theme || "light");
    bindEvents();
    bindAIEvents();

    try {
      const [notesRes, exRes] = await Promise.all([
        fetch("./data/notes.json"),
        fetch("./data/exercises.json"),
      ]);
      if (!notesRes.ok || !exRes.ok) throw new Error("数据加载失败");
      const notes = await notesRes.json();
      const exData = await exRes.json();

      state.notes = notes;
      state.units = exData.units || [];
      for (const ch of state.notes) state.noteMap.set(ch.id, ch);
      for (const u of state.units) {
        state.unitMap.set(u.id, u);
        for (const q of u.questions) {
          state.qMap.set(qKey(u.id, q.number), { unit: u, q });
        }
      }

      if (state.progress.lastUnitId && state.unitMap.has(state.progress.lastUnitId)) {
        state.currentUnitId = state.progress.lastUnitId;
        state.currentQIdx = Math.min(state.progress.lastQIdx || 0, state.unitMap.get(state.currentUnitId).questions.length - 1);
      } else if (state.units.length) {
        state.currentUnitId = state.units[0].id;
        state.currentQIdx = 0;
      }

      $("#loadingView").classList.add("hidden");
      refreshGlobalCounters();
      switchView("practice");
    } catch (err) {
      $("#loadingView").innerHTML = `<p style="color:var(--danger);font-weight:700">加载题库失败：${escapeHtml(err.message)}</p><p class="muted-text">请确认通过 HTTP 服务或 GitHub Pages 访问本页面（双击本地 HTML 会因浏览器限制无法读取 JSON）。</p>`;
    }
  }

  init();
})();
