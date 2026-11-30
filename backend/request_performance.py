"""Request-scoped SQLite timings. Values contain durations/counts, never SQL or data."""
from contextlib import contextmanager
from contextvars import ContextVar
import sqlite3
import time

_current = ContextVar('inventory_request_performance', default=None)


@contextmanager
def collect():
    metrics = dict(db_connections=0, db_open_ms=0.0, db_begin_ms=0.0,
                   db_work_ms=0.0, db_finish_ms=0.0, db_close_ms=0.0)
    token = _current.set(metrics)
    try:
        yield metrics
    finally:
        _current.reset(token)


def current():
    return _current.get()


class TimedConnection(sqlite3.Connection):
    """Only used while an explicitly measured inventory request is executing."""
    def execute(self, sql, parameters=(), /):
        metrics = current()
        if metrics is None:
            return super().execute(sql, parameters)
        start = time.perf_counter()
        try:
            return super().execute(sql, parameters)
        finally:
            key = 'db_begin_ms' if sql.lstrip().upper().startswith('BEGIN') else 'db_work_ms'
            metrics[key] += (time.perf_counter() - start) * 1000

    def __exit__(self, *args):
        metrics = current()
        start = time.perf_counter()
        try:
            return super().__exit__(*args)
        finally:
            if metrics is not None:
                metrics['db_finish_ms'] += (time.perf_counter() - start) * 1000

    def close(self):
        metrics = current()
        start = time.perf_counter()
        try:
            return super().close()
        finally:
            if metrics is not None:
                metrics['db_close_ms'] += (time.perf_counter() - start) * 1000
