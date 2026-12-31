(function () {
  "use strict";

  const PLUGIN = "deepseek-balance";
  const API_ROOT = `/api/plugins/${PLUGIN}/panels`;
  const SETTINGS_URL = `/api/plugins/${PLUGIN}/settings`;
  const DEFAULTS = Object.freeze({
    refresh_seconds: 60,
    low_cny: 10,
    low_usd: 2,
    show_breakdown: true,
  });
  const STORAGE_KEY = "angelus.deepseek-balance.ui.v1";

  let root = null;
  let settings = { ...DEFAULTS };
  let settingsAt = 0;
  let last = null;
  let inflight = false;
  let timer = null;
  let mutationObserver = null;
  let destroyed = false;

  const node = (tag, className, text) => {
    const e = document.createElement(tag);
    if (className) e.className = className;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const $ = (selector) => root && root.querySelector(selector);

  function loadUI() {
    try {
      const obj = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
      return obj && typeof obj === "object" ? obj : {};
    } catch { return {}; }
  }
  function saveUI(patch) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...loadUI(), ...patch })); }
    catch { /* optional UI preferences only */ }
  }
  async function jsonRequest(url, options) {
    const response = await fetch(url, {
      credentials: "same-origin",
      cache: "no-store",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      ...options,
    });
    if (!response.ok) throw new Error(`Angelus API HTTP ${response.status}`);
    return response.json();
  }
  async function action(panel, values = {}) {
    return jsonRequest(`${API_ROOT}/${encodeURIComponent(panel)}/invoke`, {
      method: "POST",
      body: JSON.stringify(values),
    });
  }
  function normalizeSettings(data) {
    const s = data && typeof data === "object" ? data : {};
    const num = (k, min, max) => {
      const x = Number(s[k] ?? DEFAULTS[k]);
      return Number.isFinite(x) ? Math.min(max, Math.max(min, x)) : DEFAULTS[k];
    };
    return {
      refresh_seconds: Math.round(num("refresh_seconds", 30, 3600)),
      low_cny: num("low_cny", 0, 100000),
      low_usd: num("low_usd", 0, 100000),
      show_breakdown: s.show_breakdown !== false,
    };
  }
  async function loadSettings() {
    if (Date.now() - settingsAt < 30000) return;
    try {
      const payload = await jsonRequest(SETTINGS_URL, { method: "GET" });
      settings = normalizeSettings(payload.settings);
      settingsAt = Date.now();
    } catch { /* use existing settings, retry after the next poll */ }
  }
  function parseResult(response) {
    if (!response || typeof response.content !== "string") throw new Error("插件响应格式无效");
    const data = JSON.parse(response.content);
    if (!data || typeof data !== "object" || typeof data.configured !== "boolean") {
      throw new Error("余额数据格式无效");
    }
    return data;
  }
  function money(amount, currency) {
    const x = Number(amount);
    if (!Number.isFinite(x)) return String(amount);
    return new Intl.NumberFormat("zh-CN", {
      minimumFractionDigits: 2, maximumFractionDigits: 4,
    }).format(x) + (currency === "CNY" ? " ¥" : currency === "USD" ? " $" : "");
  }
  function safeTime(iso) {
    if (!iso) return "—";
    const date = new Date(iso);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleTimeString("zh-CN", { hour12: false });
  }
  function status(text, type) {
    const el = $("[data-dsb-state]");
    if (el) { el.textContent = text; el.dataset.kind = type || "neutral"; }
  }
  function alertText(text) {
    const el = $("[data-dsb-alert]");
    if (!el) return;
    el.textContent = text || "";
    el.hidden = !text;
  }
  function renderBalance() {
    if (!root) return;
    const list = $("[data-dsb-balances]");
    const unavailable = $("[data-dsb-setup]");
    const keyOk = Boolean(last && last.configured);
    if (unavailable) unavailable.hidden = keyOk;
    if (!list) return;
    list.replaceChildren();
    if (!last || !last.data || !Array.isArray(last.data.balance_infos)) {
      if (!keyOk) status("未配置密钥", "neutral");
      else if (!inflight) status("等待首次查询", "neutral");
      const stamp = $("[data-dsb-updated]");
      if (stamp) stamp.textContent = "尚无数据";
      if (!last || !last.error) alertText("");
      return;
    }
    const data = last.data;
    let low = false;
    for (const row of data.balance_infos) {
      const currency = row.currency;
      const threshold = currency === "CNY" ? settings.low_cny : settings.low_usd;
      const current = Number(row.total_balance);
      const below = Number.isFinite(current) && current < threshold;
      low ||= below;
      const item = node("div", `dsb-currency ${below ? "dsb-low" : ""}`);
      const head = node("div", "dsb-currency-head");
      head.append(node("span", "dsb-currency-name", currency), node("span", "dsb-currency-total", money(row.total_balance, currency)));
      item.appendChild(head);
      if (settings.show_breakdown) {
        const detail = node("div", "dsb-currency-detail");
        detail.append(node("span", "", `赠金 ${money(row.granted_balance, currency)}`),
                      node("span", "", `充值 ${money(row.topped_up_balance, currency)}`));
        item.appendChild(detail);
      }
      if (below) item.appendChild(node("div", "dsb-low-text", `低于预警阈值 ${threshold} ${currency}`));
      list.appendChild(item);
    }
    const stamp = $("[data-dsb-updated]");
    if (stamp) stamp.textContent = `${safeTime(last.timestamp)} 更新${last.stale ? " · 已过期" : ""}`;
    if (last.stale) {
      status("离线 · 历史数据", "error");
      alertText(last.error || "查询失败，正在显示上次余额。");
    } else if (!last.ok) {
      status("获取失败", "error");
      alertText(last.error || "无法查询余额。");
    } else if (data.is_available === false) {
      status("账户不可用", "error");
      alertText("DeepSeek 报告账户当前余额不足，无法调用 API。");
    } else if (low) {
      status("余额偏低", "warning");
      alertText("");
    } else {
      status(last.cached ? "正常 · 缓存" : "余额正常", "success");
      alertText("");
    }
  }
  function renderError(message) {
    if (last && last.data) {
      last = { ...last, ok: false, stale: true, error: message };
    } else {
      last = { configured: Boolean(last && last.configured), ok: false, error: message };
    }
    renderBalance();
    if (!last.stale) {
      status("获取失败", "error");
      alertText(message);
    }
  }
  async function refresh(force = false) {
    if (destroyed || inflight) return;
    inflight = true;
    const button = $("[data-dsb-action=refresh]");
    if (button) button.disabled = true;
    status("正在查询…", "neutral");
    try {
      await loadSettings();
      last = parseResult(await action("console", { operation: "查询余额", force }));
      renderBalance();
    } catch (e) {
      renderError(e && e.message ? e.message : "查询失败");
    } finally {
      inflight = false;
      if (button) button.disabled = false;
      schedule();
    }
  }
  function schedule() {
    clearTimeout(timer);
    if (!destroyed) timer = setTimeout(() => refresh(false), settings.refresh_seconds * 1000);
  }
  async function saveKey(ev) {
    ev.preventDefault();
    const keyInput = $("[data-dsb-api-key]");
    const btn = $("[data-dsb-save]");
    const msg = $("[data-dsb-secret-status]");
    if (!keyInput || !keyInput.value) return;
    const key = keyInput.value;
    keyInput.value = ""; // Do not retain plaintext in the DOM or storage
    if (btn) btn.disabled = true;
    if (msg) msg.textContent = "正在保存…";
    try {
      const result = await action("console", { operation: "保存密钥", api_key: key });
      if (result.tone !== "success") throw new Error(result.content || "保存失败");
      if (msg) msg.textContent = "密钥已保存于 Angelus 后端私有存储。";
      $("[data-dsb-config]").hidden = true;
      last = { configured: true, ok: false };
      await refresh(true);
    } catch (e) {
      if (msg) msg.textContent = e.message || "无法保存密钥";
    } finally {
      if (btn) btn.disabled = false;
    }
  }
  async function clearKey() {
    if (!window.confirm("从 Angelus 本机删除保存的 DeepSeek API Key？")) return;
    const msg = $("[data-dsb-secret-status]");
    if (msg) msg.textContent = "正在清除…";
    try {
      const result = await action("console", { operation: "清除密钥" });
      if (result.tone !== "success") throw new Error(result.content || "清除失败");
      last = { configured: false, ok: false };
      if (msg) msg.textContent = "本地密钥已清除。";
      renderBalance();
    } catch (e) {
      if (msg) msg.textContent = e.message || "清除失败";
    }
  }
  function onClick(ev) {
    const button = ev.target.closest("[data-dsb-action]");
    if (!button || !root.contains(button)) return;
    const what = button.dataset.dsbAction;
    if (what === "refresh") refresh(true);
    if (what === "configure") { $("[data-dsb-config]").hidden = !$("[data-dsb-config]").hidden; }
    if (what === "clear") clearKey();
    if (what === "minimize") {
      root.dataset.collapsed = "true";
      saveUI({ collapsed: true });
    }
    if (what === "restore") {
      root.dataset.collapsed = "false";
      saveUI({ collapsed: false });
    }
  }
  function setupDrag() {
    const handle = $("[data-dsb-drag]");
    if (!handle) return;
    let drag = null;
    handle.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0 || ev.target.closest("button")) return;
      const rect = root.getBoundingClientRect();
      drag = { id: ev.pointerId, x: ev.clientX - rect.left, y: ev.clientY - rect.top };
      handle.setPointerCapture(ev.pointerId);
    });
    handle.addEventListener("pointermove", (ev) => {
      if (!drag || drag.id !== ev.pointerId) return;
      const x = Math.max(0, Math.min(innerWidth - root.offsetWidth, ev.clientX - drag.x));
      const y = Math.max(0, Math.min(innerHeight - root.offsetHeight, ev.clientY - drag.y));
      root.style.left = `${x}px`;
      root.style.top = `${y}px`;
      root.style.right = "auto";
      root.style.bottom = "auto";
    });
    function finish() {
      if (!drag) return;
      drag = null;
      const rect = root.getBoundingClientRect();
      saveUI({ x: rect.left, y: rect.top });
    }
    handle.addEventListener("pointerup", finish);
    handle.addEventListener("pointercancel", finish);
  }
  function destroy() {
    if (destroyed) return;
    destroyed = true;
    clearTimeout(timer);
    if (mutationObserver) mutationObserver.disconnect();
  }
  function mount() {
    root = node("div", "dsb-root");
    root.dataset.angelusPlugin = PLUGIN;
    root.dataset.collapsed = "false";
    root.innerHTML = `
      <section class="dsb-card" aria-label="DeepSeek 余额监控">
        <header class="dsb-header" data-dsb-drag>
          <span class="dsb-mark">◈</span>
          <div class="dsb-header-text"><strong>DeepSeek</strong><small>Balance Monitor</small></div>
          <span class="dsb-state" data-dsb-state data-kind="neutral">连接中…</span>
          <button type="button" class="dsb-icon-button" data-dsb-action="minimize" title="收起">−</button>
        </header>
        <div class="dsb-content">
          <div class="dsb-setup" data-dsb-setup hidden>配置 API Key 后开始监控余额</div>
          <div data-dsb-balances class="dsb-balances"></div>
          <div data-dsb-alert class="dsb-alert" hidden></div>
          <div class="dsb-actions">
            <small data-dsb-updated>尚无数据</small>
            <div class="dsb-actions-right">
              <button type="button" data-dsb-action="refresh" title="立即查询余额">↻</button>
              <button type="button" data-dsb-action="configure" title="配置 API Key">⚙</button>
            </div>
          </div>
          <form data-dsb-config class="dsb-config" hidden autocomplete="off">
            <label for="dsb-key-input">DeepSeek API Key（保存于后端）</label>
            <input id="dsb-key-input" data-dsb-api-key type="password" required autocomplete="new-password" placeholder="sk-..." spellcheck="false" />
            <div class="dsb-config-buttons">
              <button type="submit" data-dsb-save>保存密钥</button>
              <button type="button" data-dsb-action="clear">清除已保存密钥</button>
            </div>
            <small data-dsb-secret-status>密钥不会进入普通设置或浏览器存储。</small>
          </form>
        </div>
      </section>
      <button class="dsb-pill" data-dsb-action="restore" type="button" title="打开 DeepSeek 余额监控"><span>◈</span><b>DeepSeek</b></button>
    `;
    document.body.appendChild(root);
    const ui = loadUI();
    root.dataset.collapsed = ui.collapsed ? "true" : "false";
    if (Number.isFinite(ui.x) && Number.isFinite(ui.y)) {
      root.style.left = `${Math.max(0, Math.min(innerWidth - root.offsetWidth, ui.x))}px`;
      root.style.top = `${Math.max(0, Math.min(innerHeight - root.offsetHeight, ui.y))}px`;
      root.style.right = "auto";
      root.style.bottom = "auto";
    }
    root.addEventListener("click", onClick);
    $("[data-dsb-config]").addEventListener("submit", saveKey);
    setupDrag();
    mutationObserver = new MutationObserver(() => {
      if (!root || !root.isConnected) destroy();
    });
    mutationObserver.observe(document.body, { childList: true });
    refresh(false);
  }

  if (window.Angelus && typeof window.Angelus.registerCommand === "function") {
    window.Angelus.registerCommand(PLUGIN, {
      id: "toggle",
      description: "展开/收起 DeepSeek 余额监控",
      handler() {
        if (!root) return { ok: false };
        root.dataset.collapsed = root.dataset.collapsed === "true" ? "false" : "true";
        saveUI({ collapsed: root.dataset.collapsed === "true" });
        return { ok: true };
      },
    });
    window.Angelus.registerSettings?.(PLUGIN, {
      title: "DeepSeek 余额监控",
      description: "在插件面板中配置 API Key；普通设置只管理轮询间隔、低余额阈值和余额明细。",
    });
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount, { once: true });
})();
