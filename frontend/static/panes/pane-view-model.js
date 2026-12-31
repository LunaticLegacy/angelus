/** Pane view model: pure data transforms shared by both Session panes.
 *
 * Migrated verbatim out of controllers/session-pane-controller.js:
 *   imageReferences            461-463
 *   liveTools                  515-529
 *   terminalErrorText          530-541  (doc comment 530 + resolver 531-541)
 *   terminatedCardFromEvent    542-583
 *   terminatedCardKey          584-586
 *   messageForChat             622-628
 *
 * The bodies are the original closures, unchanged, with `export` added and the
 * closure's one-space indent moved to module level. Every function here is pure:
 * it reads only its arguments and touches no DOM, no module scope, no i18n and no
 * clock, so the same input always yields the same output. Nothing is cached at
 * module scope and there is no module-level mutable state.
 *
 * Deliberately not migrated (they are not zero-coupling leaves):
 *   agentCard        223-227  reads matchMedia + currentRunGraph.edges and needs
 *                             escapeHtml / agentIdentity / t injected
 *   planAgentLabel   268-271  needs t plus the result of knownPlanAgents(), which
 *                             reads currentAgents + currentRunGraph.nodes
 * Both belong to panes/pane-agents.js (migration step 4).
 *
 * Concurrency: this module owns no mutex, lock, semaphore, queue, event or await
 * boundary and performs no I/O. It runs on the browser main thread and only
 * transforms already-received event/message payloads, so it adds no entry to the
 * lock-relation documents.
 */

export function imageReferences(images = []) {
 return (images || []).map(({ attachment_id, media_type }) => ({ attachment_id, media_type, detail: "auto" }));
}

export function liveTools(data) {
 const calls = data?.tool_calls || [];
 if (!Array.isArray(calls)) return [];
 return calls.filter((item) => item && typeof item === "object").map((item) => ({
 call_id: item.call_id,
 stream_call_id: item.stream_call_id,
 trace_tool_id: item.trace_tool_id,
 name: String(item.name || "unknown"),
 arguments: item.args ?? item.arguments ?? {},
 result: item.result ?? item.output ?? "",
 status: item.status || undefined,
 ok: item.ok,
 duration_ms: Number.isFinite(Number(item.duration_ms)) ? Number(item.duration_ms) : null,
 }));
}

/** Turn an error value (object, exception shape, string) into readable text. */
export function terminalErrorText(value, fallback = "") {
 if (value === undefined || value === null || value === "") return fallback;
 if (typeof value === "string") return value;
 if (typeof value === "object") {
 const inner = value.message ?? value.detail ?? value.reason ?? value.error;
 if (inner !== undefined && inner !== null && inner !== "") return terminalErrorText(inner, fallback);
 if (value.type) return String(value.type);
 try { return JSON.stringify(value); } catch { return fallback; }
 }
 return String(value);
}

export function terminatedCardFromEvent(event) {
 const data = event.data || {};
 const agent = event.agent || "coordinator";
 return {
 role: "assistant",
 kind: "terminated_round",
 terminated: true,
 agent,
 content: String(data.assistant_content || ""),
 reasoning: String(data.reasoning_content || ""),
 tool_arguments: String(data.tool_arguments || ""),
 images: [],
 tools: liveTools(data),
 round: data.round,
 round_id: String(data.round_id || `${data.invocation_id || ""}:${data.round || ""}`),
 invocation_id: data.invocation_id || event.invocation_id,
 execution_id: event.execution_id,
 phase: data.phase || "unknown",
 outcome: data.outcome || "interrupted",
 reason: data.reason || "",
 error: data.error || null,
 stop_requested: Boolean(data.stop_requested),
 force_stopped: Boolean(data.force_stopped),
 committed: false,
 save_failed: Boolean(data.save_failed),
 save_error: data.save_error || null,
 context_timeline: data.context_timeline,
 timestamp: data.timestamp || event.timestamp,
 event_id: event.event_id,
 termination: {
 outcome: data.outcome || "interrupted",
 phase: data.phase || "unknown",
 reason: data.reason || "",
 error: data.error || null,
 stop_requested: Boolean(data.stop_requested),
 force_stopped: Boolean(data.force_stopped),
 committed: false,
 save_failed: Boolean(data.save_failed),
 save_error: data.save_error || null,
 },
 };
}

export function terminatedCardKey(card, event = {}) {
 return String(event.event_id || card.round_id || `${card.invocation_id || ""}:${card.round || ""}`);
}

export function messageForChat(message) {
 return {
 ...message,
 timestamp: message.timestamp ?? message.created_at ?? null,
 duration_ms: message.duration_ms ?? message.round_duration_ms ?? null,
 };
}
