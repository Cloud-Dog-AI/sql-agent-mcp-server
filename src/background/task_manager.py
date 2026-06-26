# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Compatibility wrapper for background task controls using cloud_dog_jobs pause primitives."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional

from cloud_dog_jobs.worker.pause import PauseController
from cloud_dog_logging import AppLogger, get_logger


class TaskStatus(str, Enum):
    """Background task status."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class TaskProgress:
    """Progress tracking for background tasks."""

    status: str
    total_fields: int = 0
    completed_fields: int = 0
    current_table: str = ""
    current_field: str = ""
    start_time: Optional[str] = None
    estimated_completion: Optional[str] = None
    error_message: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def percent_complete(self) -> float:
        if self.total_fields == 0:
            return 0.0
        return (self.completed_fields / self.total_fields) * 100


class CloudDogBackgroundTaskController:
    """Task controller preserving the old surface with package pause controls."""

    def __init__(self, logger: Optional[AppLogger] = None):
        self.logger = logger or get_logger(__name__)
        self.progress = TaskProgress(status=TaskStatus.IDLE.value)
        self.thread: Optional[Any] = None
        self.lock = threading.RLock()
        self._stop_event = threading.Event()
        self._pause = PauseController()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sql-agent-background")
        self._shutdown = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.shutdown()

    def start_task(self, task_func: Callable, task_name: str = "Background Task") -> bool:
        with self.lock:
            if self._shutdown:
                self.logger.warning("Task controller is shut down: %s", task_name)
                return False
            if self.progress.status == TaskStatus.RUNNING.value:
                self.logger.warning("Task already running: %s", task_name)
                return False
            self.progress = TaskProgress(
                status=TaskStatus.RUNNING.value,
                start_time=datetime.now().isoformat(),
            )
            self._stop_event.clear()
            self._pause.resume_task()
            self.thread = self._executor.submit(self._run_task, task_func, task_name)
            return True

    def _run_task(self, task_func: Callable, task_name: str) -> None:
        try:
            task_func(self)
            with self.lock:
                self.progress.status = TaskStatus.COMPLETED.value
                self.logger.info("Task completed: %s", task_name)
        except Exception as exc:
            with self.lock:
                self.progress.status = TaskStatus.FAILED.value
                self.progress.error_message = str(exc)
                self.logger.error("Task failed: %s: %s", task_name, exc)

    def stop_task(self, immediate: bool = False) -> bool:
        with self.lock:
            if self.progress.status != TaskStatus.RUNNING.value:
                return False
            if immediate:
                self.progress.status = TaskStatus.STOPPING.value
            self._stop_event.set()
            return True

    def shutdown(self, wait: bool = True, cancel_futures: bool = True) -> None:
        """Signal the active task to stop and release the owned executor."""
        with self.lock:
            if self._shutdown:
                return
            self._shutdown = True
            self._stop_event.set()
            self._pause.resume_task()
            if self.progress.status in {TaskStatus.RUNNING.value, TaskStatus.PAUSED.value}:
                self.progress.status = TaskStatus.STOPPING.value

        self._executor.shutdown(wait=wait, cancel_futures=cancel_futures)

    def pause_task(self) -> bool:
        with self.lock:
            if self.progress.status != TaskStatus.RUNNING.value:
                return False
            self.progress.status = TaskStatus.PAUSED.value
            self._pause.pause_task()
            return True

    def resume_task(self) -> bool:
        with self.lock:
            if self.progress.status != TaskStatus.PAUSED.value:
                return False
            self.progress.status = TaskStatus.RUNNING.value
            self._pause.resume_task()
            return True

    def update_progress(self, **kwargs) -> None:
        with self.lock:
            for key, value in kwargs.items():
                if hasattr(self.progress, key):
                    setattr(self.progress, key, value)

    def get_progress(self) -> TaskProgress:
        with self.lock:
            return TaskProgress(**self.progress.to_dict())

    def should_stop(self) -> bool:
        return self._stop_event.is_set()

    def should_pause(self) -> bool:
        return self._pause.is_paused()

    def wait_if_paused(self) -> None:
        while self.should_pause() and not self.should_stop():
            threading.Event().wait(0.1)

    def is_running(self) -> bool:
        with self.lock:
            return self.progress.status == TaskStatus.RUNNING.value


BackgroundTaskManager = CloudDogBackgroundTaskController

__all__ = ["BackgroundTaskManager", "CloudDogBackgroundTaskController", "TaskProgress", "TaskStatus"]
