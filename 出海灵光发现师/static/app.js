/* 出海灵光发现师 · 前端交互与双 Agent 小剧场 */
(() => {
  "use strict";

  /* ------------------------------------------------------------------ 常量 */
  const MARKETS = ["日本", "美国", "英国", "德国", "法国", "韩国", "东南亚"];
  const STATE_LABEL = {
    IDLE: "IDLE · 待命", DISCUSSING: "DISCUSSING · 讨论", THINKING: "THINKING · 检索思考",
    ZHANGQIAN_EXCITED: "ZHANGQIAN_EXCITED · 张骞发现灵光",
    BAN_CHOU_ALERT: "BAN_CHOU_ALERT · 班超发现地雷",
    ARGUING: "ARGUING · 双方分歧", BATTLE: "BATTLE · 友好切磋",
    ZHANGQIAN_WIN: "ZHANGQIAN_WIN · 张骞本轮占优", BAN_CHOU_WIN: "BAN_CHOU_WIN · 班超本轮占优",
    DRAW: "DRAW · 势均力敌", SULKING: "SULKING · 落败方不服气",
    SYNTHESIS: "SYNTHESIS · 张骞综合", CELEBRATE: "CELEBRATE · 出使完成",
    AGREE: "AGREE · 意见一致", MAGNIFIER: "MAGNIFIER · 放大镜研究",
    LONG_SCROLL: "LONG_SCROLL · 长卷研读", BORED: "BORED · 资料太少"
  };
  const TYPE_LABEL = { insight: "灵光", mine: "地雷", keep: "保留" };
  const WHO_NAME = { zq: "张骞", bc: "班超", both: "张骞 & 班超" };
  const KIND_LABEL = { social: "社交趋势", news: "当地媒体", forum: "论坛讨论", web: "网页检索" };

  // IDE 预览代理（16000）需要每次请求携带 _port；直连 8000 时保持原路径
  const PREVIEW_PORT = new URLSearchParams(location.search).get("_port")
    || (location.port === "16000" ? "8000" : "");
  const apiUrl = (path) => PREVIEW_PORT
    ? `${path}${path.includes("?") ? "&" : "?"}_port=${PREVIEW_PORT}`
    : path;

  const SAMPLES = [
    {
      mode: "long", market: "日本",
      text: "我想把中国年轻人的“躺平”文化传播到日本。\n\n我们不是懒，也不是不想努力。很多人只是卷不动了，想给自己留一点喘息的空间。所谓躺平，其实是把生活的速度调慢一点。\n\n但日本年轻人也在面对工作压力。我想让他们知道，中国年轻人说的“躺平”，不是放弃责任，而是重新思考什么值得努力。"
    },
    {
      mode: "long", market: "美国",
      text: "我在做一个关于中国春节的海外短视频，想投放到美国市场。\n\n视频里有一家人围坐吃饺子，长辈给晚辈发红包。我们想拍出团圆的感觉，也想让国外观众看到中国家庭的温度。\n\n结尾会有一条舞龙的镜头，配一句“龙年大吉”。我希望美国年轻人看完会觉得中国春节很酷，也愿意分享给朋友。"
    },
    {
      mode: "long", market: "法国", goal: "品牌认知",
      text: "我们的中国茶品牌想进入法国市场，主打“慢下来”的生活方式。\n\n文案里会讲茶山的清晨、手工采茶和老师傅的坚持。我们想让法国年轻人理解，喝茶不是老年人的习惯，而是一种给自己留白的方式。\n\n品牌视觉会保留中国书法和青瓷的颜色，不打算改成法式风格。希望它既有东方质感，也能被当地理解。"
    }
  ];

  /* ------------------------------------------------------------------ SVG 角色 */
  const STAR = 'M0 -5 L1.35 -1.35 L5 0 L1.35 1.35 L0 5 L-1.35 1.35 L-5 0 L-1.35 -1.35Z';

  const ZQ_SVG = `
<svg class="char-svg char-zq" viewBox="0 0 150 176" aria-hidden="true">
  <ellipse cx="75" cy="165" rx="42" ry="8" fill="#000" opacity=".18"/>
  <g class="zq-body">
    <!-- 行囊 -->
    <g>
      <rect x="25" y="88" width="27" height="45" rx="10" fill="#a9743c" stroke="#7d5227" stroke-width="1.4"/>
      <rect x="29" y="96" width="19" height="14" rx="5" fill="#c98f52" stroke="#8a5a2b" stroke-width="1.2"/>
      <path d="M52 92 Q64 84 72 90" stroke="#8a5a2b" stroke-width="4.5" fill="none" stroke-linecap="round"/>
    </g>
    <!-- 脚 -->
    <ellipse cx="62" cy="158" rx="12" ry="6" fill="#6b4a2f"/>
    <ellipse cx="90" cy="158" rx="12" ry="6" fill="#6b4a2f"/>
    <!-- 袍身 -->
    <path d="M75 59 C55 59 45 80 43 108 C41 132 47 150 54 154 L96 154 C103 150 109 132 107 108 C105 80 95 59 75 59 Z"
      fill="#f0c05a" stroke="#d9a441" stroke-width="1.6"/>
    <path d="M75 66 C66 82 63 114 65 153 L85 153 C87 114 84 82 75 66 Z" fill="#fff3d6"/>
    <path d="M62 68 Q75 84 88 68" fill="none" stroke="#e0a63a" stroke-width="3" stroke-linecap="round"/>
    <path d="M52 64 L64 118" stroke="#8a5a2b" stroke-width="4" opacity=".45" stroke-linecap="round"/>
    <rect x="52" y="118" width="46" height="10" rx="5" fill="#b8762a" stroke="#96601f" stroke-width="1"/>
    <circle cx="75" cy="123" r="4.5" fill="#ffe08a" stroke="#96601f" stroke-width="1.4"/>
    <!-- 左臂 -->
    <path d="M47 88 Q30 102 33 121" stroke="#f0c05a" stroke-width="13" fill="none" stroke-linecap="round"/>
    <circle cx="34" cy="123" r="7" fill="#ffdfba"/>
    <path d="M30 118 Q34 121 38 118" stroke="#e0a63a" stroke-width="1.6" fill="none" stroke-linecap="round"/>
    <!-- 右臂 + 卷轴 -->
    <path d="M103 88 Q118 96 119 108" stroke="#f0c05a" stroke-width="13" fill="none" stroke-linecap="round"/>
    <circle cx="120" cy="112" r="7" fill="#ffdfba"/>
    <g class="zq-scroll">
      <rect x="104" y="95" width="35" height="13" rx="6.5" fill="#fff8e4" stroke="#c99a4b" stroke-width="1.6"
        transform="rotate(-16 121 101)"/>
      <circle cx="107" cy="109" r="6" fill="#ead6a6" stroke="#c99a4b" stroke-width="1.5"/>
      <circle cx="136" cy="96" r="6" fill="#ead6a6" stroke="#c99a4b" stroke-width="1.5"/>
      <path d="M112 102 L130 98" stroke="#c9532f" stroke-width="1.6" opacity=".8"/>
    </g>
    <!-- 头 -->
    <g class="zq-head">
      <circle cx="44" cy="50" r="6" fill="#ffdcb8"/>
      <circle cx="106" cy="50" r="6" fill="#ffdcb8"/>
      <circle cx="75" cy="42" r="30" fill="#ffe3c2"/>
      <path d="M46 38 Q46 12 75 12 Q104 12 104 38 Q96 24 75 24 Q54 24 46 38 Z" fill="#4a3328"/>
      <circle cx="75" cy="9" r="9" fill="#4a3328"/>
      <circle cx="75" cy="9" r="4" fill="#6b4a35"/>
      <rect x="57" y="21" width="36" height="7" rx="3.5" fill="#e8b44a" stroke="#b8802a" stroke-width="1.1"/>
      <g class="zq-brows">
        <path d="M56 36 Q63 32 69 36" fill="none" stroke="#4a3328" stroke-width="2.5" stroke-linecap="round"/>
        <path d="M81 36 Q87 32 94 36" fill="none" stroke="#4a3328" stroke-width="2.5" stroke-linecap="round"/>
      </g>
      <g class="zq-eyes">
        <ellipse cx="64" cy="45" rx="3.6" ry="4.4" fill="#3a2a1e"/>
        <ellipse cx="86" cy="45" rx="3.6" ry="4.4" fill="#3a2a1e"/>
        <circle cx="65.3" cy="43.5" r="1.25" fill="#fff"/>
        <circle cx="87.3" cy="43.5" r="1.25" fill="#fff"/>
      </g>
      <circle cx="55" cy="56" r="5" fill="#ffb59b" opacity=".55"/>
      <circle cx="95" cy="56" r="5" fill="#ffb59b" opacity=".55"/>
      <path class="zq-mouth" d="M68 56 Q75 62 82 56" fill="none" stroke="#8a4b2a" stroke-width="2.4" stroke-linecap="round"/>
      <ellipse class="zq-sweat" cx="101" cy="30" rx="2.6" ry="4" fill="#8fd3f4" opacity="0"/>
      <g class="zq-stars">
        <path transform="translate(116,26) scale(.85)" d="${STAR}" fill="#ffd775"/>
        <path transform="translate(34,22) scale(.7)" d="${STAR}" fill="#ffd775"/>
        <path transform="translate(104,9) scale(.5)" d="${STAR}" fill="#fff1c4"/>
        <path transform="translate(48,8) scale(.45)" d="${STAR}" fill="#fff1c4"/>
      </g>
    </g>
  </g>
</svg>`;

  const BC_SVG = `
<svg class="char-svg char-bc" viewBox="0 0 150 176" aria-hidden="true">
  <ellipse cx="75" cy="165" rx="42" ry="8" fill="#000" opacity=".18"/>
  <g class="bc-body">
    <!-- 披风 -->
    <path d="M62 64 Q34 96 38 150 Q52 156 62 148 Z" fill="#5e1f28" opacity=".85"/>
    <!-- 脚 -->
    <ellipse cx="62" cy="158" rx="12" ry="6" fill="#2c2118"/>
    <ellipse cx="90" cy="158" rx="12" ry="6" fill="#2c2118"/>
    <!-- 袍身 -->
    <path d="M75 60 C56 60 46 80 44 110 C42 134 48 152 55 156 L95 156 C102 152 108 134 106 110 C104 80 94 60 75 60 Z"
      fill="#5B4638" stroke="#3C3024" stroke-width="1.6"/>
    <!-- 胸甲 -->
    <rect x="52" y="74" width="46" height="58" rx="14" fill="#A54C3D" stroke="#e0b45c" stroke-width="1.6"/>
    <path d="M55 92 H95 M55 110 H95 M55 126 H95" stroke="#6f2531" stroke-width="2"/>
    <circle cx="75" cy="98" r="6.5" fill="#e0b45c" opacity=".9"/>
    <circle cx="75" cy="98" r="2.6" fill="#A54C3D"/>
    <!-- 肩甲 -->
    <ellipse cx="48" cy="78" rx="15" ry="10" fill="#4B3A30" stroke="#d7a94f" stroke-width="1.6"/>
    <ellipse cx="102" cy="78" rx="15" ry="10" fill="#4B3A30" stroke="#d7a94f" stroke-width="1.6"/>
    <!-- 腰带 -->
    <rect x="52" y="126" width="46" height="9" rx="4.5" fill="#e0b45c" stroke="#b8802a" stroke-width="1"/>
    <rect x="71" y="125" width="8" height="11" rx="2" fill="#A54C3D"/>
    <!-- 左臂 + 盾牌 -->
    <path d="M47 90 Q35 100 36 114" stroke="#5B4638" stroke-width="12" fill="none" stroke-linecap="round"/>
    <g class="bc-shield">
      <circle cx="35" cy="116" r="23" fill="#29445f" stroke="#e0b45c" stroke-width="3"/>
      <circle cx="35" cy="116" r="14.5" fill="none" stroke="#e0b45c" stroke-width="1.2" opacity=".55"/>
      <circle cx="35" cy="116" r="5" fill="#e0b45c"/>
      <circle cx="35" cy="96" r="2" fill="#e0b45c" opacity=".8"/>
      <circle cx="35" cy="136" r="2" fill="#e0b45c" opacity=".8"/>
      <circle cx="15" cy="116" r="2" fill="#e0b45c" opacity=".8"/>
      <circle cx="55" cy="116" r="2" fill="#e0b45c" opacity=".8"/>
    </g>
    <!-- 右臂 + 警告旗 -->
    <path d="M103 90 Q116 99 116 112" stroke="#5B4638" stroke-width="12" fill="none" stroke-linecap="round"/>
    <circle cx="117" cy="114" r="6.5" fill="#ffdcb8"/>
    <g class="bc-flag">
      <line x1="119" y1="130" x2="126" y2="54" stroke="#7a5b35" stroke-width="3.4" stroke-linecap="round"/>
      <circle cx="126" cy="52" r="2.6" fill="#e0b45c"/>
      <path d="M126 54 L149 61 L126 72 Z" fill="#A54C3D" stroke="#e0b45c" stroke-width="1.4" stroke-linejoin="round"/>
      <text x="130" y="67" font-size="9.5" fill="#fff3d6" font-family="serif" font-weight="700">慎</text>
    </g>
    <!-- 头 -->
    <g class="bc-head">
      <circle cx="45" cy="50" r="6" fill="#ffdcb8"/>
      <circle cx="105" cy="50" r="6" fill="#ffdcb8"/>
      <circle cx="75" cy="42" r="29" fill="#ffdcb8"/>
      <path d="M47 39 Q47 10 75 10 Q103 10 103 39 Q95 26 75 26 Q55 26 47 39 Z" fill="#4B3A30"/>
      <path d="M75 11 Q79 1 88 5 Q81 8 80 14 Z" fill="#A54C3D"/>
      <rect x="51" y="33" width="48" height="6.5" rx="3" fill="#e0b45c" stroke="#b8802a" stroke-width="1"/>
      <circle cx="75" cy="36" r="3.4" fill="#A54C3D" stroke="#e0b45c" stroke-width="1"/>
      <g class="bc-brows">
        <path d="M58 39 L70 43" stroke="#3a2a1e" stroke-width="2.8" stroke-linecap="round"/>
        <path d="M92 39 L80 43" stroke="#3a2a1e" stroke-width="2.8" stroke-linecap="round"/>
      </g>
      <g class="bc-eyes">
        <ellipse cx="64" cy="48" rx="3.2" ry="3.9" fill="#2c2118"/>
        <ellipse cx="86" cy="48" rx="3.2" ry="3.9" fill="#2c2118"/>
        <circle cx="65.1" cy="46.7" r="1.1" fill="#fff"/>
        <circle cx="87.1" cy="46.7" r="1.1" fill="#fff"/>
      </g>
      <circle class="bc-cheek" cx="56" cy="57" r="5" fill="#f3b7a4" opacity=".45"/>
      <circle class="bc-cheek" cx="94" cy="57" r="5" fill="#f3b7a4" opacity=".45"/>
      <path d="M68 59 Q75 57 82 59" fill="none" stroke="#8a4b2a" stroke-width="2.2" stroke-linecap="round"/>
      <g class="bc-sparks">
        <path transform="translate(118,32) scale(.75)" d="${STAR}" fill="#e8644f"/>
        <path transform="translate(30,28) scale(.55)" d="${STAR}" fill="#e8644f"/>
      </g>
    </g>
  </g>
</svg>`;

  /* ------------------------------------------------------------------ 状态 */
  const S = {
    mode: "long", market: "日本", depth: "standard", agent: "joint", sourceText: "", sourceFile: null,
    mission: null, es: null, paragraphs: [], cards: [], cardMap: {},
    search: null, report: null, arguments: [],
    filter: "all", paraFilter: "all", streamDone: false, lastWinner: "",
    stageState: "IDLE", bubbleTimers: {}, typeTimers: {}, reportTimer: null
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
  const nowTime = () => new Date().toLocaleTimeString("zh-CN", { hour12: false });

  /* ------------------------------------------------------------------ 首页 */
  function initLanding() {
    $("#stage-zq").innerHTML = ZQ_SVG;
    $("#stage-bc").innerHTML = BC_SVG;
    $("#hero-chars").innerHTML = `<div class="char-slot">${ZQ_SVG}</div><div class="char-slot">${BC_SVG}</div>`;

    $("#market-chips").innerHTML = MARKETS.map((m) => (
      `<button type="button" data-market="${esc(m)}" class="${m === S.market ? "active" : ""}">${esc(m)}</button>`
    )).join("") + `<button type="button" data-market="__custom" class="custom-trigger">其他国家</button>`;
    $("#market-chips").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-market]");
      if (!btn) return;
      if (btn.dataset.market === "__custom") {
        $("#custom-market-row").classList.remove("hidden");
        $$("#market-chips [data-market]").forEach((b) => b.classList.toggle("active", b === btn));
        $("#custom-market").focus();
        return;
      }
      applyMarket(btn.dataset.market);
      setHeroState("DISCUSSING", { who: "zq", text: `${S.market}啊，我去翻翻那边的地图，看看当地人最近在聊什么。` });
    });
    $("#custom-market-ok").addEventListener("click", () => {
      const value = $("#custom-market").value.trim();
      if (!value) { toast("先输入一个国家或地区，例如 越南、中东。"); return; }
      applyMarket(value);
      setHeroState("DISCUSSING", { who: "zq", text: `${value}这条路线比较新，我先查当地公开讨论和文化默认值。` });
    });
    $("#custom-market").addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); $("#custom-market-ok").click(); }
    });

    $("#mode-switch").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-mode]");
      if (!btn) return;
      setMode(btn.dataset.mode);
    });

    document.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-sample]");
      if (!btn) return;
      const sample = SAMPLES[Number(btn.dataset.sample)];
      if (!sample) return;
      if (window.ArchiveUpload) window.ArchiveUpload.reset(false);
      setMode(sample.mode);
      applyMarket(sample.market);
      $("#goal").value = sample.goal || "";
      $("#input-text").value = sample.text;
      updateCount();
      $("#input-text").focus();
      $("#composer").scrollIntoView({ behavior: "smooth", block: "center" });
      setHeroState("AGREE", { who: "both", text: "这个选题有戏，我们已经开始各自翻资料了。" });
    });

    const input = $("#input-text");
    input.addEventListener("input", () => {
      updateCount();
      const n = input.value.length;
      if (n === 12 || n === 90) {
        setHeroState("DISCUSSING", { who: n < 60 ? "zq" : "bc",
          text: n < 60 ? "继续说，我已经开始联想海外话题了。" : "内容不短，我会逐段检查，别漏了哪一段的坑。" });
      }
    });
    input.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
        e.preventDefault();
        startAnalysis();
      }
    });
    $("#start-btn").addEventListener("click", startAnalysis);

    // 首页待机小台词
    const lines = [
      { who: "zq", text: "先看看，海外有没有人正在说同一件事。" },
      { who: "bc", text: "我得盯住那些“我们觉得理所当然”的表达。" },
      { who: "both", text: "一个找灵光，一个排地雷。你只管把想法写下来。" },
      { who: "zq", text: "地图上好像有一条没被走过的小路。" }
    ];
    let li = 0;
    setInterval(() => {
      if ($("#landing").classList.contains("hidden")) return;
      if (document.activeElement === input && input.value.length > 0) return;
      li = (li + 1) % lines.length;
      const line = lines[li];
      setHeroState(line.who === "bc" ? "DISCUSSING" : line.who === "both" ? "AGREE" : "IDLE", line);
    }, 6200);
  }

  function setMode(mode) {
    S.mode = mode;
    document.body.dataset.mode = mode;
    $$("#mode-switch button").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
    if (window.ArchiveUpload) window.ArchiveUpload.setEnabled(mode === "long");
    $("#input-text").placeholder = mode === "idea"
      ? "只写一个还没想清楚的想法也可以，例如：我想让美国年轻人理解中国茶文化。"
      : "粘贴品牌文案、视频脚本、营销文章，或一段故事……也可以直接拖入 TXT / MD 文件。";
    updateCount();
  }

  function applyMarket(market) {
    const value = String(market || "").trim().slice(0, 24) || "日本";
    const preset = MARKETS.includes(value);
    S.market = value;
    $$("#market-chips [data-market]").forEach((b) => {
      b.classList.toggle("active", preset ? b.dataset.market === value : b.dataset.market === "__custom");
    });
    $("#custom-market-row").classList.toggle("hidden", preset);
    $("#custom-market").value = preset ? "" : value;
    $("#custom-market-tag").textContent = preset ? "" : `当前：${value}`;
    return value;
  }

  function updateCount() {
    const value = $("#input-text").value;
    const n = value.length;
    const paragraphs = value.trim() ? value.trim().split(/\n\s*\n/).filter(Boolean).length : 0;
    $("#char-count").textContent = `${n} 字 · ${paragraphs ? `预计 ${paragraphs} 个自然段` : "自动分段"}`;
  }

  function setHeroState(state, line) {
    const stage = $("#hero-stage");
    stage.dataset.state = state;
    if (line) showBubble(line, "hero");
    setTimeout(() => { if (stage.dataset.state === state) stage.dataset.state = "IDLE"; }, 3600);
  }

  /* ------------------------------------------------------------------ 开始分析 */
  async function startAnalysis(options = {}) {
    const text = String(options.text != null ? options.text : $("#input-text").value).trim();
    const hasFile = window.ArchiveUpload && window.ArchiveUpload.hasFile();
    if (!text && !hasFile) {
      toast("先写下一点什么，或在长文模式上传一份文件。");
      $("#input-text").focus();
      return;
    }
    const btn = $("#start-btn");
    btn.disabled = true;
    $(".bt-label", btn).textContent = hasFile && !text ? "正在提取文件文本…" : "正在建立研究卷宗…";
    try {
      const fields = {
        text, mode: S.mode, market: S.market, goal: $("#goal").value,
        depth: $("#depth").value, agent: options.agent || "joint"
      };
      const request = window.ArchiveUpload
        ? window.ArchiveUpload.request(text, fields)
        : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(fields) };
      const res = await fetch(apiUrl("/api/analyze"), request);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "分析创建失败");
      S.mission = data;
      S.sourceText = data.text || text;
      S.sourceFile = data.sourceFile || null;
      S.market = data.market;
      S.depth = data.depth || fields.depth;
      if (window.ArchiveUpload) window.ArchiveUpload.complete(S.sourceText);
      enterWorkspace(data);
      connectStream(apiUrl(data.stream));
    } catch (err) {
      toast(err.message || "服务暂时不可用，请稍后再试");
    } finally {
      btn.disabled = false;
      $(".bt-label", btn).textContent = "开始研究";
    }
  }

  function enterWorkspace(meta) {
    document.body.dataset.view = "workspace";
    document.dispatchEvent(new CustomEvent("archive:view", { detail: "workspace" }));
    $("#landing").classList.add("hidden");
    $("#workspace").classList.remove("hidden");
    $("#context-home").classList.add("hidden");
    $("#context-workspace").classList.remove("hidden");
    document.body.classList.remove("sidebar-open", "context-open");
    window.scrollTo({ top: 0, behavior: "smooth" });
    S.paragraphs = meta.paragraphs || [];
    S.cards = []; S.cardMap = {}; S.search = null; S.report = null; S.arguments = [];
    S.streamDone = false; S.filter = "all"; S.paraFilter = "all"; S.lastWinner = "";
    S.depth = meta.depth || S.depth || "standard";
    S.sourceFile = meta.sourceFile || S.sourceFile;
    const missionTitle = truncate(meta.paragraphs[0]?.text || S.sourceText, 42);
    S.agent = meta.agent || "joint";
    const agentLabel = S.agent === "zq" ? "张骞主责 · 班超协同复核" : S.agent === "bc" ? "班超主责 · 张骞补充机会" : "双 Agent 联合研究";
    $("#topbar-eyebrow").textContent = `ACTIVE DOSSIER / ${meta.missionId}`;
    $("#topbar-title").textContent = missionTitle;
    $("#ws-mission").innerHTML = `
      <span class="pill market">${esc(meta.market)}</span>
      <span class="pill">${meta.mode === "idea" ? "想法模式" : "长文模式"}</span>
      <span class="pill agent">${agentLabel}</span>
      <span class="pill mid">${esc(meta.missionId)}</span>`;
    $("#mission-title").textContent = missionTitle;
    $("#mission-sub").textContent = S.agent === "zq"
      ? "本次由张骞主责寻找海外机会切口，班超仍会独立复核跨文化风险。"
      : S.agent === "bc"
        ? "本次由班超主责排查误读风险，张骞仍会独立补充可传播的机会点。"
        : "张骞寻找海外话题与情绪切口，班超检查文化默认值；每个判断都会回链到原文段落。";
    $("#stat-chars").textContent = String(S.sourceText.length);
    $("#stat-paras").textContent = String(meta.paragraphs.length);
    $("#stat-cards").textContent = "0";
    $("#context-market").textContent = meta.market;
    $("#context-mode").textContent = meta.mode === "idea" ? "想法模式" : "长文分析";
    $("#context-depth").textContent = { quick: "快速扫描", standard: "标准研究", deep: "深度研判" }[S.depth] || "标准研究";
    $("#context-source").textContent = S.sourceFile?.name || "手动输入";
    $("#report-btn").disabled = true;
    $("#cards").innerHTML = "";
    $("#cards-empty").classList.remove("hidden");
    $("#cards-count").textContent = "等待 Agent 发现…";
    $("#search-list").innerHTML = "";
    $("#search-queries").innerHTML = "";
    $("#search-count").textContent = "等待检索";
    $("#provider-note").textContent = "多 Provider 检索层 · 等待调用";
    $("#log").innerHTML = "";
    $("#agent-feed-zq").innerHTML = `<div class="agent-empty"><span>灵</span><p>正在阅读卷宗。<br>发现会盖上金色灵光印。</p></div>`;
    $("#agent-feed-bc").innerHTML = `<div class="agent-empty"><span>慎</span><p>正在阅读卷宗。<br>风险会盖上朱红核查印。</p></div>`;
    $("#agent-desk-zq").classList.remove("active");
    $("#agent-desk-bc").classList.remove("active");
    $("#zq-desk-status").textContent = "待命";
    $("#bc-desk-status").textContent = "待命";
    $("#joint-verdict").classList.remove("confirmed");
    $("#joint-status").textContent = "等待首次判断";
    $("#discovery-list").innerHTML = `<div class="context-empty" id="discovery-empty"><span>候</span><p>新发现会按时间依次归档。</p></div>`;
    $("#discovery-count").textContent = "0 条";
    renderParagraphs();
    updateProgress("research");
    setStage("IDLE", { who: "both", text: "出使开始，先从原文和海外话题两边一起查。" }, "准备出使");
    $("#stage").classList.remove("collapsed");
    $("#stage-toggle").textContent = "收起";
    addLog({ who: "both", text: "新任务已建立，原文已分段并分配 paragraph_id。" });
    document.dispatchEvent(new CustomEvent("archive:mission", { detail: {
      missionId: meta.missionId, market: meta.market, mode: meta.mode, depth: S.depth,
      agent: S.agent, paragraphs: meta.paragraphs, text: S.sourceText, sourceFile: S.sourceFile
    } }));
  }

  function updateProgress(current) {
    const order = ["input", "research", "debate", "report"];
    const completed = current === "done" ? 4 : Math.max(0, order.indexOf(current));
    $$("#progress-steps li").forEach((item, index) => {
      item.classList.toggle("done", index < completed || current === "done");
      item.classList.toggle("active", current !== "done" && index === completed);
    });
    $("#progress-label").textContent = `${completed} / 4`;
    $("#progress-bar").style.width = `${Math.max(12, completed * 25)}%`;
  }

  function updateAgentPresence(state) {
    const zqActive = ["ZHANGQIAN_EXCITED", "ZHANGQIAN_WIN", "SYNTHESIS"].includes(state) || ["DISCUSSING", "THINKING"].includes(state);
    const bcActive = ["BAN_CHOU_ALERT", "BAN_CHOU_WIN", "ARGUING", "BATTLE", "SULKING"].includes(state);
    const bothActive = ["ARGUING", "BATTLE", "DRAW", "AGREE", "CELEBRATE"].includes(state);
    $("#agent-desk-zq").classList.toggle("active", zqActive || bothActive);
    $("#agent-desk-bc").classList.toggle("active", bcActive || bothActive);
    const shortStatus = {
      ZHANGQIAN_EXCITED: "发现灵光", BAN_CHOU_ALERT: "核查风险", ARGUING: "交锋中",
      BATTLE: "论据交锋", ZHANGQIAN_WIN: "本轮占优", BAN_CHOU_WIN: "本轮占优",
      SYNTHESIS: "综合中", CELEBRATE: "已归档", AGREE: "共同确认", DRAW: "待补证"
    };
    if (shortStatus[state]) {
      if (zqActive || bothActive) $("#zq-desk-status").textContent = shortStatus[state];
      if (bcActive || bothActive) $("#bc-desk-status").textContent = shortStatus[state];
    }
    const joint = $("#joint-verdict");
    if (["AGREE", "CELEBRATE"].includes(state)) {
      joint.classList.add("confirmed");
      $("#joint-status").textContent = state === "AGREE" ? "双方一致 · 联合确认" : "研究完成 · 联合盖印";
    } else if (["ARGUING", "BATTLE", "DRAW"].includes(state)) {
      joint.classList.remove("confirmed");
      $("#joint-status").textContent = "分歧留档 · 双方意见保留";
    } else if (state === "SYNTHESIS") {
      $("#joint-status").textContent = "张骞正在综合双方意见";
    }
    if (state === "ARGUING" || state === "BATTLE") updateProgress("debate");
  }

  function addAgentRecord(line) {
    const who = line.who;
    if (!["zq", "bc"].includes(who)) return;
    const feed = who === "zq" ? $("#agent-feed-zq") : $("#agent-feed-bc");
    const empty = $(".agent-empty", feed);
    if (empty) empty.remove();
    const topic = S.stageState === "ZHANGQIAN_EXCITED" ? "发现 · 海外机会"
      : S.stageState === "BAN_CHOU_ALERT" ? "核查 · 跨文化风险"
      : ["ARGUING", "BATTLE"].includes(S.stageState) ? "交锋 · 原始论据"
      : S.stageState === "SYNTHESIS" ? "综合 · 结论整理" : "研究记录";
    const seal = S.stageState === "ZHANGQIAN_EXCITED" ? "灵光"
      : S.stageState === "BAN_CHOU_ALERT" ? "核查"
      : ["ZHANGQIAN_WIN", "BAN_CHOU_WIN"].includes(S.stageState) ? "占优" : "留档";
    const item = document.createElement("article");
    item.className = "agent-record";
    item.innerHTML = `<div class="record-meta"><span class="record-topic">${esc(topic)}</span><time>${nowTime()}</time></div><p>${esc(line.text)}</p><div class="record-foot"><span>${esc(STATE_LABEL[S.stageState]?.split(" · ")[1] || "双方意见独立保留")}</span><span class="record-seal">${seal}</span></div>`;
    feed.appendChild(item);
    while (feed.children.length > 20) feed.removeChild(feed.firstChild);
    feed.scrollTop = feed.scrollHeight;
  }

  function addDiscovery(card) {
    const list = $("#discovery-list");
    $("#discovery-empty")?.remove();
    const item = document.createElement("div");
    item.className = `discovery-item ${card.type}`;
    item.innerHTML = `<i></i><strong>${esc(card.title)}</strong><small>${esc(TYPE_LABEL[card.type])} · ${esc(card.paraId)} · 置信 ${Math.round((card.confidence || 0) * 100)}%</small>`;
    list.prepend(item);
    while (list.children.length > 8) list.removeChild(list.lastChild);
    $("#discovery-count").textContent = `${S.cards.length} 条`;
  }

  /* ------------------------------------------------------------------ SSE */
  function connectStream(url) {
    if (S.es) S.es.close();
    const es = new EventSource(url);
    S.es = es;
    const handlers = ["meta", "stage", "search", "egg", "card", "line", "argument", "synthesis", "report", "done"];
    handlers.forEach((name) => {
      es.addEventListener(name, (e) => {
        let data;
        try { data = JSON.parse(e.data); } catch (_) { return; }
        handleEvent(name, data);
      });
    });
    es.onerror = () => {
      es.close();
      if (S.es === es) S.es = null;
      if (!S.streamDone) recoverFromServer();
    };
  }

  function handleEvent(name, data) {
    if (name === "meta") {
      S.paragraphs = data.paragraphs || S.paragraphs;
      renderParagraphs();
    } else if (name === "stage") {
      applyStage(data);
    } else if (name === "line") {
      // stage 事件已携带同一句台词并完成气泡与日志渲染，这里只作为协议保留
      return;
    } else if (name === "search") {
      S.search = data;
      updateProgress("debate");
      renderSearch(data);
      addLog({ who: "both", text: `检索完成：${data.results.length} 条公开讨论，语言 ${String(data.language).toUpperCase()}。` });
    } else if (name === "egg") {
      setStage(data.kind, data.line, "彩蛋 · " + (data.note || ""));
      if (data.note) addLog({ who: "both", text: data.note });
    } else if (name === "card") {
      addCard(data);
    } else if (name === "argument") {
      S.arguments.push(data);
      const verdict = data.winner === "zq" ? "张骞论据占优" : data.winner === "bc" ? "班超论据占优" : "势均力敌";
      addLog({ who: "both", text: `【本轮交锋】${verdict}：${data.verdict}。双方意见均保留。` });
    } else if (name === "synthesis") {
      addLog({ who: "zq", text: `综合结论：${data.headline}` });
    } else if (name === "report") {
      S.report = data;
      $("#report-btn").disabled = false;
      $("#stat-cards").textContent = String(data.allCards?.length || S.cards.length);
      updateVerdicts(data);
      updateProgress("report");
      document.dispatchEvent(new CustomEvent("archive:report", { detail: data }));
    } else if (name === "done") {
      S.streamDone = true;
      if (S.es) { S.es.close(); S.es = null; }
      updateProgress("done");
      $("#joint-verdict").classList.add("confirmed");
      $("#joint-status").textContent = "研究完成 · 联合盖印";
      addLog({ who: "both", text: "出使报告已生成，印章已盖上。" });
      showReportCTA();
    }
  }

  function applyStage(data) {
    const prev = S.stageState;
    if (data.state === "ZHANGQIAN_WIN") S.lastWinner = "zq";
    if (data.state === "BAN_CHOU_WIN") S.lastWinner = "bc";
    if (data.state === "DRAW") S.lastWinner = "draw";
    setStage(data.state, data.line, data.status);
    updateAgentPresence(data.state);
    if (data.line) addLog(data.line);
    if (data.state === "SULKING") {
      const stage = $("#stage");
      stage.dataset.loser = S.lastWinner === "zq" ? "bc" : S.lastWinner === "bc" ? "zq" : "both";
    }
    if (prev === "BATTLE" && data.state === "DRAW") addLog({ who: "both", text: "两人同时停下，面面相觑。" });
  }

  function setStage(state, line, status) {
    const stage = $("#stage");
    S.stageState = state;
    stage.dataset.state = state;
    if (!["SULKING"].includes(state)) stage.dataset.loser = "";
    $("#stage-state-label").textContent = STATE_LABEL[state] || state;
    if (status) $("#stage-status").textContent = status;
    if (line) showBubble(line);
  }

  async function recoverFromServer() {
    if (!S.mission) return;
    try {
      const res = await fetch(apiUrl(`/api/missions/${S.mission.missionId}`));
      const m = await res.json();
      if (m.cards) {
        m.cards.forEach((c) => { if (!S.cardMap[c.cardId]) addCard(c); });
      }
      if (m.search) renderSearch(m.search);
      if (m.report) {
        S.report = m.report;
        $("#report-btn").disabled = false;
        updateVerdicts(m.report);
        updateProgress("done");
        document.dispatchEvent(new CustomEvent("archive:report", { detail: m.report }));
        showReportCTA();
      }
      S.streamDone = true;
      addLog({ who: "both", text: "已从服务端补齐本次出使状态。" });
    } catch (_) { /* ignore */ }
  }

  /* ------------------------------------------------------------------ 气泡 / 日志 */
  function showBubble(line, scope = "stage") {
    const who = line.who || "both";
    const name = WHO_NAME[who] || "";
    let el;
    if (scope === "hero") {
      el = $("#hero-bubble");
      $$("#hero-stage .bubble").forEach((b) => b.classList.toggle("show", b === el));
    } else {
      $$("#stage .bubble").forEach((b) => {
        const show = who === "both" ? b.classList.contains("both") : b.classList.contains(who);
        b.classList.toggle("show", show);
      });
      el = who === "both" ? $("#bubble-both") : who === "bc" ? $("#bubble-bc") : $("#bubble-zq");
    }
    if (!el) return;
    clearTimeout(S.bubbleTimers[who]);
    const isHero = scope === "hero";
    el.dataset.base = `${name ? `<span class="bubble-name">${name}</span>` : ""}${esc(line.text)}`;
    typeInto(el, name, line.text);
    const hold = isHero ? 4200 : Math.min(7200, 2600 + line.text.length * 55);
    S.bubbleTimers[who] = setTimeout(() => {
      if (isHero) el.classList.remove("show");
      else if (el.classList.contains("show")) el.classList.remove("show");
    }, hold);
  }

  function typeInto(el, name, text) {
    if (S.typeTimers[el.id]) clearInterval(S.typeTimers[el.id]);
    const prefix = name ? `<span class="bubble-name">${name}</span>` : "";
    let i = 0;
    el.innerHTML = prefix + `<span class="txt"></span><span class="caret"></span>`;
    const target = $(".txt", el);
    const timer = setInterval(() => {
      i = Math.min(text.length, i + 2);
      target.textContent = text.slice(0, i);
      if (i >= text.length) {
        clearInterval(timer);
        delete S.typeTimers[el.id];
        el.innerHTML = prefix + esc(text);
      }
    }, 26);
    S.typeTimers[el.id] = timer;
  }

  function addLog(line) {
    if (!line || !line.text) return;
    const who = line.who || "both";
    const log = $("#log");
    const empty = $(".log-empty", log);
    if (empty) empty.remove();
    const item = document.createElement("div");
    item.className = `log-item ${who}`;
    item.innerHTML = `<time>${nowTime()}</time><span class="who">${esc(WHO_NAME[who] || "")}</span><span>${esc(line.text)}</span>`;
    log.appendChild(item);
    while (log.children.length > 40) log.removeChild(log.firstChild);
    log.scrollTop = log.scrollHeight;
    addAgentRecord(line);
  }

  /* ------------------------------------------------------------------ 原文 */
  function renderParagraphs() {
    const wrap = $("#paragraphs");
    wrap.innerHTML = S.paragraphs.map((p) => {
      const has = S.cards.some((c) => c.paraId === p.id);
      return `<div class="paragraph" data-pid="${esc(p.id)}">
        <span class="pid">${esc(p.id)}</span>
        <span class="ptext">${esc(p.text)}</span>
        <span class="dots"></span>
      </div>`;
    }).join("") || `<div class="para-empty">暂无可显示段落</div>`;
    refreshParaDots();
    $$(".paragraph", wrap).forEach((el) => {
      el.addEventListener("click", () => focusParagraph(el.dataset.pid));
    });
  }

  function refreshParaDots() {
    $$(".paragraph").forEach((el) => {
      const pid = el.dataset.pid;
      const related = S.cards.filter((c) => c.paraId === pid);
      const dots = $(".dots", el);
      if (dots) {
        dots.innerHTML = related.map((c) => {
          const color = c.type === "insight" ? "#c9973f" : c.type === "mine" ? "#a93a30" : "#2f6b5e";
          return `<i title="${TYPE_LABEL[c.type]}" style="background:${color}"></i>`;
        }).join("");
      }
      el.classList.toggle("filtered-out", S.paraFilter === "hit" && !related.length);
      const has = related.length > 0;
      if (!has) el.classList.remove("related");
    });
  }

  function focusParagraph(pid) {
    const el = $(`.paragraph[data-pid="${pid}"]`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      el.classList.remove("flash");
      void el.offsetWidth;
      el.classList.add("flash");
      setTimeout(() => el.classList.remove("flash"), 1800);
    }
    const related = S.cards.filter((c) => c.paraId === pid);
    if (related.length) {
      S.filter = "all"; updateFilterUI();
      $$(".card").forEach((el) => applyFilter(el, S.cardMap[el.dataset.cardId]));
      related.forEach((c) => {
        const card = $(`.card[data-card-id="${c.cardId}"]`);
        if (card) card.classList.add("related");
      });
      setTimeout(() => related.forEach((c) => {
        const card = $(`.card[data-card-id="${c.cardId}"]`);
        if (card) card.classList.remove("related");
      }), 3600);
      const first = $(`.card[data-card-id="${related[0].cardId}"]`);
      if (first) first.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  function locateCard(cid) {
    const card = S.cardMap[cid];
    if (!card) return;
    const para = $(`.paragraph[data-pid="${card.paraId}"]`);
    if (para) {
      para.scrollIntoView({ behavior: "smooth", block: "center" });
      para.classList.remove("flash");
      void para.offsetWidth;
      para.classList.add("flash");
      setTimeout(() => para.classList.remove("flash"), 1800);
    }
  }

  /* ------------------------------------------------------------------ 搜索面板 */
  function renderSearch(data) {
    const results = data.results || [];
    $("#search-count").textContent = `${results.length} 条 · ${String(data.language || "").toUpperCase()}`;
    $("#search-queries").innerHTML = (data.queries || []).slice(0, 4)
      .map((q) => `<span>${esc(q)}</span>`).join("");
    $("#search-list").innerHTML = results.slice(0, 10).map((r) => `
      <div class="search-item">
        <div class="si-top">
          <span class="si-provider">${esc(r.provider)}</span>
          <span class="si-kind">${esc(KIND_LABEL[r.kind] || r.kind)}</span>
          <span>${esc(r.platform)}</span>
          <span class="si-rel">REL ${r.relevance}</span>
        </div>
        <div class="si-title">${esc(r.title)}</div>
        <div class="si-snip">${esc(r.snippet)}</div>
      </div>`).join("") || `<div class="log-empty">暂无检索结果，相关判断将降级为待验证。</div>`;
    const providers = (data.providers || []).map((p) => `${p.name}${p.live ? "（实时）" : "（演示）"}`).join(" · ");
    $("#provider-note").textContent = `${providers || "多 Provider"} · 目标语言 ${String(data.language || "").toUpperCase()} · 演示结果可在 server/search.py 替换为真实 API`;
  }

  /* ------------------------------------------------------------------ 判断卡 */
  function addCard(card) {
    if (S.cardMap[card.cardId]) return;
    S.cardMap[card.cardId] = card;
    S.cards.push(card);
    $("#cards-empty").classList.add("hidden");
    const el = document.createElement("article");
    el.className = `card${card.primary ? " primary" : ""}`;
    el.dataset.type = card.type;
    el.dataset.cardId = card.cardId;
    el.innerHTML = cardInner(card);
    $("#cards").appendChild(el);
    refreshParaDots();
    $("#stat-cards").textContent = String(S.cards.length);
    addDiscovery(card);
    $("#cards-count").textContent = `${S.cards.length} 张 · 灵光 ${S.cards.filter(c => c.type === "insight").length} / 地雷 ${S.cards.filter(c => c.type === "mine").length} / 保留 ${S.cards.filter(c => c.type === "keep").length}`;
    applyFilter(el, card);
    // 短促提示，不打断剧场
    addLog({
      who: card.type === "insight" ? "zq" : card.type === "mine" ? "bc" : "both",
      text: `${TYPE_LABEL[card.type]}卡：${card.title}`
    });
  }

  function cardInner(card) {
    const conf = Math.round((card.confidence || 0) * 100);
    const verdict = card.verdict || (card.confidence >= 0.6 ? "建议采纳" : "待验证");
    const tags = (card.tags || []).slice(0, 4).map((t) => `<span class="tag">${esc(t)}</span>`).join("");
    const seal = card.type === "insight" ? "灵" : card.type === "mine" ? "险" : "合";
    return `
      <span class="discovery-seal">${seal}</span>
      <div class="card-top">
        <span class="type-badge">${TYPE_LABEL[card.type]}</span>
        ${card.primary ? `<span class="primary-badge">本轮主要判断</span>` : ""}
        <span class="verdict-badge" data-v="${esc(verdict)}">${esc(verdict)}</span>
      </div>
      <h3>${esc(card.title)}</h3>
      <div class="quote"><b>${esc(card.paraId)}</b><span>「${esc(card.quote)}」</span></div>
      <p class="claim">${esc(card.claim)}</p>
      <div class="meta-row">
        <div class="tags">${tags}</div>
        <div class="conf">置信 ${conf}%<div class="conf-bar"><i style="width:${conf}%"></i></div></div>
      </div>
      <div class="card-actions">
        <button class="act" data-act="locate" type="button">定位原文</button>
        <button class="act" data-act="detail" type="button">双方原始意见</button>
        <button class="act keep" data-act="keep" type="button">保留此表达</button>
        <button class="act" data-act="modify" type="button">接受修改</button>
      </div>
      <div class="card-detail hidden"></div>
      <div class="decision-flag hidden"></div>`;
  }

  function buildDetail(card) {
    const evidence = (card.evidence || []).map((e) => `
      <div class="ev ${e.demo ? "demo" : ""}">
        <div class="ev-top"><b>${esc(e.provider)}</b><span>${esc(e.platform)}</span><span>REL ${e.relevance}</span></div>
        <div class="ev-title">${esc(e.title)}</div>
        <div class="ev-snip">${esc(e.snippet)}</div>
      </div>`).join("") || `<div class="ev-snip">暂无足够公开证据，本条应按“待验证”处理。</div>`;
    return `
      <div class="detail-block"><b>为什么这样判断</b><p>${esc(card.why || "")}</p></div>
      ${card.direction ? `<div class="detail-block"><b>可能的误读方向</b><p>${esc(card.direction)}</p></div>` : ""}
      <div class="detail-block"><b>适用边界</b><p>${esc(card.boundary || "")}</p></div>
      <div class="detail-block"><b>${card.type === "mine" ? "修改方向" : "操作建议"}</b><p>${esc(card.suggestion || "")}</p></div>
      <div class="detail-block"><b>公开讨论依据</b><div class="evidence">${evidence}</div></div>
      <div class="detail-block">
        <b>追问张骞 / 班超</b>
        <div class="ask-box">
          <input type="text" data-ask-input placeholder="例如：这段为什么会被误读？" maxlength="120" />
          <button type="button" data-act="ask">追问</button>
        </div>
        <div class="ask-reply"></div>
      </div>`;
  }

  document.addEventListener("click", (e) => {
    const cardEl = e.target.closest(".card");
    if (!cardEl) return;
    const cid = cardEl.dataset.cardId;
    const card = S.cardMap[cid];
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (!act || !card) return;

    if (act === "locate") return locateCard(cid);
    if (act === "detail") {
      const detail = $(".card-detail", cardEl);
      if (detail.classList.contains("hidden")) {
        if (!detail.dataset.built) {
          detail.innerHTML = buildDetail(card);
          detail.dataset.built = "1";
        }
        detail.classList.remove("hidden");
        e.target.closest("[data-act]").textContent = "收起依据";
      } else {
        detail.classList.add("hidden");
        e.target.closest("[data-act]").textContent = "双方原始意见";
      }
      return;
    }
    if (act === "keep" || act === "modify") return decideCard(cardEl, card, act === "keep" ? "keep" : "modify");
    if (act === "ask") {
      const input = $("[data-ask-input]", cardEl);
      askCard(cardEl, card, input ? input.value.trim() : "");
    }
  });

  async function decideCard(el, card, decision) {
    if (!S.mission) return;
    const flag = $(".decision-flag", el);
    flag.classList.remove("hidden");
    flag.textContent = decision === "keep" ? "已记录：用户保留该表达，报告不会强制修改。" : "已记录：接受修改方向，报告将采用调整建议。";
    $$(".act", el).forEach((b) => { if (["keep", "modify"].includes(b.dataset.act)) b.disabled = true; });
    try {
      const res = await fetch(apiUrl(`/api/missions/${S.mission.missionId}/cards/${card.cardId}/decision`), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision })
      });
      const data = await res.json();
      card.decision = decision;
      if (decision === "keep") card.verdict = "用户保留";
      const badge = $(".verdict-badge", el);
      if (badge && card.verdict) { badge.dataset.v = card.verdict; badge.textContent = card.verdict; }
      if (S.report) {
        [S.report.allCards || [], S.report.mainCards || []].forEach((list) => list.forEach((entry) => {
          if (entry.cardId === card.cardId) {
            entry.decision = decision;
            if (decision === "keep") entry.verdict = "用户保留";
          }
        }));
        if (decision === "keep" && ["keep", "insight"].includes(card.type) && !(S.report.keepItems || []).some((entry) => entry.cardId === card.cardId)) {
          (S.report.keepItems = S.report.keepItems || []).push(card);
        }
        document.dispatchEvent(new CustomEvent("archive:report", { detail: S.report }));
      }
      if (data.reply) addLog(data.reply);
      if (S.streamDone) {
        setStage(decision === "keep" ? "AGREE" : "THINKING", null,
          decision === "keep" ? "用户选择保留 · 已记入卷轴" : "用户接受修改 · 报告更新");
        setTimeout(() => setStage("IDLE", null, "任务完成 · 已盖章"), 2600);
      }
    } catch (_) {
      toast("记录失败，但你的选择已在本地展示。");
    }
  }

  async function askCard(el, card, question) {
    if (!S.mission) return;
    if (!question) { toast("先写一句你想追问的内容。"); return; }
    const reply = $(".ask-reply", el);
    reply.innerHTML = `<div class="rp syn">张骞与班超正在翻卷轴…</div>`;
    try {
      const res = await fetch(apiUrl(`/api/missions/${S.mission.missionId}/ask`), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cardId: card.cardId, question })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "追问失败");
      reply.innerHTML = data.replies.map((r) => `
        <div class="rp ${r.who}"><b>${esc(r.name)}</b>${esc(r.text)}</div>`).join("") +
        `<div class="rp syn"><b>张骞综合</b>${esc(data.synthesis)}</div>`;
    } catch (err) {
      reply.innerHTML = `<div class="rp bc">${esc(err.message || "追问失败")}</div>`;
    }
  }

  function applyFilter(el, card) {
    el.style.display = S.filter === "all" || card.type === S.filter ? "" : "none";
  }

  $("#card-filters").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-filter]");
    if (!btn) return;
    S.filter = btn.dataset.filter;
    updateFilterUI();
    $$(".card").forEach((el) => applyFilter(el, S.cardMap[el.dataset.cardId]));
  });

  function updateFilterUI() {
    $$("#card-filters .filter").forEach((b) => b.classList.toggle("active", b.dataset.filter === S.filter));
  }

  $$("[data-para-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      S.paraFilter = btn.dataset.paraFilter;
      $$("[data-para-filter]").forEach((b) => b.classList.toggle("active", b === btn));
      refreshParaDots();
    });
  });

  function updateVerdicts(report) {
    (report.allCards || []).forEach((c) => {
      S.cardMap[c.cardId] = Object.assign(S.cardMap[c.cardId] || {}, c);
      const el = $(`.card[data-card-id="${c.cardId}"]`);
      if (el && c.verdict) {
        const badge = $(".verdict-badge", el);
        if (badge) { badge.dataset.v = c.verdict; badge.textContent = c.verdict; }
      }
    });
  }

  /* ------------------------------------------------------------------ 报告 */
  function showReportCTA() {
    clearTimeout(S.reportTimer);
    S.reportTimer = setTimeout(() => {
      if (!S.report) return;
      toast("出使报告已生成，点击右上角「查看报告」或这里打开。", "查看报告", openReport);
    }, 2300);
  }

  function openReport() {
    if (!S.report) { toast("报告还在整理，稍等一下。"); return; }
    $("#report-body").innerHTML = reportHTML(S.report);
    const overlay = $("#report-overlay");
    overlay.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    const sheet = $("#report-sheet");
    sheet.classList.remove("stamped");
    void sheet.offsetWidth;
    setTimeout(() => sheet.classList.add("stamped"), 260);
  }

  function reportHTML(r) {
    const score = r.opportunityScore || 0;
    const all = r.allCards || r.mainCards || [];
    const opportunities = all.filter((c) => c.type === "insight").slice(0, 5);
    const risks = all.filter((c) => c.type === "mine").slice(0, 5);
    const keeps = (r.keepItems || all.filter((c) => c.type === "keep")).slice(0, 4);
    const counts = r.counts || {};
    const opportunityHTML = opportunities.map((c) => `
      <article class="rp-card" data-type="${c.type}">
        <div class="rc-type">${c.primary ? "主要机会" : "海外机会"} · ${esc(c.paraId)}</div>
        <h4>${esc(c.title)}</h4><p>${esc(c.suggestion || c.claim || "")}</p>
        <div class="rc-verdict"><span>${esc(c.verdict || "建议采纳")}</span><span>置信 ${Math.round((c.confidence || 0) * 100)}%</span></div>
      </article>`).join("");
    const riskHTML = risks.map((c) => {
      const riskScore = c.score || Math.round((c.confidence || 0) * 100);
      const level = c.risk_type === "敏感表达" || riskScore >= 78 ? ["高", "high"] : riskScore >= 62 ? ["中", "medium"] : ["低", "low"];
      return `<article class="rp-card" data-type="mine">
        <div class="rc-type">跨文化风险 · ${esc(c.risk_type || "语境检查")} · ${esc(c.paraId)}</div>
        <h4>${esc(c.title)}</h4><p>${esc(c.suggestion || c.claim || "")}</p>
        ${c.direction ? `<p class="risk-direction">误读方向：${esc(c.direction)}</p>` : ""}
        <div class="rc-verdict"><span class="risk-level risk-${level[1]}">${level[0]}风险</span><span>${esc(c.verdict || "待验证")} · ${Math.round((c.confidence || 0) * 100)}%</span></div>
      </article>`;
    }).join("");
    const conflict = (r.conflict || []).map((x) => {
      const label = x.winner === "zq" ? "张骞本轮论据占优" : x.winner === "bc" ? "班超本轮论据占优" : "势均力敌 · 标记待验证";
      return `<div class="item"><b>${esc(x.paraId)}</b><span><strong>${label}</strong><br>${esc(x.text)}</span></div>`;
    }).join("");
    const signals = (r.searchSignals || []).map((s) => `
      <div class="sig"><span class="sig-p">${esc(s.provider)}</span><span class="sig-body"><b>${esc(s.title)}</b><span>${esc(s.snippet)}</span></span></div>`).join("");
    const actions = (r.actions || []).map((a) => `<div class="rp-action" data-action><span class="chk">✓</span><span>${esc(a)}</span></div>`).join("");
    const keepHTML = keeps.map((k) => `<div class="k"><b>${esc(k.title)}</b><span>${esc(k.suggestion || "保留原表达，并补足当地读者所需语境。")}</span></div>`).join("");
    return `
      <div class="rp-head">
        <div><div class="rp-kicker">SILK ROAD ARCHIVE · 出海机会报告</div><h2>${esc(r.headline)}</h2><div class="rp-meta">卷宗 ${esc(r.missionId)} · 目标市场 ${esc(r.market)} · ${esc(r.createdAt)}</div></div>
        <div class="rp-score"><div class="score-ring" style="--p:${score}"><b>${score}<small>/100</small></b></div><span>机会综合分</span></div>
      </div>
      <div class="rp-report-grid">
        <section class="rp-section full"><h3><span class="rp-section-number">01</span>核心结论 <em>张骞综合 · 双方意见均保留</em></h3>
          <div class="rp-core-layout"><div><p class="rp-summary">${esc(r.summary)}</p>${r.dualNote ? `<div class="rp-dual"><b>双面性</b><span>${esc(r.dualNote)}</span></div>` : ""}</div>
          <div class="core-facts"><div><b>${counts.insight ?? opportunities.length}</b><span>海外机会</span></div><div><b>${counts.mine ?? risks.length}</b><span>跨文化风险</span></div><div><b>${(r.conflict || []).length}</b><span>分歧议题</span></div></div></div>
          ${keepHTML ? `<div class="rp-keep">${keepHTML}</div>` : ""}
        </section>
        <section class="rp-section"><h3><span class="rp-section-number">02</span>海外机会 <em>灵光发现 · 金印</em></h3><div class="rp-cards">${opportunityHTML || `<div class="rp-empty">本轮证据不足以形成机会判断，建议补充具体人物与使用场景。</div>`}</div></section>
        <section class="rp-section"><h3><span class="rp-section-number">03</span>跨文化风险 <em>低 / 中 / 高 · 红印</em></h3><div class="rp-cards">${riskHTML || `<div class="rp-empty">未识别到明确文化风险；仍建议用小样本测试验证当地理解。</div>`}</div></section>
        <section class="rp-section"><h3><span class="rp-section-number">04</span>辩论记录 <em>交锋胜负不覆盖判断</em></h3><div class="rp-list">${conflict || `<div class="rp-empty">本轮没有实质性分歧，双方按共同留档原则完成确认。</div>`}</div></section>
        <section class="rp-section"><h3><span class="rp-section-number">05</span>最终建议 <em>点击可标记执行</em></h3><div class="rp-actions">${actions || `<div class="rp-empty">暂无行动项。</div>`}</div></section>
        <section class="rp-section full"><h3><span class="rp-section-number">06</span>证据来源 <em>${(r.searchSignals || []).length} 条公开讨论 · 演示来源明确标记</em></h3><div class="rp-signal">${signals || `<div class="rp-empty">检索样本不足，相关判断已降级为待验证。</div>`}</div></section>
      </div>
      <div class="rp-foot">${esc(r.disclaimer || "")}<br>本报告由张骞与班超双 Agent 协同生成：灵光不抵消风险，风险不否定灵光；动画中的胜负仅代表本轮论据交锋，不代表任何一方永远正确。</div>
      <div class="rp-stamp">联合确认<small>ZHANG QIAN × BAN CHAO</small></div>`;
  }

  function closeReport() {
    $("#report-overlay").classList.add("hidden");
    document.body.style.overflow = "";
  }

  function reportToText(r) {
    const lines = [];
    lines.push("【出海机会报告】" + r.headline);
    lines.push(`任务：${r.missionId}　目标市场：${r.market}　机会综合分：${r.opportunityScore}/100`);
    lines.push("");
    lines.push("张骞综合：");
    lines.push(r.summary);
    if (r.dualNote) lines.push("双面性：" + r.dualNote);
    lines.push("");
    const allCards = r.allCards || r.mainCards || [];
    lines.push("海外机会：");
    allCards.filter((c) => c.type === "insight").forEach((c, i) => {
      lines.push(`${i + 1}. ${c.title}`);
      lines.push(`   建议：${c.suggestion || ""}`);
      lines.push(`   结论：${c.verdict || ""}（置信 ${Math.round((c.confidence || 0) * 100)}%）`);
    });
    lines.push("");
    lines.push("跨文化风险：");
    allCards.filter((c) => c.type === "mine").forEach((c, i) => {
      const riskScore = c.score || Math.round((c.confidence || 0) * 100);
      const level = c.risk_type === "敏感表达" || riskScore >= 78 ? "高" : riskScore >= 62 ? "中" : "低";
      lines.push(`${i + 1}. [${level}风险] ${c.title}`);
      lines.push(`   修改方向：${c.suggestion || ""}`);
      if (c.direction) lines.push(`   误读方向：${c.direction}`);
    });
    if (r.conflict?.length) {
      lines.push("");
      lines.push("论据交锋：");
      r.conflict.forEach((x) => lines.push(`- ${x.paraId}：${x.text}`));
    }
    lines.push("");
    lines.push("海外话题依据：");
    (r.searchSignals || []).forEach((s) => lines.push(`- [${s.provider}] ${s.title}：${s.snippet}`));
    lines.push("");
    lines.push("行动清单：");
    (r.actions || []).forEach((a, i) => lines.push(`${i + 1}. ${a}`));
    if (r.keepItems?.length) {
      lines.push("");
      lines.push("文化保留项：");
      r.keepItems.forEach((k) => lines.push(`- ${k.title}：${k.suggestion || ""}`));
    }
    lines.push("");
    lines.push(r.disclaimer || "");
    return lines.join("\n");
  }

  async function copyReport() {
    if (!S.report) return;
    const text = reportToText(S.report);
    try {
      await navigator.clipboard.writeText(text);
      toast("报告已复制到剪贴板。");
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text; document.body.appendChild(ta); ta.select();
      document.execCommand("copy"); ta.remove();
      toast("报告已复制。");
    }
  }

  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-action]")) e.target.closest("[data-action]").classList.toggle("on");
  });

  /* ------------------------------------------------------------------ 顶部导航 */
  $("#report-btn").addEventListener("click", openReport);
  $("#close-report").addEventListener("click", closeReport);
  $("#copy-report").addEventListener("click", copyReport);
  $("#print-report").addEventListener("click", () => window.print());
  $("#report-overlay").addEventListener("click", (e) => {
    if (e.target.id === "report-overlay") closeReport();
  });
  $("#stage-toggle").addEventListener("click", () => {
    const stage = $("#stage");
    stage.classList.toggle("collapsed");
    $("#stage-toggle").textContent = stage.classList.contains("collapsed") ? "展开" : "收起";
  });
  $("#skip-btn").addEventListener("click", skipAnimation);

  async function skipAnimation() {
    if (!S.mission || S.streamDone) return;
    if (S.es) { S.es.close(); S.es = null; }
    for (let i = 0; i < 8; i++) {
      await recoverFromServer();
      if (S.report) break;
      await new Promise((r) => setTimeout(r, 450));
    }
    S.streamDone = true;
    setStage("CELEBRATE", { who: "both", text: "已跳过等待。所有判断和报告都已经放在桌面上了。" }, "任务完成 · 已盖章");
    if (S.report) showReportCTA();
    else toast("分析仍在生成，稍后再点一次「跳过动画」或等待完成。");
  }
  $("#edit-btn").addEventListener("click", () => backToEdit(true));
  $("#new-btn").addEventListener("click", () => backToEdit(false));
  $("#ws-home").addEventListener("click", () => backToEdit(true));

  function backToEdit(keepText) {
    if (S.es) { S.es.close(); S.es = null; }
    closeReport();
    document.body.dataset.view = "landing";
    document.body.classList.remove("sidebar-open", "context-open");
    document.dispatchEvent(new CustomEvent("archive:view", { detail: "landing" }));
    $("#workspace").classList.add("hidden");
    $("#inspiration")?.classList.add("hidden");
    $("#landing").classList.remove("hidden");
    $("#context-workspace").classList.add("hidden");
    $("#context-home").classList.remove("hidden");
    $("#topbar-eyebrow").textContent = "研究台 / 新建卷宗";
    $("#topbar-title").textContent = "未命名出海研究";
    $("#ws-mission").innerHTML = "";
    if (keepText) {
      $("#input-text").value = S.sourceText;
    } else {
      S.sourceText = "";
      S.sourceFile = null;
      S.agent = "joint";
      if (window.ArchiveUpload) window.ArchiveUpload.reset(true);
      else $("#input-text").value = "";
    }
    updateCount();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  document.addEventListener("archive:new", () => backToEdit(false));
  document.addEventListener("archive:toast", (event) => toast(event.detail));
  document.addEventListener("archive:load", (event) => {
    const item = event.detail;
    backToEdit(false);
    setMode(item.mode || "long");
    applyMarket(item.market || "日本");
    $("#depth").value = item.depth || "standard";
    $("#input-text").value = item.sourceText || "";
    updateCount();
    $("#input-text").focus();
  });
  document.addEventListener("archive:open-report", (event) => {
    if (!event.detail?.report) return;
    S.report = event.detail.report;
    openReport();
  });

  /* ------------------------------------------------------------------ Toast */
  let toastEl = null;
  function toast(msg, actionLabel, action) {
    if (toastEl) toastEl.remove();
    toastEl = document.createElement("div");
    toastEl.className = "toast";
    toastEl.innerHTML = `<span>${esc(msg)}</span>`;
    if (actionLabel) {
      const b = document.createElement("button");
      b.textContent = actionLabel;
      b.addEventListener("click", () => { action(); toastEl?.remove(); toastEl = null; });
      toastEl.appendChild(b);
    }
    document.body.appendChild(toastEl);
    requestAnimationFrame(() => toastEl.classList.add("show"));
    const hide = setTimeout(() => {
      toastEl?.classList.remove("show");
      setTimeout(() => { toastEl?.remove(); toastEl = null; }, 350);
    }, actionLabel ? 6500 : 3200);
    toastEl._hide = hide;
  }

  function truncate(s, n) {
    s = String(s || "").replace(/\s+/g, " ").trim();
    return s.length > n ? s.slice(0, n - 1) + "…" : s;
  }

  /* ------------------------------------------------------------------ 启动 */
  window.ArchiveApp = {
    launch({ text, market, agent, goal, mode = "long" } = {}) {
      if (window.ArchiveUpload) window.ArchiveUpload.reset(false);
      document.dispatchEvent(new CustomEvent("archive:view", { detail: "landing" }));
      document.body.dataset.view = "landing";
      $("#inspiration")?.classList.add("hidden");
      $("#workspace").classList.add("hidden");
      $("#landing").classList.remove("hidden");
      $("#context-workspace").classList.add("hidden");
      $("#context-home").classList.remove("hidden");
      setMode(mode);
      applyMarket(market || "日本");
      $("#goal").value = goal || "";
      $("#input-text").value = String(text || "");
      updateCount();
      startAnalysis({ text: String(text || ""), agent: agent || "joint" });
    },
    applyMarket,
    toast,
    openInspiration: () => document.dispatchEvent(new CustomEvent("archive:inspiration")),
    goHome: backToEdit
  };

  initLanding();
  updateCount();
})();
