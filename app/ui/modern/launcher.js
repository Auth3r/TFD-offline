/* Local presentation only. The existing launcher owns configuration and sessions. */
(() => {
  "use strict";
  const names = { home: "开始游戏", saves: "存档管理", versions: "版本管理", logs: "运行日志", settings: "设置", about: "关于" };
  let currentPage = "home";
  let hostPageRevision = null;
  const host = window.chrome && window.chrome.webview;
  const errors = [];
  const rememberError = (message) => { if (errors.length < 50) errors.push(String(message)); };
  window.addEventListener("error", (event) => rememberError(event.message || "页面资源读取失败"));
  window.addEventListener("unhandledrejection", (event) => rememberError(event.reason && event.reason.message || event.reason || "页面请求未完成"));
  let receivedState = false;
  let state = { busy: false, active: false, available: false, configured: false, accountExists: false, clientSelected: false, theme: "dark", zoom: 1 };
  let hardwareSequence = null;
  const metricSpecs = {
    cpu: { field: "cpuPercent", maximum: 100, history: [] },
    memory: { field: "memoryPercent", maximum: 100, history: [] },
    gpu: { field: "gpuTemperature", maximum: 120, history: [] },
    disk: { field: "diskPercent", maximum: 100, history: [] }
  };
  const all = (selector) => Array.from(document.querySelectorAll(selector));
  const setText = (id, value) => { document.getElementById(id).textContent = value; };
  const text = (value, fallback = "—") => value === null || value === undefined || String(value).trim() === "" ? fallback : String(value);
  let backgroundUrl = "";
  function renderBackground() {
    const candidate = new URL(state.backgroundUrl || "/assets/launcher-poster.jpg", location.href);
    if (candidate.origin !== location.origin || (candidate.pathname !== "/assets/launcher-poster.jpg" && !/^\/appearance\/background\/[a-f0-9]{32}\.png$/i.test(candidate.pathname))) return;
    if (backgroundUrl !== candidate.href) {
      backgroundUrl = candidate.href;
      document.documentElement.style.setProperty("--launcher-background", 'url("' + backgroundUrl + '")');
    }
    setText("background-status", state.backgroundCustom ? "自选图片" : "原版海报");
  }
  function send(action, value) {
    if (host) host.postMessage({ action, value: value === undefined ? "" : String(value) });
  }
  function showPage(name, notify = true) {
    if (!Object.prototype.hasOwnProperty.call(names, name)) return false;
    all(".page").forEach((page) => { page.hidden = page.id !== "page-" + name; });
    all(".nav-item[data-page]").forEach((item) => {
      if (item.dataset.page === name) item.setAttribute("aria-current", "page");
      else item.removeAttribute("aria-current");
    });
    setText("page-title", names[name]);
    document.getElementById("view").scrollTop = 0;
    currentPage = name;
    if (notify) send("page", name);
    return true;
  }
  function applyTheme(name) {
    const theme = name === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    all('[data-action="theme"]').forEach((button) => {
      const selected = button.dataset.value === theme;
      button.setAttribute("aria-pressed", String(selected));
      button.setAttribute("aria-selected", String(selected));
    });
  }
  function setTheme(name) {
    if (name !== "dark" && name !== "light") return false;
    send("theme", name);
    return true;
  }
  function allowed(action) {
    if (!receivedState || !host) return false;
    const locked = !!state.busy || !!state.active || !!state.exitPending;
    const versions = state.versions || {};
    const saves = state.saves || {};
    const advanced = state.settings && state.settings.advanced || {};
    const maintenance = state.settings && state.settings.maintenance || {};
    const updateActions = { "update-check": "canCheck", "update-import": "canImport", "update-download": "canDownload", "update-install": "canInstall", "update-rollback": "canRollback", "update-cancel": "canCancel" };
    if (Object.prototype.hasOwnProperty.call(updateActions, action)) return versions[updateActions[action]] === true;
    if (action === "update-source-save") return !!versions.source && versions.source.canSave === true;
    if (action === "update-key-import") return !!versions.source && versions.source.canImportKey === true;
    if (action === "open-save") return saves.canOpen === true;
    if (action === "choose-save") return saves.canChoose === true;
    if (action === "create-test") return saves.canCreateTest === true;
    if (action === "use-test") return saves.canUseTest === true;
    if (action === "echo") return advanced.canEcho === true;
    if (action === "capture") return advanced.showLegacy === true && advanced.canCapture === true;
    if (action === "observe-minimal") return advanced.showLegacy === true && advanced.canObserveMinimal === true;
    if (action === "observe-164") return advanced.showLegacy === true && advanced.canObserve164 === true;
    if (action === "world-variant") return advanced.showLegacy === true && advanced.canWorldVariant === true;
    if (action === "maintenance-clean") return maintenance.canClean === true && maintenance.busy !== true;


    if (action === "launch") return !locked && state.canLaunch === true;
    if (action === "preflight") return !locked && state.canPreflight === true;
    if (action === "inspect") return !locked && state.canInspect === true;
    if (action === "stop") return state.canStop === true;
    if (action === "choose-client") return !locked && state.canChooseClient === true;
    if (action === "legacy") return !locked && saves.canImport === true;
    if (action === "nickname-save") return !locked && !!state.nickname && state.nickname.canSave === true;
    if (action === "nickname-reload") return !locked && !!state.nickname && state.nickname.canReload === true;
    if (action === "copy-log") return text(state.log, "").length > 0;
    if (action === "clear-background") return !!state.backgroundCustom;
    return true;
  }
  function drawHistory(svg, values, maximum) {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    const segments = [];
    let segment = [];
    values.forEach((value, index) => {
      if (value === null) {
        if (segment.length) segments.push(segment);
        segment = [];
        return;
      }
      const x = values.length === 1 ? 98 : 2 + index * 96 / (values.length - 1);
      const y = 22 - Math.max(0, Math.min(maximum, value)) * 20 / maximum;
      segment.push([x.toFixed(2), y.toFixed(2)]);
    });
    if (segment.length) segments.push(segment);
    segments.forEach((points) => {
      const node = document.createElementNS("http://www.w3.org/2000/svg", points.length === 1 ? "circle" : "polyline");
      if (points.length === 1) {
        node.setAttribute("cx", points[0][0]);
        node.setAttribute("cy", points[0][1]);
        node.setAttribute("r", "1");
      } else node.setAttribute("points", points.map((point) => point.join(",")).join(" "));
      svg.appendChild(node);
    });
    svg.setAttribute("data-sample-count", String(values.length));
    svg.setAttribute("data-sequence", String(hardwareSequence));
  }
  function renderHardware(hardware) {
    if (!hardware || typeof hardware !== "object") return;
    const sequence = hardware.sequence;
    if (!Number.isSafeInteger(sequence) || sequence < 0 || sequence === hardwareSequence || (sequence === 0 && !hardware.sampledUtc)) return;
    hardwareSequence = sequence;
    Object.keys(metricSpecs).forEach((key) => {
      const spec = metricSpecs[key];
      const raw = hardware[spec.field];
      const value = typeof raw === "number" && Number.isFinite(raw) ? raw : null;
      spec.history.push(value);
      if (spec.history.length > 30) spec.history.shift();
      const metric = document.getElementById("metric-" + key);
      metric.querySelector(".metric-value").textContent = value === null ? "—" : String(Math.round(value * 10) / 10);
      metric.classList.toggle("unavailable", value === null);
      metric.querySelector(".meter i").style.width = value === null ? "" : Math.max(0, Math.min(100, value * 100 / spec.maximum)) + "%";
      let note = value === null ? "读数未提供" : "已采样 " + spec.history.length + " 次";
      if (key === "cpu" && value === null && sequence <= 1) note = "等待两次采样";
      if (key === "gpu") note = value === null ? "传感器未提供" : text(hardware.gpuName, "GPU 温度");
      if (key === "disk") note = text(hardware.diskLabel, value === null ? "磁盘读数未提供" : "磁盘空间占用");
      metric.querySelector(".metric-note").textContent = note;
      if (key === "gpu") metric.title = text(hardware.gpuName, value === null ? "温度传感器未提供" : "GPU");
      drawHistory(metric.querySelector(".spark"), spec.history, spec.maximum);
    });
    const sampled = new Date(hardware.sampledUtc);
    const time = Number.isNaN(sampled.getTime()) ? "采样时间未提供" : "采样 " + sampled.toLocaleTimeString("zh-CN", { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
    setText("telemetry-stamp", time);
    setText("hardware-notice", hardware.error ? "部分读数未提供，其他指标继续更新。" : "每 2 秒采样 · 最多保留最近约 1 分钟");
    document.getElementById("hardware-notice").title = text(hardware.error, "");
    document.getElementById("hardware-card").setAttribute("data-sequence", String(sequence));
  }
  let nicknameContext = null;
  let nicknameVersion = null;
  function renderNickname() {
    const value = state.nickname || {};
    const input = document.getElementById("account-nickname");
    // Ordinary status/hardware polls never assign the field. Only an account
    // scope change or an acknowledged load/save advances this value version.
    if (nicknameContext !== value.context || nicknameVersion !== value.version) {
      input.value = typeof value.value === "string" ? value.value : "";
      nicknameContext = value.context;
      nicknameVersion = value.version;
    }
    input.disabled = value.canEdit !== true || !!state.busy || !!state.active || !!state.exitPending;
    setText("account-nickname-status", text(value.status, "选择存档后可直接修改游戏昵称。"));
    document.getElementById("account-nickname-reload").hidden = value.showReload !== true;
  }
  function sendNickname(action) {
    send(action, JSON.stringify({ context: String(nicknameContext), draft: document.getElementById("account-nickname").value }));
  }
  let sourceRevision = null;
  function renderManagement() {
    const versions = state.versions || {};
    const saves = state.saves || {};
    const settings = state.settings || {};
    const advanced = settings.advanced || {};
    const maintenance = settings.maintenance || {};
    const source = versions.source || {};
    const channel = document.getElementById("update-channel");
    if (versions.channel === "stable" || versions.channel === "test") channel.value = versions.channel;
    channel.disabled = versions.canChangeChannel !== true;
    const automatic = document.getElementById("update-auto-check");
    automatic.checked = versions.autoCheck === true; automatic.disabled = versions.canAutoCheck !== true;
    setText("update-status", text(versions.status, "正在读取更新状态…"));
    setText("update-target", text(versions.targetText, "尚未选择更新版本"));
    setText("update-compatibility", text(versions.scope, ""));
    setText("update-notes", text(versions.detailsText, "检查更新，或导入已经下载的程序更新包。"));
    setText("update-source-summary", text(versions.sourceSummary, "正在读取更新源…"));
    setText("update-source-status", text(source.status, ""));
    setText("update-key-count", Number.isSafeInteger(source.keyCount) ? "可信发布公钥：" + source.keyCount + " 个" : "可信发布公钥：—");
    const progress = versions.progress || {};
    document.getElementById("update-progress-container").hidden = progress.visible !== true;
    const bar = document.getElementById("update-progress");
    if (progress.indeterminate === true || !Number.isFinite(progress.value)) { bar.removeAttribute("value"); setText("update-progress-label", "正在处理…"); }
    else { bar.value = Math.max(0, Math.min(100, progress.value)); setText("update-progress-label", Math.round(bar.value) + "%"); }
    if (sourceRevision !== source.revision) {
      document.getElementById("update-repository").value = text(source.repository, "");
      document.getElementById("update-stable-url").value = text(source.stableUrl, "");
      document.getElementById("update-test-url").value = text(source.testUrl, "");
      sourceRevision = source.revision;
    }
    ["update-repository", "update-stable-url", "update-test-url"].forEach(id => { document.getElementById(id).disabled = source.canSave !== true; });
    document.getElementById("update-key-id").disabled = source.canImportKey !== true;
    setText("save-summary", saves.testSelected ? "当前使用独立测试存档，测试进度单独保存。" : "当前使用所选目录的进度。");
    setText("save-action-status", text(saves.status, ""));
    setText("test-save-status", saves.testSelected ? "正在使用独立测试存档。" : saves.hasTestProfile ? "已有独立测试副本，可切换使用。" : "尚未建立独立测试副本。");
    const style = document.getElementById("interface-style");
    if (settings.interfaceStyle === "modern" || settings.interfaceStyle === "classic") style.value = settings.interfaceStyle;
    style.disabled = !receivedState || !host;
    const echo = document.getElementById("echo-compatibility");
    echo.checked = advanced.echo === true; echo.indeterminate = advanced.echoIndeterminate === true; echo.disabled = advanced.canEcho !== true;

    document.getElementById("legacy-advanced-options").hidden = advanced.showLegacy !== true;
    [["capture-frames", "capture", "canCapture"], ["observe-minimal", "observeMinimal", "canObserveMinimal"], ["observe-164", "observe164", "canObserve164"]].forEach(([id, value, gate]) => {
      const input = document.getElementById(id); input.checked = advanced[value] === true; input.disabled = advanced.showLegacy !== true || advanced[gate] !== true;
    });
    const world = document.getElementById("world-variant");
    if (advanced.worldVariant === "default" || advanced.worldVariant === "legacy") world.value = advanced.worldVariant;
    world.disabled = advanced.showLegacy !== true || advanced.canWorldVariant !== true;
    setText("advanced-status", text(advanced.status, ""));
    setText("maintenance-clean", maintenance.busy === true ? "正在清理…" : "一键清理");
    setText("maintenance-status", text(maintenance.status, ""));
  }
  function render(next) {
    if (!next || typeof next !== "object" || Array.isArray(next)) return;
    state = Object.assign({}, state, next);
    receivedState = true;
    if (hostPageRevision !== state.pageRevision) {
      hostPageRevision = state.pageRevision;
      if (Object.prototype.hasOwnProperty.call(names, state.page) && state.page !== currentPage) showPage(state.page, false);
    }
    renderBackground();
    renderNickname();
    renderManagement();
    all("[data-bind]").forEach((node) => {
      const field = node.dataset.bind;
      node.textContent = text(state[field], field === "stage" ? "待检测" : "—");
      if (node.classList.contains("path")) node.title = node.textContent;
    });
    const selected = !!state.clientSelected && text(state.client, "").length > 0;
    const clientPath = selected ? String(state.client) : "未选择";
    ["client-path", "client-path-settings"].forEach((id) => { setText(id, clientPath); document.getElementById(id).title = selected ? clientPath : ""; });
    document.getElementById("client-path").hidden = !selected;
    setText("client-selection-status", selected ? "已选择" : "未选择");
    all('[data-action="choose-client"]').forEach((button) => { button.textContent = selected ? "重新选择" : "选择游戏程序"; });
    all(".client-hint").forEach((node) => { node.textContent = text(state.clientHint, selected ? "启动前将核对所选程序的指纹。" : "请选择上面路径中的 M1 程序，请勿选择游戏根目录的启动器。"); });
    renderHardware(state.hardware);
    applyTheme(state.theme);
    all('[data-action="zoom"]').forEach((button) => {
      const selected = Number(button.dataset.value) === Number(state.zoom);
      button.setAttribute("aria-pressed", String(selected));
      button.setAttribute("aria-selected", String(selected));
    });
    const session = state.busy ? "处理中" : state.active ? "本局会话运行中" : "本局未运行";
    setText("session-status", session);
    setText("runtime-status", state.busy ? "处理中" : state.active ? "会话运行中" : "未运行");
    setText("hero-config", state.configured ? "已配置" : "未配置");
    setText("hero-account", state.accountExists ? "文件存在" : "缺少账号库");
    setText("account-status", state.accountExists ? "文件存在" : "未找到");
    setText("footer-status", state.saves && state.saves.status ? state.saves.status : state.accountExists ? "账号库已选择" : "账号库待准备");
    let hint = "使用运行前检查确认启动条件。";
    if (state.busy) hint = "正在处理，请稍候。";
    else if (state.active) hint = "本局会话运行中。";
    else if (!selected) hint = "请先选择游戏本体 M1-Win64-Shipping.exe。";
    else if (!state.configured) hint = "请先在存档管理中配置游戏环境。";
    else if (!state.accountExists) hint = "请在存档管理中选择自己的兼容账号库。";
    else if (!state.available) hint = "启动环境尚未就绪，请检查配置。";
    setText("launch-hint", hint);
    const log = document.getElementById("runtime-log");
    const nextLog = text(state.log, "暂无本局运行日志。");
    if (log.textContent !== nextLog) {
      const follow = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
      log.textContent = nextLog;
      if (follow) log.scrollTop = log.scrollHeight;
    }
    all("[data-action]").forEach((button) => { button.disabled = !allowed(button.dataset.action); });
  }
  document.addEventListener("click", (event) => {
    const page = event.target.closest("[data-page]");
    if (page) { showPage(page.dataset.page); return; }
    const button = event.target.closest("button[data-action]");
    if (!button || button.disabled || !allowed(button.dataset.action)) return;
    if (button.dataset.action === "update-source-save") send("update-source-save", JSON.stringify({ repository: document.getElementById("update-repository").value, stableUrl: document.getElementById("update-stable-url").value, testUrl: document.getElementById("update-test-url").value }));
    else if (button.dataset.action === "update-key-import") send("update-key-import", document.getElementById("update-key-id").value);
    else if (button.dataset.action === "nickname-save") sendNickname("nickname-save");
    else if (button.dataset.action === "theme") setTheme(button.dataset.value);
    else send(button.dataset.action, button.dataset.value);
  });
  document.getElementById("interface-style").addEventListener("change", event => { if (!event.target.disabled) send("interface-style", event.target.value); });
  document.getElementById("update-channel").addEventListener("change", event => { if (!event.target.disabled) send("update-channel", event.target.value); });
  document.getElementById("update-auto-check").addEventListener("change", event => { if (!event.target.disabled) send("update-auto-check", String(event.target.checked)); });
  document.getElementById("echo-compatibility").addEventListener("change", event => { if (!event.target.disabled) send("echo", String(event.target.checked)); });
  [["capture-frames", "capture"], ["observe-minimal", "observe-minimal"], ["observe-164", "observe-164"]].forEach(([id, action]) => {
    document.getElementById(id).addEventListener("change", event => { if (!event.target.disabled && allowed(action)) send(action, String(event.target.checked)); });
  });
  document.getElementById("world-variant").addEventListener("change", event => { if (!event.target.disabled && allowed("world-variant")) send("world-variant", event.target.value); });

  document.getElementById("account-nickname").addEventListener("input", (event) => {
    if (!event.target.disabled) sendNickname("nickname-draft");
  });
  document.getElementById("account-nickname").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing && allowed("nickname-save")) { event.preventDefault(); sendNickname("nickname-save"); }
  });
  document.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey || /INPUT|TEXTAREA|SELECT/.test(event.target.tagName) || event.target.isContentEditable) return;
    const pages = ["home", "saves", "versions", "logs", "settings", "about"];
    const index = Number(event.key) - 1;
    if (index >= 0 && index < pages.length && event.key.length === 1) { event.preventDefault(); showPage(pages[index]); }
  });
  window.TFD = Object.freeze({ render, showPage, setTheme, errors });
  if (host) host.addEventListener("message", (event) => render(event.data));
  applyTheme("dark");
  send("ready");
})();
