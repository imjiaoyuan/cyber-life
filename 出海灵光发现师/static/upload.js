/* 长文文件上传组件：本地文本预览 + multipart 上传。 */
(() => {
  "use strict";
  const input = document.querySelector("#input-text");
  const picker = document.querySelector("#file-input");
  const chip = document.querySelector("#file-chip");
  const state = { file: null, originalText: "", name: "" };
  const plainFile = /\.(txt|md|markdown|csv|json|log)$/i;
  const notify = (text) => document.dispatchEvent(new CustomEvent("archive:toast", { detail: text }));

  function formatSize(bytes) {
    return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
  }

  function renderFile() {
    const file = state.file;
    chip.classList.toggle("hidden", !file);
    if (!file) return;
    document.querySelector("#file-name").textContent = file.name;
    document.querySelector("#file-size").textContent = formatSize(file.size);
  }

  async function decodeText(file) {
    const buffer = await file.arrayBuffer();
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(buffer);
    } catch (_) {
      return new TextDecoder("gb18030").decode(buffer);
    }
  }

  async function selectFile(file) {
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      notify("文件超过 10MB，请压缩后再上传。");
      picker.value = "";
      return;
    }
    document.querySelector('#mode-switch [data-mode="long"]').click();
    if (window.__STANDALONE__ && !plainFile.test(file.name)) {
      notify("离线版可直接读取 TXT / MD；DOCX / PDF 请运行本地 Python 服务。");
      picker.value = "";
      return;
    }
    state.file = file;
    state.name = file.name;
    state.originalText = "";
    renderFile();
    if (plainFile.test(file.name)) {
      try {
        let text = (await decodeText(file)).replace(/^\uFEFF/, "").trim();
        if (text.length > 20000) {
          text = text.slice(0, 20000);
          notify("正文超过 20,000 字，已截取前 20,000 字。");
        }
        if (!text) throw new Error("empty");
        state.originalText = text;
        input.value = text;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        notify(`已读取「${file.name}」，可继续编辑或直接开始研究。`);
      } catch (_) {
        reset(true);
        notify("没有读到文本，请确认文件未加密且包含可复制文字。");
      }
    } else {
      input.value = "";
      input.placeholder = `已附上「${file.name}」。开始研究后，服务端会提取文本并自动分段。`;
      document.querySelector("#char-count").textContent = `${file.name} · 等待提取文本`;
      notify(`已附上「${file.name}」，开始研究时将自动提取文本。`);
    }
  }

  function reset(clearText = false) {
    state.file = null;
    state.originalText = "";
    state.name = "";
    picker.value = "";
    renderFile();
    if (clearText) {
      input.value = "";
      input.dispatchEvent(new Event("input", { bubbles: true }));
    }
  }

  function request(text, fields) {
    const unchangedFile = state.file && (state.originalText ? state.originalText === text : !text);
    if (unchangedFile && !window.__STANDALONE__) {
      const form = new FormData();
      Object.entries(fields).forEach(([key, value]) => form.append(key, value == null ? "" : value));
      form.append("file", state.file, state.file.name);
      return { method: "POST", body: form };
    }
    return {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, ...fields })
    };
  }

  function complete(text) {
    if (!text) return;
    state.originalText = text;
    input.value = text;
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }

  document.querySelector("#upload-btn").addEventListener("click", () => picker.click());
  picker.addEventListener("change", () => selectFile(picker.files[0]));
  document.querySelector("#remove-file").addEventListener("click", () => {
    reset(true);
    input.placeholder = "粘贴品牌文案、视频脚本、营销文章，或一段故事……";
    input.focus();
  });
  document.querySelector("#clear-btn").addEventListener("click", () => {
    reset(true);
    input.focus();
    notify("卷宗已清空，可以重新输入或上传。");
  });

  const composer = document.querySelector("#composer");
  composer.addEventListener("dragover", (event) => {
    if (document.body.dataset.mode !== "long") return;
    event.preventDefault();
    composer.classList.add("dragging");
  });
  composer.addEventListener("dragleave", () => composer.classList.remove("dragging"));
  composer.addEventListener("drop", (event) => {
    event.preventDefault();
    composer.classList.remove("dragging");
    if (document.body.dataset.mode === "long") selectFile(event.dataTransfer.files[0]);
  });

  window.ArchiveUpload = {
    request, complete, reset,
    hasFile: () => Boolean(state.file),
    fileName: () => state.name,
    setEnabled: (enabled) => {
      document.querySelector("#upload-btn").disabled = !enabled;
      if (!enabled && state.file) reset(false);
    }
  };
})();
