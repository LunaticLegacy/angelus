# DeepSeek Balance Monitor for Angelus v0.6.1

本仓库引入位置为 `plugins/deepseek-balance/`，源目录的 `0.1.0` 源码保留不动。
在当前 Angelus 开发工作台的插件设置中刷新发现，找到 **DeepSeek Balance Monitor**，
加入工作台并启用后配置 API Key。源码复制不包含原插件运行数据或已保存密钥。

DeepSeek 官方 API 余额监控：浮窗显示 CNY/USD 可用余额、赠金、充值余额、低余额提醒。API Key **可以在 Angelus 插件界面直接填写、保存、更换和清除**，无需环境变量。

## 安装

**本插件针对 GitHub `LunaticLegacy/angelus` 的 `v0.6.1` 标签设计。**

1. 解压后将整个 `angelus-deepseek-balance-v0.1.0` 文件夹重命名为 `deepseek-balance`，复制到：
   - **源码开发模式**：`<angelus 项目根目录>/plugins/deepseek-balance/`（从项目根目录启动的工作台）；或
   - **持久插件目录**：`<Angelus state root>/plugins/package/deepseek-balance/`。默认 state root 为当前工作目录下 `.angelus-state/`，可通过 `ANGELUS_STATE_DIR` 修改；若设置 `ANGELUS_PLUGIN_DIR`，则使用 `$ANGELUS_PLUGIN_DIR/package/deepseek-balance/`。
2. 在 Angelus 工作台的插件管理中执行 **Rescan / 重新扫描**。
3. 选择 `DeepSeek Balance Monitor`，**加入工作台 / Register**，然后 **Load / 加载**；第一次加载需要明确批准插件访问 `api.deepseek.com` 的网络权限。
4. 浮窗点击 **⚙**，填写 DeepSeek API Key，点击 **保存密钥**。插件会立即查询。也可以在宿主自动生成的「DeepSeek 余额控制台」面板中选择“保存密钥”操作完成配置。

**注意：v0.6.1 实际源码的 `angelus/cli.py` 尚未提供 `angelus plugin install` CLI。** 不要使用旧版开发指南中的此命令。当前版本按插件目录 + 工作台注册/加载操作。

## 功能

- 通过 HTTPS `GET https://api.deepseek.com/user/balance` 获取余额；请求在 Angelus 后端运行。
- 支持 DeepSeek 官方返回的 `CNY` 和 `USD` 两种币种，单独展示、不做错误汇率折算。
- 同币种展示 `total_balance`、`granted_balance`、`topped_up_balance`；金额采用 `Decimal` 解析，避免后端浮点计算误差。
- 默认每 60 秒自动刷新；短期查询缓存 25 秒；点击刷新按钮可绕过缓存。
- 低余额阈值、刷新间隔、赠金显示由 Angelus 的**普通插件设置页**管理。
- 数据请求失败时，如果有先前成功读数，会标为**历史数据/已过期**；永远不把请求失败解释成 `0.00`。
- 浮窗可拖动、收起，界面位置存入浏览器 `localStorage`（**不含密钥**）。
- 不注册 Agent 工具，也不消耗模型上下文；使用 `PluginRuntime.register_ui_action` 受控面板动作。
- 右侧栏只注册 1 个「DeepSeek 余额控制台」面板，通过“操作”下拉框切换查询余额、保存密钥、清除密钥；敏感输入框按 `visible_if` 只在保存密钥时显示。

## API Key 的持久化与安全限制（重要）

Angelus v0.6.1 在 `manifest.settings_schema` 中**明确拒绝所有含 `api_key` / `token` / `password` / `secret` / `credential` 等敏感名称的字段**。本插件尊重这一限制，采用官方支持的 **`frontend.panels` 敏感 password 输入 + `register_ui_action`** 配置方式。

保存后密钥位于：

```text
<plugin home>/data/deepseek-balance/deepseek-api-key
```

- 文件通过原子替换写入，在 POSIX/Linux 上要求目录权限 `0700`，文件权限 `0600`；无需环境变量；重启后可恢复。
- **这是一份本地明文密钥文件，不具备静态加密能力。** 文件系统的加密/磁盘加密、进程访问控制、OS 用户隔离决定其保密性。如果其他进程已经能以相同 OS 用户权限运行，它们也可能读取此文件；Windows 的 `chmod` 不提供等效 ACL 保护。
- 前端只把用户输入的密钥一次性提交给同源的 Angelus API；不会写入普通设置、浏览器本地存储、前端日志或发送给模型。
- 该插件自身只向 DeepSeek 固定地址发送密钥；拒绝 HTTP 重定向，避免将 Bearer Header 带到不受信任的域名。
- 「清除密钥」仅删除本地文件；**不会撤销 DeepSeek 网站上已签发的 Key**。撤销请前往 DeepSeek 平台。
- 宿主 Python 插件代码在 Angelus 进程内运行；manifest 的网络权限声明并非 OS 级 Python 沙箱。请仅加载可信插件。

如果你需要 **系统密钥环 / 真正加密存储**，应在 Angelus 插件 API 中提供专用的 Secrets Vault；不要为了让 `api_key` 看起来像普通设置而绕过宿主的敏感字段校验。

## 配置参数

| 普通插件设置 | 默认值 | 作用 |
|---|---:|---|
| `refresh_seconds` | 60 | 自动刷新秒数，30–3600 |
| `low_cny` | 10 | 人民币低余额阈值 |
| `low_usd` | 2 | 美元低余额阈值 |
| `show_breakdown` | true | 显示赠金和充值余额 |

> 如用户修改了宿主的插件设置，浏览器浮窗约每 30 秒重新读取一次设置；不要求更新密钥。

## 文件结构

```text
deepseek-balance/
├── manifest.json
├── main.py       # 受控 UI Action、HTTPS 查询、本地 KeyStore
├── plugin.js     # 前端浮窗与设置交互，无 Key 本地存储
├── plugin.css    # 深色悬浮仪表板
├── README.md
└── tests/
    └── test_balance.py
```

## 测试

```bash
python -m unittest discover -s tests -v
node --check plugin.js
python -m py_compile main.py
```

测试均为离线 Mock，不访问 DeepSeek 或真实 Key。实际 DeepSeek API 鉴权与 v0.6.1 浏览器端交互，还需要在你的本地工作台进行一次手动集成测试。

参考：
- DeepSeek 官方余额 API：https://api-docs.deepseek.com/zh-cn/api/get-user-balance/
- Angelus v0.6.1 插件模块：https://github.com/LunaticLegacy/angelus/tree/v0.6.1/angelus/modules/plugin_module
- Angelus 插件声明式面板：https://github.com/LunaticLegacy/angelus/blob/v0.6.1/docs/plugin-panel-manifest.md
