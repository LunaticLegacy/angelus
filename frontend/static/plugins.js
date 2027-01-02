/**
 * frontend/static/plugins.js — S8 plugin frontend bridge & loader.
 *
 * Contract: docs/plugin-api.md §6 (five extension points, frontend row) and
 * the swarm execution spec S8.  Imported by app.js (the active contract entry);
 * it also self-initialises on module load so the bridge is live whichever
 * entry module eventually imports it.
 *
 * Responsibilities
 * ----------------
 * 1. Startup: GET /api/plugins returns the *loadable set* — the backend only
 *    lists plugins that are registry-enabled AND manager-active, so disabled
 *    plugins are never handed to the frontend.
 * 2. window.Angelus bridge: registerPanel / registerCommand /
 *    registerSettings are the ONLY entry points plugin scripts may use to
 *    contribute UI.  Every registration is validated and namespaced per
 *    plugin, and only names of currently loaded (enabled) plugins are
 *    accepted, so a misbehaving script can never fake another plugin's UI.
 * 3. Whitelisted asset loading: for each enabled plugin we inject its
 *    conventional frontend entry — /plugins/<name>/static/plugin.js and
 *    /plugins/<name>/static/plugin.css — as <script>/<link>.  The backend
 *    answers 404 for anything not listed in manifest.frontend.assets, so
 *    only whitelisted files are ever injected: the server is the whitelist
 *    authority (the /api/plugins payload intentionally carries no manifest).
 * 4. Disabled plugins never appear in the UI: their scripts are never
 *    loaded, hence they can never register panels/commands/settings.
 * 5. The host settings page reads registerSettings metadata for active
 *    plugins, then provides a bounded JSON editor backed by the dedicated
 *    plugin-settings API. The bridge remains the only plugin UI entry point.
 */

import { apiJson, apiPost } from "./api.js";
import { pluginAssetAvailable } from "./runtime/plugin-api.js";
import { hydrateIcons } from "./ui/icons.js?v=icon-9";
import { t } from "./i18n.js";

/* ================================================================
 * Constants
 * ================================================================ */

/** Conventional frontend entry assets tried for every enabled plugin.
 *
 * A plugin that ships frontend UI lists these files in
 * manifest.frontend.assets; anything else is 404'd by the backend and
 * skipped here.  plugin.js is the bridge entry script (uses
 * window.Angelus), plugin.css an optional stylesheet.
 */
const ENTRY_SCRIPTS = ["plugin.js"];
const ENTRY_STYLES = ["plugin.css"];

/** Same pattern as manifest.name — the URL/namespace source. */
const PLUGIN_NAME_RE = /^[a-z][a-z0-9_-]{1,63}$/;

/** Optional UI mount points (present in the workbench index.html). */
const TABS_SELECTOR = ".inspector-tabs";
const PANELS_SELECTOR = ".inspector-panels";

/* ================================================================
 * Bridge registries — module-private; plugin scripts can only touch
 * them through the validated window.Angelus API below.
 * ================================================================ */

const _panels = new Map();   // "plugin:id" -> panel registration
const _commands = new Map(); // "plugin:id" -> command registration
const _settings = new Map(); // "plugin"    -> settings registration

const _loadedPlugins = new Set(); // names currently enabled+loaded
let _started = false;

/* ================================================================
 * Helpers
 * ================================================================ */

function _warn(plugin, message) {
  console.warn(`[plugins] ${plugin}: ${message}`);
}

function _validName(name) {
  return typeof name === "string" && PLUGIN_NAME_RE.test(name);
}

/** Sanitise a plugin-supplied id into a safe DOM id fragment. */
function _safeId(value) {
  return String(value ?? "")
    .replace(/[^A-Za-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

/** Normalize a panel icon to a built-in name or safe asset path. */
function _validPanelIcon(value) {
  if (typeof value !== "string") return "";
  const icon = value.trim();
  if (!icon || icon.length > 256) return "";
  if (/^[a-z][a-z0-9-]{0,31}$/.test(icon)) return icon;
  if (!/\.(svg|png|webp)$/i.test(icon)) return "";
  if (!/^[A-Za-z0-9][A-Za-z0-9._/-]{0,255}$/.test(icon)) return "";
  if (icon.startsWith("/") || icon.split("/").includes("..")) return "";
  return icon;
}

/** Paint a built-in glyph or a whitelisted plugin icon asset on one rail tab. */
function _applyPanelIcon(button, pluginName, icon) {
  const value = _validPanelIcon(icon);
  button.querySelector(":scope > .icon")?.remove();
  delete button.dataset.icon;
  if (value && /\.(svg|png|webp)$/i.test(value)) {
    const image = document.createElement("img");
    image.className = "icon plugin-panel-icon";
    image.alt = "";
    image.decoding = "async";
    image.style.objectFit = "contain";
    image.src = `/plugins/${encodeURIComponent(pluginName)}/static/${value
      .split("/")
      .map(encodeURIComponent)
      .join("/")}`;
    image.addEventListener("error", () => {
      image.remove();
      button.dataset.icon = "plugin";
      hydrateIcons(button);
    });
    button.prepend(image);
    return;
  }
  button.dataset.icon = value || "plugin";
  hydrateIcons(button);
}

/** Only plugins that are actually loaded (enabled) may register UI. */
function _assertLoaded(plugin) {
  if (_loadedPlugins.has(plugin)) return true;
  _warn(plugin, t("pluginHost.rejectNotEnabled"));
  return false;
}

/* ================================================================
 * Asset injection — whitelist enforced by the backend (404 = skip)
 * ================================================================ */

function _injectScript(src, pluginName) {
  return new Promise((resolve) => {
    const el = document.createElement("script");
    el.src = src;
    el.async = false;
    el.dataset.angelusPlugin = pluginName;
    el.addEventListener("load", () => resolve(true));
    el.addEventListener("error", () => resolve(false));
    document.head.appendChild(el);
  });
}

function _injectStylesheet(src, pluginName) {
  return new Promise((resolve) => {
    const el = document.createElement("link");
    el.rel = "stylesheet";
    el.href = src;
    el.dataset.angelusPlugin = pluginName;
    el.addEventListener("load", () => resolve(true));
    el.addEventListener("error", () => resolve(false));
    document.head.appendChild(el);
  });
}

function _pluginAssetUrl(pluginName, asset) {
  return `/plugins/${encodeURIComponent(pluginName)}/static/${encodeURIComponent(asset)}`;
}

async function _loadPluginAssets(plugin) {
  // Theme packs are CSS-only declarative bundles. Their selected skin is
  // loaded by the Settings UI; never probe them for executable plugin.js.
  if (plugin.kind === "theme_pack") return;
  for (const asset of ENTRY_SCRIPTS) {
    if (!(await pluginAssetAvailable(plugin.name, asset))) continue;
    const ok = await _injectScript(_pluginAssetUrl(plugin.name, asset), plugin.name);
    if (!ok) {
      _warn(plugin.name, t("pluginHost.entryNotAllowed", { asset }));
    }
  }
  for (const asset of ENTRY_STYLES) {
    if (!(await pluginAssetAvailable(plugin.name, asset))) continue;
    await _injectStylesheet(_pluginAssetUrl(plugin.name, asset), plugin.name);
  }
}

/** Remove the host-owned browser contributions of a stopped plugin.
 *
 * Python teardown remains the authority for runtime resources.  This only
 * clears script/link tags and UI registrations owned by the workbench so a
 * subsequently reloaded plugin receives a clean browser-side activation.
 */
export function unloadPlugin(pluginName) {
  if (!_validName(pluginName)) return;
  _loadedPlugins.delete(pluginName);
  for (const [key, panel] of _panels) {
    if (panel.plugin !== pluginName) continue;
    document.querySelector(`[data-inspector-panel="plugin-${pluginName}-${panel.id}"]`)?.remove();
    document.getElementById(`plugin-${pluginName}-${panel.id}`)?.remove();
    _panels.delete(key);
  }
  for (const [key, command] of _commands) {
    if (command.plugin === pluginName) _commands.delete(key);
  }
  _settings.delete(pluginName);
  document.querySelectorAll("[data-angelus-plugin]").forEach((element) => {
    if (element.dataset.angelusPlugin === pluginName) element.remove();
  });
}

/* ================================================================
 * Panel rendering into the workbench inspector
 * ================================================================ */

function _panelContainers() {
  return {
    tabs: document.querySelector(TABS_SELECTOR),
    panels: document.querySelector(PANELS_SELECTOR),
  };
}

function _fillPanel(body, render) {
  if (typeof render === "function") {
    render(body);
  } else if (typeof render === "string") {
    body.innerHTML = render;
  } else if (typeof Element !== "undefined" && render instanceof Element) {
    body.appendChild(render);
  }
}

function _renderPanel(registration) {
  const { tabs, panels } = _panelContainers();
  if (!tabs || !panels) return; // host has no inspector UI — keep registry only
  const panelId = `plugin-${registration.plugin}-${registration.id}`;

  if (!document.getElementById(panelId)) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.inspectorPanel = panelId;
    // The rail paints its glyph from `data-icon` or a custom icon image and
    // hides any text the button carries. Keep the title in a span: that is
    // what the rail's tooltip reveals on hover.
    button.setAttribute("title", registration.title);
    button.setAttribute("aria-label", registration.title);
    const label = document.createElement("span");
    label.textContent = registration.title;
    button.append(label);
    _applyPanelIcon(button, registration.plugin, registration.icon);
    tabs.appendChild(button);

    const section = document.createElement("section");
    section.id = panelId;
    section.className = "inspector-panel";
    section.dataset.pluginPanel = registration.plugin;

    const heading = document.createElement("div");
    heading.className = "section-title";
    const inner = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = registration.title;
    inner.append(title);
    heading.appendChild(inner);
    section.appendChild(heading);

    const body = document.createElement("div");
    body.className = "plugin-panel-body";
    section.appendChild(body);
    panels.appendChild(section);

    registration._body = body;
  }

  const body = registration._body || document.getElementById(panelId)?.querySelector(".plugin-panel-body");
  if (body && !registration._rendered) {
    try {
      _fillPanel(body, registration.render);
    } catch (error) {
      _warn(registration.plugin, t("pluginHost.panelRenderFailed", { id: registration.id, message: error.message }));
    }
    registration._rendered = true;
  }
}

/** Create one host-owned input control from a manifest-declared field. */
function _panelFieldControl(field) {
  const wrapper = document.createElement("label");
  wrapper.className = "plugin-panel-field";
  const title = document.createElement("span");
  title.textContent = field.title || field.key;
  wrapper.appendChild(title);
  if (field.description) {
    const description = document.createElement("em");
    description.textContent = field.description;
    wrapper.appendChild(description);
  }
  let control;
  if (field.type === "boolean") {
    control = document.createElement("input");
    control.type = "checkbox";
    control.checked = field.default === true;
  } else if (Array.isArray(field.enum) && field.enum.length) {
    control = document.createElement("select");
    for (const optionValue of field.enum) {
      const option = document.createElement("option");
      option.value = String(optionValue);
      option.textContent = String(optionValue) || t("callReader.all");
      option.selected = String(optionValue) === String(field.default ?? "");
      control.appendChild(option);
    }
  } else if (field.type === "string" && field.format === "textarea") {
    control = document.createElement("textarea");
    control.rows = 4;
    control.value = String(field.default ?? "");
  } else {
    control = document.createElement("input");
    control.type = field.type === "string" ? (field.format === "uri" ? "url" : (field.format === "password" ? "password" : "text")) : "number";
    if (field.format === "password") control.autocomplete = "current-password";
    control.value = String(field.default ?? "");
    if (field.type === "number") control.step = "any";
    if (field.minimum !== null && field.minimum !== undefined) control.min = String(field.minimum);
    if (field.maximum !== null && field.maximum !== undefined) control.max = String(field.maximum);
  }
  control.required = field.required === true;
  control.placeholder = typeof field.placeholder === "string" ? field.placeholder : "";
  control.dataset.pluginPanelField = field.key;
  wrapper.appendChild(control);
  return wrapper;
}

/** Convert one host-owned input control to its manifest scalar type. */
function _panelFieldValue(field, control) {
  if (field.type === "boolean") return control.checked;
  if (field.type === "integer" || field.type === "number") {
    const raw = String(control.value ?? "").trim();
    // A blank input stays blank: `Number("")` silently became 0 and
    // `parseInt("")` became NaN, which made an optional numeric field either
    // report 0 or permanently block submission.
    if (!raw) return undefined;
    return field.type === "integer" ? Number.parseInt(raw, 10) : Number(raw);
  }
  return control.value;
}

/** Evaluate one manifest-declared visible_if condition against panel values. */
function _panelVisibilityMatch(condition, values) {
  if (!condition || typeof condition !== "object") return true;
  let visible = true;
  if (Array.isArray(condition.all)) {
    visible = visible && condition.all.every((item) => _panelVisibilityMatch(item, values));
  }
  if (Array.isArray(condition.any)) {
    visible = visible && condition.any.some((item) => _panelVisibilityMatch(item, values));
  }
  const value = typeof condition.key === "string" ? values[condition.key] : undefined;
  if (Object.prototype.hasOwnProperty.call(condition, "equals")) {
    visible = visible && value === condition.equals;
  }
  if (Array.isArray(condition.one_of)) {
    visible = visible && condition.one_of.includes(value);
  }
  if (typeof condition.not_empty === "boolean") {
    const empty = value === "" || value === null || value === undefined;
    visible = visible && (condition.not_empty ? !empty : empty);
  }
  return visible;
}

/** Register and render one backend-declared form panel without plugin DOM code. */
function _registerDeclarativePanel(plugin, panel) {
  if (!panel || typeof panel !== "object" || typeof panel.id !== "string" || typeof panel.title !== "string") return;
  const fields = Array.isArray(panel.fields) ? panel.fields : [];
  window.Angelus.registerPanel(plugin.name, {
    id: `form-${panel.id}`,
    title: panel.title,
    icon: typeof panel.icon === "string" ? panel.icon : "",
    render(body) {
      const description = document.createElement("p");
      description.className = "plugin-panel-description";
      description.textContent = typeof panel.description === "string" ? panel.description : "";
      if (description.textContent) body.appendChild(description);
      const form = document.createElement("form");
      form.className = "plugin-panel-form";
      const fieldControls = new Map();
      for (const field of fields) {
        const wrapper = _panelFieldControl(field);
        const control = wrapper.querySelector("[data-plugin-panel-field]");
        if (control) fieldControls.set(field.key, { field, wrapper, control });
        form.appendChild(wrapper);
      }
      const readPanelValues = () => {
        const values = {};
        for (const [key, entry] of fieldControls) {
          const value = _panelFieldValue(entry.field, entry.control);
          values[key] =
            (entry.field.type === "integer" || entry.field.type === "number") &&
            !Number.isFinite(value)
              ? undefined
              : value;
        }
        return values;
      };
      const updatePanelVisibility = () => {
        const values = readPanelValues();
        for (const entry of fieldControls.values()) {
          const visible = _panelVisibilityMatch(entry.field.visible_if, values);
          entry.wrapper.hidden = !visible;
          entry.wrapper.style.display = visible ? "" : "none";
          entry.control.disabled = !visible;
        }
      };
      form.addEventListener("input", updatePanelVisibility);
      form.addEventListener("change", updatePanelVisibility);
      updatePanelVisibility();
      const submit = document.createElement("button");
      submit.type = "submit";
      submit.textContent = typeof panel.submit_label === "string" && panel.submit_label ? panel.submit_label : "Run";
      form.appendChild(submit);
      const result = document.createElement("pre");
      result.className = "plugin-panel-result";
      result.hidden = true;
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        const currentValues = readPanelValues();
        const values = {};
        for (const field of fields) {
          const entry = fieldControls.get(field.key);
          if (!entry || entry.wrapper.hidden) continue;
          const value = currentValues[field.key];
          const numeric = field.type === "integer" || field.type === "number";
          if (numeric && value === undefined) {
            // Blank input: an error only when the manifest says it is required
            // (the browser already reports that through reportValidity), so an
            // optional blank numeric field is omitted instead of blocking.
            if (field.required === true) {
              result.hidden = false;
              result.dataset.tone = "error";
              result.textContent = t("pluginHost.numberRequired", { field: field.title || field.key });
              return;
            }
            continue;
          }
          if (numeric && !Number.isFinite(value)) {
            result.hidden = false;
            result.dataset.tone = "error";
            result.textContent = t("pluginHost.numberRequired", { field: field.title || field.key });
            return;
          }
          values[field.key] = value;
        }
        submit.disabled = true;
        result.hidden = false;
        result.dataset.tone = "info";
        result.textContent = t("pluginHost.actionRunning");
        try {
          const payload = await apiPost(`/api/plugins/${encodeURIComponent(plugin.id)}/panels/${encodeURIComponent(panel.id)}/invoke`, values);
          result.dataset.tone = payload.tone || "info";
          result.textContent = [payload.title, payload.content].filter(Boolean).join("\n\n");
        } catch (error) {
          result.dataset.tone = "error";
          result.textContent = error.message || t("pluginHost.actionFailed");
        } finally {
          submit.disabled = false;
        }
      });
      body.append(form, result);
    },
  });
}

/* ================================================================
 * window.Angelus bridge — the safe registration surface
 * ================================================================ */

function _createBridge() {
  return Object.freeze({
    /**
     * Register a plugin inspector panel.
     * spec: { id, title, render, icon? } — render is a function(bodyEl),
     * an HTML string, or a DOM Element. `icon` may be a built-in icon name
     * or a plugin-static `.svg`/`.png`/`.webp` asset path. The DOM id is
     * namespaced as `plugin-<name>-<id>`.
     */
    registerPanel(plugin, spec) {
      if (!_validName(plugin) || !_assertLoaded(plugin)) return { ok: false };
      if (!spec || typeof spec !== "object") {
        _warn(plugin, t("pluginHost.panelSpecInvalid"));
        return { ok: false, error: "spec must be an object" };
      }
      const id = _safeId(spec.id);
      const title = typeof spec.title === "string" ? spec.title.trim() : "";
      if (!id || !title) {
        _warn(plugin, t("pluginHost.panelSpecIdRequired"));
        return { ok: false, error: "spec.id and spec.title are required" };
      }
      const render = spec.render;
      const renderOk =
        typeof render === "function" ||
        typeof render === "string" ||
        (typeof Element !== "undefined" && render instanceof Element);
      if (!renderOk) {
        _warn(plugin, t("pluginHost.panelSpecRenderInvalid"));
        return { ok: false, error: "spec.render must be a function, string or Element" };
      }
      const key = `${plugin}:${id}`;
      const icon = _validPanelIcon(spec.icon);
      const registration = { plugin, id, title, icon, render, key };
      _panels.set(key, registration);
      _renderPanel(registration);
      return { ok: true };
    },

    /**
     * Register a plugin command.  spec: { id, handler, description }.
     * The dispatch key is namespaced `plugin:id` so it can never collide
     * with built-in slash commands; handler is called as
     * handler(args, flags) — see dispatchCommand().
     */
    registerCommand(plugin, spec) {
      if (!_validName(plugin) || !_assertLoaded(plugin)) return { ok: false };
      if (!spec || typeof spec !== "object") {
        _warn(plugin, t("pluginHost.commandSpecInvalid"));
        return { ok: false, error: "spec must be an object" };
      }
      const id = _safeId(spec.id);
      if (!id) {
        _warn(plugin, t("pluginHost.commandSpecIdRequired"));
        return { ok: false, error: "spec.id is required" };
      }
      if (typeof spec.handler !== "function") {
        _warn(plugin, t("pluginHost.commandSpecHandlerInvalid"));
        return { ok: false, error: "spec.handler must be a function" };
      }
      const key = `${plugin}:${id}`;
      _commands.set(key, {
        plugin,
        id,
        key,
        description:
          typeof spec.description === "string" ? spec.description : "",
        handler: spec.handler,
      });
      return { ok: true };
    },

    /**
     * Register plugin settings metadata for the host settings page.
     * spec may provide title and description; persisted values remain under
     * host control and are never handed to arbitrary browser code directly.
     */
    registerSettings(plugin, spec) {
      if (!_validName(plugin) || !_assertLoaded(plugin)) return { ok: false };
      if (!spec || typeof spec !== "object") {
        _warn(plugin, t("pluginHost.settingsSpecInvalid"));
        return { ok: false, error: "spec must be an object" };
      }
      _settings.set(plugin, { plugin, ...spec });
      return { ok: true };
    },

    /* ---- read-only introspection for host integration ---- */

    getRegisteredPanels() {
      return [..._panels.values()];
    },
    getRegisteredCommands() {
      return [..._commands.values()];
    },
    getRegisteredSettings() {
      return [..._settings.values()];
    },

    /** Invoke a registered plugin command by its `plugin:id` key. */
    dispatchCommand(key, args = [], flags = {}) {
      const command = _commands.get(String(key));
      if (!command) return { ok: false, error: `unknown command ${key}` };
      try {
        return { ok: true, result: command.handler(args, flags) };
      } catch (error) {
        _warn(command.plugin, t("pluginHost.commandFailed", { command: key, message: error.message }));
        return { ok: false, error: error.message };
      }
    },
  });
}

if (!window.Angelus) {
  window.Angelus = _createBridge();
}

/* ================================================================
 * Loading sequence
 * ================================================================ */

/** Fetch the loadable plugin set and activate every enabled plugin. */
export async function loadPlugins() {
  let plugins = [];
  try {
    const payload = await apiJson("/api/plugins");
    plugins = Array.isArray(payload?.plugins) ? payload.plugins : [];
  } catch (error) {
    _warn("bridge", t("pluginHost.listFetchFailed", { message: error.message }));
    return [];
  }

  // Defensive: the backend already returns only enabled+active plugins,
  // but never trust the wire for UI visibility.
  const enabled = plugins.filter(
    (p) => p && typeof p === "object" && _validName(p.name) && p.enabled === true
  );
  const enabledNames = new Set(enabled.map((plugin) => plugin.name));
  [..._loadedPlugins].forEach((name) => {
    if (!enabledNames.has(name)) unloadPlugin(name);
  });

  for (const plugin of enabled) {
    try {
      if (_loadedPlugins.has(plugin.name)) continue;
      // Mark as loaded BEFORE injecting so synchronous register* calls
      // inside the plugin script pass the enabled-only gate.
      _loadedPlugins.add(plugin.name);
      for (const panel of (Array.isArray(plugin.panels) ? plugin.panels : [])) {
        _registerDeclarativePanel(plugin, panel);
      }
      await _loadPluginAssets(plugin);
    } catch (error) {
      _warn(plugin.name, t("pluginHost.activateFailed", { message: error.message }));
    }
  }
  return enabled;
}

/** Idempotent entry point — never throws, never blocks the workbench. */
export async function initPlugins() {
  if (_started) return;
  _started = true;
  try {
    await loadPlugins();
  } catch (error) {
    _warn("bridge", t("pluginHost.initFailed", { message: error.message }));
  }
}
