import threading
import time

from PySide6.QtCore import QThreadPool, Signal

from conftest import wait_until
from src.ui.background import BackgroundTask, TaskSignals


class _Probe:
    """Records the thread that drops the last reference to it."""

    def __init__(self, log):
        self.log = log

    def __del__(self):
        self.log.append(threading.get_ident())


class _Signals(TaskSignals):
    done = Signal(int)


class _Task(BackgroundTask):
    def __init__(self):
        super().__init__()
        self.signals = _Signals()

    def work(self):
        self.signals.done.emit(1)
        time.sleep(0.2)          # the GUI thread lets go first; the pool deletes this runnable afterwards


def test_task_signals_and_what_their_slots_hold_are_released_on_the_gui_thread(qapp):
    """A plain QRunnable's signals QObject (and a widget captured by a connected lambda) died on the
    pool thread when it deleted the finished runnable -- random access violations in the suite."""
    gui = threading.get_ident()
    got, released = [], []
    task = _Task()
    probe = _Probe(released)
    task.signals.done.connect(lambda value, p=probe: got.append(value))
    QThreadPool.globalInstance().start(task)
    del task, probe
    assert wait_until(lambda: bool(released), 3000)
    assert got == [1]                        # queued signals are delivered before the deferred delete
    assert released == [gui]
