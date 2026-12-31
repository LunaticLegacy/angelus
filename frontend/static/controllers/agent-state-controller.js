
import { t } from "../i18n.js";function stateView(canonical, message, agentId, acknowledged) {
  const ui = acknowledged ? "idle"
    : canonical === "succeeded" ? "completed"
      : ["pending", "queued"].includes(canonical) ? "pending"
        : ["stopped", "interrupted"].includes(canonical) ? "stopped"
          : canonical === "failed" ? "error"
            : ["cancelled", "skipped"].includes(canonical) ? "idle" : canonical;
  return { canonical, ui, message: acknowledged ? t("agentState.acknowledged") : message };
}

export function createAgentStateController({ getSessionId, getGraph, getRunActive }) {
  function acknowledgedAgents() {
    try { return new Set(JSON.parse(localStorage.getItem(`llmfetcherAcknowledgedAgents:${getSessionId()}`) || "[]")); }
    catch { return new Set(); }
  }

  function stateLabel(state) {
    return ({ idle: t("agentEditor.state.idle"), pending: t("agentState.statePending"), queued: t("agentState.stateQueued"), running: t("runtime.running"), succeeded: t("agentState.stateSucceeded"), completed: t("agentState.stateSucceeded"), failed: t("agentState.stateFailed"), stopped: t("runtime.stopped"), interrupted: t("agentEditor.state.interrupted"), cancelled: t("agentEditor.state.cancelled"), skipped: t("agentEditor.state.skipped") })[state] || state;
  }

  function stateFor(agentId, agents = []) {
    if (agentId === "all") {
      const views = agents.filter((agent) => agent.id !== "all").map((agent) => stateFor(agent.id, agents));
      if (views.some((view) => view.canonical === "running")) return stateView("running", t("agentState.sessionState", { state: stateLabel("running") }), agentId, false);
      if (views.some((view) => view.canonical === "queued")) return stateView("queued", t("agentState.sessionState", { state: stateLabel("queued") }), agentId, false);
      const terminal = String(getGraph()?.state || "");
      if (!getRunActive() && terminal === "completed") return stateView("succeeded", t("agentState.sessionState", { state: stateLabel("succeeded") }), agentId, acknowledgedAgents().has(agentId));
      if (!getRunActive() && terminal === "failed") return stateView("failed", t("agentState.sessionState", { state: stateLabel("failed") }), agentId, false);
      if (!getRunActive() && ["stopped", "interrupted"].includes(terminal)) return stateView("stopped", t("agentState.sessionState", { state: stateLabel("stopped") }), agentId, false);
      const canonical = ["failed", "stopped", "succeeded"].find((state) => views.some((view) => view.canonical === state)) || "idle";
      return stateView(canonical, canonical === "idle" ? t("agentState.sessionIdle") : t("agentState.sessionState", { state: stateLabel(canonical) }), agentId, acknowledgedAgents().has(agentId));
    }
    const node = (getGraph()?.nodes || []).find((item) => item.id === agentId);
    if (node?.state) {
      if (node.state === "pending" && !node.updated_at) return stateView("idle", t("agentState.roundNotStarted"), agentId, false);
      return stateView(node.state, node.error || node.reason || node.message || stateLabel(node.state), agentId, acknowledgedAgents().has(agentId));
    }
    return stateView("idle", t("agentState.roundNotStarted"), agentId, false);
  }

  function runState(agentId, agents) { return stateFor(agentId, agents).ui; }

  function nodeFor(agentId) { return (getGraph()?.nodes || []).find((node) => node.id === agentId) || null; }

  function acknowledge(agentId, agents) {
    const acknowledged = acknowledgedAgents();
    if (agentId === "all") agents.filter((agent) => agent.id !== "all" && runState(agent.id, agents) === "completed").forEach((agent) => acknowledged.add(agent.id));
    else acknowledged.add(agentId);
    localStorage.setItem(`llmfetcherAcknowledgedAgents:${getSessionId()}`, JSON.stringify([...acknowledged]));
  }

  return { stateFor, runState, nodeFor, acknowledge };
}
