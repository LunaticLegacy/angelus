import { apiDelete, apiJson, apiPost, apiPut } from "./backend-bridge.js";

export function listConnectors() {
  return apiJson("/api/connectors");
}

export function createConnector(payload) {
  return apiPost("/api/connectors", payload);
}

export function updateConnector(id, payload) {
  return apiPut(`/api/connectors/${encodeURIComponent(id)}`, payload);
}

export function deleteConnector(id) {
  return apiDelete(`/api/connectors/${encodeURIComponent(id)}`);
}

/** Discover remote models using the draft, without saving its credentials. */
export function fetchModels(payload) {
  return apiPost("/api/connectors/models", payload);
}

/** One explicit, minimal inference probe using the editor draft. */
export function testConnector(payload) {
  return apiPost("/api/connectors/test", payload);
}
