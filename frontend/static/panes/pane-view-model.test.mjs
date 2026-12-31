/* Unit tests for the Session pane view model (pure data transforms).
 * Run: node --test frontend/static/panes/pane-view-model.test.mjs
 *
 * The file is .mjs on purpose: package.json has no "type": "module", so a .js test
 * would be loaded as CommonJS and could not `import` the ESM module under test.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  imageReferences,
  liveTools,
  terminalErrorText,
  terminatedCardFromEvent,
  terminatedCardKey,
  messageForChat,
} from "./pane-view-model.js";

/** Freeze an object graph so an accidental write throws in this strict-mode module. */
function deepFreeze(value) {
  if (value && typeof value === "object" && !Object.isFrozen(value)) {
    Object.freeze(value);
    for (const key of Object.keys(value)) deepFreeze(value[key]);
  }
  return value;
}

/* ------------------------------------------------------------------ *
 * imageReferences (session-pane-controller.js:461-463)
 * ------------------------------------------------------------------ */

test("imageReferences keeps only attachment_id/media_type and pins detail to auto", () => {
  const images = [
    { attachment_id: "a1", media_type: "image/png", detail: "high", url: "/x.png", size: 12 },
    { attachment_id: "a2", media_type: "image/jpeg" },
  ];
  assert.deepEqual(imageReferences(images), [
    { attachment_id: "a1", media_type: "image/png", detail: "auto" },
    { attachment_id: "a2", media_type: "image/jpeg", detail: "auto" },
  ]);
});

test("imageReferences defaults to an empty list", () => {
  assert.deepEqual(imageReferences(), []);
  assert.deepEqual(imageReferences([]), []);
  assert.deepEqual(imageReferences(null), []);
});

test("imageReferences keeps missing fields as undefined instead of inventing them", () => {
  assert.deepEqual(imageReferences([{ attachment_id: "a1" }]), [
    { attachment_id: "a1", media_type: undefined, detail: "auto" },
  ]);
});

/* ------------------------------------------------------------------ *
 * liveTools (session-pane-controller.js:515-529)
 * ------------------------------------------------------------------ */

test("liveTools maps a tool call onto the view-model fields", () => {
  const tools = liveTools({
    tool_calls: [
      {
        call_id: "c1",
        stream_call_id: "s1",
        trace_tool_id: "t1",
        name: "read_file",
        args: { path: "a.txt" },
        result: "ok",
        status: "done",
        ok: true,
        duration_ms: "12.5",
        extra: "dropped",
      },
    ],
  });
  assert.deepEqual(tools, [
    {
      call_id: "c1",
      stream_call_id: "s1",
      trace_tool_id: "t1",
      name: "read_file",
      arguments: { path: "a.txt" },
      result: "ok",
      status: "done",
      ok: true,
      duration_ms: 12.5,
    },
  ]);
});

test("liveTools returns an empty list for a missing payload or a non-array tool_calls", () => {
  assert.deepEqual(liveTools(), []);
  assert.deepEqual(liveTools(null), []);
  assert.deepEqual(liveTools({}), []);
  assert.deepEqual(liveTools({ tool_calls: null }), []);
  assert.deepEqual(liveTools({ tool_calls: "nope" }), []);
  assert.deepEqual(liveTools({ tool_calls: { 0: { name: "x" } } }), []);
});

test("liveTools drops falsy and non-object entries", () => {
  const tools = liveTools({ tool_calls: [null, undefined, 0, "text", true, { name: "keep" }] });
  assert.equal(tools.length, 1);
  assert.equal(tools[0].name, "keep");
});

test("liveTools keeps array entries because typeof [] is object", () => {
  // Verbatim behaviour of `item && typeof item === "object"`; recorded, not changed.
  const tools = liveTools({ tool_calls: [[]] });
  assert.equal(tools.length, 1);
  assert.equal(tools[0].name, "unknown");
});

test("liveTools fills every default for an empty tool call", () => {
  assert.deepEqual(liveTools({ tool_calls: [{}] }), [
    {
      call_id: undefined,
      stream_call_id: undefined,
      trace_tool_id: undefined,
      name: "unknown",
      arguments: {},
      result: "",
      status: undefined,
      ok: undefined,
      duration_ms: null,
    },
  ]);
});

test("liveTools prefers args over arguments and result over output", () => {
  const [both] = liveTools({ tool_calls: [{ args: { a: 1 }, arguments: { b: 2 }, result: "R", output: "O" }] });
  assert.deepEqual(both.arguments, { a: 1 });
  assert.equal(both.result, "R");

  const [legacy] = liveTools({ tool_calls: [{ arguments: { b: 2 }, output: "O" }] });
  assert.deepEqual(legacy.arguments, { b: 2 });
  assert.equal(legacy.result, "O");

  // ?? only skips null/undefined, so an explicit null args still falls through
  const [nullArgs] = liveTools({ tool_calls: [{ args: null, arguments: { b: 3 }, result: null, output: "O" }] });
  assert.deepEqual(nullArgs.arguments, { b: 3 });
  assert.equal(nullArgs.result, "O");

  // ...but a falsy non-nullish value wins
  const [falsy] = liveTools({ tool_calls: [{ args: 0, arguments: { b: 4 }, result: 0, output: "O" }] });
  assert.equal(falsy.arguments, 0);
  assert.equal(falsy.result, 0);
});

test("liveTools coerces duration_ms through Number() and keeps the observed edges", () => {
  const durations = liveTools({
    tool_calls: [
      { duration_ms: 0 },
      { duration_ms: "7" },
      { duration_ms: " 8 " },
      { duration_ms: null },
      { duration_ms: "" },
      { duration_ms: undefined },
      { duration_ms: "abc" },
      { duration_ms: Infinity },
    ],
  }).map((tool) => tool.duration_ms);
  assert.deepEqual(durations, [0, 7, 8, 0, 0, null, null, null]);
});

test("liveTools maps an empty status to an explicit undefined value", () => {
  const [tool] = liveTools({ tool_calls: [{ status: "" }] });
  assert.equal(tool.status, undefined);
  assert.ok("status" in tool);
});

/* ------------------------------------------------------------------ *
 * terminalErrorText (session-pane-controller.js:530-541)
 * ------------------------------------------------------------------ */

test("terminalErrorText returns the fallback for empty values", () => {
  assert.equal(terminalErrorText(undefined), "");
  assert.equal(terminalErrorText(null), "");
  assert.equal(terminalErrorText(""), "");
  assert.equal(terminalErrorText(undefined, "fb"), "fb");
  assert.equal(terminalErrorText(null, "fb"), "fb");
  assert.equal(terminalErrorText("", "fb"), "fb");
});

test("terminalErrorText passes strings through and stringifies other primitives", () => {
  assert.equal(terminalErrorText("boom"), "boom");
  assert.equal(terminalErrorText("boom", "fb"), "boom");
  assert.equal(terminalErrorText(0), "0");
  assert.equal(terminalErrorText(false), "false");
  assert.equal(terminalErrorText(42, "fb"), "42");
});

test("terminalErrorText unwraps message/detail/reason/error in that order", () => {
  assert.equal(terminalErrorText({ message: "m", detail: "d", reason: "r", error: "e" }), "m");
  assert.equal(terminalErrorText({ detail: "d", reason: "r", error: "e" }), "d");
  assert.equal(terminalErrorText({ reason: "r", error: "e" }), "r");
  assert.equal(terminalErrorText({ error: "e" }), "e");
});

test("terminalErrorText recurses through nested error shapes", () => {
  assert.equal(terminalErrorText({ message: { detail: { reason: "deep" } } }), "deep");
  assert.equal(terminalErrorText({ error: new Error("thrown") }), "thrown");
  assert.equal(terminalErrorText({ message: { reason: "" } }, "fb"), '{"reason":""}');
});

test("terminalErrorText skips a nullish inner value but not an empty string", () => {
  assert.equal(terminalErrorText({ message: null, detail: "d" }), "d");
  // inner "" is not nullish, so ?? keeps it and the guard rejects it -> JSON of the whole object
  assert.equal(terminalErrorText({ message: "", detail: "d" }), '{"message":"","detail":"d"}');
});

test("terminalErrorText falls back to type and then to JSON", () => {
  assert.equal(terminalErrorText({ type: "TimeoutError" }), "TimeoutError");
  assert.equal(terminalErrorText({ type: 5 }), "5");
  assert.equal(terminalErrorText({ message: null, type: "X" }, "fb"), "X");
  assert.equal(terminalErrorText({}), "{}");
});

test("terminalErrorText returns the fallback when JSON.stringify throws", () => {
  const circular = { name: "loop" };
  circular.self = circular;
  assert.equal(terminalErrorText(circular), "");
  assert.equal(terminalErrorText(circular, "fb"), "fb");
  // type is read before the stringify attempt, so it still wins
  assert.equal(terminalErrorText({ type: "X", self: circular }), "X");
});

/* ------------------------------------------------------------------ *
 * terminatedCardFromEvent (session-pane-controller.js:542-583)
 * ------------------------------------------------------------------ */

const fullEvent = {
  type: "run.terminated",
  event_id: "evt-1",
  execution_id: "exec-1",
  invocation_id: "event-inv",
  agent: "researcher",
  timestamp: "2026-01-01T00:00:00Z",
  data: {
    assistant_content: "partial answer",
    reasoning_content: "thinking",
    tool_arguments: '{"a":1}',
    round: 3,
    round_id: "inv-1:3",
    invocation_id: "data-inv",
    phase: "tool",
    outcome: "cancelled",
    reason: "user stop",
    error: { message: "boom" },
    stop_requested: 1,
    force_stopped: "",
    save_failed: "yes",
    save_error: "disk full",
    context_timeline: [{ role: "user" }],
    timestamp: "2026-01-01T00:00:01Z",
    committed: true,
    tool_calls: [{ name: "read_file", args: { p: 1 }, result: "ok", status: "done", ok: true, duration_ms: 5 }],
  },
};

test("terminatedCardFromEvent builds the terminated-round card from the payload", () => {
  const card = terminatedCardFromEvent(fullEvent);
  assert.equal(card.role, "assistant");
  assert.equal(card.kind, "terminated_round");
  assert.equal(card.terminated, true);
  assert.equal(card.agent, "researcher");
  assert.equal(card.content, "partial answer");
  assert.equal(card.reasoning, "thinking");
  assert.equal(card.tool_arguments, '{"a":1}');
  assert.deepEqual(card.images, []);
  assert.equal(card.tools.length, 1);
  assert.equal(card.tools[0].name, "read_file");
  assert.equal(card.tools[0].duration_ms, 5);
  assert.equal(card.round, 3);
  assert.equal(card.round_id, "inv-1:3");
  assert.equal(card.invocation_id, "data-inv");
  assert.equal(card.execution_id, "exec-1");
  assert.equal(card.phase, "tool");
  assert.equal(card.outcome, "cancelled");
  assert.equal(card.reason, "user stop");
  assert.deepEqual(card.error, { message: "boom" });
  assert.equal(card.stop_requested, true);
  assert.equal(card.force_stopped, false);
  assert.equal(card.committed, false);
  assert.equal(card.save_failed, true);
  assert.equal(card.save_error, "disk full");
  assert.deepEqual(card.context_timeline, [{ role: "user" }]);
  assert.equal(card.timestamp, "2026-01-01T00:00:01Z");
  assert.equal(card.event_id, "evt-1");
});

test("terminatedCardFromEvent ignores data.committed: committed is always false", () => {
  assert.equal(fullEvent.data.committed, true);
  assert.equal(terminatedCardFromEvent(fullEvent).committed, false);
  assert.equal(terminatedCardFromEvent(fullEvent).termination.committed, false);
});

test("terminatedCardFromEvent mirrors the termination block", () => {
  assert.deepEqual(terminatedCardFromEvent(fullEvent).termination, {
    outcome: "cancelled",
    phase: "tool",
    reason: "user stop",
    error: { message: "boom" },
    stop_requested: true,
    force_stopped: false,
    committed: false,
    save_failed: true,
    save_error: "disk full",
  });
});

test("terminatedCardFromEvent fills every default for an empty event", () => {
  assert.deepEqual(terminatedCardFromEvent({}), {
    role: "assistant",
    kind: "terminated_round",
    terminated: true,
    agent: "coordinator",
    content: "",
    reasoning: "",
    tool_arguments: "",
    images: [],
    tools: [],
    round: undefined,
    round_id: ":",
    invocation_id: undefined,
    execution_id: undefined,
    phase: "unknown",
    outcome: "interrupted",
    reason: "",
    error: null,
    stop_requested: false,
    force_stopped: false,
    committed: false,
    save_failed: false,
    save_error: null,
    context_timeline: undefined,
    timestamp: undefined,
    event_id: undefined,
    termination: {
      outcome: "interrupted",
      phase: "unknown",
      reason: "",
      error: null,
      stop_requested: false,
      force_stopped: false,
      committed: false,
      save_failed: false,
      save_error: null,
    },
  });
});

test("terminatedCardFromEvent derives round_id from invocation_id and round", () => {
  assert.equal(terminatedCardFromEvent({ data: { invocation_id: "inv", round: 2 } }).round_id, "inv:2");
  assert.equal(terminatedCardFromEvent({ data: { invocation_id: "inv" } }).round_id, "inv:");
  assert.equal(terminatedCardFromEvent({ data: { round: 7 } }).round_id, ":7");
  // round 0 is falsy for `||`, so it is dropped from the derived key
  assert.equal(terminatedCardFromEvent({ data: { invocation_id: "inv", round: 0 } }).round_id, "inv:");
  // an explicit round_id wins over the derived one
  assert.equal(terminatedCardFromEvent({ data: { round_id: "explicit", invocation_id: "inv", round: 2 } }).round_id, "explicit");
});

test("terminatedCardFromEvent falls back to the event envelope for invocation_id and timestamp", () => {
  const card = terminatedCardFromEvent({ invocation_id: "env-inv", timestamp: "env-ts", data: {} });
  assert.equal(card.invocation_id, "env-inv");
  assert.equal(card.timestamp, "env-ts");
});

test("terminatedCardFromEvent keeps an empty agent on the coordinator default", () => {
  assert.equal(terminatedCardFromEvent({ agent: "", data: {} }).agent, "coordinator");
  assert.equal(terminatedCardFromEvent({ agent: "planner", data: {} }).agent, "planner");
});

test("terminatedCardFromEvent builds tools from data.tool_calls", () => {
  const card = terminatedCardFromEvent({ data: { tool_calls: [{ name: "a" }, null, { name: "b", output: "raw" }] } });
  assert.equal(card.tools.length, 2);
  assert.equal(card.tools[0].name, "a");
  assert.equal(card.tools[1].result, "raw");
});

/* ------------------------------------------------------------------ *
 * terminatedCardKey (session-pane-controller.js:584-586)
 * ------------------------------------------------------------------ */

test("terminatedCardKey prefers event.event_id, then card.round_id, then invocation:round", () => {
  const card = { round_id: "inv:3", invocation_id: "inv", round: 3, event_id: "card-evt" };
  assert.equal(terminatedCardKey(card, { event_id: "evt-1" }), "evt-1");
  assert.equal(terminatedCardKey(card, {}), "inv:3");
  assert.equal(terminatedCardKey(card), "inv:3");
  assert.equal(terminatedCardKey(card, { event_id: "" }), "inv:3");
  assert.equal(terminatedCardKey({ invocation_id: "inv", round: 3 }), "inv:3");
});

test("terminatedCardKey never reads card.event_id", () => {
  // the card produced by terminatedCardFromEvent carries event_id, but only the
  // event argument (or round_id) can key it
  const card = terminatedCardFromEvent({ event_id: "evt-1", data: { invocation_id: "inv", round: 2 } });
  assert.equal(card.event_id, "evt-1");
  assert.equal(terminatedCardKey(card), "inv:2");
  assert.equal(terminatedCardKey(card, { event_id: "evt-1" }), "evt-1");
});

test("terminatedCardKey stringifies the chosen key", () => {
  assert.equal(terminatedCardKey({ round_id: 5 }), "5");
  assert.equal(terminatedCardKey({}, { event_id: 9 }), "9");
});

test("terminatedCardKey degenerates to ':' when every source is missing", () => {
  assert.equal(terminatedCardKey({}), ":");
  assert.equal(terminatedCardKey({ round: 2 }), ":2");
  assert.equal(terminatedCardKey({ invocation_id: "i", round: 0 }), "i:");
});

test("terminatedCardKey short-circuits before touching a null card", () => {
  assert.equal(terminatedCardKey(null, { event_id: "evt" }), "evt");
  assert.throws(() => terminatedCardKey(null, {}), TypeError);
});

/* ------------------------------------------------------------------ *
 * messageForChat (session-pane-controller.js:622-628)
 * ------------------------------------------------------------------ */

test("messageForChat normalizes timestamp and duration from the legacy fields", () => {
  assert.deepEqual(messageForChat({ role: "assistant", content: "hi", created_at: "t0", round_duration_ms: 40 }), {
    role: "assistant",
    content: "hi",
    created_at: "t0",
    round_duration_ms: 40,
    timestamp: "t0",
    duration_ms: 40,
  });
});

test("messageForChat prefers the explicit fields and keeps falsy values", () => {
  assert.deepEqual(messageForChat({ timestamp: 0, created_at: "t0", duration_ms: 0, round_duration_ms: 40 }), {
    timestamp: 0,
    created_at: "t0",
    duration_ms: 0,
    round_duration_ms: 40,
  });
  assert.deepEqual(messageForChat({ timestamp: "t1", created_at: "t0", duration_ms: 5, round_duration_ms: 40 }), {
    timestamp: "t1",
    created_at: "t0",
    duration_ms: 5,
    round_duration_ms: 40,
  });
});

test("messageForChat treats null as missing and defaults both fields to null", () => {
  assert.deepEqual(messageForChat({}), { timestamp: null, duration_ms: null });
  assert.deepEqual(messageForChat({ timestamp: null, duration_ms: null }), { timestamp: null, duration_ms: null });
  assert.deepEqual(messageForChat({ timestamp: null, created_at: "t0", duration_ms: null, round_duration_ms: 3 }), {
    timestamp: "t0",
    duration_ms: 3,
    created_at: "t0",
    round_duration_ms: 3,
  });
});

test("messageForChat returns a new object and leaves the input untouched", () => {
  const input = deepFreeze({ role: "user", content: "x", created_at: "t0" });
  const output = messageForChat(input);
  assert.notEqual(output, input);
  assert.equal(input.timestamp, undefined);
  assert.equal(output.timestamp, "t0");
});

/* ------------------------------------------------------------------ *
 * Module contract: exports, purity, no module-level state
 * ------------------------------------------------------------------ */

test("the module exports exactly the six pure functions", async () => {
  const module = await import("./pane-view-model.js");
  assert.deepEqual(Object.keys(module).sort(), [
    "imageReferences",
    "liveTools",
    "messageForChat",
    "terminalErrorText",
    "terminatedCardFromEvent",
    "terminatedCardKey",
  ]);
  for (const name of Object.keys(module)) assert.equal(typeof module[name], "function", name);
});

test("repeated calls are deterministic and never share result objects", () => {
  const data = { tool_calls: [{ name: "n", duration_ms: 1 }] };
  const first = liveTools(data);
  const second = liveTools(data);
  assert.deepEqual(first, second);
  assert.notEqual(first, second);
  assert.notEqual(first[0], second[0]);
});

test("no function mutates a frozen input", () => {
  const images = deepFreeze([{ attachment_id: "a1", media_type: "image/png" }]);
  assert.deepEqual(imageReferences(images), [{ attachment_id: "a1", media_type: "image/png", detail: "auto" }]);

  const data = deepFreeze({ tool_calls: [{ name: "n", args: { a: 1 } }] });
  assert.equal(liveTools(data).length, 1);

  const event = deepFreeze({ event_id: "e", data: { round: 1, tool_calls: [{ name: "n" }] } });
  const card = terminatedCardFromEvent(event);
  assert.equal(card.round, 1);
  assert.equal(terminatedCardKey(card, event), "e");

  const message = deepFreeze({ created_at: "t0", round_duration_ms: 1 });
  assert.equal(messageForChat(message).timestamp, "t0");

  assert.equal(terminalErrorText(deepFreeze({ message: { reason: "r" } })), "r");
});

test("the module source stays pure: no transport, DOM, i18n, clock or module state", () => {
  const source = readFileSync(new URL("./pane-view-model.js", import.meta.url), "utf8");
  assert.doesNotMatch(source, /\bfetch\s*\(/);
  assert.doesNotMatch(source, /\bnew\s+EventSource\s*\(/);
  assert.doesNotMatch(source, /\bdocument\./);
  assert.doesNotMatch(source, /\bwindow\./);
  assert.doesNotMatch(source, /\blocalStorage\b/);
  assert.doesNotMatch(source, /\bDate\.now\b/);
  assert.doesNotMatch(source, /\bMath\.random\b/);
  assert.doesNotMatch(source, /^\s*import\s/m, "must not import anything");
  assert.doesNotMatch(source, /^(?:let|var)\s/m, "must not declare module-level mutable bindings");
});
