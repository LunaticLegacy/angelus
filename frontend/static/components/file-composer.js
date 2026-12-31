/** Generic file attachments that are registered when the message is sent. */
import { t } from "../i18n.js";
export function createFileComposer({ picker, button, previews, feedback, isRunning }) {
 const drafts = new Map();
 let activeSession = null;
 const getDraft = (id) => {
 const key = id ?? "";
 if (!drafts.has(key)) drafts.set(key, { files: [] });
 return drafts.get(key);
 };
 function render() {
 const existing = previews.querySelectorAll(".composer-file");
 existing.forEach((node) => node.remove());
 const files = activeSession ? getDraft(activeSession).files : [];
 files.forEach((file) => {
 const chip = document.createElement("span");
 chip.className = "composer-file";
 chip.textContent = `${file.name} (${Math.ceil(file.size /1024)} KB)`;
 const remove = document.createElement("button");
 remove.type = "button";
 remove.textContent = "×";
 remove.addEventListener("click", () => {
 const draft = getDraft(activeSession);
 draft.files = draft.files.filter((item) => item !== file);
 render();
 });
 chip.append(remove);
 previews.append(chip);
 });
 previews.hidden = !previews.querySelector(".composer-image") && !files.length;
 if (feedback && !feedback.textContent) feedback.hidden = !files.length;
 if (button) button.disabled = !activeSession;
 }
 function addFiles(items) {
 if (!activeSession) {
 feedback.textContent = t("composer.selectSessionFirst");
 feedback.hidden = false;
 return;
 }
 if (isRunning()) {
 feedback.textContent = t("composer.waitForRunToAttach");
 feedback.hidden = false;
 return;
 }
 const draft = getDraft(activeSession);
 draft.files = [...draft.files, ...Array.from(items).filter((file) => file.size >0 && file.size <=20 *1024 *1024)];
 render();
 }
 button?.addEventListener("click", () => picker.click());
 picker?.addEventListener("change", () => { addFiles(picker.files); picker.value = ""; });
 render();
 return {
 addFiles,
 setSession(id) {
 activeSession = id || null;
 render();
 },
 beginSend() {
 if (!activeSession) return null;
 const draft = getDraft(activeSession);
 if (!draft.files.length) return null;
 return { sessionId: activeSession, files: draft.files.slice() };
 },
 finishSend(snapshot, accepted) {
 if (!snapshot) return;
 if (accepted) {
 const draft = getDraft(snapshot.sessionId);
 draft.files = draft.files.filter((file) => !snapshot.files.includes(file));
 }
 if (activeSession === snapshot.sessionId) render();
 },
 hasDraft(sessionId = activeSession) {
 return Boolean(sessionId && getDraft(sessionId).files.length);
 },
 destroy() {
 drafts.clear();
 previews.querySelectorAll(".composer-file").forEach((node) => node.remove());
 },
 get files() { return activeSession ? getDraft(activeSession).files.slice() : []; },
 };
}
