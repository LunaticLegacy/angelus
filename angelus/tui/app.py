"""Textual application for the Angelus terminal workbench.

:class:`AngelusTui` owns the backend client, the observable
:class:`~angelus.tui.state.store.AppStore` and the background tasks:

* one SSE consumer per active session (``client.stream_combined``),
* one status poll loop for the active session,
* one clock tick that advances the top-bar timer.

Widgets never touch the client; they read the store and call back into the
app methods exposed here (``switch_session``, ``send_message``, ``steer``,
``stop_run``, ``execute_command``, ...).
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any, Callable

from textual.app import App

from .commands import CommandError
from .commands import execute_command as _execute_command_line
from .contract import BackendClient, RunStatus, SessionBrief, StreamFrame
from .mode import ModeController
from .screens.workbench import WorkbenchScreen
from .state.store import AppStore
from .widgets.approval import ApprovalOverlay
from .widgets.confirm import ConfirmScreen, ItemDetailScreen
from .widgets.help import HelpScreen
from .widgets.new_session import NewSessionScreen

log = logging.getLogger(__name__)

#: Seconds to wait before reconnecting a dropped SSE stream.
RECONNECT_DELAY = 1.0


class AngelusTui(App[None]):
    """Daily main workbench for Angelus (Textual)."""

    CSS_PATH = "app.tcss"
    TITLE = "Angelus"
    ENABLE_COMMAND_PALETTE = False

    def __init__(
        self,
        client: BackendClient,
        *,
        session_id: str | None = None,
        refresh_interval: float = 1.5,
        status_interval: float = 1.5,
        startup_hint: str = "",
        startup_timeout: float = 0.0,
        host_error: Callable[[], str | None] | None = None,
    ) -> None:
        super().__init__()
        self.client = client
        self.store = AppStore()
        self.mode = ModeController()
        self.refresh_interval = float(refresh_interval)
        self.status_interval = float(status_interval)
        self.startup_hint = str(startup_hint or "")
        self.startup_timeout = max(0.0, float(startup_timeout or 0.0))
        self._host_error = host_error
        self._initial_session_id = session_id
        self._stream_task: asyncio.Task | None = None
        self._stream_session_id: str | None = None
        self._status_task: asyncio.Task | None = None
        self._clock_task: asyncio.Task | None = None
        self._bootstrap_task: asyncio.Task | None = None
        self._hydrate_task: asyncio.Task | None = None
        self._session_generation = 0
        self._background: set[asyncio.Task] = set()
        self._quit_armed = False
        self._store_unsub = None
        self._approval_prompted: set[str] = set()
        self.last_startup_error: str | None = None

    # ------------------------------------------------------------------ screen
    def get_default_screen(self) -> WorkbenchScreen:
        """The workbench is the base screen; modals are pushed on top."""
        return WorkbenchScreen()

    # ------------------------------------------------------------------ lifecycle
    async def on_mount(self) -> None:
        self._store_unsub = self.store.subscribe(self._on_store_change)
        self._ensure_poll_tasks()
        if self.startup_hint:
            # Paint the workbench immediately with an explicit boot hint;
            # the actual bootstrap handshake runs as a background task.
            self.store.set_connection("starting")
            self.store.set_startup_hint(self.startup_hint)
        self._bootstrap_task = self.spawn(self._bootstrap())

    async def on_unmount(self) -> None:
        if self._store_unsub is not None:
            self._store_unsub()
            self._store_unsub = None
        tasks: list[asyncio.Task] = []
        for task in (
            self._stream_task,
            self._status_task,
            self._clock_task,
            self._hydrate_task,
        ):
            if task is not None:
                tasks.append(task)
        tasks.extend(self._background)
        self._stream_task = None
        self._status_task = None
        self._clock_task = None
        self._hydrate_task = None
        self._background.clear()
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        try:
            await self.client.aclose()
        except Exception:  # pragma: no cover - shutdown must never raise
            log.debug("client.aclose() failed during shutdown", exc_info=True)

    def _host_failure(self) -> str | None:
        """Return a fatal embedded-host error reported by the CLI, if any."""
        if not callable(self._host_error):
            return None
        try:
            value = self._host_error()
        except Exception:  # pragma: no cover - defensive
            return None
        if not value:
            return None
        return str(value)

    @property
    def _is_host_bootstrap(self) -> bool:
        return bool(self.startup_hint or self.startup_timeout > 0 or callable(self._host_error))

    def _startup_failed(self, message: str) -> None:
        self.last_startup_error = message
        self.store.set_startup_hint("")
        self.store.set_connection("offline")
        suffix = " — :retry / :q" if self._is_host_bootstrap else ""
        self.store.toast(f"{message}{suffix}", "error")

    async def _list_sessions_with_deadline(self, deadline: float | None) -> list[SessionBrief]:
        if deadline is None:
            return await self.client.list_sessions()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise asyncio.TimeoutError()
        return await asyncio.wait_for(self.client.list_sessions(), timeout=remaining)

    async def _bootstrap(self) -> None:
        """Load sessions and hydrate the first session in a background task.

        When an embedded host is starting, connection failures are retried
        until ``startup_timeout`` expires while the workbench stays visible and
        interactive.  A fatal error from the host thread fails immediately.
        """
        deadline = (
            time.monotonic() + self.startup_timeout
            if self._is_host_bootstrap
            else None
        )
        retry_delay = 0.1
        while True:
            host_failure = self._host_failure()
            if host_failure:
                self._startup_failed(f"host failed to start: {host_failure}")
                return
            try:
                sessions = await self._list_sessions_with_deadline(deadline)
                break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                host_failure = self._host_failure()
                if host_failure:
                    self._startup_failed(f"host failed to start: {host_failure}")
                    return
                now = time.monotonic()
                if deadline is None or now >= deadline:
                    if deadline is not None:
                        detail = str(exc).strip()
                        message = f"host startup timed out after {self.startup_timeout:g}s"
                        if detail:
                            message += f": {detail}"
                        self._startup_failed(message)
                    else:
                        self.store.set_startup_hint("")
                        self.store.set_connection("offline")
                        self.store.toast(f"failed to load sessions: {exc}", "error")
                    return
                # Keep the boot hint visible while the embedded host binds.
                self.store.set_connection("starting")
                if self.startup_hint:
                    self.store.set_startup_hint(self.startup_hint)
                sleep_for = min(retry_delay, max(0.0, deadline - now))
                if sleep_for > 0:
                    await asyncio.sleep(sleep_for)
                retry_delay = min(1.0, retry_delay * 1.5)
        self.last_startup_error = None
        self.store.set_sessions(sessions)
        self.store.set_startup_hint("")
        self.store.set_connection("live")
        target: str | None = None
        initial = self._initial_session_id
        self._initial_session_id = None
        if initial and any(session.id == initial for session in sessions):
            target = initial
        if target is None and sessions:
            target = sessions[0].id
        if target is not None:
            await self.switch_session(target)
        else:
            self.store.set_active_session(None)

    def retry_startup(self) -> None:
        """Retry bootstrap after a host startup timeout (``:retry``)."""
        task = self._bootstrap_task
        if task is not None and not task.done():
            return
        self.last_startup_error = None
        self.store.set_connection(
            "starting" if self._is_host_bootstrap else "connecting"
        )
        if self.startup_hint:
            self.store.set_startup_hint(self.startup_hint)
        self._bootstrap_task = self.spawn(self._bootstrap())

    # ------------------------------------------------------------------ modal mode
    def _sync_mode(self) -> str:
        value = str(self.mode.mode)
        self.store.set_mode(value)
        return value

    def enter_normal(self) -> None:
        self.mode.enter_normal()
        self._sync_mode()

    def enter_insert(self) -> None:
        self.mode.enter_insert()
        self._sync_mode()

    def enter_visual(self) -> None:
        self.mode.enter_visual()
        self._sync_mode()

    def enter_command(self) -> None:
        self.mode.enter_command()
        self._sync_mode()

    def enter_search(self) -> None:
        self.mode.enter_search()
        self._sync_mode()

    def enter_overlay(self) -> None:
        self.mode.enter_overlay()
        self._sync_mode()

    # ------------------------------------------------------------------ store reactions
    def _on_store_change(self) -> None:
        """Schedule an approval prompt when new approvals arrive."""
        approvals = self.store.state.approvals
        if not approvals:
            return
        if not any(
            (approval_id := str(approval.get("id") or ""))
            and approval_id not in self._approval_prompted
            for approval in approvals
        ):
            return
        try:
            self.call_after_refresh(self._maybe_open_approval)
        except Exception:  # pragma: no cover - app shutting down / no loop
            pass

    # ------------------------------------------------------------------ tasks
    def spawn(self, coro: Any) -> asyncio.Task | None:
        """Schedule a background coroutine tied to the app lifetime."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # pragma: no cover - no loop available
            close = getattr(coro, "close", None)
            if callable(close):
                close()
            return None
        task = loop.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background_done)
        return task

    def _background_done(self, task: asyncio.Task) -> None:
        self._background.discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:  # pragma: no cover - defensive logging
            log.warning("background task failed: %s", exc)

    def _ensure_poll_tasks(self) -> None:
        if self._status_task is None or self._status_task.done():
            self._status_task = asyncio.create_task(self._poll_status(), name="angelus-status")
        if self._clock_task is None or self._clock_task.done():
            self._clock_task = asyncio.create_task(self._tick_clock(), name="angelus-clock")

    def _stream_running(self, session_id: str | None = None) -> bool:
        task = self._stream_task
        if task is None or task.done():
            return False
        if session_id is not None and self._stream_session_id != session_id:
            return False
        return True

    def _start_stream(self, session_id: str) -> None:
        existing = self._stream_task
        if existing is not None and not existing.done():
            existing.cancel()
        self._stream_session_id = session_id
        self._stream_task = asyncio.create_task(
            self._consume_stream(session_id), name=f"angelus-stream-{session_id}"
        )

    async def _cancel_stream(self) -> None:
        task = self._stream_task
        self._stream_task = None
        self._stream_session_id = None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:  # pragma: no cover - task already failed
                log.debug("stream task ended with an error", exc_info=True)

    def _mark_stream_closed(self, session_id: str) -> None:
        # The store exposes mark_stream_open() but no close hook; a synthetic
        # closed control frame goes through the public apply_frame() path.
        self.store.apply_frame(session_id, StreamFrame(channel="control", event={"closed": True}))

    # ------------------------------------------------------------------ SSE consumer
    async def _consume_stream(self, session_id: str) -> None:
        """Consume ``events/combined`` for one session until it closes."""
        while True:
            buffer = self.store.buffer(session_id)
            event_cursor, ephemeral_cursor = self.store.resume_cursors(session_id)
            graph_cursor = buffer.graph_cursor if buffer is not None else 0
            run_before = buffer.run if buffer is not None else None
            previously_active = bool(run_before is not None and run_before.is_active)
            self.store.mark_stream_open(session_id)
            if self.store.state.connection in {"connecting", "offline"}:
                self.store.set_connection("live")
            failed = False
            try:
                async for frame in self.client.stream_combined(
                    session_id,
                    graph_cursor=graph_cursor,
                    event_cursor=event_cursor,
                    ephemeral_cursor=ephemeral_cursor,
                ):
                    result = self.store.apply_frame(session_id, frame)
                    if result.closed:
                        break
            except asyncio.CancelledError:
                raise
            except Exception:
                failed = True
            if not failed:
                await self._after_stream_closed(session_id)
                return
            # Transport failure: show reconnecting, back off, then poll status.
            self.store.set_connection("reconnecting")
            await asyncio.sleep(RECONNECT_DELAY)
            if session_id != self.store.state.active_session_id:
                return
            try:
                status = await self.client.get_run_status(session_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                continue  # still unreachable: retry the whole cycle
            if session_id != self.store.state.active_session_id:
                return
            self.store.set_run(status)
            self.store.update_session_status(session_id, status.status)
            self.store.set_connection("live")
            if status.is_active or previously_active:
                continue  # resume from the store cursors
            self._mark_stream_closed(session_id)
            return

    async def _after_stream_closed(self, session_id: str) -> None:
        """Refresh status and durable history after a clean stream close."""
        try:
            status = await self.client.get_run_status(session_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            self.store.set_connection("offline")
            return
        if session_id != self.store.state.active_session_id:
            return
        self.store.set_run(status)
        self.store.update_session_status(session_id, status.status)
        self.store.set_connection("live")
        if session_id == self.store.state.active_session_id:
            await self.refresh_messages()
        if status.is_active and not self._stream_running(session_id):
            self._start_stream(session_id)

    # ------------------------------------------------------------------ status / clock
    async def _poll_status(self) -> None:
        while True:
            await asyncio.sleep(self.status_interval)
            session_id = self.store.state.active_session_id
            generation = self._session_generation
            if not session_id:
                continue
            previous = self.store.state.run
            previous_execution = (
                previous.execution_id or previous.run_id if previous is not None else None
            )
            try:
                status = await self.client.get_run_status(session_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                if generation == self._session_generation:
                    self.store.set_connection("offline")
                continue
            if (
                session_id != self.store.state.active_session_id
                or generation != self._session_generation
            ):
                continue
            execution = status.execution_id or status.run_id
            self.store.set_run(status)
            self.store.update_session_status(session_id, status.status)
            self.store.set_connection("live")
            if previous is not None and previous.is_active and not status.is_active:
                # Never let a slow history reload stall the status loop.
                self.spawn(self.refresh_messages())
            changed_execution = bool(execution and execution != previous_execution)
            if status.is_active and (
                changed_execution
                or previous is None
                or not previous.is_active
                or not self._stream_running(session_id)
            ):
                self._start_stream(session_id)

    async def _tick_clock(self) -> None:
        interval = max(0.05, min(1.0, self.refresh_interval or 1.0))
        while True:
            await asyncio.sleep(interval)
            screen = self.screen
            if isinstance(screen, WorkbenchScreen):
                screen.refresh_clock()

    # ------------------------------------------------------------------ data loads
    async def refresh_sessions(self) -> None:
        try:
            sessions = await self.client.list_sessions()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.store.toast(str(exc), "error")
            return
        self.store.set_sessions(sessions)

    async def refresh_messages(self) -> None:
        session_id = self.store.state.active_session_id
        if not session_id:
            return
        await self._refresh_messages_for(session_id, self._session_generation)

    def _is_current_session(self, session_id: str, generation: int) -> bool:
        return (
            generation == self._session_generation
            and session_id == self.store.state.active_session_id
        )

    async def _refresh_messages_for(self, session_id: str, generation: int) -> None:
        try:
            messages = await self.client.get_messages(session_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if self._is_current_session(session_id, generation):
                self.store.toast(str(exc), "error")
            return
        if not self._is_current_session(session_id, generation):
            return
        self.store.hydrate_messages(session_id, messages)

    async def refresh_status(self) -> None:
        session_id = self.store.state.active_session_id
        if not session_id:
            return
        await self._refresh_status_for(session_id, self._session_generation)

    async def _refresh_status_for(self, session_id: str, generation: int) -> None:
        try:
            status = await self.client.get_run_status(session_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if self._is_current_session(session_id, generation):
                self.store.set_connection("offline")
                self.store.toast(str(exc), "error")
            return
        if not self._is_current_session(session_id, generation):
            return
        self.store.set_run(status)
        self.store.update_session_status(session_id, status.status)
        self.store.set_connection("live")

    async def _hydrate_session(self, session_id: str, generation: int) -> None:
        """Hydrate messages and run status in parallel for one generation."""
        try:
            await asyncio.gather(
                self._refresh_messages_for(session_id, generation),
                self._refresh_status_for(session_id, generation),
            )
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - loaders already isolate errors
            log.debug("session hydration failed", exc_info=True)

    # ------------------------------------------------------------------ session actions
    async def switch_session(self, session_id: str | None) -> None:
        """Make ``session_id`` active immediately and hydrate it in parallel.

        The active session is published synchronously (so the workbench can
        paint cached rows / an empty state at once).  Older hydration and
        stream tasks are cancelled and a generation guard drops any late
        response that belongs to a superseded switch.
        """
        if not session_id:
            return
        self._session_generation += 1
        generation = self._session_generation
        previous_hydrate = self._hydrate_task
        self._hydrate_task = None
        if previous_hydrate is not None and not previous_hydrate.done():
            previous_hydrate.cancel()
            try:
                await previous_hydrate
            except asyncio.CancelledError:
                pass
            except Exception:  # pragma: no cover - defensive
                log.debug("previous hydration ended with an error", exc_info=True)
        await self._cancel_stream()
        if generation != self._session_generation:
            return
        self._quit_armed = False
        self.store.set_active_session(session_id)
        self.store.set_connection("connecting")
        self._ensure_poll_tasks()
        if not self._stream_running(session_id):
            self._start_stream(session_id)
        hydrate = asyncio.create_task(
            self._hydrate_session(session_id, generation),
            name=f"angelus-hydrate-{session_id}",
        )
        self._hydrate_task = hydrate
        try:
            await hydrate
        except asyncio.CancelledError:
            # A newer switch cancelled this hydration; the stale caller can
            # simply return instead of surfacing a task cancellation.
            if generation == self._session_generation:
                raise

    async def create_session(
        self,
        name: str,
        *,
        project_path: str | None = None,
        project_id: str | None = None,
    ) -> None:
        """Create a session through the client, refresh the list and switch."""
        clean = (name or "").strip()
        if not clean:
            self.store.toast("session name is required", "error")
            return
        try:
            brief = await self.client.create_session(
                clean, project_id=project_id, project_path=project_path
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.store.toast(str(exc), "error")
            return
        if isinstance(brief, SessionBrief):
            self.store.upsert_session(brief)
        await self.refresh_sessions()
        await self.switch_session(brief.id)
        self.store.toast(f"session created: {brief.name}", "success")

    # ------------------------------------------------------------------ run actions
    async def send_message(self, text: str) -> None:
        """Send an operator message: steer when running, otherwise start a run."""
        message = (text or "").strip()
        if not message:
            return
        session_id = self.store.state.active_session_id
        if not session_id:
            self.store.toast("needs a selected session", "error")
            return
        if self.store.state.is_running:
            await self.steer(message)
            return
        self.store.append_local_message(session_id, message)
        try:
            run = await self.client.send_message(session_id, message)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.store.toast(str(exc), "error")
            return
        if isinstance(run, RunStatus):
            self.store.set_run(run)
            self.store.update_session_status(session_id, run.status)
            if run.is_active:
                # Always restart on a new turn: the previous attempt's SSE
                # consumer may still hold an old cursor or an idle stream.
                self._start_stream(session_id)
        await self.refresh_status()

    async def steer(self, text: str) -> None:
        """Queue an instruction for the next safe turn boundary."""
        message = (text or "").strip()
        if not message:
            return
        session_id = self.store.state.active_session_id
        if not session_id:
            self.store.toast("needs a selected session", "error")
            return
        if not self.store.state.is_running:
            self.store.toast("needs a running run", "error")
            return
        try:
            await self.client.control_run(session_id, action="steer", message=message)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.store.toast(str(exc), "error")
            return
        self.store.toast("steer queued — applies at the next safe turn boundary", "success")

    async def stop_run(self, force: bool = False) -> None:
        """Request a graceful (or forced) stop of the running session."""
        session_id = self.store.state.active_session_id
        if not session_id:
            self.store.toast("needs a selected session", "error")
            return
        if not self.store.state.is_running:
            self.store.toast("needs a running run", "error")
            return
        try:
            await self.client.stop_run(session_id, force=bool(force))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.store.toast(str(exc), "error")
            return
        self.store.toast("force-stop requested" if force else "stop requested", "success")

    async def show_version(self) -> None:
        """Fetch the backend version and toast it."""
        try:
            version = await self.client.get_version()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.store.toast(str(exc), "error")
            return
        self.store.toast(f"Angelus {version}", "info")

    # ------------------------------------------------------------------ overlays / commands
    def _overlay_closed(self, _result: Any = None) -> None:
        """Restore Normal after an overlay and reopen newly arrived approvals."""
        if isinstance(self.screen, WorkbenchScreen):
            self.enter_normal()
            try:
                self.call_after_refresh(self._maybe_open_approval)
            except Exception:  # pragma: no cover - shutting down
                pass

    def _maybe_open_approval(self) -> None:
        if not isinstance(self.screen, WorkbenchScreen):
            return
        for approval in self.store.state.approvals:
            approval_id = str(approval.get("id") or "")
            if approval_id and approval_id not in self._approval_prompted:
                self.action_open_approvals()
                return

    def action_open_palette(self) -> None:
        """Open the shared bottom command line (kept as the F10 entry point)."""
        self.open_command_line(":")

    def open_command_line(self, prompt: str) -> None:
        """Open the bottom command line for ``:``, ``/`` or ``?``."""
        screen = self._workbench()
        if screen is not None:
            screen.open_command_line(prompt)

    def action_show_help(self) -> None:
        if isinstance(self.screen, HelpScreen):
            return
        self.enter_overlay()
        self.push_screen(HelpScreen(), callback=self._overlay_closed)

    def action_new_session(self) -> None:
        if isinstance(self.screen, NewSessionScreen):
            return
        self.enter_overlay()
        self.push_screen(NewSessionScreen(), callback=self._overlay_closed)

    def action_open_approvals(self) -> None:
        approvals = self.store.state.approvals
        if not approvals:
            self.store.toast("No pending approvals.", "info")
            return
        if isinstance(self.screen, ApprovalOverlay):
            return
        for approval in approvals:
            approval_id = str(approval.get("id") or "")
            if approval_id:
                self._approval_prompted.add(approval_id)
        self.enter_overlay()
        self.push_screen(ApprovalOverlay(), callback=self._overlay_closed)

    def _dismiss_approval_if_empty(self) -> None:
        if self.store.state.approvals:
            return
        screen = self.screen
        if isinstance(screen, ApprovalOverlay):
            try:
                screen._dismiss()
            except Exception:  # pragma: no cover - defensive
                pass

    async def resolve_approval(
        self,
        approval_id: str,
        decision: str,
        *,
        remember: bool = False,
        content: dict[str, Any] | None = None,
    ) -> bool:
        """Resolve one pending MCP approval and keep the queue consistent."""
        session_id = self.store.state.active_session_id
        if not session_id:
            self.store.toast("needs a selected session", "error")
            return False
        try:
            await self.client.resolve_mcp_approval(
                session_id,
                approval_id,
                decision=decision,
                remember=remember,
                content=content,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            if status in {404, 409}:
                self.store.remove_approval(session_id, approval_id)
                if status == 404:
                    self.store.toast(
                        f"approval expired or already resolved: {approval_id}", "info"
                    )
                else:
                    self.store.toast("approval expired: no active run", "info")
                self._dismiss_approval_if_empty()
                return False
            self.store.toast(f"approval failed: {exc}", "error")
            return False
        self.store.remove_approval(session_id, approval_id)
        verb = "approved" if decision == "allow" else "rejected"
        self.store.toast(f"MCP {verb}: {approval_id}", "success")
        self._dismiss_approval_if_empty()
        return True

    def action_confirm_force_stop(self) -> None:
        if isinstance(self.screen, ConfirmScreen):
            return
        self.enter_overlay()

        def _done(confirmed: bool | None) -> None:
            self._overlay_closed()
            if confirmed:
                self.spawn(self.stop_run(force=True))

        self.push_screen(
            ConfirmScreen(
                "Force-stop run?",
                "Interrupt the model request and terminate shell tools.",
            ),
            callback=_done,
        )

    def open_item_detail(self, title: str, body: str) -> None:
        """Open a read-only detail overlay for one chat / activity item."""
        self.enter_overlay()
        self.push_screen(
            ItemDetailScreen(title, body),
            callback=self._overlay_closed,
        )

    def _workbench(self) -> WorkbenchScreen | None:
        screen = self.screen
        return screen if isinstance(screen, WorkbenchScreen) else None

    def focus_panel(self, name: str) -> bool:
        """Focus a workbench panel (delegates to the active screen)."""
        screen = self._workbench()
        if screen is not None:
            return screen.focus_panel(name)
        return False

    def action_toggle_zoom(self) -> None:
        """Toggle zoom on the workbench (also reachable via ``:zoom``)."""
        screen = self._workbench()
        if screen is not None:
            screen.action_toggle_zoom()

    def action_toggle_rail(self) -> None:
        """Show or hide the session rail (also reachable via ``:rail``)."""
        screen = self._workbench()
        if screen is not None:
            screen.action_toggle_rail()

    def action_toggle_follow(self) -> None:
        """Toggle follow-latest (also reachable via ``:follow``)."""
        screen = self._workbench()
        if screen is not None:
            screen.action_toggle_follow()

    def execute_command(self, line: str) -> str | None:
        """Run one command line, toasting any error or feedback."""
        try:
            message = _execute_command_line(self, line)
        except CommandError as exc:
            self.store.toast(str(exc), "error")
            return None
        if message:
            self.store.toast(message, "info")
        return message

    async def action_help_quit(self) -> None:
        """Ctrl+C: graceful stop while running, otherwise quit confirmation.

        Textual binds Ctrl+C to ``help_quit`` (a notification).  The TUI
        overrides it so the terminal interrupt maps onto the same graceful
        stop as ``core.receive_sigint`` and never kills a live attempt.
        """
        if self.store.state.is_running:
            await self.stop_run(force=False)
            return
        self.request_quit()

    def request_quit(self) -> bool:
        """Quit, asking for a second confirmation while a run is active."""
        if self.store.state.is_running and not self._quit_armed:
            self._quit_armed = True
            self.store.toast("session is running — quit again to exit", "info")
            return False
        self._quit_armed = False
        self.exit()
        return True


def _configure_terminal_keyboard_protocol() -> None:
    """Keep host IME shortcuts working when Textual was imported earlier.

    :mod:`angelus.tui` sets ``TEXTUAL_DISABLE_KITTY_KEY`` before the normal
    Textual import.  When an embedding process imported Textual first, the
    constants module has already cached the value; update it before the Linux
    driver starts so ``Ctrl+Space`` is not requested as a Kitty key event.
    """

    from . import _host_ime_requires_legacy_keys

    if not _host_ime_requires_legacy_keys():
        return
    value = os.environ.setdefault("TEXTUAL_DISABLE_KITTY_KEY", "1")
    if value != "1":
        return
    try:
        from textual import constants

        constants.DISABLE_KITTY_KEY = True
    except ImportError:  # pragma: no cover - Textual is an optional extra
        pass


def run_tui(
    client: BackendClient,
    *,
    session_id: str | None = None,
    startup_hint: str = "",
    startup_timeout: float = 0.0,
    host_error: Callable[[], str | None] | None = None,
) -> int:
    """Run the Textual workbench against ``client`` and return the exit code."""
    _configure_terminal_keyboard_protocol()
    app = AngelusTui(
        client,
        session_id=session_id,
        startup_hint=startup_hint,
        startup_timeout=startup_timeout,
        host_error=host_error,
    )
    app.run()
    return 0


__all__ = ["AngelusTui", "RECONNECT_DELAY", "run_tui"]
