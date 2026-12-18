/** Visible model suggestions; editing, selecting and discovery never activate a connector. */
import { t } from "../i18n.js";

export function createModelPicker({ input, list, button, feedback, readDraft, fetchModels, sources, onSelect }) {
  let ticket = 0;
  let state = "idle";
  let models = [];
  let detail = "";
  let query = "";
  let selectingModel = false;
  const fingerprint = () => JSON.stringify(readDraft());
  function renderModels() {
    list.replaceChildren();
    list.hidden = !["loaded","partial","empty"].includes(state);
    if(list.hidden) return;
    const matches = models.filter(model => `${model.id} ${model.name}`.toLowerCase().includes(query));
    for (const model of matches) {
      const option = document.createElement("button");
      option.type = "button";
      option.className = "remote-model-option";
      option.setAttribute("aria-pressed", String(input.value === model.id));
      const name = document.createElement("strong");name.textContent = model.name || model.id;
      const id = document.createElement("small");id.textContent = model.id;
      option.appendChild(name);option.appendChild(id);
      option.addEventListener("click", () => {
        // Selection updates the draft, but is not a new search. Restore all
        // discovered candidates so another model can be chosen immediately.
        query = "";
        selectingModel = true;
        try {
          input.value = model.id;
          input.dispatchEvent(new Event("input",{bubbles:true}));
          input.dispatchEvent(new Event("change",{bubbles:true}));
          onSelect?.(model);
        } finally {
          selectingModel = false;
          renderModels();
        }
      });
      list.appendChild(option);
    }
    if (!matches.length) {
      const hint = document.createElement("p");
      hint.className = "remote-model-empty";
      hint.textContent = t(query ? "models.custom" : "models.empty", {id:input.value.trim()});
      list.appendChild(hint);
    }
  }
  function refresh() {
    button.textContent = t(state === "loading" ? "models.loading" : "models.fetch");
    button.disabled = state === "loading";
    feedback.textContent = state === "idle" ? "" : t(`models.${state}`, { count:models.length, detail });
    feedback.dataset.state = state;
    renderModels();
  }
  function invalidate() {ticket += 1;state="idle";models=[];refresh();}
  async function load() {
    const current = ++ticket;
    const draft = readDraft();
    const snapshot = fingerprint();
    state="loading";models=[];query="";refresh();
    try {
      const result = await fetchModels(draft);
      if(current !== ticket || fingerprint() !== snapshot) return;
      models=result.models || [];
      state=result.has_more ? "partial" : models.length ? "loaded" : "empty";
    } catch(error) {
      if(current !== ticket || fingerprint() !== snapshot) return;
      state="failed";detail=error.message;
    } finally {
      if(current === ticket) {
        if(fingerprint() !== snapshot) invalidate();else refresh();
      }
    }
  }
  button.addEventListener("click",load);
  sources.forEach(source=>{source?.addEventListener("input",invalidate);source?.addEventListener("change",invalidate);});
  input.addEventListener("input",()=>{
    if (selectingModel) return;
    query=input.value.trim().toLowerCase();
    renderModels();
  });
  return {refresh,invalidate};
}
