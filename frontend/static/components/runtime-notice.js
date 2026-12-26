import { t } from "../i18n.js";

/** Durable, non-terminal warning event shared by every runtime subsystem. */
export const RUNTIME_WARNING_EVENT = "runtime:warning";

const WARNING_TITLES = {
  "mcp.connection_failed": (details) => t("run.warning.mcpConnectionFailed", {
    server: details.server || "MCP",
  }),
  "mcp.invalid_config": (details) => t("run.warning.mcpInvalidConfig", {
    server: details.server || "MCP",
  }),
  "mcp.duplicate_name": (details) => t("run.warning.mcpDuplicateName", {
    server: details.server || "MCP",
  }),
  "mcp.runtime_failed": () => t("run.warning.mcpRuntimeFailed"),
};

/** Return whether an event is the canonical runtime warning envelope. */
export function isRuntimeWarning(event) {
  return event?.type === RUNTIME_WARNING_EVENT && event?.data?.severity === "warning";
}

/** Resolve localized title and detail for one canonical runtime warning. */
export function runtimeWarningPresentation(event) {
  const data = event?.data && typeof event.data === "object" ? event.data : {};
  const details = data.details && typeof data.details === "object" ? data.details : {};
  const source = String(data.source || "").trim();
  const code = String(data.code || "").trim();
  const title = WARNING_TITLES[`${source}.${code}`]?.(details) || t("run.warningTitle");
  return {
    title,
    message: String(data.message ?? event?.message ?? "").trim(),
  };
}
