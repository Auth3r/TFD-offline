"""Bounded diagnostic output; disk latency must never delay gameplay delivery.

Only diagnostics may be dropped on overload. Rewards, saves and callback replies
do not use this queue. Player SQL durability is unchanged.
"""
from collections import deque
import json
import threading
import time


class RuntimeEventLog:
    def __init__(self, path, *, capacity=4096, byte_limit=4*1024*1024,
                 flush_interval=0.25):
        self._stream = path.open('wb')
        self._queue = deque()
        self._condition = threading.Condition()
        self._capacity = capacity
        self._byte_limit = byte_limit
        self._bytes = 0
        self._dropped = 0
        self._reported_drops = 0
        self._written = 0
        self._error = None
        self._closed = False
        self._interval = flush_interval
        self._worker = threading.Thread(target=self._run, name='diagnostic-writer', daemon=True)
        self._worker.start()

    def write(self, text):
        raw = text.encode('utf8')
        with self._condition:
            if (self._closed or self._error or len(self._queue) >= self._capacity
                    or self._bytes + len(raw) > self._byte_limit):
                self._dropped += 1
                self._condition.notify()
                return
            self._queue.append(raw)
            self._bytes += len(raw)
            self._condition.notify()

    def _run(self):
        next_flush = time.monotonic() + self._interval
        dirty = False
        try:
            while True:
                with self._condition:
                    if (not self._queue and not self._closed
                            and self._dropped == self._reported_drops):
                        # A clean log has no flush deadline. New records,
                        # overload evidence and shutdown wake it explicitly.
                        self._condition.wait(max(0.0, next_flush-time.monotonic()) if dirty else None)
                    batch = [self._queue.popleft() for _ in range(min(128, len(self._queue)))]
                    self._bytes -= sum(map(len, batch))
                    dropped = self._dropped - self._reported_drops
                    self._reported_drops = self._dropped
                    done = self._closed and not self._queue
                if dropped:
                    batch.append((json.dumps({'event':'diagnostic_log_backpressure',
                                              'dropped_events':dropped})+'\n').encode('utf8'))
                if batch:
                    self._stream.write(b''.join(batch))
                    self._written += len(batch)
                    if not dirty:
                        next_flush = time.monotonic() + self._interval
                    dirty = True
                now = time.monotonic()
                if done or now >= next_flush:
                    if dirty:
                        self._stream.flush()
                        dirty = False
                    next_flush = now + self._interval
                if done:
                    break
        except OSError as exc:
            with self._condition:
                self._error = str(exc)
                self._dropped += len(self._queue)
                self._queue.clear()
                self._bytes = 0
        finally:
            try:
                self._stream.close()
            except OSError as exc:
                with self._condition:
                    self._error = self._error or str(exc)

    def close(self):
        with self._condition:
            self._closed = True
            self._condition.notify()
        # A malfunctioning diagnostic drive must not hold the player's save lock.
        self._worker.join(5)
        with self._condition:
            return dict(written=self._written, dropped=self._dropped,
                        pending=len(self._queue), error=self._error,
                        drained=not self._worker.is_alive())
