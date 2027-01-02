# deepseek-balance — DeepSeek 余额插件

从 `/run/media/luna/数据和游戏/Codes/Python/angelus/plugins/angelus-deepseek-balance-v0.1.0/`
复制引入，原目录保留。清单 ID 为 `deepseek-balance`，版本 `0.1.0`。
未复制运行数据和 Python 缓存，未自动注册、启用或导入旧密钥。

| 文件 | 职责 |
|---|---|
| [manifest.json](manifest.json) | 声明网络权限、前端资产、敏感配置面板及普通设置。 |
| [main.py](main.py) | 插件入口、本地密钥保存、官方余额接口、缓存与 UI Action。 |
| [plugin.js](plugin.js) / [plugin.css](plugin.css) | 余额浮窗、刷新、配置和拖拽；远程余额查询经宿主后端。 |
| [README.md](README.md) | 安装、使用、密钥存储说明及独立离线测试命令。 |
| [tests/test_balance.py](tests/test_balance.py) | 9 项离线 Mock 测试，不使用真实密钥或发送外部请求。 |

引入验证：9 项离线测试与 JavaScript 语法检查通过；真实宿主 PluginManager
使用临时状态完成发现、manifest 校验、注册、加载、测试密钥保存/清除、
未配置查询和卸载。尚未进行真实余额请求或浏览器端浮窗验收。

当前源码目录由开发插件发现机制扫描；在工作台设置的插件页中刷新发现，
将 DeepSeek Balance Monitor 加入工作台并启用，然后配置 API Key。

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [main.py](main.py#L41) | `NoRedirect.redirect_request` | `req: Any, fp: Any, code: Any, msg: Any, headers: Any, newurl: Any` | `Any` | Implement `NoRedirect.redirect_request`. |
| [main.py](main.py#L60) | `LocalKeyStore.load` | `None` | `str \| None` | Implement `LocalKeyStore.load`. |
| [main.py](main.py#L74) | `LocalKeyStore.save` | `value: str` | `None` | Implement `LocalKeyStore.save`. |
| [main.py](main.py#L96) | `LocalKeyStore.clear` | `None` | `None` | Implement `LocalKeyStore.clear`. |
| [main.py](main.py#L100) | `parse_balance` | `payload: object` | `dict[str, object]` | Implement `parse_balance`. |
| [main.py](main.py#L129) | `query_deepseek` | `key: str` | `dict[str, object]` | Implement `query_deepseek`. |
| [main.py](main.py#L188) | `BalanceService.configured` | `None` | `bool` | Implement `BalanceService.configured`. |
| [main.py](main.py#L191) | `BalanceService.save_key` | `key: str` | `None` | Implement `BalanceService.save_key`. |
| [main.py](main.py#L206) | `BalanceService.clear_key` | `None` | `None` | Implement `BalanceService.clear_key`. |
| [main.py](main.py#L217) | `BalanceService.balance` | `force: bool` | `dict[str, object]` | Implement `BalanceService.balance`. |
| [main.py](main.py#L293) | `DeepSeekBalancePlugin.setup` | `runtime: Any` | `None` | Implement `DeepSeekBalancePlugin.setup`. |
| [main.py](main.py#L297) | `DeepSeekBalancePlugin.teardown` | `None` | `None` | Implement `DeepSeekBalancePlugin.teardown`. |
| [main.py](main.py#L300) | `DeepSeekBalancePlugin._console` | `request: Any` | `PluginUiActionResult` | Implement `DeepSeekBalancePlugin._console`. |
| [main.py](main.py#L310) | `DeepSeekBalancePlugin._service` | `None` | `BalanceService` | Implement `DeepSeekBalancePlugin._service`. |
| [main.py](main.py#L315) | `DeepSeekBalancePlugin._save_key` | `request: Any` | `PluginUiActionResult` | Implement `DeepSeekBalancePlugin._save_key`. |
| [main.py](main.py#L325) | `DeepSeekBalancePlugin._clear_key` | `request: Any` | `PluginUiActionResult` | Implement `DeepSeekBalancePlugin._clear_key`. |
| [main.py](main.py#L332) | `DeepSeekBalancePlugin._check_balance` | `request: Any` | `PluginUiActionResult` | Implement `DeepSeekBalancePlugin._check_balance`. |
| [plugin.js](plugin.js#L23) | `node` | `tag: unknown, className: unknown, text: unknown` | `unknown` | Perform the browser runtime operation: node. |
| [plugin.js](plugin.js#L30) | `$` | `selector: unknown` | `unknown` | Perform the browser runtime operation: $. |
| [plugin.js](plugin.js#L31) | `loadUI` | `None` | `unknown` | Perform the browser runtime operation: load ui. |
| [plugin.js](plugin.js#L38) | `saveUI` | `patch: unknown` | `unknown` | Perform the browser runtime operation: save ui. |
| [plugin.js](plugin.js#L42) | `jsonRequest` | `url: unknown, options: unknown` | `Promise<unknown>` | Perform the browser runtime operation: json request. |
| [plugin.js](plugin.js#L52) | `action` | `panel: unknown, values: unknown` | `Promise<unknown>` | Perform the browser runtime operation: action. |
| [plugin.js](plugin.js#L58) | `normalizeSettings` | `data: unknown` | `unknown` | Perform the browser runtime operation: normalize settings. |
| [plugin.js](plugin.js#L60) | `num` | `k: unknown, min: unknown, max: unknown` | `unknown` | Perform the browser runtime operation: num. |
| [plugin.js](plugin.js#L71) | `loadSettings` | `None` | `Promise<unknown>` | Perform the browser runtime operation: load settings. |
| [plugin.js](plugin.js#L79) | `parseResult` | `response: unknown` | `unknown` | Perform the browser runtime operation: parse result. |
| [plugin.js](plugin.js#L87) | `money` | `amount: unknown, currency: unknown` | `unknown` | Perform the browser runtime operation: money. |
| [plugin.js](plugin.js#L94) | `safeTime` | `iso: unknown` | `unknown` | Perform the browser runtime operation: safe time. |
| [plugin.js](plugin.js#L99) | `status` | `text: unknown, type: unknown` | `unknown` | Perform the browser runtime operation: status. |
| [plugin.js](plugin.js#L103) | `alertText` | `text: unknown` | `unknown` | Perform the browser runtime operation: alert text. |
| [plugin.js](plugin.js#L109) | `renderBalance` | `None` | `unknown` | Perform the browser runtime operation: render balance. |
| [plugin.js](plugin.js#L165) | `renderError` | `message: unknown` | `unknown` | Perform the browser runtime operation: render error. |
| [plugin.js](plugin.js#L177) | `refresh` | `force: unknown` | `Promise<unknown>` | Perform the browser runtime operation: refresh. |
| [plugin.js](plugin.js#L195) | `schedule` | `None` | `unknown` | Perform the browser runtime operation: schedule. |
| [plugin.js](plugin.js#L199) | `saveKey` | `ev: unknown` | `Promise<unknown>` | Perform the browser runtime operation: save key. |
| [plugin.js](plugin.js#L222) | `clearKey` | `None` | `Promise<unknown>` | Perform the browser runtime operation: clear key. |
| [plugin.js](plugin.js#L236) | `onClick` | `ev: unknown` | `unknown` | Perform the browser runtime operation: on click. |
| [plugin.js](plugin.js#L252) | `setupDrag` | `None` | `unknown` | Perform the browser runtime operation: setup drag. |
| [plugin.js](plugin.js#L271) | `finish` | `None` | `unknown` | Perform the browser runtime operation: finish. |
| [plugin.js](plugin.js#L280) | `destroy` | `None` | `unknown` | Perform the browser runtime operation: destroy. |
| [plugin.js](plugin.js#L286) | `mount` | `None` | `unknown` | Perform the browser runtime operation: mount. |
| [tests/test_balance.py](tests/test_balance.py#L51) | `Request.value` | `key: Any, default: Any` | `Any` | Implement `Request.value`. |
| [tests/test_balance.py](tests/test_balance.py#L60) | `Runtime.register_ui_action` | `key: Any, callback: Any` | `Any` | Implement `Runtime.register_ui_action`. |
| [tests/test_balance.py](tests/test_balance.py#L77) | `BalanceTests.test_manifest_strict_shape` | `None` | `Any` | Implement `BalanceTests.test_manifest_strict_shape`. |
| [tests/test_balance.py](tests/test_balance.py#L93) | `BalanceTests.test_parse_response_keeps_precision_and_currency` | `None` | `Any` | Implement `BalanceTests.test_parse_response_keeps_precision_and_currency`. |
| [tests/test_balance.py](tests/test_balance.py#L102) | `BalanceTests.test_reject_malformed_payload` | `None` | `Any` | Implement `BalanceTests.test_reject_malformed_payload`. |
| [tests/test_balance.py](tests/test_balance.py#L112) | `BalanceTests.test_key_persisted_privately_and_restored` | `None` | `Any` | Implement `BalanceTests.test_key_persisted_privately_and_restored`. |
| [tests/test_balance.py](tests/test_balance.py#L124) | `BalanceTests.test_key_rejects_newlines_and_symlinks` | `None` | `Any` | Implement `BalanceTests.test_key_rejects_newlines_and_symlinks`. |
| [tests/test_balance.py](tests/test_balance.py#L139) | `BalanceTests.test_registered_actions_and_no_secret_echo` | `None` | `Any` | Implement `BalanceTests.test_registered_actions_and_no_secret_echo`. |
| [tests/test_balance.py](tests/test_balance.py#L162) | `BalanceTests.test_cache_and_force_refresh` | `None` | `Any` | Implement `BalanceTests.test_cache_and_force_refresh`. |
| [tests/test_balance.py](tests/test_balance.py#L175) | `BalanceTests.test_stale_data_on_network_failure` | `None` | `Any` | Implement `BalanceTests.test_stale_data_on_network_failure`. |
| [tests/test_balance.py](tests/test_balance.py#L187) | `BalanceTests.test_reset_cache_when_key_rotated` | `None` | `Any` | Implement `BalanceTests.test_reset_cache_when_key_rotated`. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [main.py](main.py#L34) | `BalanceError` | `None` | `RuntimeError` | A user-safe query/configuration error (never includes credentials). |
| [main.py](main.py#L38) | `NoRedirect` | `None` | `urllib.request.HTTPRedirectHandler` | Do not forward the bearer secret to a redirected origin. |
| [main.py](main.py#L45) | `LocalKeyStore` | `directory: Path` | `object` | Persist the configured key under the host-provided plugin state path. |
| [main.py](main.py#L165) | `BalanceService` | `root: Path` | `object` | Backend-only balance query with a small shared cache and stale fallback. |
| [main.py](main.py#L289) | `DeepSeekBalancePlugin` | `None` | `object` | Provide `DeepSeekBalancePlugin` behavior. |
| [tests/test_balance.py](tests/test_balance.py#L22) | `FakeActionResult` | `title: str, content: str, tone: str` | `object` | Provide `FakeActionResult` behavior. |
| [tests/test_balance.py](tests/test_balance.py#L47) | `Request` | `**values: Any` | `object` | Provide `Request` behavior. |
| [tests/test_balance.py](tests/test_balance.py#L55) | `Runtime` | `path: Any` | `object` | Provide `Runtime` behavior. |
| [tests/test_balance.py](tests/test_balance.py#L76) | `BalanceTests` | `None` | `unittest.TestCase` | Provide `BalanceTests` behavior. |

<!-- END GENERATED SYMBOL MAP -->
