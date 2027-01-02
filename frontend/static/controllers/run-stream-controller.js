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

 // One SSE frame arrives per token. Dispatching every frame re-enters the whole
 // event pipeline for text the browser cannot paint yet, so frames are queued
 // and flushed once per animation frame. Transport cursors still advance per
 // frame, so reconnect logic is unaffected by the batching. Adjacent deltas of
 // one stream are concatenated before dispatch; the queue is FIFO, so a merged
 // delta never crosses a lifecycle event that arrived between its frames.
 const DISPATCH_FALLBACK_MS =16;
 const DELTA_IDENTITY_FIELDS = ["stream_id", "round", "invocation_id", "tool_id", "call_id", "provider_call_id"];
 let dispatchQueue = [];
 let dispatchSource = null;
 let dispatchFrame =0;
 let dispatchTimer = null;

 function clearDispatchTick() {
 if (dispatchFrame && typeof cancelAnimationFrame === "function") cancelAnimationFrame(dispatchFrame);
 dispatchFrame =0;
 if (dispatchTimer !== null) { try { clearTimeout(dispatchTimer); } catch {} }
 dispatchTimer = null;
 }

 function dropDispatchQueue() {
 clearDispatchTick();
 dispatchQueue = [];
 dispatchSource = null;
 }

 function scheduleDispatchTick() {
 if (dispatchFrame || dispatchTimer !== null) return;
 if (typeof requestAnimationFrame === "function") {
 dispatchFrame = requestAnimationFrame(() => { dispatchFrame =0; flushDispatch(); });
 return;
 }
 dispatchTimer = setTimeout(() => { dispatchTimer = null; flushDispatch(); }, DISPATCH_FALLBACK_MS);
 }

 /** Whether two queued stream deltas may be concatenated without losing meaning. */
 function mergeableDelta(previous, next) {
 if (!previous || !next) return false;
 if (previous.event !== "lifecycle" || next.event !== "lifecycle") return false;
 if (previous.type !== "agent:stream_delta" || next.type !== "agent:stream_delta") return false;
 if (Boolean(previous.ephemeral) !== Boolean(next.ephemeral)) return false;
 if (String(previous.agent || "") !== String(next.agent || "")) return false;
 const left = previous.data, right = next.data;
 if (!left || !right || typeof left !== "object" || typeof right !== "object") return false;
 if (String(left.channel || "") !== String(right.channel || "")) return false;
 for (const field of DELTA_IDENTITY_FIELDS) {
 if (String(left[field] ?? "") !== String(right[field] ?? "")) return false;
 }
 // The trace reader validates a delta against its UTF-8 byte range, so only
 // ranges the sender left contiguous may be joined.
 if (left.stream_id === undefined || left.stream_id === null) return false;
 const leftEnd = Number(left.byte_end);
 return Number.isFinite(leftEnd) && leftEnd === Number(right.byte_start);
 }

 /** Concatenate two mergeable deltas, keeping the first byte range. */
 function mergeDelta(previous, next) {
 const left = previous.data || {}, right = next.data || {};
 const data = { ...right, delta: `${left.delta || ""}${right.delta || ""}` };
 if ("byte_start" in left) data.byte_start = left.byte_start;
 return { ...next, data };
 }

 function enqueueDispatch(channel, event, cursor) {
 if (dispatchSource !== combinedSource) dropDispatchQueue();
 dispatchSource = combinedSource;
 const last = dispatchQueue[dispatchQueue.length -1];
 if (channel === "lifecycle" && last && last.channel === "lifecycle" && mergeableDelta(last.event, event)) {
 last.event = mergeDelta(last.event, event);
 if (Number.isSafeInteger(cursor) && cursor >=0) last.cursor = cursor;
 } else {
 dispatchQueue.push({ channel, event, cursor: Number.isSafeInteger(cursor) ? cursor : null });
 }
 scheduleDispatchTick();
 }

 /** Advance the transport cursor of one frame that was actually dispatched. */
 function commitDispatchCursor(item) {
 const cursor = item.cursor;
 if (!Number.isSafeInteger(cursor) || cursor <0) return;
 if (item.channel === "graph") graphCursor = cursor;
 else if (item.event?.ephemeral) ephemeralCursor = cursor;
 else lifecycleCursor = cursor;
 }

 function flushDispatch() {
 clearDispatchTick();
 const queue = dispatchQueue;
 const source = dispatchSource;
 dispatchQueue = [];
 dispatchSource = null;
 for (let index =0; index < queue.length; index +=1) {
 const item = queue[index];
 // A handler may close or replace the stream mid-flush; the frames behind it
 // belong to a closed connection. Their cursors were never committed, so the
 // reconnect replays them instead of losing them.
 if (destroyed || !source || source !== combinedSource || getSessionId() !== combinedSessionId) return;
 try {
 if (item.channel === "graph") onGraphEvent(item.event);
 else onLifecycleEvent(item.event);
 } catch (error) {
 // One malformed frame must not discard the rest of the batch; the cursor
 // still advances so a reconnect cannot loop on the same broken frame.
 onTrace(t("pane.invalidRunEvent"), error.message);
 }
 commitDispatchCursor(item);
 }
 }

 function activeRunStatus(state) {
 return Boolean(state?.active) || ACTIVE_STATES.has(String(state?.status || state?.state || ""));
 }

 function stopCombinedTimer() {
 if (combinedResumeTimer !== null) { try { clearTimeout(combinedResumeTimer); } catch {} }
 combinedResumeTimer = null;
 }

 function closeCombined() {
 stopCombinedTimer();
 dropDispatchQueue();
 combinedSource?.close?.();
 combinedSource = null;
 combinedSessionId = "";
 }

 function closeCombinedSource() {
 dropDispatchQueue();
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
 // The cursor travels with the frame and is committed only once the event
 // was dispatched, so a dropped batch is replayed instead of lost.
 enqueueDispatch("graph", event, Number(frame.cursor ?? event.sequence));
 return;
 }
 if (frame.channel === "lifecycle") {
 const event = frame.event || {};
 const cursor = event.ephemeral
 ? Number(frame.cursor ?? event.ephemeral_sequence)
 : Number(frame.cursor ?? event.seq);
 enqueueDispatch("lifecycle", event, cursor);
 return;
 }
 if (frame.channel === "control") {
 // A close must not overtake the events received before it.
 flushDispatch();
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

 /**
  * Resume after events a restored transcript already shows.
  *
  * Reconnecting at cursor 0 replays the whole live attempt on top of the
  * transcript that was just rebuilt from the durable context store: duplicate
  * assistant cards, duplicate error blocks and ghost streaming cards. Seeding
  * only ever moves a cursor forward, so a later restore cannot rewind a live
  * stream.
  */
 function seedCursors({ graph, event } = {}) {
 const nextGraph = Number(graph);
 if (Number.isSafeInteger(nextGraph) && nextGraph > graphCursor) graphCursor = nextGraph;
 const nextEvent = Number(event);
 if (Number.isSafeInteger(nextEvent) && nextEvent > lifecycleCursor) {
 lifecycleCursor = nextEvent;
 lifecycleLegacyCursor = nextEvent;
 }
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
 seedCursors,
 getCursors: () => ({ graph: graphCursor, event: lifecycleCursor, ephemeral: ephemeralCursor }),
 };
}
