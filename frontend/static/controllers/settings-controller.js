import {
  loadContextHandlers,
  loadRunProfile,
  loadSessionPreferences,
  loadToolRegistry,
  saveRunProfile,
} from "../runtime/settings-api.js";

/** Coordinate settings resources without owning settings markup. */
export function createSettingsController({
  getProfileUrl,
  getProfilePayload,
  applyProfile,
  applySessionConnector,
  onContextHandlers,
}) {
  async function restore(context = {}) {
    const profile = await loadRunProfile(getProfileUrl(context));
    applyProfile(profile, context);
    const target = applySessionConnector ? await applySessionConnector(profile, context) : null;
    return { profile, target };
  }

  async function persist(overrides = {}, context = {}) {
    const profile = await saveRunProfile(getProfileUrl(context), getProfilePayload(overrides, context));
    applyProfile(profile, context);
    return profile;
  }

  async function loadTools() {
    return loadToolRegistry();
  }

  async function loadContextCatalog() {
    const payload = await loadContextHandlers();
    onContextHandlers?.(payload);
    return payload;
  }

  async function loadPreferences(sessionId) {
    return loadSessionPreferences(sessionId);
  }

  return { restore, persist, loadTools, loadContextCatalog, loadPreferences };
}
