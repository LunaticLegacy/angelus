/** Session-local drafts and upload lifecycle; image bytes stay out of run JSON. */
import { t } from "../i18n.js";
export function attachmentImageUrl(sessionId, image) {
  if (!sessionId || !/^[A-Za-z0-9_-]+$/.test(image?.attachment_id || "")) return "";
  // Construct the confined endpoint ourselves; never trust a persisted URL.
  return `/api/sessions/${encodeURIComponent(sessionId)}/attachments/images/${encodeURIComponent(image.attachment_id)}`;
}

export function createImageComposer({ input, picker, button, previews, feedback, dropTarget, upload, resize }) {
  const drafts = new Map();
  let activeSession = null;
  const getDraft = id => {
    if (!drafts.has(id)) drafts.set(id, { text: "", images: [], pending: 0, sending: false, error: "" });
    return drafts.get(id);
  };
  function render() {
    const draft = getDraft(activeSession);
    previews.querySelectorAll(".composer-image").forEach((node) => node.remove());
    for (const image of draft.images) {
      const card = document.createElement("span"); card.className = "composer-image";
      const thumb = document.createElement("img"); thumb.src = attachmentImageUrl(activeSession, image); thumb.alt = image.filename || t("composer.imageAltFallback");
      const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "×"; remove.setAttribute("aria-label", t("composer.removeImageAria", { name: thumb.alt }));
      remove.addEventListener("click", () => { draft.images = draft.images.filter(item => item !== image); render(); });
      card.append(thumb, remove); previews.append(card);
    }
    previews.hidden = !draft.images.length && !previews.querySelector(".composer-file");
    feedback.textContent = draft.error || (draft.pending ? t("composer.uploadingImages", { count: draft.pending }) : draft.sending ? t("composer.sending") : "");
    feedback.hidden = !feedback.textContent;
    button.disabled = !activeSession || draft.sending;
  }
  async function addFiles(files) {
    const id = activeSession, draft = getDraft(id);
    if (!id) { draft.error = t("composer.selectSessionFirst"); render(); return; }
    if (draft.sending) return;
    draft.error = "";
    await Promise.all(Array.from(files).map(async file => {
      if (!/^image\/(png|jpeg|gif|webp)$/.test(file.type)) { draft.error = t("composer.imageTypeUnsupported"); return; }
      draft.pending += 1; if (activeSession === id) render();
      try {
        const image = await upload(id, file);
        if (!attachmentImageUrl(id, image)) throw new Error(t("composer.invalidImageResponse"));
        draft.images.push(image);
      } catch (error) { draft.error = t("composer.uploadFailed", { message: error.message }); }
      finally { draft.pending -= 1; if (activeSession === id) render(); }
    }));
    if (activeSession === id) render();
  }
  input.addEventListener("input", () => { getDraft(activeSession).text = input.value; });
  button.addEventListener("click", () => picker.click());
  picker.addEventListener("change", () => { addFiles(picker.files); picker.value = ""; });
  input.addEventListener("paste", event => {
    const files = Array.from(event.clipboardData?.files || []);
    if (files.length) { event.preventDefault(); addFiles(files); }
  });
  dropTarget.addEventListener("dragover", event => { if (Array.from(event.dataTransfer?.types || []).includes("Files")) event.preventDefault(); });
  dropTarget.addEventListener("drop", event => {
    if (event.dataTransfer?.files.length) { event.preventDefault(); addFiles(event.dataTransfer.files); }
  });
  return {
    addFiles,
    setSession(id) {
      if (activeSession === id) return;
      getDraft(activeSession).text = input.value;
      activeSession = id; input.value = getDraft(id).text; resize(); render();
    },
    beginSend() {
      const draft = getDraft(activeSession); draft.text = input.value;
      if (draft.sending) return null;
      if (draft.pending) { draft.error = t("composer.waitForUpload"); render(); return null; }
      if (!draft.text.trim() && !draft.images.length) return null;
      draft.sending = true; draft.error = ""; render();
      return { sessionId: activeSession, message: draft.text, images: [...draft.images] };
    },
    hasDraft(sessionId = activeSession) {
 const draft = drafts.get(sessionId);
 return Boolean(draft && (String(draft.text || "").trim() || draft.images.length || draft.pending));
 },
 finishSend(snapshot, accepted) {
      const draft = getDraft(snapshot.sessionId); draft.sending = false;
      if (accepted) {
        draft.images = draft.images.filter(image => !snapshot.images.includes(image));
        if (draft.text === snapshot.message) draft.text = "";
        if (activeSession === snapshot.sessionId && input.value === snapshot.message) { input.value = ""; resize(); }
      }
      if (activeSession === snapshot.sessionId) render();
    },
  };
}
