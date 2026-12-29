/** Own Run graph and lifecycle SSE connections, cursors, and stale-session guards.
 *
 * The preferred transport is one combined `/events/combined` stream per pane.
 * The legacy graph/lifecycle pair stays available when a caller does not
 * provide `combinedUrl`, but the Session pane always uses the combined path so
 * two concurrently running panes consume two browser connections, not four.
 */
import { t } from "../i18n.js";
export function createRunStreamController({
 getSessionId,
 isRunActive,
 combinedUrl = null,
 graphUrl = null,
 lifecycleUrl = null,
 getRunStatus,
 createEventStream,
 closedState,
 onGraphEvent,
 onLifecycleEvent,
 onStatus,
 onFinish,
 onTrace = () => {},
}) {
 const ACTIVE_STATES = new Set([
 "queued", "preparing", "materializing_tools", "connecting_mcp",
 "materializing_swarm", "loading_context", "running", "stopping", "force_stopping",
 ]);
 const RESUME_DELAY_MS =1000;

 let combinedSource = null;
 let combinedSessionId = "";
 let combinedResumeTimer = null;
 let combinedStatusCheckPending = false;
 let graphCursor =0;
 let lifecycleCursor =0;
 let ephemeralCursor = null;

 let graphSource = null;
 let lifecycleSource = null;
 let graphResumeTimer = null;
 let lifecycleResumeTimer = null;
 let graphSessionId = "";
 let lifecycleSessionId = "";
 let graphLegacyCursor =0;
 let lifecycleLegacyCursor =0;
 let graphStatusCheckPending = false;
 let lifecycleStatusCheckPending = false;

 function activeRunStatus(state) {
 return Boolean(state?.active) || ACTIVE_STATES.has(String(state?.status || state?.state || ""));
 }

 function stopCombinedTimer() {
 if (combinedResumeTimer !== null) { try { clearTimeout(combinedResumeTimer); } catch {} }
 combinedResumeTimer = null;
 }

 function closeCombined() {
 stopCombinedTimer();
 combinedSource?.close?.();
 combinedSource = null;
 combinedSessionId = "";
 }

 function closeCombinedSource() {
 combinedSource?.close?.();
 combinedSource = null;
 combinedSessionId = "";
 }

 function classifyRunStatus(state) {
 if (activeRunStatus(state)) return "active";
 return "inactive";
 }

 function combinedResume(broken) {
 if (combinedSource !== broken) return;
 closeCombinedSource();
 onStatus(t("pane.runStreamInterrupted"), "running");
 stopCombinedTimer();
 combinedResumeTimer = setTimeout(() => {
 combinedResumeTimer = null;
 if (destroyed || !isRunActive() || combinedSource) return;
 connectCombined();
 }, RESUME_DELAY_MS);
 }

 function combinedCheckStatus(broken) {
 if (combinedSource !== broken || combinedStatusCheckPending) return;
 combinedStatusCheckPending = true;
 const sessionId = combinedSessionId;
 Promise.resolve(getRunStatus(sessionId))
 .then((state) => {
 if (combinedSource !== broken) return;
 if (classifyRunStatus(state) === "active") combinedResume(broken);
 else {
 closeCombinedSource();
 if (isRunActive()) onFinish();
 }
 })
 .catch(() => { if (combinedSource === broken) combinedResume(broken); })
 .finally(() => { combinedStatusCheckPending = false; });
 }

 function connectCombined() {
 if (destroyed || typeof combinedUrl !== "function") return;
 const sessionId = getSessionId();
 if (!sessionId) return;
 if (combinedSource && combinedSessionId === sessionId) return;
 closeCombined();
 const source = createEventStream(combinedUrl({
 graph: graphCursor,
 event: lifecycleCursor,
 ephemeral: ephemeralCursor,
 }));
 combinedSource = source;
 combinedSessionId = sessionId;
 source.onmessage = (message) => {
 if (combinedSource !== source || getSessionId() !== combinedSessionId) return;
 let frame;
 try { frame = JSON.parse(message.data); }
 catch (error) { onTrace(t("pane.invalidRunEvent"), error.message); return; }
 if (!frame || typeof frame !== "object") return;
 if (frame.channel === "graph") {
 const event = frame.event || {};
 const cursor = Number(frame.cursor ?? event.sequence);
 if (Number.isSafeInteger(cursor) && cursor >=0) graphCursor = cursor;
 onGraphEvent(event);
 return;
 }
 if (frame.channel === "lifecycle") {
 const event = frame.event || {};
 if (event.ephemeral) {
 const cursor = Number(frame.cursor ?? event.ephemeral_sequence);
 if (Number.isSafeInteger(cursor) && cursor >=0) ephemeralCursor = cursor;
 } else {
 const cursor = Number(frame.cursor ?? event.seq);
 if (Number.isSafeInteger(cursor) && cursor >=0) lifecycleCursor = cursor;
 }
 onLifecycleEvent(event);
 return;
 }
 if (frame.channel === "control") {
 const graph = Number(frame.graph_cursor);
 const lifecycle = Number(frame.event_cursor);
 const ephemeral = Number(frame.ephemeral_cursor);
 if (Number.isSafeInteger(graph) && graph >=0) graphCursor = graph;
 if (Number.isSafeInteger(lifecycle) && lifecycle >=0) lifecycleCursor = lifecycle;
 if (Number.isSafeInteger(ephemeral) && ephemeral >=0) ephemeralCursor = ephemeral;
 if (frame.closed) {
 closeCombinedSource();
 if (isRunActive()) onFinish();
 }
 }
 };
 source.onerror = () => {
 if (combinedSource !== source) return;
 if (source.readyState === closedState) {
 if (!isRunActive()) {
 closeCombinedSource();
 return;
 }
 combinedCheckStatus(source);
 return;
 }
 combinedCheckStatus(source);
 };
 }

 function connectGraphLegacy() {
 closeGraphLegacy();
 const sessionId = getSessionId();
 const source = createEventStream(graphUrl(graphLegacyCursor));
 graphSource = source;
 graphSessionId = sessionId;
 source.onmessage = (message) => {
 if (getSessionId() !== graphSessionId) return;
 const event = JSON.parse(message.data);
 const cursor = Number(event.sequence || message.lastEventId);
 if (Number.isSafeInteger(cursor) && cursor >=0) graphLegacyCursor = cursor;
 onGraphEvent(event);
 };
 source.onerror = () => {
 if (graphSource !== source) return;
 if (source.readyState === closedState) {
 if (!isRunActive()) onFinish();
 return;
 }
 if (graphStatusCheckPending) return;
 graphStatusCheckPending = true;
 getRunStatus(sessionId)
 .then((state) => {
 if (graphSource !== source) return;
 if (activeRunStatus(state)) resumeGraphLegacy(source);
 else onFinish();
 })
 .catch(() => { if (graphSource === source) resumeGraphLegacy(source); })
 .finally(() => { graphStatusCheckPending = false; });
 };
 }

 function resumeGraphLegacy(broken) {
 if (graphSource !== broken) return;
 try { broken.close(); } catch {}
 graphSource = null;
 onStatus(t("pane.graphStreamInterrupted"), "running");
 if (graphResumeTimer !== null) { try { clearTimeout(graphResumeTimer); } catch {} }
 graphResumeTimer = setTimeout(() => {
 graphResumeTimer = null;
 if (destroyed || !isRunActive() || graphSource) return;
 connectGraphLegacy();
 }, RESUME_DELAY_MS);
 }

 function closeGraphLegacy() {
 if (graphResumeTimer !== null) { try { clearTimeout(graphResumeTimer); } catch {} }
 graphResumeTimer = null;
 graphSource?.close();
 graphSource = null;
 graphSessionId = "";
 }

 function connectLifecycleLegacy() {
 closeLifecycleLegacy();
 const sessionId = getSessionId();
 const source = createEventStream(lifecycleUrl(lifecycleLegacyCursor));
 lifecycleSource = source;
 lifecycleSessionId = sessionId;
 source.onmessage = (message) => {
 if (getSessionId() !== lifecycleSessionId) return;
 const cursor = Number(message.lastEventId);
 if (Number.isSafeInteger(cursor) && cursor >=0) lifecycleLegacyCursor = cursor;
 try {
 const event = JSON.parse(message.data);
 onLifecycleEvent(event);
 if (["done", "error", "stopped"].includes(String(event?.event || event?.type))) {
 source.close();
 if (lifecycleSource === source) lifecycleSource = null;
 }
 } catch (error) { onTrace(t("pane.invalidLifecycleEvent"), error.message); }
 };
 source.onerror = () => {
 if (lifecycleSource !== source) return;
 if (source.readyState === closedState) {
 lifecycleSource = null;
 return;
 }
 if (lifecycleStatusCheckPending) return;
 lifecycleStatusCheckPending = true;
 getRunStatus(sessionId)
 .then((state) => {
 if (lifecycleSource !== source) return;
 if (activeRunStatus(state)) resumeLifecycleLegacy(source);
 else {
 source.close();
 lifecycleSource = null;
 onFinish();
 }
 })
 .catch(() => { if (lifecycleSource === source) resumeLifecycleLegacy(source); })
 .finally(() => { lifecycleStatusCheckPending = false; });
 };
 }

 function resumeLifecycleLegacy(broken) {
 if (lifecycleSource !== broken) return;
 try { broken.close(); } catch {}
 lifecycleSource = null;
 onStatus(t("pane.lifecycleStreamInterrupted"), "running");
 if (lifecycleResumeTimer !== null) { try { clearTimeout(lifecycleResumeTimer); } catch {} }
 lifecycleResumeTimer = setTimeout(() => {
 lifecycleResumeTimer = null;
 if (destroyed || !isRunActive() || lifecycleSource) return;
 connectLifecycleLegacy();
 }, RESUME_DELAY_MS);
 }

 function closeLifecycleLegacy() {
 if (lifecycleResumeTimer !== null) { try { clearTimeout(lifecycleResumeTimer); } catch {} }
 lifecycleResumeTimer = null;
 lifecycleSource?.close();
 lifecycleSource = null;
 lifecycleSessionId = "";
 }

 function closeGraph() {
 if (combinedUrl) closeCombined();
 else closeGraphLegacy();
 }

 function closeLifecycle() {
 if (combinedUrl) closeCombined();
 else closeLifecycleLegacy();
 }

 function closeAll() {
 closeCombined();
 closeGraphLegacy();
 closeLifecycleLegacy();
 }

 function reset() {
 closeAll();
 graphCursor =0;
 lifecycleCursor =0;
 ephemeralCursor = null;
 combinedStatusCheckPending = false;
 graphLegacyCursor =0;
 lifecycleLegacyCursor =0;
 graphStatusCheckPending = false;
 lifecycleStatusCheckPending = false;
 }

 function connectGraph() {
 if (combinedUrl) connectCombined();
 else connectGraphLegacy();
 }

 function connectLifecycle() {
 if (combinedUrl) connectCombined();
 else connectLifecycleLegacy();
 }

 // Pane destruction cancels delayed reconnects so a closed pane cannot reopen
 // an EventSource after its Session was detached.
 let destroyed = false;
 function destroy() {
 destroyed = true;
 reset();
 }

 return {
 connectCombined,
 connectGraph,
 connectLifecycle,
 closeGraph,
 closeLifecycle,
 closeAll,
 reset,
 destroy,
 getCursors: () => ({ graph: graphCursor, event: lifecycleCursor, ephemeral: ephemeralCursor }),
 };
}
