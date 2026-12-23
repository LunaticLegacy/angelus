# MCP / 插件设置页小重做（2026-12-23）

用户确认执行：窄列表 + 宽详情，减少重复边框；MCP 拆分连接配置和会话授权，插件拆分设置与信息/权限；窄屏列表/详情切换。

## 边界与契约

- 现有 plugin-mcp-settings-controller 继续拥有设置页展示状态、资源选择和表单，不增加后端接口或新的状态所有者。保留插件注册、权限确认、加载/停止、主题、设置保存、MCP 测试、OAuth 和删除。
- MCP 连接表单只保存全局服务器，授权表单只保存打开设置页时捕获的 Session bindings。MCP controller 的 load 可在没有 Session 时读取全局服务器；saveBindings 可显式传入捕获的 Session ID，不能在 await 后重新读取活动 pane。
- 异步读取使用 ticket，旧返回不覆盖新选择；子标签只切换可见性，不重建输入。没有已保存服务器或没有目标 Session 时，授权页解释原因并禁用保存。
- 现有 tools=[] 表示不限工具，不得把用户取消所有工具误保存为全部授权；有角色且已发现工具时要求至少选择一个工具，停用通过清除角色实现。
- 窄屏通过列表/详情视图和返回按钮导航。桌面保留两栏，列表与详情各自滚动。反馈靠近具体操作；新文案接入中英文词典，不添加翻译回退。

依赖保持 settings shell → plugin/MCP settings → 各 controller → runtime API；没有反向或新跨层依赖，契约验证 PASS。

## 实施与验收

范围：template、app.css、plugin-mcp/MCP controller、语言表、缓存链、INDEX 与浏览器检查。保护当前暂存和未暂存的其他更新，不重置工作树，不加载真实插件、不启动真实 MCP 或收费模型。临时浏览器验收包含搜索、子页切换保留输入、连接配置/授权独立保存、会话目标捕获、插件设置/生命周期、空态/失败及窄屏返回；跑架构和语言 key 检查。

## 验证记录

`check_integrations_settings_browser.py` 使用临时 Core 与模拟接口：验证 MCP 配置保存不写 bindings、授权写入捕获的 Alpha 会话（活动 pane 已切换 Beta）、搜索、切换子页保留输入、插件设置保存、窄屏列表/详情返回。浏览器无严重错误；截图在 `/tmp/angelus-integrations-desktop.png` 与 `/tmp/angelus-integrations-narrow.png`。没有测试真实 MCP/OAuth 服务器或加载真实插件。

前端架构、语言 key 一致性、i18n 覆盖率生成报告和 diff 空白检查通过。用户验收待完成。

滚动修复：移除覆盖正文滚动的 `overflow:visible`，表单字段区使用独立有界滚动，保存栏留在外部。21 字段临时插件验证正文可滚动且保存栏仍处于对话框内，原保存与窄屏回归通过。
