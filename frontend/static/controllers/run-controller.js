import { controlRun, openCompactionStream, startRun } from "../runtime/run-api.js?v=mcp-approval-1";

/** Keep run commands behind one session-aware controller. */
export function createRunController({ getSessionId }) {
  function session() {
    const id = getSessionId();
    if (!id) throw new Error("尚未选择会话");
    return id;
  }

  return {
    start(payload) {
      return startRun(payload);
    },
    control(payload, targetSessionId = null) {
      const target = targetSessionId || session();
      if (!target) throw new Error("尚未选择会话");
      return controlRun(target, payload);
    },
    compact(agent, targetSessionId = null) {
      const target = targetSessionId || session();
      if (!target) throw new Error("尚未选择会话");
      return openCompactionStream(target, agent);
    },
  };
}
