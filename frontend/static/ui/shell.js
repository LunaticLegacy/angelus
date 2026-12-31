/** Presentation frontier for the desktop client.
 *
 * This module owns shell-level concerns only: DOM lookup, theme preference,
 * and navigation between inspector surfaces. It deliberately knows nothing
 * about API payloads or backend URLs.
 */
import { hydrateIcons, setIcon } from "./icons.js?v=icon-9";
import { t } from "../i18n.js";

export function element(id) { return document.getElementById(id); }
export function setTheme(theme) {
 document.documentElement.dataset.theme = theme;
 return theme;
}

export function readTheme(fallback = "dark") {
 try { return localStorage.getItem("llmfetcherTheme") || fallback; }
 catch { return fallback; }
}

export function persistTheme(theme) {
 try { localStorage.setItem("llmfetcherTheme", theme); } catch { /* private mode */ }
}

export function bindInspectorNavigation({ storageKey = "llmfetcherInspectorPanel", onChange } = {}) {
 const buttons = [...document.querySelectorAll("[data-inspector-panel]")];
 const activity = document.querySelector(".activity");
 const activate = (panelId, open = true) => {
 buttons.forEach((button) => {
 const active = button.dataset.inspectorPanel === panelId;
 button.classList.toggle("active", active);
 button.setAttribute("aria-pressed", String(active && open));
 });
 document.querySelectorAll(".inspector-panel").forEach((panel) => {
 panel.classList.toggle("active", panel.id === panelId);
 });
 activity?.setAttribute("data-inspector-open", String(open));
 document.body.classList.toggle("inspector-open", open);
 try { localStorage.setItem(storageKey, panelId); } catch { /* private mode */ }
 onChange?.(panelId, open);
 };
 buttons.forEach((button) => button.addEventListener("click", () => {
 const panelId = button.dataset.inspectorPanel;
 const isCurrent = button.classList.contains("active");
 const isOpen = activity?.dataset.inspectorOpen === "true";
 activate(panelId, !(isCurrent && isOpen));
 }));
 const initial = readStored(storageKey) || buttons[0]?.dataset.inspectorPanel;
 if (initial) activate(initial, false);
 return { activate };
}

function readStored(key) {
 try { return localStorage.getItem(key); } catch { return null; }
}

function message(key, fallback) {
 const value = t(key);
 return value === key ? fallback : value;
}

function sidebarLabel(collapsed) {
 return message(
 collapsed ? "navRail.expandSidebar" : "navRail.collapseSidebar",
 collapsed ? t("navRail.expandSidebar") : t("navRail.collapseSidebar"),
 );
}

function updateShellButton(button, collapsed) {
 if (!button) return;
 const label = sidebarLabel(collapsed);
 button.setAttribute("aria-expanded", String(!collapsed));
 button.setAttribute("title", label);
 button.setAttribute("aria-label", label);
 let iconHost = button.querySelector(":scope > [data-icon]");
 if (!iconHost) {
 iconHost = document.createElement("span");
 iconHost.setAttribute("aria-hidden", "true");
 button.append(iconHost);
 }
 setIcon(iconHost, collapsed ? "expand" : "collapse");
}

/** Refresh the state-dependent sidebar toggle label after a locale change. */
export function refreshShellLabels() {
 const sidebarToggle = document.getElementById("toggle-sidebar");
 if (!sidebarToggle) return;
 updateShellButton(sidebarToggle, document.body.classList.contains("sidebar-collapsed"));
}

function initRailTooltip() {
 let tooltip = document.getElementById("rail-tooltip");
 if (!tooltip) {
 tooltip = document.createElement("div");
 tooltip.id = "rail-tooltip";
 tooltip.className = "rail-tooltip";
 tooltip.setAttribute("role", "tooltip");
 tooltip.hidden = true;
 document.body.append(tooltip);
 }
 const selector = ".rail-button, .sidebar-toggle";
 const hide = () => { tooltip.hidden = true; };
 const show = (button) => {
 if (!document.body.classList.contains("sidebar-collapsed") || button.disabled) return;
 const text = button.getAttribute("aria-label") || button.title || "";
 if (!text) return;
 tooltip.textContent = text;
 tooltip.hidden = false;
 const rect = button.getBoundingClientRect();
 const below = window.innerWidth <=700;
 tooltip.classList.toggle("below", below);
 if (below) {
 tooltip.style.left = `${Math.max(8, rect.left)}px`;
 tooltip.style.top = `${rect.bottom +6}px`;
 } else {
 tooltip.style.left = `${rect.right +8}px`;
 tooltip.style.top = `${rect.top + rect.height /2}px`;
 }
 };
 document.addEventListener("mouseover", (event) => {
 const button = event.target.closest?.(selector);
 if (button) show(button);
 });
 document.addEventListener("mouseout", (event) => {
 if (event.target.closest?.(selector)) hide();
 });
 document.addEventListener("focusin", (event) => {
 const button = event.target.closest?.(selector);
 if (button) show(button);
 });
 document.addEventListener("focusout", (event) => {
 if (event.target.closest?.(selector)) hide();
 });
 window.addEventListener("scroll", hide, true);
 window.addEventListener("resize", hide);
}

export function initShellLayout() {
 const sidebar = document.getElementById("sidebar");
 const activity = document.querySelector(".activity");
 if (!sidebar || !activity) return;

 sidebar.id = sidebar.id || "sidebar";
 activity.id = activity.id || "activity";
 const sidebarToggle = document.getElementById("toggle-sidebar") || document.createElement("button");
 sidebarToggle.id = "toggle-sidebar";
 sidebarToggle.className = "shell-toggle sidebar-toggle";
 sidebarToggle.type = "button";
 sidebarToggle.innerHTML = '<span aria-hidden="true" data-icon="collapse"></span>';
 hydrateIcons(sidebarToggle);
 sidebarToggle.setAttribute("aria-controls", sidebar.id);
 if (!sidebarToggle.parentElement) sidebar.append(sidebarToggle);
 const sidebarCollapsed = readStored("angelus.sidebarCollapsed") === "true";
 document.body.classList.toggle("sidebar-collapsed", sidebarCollapsed);
 updateShellButton(sidebarToggle, sidebarCollapsed);
 initRailTooltip();

 sidebarToggle.addEventListener("click", () => {
 const collapsed = document.body.classList.toggle("sidebar-collapsed");
 try { localStorage.setItem("angelus.sidebarCollapsed", String(collapsed)); } catch { /* private mode */ }
 updateShellButton(sidebarToggle, collapsed);
 });
 activity.setAttribute("data-inspector-open", "false");
 // Remember modal ownership before a child handler can close the dialog.
 // Native dialog cancellation happens separately from keydown propagation.
 const modalEscapes = new WeakSet();
 window.addEventListener("keydown", (event) => {
 if (event.key === "Escape" && document.querySelector("dialog[open], [popover]:popover-open")) {
 modalEscapes.add(event);
 }
 }, { capture: true });
 window.addEventListener("keydown", (event) => {
 if (event.defaultPrevented || modalEscapes.has(event)) return;
 if (document.body.classList.contains("navigation-panel-open")) return;
 if (event.key === "Escape" && activity.dataset.inspectorOpen === "true") {
 activity.setAttribute("data-inspector-open", "false");
 document.body.classList.remove("inspector-open");
 document.querySelector("[data-inspector-panel].active")?.setAttribute("aria-pressed", "false");
 }
 });
}
