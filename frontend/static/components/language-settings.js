/** Language settings coverage summary rendered from the generated i18n audit. */
import coverage from "../i18n-coverage.js";
import { t, currentLocale } from "../i18n.js";

const AREA_KEYS = {
 shell: "settings.language.coverage.area.shell",
 template: "settings.language.coverage.area.template",
 chat: "settings.language.coverage.area.chat",
 pluginMcp: "settings.language.coverage.area.pluginMcp",
 notes: "settings.language.coverage.area.notes",
 externalHub: "settings.language.coverage.area.externalHub",
 other: "settings.language.coverage.area.other",
 runtime: "settings.language.coverage.area.runtime",
};

function escapeHtml(value) {
 return String(value)
 .replaceAll("&", "&amp;")
 .replaceAll("<", "&lt;")
 .replaceAll(">", "&gt;")
 .replaceAll('"', "&quot;")
 .replaceAll("'", "&#39;");
}

function localeName(code) {
 return code === "zh-CN" ? "简体中文" : "English";
}

export function renderLanguageCoverage() {
 const root = document.querySelector("#language-coverage");
 if (!root) return;
 const locale = currentLocale();
 const localeStats = coverage.locales?.[locale] || { translated:0, total:0, percent:0 };
 const overall = coverage.overall || { percent:0, displayPercent:0, covered:0, total:0, uncovered:0, uncoveredTemplate:0, uncoveredScript:0 };
 const localePercent = Number(localeStats.percent) ||0;
 const percent = Math.round((Number(overall.percent) ||0) * localePercent /100);
 const areaRows = (coverage.areas || []).map((row) => {
 const label = AREA_KEYS[row.id] ? t(AREA_KEYS[row.id]) : row.id;
 return `<li><span>${escapeHtml(label)}</span><strong>${Number(row.count) ||0}</strong></li>`;
 }).join("");
 const summary = t("settings.language.coverage.summary", {
 percent,
 covered: overall.covered,
 total: overall.total,
 });
 const dictionary = t("settings.language.coverage.dictionary", {
 locale: localeName(locale),
 translated: localeStats.translated,
 total: localeStats.total,
 percent: Math.round(localePercent),
 });
 const unfinished = t("settings.language.coverage.unfinishedSummary", {
 count: overall.uncovered,
 template: overall.uncoveredTemplate,
 script: overall.uncoveredScript,
 });
 root.innerHTML = `
 <div class="language-coverage-head">
 <div>
 <p class="eyebrow">${escapeHtml(t("settings.language.coverage.eyebrow"))}</p>
 <h4>${escapeHtml(t("settings.language.coverage.title"))}</h4>
 <p>${escapeHtml(summary)}</p>
 </div>
 <div class="language-coverage-score">
 <strong>${percent}%</strong>
 <span>${escapeHtml(t("settings.language.coverage.scoreHint"))}</span>
 </div>
 </div>
 <div class="language-coverage-meter" role="progressbar" aria-label="${escapeHtml(t("settings.language.coverage.ariaLabel"))}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}"><span style="width:${percent}%"></span></div>
 <p class="language-coverage-dictionary">${escapeHtml(dictionary)}</p>
 <div class="language-coverage-unfinished">
 <h5>${escapeHtml(t("settings.language.coverage.unfinishedTitle"))}</h5>
 <p>${escapeHtml(unfinished)}</p>
 <ul>${areaRows}</ul>
 </div>
 <p class="language-coverage-note">${escapeHtml(t("settings.language.coverage.note"))}</p>
 `;
}
