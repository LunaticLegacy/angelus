/* Unit tests for the run-stream frame batching and the restore cursor seed.
 *
 * Run: node --test frontend/static/controllers/run-stream-controller.test.mjs
 *
 * The file is .mjs on purpose: package.json has no "type": "module", so a .js
 * test would be loaded as CommonJS and could not `import` the ESM module.
 *
 * Covered regressions:
 *   CR3-P1-15 / M4-04 — cursors advanced on frame receipt (before dispatch),
 *     `flushDispatch` had no try/catch, and a batch dropped mid-flush lost its
 *     frames forever.
 *   CR3-P1-13 / M4-02 — the stream controller had no way to resume after the
 *     journal facts a restored transcript already shows, so every restore
 *     replayed the whole live attempt.
 */
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";

import { createRunStreamController } from "./run-stream-controller.js";

/** Deterministic animation-frame driver: flushes the queued callback on demand. */
function installFrames() {
  const queue = [];
  let next = 0;
  globalThis.requestAnimationFrame = (callback) => {
    next += 1;
    queue.push({ id: next, callback });
    return next;
  };
  globalThis.cancelAnimationFrame = (id) => {
    const index = queue.findIndex((item) => item.id === id);
    if (index >= 0) queue.splice(index, 1);
  };
  return () => {
    const pending = queue.splice(0);
    for (const item of pending) item.callback();
  };
}

const ORIGINAL_FRAME = globalThis.requestAnimationFrame;
const ORIGINAL_CANCEL = globalThis.cancelAnimationFrame;
afterEach(() => {
  globalThis.requestAnimationFrame = ORIGINAL_FRAME;
  globalThis.cancelAnimationFrame = ORIGINAL_CANCEL;
});

/** Combined-channel URL builder mirroring the Session pane's own. */
function combinedUrl(cursors = {}) {
  const params = new URLSearchParams();
  if (cursors.graph) params.set("graph_cursor", String(cursors.graph));
  if (cursors.event) params.set("event_cursor", String(cursors.event));
  if (cursors.ephemeral !== null && cursors.ephemeral !== undefined) {
    params.set("ephemeral_cursor", String(cursors.ephemeral));
  }
  const query = params.toString();
  return `/api/sessions/s1/events/combined${query ? `?${query}` : ""}`;
}

function build({ sessionId = "s1", onLifecycleEvent, onGraphEvent } = {}) {
  const flushFrames = installFrames();
  const created = [];
  const traces = [];
  const dispatched = [];
  const statuses = [];
  let finished = 0;
  let session = sessionId;
  const controller = createRunStreamController({
    getSessionId: () => session,
    isRunActive: () => true,
    combinedUrl,
    getRunStatus: async () => ({ status: "running", active: true }),
    createEventStream: (url) => {
      const source = {
        url,
        readyState: 1,
        onmessage: null,
        onerror: null,
        close() { this.readyState = 2; },
        emit(frame) { this.onmessage?.({ data: JSON.stringify(frame) }); },
      };
      created.push(source);
      return source;
    },
    closedState: 2,
    onGraphEvent: (event) => { dispatched.push(["graph", event]); onGraphEvent?.(event); },
    onLifecycleEvent: (event) => { dispatched.push(["lifecycle", event]); onLifecycleEvent?.(event); },
    onStatus: (text, state) => statuses.push([text, state]),
    onFinish: () => { finished += 1; },
    onTrace: (title, message) => traces.push([title, message]),
  });
  return {
    controller, created, traces, dispatched, statuses, flushFrames, setSession: (value) => { session = value; },
    get finished() { return finished; },
  };
}

const lifecycleFrame = (cursor, type = "agent:round") => ({
  channel: "lifecycle",
  cursor,
  event: { seq: cursor, event: "lifecycle", type, agent: "coordinator", data: { round: cursor } },
});

test("cursors are committed only after the frame was dispatched", () => {
  const harness = build();
  harness.controller.connectCombined();
  harness.created[0].emit(lifecycleFrame(1));
  harness.created[0].emit(lifecycleFrame(2));
  // Nothing dispatched yet: the batch is still queued for the next frame.
  assert.deepEqual(harness.controller.getCursors(), { graph: 0, event: 0, ephemeral: null });
  assert.equal(harness.dispatched.length, 0);

  harness.flushFrames();
  assert.equal(harness.dispatched.length, 2);
  assert.equal(harness.controller.getCursors().event, 2);
});

test("a throwing handler keeps the rest of the batch and its own cursor", () => {
  const seen = [];
  const harness = build({
    onLifecycleEvent: (event) => {
      seen.push(event.seq);
      if (event.seq === 1) throw new Error("malformed frame");
    },
  });
  harness.controller.connectCombined();
  harness.created[0].emit(lifecycleFrame(1));
  harness.created[0].emit(lifecycleFrame(2));
  harness.created[0].emit(lifecycleFrame(3));
  harness.flushFrames();

  assert.deepEqual(seen, [1, 2, 3], "frames behind the failing one are still dispatched");
  assert.equal(harness.traces.length, 1, "the failure is reported instead of escaping the flush");
  assert.match(harness.traces[0][1], /malformed frame/);
  assert.equal(harness.controller.getCursors().event, 3);
});

test("a batch dropped mid-flush is replayed by the reconnect", () => {
  const seen = [];
  const harness = build({
    onLifecycleEvent: (event) => {
      seen.push(event.seq);
      // `done` closes the stream while frames of the same batch are pending.
      if (event.seq === 1) harness.controller.closeAll();
    },
  });
  harness.controller.connectCombined();
  harness.created[0].emit(lifecycleFrame(1));
  harness.created[0].emit(lifecycleFrame(2));
  harness.created[0].emit(lifecycleFrame(3));
  harness.flushFrames();

  assert.deepEqual(seen, [1], "frames behind the closed stream belong to a closed connection");
  assert.equal(harness.controller.getCursors().event, 1, "only the dispatched frame advanced the cursor");

  harness.controller.connectCombined();
  assert.equal(harness.created.length, 2);
  assert.match(harness.created[1].url, /event_cursor=1/, "the reconnect resumes after the last dispatched frame");
});

test("a stream error before the flush leaves the queued frames replayable", () => {
  const seen = [];
  const harness = build({ onLifecycleEvent: (event) => seen.push(event.seq) });
  harness.controller.connectCombined();
  harness.created[0].emit(lifecycleFrame(1));
  harness.created[0].emit(lifecycleFrame(2));
  // The connection drops before the batch is dispatched: close()/reset path.
  harness.controller.closeAll();
  harness.flushFrames();
  assert.deepEqual(seen, [], "a closed stream dispatches nothing");
  assert.equal(harness.controller.getCursors().event, 0, "queued frames never advanced the cursor");

  harness.controller.connectCombined();
  assert.match(harness.created[1].url, /events\/combined$/, "the reconnect asks from the committed cursor");
});

test("graph frames carry their own cursor", () => {
  const harness = build();
  harness.controller.connectCombined();
  harness.created[0].emit({ channel: "graph", cursor: 7, event: { sequence: 7, type: "node.state_changed" } });
  harness.flushFrames();
  assert.equal(harness.controller.getCursors().graph, 7);
  assert.equal(harness.controller.getCursors().event, 0);
});

test("seedCursors resumes after events a restored transcript already shows", () => {
  const harness = build();
  harness.controller.seedCursors({ event: 12 });
  harness.controller.connectCombined();
  assert.match(harness.created[0].url, /event_cursor=12/);
  assert.equal(harness.controller.getCursors().event, 12);
});

test("seedCursors never rewinds a live cursor", () => {
  const harness = build();
  harness.controller.connectCombined();
  harness.created[0].emit(lifecycleFrame(9));
  harness.flushFrames();
  harness.controller.seedCursors({ event: 4 });
  assert.equal(harness.controller.getCursors().event, 9);
});

test("seedCursors ignores an unusable cursor", () => {
  const harness = build();
  harness.controller.seedCursors({ event: undefined });
  harness.controller.seedCursors({ event: null });
  harness.controller.seedCursors({ event: Number.NaN });
  harness.controller.seedCursors({ event: -5 });
  harness.controller.connectCombined();
  assert.equal(harness.controller.getCursors().event, 0);
  assert.doesNotMatch(harness.created[0].url, /event_cursor/);
});

test("reset() rewinds for a new attempt", () => {
  const harness = build();
  harness.controller.connectCombined();
  harness.created[0].emit(lifecycleFrame(5));
  harness.flushFrames();
  assert.equal(harness.controller.getCursors().event, 5);
  harness.controller.reset();
  assert.deepEqual(harness.controller.getCursors(), { graph: 0, event: 0, ephemeral: null });
});
