import { apiJson, apiPatch, apiPost, request } from "./backend-bridge.js";
import { t } from "../i18n.js";

function sessionPath(sessionId, suffix = "") {
  if (!sessionId) throw new Error(t("integrations.noSession"));
  return `/api/sessions/${encodeURIComponent(sessionId)}${suffix}`;
}

export function listSessions() {
  return apiJson("/api/sessions");
}

export function createSession({ name, projectPath = null, projectId = null }) {
  return apiPost("/api/sessions", { name, project_path: projectPath, ...(projectId ? { project_id: projectId } : {}) });
}

/** Move Session ownership through the backend, leaving navigation state to its controller. */
export function moveSessionProject(sessionId, projectId) {
  return apiPatch(sessionPath(sessionId, "/project"), { project_id: projectId ?? null });
}

export function renameSession(sessionId, name) {
 return apiPatch(sessionPath(sessionId), { name });
}

export function deleteSession(sessionId) {
  return request(sessionPath(sessionId), {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirmation: sessionId }),
  }).then(async (response) => {
    const payload = await response.json().catch(() => ({}));
    if (response.status === 404) return { missing: true };
    if (!response.ok) throw new Error(payload.detail || `${response.status} ${response.statusText}`);
    return { missing: false };
  });
}

function archiveFilename(disposition, fallback) {
  const extended = /filename\*\s*=\s*(?:UTF-8''|utf-8'')([^;]+)/i.exec(disposition);
  if (extended) {
    const raw = extended[1].trim().replace(/^"|"$/g, "");
    try { return decodeURIComponent(raw); } catch { /* fall back to filename */ }
  }
  const quoted = /filename\s*=\s*"((?:\\.|[^"])*)"/i.exec(disposition);
  if (quoted) return quoted[1].replace(/\\(.)/g, "$1");
  const plain = /filename\s*=\s*([^;]+)/i.exec(disposition);
  if (plain) return plain[1].trim().replace(/^"|"$/g, "");
  return fallback;
}

/** Download one portable Session archive as a Blob plus its server filename. */
export function exportSession(sessionId) {
  return request(sessionPath(sessionId, "/export"), { method: "GET" }).then(async (response) => {
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      throw new Error(payload?.detail || `${response.status} ${response.statusText}`);
    }
    const blob = await response.blob();
    const disposition = response.headers.get("Content-Disposition") || "";
    return { blob, filename: archiveFilename(disposition, `${sessionId}.angelus-session`) };
  });
}

export function previewSessionImport(file) {
  return request("/api/sessions/import/preview", {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  }).then(async (response) => {
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `${response.status} ${response.statusText}`);
    return payload;
  });
}

export function commitSessionImport(importId, name = null) {
  return request(`/api/sessions/import/${encodeURIComponent(importId)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(name ? { name } : {}),
  }).then(async (response) => {
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `${response.status} ${response.statusText}`);
    return payload;
  });
}

export function discardSessionImport(importId) {
  return request(`/api/sessions/import/${encodeURIComponent(importId)}`, { method: "DELETE" }).catch(() => null);
}

export function uploadSessionImage(sessionId, file) {
  const url = `${sessionPath(sessionId, "/attachments/images")}?filename=${encodeURIComponent(file.name)}`;
  return request(url, { method: "POST", headers: { "Content-Type": file.type }, body: file }).then(async (response) => {
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `${response.status} ${response.statusText}`);
    return payload;
  });
}

export function uploadSessionArtifact(sessionId, file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const value = typeof reader.result === "string" ? reader.result : "";
      const comma = value.indexOf(",");
      const data = comma >= 0 ? value.slice(comma + 1) : value;
      request(sessionPath(sessionId, "/artifacts"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ data_base64: data, logical_name: file.name, mime_type: file.type || "application/octet-stream" }),
      }).then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.detail || `${response.status} ${response.statusText}`);
        resolve(payload);
      }).catch(reject);
    };
    reader.onerror = () => reject(reader.error || new Error("读取附件失败"));
    reader.readAsDataURL(file);
  });
}

export function listMessages(sessionId, { agent = "all", before = null, limit = 80 } = {}) {
  const params = new URLSearchParams({ agent, limit: String(limit) });
  if (before !== null && before !== undefined) params.set("before", String(before));
  return apiJson(`${sessionPath(sessionId, "/messages")}?${params}`);
}

export function sessionResource(sessionId, suffix = "") {
  return sessionPath(sessionId, suffix);
}
