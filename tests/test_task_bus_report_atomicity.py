"""Regression coverage: TaskBus report closing is one critical section.

``fail_unreported_task`` used to check ``_reports`` under the bus condition and
then call ``submit_report`` after releasing it.  A worker report landing in
that gap made the scheduler's own ``submit_report`` raise ``ValueError`` (or
let a late failure report race the worker's), and ``graph.run`` treats any
exception from that call as a failed Agent, so a successful worker was
reclassified as ``AgentFailure`` and its whole downstream was routed out.
"""

from __future__ import annotations

import threading
import unittest

from llmfetcher.swarm_module.task_bus import TaskBus


def _claimed_bus() -> tuple[TaskBus, str]:
    """Return one bus holding a claimed worker assignment."""
    bus = TaskBus()
    assignment = bus.create_assignment(
        recipient="worker",
        reply_to="coordinator",
        objective="Inspect the target.",
    )
    bus.claim_assignment(assignment.id)
    return bus, assignment.id


class TaskBusReportAtomicityTests(unittest.TestCase):
    """A missing report may never overwrite a report that already exists."""

    def test_existing_report_is_kept_and_fail_returns_none(self) -> None:
        bus, task_id = _claimed_bus()
        submitted = bus.submit_report(
            task_id=task_id,
            reporter="worker",
            status="completed",
            summary="worker finished",
        )

        self.assertIsNone(bus.fail_unreported_task(task_id, "worker", "no report"))
        self.assertIsNone(bus.interrupt_task(task_id, "worker", "stopped"))
        reports = bus.wait_for_reports([task_id], 0.01)
        self.assertEqual([submitted], reports)
        self.assertEqual("completed", bus.task_states()[task_id])

    def test_terminal_task_without_report_is_left_alone(self) -> None:
        """A task closed without a report must not raise into the scheduler."""
        bus, task_id = _claimed_bus()
        self.assertTrue(bus.set_terminal_state(task_id, "cancelled"))

        self.assertIsNone(bus.fail_unreported_task(task_id, "worker", "no report"))
        self.assertIsNone(bus.interrupt_task(task_id, "worker", "stopped"))
        self.assertEqual("cancelled", bus.task_states()[task_id])
        self.assertEqual([], bus.wait_for_reports([task_id], 0.01))

    def test_racing_report_cannot_land_between_check_and_write(self) -> None:
        """The scheduler's check and write share one hold of the bus condition.

        A probe condition hands control to a racing ``submit_report`` the
        moment the scheduler releases the lock.  With the old split path that
        release happened after the existence check and before the failure
        write, so the worker's completed report was accepted and the
        scheduler's own ``submit_report`` then raised ``ValueError``.  With one
        critical section the failure report is already recorded at that point
        and the late report is rejected instead.
        """
        bus, task_id = _claimed_bus()
        release_seen = threading.Event()
        racing_done = threading.Event()
        outcome: dict[str, object] = {}

        def racing_report() -> None:
            release_seen.wait(10)
            try:
                outcome["report"] = bus.submit_report(
                    task_id=task_id,
                    reporter="worker",
                    status="completed",
                    summary="worker finished",
                )
            except ValueError as error:
                outcome["error"] = error
            finally:
                racing_done.set()

        racer = threading.Thread(target=racing_report, daemon=True)
        racer.start()

        class _ProbeCondition(threading.Condition):
            armed = False

            def __exit__(self, *exc_info):
                result = super().__exit__(*exc_info)
                if self.armed:
                    self.armed = False
                    release_seen.set()
                    if not racing_done.wait(10):
                        raise AssertionError("racing report never finished")
                return result

        condition = _ProbeCondition()
        condition.armed = True
        bus._condition = condition

        missing = bus.fail_unreported_task(task_id, "worker", "no report")
        racer.join(10)

        self.assertFalse(racer.is_alive())
        self.assertIsNotNone(missing)
        assert missing is not None
        self.assertEqual("failed", missing.status)
        self.assertIsInstance(outcome.get("error"), ValueError)
        self.assertEqual("failed", bus.task_states()[task_id])

    def test_concurrent_report_and_scheduler_close_never_raise(self) -> None:
        """Both orders are legal; the scheduler close may never raise."""
        for _ in range(50):
            bus, task_id = _claimed_bus()
            barrier = threading.Barrier(2)
            report_errors: list[BaseException] = []
            close_errors: list[BaseException] = []

            def report() -> None:
                barrier.wait(10)
                try:
                    bus.submit_report(
                        task_id=task_id,
                        reporter="worker",
                        status="completed",
                        summary="worker finished",
                    )
                except ValueError as error:
                    report_errors.append(error)

            def close() -> None:
                barrier.wait(10)
                try:
                    bus.fail_unreported_task(task_id, "worker", "no report")
                except BaseException as error:  # pragma: no cover - regression
                    close_errors.append(error)

            threads = [
                threading.Thread(target=report, daemon=True),
                threading.Thread(target=close, daemon=True),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)
            self.assertTrue(all(not thread.is_alive() for thread in threads))
            self.assertEqual([], close_errors)
            for error in report_errors:
                self.assertIsInstance(error, ValueError)
                self.assertIn("已提交报告", str(error))
            self.assertEqual(1, len(bus.wait_for_reports([task_id], 0.01)))
            self.assertIn(bus.task_states()[task_id], {"completed", "failed"})


if __name__ == "__main__":
    unittest.main()
