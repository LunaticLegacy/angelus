import { apiDelete, apiJson, apiPost, request } from "./backend-bridge.js";
import { t } from "../i18n.js";

function sessionPath(sessionId, suffix) {
  if (!sessionId) throw new Error(t("integrations.noSession"));
  return `/api/sessions/${encodeURIComponent(sessionId)}${suffix}`;
}

export const getAgents = (sessionId) => apiJson(sessionPath(sessionId, "/agents"));
export const getGraph = (sessionId) => apiJson(sessionPath(sessionId, "/graph"));
export async function getGraphOptional(sessionId) {
  const response = await request(sessionPath(sessionId, "/graph"));
  if (response.status === 404) return null;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || `${response.status} ${response.statusText}`);
  return payload;
}
export const getGraphInfo = (sessionId) => apiJson(`${sessionPath(sessionId, "/graph")}/info`);
export const getWorkflow = (sessionId) => apiJson(sessionPath(sessionId, "/workflow"));
export const getPlan = (sessionId, agent) => apiJson(`${sessionPath(sessionId, "/plan")}${agent === "coordinator" ? "" : `?agent=${encodeURIComponent(agent)}`}`);
export const getTrace = (sessionId, cursor) => apiJson(`${sessionPath(sessionId, "/events")}?limit=200${cursor ? `&before=${encodeURIComponent(cursor)}` : ""}`);
export const getUsage = (sessionId) => apiJson(sessionPath(sessionId, "/usage"));
export const getContext = (sessionId, agentId) => apiJson(sessionPath(sessionId, `/agents/${encodeURIComponent(agentId)}/context`));
/**
 * Compose the next request without sending it.
 *
 * `contextHandler` composes a handler that is not saved yet, which is what the
 * block order editor needs; omitting it composes the saved profile handler.
 */
export function previewContext(sessionId, agentId, { message = "", contextHandler = "" } = {}) {
  const body = { message };
  if (contextHandler) body.context_handler = contextHandler;
  return apiPost(sessionPath(sessionId, `/agents/${encodeURIComponent(agentId)}/context/request-preview`), body);
}
export function getContextBlocks(sessionId, agentId, { contextHandler = "", fresh = false } = {}) {
  const query = new URLSearchParams();
  if (contextHandler) query.set("context_handler", contextHandler);
  // `fresh` asks the backend to recompose instead of answering from its cache,
  // which is what the order panel's refresh button needs when the Session
  // changed behind the editor's back.
  if (fresh) query.set("fresh", "1");
  const search = query.toString();
  return apiJson(
    `${sessionPath(sessionId, `/agents/${encodeURIComponent(agentId)}/context/blocks`)}${search ? `?${search}` : ""}`
  );
}
export const getCompactionInput = (sessionId, agentId) => apiJson(sessionPath(sessionId, `/agents/${encodeURIComponent(agentId)}/context/compaction-input`));
export function getCalls(sessionId, agentId, { executionId = "", limit = 200 } = {}) {
  const query = new URLSearchParams({ limit: String(limit) });
  if (executionId) query.set("execution_id", executionId);
  return apiJson(`${sessionPath(sessionId, `/agents/${encodeURIComponent(agentId)}/calls`)}?${query}`);
}
export const getContextGraph = (sessionId, agentId, refresh = false) => apiJson(`${sessionPath(sessionId, `/agents/${encodeURIComponent(agentId)}/context-graph`)}${refresh ? `?refresh=${Date.now()}` : ""}`);
export const addGraphAgent = (sessionId, payload) => apiPost(sessionPath(sessionId, "/workflow/agents"), payload);
export const connectGraphNodes = (sessionId, payload) => apiPost(sessionPath(sessionId, "/workflow/connections"), payload);
export const setGraphMapper = (sessionId, payload) => apiPost(sessionPath(sessionId, "/workflow/mapper"), payload);
export const setGraphRouter = (sessionId, payload) => apiPost(sessionPath(sessionId, "/workflow/router"), payload);
export const removeGraphAgent = (sessionId, name) => apiDelete(sessionPath(sessionId, `/workflow/agents/${encodeURIComponent(name)}`));
export const disconnectGraphNodes = (sessionId, payload) => apiDelete(sessionPath(sessionId, "/workflow/connections"), payload);

/** Atomic workflow commit: never emulate it with sequential graph mutations. */
export async function saveWorkflow(sessionId, workflow) {
  const payload = {
    nodes: workflow.nodes.map(node => ({id:node.id, system_prompt:node.system_prompt || ""})),
    edges: workflow.edges.map(edge => ({source:edge.source, target:edge.target})),
    mappers: workflow.mappers || {}, routers: workflow.routers || {},
  };
  const response = await request(sessionPath(sessionId,"/workflow"), {
    method:"PUT", headers:{"Content-Type":"application/json","If-Match":`"${workflow.revision}"`},
    body:JSON.stringify(payload),
  });
  const body = await response.json().catch(()=>({}));
  if(!response.ok) {
    const detail = body.detail;
    const error = new Error(typeof detail === "string" ? detail : detail?.message || (Array.isArray(detail) ? detail.map(item=>item.msg).join("; ") : "Workflow request failed"));
    error.code=detail?.code;error.status=response.status;throw error;
  }
  return body;
}
export const getExecutionGraph = (sessionId, executionId) => apiJson(sessionPath(sessionId,"/graph") + `?execution_only=true${executionId ? `&execution_id=${encodeURIComponent(executionId)}` : ""}`);
export const getExecutionAttempts = sessionId => apiJson(sessionPath(sessionId,"/events/attempts"));

export function listAgentTasks(sessionId, agentId, executionId="", before=0) {
  const query=new URLSearchParams({limit:"50",before:String(before)});
  if(executionId)query.set("execution_id",executionId);
  return apiJson(sessionPath(sessionId,`/agents/${encodeURIComponent(agentId)}/tasks?${query}`));
}
export function getAgentTask(sessionId, agentId, taskId, executionId="") {
  const query=executionId?`?${new URLSearchParams({execution_id:executionId})}`:"";
  return apiJson(sessionPath(sessionId,`/agents/${encodeURIComponent(agentId)}/tasks/${encodeURIComponent(taskId)}${query}`));
}

export const getTraceCall=(sessionId,callId)=>apiJson(sessionPath(sessionId,`/trace/calls/${encodeURIComponent(callId)}`));
export const getTraceRequest=(sessionId,attemptId)=>apiJson(sessionPath(sessionId,`/trace/requests/${encodeURIComponent(attemptId)}`));
export const getTraceStreams=(sessionId)=>apiJson(sessionPath(sessionId,'/trace/streams'));
export const getTraceStream=(sessionId,streamId,afterByte=0)=>apiJson(sessionPath(sessionId,`/trace/streams/${encodeURIComponent(streamId)}?after_byte=${afterByte}`));
