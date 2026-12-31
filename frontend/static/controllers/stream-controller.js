
import { t } from "../i18n.js";/** Identify one round within a pane's current run. */
export function streamRoundKey(agent, data) {
  const round = data?.round;
  if (round == null || round === "" || !Number.isSafeInteger(Number(round)) || Number(round) < 1) return null;
  return JSON.stringify([agent || "coordinator", data.invocation_id || "", Number(round)]);
}

function toolKey(data) {
  return String(data.trace_tool_id || data.tool_id || data.stream_call_id || data.call_id || data.name || "tool");
}

/** Own transient streamed chat state; the view owns all transcript DOM. */
export function createStreamController({ chatView }) {
  const streams = new Map();
  const settled = new Set();
  const dirty = new Set();
  let frame = null;

  function stateFor(agent, data) {
    const key = streamRoundKey(agent, data);
    if (key === null || settled.has(key)) return null;
    let state = streams.get(key);
    if (!state) {
      state = {
        agent: agent || "coordinator",
        content: "",
        reasoning: "",
        textChanged: false,
        tools: new Map(),
        changedTools: new Set(),
        view: chatView.beginStream(agent),
      };
      streams.set(key, state);
    }
    return state;
  }

  function flush() {
    frame = null;
    for (const state of dirty) {
      if (state.textChanged) state.view.update(state.content, state.reasoning);
      if (state.changedTools.size) {
        state.view.updateTools(Array.from(state.changedTools, id => state.tools.get(id)));
      }
      state.textChanged = false;
      state.changedTools.clear();
    }
    dirty.clear();
  }

  function schedule(state) {
    dirty.add(state);
    if (frame === null) frame = requestAnimationFrame(flush);
  }

  function updateDelta(agent, data) {
    const state = stateFor(agent, data);
    if (!state) return;
    const delta = String(data.delta || "");
    if (data.channel === "tool_arguments") {
      const id = toolKey(data);
      const previous = state.tools.get(id) || {};
      state.tools.set(id, {
        ...previous,
        call_id: id,
        raw_arguments: (previous.raw_arguments || "") + delta,
        status: previous.status || t("pane.generatingArgs"),
      });
      // A late argument chunk should not redraw a card with complete arguments.
      if (previous.arguments === undefined) state.changedTools.add(id);
    } else {
      if (data.channel === "reasoning") state.reasoning += delta;
      else state.content += delta;
      state.textChanged = true;
    }
    schedule(state);
  }

  function updateTool(agent, data, status) {
    const state = stateFor(agent, data);
    if (!state) return;
    const id = toolKey(data);
    state.tools.set(id, {
      ...state.tools.get(id), ...data, call_id: id, status: status || data.status,
    });
    state.changedTools.add(id);
    schedule(state);
  }

  /** Batch facts carry ownership on the envelope, not on individual tools. */
  function updateToolBatch(agent, data, completed) {
    if (!Array.isArray(data.tool_calls)) return;
    for (const tool of data.tool_calls) {
      if (!tool || typeof tool !== "object") continue;
      const status = completed ? (tool.ok === false ? t("runtime.stepFailed") : t("runtime.completed")) : t("pane.readyToRun");
      updateTool(agent, {
        ...tool,
        round: data.round,
        invocation_id: data.invocation_id,
        arguments: tool.args ?? tool.arguments,
      }, status);
    }
  }

  function remove(key, state) {
    dirty.delete(state);
    state.view.remove();
    streams.delete(key);
  }

  /** A durable round closes its card and rejects late deltas. */
  function settle(agent, data) {
    const key = streamRoundKey(agent, data);
    if (key === null) return;
    settled.add(key);
    const state = streams.get(key);
    if (state) remove(key, state);
  }

  function discardAgent(agent) {
    for (const [key, state] of streams) {
      if (state.agent === (agent || "coordinator")) remove(key, state);
    }
  }

  function clear() {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    for (const [key, state] of streams) remove(key, state);
  }

  function reset() {
    clear();
    settled.clear();
  }

  return { updateDelta, updateTool, updateToolBatch, settle, discardAgent, clear, reset };
}
