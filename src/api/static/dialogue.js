/* Same-origin client for the typed /api/v1 dialogue API. No demo data or HTML rendering. */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const STORAGE_PREFIX = "cyberlife.archive.v1";
  const state = { storageKey: STORAGE_PREFIX, identity: null, character: null, session: null, busy: false, drafts: new Map() };

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  function showError(error) {
    $("error").textContent = error instanceof Error ? error.message : String(error);
    $("error").classList.remove("hidden");
    $("error").scrollIntoView({ block: "nearest" });
  }

  function setBusy(busy) {
    state.busy = busy;
    document.querySelectorAll("button, input, textarea, select").forEach((control) => { control.disabled = busy; });
    $("create-session").disabled = busy || !state.character;
    $("send-message").disabled = busy || !state.session || !matchesCharacter(state.session);
    $("topic-form").setAttribute("aria-busy", String(busy));
    $("chat-form").setAttribute("aria-busy", String(busy));
  }

  async function action(operation) {
    if (state.busy) return;
    $("error").classList.add("hidden");
    setBusy(true);
    try {
      await operation();
    } catch (error) {
      showError(error);
    } finally {
      setBusy(false);
    }
  }

  async function api(path, payload) {
    let response;
    try {
      response = await fetch(`/api/v1${path}`, {
        method: payload === undefined ? "GET" : "POST",
        headers: payload === undefined ? { Accept: "application/json" } : {
          Accept: "application/json", "Content-Type": "application/json",
        },
        body: payload === undefined ? undefined : JSON.stringify(payload),
        signal: AbortSignal.timeout(180000),
        credentials: "same-origin",
      });
    } catch (error) {
      const recovery = path === "/sessions"
        ? "若服务已创建会话但未返回编号，本版本无法在界面找回该会话；请检查本地数据库后再决定是否重新开题。"
        : "请求可能已保存，请先重新加载记录，不要立即重复提交。";
      throw new Error(`网络请求失败或等待超时：${error.message}。${recovery}`);
    }
    let data;
    try {
      data = await response.json();
    } catch (error) {
      throw new Error(`服务返回了无法解析的响应（${response.status}）：${error.message}。请检查服务端日志，并重新加载记录后再决定是否重试。`);
    }
    if (!response.ok) {
      const detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
      throw new Error(`请求失败（${response.status}）：${detail}${data.violations ? `\n${data.violations.join("、")}` : ""}`);
    }
    return data;
  }

  function restoreIdentity(viewerId) {
    state.storageKey = viewerId === null ? STORAGE_PREFIX : `${STORAGE_PREFIX}.${viewerId}`;
    $("access-mode").textContent = viewerId === null ? "本机单用户模式" : "评委体验模式";
    $("access-detail").textContent = viewerId === null ? "此浏览器的本机会话" : "当前账号的独立会话";
    let raw;
    try {
      raw = localStorage.getItem(state.storageKey);
    } catch (error) {
      throw new Error(`无法读取浏览器会话索引：${error.message}。请允许此站点使用本地存储，再刷新页面；系统没有更换你的身份标识。`);
    }
    if (raw === null) {
      state.identity = { user_id: viewerId ?? `visitor-${crypto.randomUUID()}`, sessions: [], active: null };
      saveIdentity();
      return;
    }
    let parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (error) {
      throw new Error(`浏览器会话索引不是有效 JSON：${error.message}。请先备份 ${state.storageKey}，再手动修复。`);
    }
    if (!parsed || typeof parsed.user_id !== "string" || (viewerId !== null && parsed.user_id !== viewerId)
      || !Array.isArray(parsed.sessions)
      || !parsed.sessions.every((id) => typeof id === "string")
      || !(parsed.active === null || typeof parsed.active === "string")) {
      throw new Error(`本浏览器的会话索引无效。请先备份浏览器存储，再手动处理 ${state.storageKey}。`);
    }
    state.identity = parsed;
  }

  function saveIdentity(identity = state.identity) {
    try {
      localStorage.setItem(state.storageKey, JSON.stringify(identity));
    } catch (error) {
      throw new Error(`浏览器会话索引写入失败：${error.message}。请检查此站点的存储权限或空间后重试；服务器记录未因此删除，当前会话不会被静默切换。`);
    }
  }

  function renderSessions() {
    const list = $("session-list");
    list.replaceChildren();
    if (!state.identity.sessions.length) list.append(node("p", "还没有话题会话。", "fineprint"));
    for (const sid of [...state.identity.sessions].reverse()) {
      const button = node("button", sid.slice(0, 18), "session-link");
      button.type = "button";
      button.title = sid;
      button.setAttribute("aria-current", String(state.session?.session_id === sid));
      button.addEventListener("click", () => action(() => openSession(sid)));
      list.append(button);
    }
  }

  function matchesCharacter(session) {
    return state.character && session.character_id === state.character.character_id
      && session.character_version === state.character.persona_version;
  }

  function renderCharacter(character) {
    $("character-name").textContent = character.display_name;
    $("character-seal").textContent = Array.from(character.display_name)[0];
    $("character-meta").textContent = `${character.simulated_period.label} · 人设 ${character.persona_version}`;
    $("character-boundaries").textContent = character.knowledge_boundary;
    const evidence = $("character-evidence");
    evidence.replaceChildren();
    for (const section of character.persona_sections) {
      const item = node("article", undefined, "memory");
      item.append(node("strong", section.title), node("p", section.text), node("small", `关联依据：${section.claim_ids.join("、")}`));
      evidence.append(item);
    }
    for (const claim of character.evidence_index) {
      const item = node("article", undefined, "memory");
      item.append(node("strong", claim.claim_id), node("p", claim.text), node("small", `${claim.source_ref} · ${claim.period} · 信心判断 ${claim.confidence}`));
      evidence.append(item);
    }
    $("connection").textContent = "档案馆已连接";
  }

  function sourceLink(label, value) {
    const link = node("a", label);
    let url;
    try {
      url = new URL(value);
    } catch {
      return node("span", label);
    }
    if (!["https:", "http:"].includes(url.protocol) || url.username || url.password) {
      return node("span", label);
    }
    link.href = url.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.referrerPolicy = "no-referrer";
    return link;
  }

  function renderTopic(topic) {
    const target = $("topic-details");
    target.replaceChildren();
    if (!topic) {
      target.append(node("p", "这是早期基础会话，没有固定话题材料。可继续普通对话，或新建话题会话。"));
      return;
    }
    target.append(sourceLink(topic.title, topic.url), node("p", `${topic.content_type} · 作者：${topic.author || "未提供"} · 获取：${topic.retrieved_at}`), node("pre", topic.text));
  }

  function renderTurns(turns) {
    const target = $("turns");
    target.replaceChildren();
    if (!turns.length) target.append(node("p", "材料已固定。请在下方发送第一条评论；系统不会自动调用模型。", "fineprint"));
    for (const turn of turns) {
      const article = node("article", undefined, `turn ${turn.role === "user" ? "user" : "assistant"}`);
      const header = node("header");
      const speaker = matchesCharacter(state.session) ? state.character.display_name : state.session.character_id;
      header.append(node("strong", turn.role === "user" ? "你的评论" : `${speaker} · AI 模拟`), node("span", turn.created_at));
      article.append(header, node("p", turn.text, "turn-text"));
      if (turn.citations.length) {
        const details = node("details", undefined, "citations");
        details.append(node("summary", "关联依据编号 / 用户材料（并非逐句核验）"));
        const list = node("ul");
        for (const citation of turn.citations) {
          const claim = matchesCharacter(state.session)
            ? state.character.evidence_index.find((item) => item.claim_id === citation) : undefined;
          const item = node("li");
          if (claim) {
            const url = claim.source_ref.match(/https?:\/\/\S+$/)?.[0];
            const label = url ? claim.source_ref.slice(0, -url.length).trim() : claim.source_ref;
            item.append(`${citation}：${claim.text} — `, sourceLink(label || "查阅史料", url), `（${claim.period}；${claim.confidence}）`);
          } else if (citation.startsWith("topic:") || citation.startsWith("modern:")) {
            item.append(sourceLink("打开关联话题材料", citation.slice(citation.indexOf(":") + 1)));
          } else {
            item.textContent = citation;
          }
          list.append(item);
        }
        details.append(list);
        article.append(details);
      }
      if (turn.prompt_tokens !== null) article.append(node("p", `模型用量：输入 ${turn.prompt_tokens} / 输出 ${turn.completion_tokens} tokens`, "fineprint"));
      target.append(article);
    }
  }

  async function loadTurns() {
    const sid = encodeURIComponent(state.session.session_id);
    renderTurns(await api(`/sessions/${sid}/turns?user_id=${encodeURIComponent(state.identity.user_id)}`));
  }

  async function loadMemories() {
    const params = new URLSearchParams({ character_id: state.character.character_id });
    const memories = await api(`/users/${encodeURIComponent(state.identity.user_id)}/memories?${params}`);
    const target = $("memories");
    target.replaceChildren();
    target.append(node("p", "撤回记忆后，本角色在撤回前的历史对话、摘要和旧记忆将不再自动用于后续回答，所有会话均受影响。记录仍保留，置顶话题不受影响；这不是删除。", "fineprint"));
    if (!memories.length) target.append(node("p", "当前角色没有记忆记录。", "fineprint"));
    const labels = { candidate: "待审阅", confirmed: "已确认", withdrawn: "已撤回" };
    for (const memory of memories) {
      const article = node("article", undefined, "memory");
      article.append(node("small", `${labels[memory.status] || memory.status} · ${memory.scope}`), node("p", memory.content));
      for (const verb of memory.status === "candidate" ? ["confirm", "withdraw"] : memory.status === "confirmed" ? ["withdraw"] : []) {
        const button = node("button", verb === "confirm" ? "确认记忆" : "撤回记忆");
        button.type = "button";
        button.addEventListener("click", () => action(async () => {
          await api(`/memories/${encodeURIComponent(memory.memory_id)}/${verb}`, { user_id: state.identity.user_id });
          await loadMemories();
        }));
        article.append(button);
      }
      target.append(article);
    }
  }

  async function openSession(sid) {
    const session = await api(`/sessions/${encodeURIComponent(sid)}?user_id=${encodeURIComponent(state.identity.user_id)}`);
    // Fetch before replacing the view so a failed switch cannot show another session's messages.
    const turns = await api(`/sessions/${encodeURIComponent(sid)}/turns?user_id=${encodeURIComponent(state.identity.user_id)}`);
    const identity = { ...state.identity, active: sid };
    saveIdentity(identity);
    if (state.session) state.drafts.set(state.session.session_id, $("message").value);
    state.identity = identity;
    state.session = session;
    renderSessions();
    $("opening").classList.add("hidden");
    $("conversation").classList.remove("hidden");
    $("conversation-title").textContent = session.topic?.title || "基础对话卷宗";
    $("page-title").textContent = session.topic?.title || "基础对话卷宗";
    $("session-meta").textContent = `会话 ${sid} · ${session.character_id} / ${session.character_version}`;
    $("message").value = state.drafts.get(sid) ?? "";
    $("generation-state").textContent = "话题材料将在每次对话时作为独立资料提供给模型。";
    renderTopic(session.topic);
    renderTurns(turns);
    if (!matchesCharacter(session)) throw new Error("此会话的角色或版本与当前服务不同。发送已禁用，请恢复原角色版本或建立新会话；历史消息不会使用新角色冒名显示。");
  }

  $("topic-type").addEventListener("change", () => {
    $("topic-author").required = $("topic-type").value === "answer";
  });

  $("load-review-topic").addEventListener("click", () => action(async () => {
    const url = new URL("/static/reviewer-topic.json", location.origin);
    const response = await fetch(url, { credentials: "same-origin", signal: AbortSignal.timeout(10000) });
    if (!response.ok) throw new Error("演示材料加载失败，请重试或手动录入授权资料。");
    const sample = await response.json();
    $("topic-title").value = sample.title;
    $("topic-author").value = sample.author;
    $("topic-type").value = "other";
    $("topic-author").required = false;
    $("topic-url").value = url.href;
    $("topic-text").value = sample.text;
    $("topic-authorized").checked = false;
    setLocalDate();
  }));

  $("topic-form").addEventListener("submit", (event) => {
    event.preventDefault();
    action(async () => {
      const url = new URL($("topic-url").value);
      if (!["http:", "https:"].includes(url.protocol)) throw new Error("来源链接只接受 HTTP 或 HTTPS。");
      const topic = {
        title: $("topic-title").value.trim(), url: url.href,
        content_type: $("topic-type").value, author: $("topic-author").value.trim() || null,
        retrieved_at: new Date($("topic-date").value).toISOString(),
        text: $("topic-text").value.trim(), authorized: $("topic-authorized").checked,
      };
      const session = await api("/sessions", { user_id: state.identity.user_id, topic });
      const identity = { ...state.identity, sessions: [...state.identity.sessions, session.session_id], active: session.session_id };
      try { saveIdentity(identity); } catch (error) {
        throw new Error(`会话已创建：${session.session_id}，但浏览器索引保存失败：${error.message}。请记下编号，勿重复开题。`);
      }
      state.identity = identity;
      await openSession(session.session_id);
      await loadMemories();
      $("message").focus();
    });
  });

  $("chat-form").addEventListener("submit", (event) => {
    event.preventDefault();
    if (!state.session || !matchesCharacter(state.session)) return;
    action(async () => {
      const text = $("message").value.trim();
      if (!text) throw new Error("请输入评论或问题。");
      $("generation-state").textContent = "正在生成模拟回复…请勿重复提交。";
      let failure;
      let completed = false;
      try {
        await api(`/sessions/${encodeURIComponent(state.session.session_id)}/chat`, { user_id: state.identity.user_id, text });
        completed = true;
        state.drafts.delete(state.session.session_id);
        $("message").value = "";
      } catch (error) {
        failure = error;
      }
      try {
        await loadTurns();
        await loadMemories();
      } catch (error) {
        failure = new Error(`${failure ? `${failure.message}\n` : ""}${completed ? "回复已生成，但刷新记录失败。不要重新发送，请重新加载记录。" : "刷新记录失败。"}\n${error.message}`);
      }
      $("generation-state").textContent = failure ? "请求或刷新失败，请检查错误和记录后再操作。" : "回复已保存。";
      if (failure) throw failure;
      $("turns").lastElementChild?.scrollIntoView({ block: "nearest" });
    });
  });

  $("message").addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter" && !state.busy) {
      event.preventDefault();
      $("chat-form").requestSubmit();
    }
  });

  $("new-session").addEventListener("click", () => action(async () => {
    const identity = { ...state.identity, active: null };
    saveIdentity(identity);
    if (state.session) state.drafts.set(state.session.session_id, $("message").value);
    state.identity = identity;
    state.session = null;
    renderSessions();
    $("opening").classList.remove("hidden");
    $("conversation").classList.add("hidden");
    $("page-title").textContent = "新建话题卷宗";
    $("topic-form").reset();
    $("topic-author").required = false;
    setLocalDate();
    $("topic-title").focus();
  }));
  $("reload-session").addEventListener("click", () => action(async () => {
    await loadTurns();
    await loadMemories();
  }));
  $("reload-memory").addEventListener("click", () => action(loadMemories));

  function setLocalDate() {
    const now = new Date();
    $("topic-date").value = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  }

  action(async () => {
    const viewer = await api("/viewer");
    restoreIdentity(viewer.user_id);
    setLocalDate();
    state.character = await api("/character");
    renderCharacter(state.character);
    renderSessions();
    if (state.identity.active) await openSession(state.identity.active);
    await loadMemories();
  });
})();
