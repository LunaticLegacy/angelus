/* Unit tests for the MCP approval queue button state (CR3-P1-12 / M4-01).
 *
 * Run: node --test frontend/static/controllers/session-dialogs-controller.test.mjs
 *
 * The file is .mjs on purpose: package.json has no "type": "module", so a .js
 * test would be loaded as CommonJS and could not `import` the ESM module.
 *
 * Regression: answerMcpApproval() disables every dialog button while the
 * decision is in flight and only the catch branch restored them, so from the
 * second queued approval on neither Allow nor Reject could ever be clicked.
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";

class FakeNode {
  constructor(tag = "div") {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.dataset = {};
    this.style = {};
    this.hidden = false;
    this.className = "";
    this.textContent = "";
    this.innerHTML = "";
    this.value = "";
    this.checked = false;
    this.disabled = false;
    this.open = false;
    this.listeners = new Map();
  }
  appendChild(child) { this.children.push(child); return child; }
  append(...nodes) { nodes.forEach((node) => this.appendChild(node)); }
  replaceChildren(...nodes) { this.children = [...nodes]; }
  addEventListener(type, handler) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(handler);
  }
  setAttribute(name, value) { this[name] = String(value); }
  querySelectorAll(selector) { return selector === "button" ? (this.buttons || []) : []; }
  querySelector(selector) {
    if (!this.scoped) this.scoped = new Map();
    if (!this.scoped.has(selector)) this.scoped.set(selector, new FakeNode());
    return this.scoped.get(selector);
  }
  closest(selector) { return selector === ".toggle-line" ? null : null; }
  remove() {}
  classList = { toggle() {}, add() {}, remove() {} };
}

const saved = {
  document: globalThis.document,
  localStorage: globalThis.localStorage,
  fetch: globalThis.fetch,
  Option: globalThis.Option,
};
afterEach(() => {
  globalThis.document = saved.document;
  globalThis.localStorage = saved.localStorage;
  globalThis.fetch = saved.fetch;
  globalThis.Option = saved.Option;
});

/** The call reader builds <option> nodes with the DOM `Option` constructor. */
class FakeOption extends FakeNode {
  constructor(text = "", value = "") {
    super("option");
    this.textContent = String(text);
    this.value = String(value);
  }
}

/** Install a document stub whose lookups are stable per element id. */
function installDocument() {
  const nodes = new Map();
  const nodeFor = (id) => {
    if (!nodes.has(id)) nodes.set(id, new FakeNode());
    return nodes.get(id);
  };
  globalThis.document = {
    getElementById: (id) => nodeFor(id),
    querySelector: () => null,
    querySelectorAll: () => [],
    createElement: (tag) => new FakeNode(tag),
  };
  globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
  globalThis.Option = FakeOption;
  return nodeFor;
}

/** Install a fetch stub recording every approval decision request. */
function installFetch({ failApprovalIds = [] } = {}) {
  const posts = [];
  globalThis.fetch = async (url, options = {}) => {
    const body = options.body ? JSON.parse(options.body) : null;
    if (String(url).includes("/mcp-approval")) {
      posts.push(body);
      if (failApprovalIds.includes(body?.approval_id)) {
        return { ok: false, status: 404, statusText: "Not Found", json: async () => ({ detail: "Unknown or expired MCP approval" }) };
      }
      return { ok: true, status: 200, statusText: "OK", json: async () => ({ decision: body?.decision }) };
    }
    return { ok: false, status: 404, statusText: "Not Found", json: async () => ({ detail: "unexpected" }) };
  };
  return posts;
}

async function buildDialogs() {
  const nodeFor = installDocument();
  const { createSessionDialogs } = await import("./session-dialogs-controller.js");
  const dialogs = createSessionDialogs({
    getActivePane: () => null,
    getPanes: () => [],
    shell: {},
    settings: {},
  });
  const dialog = nodeFor("mcp-approval-dialog");
  dialog.buttons = [new FakeNode("button"), new FakeNode("button")];
  dialog.showModal = () => { dialog.open = true; };
  dialog.close = () => { dialog.open = false; };
  return { dialogs, dialog };
}

const approval = (id, extra = {}) => ({
  id,
  server: "srv",
  capability: "sampling",
  agent: "coordinator",
  details: {},
  ...extra,
});

test("the first approval shows with every button enabled", async () => {
  const posts = installFetch();
  const { dialogs, dialog } = await buildDialogs();
  dialogs.openMcpApproval(approval("a1"), "s1");

  assert.equal(dialog.open, true);
  assert.deepEqual(dialog.buttons.map((button) => button.disabled), [false, false]);

  await dialogs.answerMcpApproval("allow");
  assert.deepEqual(posts.map((post) => post.approval_id), ["a1"]);
});

test("the second queued approval re-enables Allow/Reject", async () => {
  const posts = installFetch();
  const { dialogs, dialog } = await buildDialogs();

  dialogs.openMcpApproval(approval("a1"), "s1");
  await dialogs.answerMcpApproval("allow");

  dialogs.openMcpApproval(approval("a2"), "s1");
  assert.equal(dialog.open, true);
  assert.deepEqual(
    dialog.buttons.map((button) => button.disabled),
    [false, false],
    "the submit path disabled every button; showing the next approval must re-arm them"
  );

  // The regression only showed up when the user actually tried to answer #2.
  await dialogs.answerMcpApproval("allow");
  assert.deepEqual(posts.map((post) => post.approval_id), ["a1", "a2"]);
  assert.deepEqual(posts.map((post) => post.decision), ["allow", "allow"]);
});

test("buttons stay disabled while a decision is in flight", async () => {
  const observed = [];
  const { dialogs, dialog } = await buildDialogs();
  globalThis.fetch = async (url, options = {}) => {
    observed.push(dialog.buttons.map((button) => button.disabled));
    return { ok: true, status: 200, statusText: "OK", json: async () => ({ decision: JSON.parse(options.body).decision }) };
  };
  dialogs.openMcpApproval(approval("a1"), "s1");
  await dialogs.answerMcpApproval("allow");
  assert.deepEqual(observed, [[true, true]], "a double submit must stay blocked while the request runs");
});

test("a failed decision restores the buttons and the next approval still works", async () => {
  const posts = installFetch({ failApprovalIds: ["a1"] });
  const { dialogs, dialog } = await buildDialogs();

  dialogs.openMcpApproval(approval("a1"), "s1");
  await assert.rejects(() => dialogs.answerMcpApproval("allow"));
  assert.deepEqual(dialog.buttons.map((button) => button.disabled), [false, false]);

  dialogs.openMcpApproval(approval("a2"), "s1");
  assert.deepEqual(dialog.buttons.map((button) => button.disabled), [false, false]);
  await dialogs.answerMcpApproval("reject");
  assert.deepEqual(posts.map((post) => [post.approval_id, post.decision]), [["a1", "allow"], ["a2", "reject"]]);
});

test("queued approvals drain in order", async () => {
  const posts = installFetch();
  const { dialogs, dialog } = await buildDialogs();
  dialogs.openMcpApproval(approval("a1"), "s1");
  dialogs.openMcpApproval(approval("a2"), "s1");
  assert.equal(nodeValue(dialog, "mcp-approval-id"), "a1");

  await dialogs.answerMcpApproval("allow");
  assert.equal(dialog.open, true, "the queued approval takes over the dialog");
  assert.equal(nodeValue(dialog, "mcp-approval-id"), "a2");
  assert.deepEqual(dialog.buttons.map((button) => button.disabled), [false, false]);

  await dialogs.answerMcpApproval("reject");
  assert.equal(dialog.open, false);
  assert.deepEqual(posts.map((post) => [post.approval_id, post.decision]), [["a1", "allow"], ["a2", "reject"]]);
});

function nodeValue(_dialog, id) {
  return globalThis.document.getElementById(id).value;
}
