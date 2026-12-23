"""Angelus v0.6.1 DeepSeek balance monitor (official balance API only).

The Angelus settings schema intentionally rejects credentials.  We use a
manifest-declared sensitive panel action to receive and persist the key in
plugin-private state rather than evading the host settings validation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import stat
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from angelus.modules.plugin_module import PluginUiActionResult


BALANCE_URL = "https://api.deepseek.com/user/balance"
MAX_BODY_BYTES = 64 * 1024
TIMEOUT_SECONDS = 10
CACHE_TTL_SECONDS = 25


class BalanceError(RuntimeError):
    """A user-safe query/configuration error (never includes credentials)."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward the bearer secret to a redirected origin."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalKeyStore:
    """Persist the configured key under the host-provided plugin state path.

    The fallback is a chmod 0600 *plaintext* file. This is not at-rest
    encryption or a system keyring. Only the owning OS user should be able to
    read it on a POSIX filesystem; Windows ACLs are not configured here.
    """

    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name == "posix":
            self.directory.chmod(0o700)
        self.path = self.directory / "deepseek-api-key"

    def load(self) -> str | None:
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode):
            raise BalanceError("密钥存储不是常规文件；拒绝读取。")
        if info.st_size > 2048:
            raise BalanceError("密钥存储文件大小异常。")
        if os.name == "posix" and stat.S_IMODE(info.st_mode) != 0o600:
            self.path.chmod(0o600)
        value = self.path.read_text(encoding="utf-8").strip()
        return value or None

    def save(self, value: str) -> None:
        # Never log this value. Exclusive create and atomic replace prevent
        # interrupted writes from leaving a partial secret file.
        candidate = value.strip()
        if not (8 <= len(candidate) <= 512) or any(ord(c) < 33 or ord(c) > 126 for c in candidate):
            raise BalanceError("API Key 格式无效，应为 8–512 个可打印 ASCII 字符且不能包含空白。")
        tmp = self.directory / f".deepseek-api-key-{os.getpid()}-{threading.get_ident()}"
        try:
            fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(candidate + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
            if os.name == "posix":
                self.path.chmod(0o600)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


def parse_balance(payload: object) -> dict[str, object]:
    if not isinstance(payload, dict) or type(payload.get("is_available")) is not bool:
        raise BalanceError("DeepSeek 响应缺少有效的 is_available 字段。")
    infos = payload.get("balance_infos")
    if not isinstance(infos, list):
        raise BalanceError("DeepSeek 响应缺少 balance_infos。")
    rows: list[dict[str, str]] = []
    for entry in infos:
        if not isinstance(entry, dict):
            raise BalanceError("余额记录格式无效。")
        currency = entry.get("currency")
        if currency not in ("CNY", "USD"):
            raise BalanceError("收到未知币种，拒绝猜测汇率或余额。")
        row = {"currency": currency}
        for key in ("total_balance", "granted_balance", "topped_up_balance"):
            raw = entry.get(key)
            if not isinstance(raw, str):
                raise BalanceError(f"余额记录缺少 {key}。")
            try:
                number = Decimal(raw)
            except InvalidOperation as exc:
                raise BalanceError(f"{key} 不是有效金额。") from exc
            if not number.is_finite() or number < 0:
                raise BalanceError(f"{key} 不是有效的非负金额。")
            row[key] = format(number, "f")
        rows.append(row)
    return {"is_available": payload["is_available"], "balance_infos": rows}


def query_deepseek(key: str) -> dict[str, object]:
    request = urllib.request.Request(
        BALANCE_URL,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": "Angelus-DeepSeek-Balance/0.1.0",
        },
        method="GET",
    )
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            if response.status != 200:
                raise BalanceError(f"余额接口返回 HTTP {response.status}。")
            body = response.read(MAX_BODY_BYTES + 1)
    except urllib.error.HTTPError as exc:
        # Never include the error body or HTTP headers (might echo secrets).
        if exc.code in (401, 403):
            raise BalanceError("DeepSeek 拒绝鉴权：请检查 API Key。") from None
        if exc.code == 429:
            raise BalanceError("DeepSeek 查询限流，请稍后重试。") from None
        if exc.code in (301, 302, 303, 307, 308):
            raise BalanceError("DeepSeek 接口发生重定向；为防止凭据泄漏，已拒绝跟随。") from None
        raise BalanceError(f"DeepSeek 接口 HTTP {exc.code}，请稍后重试。") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BalanceError("无法连接 DeepSeek 余额接口，请检查网络或代理。") from None
    if len(body) > MAX_BODY_BYTES:
        raise BalanceError("DeepSeek 余额响应超出安全大小限制。")
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BalanceError("DeepSeek 返回的不是有效 JSON。") from None
    return parse_balance(payload)


class BalanceService:
    """Backend-only balance query with a small shared cache and stale fallback."""

    def __init__(self, root: Path):
        self.store = LocalKeyStore(root)
        self._key = self.store.load()
        self._lock = threading.RLock()
        self._last_data: dict[str, object] | None = None
        self._last_at = 0.0
        self._last_utc: str | None = None

    def configured(self) -> bool:
        return bool(self._key)

    def save_key(self, key: str) -> None:
        with self._lock:
            self.store.save(key)
            self._key = key.strip()
            self._last_data = None
            self._last_at = 0
            self._last_utc = None

    def clear_key(self) -> None:
        with self._lock:
            self.store.clear()
            self._key = None
            self._last_data = None
            self._last_at = 0
            self._last_utc = None

    def balance(self, *, force: bool = False) -> dict[str, object]:
        with self._lock:
            if not self._key:
                return {"ok": False, "configured": False, "error": "尚未配置 DeepSeek API Key。"}
            now = time.monotonic()
            if not force and self._last_data is not None and now - self._last_at < CACHE_TTL_SECONDS:
                return {
                    "ok": True, "configured": True, "cached": True,
                    "timestamp": self._last_utc, "data": self._last_data,
                }
            try:
                current = query_deepseek(self._key)
            except BalanceError as exc:
                if self._last_data is not None:
                    return {
                        "ok": False, "configured": True, "stale": True,
                        "timestamp": self._last_utc, "data": self._last_data,
                        "error": str(exc),
                    }
                return {"ok": False, "configured": True, "error": str(exc)}
            self._last_data = current
            self._last_at = time.monotonic()
            self._last_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
            return {
                "ok": True, "configured": True, "cached": False,
                "timestamp": self._last_utc, "data": current,
            }


class DeepSeekBalancePlugin:
    def __init__(self) -> None:
        self.service: BalanceService | None = None

    def setup(self, runtime: Any) -> None:
        self.service = BalanceService(Path(runtime.state_path))
        runtime.register_ui_action("console", self._console)

    def teardown(self) -> None:
        self.service = None

    def _console(self, request: Any) -> PluginUiActionResult:
        operation = request.value("operation", "查询余额")
        if operation in {"查询余额", "check-balance"}:
            return self._check_balance(request)
        if operation in {"保存密钥", "save-key"}:
            return self._save_key(request)
        if operation in {"清除密钥", "clear-key"}:
            return self._clear_key(request)
        return PluginUiActionResult("操作失败", f"不支持的操作：{operation}", "error")

    def _service(self) -> BalanceService:
        if self.service is None:
            raise RuntimeError("插件尚未初始化。")
        return self.service

    def _save_key(self, request: Any) -> PluginUiActionResult:
        value = request.value("api_key", "")
        if not isinstance(value, str):
            return PluginUiActionResult("配置失败", "API Key 格式无效。", "error")
        try:
            self._service().save_key(value)
        except (BalanceError, OSError):
            return PluginUiActionResult("配置失败", "无法保存 API Key：请检查格式及插件私有目录权限。", "error")
        return PluginUiActionResult("密钥已保存", "API Key 已保存到插件私有目录。可立即查询余额。", "success")

    def _clear_key(self, request: Any) -> PluginUiActionResult:
        try:
            self._service().clear_key()
        except OSError:
            return PluginUiActionResult("清除失败", "无法删除本地密钥文件，请检查目录权限。", "error")
        return PluginUiActionResult("已清除", "本地 API Key 已删除；DeepSeek 平台的密钥未被撤销。", "success")

    def _check_balance(self, request: Any) -> PluginUiActionResult:
        result = self._service().balance(force=request.value("force", False) is True)
        return PluginUiActionResult(
            "DeepSeek 余额" if result.get("ok") else "余额查询状态",
            json.dumps(result, ensure_ascii=False, separators=(",", ":")),
            "success" if result.get("ok") else "error",
        )


angelus_plugin = DeepSeekBalancePlugin()
