import assert from "node:assert/strict";
import { createStreamController } from "../frontend/static/controllers/stream-controller.js";
import { createTraceStreamReader } from "../frontend/static/runtime/trace-stream-reader.js";

const frames = new Map();
let nextFrame = 0;
globalThis.requestAnimationFrame = callback => {
  frames.set(++nextFrame, callback);
  return nextFrame;
};
globalThis.cancelAnimationFrame = id => frames.delete(id);
function flush() {
  const pending = [...frames.values()];
  frames.clear();
  pending.forEach(callback => callback());
}

const cards = [];
const controller = createStreamController({ chatView: {
  beginStream(agent) {
    const card = { agent, tools: new Map(), batches: 0, removed: false };
    cards.push(card);
    return {
      update(content, reasoning) { Object.assign(card, { content, reasoning }); },
      updateTools(tools) {
        assert.equal(card.removed, false);
        card.batches++;
        for (const tool of tools) card.tools.set(tool.call_id, tool);
      },
      remove() { card.removed = true; },
    };
  },
} });

for (let round = 1; round <= 3; round++) {
  const owner = { invocation_id: "one", round };
  const toolId = `tool-${round}`;
  controller.updateTool("coordinator", { call_id: "unscoped" }, "已完成");
  controller.updateTool("coordinator", { ...owner, tool_id: toolId, call_id: "durable-call" }, "参数生成中");
  for (const delta of ["{", '"x":', "1}"]) {
    controller.updateDelta("coordinator", { ...owner, trace_tool_id: toolId, call_id: "stream-call", channel: "tool_arguments", delta });
  }
  controller.updateToolBatch("coordinator", { ...owner, tool_calls: [
    { trace_tool_id: toolId, call_id: "provider-call", args: { x: 1 }, result: round },
  ] }, true);
  assert.equal(frames.size, 1);
  flush();
  assert.equal(cards.length, round);
  assert.equal(cards.at(-1).batches, 1);
  assert.deepEqual([...cards.at(-1).tools.keys()], [toolId]);
  assert.equal(cards.at(-1).tools.get(toolId).result, round);
  controller.settle("coordinator", owner);
  controller.updateDelta("coordinator", { ...owner, channel: "content", delta: "late" });
  assert.equal(cards.length, round);
}

const reader = createTraceStreamReader({
  loadHeaders: async () => ({ streams: [{ stream_id: "s", state: "open" }] }),
  loadRange: async () => ({
    agent_id: "coordinator", invocation_id: "two", round: 1,
    channel: "tool_arguments", tool_id: "four", provider_call_id: "provider-call",
    next_byte: 2, committed_bytes: 2, text: "{}",
  }),
  onDelta: controller.updateDelta,
  onError: error => { throw error; },
});
await reader.refresh();
controller.updateTool("coordinator", { invocation_id: "two", round: 1, tool_id: "four" }, "执行中");
flush();
assert.equal(cards.length, 4);
assert.equal(cards.at(-1).tools.size, 1);
assert.equal(cards.at(-1).tools.get("four").raw_arguments, "{}");

// Completing a round in the same frame must cancel its queued DOM updates.
controller.updateTool("coordinator", { invocation_id: "two", round: 2, tool_id: "five" }, "执行中");
controller.settle("coordinator", { invocation_id: "two", round: 2 });
flush();
assert.equal(cards.at(-1).removed, true);
assert.equal(cards.at(-1).batches, 0);
controller.reset();
assert.ok(cards.every(card => card.removed));
assert.equal(frames.size, 0);

console.log("PASS: tool ownership across rounds, batched updates, late deltas, and recovered streams");
