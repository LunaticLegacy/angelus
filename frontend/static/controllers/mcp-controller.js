import {
  deleteMcpServer,
  listMcpBindings,
  listMcpServers,
  probeMcpServer,
  saveMcpBindings,
  saveMcpServer,
} from "../runtime/mcp-api.js";

/** Coordinate MCP server data with the selected session's binding policy. */
export function createMcpController({ getSessionId, hasSession }) {
  async function load() {
    const sessionId = hasSession() ? getSessionId() : null;
    const [serverPayload, bindingPayload] = await Promise.all([
      listMcpServers(),
      sessionId ? listMcpBindings(sessionId) : Promise.resolve({ bindings: [] }),
    ]);
    return {
      servers: Array.isArray(serverPayload?.servers) ? serverPayload.servers : [],
      bindings: Array.isArray(bindingPayload?.bindings) ? bindingPayload.bindings : [],
      agents: Array.isArray(bindingPayload?.agents) ? bindingPayload.agents : [],
    };
  }

  async function save(serverId, payload) {
    const server = await saveMcpServer(serverId, payload);
    return server;
  }

  async function saveBindings(bindings, sessionId = getSessionId()) {
    return saveMcpBindings(sessionId, bindings);
  }

  async function remove(serverId) {
    await deleteMcpServer(serverId);
  }

  async function probe(serverId) {
    return probeMcpServer(serverId);
  }

  return { load, save, saveBindings, remove, probe };
}
