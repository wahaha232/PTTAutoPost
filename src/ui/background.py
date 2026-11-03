"""QRunnable base classes whose Qt objects are always destroyed on the GUI thread.

QThreadPool deletes a finished runnable on its worker thread.  When that dropped the last
reference to the runnable's signals QObject -- and, through the lambdas connected to it, maybe
to a parentless widget -- those GUI-thread objects were destroyed on the worker thread while the
GUI thread could be using them: a random access violation.  TaskSignals are owned by the
application object instead, and BackgroundTask hands them back with deleteLater() once work()
returns, so they and everything their connections hold are released on the GUI thread, after
the signals already queued to it.
"""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QObject, QRunnable


class TaskSignals(QObject):
    """Base for a task's signals object: created on the GUI thread, owned by the application."""

    def __init__(self):
        super().__init__(QCoreApplication.instance())


class BackgroundTask(QRunnable):
    """A QRunnable with a TaskSignals in self.signals; subclasses implement work() instead of run()."""

    signals: TaskSignals

    def run(self):
        try:
            self.work()
        finally:
            self.signals.deleteLater()     # posted to the GUI thread: never destroyed on this worker

    def work(self) -> None:
        raise NotImplementedError
