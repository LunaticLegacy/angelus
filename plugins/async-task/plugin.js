/** Angelus async-task inspector, using the v1 registerPanel bridge.
 * The host creates form-console from the manifest first. Replacing its body
 * (rather than creating another panel) ensures ONE visible sidebar icon.
 */
(function () {
  "use strict";
  const PLUGIN = "async-task";
  const PANEL = "console";
  const ENDPOINT = `/api/plugins/${PLUGIN}/panels/${PANEL}/invoke`;
  const ROOT_ID = `plugin-${PLUGIN}-form-${PANEL}`;
  if (!window.Angelus || typeof window.Angelus.registerPanel !== "function") return;

  const STATUS = {
    queued: ["排队中", "pending"],
    running: ["运行中", "running"],
    succeeded: ["已完成", "done"],
    failed: ["失败", "error"],
    timed_out: ["已超时", "error"],
    cancelled: ["已取消", "muted"],
    interrupted: ["已中断", "warning"],
    unknown: ["未知", "warning"],
  };
  const ACTIVE = new Set(["queued", "running"]);
  const ABNORMAL = new Set(["failed", "timed_out", "cancelled", "interrupted"]);

  const el = (tag, className = "", content) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = String(content);
    return node;
  };
  const icon = (name) => {
    const paths = {
      refresh: '<path d="M20 11a8 8 0 1 0-2.6 6M20 20v-4h-4"/>',
      plus: '<path d="M12 5v14M5 12h14"/>',
      stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
      check: '<path d="m4 12 5 5L20 6"/>',
      copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
      terminal: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m7 10 2.5 2L7 14"/><path d="M12.5 14H17"/>',
    };
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "18"); svg.setAttribute("height", "18");
    svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8"); svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true"); svg.setAttribute("class", "icon");
    svg.innerHTML = paths[name] || paths.terminal;
    return svg;
  };
  const actionButton = (label, action, glyph) => {
    const button = el("button", "atw-action");
    button.type = "button"; button.dataset.action = action;
    button.title = label; button.setAttribute("aria-label", label);
    if (glyph) button.appendChild(icon(glyph));
    button.appendChild(el("span", "", label));
    return button;
  };
  const duration = (value) => {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
    const v = Math.max(0, Number(value));
    if (v < 60) return `${v.toFixed(1)}s`;
    const m = Math.floor(v / 60);
    return `${m}m ${String(Math.round(v % 60)).padStart(2, "0")}s`;
  };
  const clock = (iso) => {
    if (!iso) return "—";
    const date = new Date(iso);
    return Number.isNaN(date.getTime()) ? String(iso) : date.toLocaleTimeString();
  };
  const size = (value) => {
    let v = Math.max(0, Number(value) || 0), i = 0;
    const units = ["B", "KiB", "MiB", "GiB"];
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i += 1; }
    return `${i ? v.toFixed(1) : Math.round(v)} ${units[i]}`;
  };
  async function invoke(operation, fields = {}) {
    const response = await fetch(ENDPOINT, {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ operation, ...fields }),
    });
    if (!response.ok) throw new Error(`Angelus API ${response.status}`);
    const wrapper = await response.json();
    let value;
    try { value = JSON.parse(wrapper.content || "{}"); }
    catch (_) { throw new Error(wrapper.content || wrapper.title || "无效的插件返回值"); }
    if (wrapper.tone === "error" || value.error) throw new Error(value.error || wrapper.content || "操作失败");
    return value;
  }
  async function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) { await navigator.clipboard.writeText(text); return; }
    } catch (_) { /* fall through to the legacy path */ }
    const area = el("textarea", "atw-clipboard", text);
    area.setAttribute("readonly", "readonly");
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }

  function render(body) {
    body.replaceChildren();
    const root = el("div", "atw");
    root.innerHTML = `
      <div class="atw-top"><div><div class="atw-overline">TASK CONSOLE</div><h4>异步任务控制台</h4></div>
        <div class="atw-top-actions"><button data-action="refresh" title="刷新" aria-label="刷新">↻</button>
        <button data-action="new" class="atw-add" title="提交新任务" aria-label="提交新任务">＋ 新建</button></div></div>
      <div class="atw-banner"><span class="atw-dot"></span><span data-state-text>正在连接任务服务…</span></div>
      <div class="atw-stats"><div><b data-stat-active>0</b><small>活动</small></div>
        <div><b data-stat-done>0</b><small>已完成</small></div>
        <div><b data-stat-error>0</b><small>异常</small></div></div>
      <form class="atw-form" data-new-form hidden><label>命令
        <textarea name="command" rows="3" required placeholder="例如：python -m pytest -q"></textarea></label>
        <div class="atw-form-row"><label>工作目录<input name="cwd" placeholder="可选；留空使用 Angelus 当前目录"></label>
        <label>超时秒数<input name="timeout_seconds" type="number" min="0" max="86400" value="0" placeholder="0 = 默认"></label></div>
        <div class="atw-form-actions"><button type="button" data-action="close-new">取消</button><button type="submit">提交任务</button></div>
      </form>
      <div class="atw-toolbar"><div class="atw-filters" role="group" aria-label="筛选任务">
        <button type="button" data-filter="all" aria-pressed="true">全部</button>
        <button type="button" data-filter="active" aria-pressed="false">活动</button>
        <button type="button" data-filter="done" aria-pressed="false">完成</button>
        <button type="button" data-filter="error" aria-pressed="false">异常</button></div></div>
      <div class="atw-list" data-list role="list" aria-live="polite"></div>
      <div class="atw-empty" data-empty hidden>暂无后台任务。点击右上方“新建”提交一条本地命令。</div>
      <div class="atw-footer"><span data-updated></span></div>
      <div class="atw-message" data-message role="status" hidden></div>
    `;
    body.appendChild(root);
    let snapshot = { tasks: [] };
    const details = new Map();
    let filter = "all", busy = false, selected = "", disposed = false;
    const one = (selector) => root.querySelector(selector);
    const say = (message, tone = "info") => {
      const target = one("[data-message]");
      target.textContent = message; target.dataset.tone = tone; target.hidden = false;
    };
    function outputBlock(label, text, byteCount, truncated) {
      const block = el("div", "atw-output-block");
      const head = el("div", "atw-output-head");
      head.appendChild(el("span", "atw-output-label", label));
      const notes = [];
      if (Number(byteCount) > 0) notes.push(size(byteCount));
      if (truncated) notes.push("已截断");
      if (notes.length) head.appendChild(el("span", "atw-output-note", notes.join(" · ")));
      block.appendChild(head);
      block.appendChild(el("pre", "atw-output", text && text.length ? text : "（无输出）"));
      return block;
    }
    function detailSection(data) {
      const box = el("div", "atw-task-details");
      box.hidden = selected !== data.id;
      if (box.hidden) return box;
      const meta = el("div", "atw-meta");
      meta.appendChild(el("code", "", data.id));
      if (data.cwd) meta.appendChild(el("div", "atw-task-path", data.cwd));
      const timeline = [`创建 ${clock(data.created_at)}`];
      if (data.started_at) timeline.push(`开始 ${clock(data.started_at)}`);
      if (data.finished_at) timeline.push(`结束 ${clock(data.finished_at)}`);
      if (data.timeout_seconds) timeline.push(`超时 ${data.timeout_seconds}s`);
      meta.appendChild(el("div", "atw-task-times", timeline.join(" · ")));
      box.appendChild(meta);
      if (data.error) box.appendChild(el("p", "atw-error", data.error));
      const entry = details.get(data.id);
      if (!entry || entry.loading) box.appendChild(el("div", "atw-loading", "正在查询任务…"));
      else if (entry.error) box.appendChild(el("p", "atw-error", entry.error));
      else if (entry.task) {
        box.appendChild(outputBlock("stdout", entry.task.stdout || "", entry.task.stdout_bytes, entry.task.stdout_truncated));
        box.appendChild(outputBlock("stderr", entry.task.stderr || "", entry.task.stderr_bytes, entry.task.stderr_truncated));
      }
      const controls = el("div", "atw-task-actions");
      if (ACTIVE.has(data.status)) {
        const cancel = actionButton("取消", "cancel", "stop");
        cancel.dataset.id = data.id; controls.appendChild(cancel);
      }
      const copy = actionButton("复制 ID", "copyid", "copy");
      copy.dataset.id = data.id; controls.appendChild(copy);
      const again = actionButton("重新查询", "reload", "refresh");
      again.dataset.id = data.id; controls.appendChild(again);
      box.appendChild(controls);
      return box;
    }
    function paint() {
      const rows = snapshot.tasks || [];
      let active = 0, done = 0, abnormal = 0;
      for (const row of rows) {
        if (ACTIVE.has(row.status)) active += 1;
        else if (row.status === "succeeded") done += 1;
        else abnormal += 1;
      }
      one("[data-stat-active]").textContent = active;
      one("[data-stat-done]").textContent = done;
      one("[data-stat-error]").textContent = abnormal;
      const list = one("[data-list]");
      list.replaceChildren();
      const filtered = rows.filter((row) => {
        if (filter === "all") return true;
        if (filter === "active") return ACTIVE.has(row.status);
        if (filter === "error") return ABNORMAL.has(row.status);
        return row.status === "succeeded";
      });
      one("[data-empty]").hidden = filtered.length !== 0;
      for (const data of filtered) {
        const state = STATUS[data.status] || STATUS.unknown;
        const card = el("article", "atw-task"); card.setAttribute("role", "listitem");
        if (selected === data.id) card.classList.add("atw-selected");
        const heading = el("div", "atw-task-heading");
        const info = el("div", "atw-task-info");
        info.appendChild(el("strong", "atw-task-name", data.command || "(无命令)"));
        info.appendChild(el("div", "atw-task-sub", `${data.id} · ${clock(data.created_at)}`));
        heading.append(info, el("span", `atw-tag atw-${state[1]}`, state[0]));
        card.appendChild(heading);
        const metrics = el("div", "atw-task-metrics");
        metrics.appendChild(el("span", "", `耗时 ${duration(data.duration_seconds)}`));
        const exit = data.exit_code === null || data.exit_code === undefined ? "" : `exit ${data.exit_code}`;
        metrics.appendChild(el("span", "", exit || (data.origin === "user" ? "用户提交" : "Agent 提交")));
        card.appendChild(metrics);
        card.appendChild(detailSection(data));
        const toggle = el("button", "atw-task-toggle", selected === data.id ? "收起详情 ↑" : "查看详情 ↓");
        toggle.type = "button"; toggle.dataset.action = "select"; toggle.dataset.id = data.id;
        card.appendChild(toggle);
        list.appendChild(card);
      }
      one("[data-updated]").textContent = `已刷新 ${new Date().toLocaleTimeString()}`;
    }
    async function loadDetail(id, quiet = false) {
      if (!quiet) { details.set(id, { loading: true }); if (selected === id) paint(); }
      try {
        const value = await invoke("查询任务", { task_id: id, max_output_chars: 12000 });
        details.set(id, { task: value.task || null });
      } catch (error) {
        details.set(id, { error: error.message || "查询失败" });
      }
      if (selected === id) paint();
    }
    async function refresh() {
      if (busy || disposed) return;
      busy = true;
      try {
        snapshot = await invoke("任务列表", { limit: 100 });
        one("[data-state-text]").textContent = "本地任务服务 · 已连接";
        one(".atw-banner").dataset.tone = "success";
        paint();
        const current = (snapshot.tasks || []).find((task) => task.id === selected);
        if (current && ACTIVE.has(current.status)) void loadDetail(selected, true);
      } catch (error) {
        one("[data-state-text]").textContent = `任务服务不可用：${error.message}`;
        one(".atw-banner").dataset.tone = "error";
        say(error.message, "error");
      } finally { busy = false; }
    }
    root.addEventListener("click", async (event) => {
      const button = event.target.closest("button");
      if (!button || !root.contains(button)) return;
      if (button.dataset.filter) {
        filter = button.dataset.filter;
        root.querySelectorAll("[data-filter]").forEach((x) => x.setAttribute("aria-pressed", x === button ? "true" : "false"));
        paint(); return;
      }
      const action = button.dataset.action, target = button.dataset.id;
      if (action === "new" || action === "close-new") {
        one("[data-new-form]").hidden = action !== "new"; return;
      }
      if (action === "refresh") { await refresh(); return; }
      if (action === "select") {
        if (selected === target) { selected = ""; paint(); return; }
        selected = target; details.delete(target); paint();
        void loadDetail(target);
        return;
      }
      if (!target) return;
      if (action === "reload") { details.delete(target); void loadDetail(target); return; }
      if (action === "copyid") { await copyText(target); say(`已复制任务 ID：${target}`, "success"); return; }
      if (action === "cancel") {
        if (!window.confirm("确定取消该任务？运行中的进程组会被终止。")) return;
        button.disabled = true;
        try {
          const value = await invoke("取消任务", { task_id: target });
          say(value.message || (value.cancelled ? "已请求取消" : "任务未取消"), value.cancelled ? "success" : "info");
          details.delete(target);
          await refresh();
          if (selected === target) void loadDetail(target);
        } catch (error) { say(error.message, "error"); }
        finally { button.disabled = false; }
        return;
      }
    });
    one("[data-new-form]").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      if (!form.reportValidity()) return;
      const fields = Object.fromEntries(new FormData(form).entries());
      const command = String(fields.command || "").trim();
      if (!command) { say("请填写要执行的命令。", "error"); return; }
      const timeout = Number.parseInt(fields.timeout_seconds, 10);
      const submit = form.querySelector('[type="submit"]'); submit.disabled = true;
      try {
        const value = await invoke("提交任务", {
          command,
          cwd: String(fields.cwd || "").trim(),
          timeout_seconds: Number.isFinite(timeout) && timeout > 0 ? timeout : 0,
        });
        const task = value.task || {};
        say(`已提交：${task.id || ""}`, "success");
        form.reset(); form.hidden = true;
        if (task.id) { selected = task.id; details.delete(task.id); }
        await refresh();
        if (selected) void loadDetail(selected);
      } catch (error) { say(error.message, "error"); }
      finally { submit.disabled = false; }
    });
    // Tie polling to the DOM lifecycle so plugin unload cannot leak a timer.
    const timer = setInterval(() => {
      if (!root.isConnected) { disposed = true; clearInterval(timer); return; }
      const section = document.getElementById(ROOT_ID);
      if (section?.classList.contains("active")) void refresh();
    }, 3500);
    void refresh();
  }

  const result = window.Angelus.registerPanel(PLUGIN, {
    id: `form-${PANEL}`, title: "异步任务控制台", render,
  });
  if (result?.ok) {
    window.Angelus.registerSettings(PLUGIN, {
      title: "异步任务 · 后台命令",
      description: "后台托管本地 shell 命令；修改工作线程或超时设置后需重新加载插件。",
    });
  }
})();
