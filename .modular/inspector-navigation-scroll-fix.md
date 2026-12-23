# Inspector 动态导航与 Agents 滚动修复（2026-12-23）

插件桥的委托点击只改 active class，没有更新 Inspector 展开状态；内置页签控制器又只绑定初始化时已有的按钮。统一为 Inspector controller 的单次委托监听，支持后续新增页签、展开/再次点击收起、aria-pressed、持久化与加载器。插件桥只负责注册/渲染面板，删除其重复导航监听，不新增 API 或状态所有者。

Agents 页外层 inspector-business 的 overflow:auto 导致标题一起移动。仅在 Agents 激活时约束外层高度并隐藏外层滚动；标题、说明、执行图入口不收缩，卡片列表 flex:1 1 0 / min-height:0 / overflow:auto，滚动不传播到外层。

浏览器验证：初始化后插入模拟插件贡献的页签，确认收起状态点击可展开、再次点击收起并更新 aria；40 张卡片列表滚动后标题和执行图入口矩形不变、外层 scrollTop 为 0。原 MCP/插件设置保存及窄屏回归通过，无严重控制台错误。此检查模拟宿主页签贡献，不加载真实插件。前端架构与 i18n 检查通过，用户验收待完成。
