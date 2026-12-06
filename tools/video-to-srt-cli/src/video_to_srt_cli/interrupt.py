"""Ctrl+C handling. One press finishes the current step; a second leaves at once."""
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

class StopRequested(Exception):
    """The user pressed Ctrl+C. Completed subtitles stay; this is not a failure."""

    def __init__(self, video: Path | None = None):
        self.video = video
        super().__init__("stopped")


_STOP = threading.Event()
_INTERRUPT_HITS = 0
_EXITING = False


def raise_if_stopped() -> None:
    if _STOP.is_set():
        raise StopRequested()


def finish_subprocess(completed):
    """Treat a child killed by Ctrl+C as a stop, not a failed command."""
    raise_if_stopped()
    if completed is None:
        return None
    if getattr(completed, "returncode", 0) == -signal.SIGINT:
        raise StopRequested()
    check = getattr(completed, "check_returncode", None)
    if check is not None:
        check()
    return completed


def _process_was_interrupted(exc: BaseException) -> bool:
    return isinstance(exc, subprocess.CalledProcessError) and (
        _STOP.is_set() or exc.returncode == -signal.SIGINT)


def _finish_immediately(code: int = 130) -> None:
    """Stop without waiting, and hand back named semaphores before exit.

    A running thread cannot be marked daemon. Returning normally makes the
    interpreter join those threads, and a further Ctrl+C becomes a traceback.
    os._exit skips the semaphore hand-back, so do that first, then leave.
    """
    global _EXITING
    if _EXITING:
        os._exit(code)
    _EXITING = True
    try:
        print("已主动终止。", file=sys.stderr, flush=True)
        try:
            from multiprocessing.util import _exit_function
            _exit_function()
        except Exception:
            pass
        try:
            from multiprocessing.resource_tracker import _resource_tracker
            _resource_tracker._stop()
        except Exception:
            pass
    finally:
        os._exit(code)


def _handle_sigint(signum, frame) -> None:
    """Ask workers to finish the current slice. A second Ctrl+C leaves at once."""
    global _INTERRUPT_HITS
    if _EXITING:
        os._exit(130)
    _INTERRUPT_HITS += 1
    _STOP.set()
    if _INTERRUPT_HITS >= 2:
        try:
            _finish_immediately(130)
        finally:
            os._exit(130)
    print("正在停止。当前这一步结束后退出；再按一次 Ctrl+C 会立刻退出。",
          file=sys.stderr, flush=True)


def _begin_interrupt_guard():
    global _INTERRUPT_HITS, _EXITING
    _INTERRUPT_HITS = 0
    _EXITING = False
    _STOP.clear()
    previous = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, _handle_sigint)
    return previous


def _end_interrupt_guard(previous) -> None:
    global _INTERRUPT_HITS, _EXITING
    signal.signal(signal.SIGINT, previous)
    _STOP.clear()
    _INTERRUPT_HITS = 0
    _EXITING = False
