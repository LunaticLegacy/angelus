/* Unit tests for declarative plugin panel field values (CR3-P1-14 / M4-03).
 *
 * Run: node --test frontend/static/plugins.test.mjs
 *
 * The file is .mjs on purpose: package.json has no "type": "module", so a .js
 * test would be loaded as CommonJS and could not `import` the ESM module.
 *
 * Regression: `Number("")` silently became 0 and `parseInt("")` became NaN, and
 * the submit gate rejected every non-finite number without looking at
 * `field.required` — so an optional blank numeric field either reported 0 or
 * blocked the panel from ever submitting.
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";

class FakeNode {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.dataset = {};
    this.style = {};
    this.attributes = {};
    this.listeners = new Map();
    this.hidden = false;
    this.className = "";
    this.textContent = "";
    this.value = "";
    this.checked = false;
    this.disabled = false;
    this.required = false;
    this.type = "";
    this.placeholder = "";
  }
  appendChild(child) { this.children.push(child); child.parentNode = this; return child; }
  append(...nodes) { nodes.forEach((node) => this.appendChild(node)); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(type, handler) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(handler);
  }
  matches(selector) {
    if (selector === "[data-plugin-panel-field]") return this.dataset.pluginPanelField !== undefined;
    if (selector.startsWith(".")) return String(this.className).split(/\s+/).includes(selector.slice(1));
    return false;
  }
  querySelectorAll(selector) {
    const found = [];
    const walk = (node) => {
      for (const child of node.children) {
        if (child.matches(selector)) found.push(child);
        walk(child);
      }
    };
    walk(this);
    return found;
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  closest() { return null; }
  reportValidity() { return true; }
  remove() {}
}

// plugins.js binds to `window` once, at module load; keep that object stable
// across tests even though the module itself stays cached.
if (!globalThis.window) globalThis.window = {};
const WINDOW = globalThis.window;

const saved = {
  document: globalThis.document,
  Element: globalThis.Element,
  fetch: globalThis.fetch,
};
afterEach(() => {
  globalThis.document = saved.document;
  globalThis.Element = saved.Element;
  globalThis.fetch = saved.fetch;
});

const PANEL = {
  id: "run",
  title: "Demo",
  fields: [
    { key: "count", title: "Count", type: "integer" },
    { key: "ratio", title: "Ratio", type: "number" },
    { key: "label", title: "Label", type: "string" },
    { key: "required_count", title: "Required count", type: "integer", required: true },
  ],
};

/** Boot the bridge with a stubbed document/fetch and render the demo panel. */
async function bootPanel(panel = PANEL) {
  globalThis.document = {
    createElement: (tag) => new FakeNode(tag),
    getElementById: () => null,
    querySelector: () => null,
    querySelectorAll: () => [],
    head: new FakeNode("head"),
  };
  globalThis.Element = FakeNode;

  const posts = [];
  globalThis.fetch = async (url, options = {}) => {
    const href = String(url);
    if (href.includes("/panels/")) {
      posts.push(JSON.parse(options.body));
      return { ok: true, status: 200, statusText: "OK", json: async () => ({ tone: "info", title: "done", content: "ok" }) };
    }
    if (href === "/api/plugins") {
      return {
        ok: true, status: 200, statusText: "OK",
        json: async () => ({ plugins: [{ id: "demo", name: "demo", enabled: true, panels: [panel] }] }),
      };
    }
    return { ok: false, status: 404, statusText: "Not Found", json: async () => ({ detail: "missing" }) };
  };

  const plugins = await import("./plugins.js");
  // The module caches loaded plugins and registrations for the page lifetime;
  // drop the demo registration so each test starts from a clean bridge.
  plugins.unloadPlugin("demo");
  await plugins.loadPlugins();
  const registration = WINDOW.Angelus.getRegisteredPanels().find((item) => item.plugin === "demo");
  assert.ok(registration, "the declarative panel registered through the host bridge");

  const body = new FakeNode("div");
  registration.render(body);
  const form = body.children.find((child) => child.tagName === "FORM");
  const result = body.children.find((child) => child.tagName === "PRE");
  const controls = {};
  for (const wrapper of form.children) {
    const control = wrapper.querySelector("[data-plugin-panel-field]");
    if (control) controls[control.dataset.pluginPanelField] = control;
  }
  const submit = async () => {
    const handler = form.listeners.get("submit")[0];
    await handler({ preventDefault() {} });
  };
  return { body, form, result, controls, posts, submit };
}

test("blank numeric fields stay blank instead of becoming 0 or NaN", async () => {
  const { controls, posts, result, submit } = await bootPanel();
  controls.count.value = "";
  controls.ratio.value = "   ";
  controls.required_count.value = "7";
  controls.label.value = "hello";
  await submit();

  assert.deepEqual(posts, [{ label: "hello", required_count: 7 }]);
  assert.notEqual(result.dataset.tone, "error");
});

test("filled numeric fields keep their manifest type", async () => {
  const { controls, posts, submit } = await bootPanel();
  controls.count.value = " 3 ";
  controls.ratio.value = "1.5";
  controls.required_count.value = "2";
  controls.label.value = "";
  await submit();

  assert.deepEqual(posts, [{ count: 3, ratio: 1.5, label: "", required_count: 2 }]);
  assert.equal(typeof posts[0].count, "number");
});

test("a blank required numeric field still blocks submission", async () => {
  const { controls, posts, result, submit } = await bootPanel();
  controls.count.value = "3";
  controls.ratio.value = "1.5";
  controls.required_count.value = "";
  controls.label.value = "";
  await submit();

  assert.deepEqual(posts, [], "the panel must not invoke with a blank required number");
  assert.equal(result.dataset.tone, "error");
  assert.equal(result.textContent, "pluginHost.numberRequired");
});

test("a non-numeric integer is rejected for a required field", async () => {
  const { controls, posts, result, submit } = await bootPanel({
    id: "run",
    title: "Demo",
    fields: [{ key: "count", title: "Count", type: "integer", required: true }],
  });
  // A number input reports an empty value for garbage; keep the explicit guard.
  controls.count.value = "abc";
  await submit();
  assert.deepEqual(posts, [], "an unparsable required integer must not be sent as NaN");
  assert.equal(result.dataset.tone, "error");
});

test("integer fields stay integral and number fields stay fractional", async () => {
  const { controls, posts, submit } = await bootPanel();
  controls.count.value = "3.9";
  controls.ratio.value = "3.9";
  controls.required_count.value = "1";
  controls.label.value = "x";
  await submit();
  assert.deepEqual(posts, [{ count: 3, ratio: 3.9, label: "x", required_count: 1 }]);
});
