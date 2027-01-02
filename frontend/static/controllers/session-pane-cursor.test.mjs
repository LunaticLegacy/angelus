/* Wiring guard for the restore cursor of the Session pane (CR3-P1-13 / M4-02).
 *
 * Run: node --test frontend/static/controllers/session-pane-cursor.test.mjs
 *
 * The pane factory cannot be instantiated in node (it binds a whole DOM
 * surface), so this file locks the wiring that makes the restore resume
 * instead of replaying the live attempt: the journal position is read before
 * the transcript snapshot and handed to the run stream controller before it
 * connects. The behavioural half (seedCursors → reconnect URL) is covered by
 * controllers/run-stream-controller.test.mjs.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const SOURCE = readFileSync(new URL("./session-pane-controller.js", import.meta.url), "utf8");

/** Extract the body of one top-level closure by name (balance-free heuristic). */
function section(startMarker, endMarker) {
  const start = SOURCE.indexOf(startMarker);
  assert.notEqual(start, -1, `missing ${startMarker}`);
  const end = SOURCE.indexOf(endMarker, start);
  assert.notEqual(end, -1, `missing ${endMarker} after ${startMarker}`);
  return SOURCE.slice(start, end);
}

test("the journal position comes from the durable event page", () => {
  assert.match(SOURCE, /sessionResource\(targetSession, "\/events\?limit=1"\)/);
  assert.match(SOURCE, /page\?\.durable_offset/);
});

test("a restore seeds the stream cursor before connecting", () => {
  const restore = section("async function restoreRunState(", "async function loadContextOrder(");
  const seed = restore.indexOf("seedCursors({ event: cursor })");
  const connect = restore.indexOf("connectRunGraphEvents(); connectLifecycleEvents();");
  assert.notEqual(seed, -1, "restoreRunState must seed the stream cursors");
  assert.notEqual(connect, -1, "restoreRunState must still connect the streams");
  assert.ok(seed < connect, "the seed must land before the connection opens");
  assert.match(restore, /runStreamController\.seedCursors\(\{ event: cursor \}\)/);
});

test("session switch reads the cursor before the transcript snapshot", () => {
  const switching = section("async function switchSession(", "async function start(");
  const read = switching.indexOf("const resumeCursor = durableResumeCursor(selected);");
  const snapshot = switching.indexOf("let history = loadHistory();");
  assert.notEqual(read, -1, "switchSession must read the journal position");
  assert.notEqual(snapshot, -1, "switchSession must still load the transcript");
  assert.ok(read < snapshot, "the position is read before the snapshot, never after");
  assert.match(switching, /restoreRunState\(resumeCursor\)/);
});

test("the initial rehydrate path resumes the same way", () => {
  const rehydrate = section("async function rehydrateSelectedView(", "function applySelectedSession(");
  assert.match(rehydrate, /const resumeCursor = durableResumeCursor\(sessionId\);/);
  assert.ok(rehydrate.indexOf("durableResumeCursor") < rehydrate.indexOf("await loadHistory()"));
  assert.match(rehydrate, /await restoreRunState\(resumeCursor\)/);
});

test("a new attempt and a session switch drop the previous attempt's cursor", () => {
  const switching = section("async function switchSession(", "async function start(");
  assert.match(switching, /durableHistoryCursor =0;/);
  const start = section("async function start(", "async function runStop(");
  assert.match(start, /runStreamController\.reset\(\); durableHistoryCursor =0;/);
});
