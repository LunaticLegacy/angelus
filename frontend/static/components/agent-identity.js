/** Execution role and creation source are independent; dependencies imply neither. */
import { t } from "../i18n.js";
export function agentIdentity(agent, edges = []) {
  const id=agent.id;
  const reporters=[...new Set(edges.filter(edge=>edge.kind==="delegation"&&(edge.target??edge.target_id)===id).map(edge=>edge.source??edge.source_id).filter(Boolean))];
  const reportTo=agent.reply_to||agent.parent_id||agent.parent||(reporters.length===1?reporters[0]:null);
  const taskId=agent.task_id||null;
  const role=id==="coordinator"?"coordinator":taskId||reportTo?"subagent":"workflow";
  const origin=agent.origin==="runtime"||agent.dynamic===true?"runtime":agent.origin==="blueprint"||agent.role==="worker"||id==="coordinator"?"fixed":"unknown";
  return {role,origin,reportTo,taskId,planTaskId:agent.plan_task_id||null,
    roleLabel:t(`agentIdentity.${role}`),originLabel:t(`agentIdentity.${origin}`)};
}
