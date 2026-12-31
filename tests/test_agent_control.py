"""Regression coverage for all-Agent and targeted execution controls."""
from __future__ import annotations

import unittest

from angelus.modules.application_module.agent_control import SessionRunControl
from llmfetcher.execution import ExecutionController, StopMode
from llmfetcher.multimodal import UserMessage


class AgentControlTests(unittest.TestCase):
    """Verify scope isolation while preserving Session-wide cancellation."""

    def test_targeted_steer_and_stop_do_not_affect_other_agents(self) -> None:
        """Deliver commands only to the selected Agent control view."""
        control = SessionRunControl(ExecutionController())
        coordinator = control.for_agent("coordinator")
        worker = control.for_agent("worker")

        submission = control.steer("worker", "Inspect the API.")
        self.assertEqual(submission.target_agents, ("worker",))
        delivered = worker.drain_steers()
        self.assertEqual(delivered, ["Inspect the API."])
        self.assertEqual(delivered[0].steer_id, submission.steer_id)
        self.assertEqual(coordinator.drain_steers(), [])

        self.assertEqual(control.stop("worker", False, "not needed"), ("worker",))
        self.assertTrue(worker.should_stop())
        self.assertFalse(coordinator.should_stop())

    def test_all_scope_broadcasts_and_stops_every_agent(self) -> None:
        """Broadcast steering and global stop to every active Agent view."""
        control = SessionRunControl(ExecutionController())
        coordinator = control.for_agent("coordinator")
        worker = control.for_agent("worker")

        self.assertEqual(control.steer("all", "Summarize now.").target_agents, ("coordinator", "worker"))
        self.assertEqual(coordinator.drain_steers(), ["Summarize now."])
        self.assertEqual(worker.drain_steers(), ["Summarize now."])

        self.assertEqual(control.stop("all", False, "user requested"), ("coordinator", "worker"))
        self.assertTrue(coordinator.should_stop())
        self.assertTrue(worker.should_stop())

    def test_all_scope_steer_does_not_reach_agents_created_later(self) -> None:
        """An ALL steer snapshots live Agent views at submission time."""
        control = SessionRunControl(ExecutionController())
        coordinator = control.for_agent("coordinator")
        worker = control.for_agent("worker")

        self.assertEqual(control.steer("all", "Use primary sources.").target_agents, ("coordinator", "worker"))
        new_worker = control.for_agent("new-worker")

        self.assertEqual(coordinator.drain_steers(), ["Use primary sources."])
        self.assertEqual(worker.drain_steers(), ["Use primary sources."])
        self.assertEqual(new_worker.drain_steers(), [])

    def test_invoke_delegates_only_for_a_bound_concrete_agent(self) -> None:
        """Live invocation validates scope and requires an attached scheduler."""
        control = SessionRunControl(ExecutionController())
        control.for_agent("worker")
        calls: list[tuple[str, str]] = []
        control.bind_invoker(lambda agent, message: calls.append((agent, message)) or True)

        self.assertEqual(control.invoke("worker", "唤醒并处理"), ("worker",))
        self.assertEqual(calls, [("worker", "唤醒并处理")])

        with self.assertRaises(ValueError):
            control.invoke("all", "广播")
        with self.assertRaises(KeyError):
            control.invoke("missing", "未知")
        control.bind_invoker(lambda _agent, _message: False)
        with self.assertRaises(RuntimeError):
            control.invoke("worker", "收尾竞争")
        control.unbind_invoker()
        with self.assertRaises(RuntimeError):
            control.invoke("worker", "无活跃运行")

    def test_steer_images_survive_image_only_and_broadcast_queues(self) -> None:
        """Durable image references accompany text and image-only steering."""
        control = SessionRunControl(ExecutionController())
        coordinator = control.for_agent("coordinator")
        worker = control.for_agent("worker")
        ref = {"attachment_id": "a" * 64, "media_type": "image/png", "detail": "auto"}

        submission = control.steer("worker", "", images=[ref])
        delivered = worker.drain_steers()
        self.assertEqual(delivered, [""])
        self.assertEqual(delivered[0].steer_id, submission.steer_id)
        self.assertEqual(delivered[0].images, [ref])
        self.assertEqual(coordinator.drain_steers(), [])

        self.assertEqual(control.steer("all", "look", images=[ref]).target_agents, ("coordinator", "worker"))
        for view in (coordinator, worker):
            messages = view.drain_steers()
            self.assertEqual(messages, ["look"])
            self.assertEqual(messages[0].images, [ref])

        with self.assertRaises(ValueError):
            control.steer("worker", "   ")

    def test_invoke_images_reach_scheduler_as_user_message(self) -> None:
        """Invoke keeps native image refs in the queued UserMessage."""
        control = SessionRunControl(ExecutionController())
        control.for_agent("worker")
        calls: list[tuple[str, object]] = []
        control.bind_invoker(lambda agent, message: calls.append((agent, message)) or True)
        ref = {"attachment_id": "b" * 64, "media_type": "image/jpeg", "detail": "high"}

        self.assertEqual(control.invoke("worker", "", images=[ref]), ("worker",))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "worker")
        message = calls[0][1]
        self.assertIsInstance(message, UserMessage)
        assert isinstance(message, UserMessage)
        self.assertEqual(message.text, "")
        self.assertEqual(message.images, [ref])
        self.assertEqual(control.invoke("worker", "摘要"), ("worker",))
        self.assertEqual(calls[-1], ("worker", "摘要"))
        with self.assertRaises(ValueError):
            control.invoke("worker", "   ")

    def test_targeted_force_stop_cancels_only_target_resources(self) -> None:
        """Invoke only the selected Agent's registered resource canceller."""
        control = SessionRunControl(ExecutionController())
        coordinator = control.for_agent("coordinator")
        worker = control.for_agent("worker")
        cancelled: list[str] = []
        coordinator.register_force_canceller(lambda _request: cancelled.append("coordinator"))
        worker.register_force_canceller(lambda _request: cancelled.append("worker"))

        control.stop("worker", True, "blocked")

        self.assertEqual(cancelled, ["worker"])
        self.assertFalse(coordinator.force_stopped.is_set())
        self.assertTrue(worker.force_stopped.is_set())
        self.assertIsNotNone(worker.stop_request)
        self.assertIs(worker.stop_request.mode, StopMode.FORCE)
        self.assertIsNone(coordinator.stop_request)

    def test_effective_stop_request_prefers_force_across_scopes(self) -> None:
        """Expose the force request required by LLMFetcher cancellation checks."""
        global_control = ExecutionController()
        control = SessionRunControl(global_control)
        worker = control.for_agent("worker")

        global_control.request_stop(StopMode.GRACEFUL, reason="session completed")
        control.stop("worker", True, "worker must terminate")

        self.assertIsNotNone(worker.stop_request)
        self.assertIs(worker.stop_request.mode, StopMode.FORCE)


    def test_local_stop_terminates_worker_without_cancelling_running_sibling(self) -> None:
        """Exercise actual graph scheduling with two concurrent control views."""
        import threading
        from llmfetcher.agent import AgentRunStopped
        from llmfetcher.swarm_module import AgentFailure
        from llmfetcher.swarm_module.execution_graph import ExecutionGraph

        class BlockingAgent:
            def __init__(self):
                self.system_prompt = "offline fixture"
                self.hooks = []
                self.entered = threading.Event()
                self.release = threading.Event()
                self.finished = threading.Event()

            def add_hook(self, hook):
                self.hooks.append(hook)

            def run(self, message, *, control):
                self.entered.set()
                try:
                    if not self.release.wait(3):
                        raise RuntimeError("test did not release Agent")
                    if control.should_stop():
                        raise AgentRunStopped("local stop")
                    return "done"
                finally:
                    self.finished.set()

        for force in (False, True):
            with self.subTest(force=force):
                control = SessionRunControl(ExecutionController())
                graph = ExecutionGraph()
                worker, sibling = BlockingAgent(), BlockingAgent()
                graph.add_agent("worker", worker)
                graph.add_agent("sibling", sibling)
                outputs = {}
                runner = threading.Thread(target=lambda: outputs.update(graph.run("hello", control=control)))
                runner.start()
                try:
                    self.assertTrue(worker.entered.wait(2))
                    self.assertTrue(sibling.entered.wait(2))
                    control.stop("worker", force, "user_requested")
                    worker.release.set()
                    self.assertTrue(worker.finished.wait(2))
                    self.assertFalse(sibling.finished.is_set())
                    self.assertFalse(control.for_agent("sibling").should_stop())
                    self.assertFalse(control.global_control.should_stop())
                finally:
                    worker.release.set()
                    sibling.release.set()
                    runner.join(4)
                self.assertFalse(runner.is_alive())
                self.assertIsInstance(outputs["worker"], AgentFailure)
                self.assertIsInstance(outputs["worker"].exception, AgentRunStopped)
                self.assertEqual(outputs["sibling"], "done")
                self.assertEqual(graph.view_snapshot().node_states["worker"].state, "interrupted")
