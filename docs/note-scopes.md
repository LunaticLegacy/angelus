# 笔记作用域与索引

Agent 笔记私有于 Session + Agent 身份；Session 笔记由同会话 Agent 共享；
Global 笔记由当前 Angelus 状态目录中的会话共享。工作目录不再隐含笔记项目。

存储：Session 原 notes.sqlite3 不动；Agent 使用 sessions/<session>/agents/<agent>/
notes.sqlite3；Global 使用 global/notes.sqlite3。原 projects 数据保留，不自动迁移、
删除或合并。新代码拒绝 project 作用域。

在笔记页选择 Agent/Session/Global。私有页需选择具体 Agent；“全部”不是笔记所有者。
模型工具固定绑定调用者身份，不能用工具参数读取另一个 Agent 的私有笔记。
UI 管理接口可显式选择本会话中的已知 Agent，跨会话和未知名称拒绝。

设置 → Agent 执行 → 笔记上下文：选择全局默认或具体 Agent。
默认 Agent、Session 索引开启，Global 索引关闭。每 Agent 可跟随默认、开启或关闭。
新 Subagent 不继承派发者的覆盖值。配置保存在 global/notes-index.json 与
sessions/<session>/agents/<agent>/notes-index.json，按请求实时读取。

索引仅列出 ID、scope、标题和标签，不含正文。关闭索引不撤销工具访问。
编辑已保存笔记时可固定给选中 Agent；固定正文独立于索引开关。
停用/删除笔记后的引用不会注入正文，也不复制正文到 pin 表。
请求预览使用相同上下文源，可核对实际注入内容。

API：原 notes CRUD 添加可选 agent 查询参数，agent 私有 scope 必须提供；
GET/PATCH /api/sessions/<session>/note-index?agent=<agent> 管理覆盖；
PATCH 同端点 ?global_default=true 管理全局默认，字段 agent/session/global 为布尔，
覆盖值 null 表示继承。POST notes/<scope>/<id>/pin?agent=<agent>&pinned=true/false。

验证全部使用临时数据与假模型；真实会话及原厂 API 未动。
