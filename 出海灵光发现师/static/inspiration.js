/* 灵感库 / 灵感商店 / 积分 / 反馈 / 埋点 */
(() => {
  "use strict";
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
  const PREVIEW_PORT = new URLSearchParams(location.search).get("_port")
    || (location.port === "16000" ? "8000" : "");
  const apiUrl = (path) => PREVIEW_PORT ? `${path}${path.includes("?") ? "&" : "?"}_port=${PREVIEW_PORT}` : path;
  const uid = localStorage.getItem("silk-road.uid") || "U-DEMO";
  localStorage.setItem("silk-road.uid", uid);
  const offline = Boolean(window.__STANDALONE__);
  const notify = (msg) => document.dispatchEvent(new CustomEvent("archive:toast", { detail: msg }));

  const MARKETS = ["日本", "美国", "英国", "德国", "法国", "韩国", "东南亚"];
  const CATEGORIES = ["研究洞察", "创意方案", "内容脚本", "文化分析", "其他"];

  const state = {
    channel: "zhihu", view: "topics",
    filters: { q: "", market: "", lang: "", sort: "latest", category: "", shopSort: "recommended", maxPrice: "" },
    topics: [], products: [], points: null, detail: null,
    editorCover: "gold", publishDismissed: false, daily: null, feedbackOpen: false
  };

  /* ------------------------------------------------ 本地离线数据（仅 file:// 预览） */
  const FALLBACK_TOPICS = [
    {
      id: "T-ZH-001", channel: "zhihu", title: "如果给蜀军提供不限量的方便面，诸葛亮能否击败曹魏？",
      summary: "火锅配奶茶的高赞回答：不推演战略，用第一人称故事讲方便面进入三国后各路人马的反应。",
      keywords: ["三国", "方便面", "历史脑洞", "跨文化叙事"], source_name: "知乎",
      source_url: "https://www.zhihu.com/search?type=content&q=如果给蜀军提供不限量的方便面",
      market: "日本", lang: "zh", heat: null, heat_note: "",
      badge: "今日推荐", updated_at: "2026-12-06 09:20:00", favorite: false,
      body: "说起来我是个有钱人，如果用我所拥有的东西衡量的话。我有很多方便面，各种口味的都有。\n\n我的方便面没有牌子，就叫方便面，因为在另一个平行世界的三国时期，只有我能给他们提供方便面。\n\n曹操不信我，诸葛亮与关羽却很买账。后来方便面成了军粮，也成了成都的日常。"
    },
    {
      id: "T-OS-001", channel: "overseas", title: "日本年轻人重新讨论“居場所”（属于自己的地方）",
      summary: "在日文社区里，“居場所”被用来讨论咖啡馆、共享空间和不用消费也能停留的角落。",
      keywords: ["居場所", "third place"], source_name: "Reddit r/japanlife",
      source_url: "https://www.reddit.com/r/japanlife/", market: "日本", lang: "ja",
      heat: null, heat_note: "", badge: "趋势线索",
      updated_at: "2026-12-06 07:50:00", favorite: false,
      body: "キーワード：居場所、サードプレイス。讨论集中在城市孤独感与低成本社交空间。"
    }
  ];
  const FALLBACK_PRODUCTS = [
    {
      id: "P-1001", title: "《三国方便面》跨文化叙事拆解", intro: "把一个高赞历史脑洞拆成可复用的跨文化叙事模板。",
      category: "文化分析", cover: "gold", price: 120, stock: 5, sales: 0, rating: null, status: "approved",
      creator_name: "档案馆示例作者", purchased: false, own: false, bodyPreview: "",
      body: "日常物 + 熟悉人物 + 反常识冲突，是这个故事能被复述的三个支点。"
    },
    {
      id: "P-1002", title: "把中国县城故事讲给日本年轻人的 7 个切口", intro: "7 个可直接用于选题会的切口。",
      category: "研究洞察", cover: "red", price: 90, stock: 10, sales: 0, rating: 4.8, status: "approved",
      creator_name: "档案馆示例作者", purchased: false, own: false, bodyPreview: "",
      body: "地方小店的主理人身份、不表演的日常劳动、小城青年与返乡……"
    }
  ];
  const LOCAL_KEY = "silk-road.lib.v1";
  const localState = () => {
    try { return JSON.parse(localStorage.getItem(LOCAL_KEY)) || { points: 420, purchases: [], products: [], feedback: [] }; }
    catch (_) { return { points: 420, purchases: [], products: [], feedback: [] }; }
  };
  const saveLocal = (value) => localStorage.setItem(LOCAL_KEY, JSON.stringify(value));

  /* ------------------------------------------------ 请求与埋点 */
  async function api(path, options = {}) {
    if (offline) throw new Error("offline");
    const res = await fetch(apiUrl(path), Object.assign({
      headers: Object.assign({ "X-User": uid, "Content-Type": "application/json" }, options.headers || {})
    }, options));
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "请求失败");
    return data;
  }

  function track(name, meta = {}) {
    if (offline) return;
    try {
      fetch(apiUrl("/api/events"), {
        method: "POST", headers: { "Content-Type": "application/json", "X-User": uid },
        body: JSON.stringify({ name, page: document.body.dataset.view || "landing", meta })
      });
    } catch (_) { /* 埋点失败不影响主流程 */ }
  }

  async function refreshMe() {
    let data;
    if (offline) {
      const local = localState();
      data = { points: local.points, products: local.products, purchases: local.purchases,
        earnings: local.products.reduce((sum, p) => sum + (p.earned || 0), 0) };
    } else {
      try { data = await api("/api/me"); } catch (_) { return; }
    }
    state.points = data.points;
    $("#library-points").textContent = data.points;
    $("#user-points").textContent = `积分 ${data.points}`;
    return data;
  }

  /* ------------------------------------------------ 视图 */
  function openLibrary(view = "topics", channel) {
    state.view = view === "shop" ? "shop" : "topics";
    const isShop = state.view === "shop";
    document.body.dataset.view = "inspiration";
    $("#landing").classList.add("hidden");
    $("#workspace").classList.add("hidden");
    $("#inspiration").classList.remove("hidden");
    $("#context-workspace").classList.add("hidden");
    $("#context-home").classList.remove("hidden");
    document.body.classList.remove("sidebar-open", "context-open");
    $("#topbar-eyebrow").textContent = isShop ? "灵感商店 / 原创市场" : "热门话题 / 内容发现";
    $("#topbar-title").textContent = isShop ? "灵感商店" : "热门话题";
    $("#lib-kicker").textContent = isShop ? "INSPIRATION SHOP" : "DISCOVERY";
    $("#lib-kicker-cn").textContent = isShop ? "原创灵感市场" : "热门话题";
    $("#lib-title").textContent = isShop ? "灵感商店" : "热门话题";
    $("#lib-sub").textContent = isShop
      ? "用积分购买其他研究员的原创灵感，也可以发布自己的方案赚取积分。"
      : "看看国内外正在讨论什么，选一个方向交给张骞和班超。";
    $("#inspiration-tabs").classList.toggle("hidden", isShop);
    $("#ws-mission").innerHTML = "";
    $$(".nav-item").forEach((button) => button.classList.toggle("active", button.dataset.nav === (isShop ? "shop" : "topics")));
    switchChannel(isShop ? "shop" : (channel || (state.channel === "shop" ? "zhihu" : state.channel) || "zhihu"));
    window.scrollTo({ top: 0, behavior: "smooth" });
    track("inspiration_view", { channel: isShop ? "shop" : state.channel });
    refreshMe();
  }

  function switchChannel(channel) {
    state.channel = channel;
    $$("#inspiration-tabs [data-channel]").forEach((b) => b.classList.toggle("active", b.dataset.channel === channel));
    renderFilters();
    loadChannel();
  }

  function renderFilters() {
    const bar = $("#channel-bar");
    if (state.channel === "zhihu") {
      bar.innerHTML = `<div class="bar-right"><button id="submit-topic-btn" type="button">提交我发现的知乎话题</button></div>`;
    } else if (state.channel === "overseas") {
      const markets = ['<option value="">全部市场</option>', ...MARKETS.map((m) => `<option value="${esc(m)}" ${state.filters.market === m ? "selected" : ""}>${esc(m)}</option>`)].join("");
      const langs = ["", "en", "ja", "ko", "fr", "de"].map((l) => `<option value="${l}" ${state.filters.lang === l ? "selected" : ""}>${l ? l.toUpperCase() : "全部语言"}</option>`).join("");
      bar.innerHTML = `<span class="filter-label">筛选</span><select id="filter-market">${markets}</select><select id="filter-lang">${langs}</select><select id="filter-sort"><option value="latest" ${state.filters.sort === "latest" ? "selected" : ""}>最新更新</option><option value="recommended" ${state.filters.sort === "recommended" ? "selected" : ""}>推荐优先</option></select><div class="bar-right"><button id="refresh-overseas" type="button">刷新</button></div>`;
    } else {
      const cats = ['<option value="">全部分类</option>', ...CATEGORIES.map((c) => `<option value="${esc(c)}" ${state.filters.category === c ? "selected" : ""}>${esc(c)}</option>`)].join("");
      bar.innerHTML = `<span class="filter-label">筛选</span><select id="shop-category">${cats}</select><select id="shop-sort"><option value="recommended" ${state.filters.shopSort === "recommended" ? "selected" : ""}>推荐</option><option value="sales" ${state.filters.shopSort === "sales" ? "selected" : ""}>销量</option><option value="newest" ${state.filters.shopSort === "newest" ? "selected" : ""}>最新发布</option><option value="rating" ${state.filters.shopSort === "rating" ? "selected" : ""}>高评价</option><option value="price_asc" ${state.filters.shopSort === "price_asc" ? "selected" : ""}>价格从低到高</option></select><input id="shop-price" type="number" min="0" placeholder="最高积分" value="${esc(state.filters.maxPrice)}" style="width:86px" /><div class="bar-right"><button class="primary" id="publish-new" type="button">发布原创灵感</button></div>`;
    }
    bindFilters();
  }

  function bindFilters() {
    const bind = (sel, fn) => { const el = $(sel); if (el) el.addEventListener("change", fn); };
    bind("#filter-market", (e) => { state.filters.market = e.target.value; loadChannel(); });
    bind("#filter-lang", (e) => { state.filters.lang = e.target.value; loadChannel(); });
    bind("#filter-sort", (e) => { state.filters.sort = e.target.value; loadChannel(); });
    bind("#shop-category", (e) => { state.filters.category = e.target.value; loadChannel(); });
    bind("#shop-sort", (e) => { state.filters.shopSort = e.target.value; loadChannel(); });
    bind("#shop-price", (e) => { state.filters.maxPrice = e.target.value; loadChannel(); });
    const pub = $("#publish-new"); if (pub) pub.addEventListener("click", () => openEditor());
    const sub = $("#submit-topic-btn");
    if (sub) sub.addEventListener("click", () => notify("话题提交入口：请在反馈中附上问题链接与推荐理由，我们会核验后收录。"));
    const refresh = $("#refresh-overseas");
    if (refresh) refresh.addEventListener("click", () => { loadChannel(); notify("已按当前筛选刷新。"); });
  }

  async function loadChannel() {
    const stream = $("#inspiration-stream");
    const empty = $("#inspiration-empty");
    stream.innerHTML = `<div class="inspiration-loading">正在翻阅档案…</div>`;
    empty.classList.add("hidden");
    try {
      if (state.channel === "shop") await loadShop();
      else await loadTopics();
    } catch (error) {
      if (!offline) stream.innerHTML = `<div class="inspiration-empty"><span class="empty-seal">断</span><div><strong>暂时读不到内容</strong><p>${esc(error.message)}</p></div></div>`;
    }
  }

  async function loadTopics() {
    let topics;
    if (offline) {
      topics = FALLBACK_TOPICS.filter((t) => t.channel === state.channel);
    } else {
      // 预览代理会对 URL 中的中文二次编码，这里取全量后在前端筛选；后端仍支持同样的筛选参数。
      topics = (await api(`/api/inspiration/topics?channel=${state.channel}`)).topics;
    }
    state.topics = filterTopics(topics);
    renderTopics();
  }

  function filterTopics(list) {
    let out = list.slice();
    if (state.channel === "overseas") {
      if (state.filters.market) out = out.filter((t) => t.market === state.filters.market);
      if (state.filters.lang) out = out.filter((t) => t.lang === state.filters.lang);
      if (state.filters.sort === "latest") out.sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)));
    }
    const q = state.filters.q.trim().toLowerCase();
    if (q) out = out.filter((t) => `${t.title} ${t.summary || ""} ${(t.keywords || []).join(" ")}`.toLowerCase().includes(q));
    return out;
  }

  function renderTopics() {
    const stream = $("#inspiration-stream");
    stream.classList.remove("shop-stream");
    if (!state.topics.length) { stream.innerHTML = ""; $("#inspiration-empty").classList.remove("hidden"); return; }
    $("#inspiration-empty").classList.add("hidden");
    stream.innerHTML = state.topics.map((t) => {
      const isZhihu = t.channel === "zhihu";
      const badge = t.badge || (isZhihu ? "知乎精选" : "海外线索");
      const actions = isZhihu
        ? `<button class="act" data-topic-open="${esc(t.id)}" type="button">查看内容</button>
           <button class="act" data-topic-research="${esc(t.id)}" data-agent="joint" type="button">创建研究任务</button>`
        : `<button class="act" data-topic-research="${esc(t.id)}" data-agent="zq" type="button">交给张骞</button>
           <button class="act" data-topic-research="${esc(t.id)}" data-agent="bc" type="button">交给班超</button>
           <button class="act" data-topic-research="${esc(t.id)}" data-agent="joint" type="button">联合研究</button>`;
      return `<article class="topic-card" data-channel="${esc(t.channel)}">
        <div class="topic-card-top"><span class="topic-badge ${isZhihu ? "red" : "overseas"}">${esc(badge)}</span><span class="topic-badge">${esc(t.market || "通用")}</span><span class="topic-time">${esc((t.updated_at || "").slice(5, 16))}</span></div>
        <h3 data-topic-open="${esc(t.id)}">${esc(t.title)}</h3>
        <p>${esc(t.summary || "")}</p>
        <div class="topic-keywords">${(t.keywords || []).slice(0, 4).map((k) => `<span>${esc(k)}</span>`).join("")}</div>
        <div class="topic-source"><svg><use href="#i-link"/></svg><span>${esc(t.source_name || "")}</span><a href="${esc(t.source_url || "#")}" target="_blank" rel="noopener">查看来源</a></div>
        <div class="topic-actions">${actions}<button class="favorite-btn ${t.favorite ? "active" : ""}" data-topic-fav="${esc(t.id)}" type="button"><svg><use href="#i-star"/></svg>${t.favorite ? "已收藏" : "收藏"}</button></div>
      </article>`;
    }).join("");
  }

  async function loadShop() {
    let data;
    if (offline) {
      const local = localState();
      const stocks = local.stocks || {};
      const products = [...local.products, ...FALLBACK_PRODUCTS.map((p) => Object.assign({}, p, {
        purchased: local.purchases.includes(p.id),
        stock: stocks[p.id] != null ? stocks[p.id] : (p.stock != null ? p.stock : 10)
      }))];
      data = { products, points: local.points };
    } else {
      data = await api("/api/shop/products");
    }
    state.products = filterProducts(data.products || []);
    if (data.points != null) {
      state.points = data.points;
      $("#library-points").textContent = data.points;
      $("#user-points").textContent = `积分 ${data.points}`;
    }
    renderShop();
  }

  function filterProducts(list) {
    let out = list.slice();
    const q = state.filters.q.trim().toLowerCase();
    if (q) out = out.filter((p) => `${p.title} ${p.intro || ""}`.toLowerCase().includes(q));
    if (state.filters.category) out = out.filter((p) => p.category === state.filters.category);
    const max = parseInt(state.filters.maxPrice, 10);
    if (max > 0) out = out.filter((p) => Number(p.price) <= max);
    const sort = state.filters.shopSort;
    if (sort === "sales") out.sort((a, b) => (b.sales || 0) - (a.sales || 0));
    else if (sort === "newest") out.sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")));
    else if (sort === "rating") out.sort((a, b) => (b.rating || 0) - (a.rating || 0) || (b.sales || 0) - (a.sales || 0));
    else if (sort === "price_asc") out.sort((a, b) => a.price - b.price);
    else if (sort === "price_desc") out.sort((a, b) => b.price - a.price);
    return out;
  }

  function renderShop() {
    const stream = $("#inspiration-stream");
    stream.classList.add("shop-stream");
    if (!state.products.length) { stream.innerHTML = ""; $("#inspiration-empty").classList.remove("hidden"); return; }
    $("#inspiration-empty").classList.add("hidden");
    stream.innerHTML = state.products.map((p) => {
      const status = p.status === "approved" ? "已上架" : "审核中";
      const sold = p.sales ? `售出 ${p.sales}` : "新品";
      const stock = Number(p.stock == null ? 10 : p.stock);
      const stockText = stock > 0 ? `剩余 ${stock} 份` : "已售罄";
      const action = p.own
        ? `<span class="product-status ${p.status}">${status}</span>`
        : p.purchased
          ? `<button class="product-buy bought" data-product-research="${esc(p.id)}" type="button">已购买 · 去研究</button>`
          : stock <= 0
            ? `<button class="product-buy" type="button" disabled>已售罄</button>`
            : `<button class="product-buy" data-product-buy="${esc(p.id)}" type="button">${p.price} 积分购买</button>`;
      return `<article class="product-card" data-product-open="${esc(p.id)}">
        <div class="product-cover ${esc(p.cover || "gold")}"><span>${esc((p.category || "灵感").slice(0, 2))}</span></div>
        ${p.creator_id === "U-SEED" ? '<span class="demo-tag">示例商品</span>' : ""}
        <div class="product-body">
          <div class="product-top"><span class="product-cat">${esc(p.category || "其他")}</span><span class="product-status ${p.status === "approved" ? "approved" : "pending"}">${status}</span></div>
          <h3 data-product-open="${esc(p.id)}">${esc(p.title)}</h3>
          <p>${esc(p.intro || p.bodyPreview || "")}</p>
          <div class="product-price-row"><span class="product-price">${p.price}<small>积分</small></span><span class="product-meta">${sold} · ${stockText}${p.rating ? ` · ${p.rating}★` : ""}<br>${esc(p.creator_name || "")}</span>${action}</div>
        </div>
      </article>`;
    }).join("");
  }

  /* ------------------------------------------------ 详情 */
  async function openDetail(kind, id) {
    let item;
    try {
      if (kind === "topic") {
        item = state.topics.find((t) => t.id === id) || FALLBACK_TOPICS.find((t) => t.id === id);
      } else {
        item = offline
          ? (state.products.find((p) => p.id === id) || FALLBACK_PRODUCTS.find((p) => p.id === id))
          : await api(`/api/shop/products/${id}`);
        if (!item) item = state.products.find((p) => p.id === id);
      }
    } catch (error) {
      notify(error.message || "详情加载失败");
      return;
    }
    if (!item) return;
    state.detail = { kind, item };
    const isTopic = kind === "topic";
    $("#detail-kicker").textContent = isTopic ? (item.channel === "zhihu" ? "ZHIHU TOPIC" : "OVERSEAS TREND") : "INSPIRATION PRODUCT";
    $("#detail-title").textContent = item.title;
    const meta = isTopic
      ? [item.source_name, item.market, item.lang?.toUpperCase(), item.badge, item.heat_note].filter(Boolean)
      : [item.category, item.creator_name, item.status === "approved" ? "已上架" : "审核中", Number(item.stock == null ? 10 : item.stock) > 0 ? `剩余 ${item.stock == null ? 10 : item.stock} 份` : "已售罄", item.sales ? `售出 ${item.sales}` : "新品"];
    $("#detail-meta").innerHTML = meta.map((m) => `<span>${esc(m)}</span>`).join("");
    $("#detail-body").textContent = item.body || item.summary || item.intro || "暂无更多内容。";
    const actions = $("#detail-actions");
    if (isTopic) {
      const isZhihu = item.channel === "zhihu";
      actions.innerHTML = `
        <a class="act" href="${esc(item.source_url || "#")}" target="_blank" rel="noopener">查看原始来源</a>
        <button class="act" data-topic-fav="${esc(item.id)}" type="button">${item.favorite ? "取消收藏" : "收藏话题"}</button>
        <button class="act" data-topic-research="${esc(item.id)}" data-agent="zq" type="button">交给张骞</button>
        <button class="act" data-topic-research="${esc(item.id)}" data-agent="bc" type="button">交给班超</button>
        <button class="primary-btn" data-topic-research="${esc(item.id)}" data-agent="joint" type="button">双智能体联合研究</button>`;
      if (isZhihu) actions.querySelector('[data-topic-research][data-agent="zq"]').textContent = "创建研究任务";
    } else {
      const owned = item.purchased || item.own;
      actions.innerHTML = `<span class="detail-price">${item.price} 积分</span>
        ${owned
          ? `<button class="act" data-product-research="${esc(item.id)}" data-agent="zq" type="button">交给张骞</button>
             <button class="act" data-product-research="${esc(item.id)}" data-agent="bc" type="button">交给班超</button>
             <button class="primary-btn" data-product-research="${esc(item.id)}" data-agent="joint" type="button">双智能体联合研究</button>`
          : Number(item.stock == null ? 10 : item.stock) <= 0
            ? `<button class="primary-btn" type="button" disabled>已售罄</button>`
            : `<button class="primary-btn" data-product-buy="${esc(item.id)}" type="button">使用 ${item.price} 积分购买</button>`}`;
    }
    $("#inspiration-detail").classList.remove("hidden");
    track(isTopic ? "topic_view" : "product_view", { id: item.id });
  }

  function closeDetail() { $("#inspiration-detail").classList.add("hidden"); state.detail = null; }

  /* ------------------------------------------------ 研究联动 */
  function research(text, market, agent) {
    const content = String(text || "").trim();
    if (!content) { notify("这条内容缺少正文，暂时无法研究。"); return; }
    closeDetail();
    document.dispatchEvent(new CustomEvent("archive:view", { detail: "landing" }));
    window.ArchiveApp.launch({ text: content.slice(0, 20000), market: market || "日本", agent: agent || "joint", goal: "文化传播" });
    track("research_start", { agent: agent || "joint", market: market || "日本", source: "inspiration" });
  }

  function researchTopic(id, agent) {
    const item = state.topics.find((t) => t.id === id) || FALLBACK_TOPICS.find((t) => t.id === id);
    if (!item) return;
    research(`${item.title}\n\n${item.body || item.summary || ""}`, item.market || "日本", agent);
  }

  function researchProduct(id, agent) {
    const item = state.products.find((p) => p.id === id) || FALLBACK_PRODUCTS.find((p) => p.id === id);
    if (!item) return;
    research(`${item.title}\n\n${item.intro || ""}\n\n${item.body || item.bodyPreview || ""}`, "日本", agent);
  }

  async function toggleFavorite(id) {
    const topic = state.topics.find((t) => t.id === id);
    if (offline) {
      if (topic) topic.favorite = !topic.favorite;
      renderTopics();
      if (state.detail?.item?.id === id) state.detail.item.favorite = topic?.favorite;
      return;
    }
    try {
      const data = await api(`/api/inspiration/topics/${id}/favorite`, { method: "POST", body: "{}" });
      if (topic) topic.favorite = data.favorite;
      const detail = state.detail?.item;
      if (detail && detail.id === id) detail.favorite = data.favorite;
      renderTopics();
      if (state.detail) openDetail("topic", id);
      track("topic_favorite", { id, favorite: data.favorite });
    } catch (error) { notify(error.message || "收藏失败"); }
  }

  /* ------------------------------------------------ 购买 */
  async function buyProduct(id) {
    const product = state.products.find((p) => p.id === id) || FALLBACK_PRODUCTS.find((p) => p.id === id);
    if (!product) return;
    if (offline) {
      const local = localState();
      local.stocks = local.stocks || {};
      const currentStock = local.stocks[id] != null ? local.stocks[id] : Number(product.stock == null ? 10 : product.stock);
      if (local.purchases.includes(id)) { notify("你已经购买过这件商品。"); return; }
      if (currentStock <= 0) { notify("这件灵感已经售罄。"); return; }
      if (local.points < product.price) { notify(`积分不足，还差 ${product.price - local.points} 积分。`); return; }
      local.points -= product.price;
      local.purchases.push(id);
      local.stocks[id] = currentStock - 1;
      saveLocal(local);
      state.points = local.points;
      $("#library-points").textContent = local.points;
      $("#user-points").textContent = `积分 ${local.points}`;
      notify("离线预览：购买已记录在本地，可继续交给双 Agent 研究。");
      closeDetail(); loadShop();
      return;
    }
    try {
      const data = await api(`/api/shop/products/${id}/purchase`, { method: "POST", body: "{}" });
      state.points = data.points;
      $("#library-points").textContent = data.points;
      $("#user-points").textContent = `积分 ${data.points}`;
      notify(data.message || "购买成功，已解锁商品。");
      closeDetail();
      await loadShop();
      await refreshMe();
      track("product_purchase", { id, price: product.price });
    } catch (error) {
      notify(error.message || "购买失败");
    }
  }

  /* ------------------------------------------------ 发布 */
  function openEditor(prefill = {}) {
    $("#product-editor").classList.remove("hidden");
    const source = prefill.body != null ? prefill.body : $("#input-text").value;
    $("#pe-body").value = String(source || "").slice(0, 20000);
    $("#pe-title").value = prefill.title || source.trim().replace(/\s+/g, " ").slice(0, 28);
    $("#pe-intro").value = "";
    $("#pe-sources").value = "";
    $("#pe-price").value = 120;
    $("#pe-stock").value = 10;
    $("#pe-category").value = "研究洞察";
    $("#pe-declaration").checked = false;
    state.editorCover = "gold";
    $$("#pe-covers [data-cover]").forEach((b) => b.classList.toggle("active", b.dataset.cover === "gold"));
    $("#pe-note").textContent = "提交后进入人工审核，通过后发放创作积分。";
    track("publish_open");
  }

  function closeEditor() { $("#product-editor").classList.add("hidden"); }

  async function submitProduct() {
    const payload = {
      title: $("#pe-title").value.trim(),
      intro: $("#pe-intro").value.trim(),
      category: $("#pe-category").value,
      cover: state.editorCover,
      body: $("#pe-body").value.trim(),
      sources: $("#pe-sources").value.trim(),
      license: $("#pe-license").value,
      price: $("#pe-price").value,
      stock: $("#pe-stock").value,
      declaration: $("#pe-declaration").checked
    };
    if (payload.title.length < 4) { notify("标题至少 4 个字。"); return; }
    if (payload.body.length < 50) { notify("正文至少 50 字，才能提交审核。"); return; }
    const stock = Number(payload.stock);
    if (!Number.isInteger(stock) || stock < 1 || stock > 999) { notify("出售数量需在 1–999 之间。"); return; }
    if (!payload.declaration) { notify("请先勾选原创 / 授权声明。"); return; }
    const btn = $("#pe-submit");
    btn.disabled = true;
    try {
      if (offline) {
        const local = localState();
        const product = { id: "P-" + Date.now().toString(36).toUpperCase(), title: payload.title, intro: payload.intro, category: payload.category, cover: payload.cover, price: Number(payload.price) || 120, stock: Number(payload.stock) || 10, status: "pending", sales: 0, earned: 0, creator_name: "访客研究员", own: true, body: payload.body };
        local.products.unshift(product);
        saveLocal(local);
        notify("离线预览：已保存为待审核商品（本地）。");
      } else {
        const data = await api("/api/shop/products", { method: "POST", body: JSON.stringify(payload) });
        notify(data.message || "已提交审核。");
        track("publish_submit", { id: data.id, category: payload.category, price: payload.price });
      }
      closeEditor();
      $("#publish-hint").classList.add("hidden");
      await refreshMe();
      if (state.channel === "shop") loadShop();
    } catch (error) {
      notify(error.message || "提交失败");
    } finally {
      btn.disabled = false;
    }
  }

  async function openMine() {
    $("#shop-mine").classList.remove("hidden");
    $("#mine-list").innerHTML = `<div class="mine-empty">正在读取作品…</div>`;
    let data;
    if (offline) {
      const local = localState();
      data = { points: local.points, products: local.products, purchases: local.purchases, earnings: 0 };
    } else {
      try { data = await api("/api/me"); } catch (error) { $("#mine-list").innerHTML = `<div class="mine-empty">${esc(error.message)}</div>`; return; }
    }
    $("#mine-summary").innerHTML = `<div><b>${data.points}</b><span>当前积分</span></div><div><b>${(data.products || []).length}</b><span>发布作品</span></div><div><b>${data.earnings || 0}</b><span>累计收益</span></div>`;
    const products = data.products || [];
    $("#mine-list").innerHTML = products.length ? products.map((p) => `
      <div class="mine-row">
        <div class="mi-title"><strong>${esc(p.title)}</strong><small>定价 ${p.price} 积分 · 售出 ${p.sales || 0} · 收益 ${p.earned || 0}</small></div>
        <span class="mi-status ${p.status}">${p.status === "approved" ? "已上架" : "审核中"}</span>
        ${p.status === "pending" ? `<button data-approve="${esc(p.id)}" type="button">模拟审核通过（演示）</button>` : ""}
      </div>`).join("") : `<div class="mine-empty">还没有发布作品。<br>完成一次研究后，把原创内容发布到灵感商店。</div>`;
  }

  async function approveProduct(id) {
    if (offline) {
      const local = localState();
      const product = local.products.find((p) => p.id === id);
      if (product) { product.status = "approved"; product.earned = 0; local.points += 120; saveLocal(local); notify("离线预览：审核通过，已发放 120 创作积分（本地）。"); }
      openMine();
      return;
    }
    try {
      const data = await api(`/api/shop/products/${id}/approve`, { method: "POST", body: "{}" });
      notify(data.already ? "该商品已通过审核。" : `审核通过，已发放 ${data.reward} 创作积分。`);
      track("publish_approved", { id });
      await openMine();
      await refreshMe();
      if (state.channel === "shop") loadShop();
    } catch (error) { notify(error.message || "审核失败"); }
  }

  /* ------------------------------------------------ 首页每日推荐 */
  async function loadDaily() {
    let topic;
    if (offline) topic = FALLBACK_TOPICS[0];
    else {
      try { topic = (await api("/api/inspiration/topics?channel=zhihu")).topics[0]; } catch (_) { topic = FALLBACK_TOPICS[0]; }
    }
    if (!topic) return;
    state.daily = topic;
    $("#daily-title").textContent = topic.title;
    $("#daily-summary").textContent = topic.summary || "";
    $("#daily-meta").textContent = [topic.source_name, (topic.updated_at || "").slice(5, 16)].filter(Boolean).join(" · ");
  }

  function fillDaily() {
    const topic = state.daily || FALLBACK_TOPICS[0];
    if (!topic) return;
    const input = $("#input-text");
    input.value = `${topic.title}\n\n${topic.body || topic.summary || ""}`.slice(0, 20000);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    window.ArchiveApp.applyMarket(topic.market || "日本");
    $("#goal").value = "文化传播";
    input.focus();
    $("#composer").scrollIntoView({ behavior: "smooth", block: "center" });
    notify("已把这个话题放进卷宗，可以直接开始研究。");
    track("daily_topic_fill", { id: topic.id });
  }

  function syncDaily() {
    const hasText = $("#input-text").value.trim().length > 0;
    $("#daily-topic").classList.toggle("hidden", hasText);
  }

  /* ------------------------------------------------ 发布提示 */
  function syncPublishHint() {
    const length = $("#input-text").value.trim().length;
    const show = length >= 200 && !state.publishDismissed;
    $("#publish-hint").classList.toggle("hidden", !show);
  }

  /* ------------------------------------------------ 反馈 / 运营 */
  function openFeedback() {
    state.feedbackOpen = true;
    $("#feedback-drawer").classList.add("open");
    loadFeedbackPanel();
    track("feedback_open");
  }
  function closeFeedback() {
    state.feedbackOpen = false;
    $("#feedback-drawer").classList.remove("open");
  }

  async function loadFeedbackPanel() {
    let config;
    try { config = offline ? { groupName: "出海灵感交流群", groupQr: "", feedbackNotice: "离线预览不写入服务端反馈。" } : await api("/api/config"); }
    catch (_) { config = { groupName: "出海灵感交流群", groupQr: "", feedbackNotice: "" }; }
    $("#fb-notice").textContent = config.feedbackNotice || "反馈会进入运营处理队列。";
    $("#group-name").textContent = config.groupName || "出海灵感交流群";
    $("#qr-name").value = config.groupName || "";
    $("#qr-url").value = config.groupQr || "";
    const box = $("#qr-box");
    box.innerHTML = config.groupQr
      ? `<img src="${esc(config.groupQr)}" alt="用户群二维码" onerror="this.replaceWith(Object.assign(document.createElement('span'),{textContent:'二维码加载失败，请检查地址'}))" />`
      : "<span>二维码待配置<br>管理员可在下方设置图片地址</span>";

    if (offline) {
      $("#analytics-grid").innerHTML = `<div><b>—</b><span>离线模式不记录埋点</span></div><div><b>—</b><span>连接本地服务后统计</span></div>`;
      const local = localState();
      const list = local.feedback || [];
      $("#fb-open-count").textContent = `${list.length} 条`;
      $("#feedback-list").innerHTML = list.length ? list.map((f) => `<div class="feedback-item"><p>${esc(f.content)}</p><div class="fi-foot"><span>${esc(f.created_at)}</span><span>本地记录</span></div></div>`).join("") : `<div class="fb-empty">还没有反馈。离线预览的反馈只保存在本机。</div>`;
      return;
    }
    try {
      const [summary, feedback] = await Promise.all([api("/api/analytics/summary"), api("/api/feedback")]);
      $("#analytics-grid").innerHTML = `
        <div><b>${summary.pv}</b><span>页面浏览 PV</span></div>
        <div><b>${summary.uv}</b><span>访问用户 UV</span></div>
        <div><b>${summary.events}</b><span>埋点事件</span></div>
        <div><b>${summary.purchases}</b><span>商品购买</span></div>
        <div><b>${summary.products}</b><span>在售商品</span></div>
        <div><b>${summary.feedbackOpen}/${summary.feedbackTotal}</b><span>待处理反馈</span></div>`;
      $("#fb-open-count").textContent = `${feedback.open} 条待处理`;
      $("#feedback-list").innerHTML = feedback.items.length ? feedback.items.map((f) => `
        <div class="feedback-item ${f.status === "resolved" ? "resolved" : ""}">
          <p>${esc(f.content)}</p>
          <div class="fi-foot"><span>${esc(f.created_at.slice(5, 16))}</span><span>${esc(f.page || "—")}</span><span>${f.status === "open" ? "待处理" : "已处理"}</span>${f.status === "open" ? `<button data-resolve="${f.id}" type="button">标记已处理</button>` : ""}</div>
        </div>`).join("") : `<div class="fb-empty">还没有用户反馈。</div>`;
    } catch (_) { /* 忽略运营面板加载失败 */ }
  }

  async function submitFeedback() {
    const content = $("#fb-content").value.trim();
    if (content.length < 4) { notify("请至少写 4 个字，方便我们理解问题。"); return; }
    const payload = { content, contact: $("#fb-contact").value.trim(), page: document.body.dataset.view || "landing" };
    try {
      if (offline) {
        const local = localState();
        local.feedback = local.feedback || [];
        local.feedback.unshift({ content, created_at: new Date().toLocaleString("zh-CN"), status: "open" });
        saveLocal(local);
        notify("离线预览：反馈已保存在本机。");
      } else {
        const data = await api("/api/feedback", { method: "POST", body: JSON.stringify(payload) });
        notify(data.message || "反馈已收到。");
        track("feedback_submit", { page: payload.page });
      }
      $("#fb-content").value = "";
      $("#fb-contact").value = "";
      loadFeedbackPanel();
    } catch (error) { notify(error.message || "提交失败"); }
  }

  async function resolveFeedback(id) {
    if (offline) return;
    try {
      await api(`/api/feedback/${id}/resolve`, { method: "POST", body: "{}" });
      loadFeedbackPanel();
    } catch (error) { notify(error.message || "处理失败"); }
  }

  async function saveQrConfig() {
    if (offline) { notify("离线预览无法保存群二维码，请连接本地服务后在设置中配置。"); return; }
    try {
      await api("/api/config", { method: "POST", body: JSON.stringify({ groupQr: $("#qr-url").value.trim(), groupName: $("#qr-name").value.trim() }) });
      notify("群二维码配置已保存。");
      track("qr_config_save");
      loadFeedbackPanel();
    } catch (error) { notify(error.message || "保存失败"); }
  }

  /* ------------------------------------------------ 首次欢迎 */
  function showWelcome() {
    if (sessionStorage.getItem("silk-road.welcome.seen")) return;
    $("#welcome-overlay").classList.remove("hidden");
    track("welcome_view");
  }
  function closeWelcome() {
    sessionStorage.setItem("silk-road.welcome.seen", "1");
    $("#welcome-overlay").classList.add("hidden");
    track("welcome_start");
  }

  /* ------------------------------------------------ 对话区提示 */
  function showComposerPop() {
    if (localStorage.getItem("silk-road.ideapop.seen")) return;
    $("#idea-pop").classList.remove("hidden");
  }
  function closeComposerPop() {
    localStorage.setItem("silk-road.ideapop.seen", "1");
    $("#idea-pop").classList.add("hidden");
  }

  /* ------------------------------------------------ 事件绑定 */
  function bind() {
    document.addEventListener("archive:inspiration", (event) => {
      if (event.detail === "shop") openLibrary("shop");
      else openLibrary("topics", event.detail === "overseas" ? "overseas" : "zhihu");
    });
    $("#inspiration-entry").addEventListener("click", () => openLibrary("topics"));
    $$("#inspiration-tabs [data-channel]").forEach((button) => button.addEventListener("click", () => {
      switchChannel(button.dataset.channel);
      track("channel_switch", { channel: button.dataset.channel });
    }));

    const search = $("#inspiration-search");
    const runSearch = () => {
      state.filters.q = search.value.trim();
      if (state.channel === "shop") loadShop(); else loadTopics();
      track("inspiration_search", { q: state.filters.q, channel: state.channel });
    };
    $("#inspiration-search-btn").addEventListener("click", runSearch);
    search.addEventListener("keydown", (e) => { if (e.key === "Enter") runSearch(); });

    document.addEventListener("click", (e) => {
      const fav = e.target.closest("[data-topic-fav]");
      if (fav) { e.stopPropagation(); toggleFavorite(fav.dataset.topicFav); return; }
      const researchBtn = e.target.closest("[data-topic-research]");
      if (researchBtn) { researchTopic(researchBtn.dataset.topicResearch, researchBtn.dataset.agent); return; }
      const buy = e.target.closest("[data-product-buy]");
      if (buy) { e.stopPropagation(); buyProduct(buy.dataset.productBuy); return; }
      const pr = e.target.closest("[data-product-research]");
      if (pr) { researchProduct(pr.dataset.productResearch, pr.dataset.agent); return; }
      const approve = e.target.closest("[data-approve]");
      if (approve) { approveProduct(approve.dataset.approve); return; }
      const resolve = e.target.closest("[data-resolve]");
      if (resolve) { resolveFeedback(resolve.dataset.resolve); return; }
      const topicOpen = e.target.closest("[data-topic-open]");
      if (topicOpen) { openDetail("topic", topicOpen.dataset.topicOpen); return; }
      const productOpen = e.target.closest("[data-product-open]");
      if (productOpen) { openDetail("product", productOpen.dataset.productOpen); return; }
    });

    $("#detail-close").addEventListener("click", closeDetail);
    $("#inspiration-detail").addEventListener("click", (e) => { if (e.target.id === "inspiration-detail") closeDetail(); });
    $("#pe-close").addEventListener("click", closeEditor);
    $("#product-editor").addEventListener("click", (e) => { if (e.target.id === "product-editor") closeEditor(); });
    $("#pe-submit").addEventListener("click", submitProduct);
    $("#pe-covers").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-cover]");
      if (!btn) return;
      state.editorCover = btn.dataset.cover;
      $$("#pe-covers [data-cover]").forEach((b) => b.classList.toggle("active", b === btn));
    });
    $("#shop-mine-btn").addEventListener("click", openMine);
    $("#mine-close").addEventListener("click", () => $("#shop-mine").classList.add("hidden"));
    $("#shop-mine").addEventListener("click", (e) => { if (e.target.id === "shop-mine") $("#shop-mine").classList.add("hidden"); });

    $("#daily-fill").addEventListener("click", fillDaily);
    $("#daily-open").addEventListener("click", () => {
      const topic = state.daily || FALLBACK_TOPICS[0];
      if (topic) researchTopic(topic.id, "joint");
    });
    $("#input-text").addEventListener("input", () => { syncDaily(); syncPublishHint(); });
    $("#publish-go").addEventListener("click", () => openEditor());
    $("#publish-skip").addEventListener("click", () => { state.publishDismissed = true; $("#publish-hint").classList.add("hidden"); track("publish_skip"); });

    $("#feedback-fab").addEventListener("click", openFeedback);
    $("#feedback-close").addEventListener("click", closeFeedback);
    $("#fb-submit").addEventListener("click", submitFeedback);
    $("#qr-config-toggle").addEventListener("click", () => $("#qr-config").classList.toggle("hidden"));
    $("#qr-save").addEventListener("click", saveQrConfig);
    $("#welcome-start").addEventListener("click", closeWelcome);
    $("#welcome-overlay").addEventListener("click", (e) => { if (e.target.id === "welcome-overlay") closeWelcome(); });
    $("#idea-pop-close").addEventListener("click", (e) => { e.stopPropagation(); closeComposerPop(); });

    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      closeDetail(); closeEditor(); closeFeedback();
      if (!$("#welcome-overlay").classList.contains("hidden")) closeWelcome();
      $("#shop-mine").classList.add("hidden");
    });
  }

  /* ------------------------------------------------ 启动 */
  bind();
  loadDaily();
  refreshMe();
  syncDaily();
  showWelcome();
  showComposerPop();
  track("page_view", { page: "landing" });
})();
