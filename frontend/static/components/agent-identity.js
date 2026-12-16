/** Explicit backend facts; origin, task participation and actors are independent. */
import { t } from "../i18n.js";
export function agentIdentity(agent, edges = []) {
  const role=agent.id==="coordinator"?"coordinator":agent.participation==="task"?"subagent":agent.participation==="workflow"?"workflow":"unclassified";
  const origin=agent.origin==="runtime"?"runtime":agent.origin==="blueprint"?"fixed":"unknown";
  return {role,origin,reportTo:agent.reply_to||null,createdBy:agent.created_by||null,
    dispatchedBy:agent.dispatched_by||null,taskId:agent.task_id||null,planTaskId:agent.plan_task_id||null,
    roleLabel:t(`agentIdentity.${role}`),originLabel:t(`agentIdentity.${origin}`)};
}
