"""Threads that always take the most urgent job, and whose number can change while they work.

Every bill goes through its looks on its own (see ``Reader.read``), so requests of many bills wait at the same time. The bill that came
first goes first: it is finished early, its pictures leave the memory, and the server never waits for the slowest page of a round.
"""
from __future__ import annotations

import heapq
import threading
from concurrent.futures import Future, as_completed
from typing import Callable, Iterator


class Pool:
    def __init__(self, limit: int, linger: float = 60.0):
        self._limit, self.linger = max(1, limit), linger
        self.cond, self.heap, self.n = threading.Condition(), [], 0
        self.threads = self.idle = self.active = 0
        self.last = None                                         # group of the job that was taken last

    @property
    def limit(self) -> int:
        return self._limit

    @limit.setter
    def limit(self, k: int) -> None:
        with self.cond:
            self._limit = max(1, k)
            self._staff()
            self.cond.notify_all()

    def waiting(self) -> int:
        """Jobs that nobody has begun."""
        return len(self.heap)

    def hungry(self) -> bool:
        """A thread is free and there is nothing to do."""
        return not self.heap and self.active < self._limit

    def submit(self, rank: tuple, job: Callable, group=None) -> Future:
        """``rank``: smaller goes first. ``group``: jobs that are cheaper one after the other, such as questions about one picture."""
        f = Future()
        with self.cond:
            self.n += 1
            heapq.heappush(self.heap, (tuple(rank), self.n, group, job, f))
            self._staff()
            self.cond.notify()
        return f

    def drop(self) -> None:
        """Forget every job that has not begun."""
        with self.cond:
            for *_, f in self.heap:
                f.cancel()
            self.heap.clear()

    def _staff(self) -> None:
        while self.threads < self._limit and self.threads - self.active < len(self.heap):
            self.threads += 1
            threading.Thread(target=self._work, daemon=True).start()          # daemon: Ctrl-C and a stop from outside end the program at once

    def _take(self):
        if self._limit == 1 and self.last is not None:           # a server that does one thing at a time remembers the last picture: ask everything about it first
            same = [x for x in self.heap if x[2] == self.last]
            if same:
                x = min(same)
                self.heap.remove(x)
                heapq.heapify(self.heap)
                return x
        return heapq.heappop(self.heap)

    def _work(self) -> None:
        while True:
            with self.cond:
                while not self.heap or self.active >= self._limit:
                    if not self.cond.wait(self.linger) and not self.heap:
                        self.threads -= 1
                        return
                _, _, self.last, job, f = self._take()
                self.active += 1
            try:
                if f.set_running_or_notify_cancel():
                    f.set_result(job())
            except BaseException as e:                           # noqa: BLE001  it belongs to whoever asked
                f.set_exception(e)
            finally:
                job = f = None                                   # a waiting thread must not keep a picture
                with self.cond:
                    self.active -= 1
                    self.cond.notify()


def arrivals(futures: dict[Future, int]) -> Iterator[tuple[int, object]]:
    """(number of the request, its answer), in the order in which the answers come."""
    for f in as_completed(list(futures)):
        yield futures.pop(f), f.result()
