/**
 * Resilient browser entry for the template workbench.
 *
 * A transient localhost connection failure while resolving one ES module
 * otherwise aborts the whole static module graph. Retry the composition root
 * so a short Uvicorn restart or socket hiccup does not leave a blank shell.
 */
const APP_URL = "/static/app.js?v=mcp-agent-targets-1";
const MAX_ATTEMPTS = 4;
const RETRY_DELAY_MS = 350;

function delay(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function showBootFailure(error) {
  const message = error instanceof Error ? error.message : String(error);
  console.error("Angelus frontend failed to load", error);
  const status = document.getElementById("status");
  if (!status) return;
  // Pull the locale service in only on the failure path: a static import would
  // let a broken module graph take the boot screen down with it.
  let label = `Frontend failed to load: ${message}`;
  try {
    const { initI18n, t } = await import("./i18n.js");
    await initI18n();
    label = t("runtime.frontendLoadFailed", { message });
  } catch { /* the neutral fallback above stays on screen */ }
  status.dataset.runtimeText = label;
  status.textContent = label;
  status.className = "status error";
}

function isModuleLoadFailure(error) {
  const message = error instanceof Error ? error.message : String(error);
  return /fetch|network|load|import|timed out|connection/i.test(message);
}

for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt += 1) {
  try {
    await import(`${APP_URL}&attempt=${attempt}`);
    break;
  } catch (error) {
    if (!isModuleLoadFailure(error) || attempt === MAX_ATTEMPTS) {
      showBootFailure(error);
      break;
    }
    await delay(RETRY_DELAY_MS * attempt);
  }
}
