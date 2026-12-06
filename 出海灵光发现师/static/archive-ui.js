/* 档案馆导航、历史卷宗、收藏与显示设置。 */
(() => {
  "use strict";
  const KEY = "silk-road.archive.v1";
  const SETTINGS_KEY = "silk-road.settings.v1";
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  const notify = (text) => document.dispatchEvent(new CustomEvent("archive:toast", { detail: text }));
  let currentId = "";
  let items = read(KEY, []);
  let settings = Object.assign({ reduceMotion: false, compact: false }, read(SETTINGS_KEY, {}));

  function read(key, fallback) {
    try { return JSON.parse(localStorage.getItem(key)) || fallback; } catch (_) { return fallback; }
  }
  function persist() {
    try { localStorage.setItem(KEY, JSON.stringify(items.slice(0, 16))); } catch (_) { /* 隐私模式下仅保留本次会话 */ }
    renderRecent();
  }
  function saveSettings() {
    try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch (_) { /* ignore */ }
  }
  function titleFrom(text) {
    const clean = String(text || "未命名研究").replace(/\s+/g, " ").trim();
    return clean.length > 36 ? `${clean.slice(0, 35)}…` : clean;
  }
  function timeLabel(item) {
    if (!item.createdAt) return "本地卷宗";
    const date = new Date(item.createdAt);
    if (!Number.isNaN(date.getTime())) {
      return new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false })
        .format(date).replace(/[\/]/g, "-").replace(",", " ");
    }
    return String(item.createdAt).slice(5, 16).replace("T", " ");
  }
  function setSaving(label = "已保存到本地档案") {
    $("#autosave-status").textContent = "正在归档…";
    clearTimeout(setSaving.timer);
    setSaving.timer = setTimeout(() => { $("#autosave-status").textContent = label; }, 420);
  }

  function renderRecent() {
    items = items.slice(0, 16);
    $("#nav-research-count").textContent = String(items.length);
    $("#draft-number").textContent = `DRAFT-${String(items.length + 1).padStart(3, "0")}`;
    const empty = `<div class="recent-empty"><span class="mini-seal">空</span><p>还没有研究卷宗。<br>完成一次分析后会自动归档。</p></div>`;
    $("#home-recent-main").innerHTML = items.length ? items.slice(0, 2).map((item) => recentRow(item, true)).join("") : empty;
    $("#home-recent-list").innerHTML = items.length ? items.slice(0, 4).map((item) => recentRow(item, false)).join("") : empty;
    updateFavorite();
  }

  function recentRow(item, detailed) {
    return `<article class="recent-row${detailed ? " detailed" : ""}">
      <button class="recent-open" data-open-id="${esc(item.id)}" type="button">
        <span class="recent-market">${esc(item.market || "—")}</span>
        <span class="recent-copy"><strong>${esc(item.title)}</strong><small>${esc(timeLabel(item))} · ${item.report ? "报告已盖印" : "研究草稿"}</small></span>
        <svg><use href="#i-arrow"/></svg>
      </button>
      <button class="recent-fav${item.favorite ? " active" : ""}" data-favorite-id="${esc(item.id)}" type="button" aria-label="收藏或取消收藏"><svg><use href="#i-star"/></svg></button>
    </article>`;
  }

  function openItem(id) {
    const item = items.find((entry) => entry.id === id);
    if (!item) return;
    closeModal();
    closeDrawers();
    if (item.report) {
      document.dispatchEvent(new CustomEvent("archive:open-report", { detail: item }));
    } else {
      document.dispatchEvent(new CustomEvent("archive:load", { detail: item }));
      notify("已载入这份研究的原文，可修改后重新分析。");
    }
  }

  function toggleFavorite(id) {
    const item = items.find((entry) => entry.id === id);
    if (!item) return;
    item.favorite = !item.favorite;
    persist();
    setSaving(item.favorite ? "已收藏此卷宗" : "已取消收藏");
    if (!$("#archive-modal").classList.contains("hidden")) openCollection(currentCollection);
  }

  function updateFavorite() {
    const current = items.find((entry) => entry.id === currentId);
    $("#favorite-btn").classList.toggle("active", Boolean(current && current.favorite));
    $("#favorite-btn").title = current && current.favorite ? "取消收藏" : "收藏当前研究";
  }

  let currentCollection = "research";
  function openCollection(kind) {
    currentCollection = kind;
    const config = {
      research: ["我的研究", "本地保存的卷宗与正在研究的材料。", items],
      history: ["历史报告", "打开已经盖印的出海机会报告。", items.filter((item) => item.report)],
      favorites: ["收藏", "你单独标记的重要研究。", items.filter((item) => item.favorite)]
    }[kind] || ["我的研究", "", items];
    $("#modal-title").textContent = config[0];
    $("#modal-subtitle").textContent = config[1];
    const list = config[2];
    $("#modal-body").innerHTML = list.length ? `<div class="collection-head"><span>卷宗</span><span>市场</span><span>状态</span><span>操作</span></div><div class="collection-list">${list.map((item) => `
      <article class="collection-row">
        <button class="collection-title" data-open-id="${esc(item.id)}" type="button"><strong>${esc(item.title)}</strong><small>${esc(item.id)} · ${esc(timeLabel(item))}</small></button>
        <span>${esc(item.market || "—")}</span><span class="collection-status${item.report ? " done" : ""}">${item.report ? "已盖印" : "草稿"}</span>
        <div><button data-open-id="${esc(item.id)}" type="button">${item.report ? "打开报告" : "载入原文"}</button><button class="star${item.favorite ? " active" : ""}" data-favorite-id="${esc(item.id)}" type="button" aria-label="收藏"><svg><use href="#i-star"/></svg></button></div>
      </article>`).join("")}</div>` : `<div class="modal-empty"><span class="empty-seal">空</span><h3>这个分类还没有卷宗</h3><p>完成研究后可在这里找到报告；点击星标即可加入收藏。</p><button class="primary-btn" data-nav="new" type="button">新建研究</button></div>`;
    $("#archive-modal").classList.remove("hidden");
    document.body.classList.add("modal-open");
    $$("[data-nav]").forEach((button) => button.classList.toggle("active", button.dataset.nav === kind && button.classList.contains("nav-item")));
  }

  function openSettings() {
    currentCollection = "settings";
    $("#modal-title").textContent = "档案馆设置";
    $("#modal-subtitle").textContent = "设置只影响显示方式，不改变 Agent 判断和分析结果。";
    $("#modal-body").innerHTML = `<div class="settings-list">
      <label><span><strong>减少动态效果</strong><small>收起角色循环动作与卡片过渡，适合专注阅读。</small></span><input id="setting-motion" type="checkbox" ${settings.reduceMotion ? "checked" : ""}><i></i></label>
      <label><span><strong>紧凑研究卡片</strong><small>缩小判断卡间距，在同一屏查看更多信息。</small></span><input id="setting-compact" type="checkbox" ${settings.compact ? "checked" : ""}><i></i></label>
      <div class="settings-note"><svg><use href="#i-check"/></svg><p>卷宗、报告和收藏仅保存在当前浏览器。离线预览同样可用，不会上传账户信息。</p></div>
    </div>`;
    $("#archive-modal").classList.remove("hidden");
    document.body.classList.add("modal-open");
    $("#setting-motion").addEventListener("change", (event) => applySetting("reduceMotion", event.target.checked));
    $("#setting-compact").addEventListener("change", (event) => applySetting("compact", event.target.checked));
  }

  function applySetting(key, value) {
    settings[key] = value;
    document.body.classList.toggle("reduce-motion", settings.reduceMotion);
    document.body.classList.toggle("compact-cards", settings.compact);
    saveSettings();
    setSaving("显示设置已保存");
  }
  function closeModal() {
    $("#archive-modal").classList.add("hidden");
    document.body.classList.remove("modal-open");
    $$(".nav-item").forEach((button) => button.classList.toggle("active", button.dataset.nav === "new"));
  }
  function closeDrawers() { document.body.classList.remove("sidebar-open", "context-open"); }

  document.addEventListener("click", (event) => {
    const agentTab = event.target.closest("[data-agent-tab]");
    if (agentTab) {
      const desks = $(".agent-desks");
      desks.dataset.active = agentTab.dataset.agentTab;
      $$("[data-agent-tab]").forEach((button) => button.classList.toggle("active", button === agentTab));
    }
    const nav = event.target.closest("[data-nav]");
    if (nav) {
      const kind = nav.dataset.nav;
      closeDrawers();
      if (kind === "new") {
        closeModal();
        document.dispatchEvent(new CustomEvent("archive:new"));
        $$(".nav-item").forEach((button) => button.classList.toggle("active", button.dataset.nav === "new"));
      } else if (kind === "topics" || kind === "shop") {
        closeModal();
        closeDrawers();
        document.dispatchEvent(new CustomEvent("archive:inspiration", { detail: kind }));
        $$(".nav-item").forEach((button) => button.classList.toggle("active", button.dataset.nav === kind));
      } else if (kind === "settings") openSettings();
      else openCollection(kind);
    }
    const open = event.target.closest("[data-open-id]");
    if (open) openItem(open.dataset.openId);
    const favorite = event.target.closest("[data-favorite-id]");
    if (favorite) toggleFavorite(favorite.dataset.favoriteId);
  });

  $("#favorite-btn").addEventListener("click", () => currentId ? toggleFavorite(currentId) : notify("还没有可收藏的当前研究。"));
  $("#modal-close").addEventListener("click", closeModal);
  $("#archive-modal").addEventListener("click", (event) => { if (event.target.id === "archive-modal") closeModal(); });
  $("#menu-btn").addEventListener("click", () => { document.body.classList.toggle("sidebar-open"); document.body.classList.remove("context-open"); });
  $("#context-btn").addEventListener("click", () => { document.body.classList.toggle("context-open"); document.body.classList.remove("sidebar-open"); });
  $("#drawer-scrim").addEventListener("click", closeDrawers);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { closeModal(); closeDrawers(); }
    if (event.key.toLowerCase() === "n" && !event.metaKey && !event.ctrlKey && !event.altKey && !event.target.matches("input,textarea,select")) {
      event.preventDefault();
      closeModal();
      closeDrawers();
      document.dispatchEvent(new CustomEvent("archive:new"));
    }
  });

  document.addEventListener("archive:mission", (event) => {
    const detail = event.detail;
    const id = detail.missionId;
    currentId = id;
    const previous = items.find((item) => item.id === id);
    const item = Object.assign(previous || {}, {
      id, title: titleFrom(detail.text), sourceText: detail.text, paragraphs: detail.paragraphs || [],
      market: detail.market, mode: detail.mode, depth: detail.depth || "standard",
      sourceFile: detail.sourceFile || null, createdAt: previous?.createdAt || new Date().toISOString(), status: "running"
    });
    items = [item, ...items.filter((entry) => entry.id !== id)];
    persist();
    setSaving();
    updateFavorite();
  });
  document.addEventListener("archive:report", (event) => {
    const report = event.detail;
    const item = items.find((entry) => entry.id === report.missionId) || { id: report.missionId, title: report.headline, market: report.market, createdAt: new Date().toISOString() };
    item.report = report;
    item.status = "done";
    items = [item, ...items.filter((entry) => entry.id !== item.id)];
    persist();
    setSaving("报告已盖印并归档");
  });
  document.addEventListener("archive:view", (event) => {
    if (event.detail === "landing") {
      currentId = "";
      $$(".nav-item").forEach((button) => button.classList.toggle("active", button.dataset.nav === "new"));
    }
    updateFavorite();
  });

  document.body.classList.toggle("reduce-motion", settings.reduceMotion);
  document.body.classList.toggle("compact-cards", settings.compact);
  renderRecent();
})();
