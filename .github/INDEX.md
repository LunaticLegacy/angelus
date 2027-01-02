# .github/ — Automation INDEX

仓库自动化工作流。

| File | Trigger and responsibility |
|---|---|
| `workflows/ci.yml` | Pull Request 与主分支推送的基础测试、检查和 Python 包验证。 |
| `workflows/desktop-release.yml` | `v0.5.0-preview` 标签触发的 Linux / Windows 预览版桌面包构建与 Draft Release 上传。 |

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L24) | `parseObject` | `value: unknown` | `unknown` | Perform the browser runtime operation: parse object. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L39) | `decision` | `permissionDecision: unknown, permissionDecisionReason: unknown, updatedInput: unknown` | `unknown` | Perform the browser runtime operation: decision. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L53) | `nativePreToolUseResult` | `result: unknown` | `unknown` | Perform the browser runtime operation: native pre tool use result. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L71) | `nativePostToolUseResult` | `result: unknown` | `unknown` | Perform the browser runtime operation: native post tool use result. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L81) | `normalizedAgentName` | `toolInput: unknown` | `unknown` | Perform the browser runtime operation: normalized agent name. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L94) | `normalizedToolName` | `value: unknown` | `unknown` | Perform the browser runtime operation: normalized tool name. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L102) | `targets` | `agentName: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: targets. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L106) | `targetsProductAgent` | `agentName: unknown, suffix: unknown` | `unknown` | Perform the browser runtime operation: targets product agent. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L113) | `transcriptEvents` | `input: unknown` | `unknown` | Perform the browser runtime operation: transcript events. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L139) | `assessmentPrompt` | `input: unknown` | `unknown` | Perform the browser runtime operation: assessment prompt. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L151) | `assessmentConfig` | `prompt: unknown` | `unknown` | Perform the browser runtime operation: assessment config. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L175) | `commandText` | `toolInput: unknown` | `unknown` | Perform the browser runtime operation: command text. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L184) | `assessmentCoverageArgument` | `command: unknown` | `unknown` | Perform the browser runtime operation: assessment coverage argument. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L199) | `assessmentCoverageSourceArgument` | `command: unknown` | `unknown` | Perform the browser runtime operation: assessment coverage source argument. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L213) | `serializedToolInput` | `toolInput: unknown` | `unknown` | Perform the browser runtime operation: serialized tool input. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L224) | `evaluateProductBoundary` | `toolName: unknown, toolInput: unknown` | `unknown` | Perform the browser runtime operation: evaluate product boundary. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L241) | `evaluateAssessmentTool` | `input: unknown, toolName: unknown, toolInput: unknown` | `unknown` | Perform the browser runtime operation: evaluate assessment tool. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L305) | `evaluateModernizeTool` | `payload: unknown, { scope: unknown` | `unknown` | Perform the browser runtime operation: evaluate modernize tool. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L383) | `evaluateCliGlobalTool` | `payload: unknown` | `unknown` | Perform the browser runtime operation: evaluate cli global tool. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L425) | `evaluateModernizePostTool` | `payload: unknown` | `unknown` | Perform the browser runtime operation: evaluate modernize post tool. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L431) | `evaluateCliGlobalPostTool` | `payload: unknown` | `unknown` | Perform the browser runtime operation: evaluate cli global post tool. |
| [modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs](modernize/.runtime/agent-hooks/guardModernizeDelegation.mjs#L435) | `run` | `None` | `unknown` | Perform the browser runtime operation: run. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| — | — | `None` | `object` | 本索引范围不直接声明类；沿 Route Map 进入下级索引。 |

<!-- END GENERATED SYMBOL MAP -->
