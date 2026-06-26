from __future__ import annotations

import threading
import time

import pytest

from src.background.task_manager import CloudDogBackgroundTaskController


pytestmark = [pytest.mark.unit, pytest.mark.fast]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_shutdown_signals_running_task_and_blocks_restart() -> None:
    controller = CloudDogBackgroundTaskController()
    started = threading.Event()
    stopped = threading.Event()

    def task(ctrl: CloudDogBackgroundTaskController) -> None:
        started.set()
        while not ctrl.should_stop():
            ctrl.wait_if_paused()
            time.sleep(0.01)
        stopped.set()

    try:
        assert controller.start_task(task, task_name="lifecycle-test") is True
        assert started.wait(timeout=1)

        controller.shutdown(wait=True)

        assert stopped.is_set()
        assert controller.start_task(lambda _ctrl: None, task_name="after-shutdown") is False
    finally:
        controller.shutdown(wait=True)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_context_manager_shuts_down_owned_executor() -> None:
    with CloudDogBackgroundTaskController() as controller:
        assert controller.start_task(lambda _ctrl: None, task_name="one-shot") is True
        future = controller.thread

    assert future is not None
    assert future.done()
    assert controller.start_task(lambda _ctrl: None, task_name="after-context") is False
