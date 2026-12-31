/**
 * Task-plan inspector markup: one progress header plus the nested task cards.
 *
 * A plan is lifecycle evidence the Agent wrote, so nothing here is an editable
 * control: states arrive already derived (a parent mirrors its children) and
 * the panel only reads them. Counts, the bar and the nesting all come from that
 * same projection, so the header can never claim what the rows below deny.
 */
import { escapeHtml } from "./dom.js?v=dom-selectors-1";
import { t } from "../i18n.js";

/** Locale keys per API status, in the order the header lists what is left. */
const STATUS_KEYS = {
  completed: "plan.status.completed",
  in_progress: "plan.status.inProgress",
  blocked: "plan.status.blocked",
  not_started: "plan.status.notStarted",
};
const OUTSTANDING = ["in_progress", "blocked", "not_started"];
// `medium` is the default every task already carries, so a chip for it would
// restate nothing; only a priority the Agent actually chose is worth showing.
const DEFAULT_PRIORITY = "medium";
const PRIORITY_KEYS = { critical: "plan.priority.critical", high: "plan.priority.high", low: "plan.priority.low" };

/** Status the API sent, or the default when a record carries an unknown one. */
function statusOf(task) {
  const status = task?.status;
  return Object.hasOwn(STATUS_KEYS, status) ? status : "not_started";
}

/** Minutes without a trailing ".0", or "" when the task carries no estimate. */
function estimateText(minutes) {
  const value = Number(minutes);
  if (!Number.isFinite(value) || value <= 0) return "";
  return t("plan.estimate", { minutes: String(Math.round(value * 10) / 10) });
}

/**
 * Count a plan leaf by leaf, because only leaves carry a state of their own.
 *
 * Args:
 *   tasks: Root tasks of one Agent's plan, each with optional `subtasks`.
 *
 * Returns:
 *   `{total, leaves, counts, percent}` where `counts` is keyed by status and
 *   `percent` is the share of finished leaves. A parent's status is derived
 *   from its children, so counting it too would double the work it describes.
 */
export function taskPlanStats(tasks = []) {
  const counts = { completed: 0, in_progress: 0, blocked: 0, not_started: 0 };
  let total = 0;
  let leaves = 0;
  const walk = (items) => {
    (Array.isArray(items) ? items : []).forEach((task) => {
      total += 1;
      const children = Array.isArray(task?.subtasks) ? task.subtasks : [];
      if (children.length) {
        walk(children);
        return;
      }
      leaves += 1;
      counts[statusOf(task)] += 1;
    });
  };
  walk(tasks);
  return { total, leaves, counts, percent: leaves ? Math.round((counts.completed / leaves) * 100) : 0 };
}

/**
 * Render a plan's header: what it is for, how far it got, what is outstanding.
 *
 * Args:
 *   plan: API payload carrying `goal` and `summary`.
 *   tasks: Root tasks, counted for the bar and the tally.
 *
 * Returns:
 *   Escaped HTML for the children of the overview block the caller owns. The
 *   tally lists only states that still exist, so a finished plan reads as one
 *   finished line instead of a row of zeroes.
 */
export function renderTaskPlanOverview(plan, tasks = []) {
  const goal = String(plan?.goal || "").trim();
  const note = String(plan?.summary || "").trim();
  const stats = taskPlanStats(tasks);
  const parts = [];
  if (goal) parts.push(`<p class="plan-goal">${escapeHtml(goal)}</p>`);
  if (note && note !== goal) parts.push(`<p class="plan-note">${escapeHtml(note)}</p>`);
  if (!stats.leaves) return parts.join("");
  parts.push(
    `<div class="plan-progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${stats.percent}" aria-label="${escapeHtml(t("plan.progress"))}"><span style="width:${stats.percent}%"></span></div>`,
    `<p class="plan-progress-text">${escapeHtml(t("plan.progressText", { completed: String(stats.counts.completed), total: String(stats.leaves), percent: String(stats.percent) }))}</p>`
  );
  const outstanding = OUTSTANDING.filter((status) => stats.counts[status] > 0).map(
    (status) =>
      `<li data-status="${status}"><i aria-hidden="true"></i>${escapeHtml(t("plan.tally", { label: t(STATUS_KEYS[status]), count: String(stats.counts[status]) }))}</li>`
  );
  if (outstanding.length) parts.push(`<ul class="plan-tally">${outstanding.join("")}</ul>`);
  return parts.join("");
}

/**
 * Render one task and, recursively, the subtasks it owns.
 *
 * Args:
 *   task: API task with id, title, status, priority, description, subtasks and
 *     an optional `execution` assignment.
 *   depth: Nesting level, used for the indent class and the heading rank.
 *
 * Returns:
 *   Escaped HTML for a list item holding the card. Statuses stay labels: the
 *   Agent execution lifecycle owns every transition.
 */
export function renderTaskPlanItem(task, depth = 0) {
  const status = statusOf(task);
  const children = Array.isArray(task?.subtasks) ? task.subtasks : [];
  const label = t(STATUS_KEYS[status]);
  const chips = [];
  const priority = task?.priority;
  if (priority !== DEFAULT_PRIORITY && Object.hasOwn(PRIORITY_KEYS, priority)) {
    chips.push(`<li class="plan-chip" data-kind="priority" data-value="${escapeHtml(priority)}">${escapeHtml(t(PRIORITY_KEYS[priority]))}</li>`);
  }
  const estimate = estimateText(task?.estimated_minutes);
  if (estimate) chips.push(`<li class="plan-chip" data-kind="estimate">${escapeHtml(estimate)}</li>`);
  if (children.length) {
    const childStats = taskPlanStats(children);
    chips.push(`<li class="plan-chip" data-kind="subtasks">${escapeHtml(t("plan.subtasks", { done: String(childStats.counts.completed), total: String(childStats.leaves) }))}</li>`);
    chips.push(`<li class="plan-chip" data-kind="derived" title="${escapeHtml(t("plan.derivedHint"))}">${escapeHtml(t("plan.derived"))}</li>`);
  }
  const assignment = String(task?.execution?.active_assignment_id || "").trim();
  if (assignment) chips.push(`<li class="plan-chip" data-kind="assignment" title="${escapeHtml(t("plan.assignment"))}">${escapeHtml(assignment)}</li>`);
  const note = String(task?.description || "").trim();
  const heading = depth === 0 ? "h4" : "h5";
  const nested = children.length
    ? `<ol class="plan-task-children" role="list">${children.map((item) => renderTaskPlanItem(item, depth + 1)).join("")}</ol>`
    : "";
  return `<li class="plan-task" data-status="${status}" data-depth="${depth}"><article class="plan-task-card"><header class="plan-task-head"><span class="plan-task-marker" data-status="${status}" aria-hidden="true"></span><${heading} class="plan-task-title">${escapeHtml(task?.title || "")}</${heading}><span class="task-state ${status}" aria-label="${escapeHtml(t("plan.taskState", { state: label }))}">${escapeHtml(label)}</span></header>${chips.length ? `<ul class="plan-task-chips" role="list">${chips.join("")}</ul>` : ""}${note ? `<p class="plan-task-note">${escapeHtml(note)}</p>` : ""}${nested}</article></li>`;
}

/**
 * Render a whole plan: the nested list, or the card that says it is empty.
 *
 * Args:
 *   tasks: Root tasks of one Agent's plan.
 *
 * Returns:
 *   Escaped HTML for the list container's content.
 */
export function renderTaskPlan(tasks = []) {
  const roots = Array.isArray(tasks) ? tasks : [];
  if (!roots.length) return renderTaskPlanEmpty();
  return `<ol class="plan-task-list" role="list">${roots.map((task) => renderTaskPlanItem(task)).join("")}</ol>`;
}

/**
 * Render the empty state; the hint names what will appear once a plan exists.
 *
 * Args:
 *   hint: Varies the sentence, e.g. for a Session that is not chosen yet.
 *
 * Returns:
 *   Escaped HTML for one dashed placeholder card.
 */
export function renderTaskPlanEmpty(hint = "") {
  return `<div class="plan-empty"><strong>${escapeHtml(t("plan.empty"))}</strong><p>${escapeHtml(hint || t("plan.emptyHint"))}</p></div>`;
}
