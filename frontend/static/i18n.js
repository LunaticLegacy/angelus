/** JSON-backed locale service for the desktop frontend. */
import { request } from "./runtime/backend-bridge.js";

const DEFAULT_LOCALE = "en";
const LOCALE_STORAGE_KEY = "angelusLocale";
const LOCALE_FILES = { en: "en", "zh-CN": "zh-CN" };
let locale = DEFAULT_LOCALE;
let fallback = DEFAULT_LOCALE;
let messages = {};
let fallbackMessages = {};
const listeners = new Set();

function normalizeLocale(value) {
  if (!value) return DEFAULT_LOCALE;
  if (value.toLowerCase().startsWith("zh")) return "zh-CN";
  return "en";
}

async function loadMessages(name) {
  const file = LOCALE_FILES[name] || LOCALE_FILES[DEFAULT_LOCALE];
  const response = await request(`/static/locales/${encodeURIComponent(file)}.json?v=creation-tree-2`, { cache: "no-cache" });
  if (!response.ok) throw new Error(`Unable to load locale ${name}`);
  return response.json();
}

export function t(key, variables = {}) {
  const value = messages[key] ?? fallbackMessages[key] ?? key;
  return String(value).replace(/\{(\w+)\}/g, (_, name) => String(variables[name] ?? `{${name}}`));
}

export function currentLocale() { return locale; }

const runtimeAliases = {
  "准备就绪": "status.ready",
  "正在执行": "runtime.running",
  "运行失败": "runtime.failed",
  "已完成": "runtime.completed",
  "已停止": "runtime.stopped",
  "正在重试": "runtime.retrying",
  "运行中 — 指令会在安全的轮次边界生效": "runtime.steering",
  "图片上传失败": "runtime.imageUploadFailed",
  "未知错误": "runtime.unknownError"
};

export function translateRuntime(text) {
  const value = String(text ?? "");
  const exact = runtimeAliases[value];
  if (exact) return t(exact);
  if (value.startsWith("正在重试")) return t("runtime.retrying");
  return value;
}

export async function initI18n() {
  let stored = null;
  try { stored = localStorage.getItem(LOCALE_STORAGE_KEY); } catch { /* private mode */ }
  locale = normalizeLocale(stored || navigator.language);
  try { fallbackMessages = await loadMessages(fallback); } catch { fallbackMessages = {}; }
  try { messages = locale === fallback ? fallbackMessages : await loadMessages(locale); }
  catch { locale = fallback; messages = fallbackMessages; }
  applyTranslations();
  bindLocaleToggle();
  return locale;
}

export async function setLocale(next) {
  const normalized = normalizeLocale(next);
  if (normalized === locale && Object.keys(messages).length) return locale;
  messages = normalized === fallback ? fallbackMessages : await loadMessages(normalized);
  locale = normalized;
  try { localStorage.setItem(LOCALE_STORAGE_KEY, locale); } catch { /* private mode */ }
  applyTranslations();
  listeners.forEach((listener) => listener(locale));
  return locale;
}

export function onLocaleChange(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function setText(selector, key) {
  const element = document.querySelector(selector);
  if (element) element.textContent = t(key);
}

function setTexts(selector, keys) {
  document.querySelectorAll(selector).forEach((element, index) => {
    const key = keys[index];
    if (key) element.textContent = t(key);
  });
}

function setAttribute(selector, attribute, key) {
  const element = document.querySelector(selector);
  if (element) element.setAttribute(attribute, t(key));
}

export function applyTranslations() {
  document.documentElement.lang = locale === "zh-CN" ? "zh-CN" : "en";
  document.title = t("app.title");
  document.querySelectorAll("[data-i18n]").forEach((element) => { element.textContent = t(element.dataset.i18n); });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((element) => { element.placeholder = t(element.dataset.i18nPlaceholder); });
  document.querySelectorAll("[data-i18n-title]").forEach((element) => { element.title = t(element.dataset.i18nTitle); });
  document.querySelectorAll("[data-i18n-aria-label]").forEach((element) => { element.setAttribute("aria-label", t(element.dataset.i18nAriaLabel)); });
  const textBindings = {
    ".brand-copy small": "brand.workbench",
    ".workspace-current strong": "session.current",
    ".title p": "workspace.active",
    ".title h1": "workspace.heading",
    "#status": "status.ready",
    "#composer-tools-label": "composer.settings",
    "#chat .welcome h2": "chat.welcome.title",
    "#inspector-plan .section-title h3": "inspector.plan",
    "#inspector-agents .section-title h3": "inspector.agents",
    "#inspector-usage .section-title h3": "inspector.usage",
    "#inspector-notes .section-title h3": "inspector.notes",
    "#settings-title": "settings.title",
    "#new-session-title": "dialog.newSession",
 "#new-project-title": "dialog.newProject",
    "#new-connector-title": "dialog.newConnector",
    "#mcp-approval-title": "mcp.approval",
    "#context-dialog-title": "context.title",
    "#context-dialog-subtitle": "context.subtitle",
    "#external-agent-hub-dialog h2": "external.title"
  };
  Object.entries(textBindings).forEach(([selector, key]) => {
    if (selector === "#status" && document.querySelector(selector)?.dataset.runtimeText) return;
    setText(selector, key);
  });
  const runtimeStatus = document.querySelector("#status")?.dataset.runtimeText;
  if (runtimeStatus) document.querySelector("#status").textContent = translateRuntime(runtimeStatus);
  const welcome = document.querySelector("#chat .welcome p");
  if (welcome) welcome.innerHTML = t("chat.welcome.body").replace("\n", "<br />");
  // The rail's glyph is an svg inside the button, so a localized label has to
  // land on the tooltip span: setting the button's text would erase its icon.
  const tabs = [["[data-inspector-panel=inspector-plan] span", "inspector.plan"], ["[data-inspector-panel=inspector-agents] span", "inspector.agents"], ["[data-inspector-panel=inspector-trace] span", "inspector.trace"], ["[data-inspector-panel=inspector-usage] span", "inspector.usage"], ["[data-inspector-panel=inspector-notes] span", "inspector.notes"]];
  tabs.forEach(([selector, key]) => setText(selector, key));
  setTexts("[data-settings-section]", ["settings.connection", "settings.agent", "settings.permissions", "settings.mcp", "settings.plugins", "settings.language", "settings.future"]);
  setTexts("#settings-dialog .settings-page-heading h3", ["settings.connection", "settings.agent", "settings.permissions", "settings.mcpServers", "settings.plugins", "settings.language", "settings.future"]);
  for (const tab of ["prompt", "calls", "compaction", "graph"]) setText(`[data-context-dialog-tab="${tab}"]`, `context.${tab}`);
  setText("#cancel-new-session", "dialog.cancel");
  setText("#choose-session-directory", "dialog.chooseDirectory");
  setText("#new-session-form button[type=submit]", "dialog.create");
  setText("#new-session-form label[for=new-session-name]", "dialog.sessionName");
  setText("#new-session-form label[for=new-session-project]", "dialog.projectGroup");
 setText("#new-session-form label[for=new-session-path]", "dialog.projectDirectory");
 setText("#new-project-form label[for=new-project-name]", "dialog.projectName");
 setText("#new-project-form label[for=new-project-id]", "dialog.projectId");
  setText("#cancel-new-connector", "dialog.cancel");
  setText("#new-connector-form button[type=submit]", "dialog.save");
  setText("#new-connector-form label[for=new-connector-name]", "dialog.connectorName");

  setText("#reject-mcp-approval", "mcp.reject");
  setText("#mcp-approval-form button[type=submit]", "mcp.allowOnce");
  setText("#mcp-approval-form .toggle-line span", "mcp.remember");
  setAttribute(".activity", "aria-label", "inspector.label");
  setAttribute("#session-filter", "placeholder", "session.filter");
  setAttribute("#message", "placeholder", "composer.placeholder");
  setAttribute("#new-session-name", "placeholder", "dialog.sessionName");
  setAttribute("#new-session-path", "placeholder", "dialog.projectDirectory");
  setAttribute("#new-connector-name", "placeholder", "dialog.connectorName");
  setAttribute("#new-workspace", "title", "session.new");
  setAttribute("#new-workspace", "aria-label", "session.new");
 setAttribute("#new-project", "title", "dialog.newProject");
 setAttribute("#new-project", "aria-label", "dialog.newProject");
 setAttribute("#new-session-project", "aria-label", "dialog.projectGroup");
 setAttribute("#new-project-name", "placeholder", "dialog.projectNamePlaceholder");
 setAttribute("#new-project-id", "placeholder", "dialog.projectIdPlaceholder");
  setAttribute("#delete-workspace", "title", "session.delete");
  setAttribute("#delete-workspace", "aria-label", "session.delete");
  setAttribute("#open-settings", "title", "footer.settings");
  setAttribute("#open-settings", "aria-label", "footer.settings");
  setAttribute("#open-external-agent-hub", "title", "footer.external");
  setAttribute("#open-external-agent-hub", "aria-label", "footer.external");
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
 const key = document.documentElement.dataset.theme === "light" ? "footer.theme.dark" : "footer.theme.light";
 button.title = t(key);
 button.setAttribute("aria-label", t(key));
 });
  setAttribute("#attach-image", "title", "composer.addImageTitle");
  setText("#attach-file", "composer.addFile");
  setAttribute("#attach-file", "title", "composer.addFileTitle");
  setAttribute("#composer-connector", "title", "composer.connectionTitle");
  setAttribute("#composer-connector-panel", "aria-label", "composer.connectionTitle");
  setAttribute("#composer-tool-panel", "aria-label", "composer.messageSettings");
  setAttribute("#send", "aria-label", "composer.send");
  setAttribute("#scroll-to-bottom", "title", "chat.scrollBottom");
  const imageButton = document.querySelector("#attach-image");
  if (imageButton) imageButton.textContent = t("composer.addImage");
  const sendButton = document.querySelector("#send");
  if (sendButton) sendButton.setAttribute("aria-label", t("composer.send"));
  const stop = document.querySelector("#stop");
  if (stop) stop.innerHTML = `<span>■</span> ${t("run.stop")}`;
  const forceStop = document.querySelector("#force-stop");
  if (forceStop) forceStop.textContent = t("run.forceStop");
  document.querySelectorAll(".run-overview small")[0]?.replaceChildren(document.createTextNode(t("run.tokens")));
  document.querySelectorAll(".run-overview small")[1]?.replaceChildren(document.createTextNode(t("run.duration")));
  // Target the hints by id: the meta row now holds chips whose own spans would
  // otherwise take these two slots and print one hint twice.
  const enterHint = document.querySelector("#composer-hint-enter");
  if (enterHint) enterHint.textContent = t("composer.enter");
  const newlineHint = document.querySelector("#composer-hint-newline");
  if (newlineHint) newlineHint.textContent = t("composer.newline");
  const languageSelect = document.querySelector("#settings-language");
  if (languageSelect) languageSelect.value = locale;
}

function bindLocaleToggle() {
  const toggle = document.querySelector("#settings-language");
  if (!toggle || toggle.dataset.bound) return;
  toggle.dataset.bound = "true";
  toggle.addEventListener("change", () => setLocale(toggle.value));
}
