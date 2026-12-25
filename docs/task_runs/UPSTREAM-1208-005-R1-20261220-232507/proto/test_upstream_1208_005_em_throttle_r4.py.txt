"""[UPSTREAM-1208-005] em_throttle — every Eastmoney request of cn_astock_provider goes
through ``_em_get``, which lets requests through 1.1–1.5 s apart, keeps at most ten in
flight, backs off on a 429 or a 403 and raises on any other error status; a refusal is
raised, never handed back as if it were an answer.

The clock, the sleep and the jitter draw are replaced with fakes here, on top of the
virtual clock conftest gives every test: its sleep only moves that clock, so the pacing
never waits for real. The semaphore that caps requests in flight is the module's own,
except in the tests that watch one slot being taken and given back, and every test leaves
it with all its places free (a fixture checks); none may run past thirty seconds (another
fixture times it). What does wait for real is said where it happens: one thread test, and
two tests of the clock and sleep the module ships with. No test opens a connection: the
transport is replaced at ``requests.get`` and ``requests.Session``, the seams the provider
tests already use, and the Tencent and 巨潮 paths of the two tests that enter them are
stubbed the way the provider tests stub them.
"""
from __future__ import annotations

import ast
import queue
import random
import re
import signal
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest
import requests

import tradingagents.dataflows.providers.cn_astock_provider as provider

URL = "https://push2.eastmoney.com/api/qt/stock/get"
REPORTS_URL = "https://reportapi.eastmoney.com/report/list"
PROVIDER_FILE = Path(provider.__file__)
# The module's own clock, sleep and jitter draw, read while this file is collected — before
# conftest has replaced the sleep for any test — and its own semaphore, which stays in
# place except where a test says it watches a slot.
MODULE_CLOCK, MODULE_SLEEP, MODULE_UNIFORM = provider._em_clock, provider._em_sleep, provider._em_uniform
MODULE_SLOTS = provider._em_slots
# Statuses Eastmoney refuses by: the two that are worth asking again after a back-off, and
# what else can come back wrong.
LIMITED = [429, 403]
OTHER_ERRORS = [400, 404, 500, 502, 503]


@pytest.fixture(autouse=True)
def no_test_runs_past_thirty_seconds():
    """No test here has reason to take half a minute: the longest, on the real clock, takes
    seconds. One that does is stuck in a wait that never ends — a sleep that does not move
    the clock, a slot never given back — and is to fail, not to take the whole run with it."""
    def _alarm(signum, frame):
        raise TimeoutError("the test ran past thirty seconds: a wait that never ends?")

    previous = signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, 30)
    yield
    signal.setitimer(signal.ITIMER_REAL, 0)
    signal.signal(signal.SIGALRM, previous)


# Set once a test has left the module's semaphore not as shipped; see no_slot_left_behind.
SLOTS_FOUND_WRONG: list = []


@pytest.fixture(autouse=True)
def no_slot_left_behind(request):
    """Every place of the module's own semaphore is free again once a test is over. A call of
    ``_em_get`` that took a slot and did not give it back would otherwise show as a hang —
    the eleventh call of the run waits for ever, and takes the rest of the file with it. The
    places still free are put back here — what was taken, not the stated number of places:
    putting that many back would quietly set a semaphore of the wrong size right, and hide
    it. The test after which the semaphore is not as shipped fails there, and the rest of
    this file is skipped: nothing more can be learned from it, and a module that loses slots
    would otherwise take thirty seconds per test."""
    if SLOTS_FOUND_WRONG:
        pytest.skip(f"the module's semaphore is not as it should be ({SLOTS_FOUND_WRONG[0]})")
    yield
    taken = 0
    while taken < provider._EM_MAX_IN_FLIGHT * 100 and MODULE_SLOTS.acquire(blocking=False):
        taken += 1
    for _ in range(taken):
        MODULE_SLOTS.release()
    if taken != provider._EM_MAX_IN_FLIGHT:
        SLOTS_FOUND_WRONG.append(f"{taken} of {provider._EM_MAX_IN_FLIGHT} places were free after {request.node.name}")
    assert taken == provider._EM_MAX_IN_FLIGHT, f"{taken} of {provider._EM_MAX_IN_FLIGHT} places were free after the test"


class _Clock:
    """A clock the test moves: sleeping advances it and records the wait. A sleep of no
    length leaves it where it was, and after a thousand of those in a row it gives up: the
    pacing loop is then spinning on a clock that will never move."""

    def __init__(self) -> None:
        self.now = 0.0
        self.waits: list[float] = []
        self.idle = 0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        if seconds > 0:
            self.idle = 0
            self.now += seconds
            return
        self.idle += 1
        if self.idle > provider._EM_MAX_STALLED_SLEEPS + 5:
            raise AssertionError(f"{self.idle} sleeps of no length in a row: the clock would never move")


class _ThreadClock:
    """The same, safe for the threads of the in-flight tests."""

    def __init__(self) -> None:
        self._now = 0.0
        self._idle = 0
        self._lock = threading.Lock()

    def now(self) -> float:
        with self._lock:
            return self._now

    def sleep(self, seconds: float) -> None:
        with self._lock:
            if seconds > 0:
                self._idle = 0
                self._now += seconds
                return
            self._idle += 1
            if self._idle > provider._EM_MAX_STALLED_SLEEPS + 5:
                raise AssertionError(f"{self._idle} sleeps of no length in a row: the clock would never move")


def _sleep_that_never_moves(sleeps: list):
    """A fake sleep for a clock that does not move: it only counts, and gives up after a
    few more sleeps than the guard allows — a run that gets there has lost its guard, and
    is to fail, not spin."""

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) > provider._EM_MAX_STALLED_SLEEPS + 5:
            raise AssertionError(f"the guard did not fire: {len(sleeps)} sleeps and the clock never moved")

    return sleep


class _Parked(Exception):
    """Raised by a fake sleep: the thread asked to be woken later and stops here."""


def _response(status: int) -> MagicMock:
    response = MagicMock(name=f"response_{status}")
    response.status_code = status
    return response


@pytest.fixture
def clock(monkeypatch) -> _Clock:
    clock = _Clock()
    monkeypatch.setattr(provider, "_em_next_at", 0.0)
    monkeypatch.setattr(provider, "_em_clock", clock.monotonic)
    monkeypatch.setattr(provider, "_em_sleep", clock.sleep)
    return clock


def _transport(monkeypatch, clock: _Clock, answers, calls: list) -> None:
    """Replace ``requests.get``; ``answers`` is one response or one per call, an Exception
    being raised. Each call is recorded as (clock time, url, kwargs)."""

    def get(url, **kwargs):
        calls.append((clock.now, url, kwargs))
        answer = answers[len(calls) - 1] if isinstance(answers, list) else answers
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(provider.requests, "get", get)


# ── the pace ──


class TestPace:
    def test_the_first_request_waits_for_nothing(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        provider._em_get(URL)

        assert clock.waits == []
        assert len(calls) == 1

    @pytest.mark.parametrize("draw", [0.1, 0.3, 0.5])
    def test_back_to_back_requests_are_let_through_one_interval_plus_the_jitter_apart(self, clock, monkeypatch, draw):
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: draw)
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        for _ in range(3):
            provider._em_get(URL)

        starts = [c[0] for c in calls]
        gap = 1.0 + draw
        assert starts == pytest.approx([0.0, gap, 2 * gap])
        assert clock.waits == pytest.approx([gap, gap])

    def test_every_gap_falls_between_1_1_and_1_5_seconds(self, clock, monkeypatch):
        monkeypatch.setattr(provider, "_em_uniform", random.uniform)
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        for _ in range(60):
            provider._em_get(URL)

        starts = [c[0] for c in calls]
        gaps = [later - earlier for earlier, later in zip(starts, starts[1:])]
        assert len(gaps) == 59
        assert min(gaps) >= 1.1 - 1e-9
        assert max(gaps) <= 1.5 + 1e-9
        assert len({round(gap, 6) for gap in gaps}) > 1  # the jitter does vary

    def test_the_jitter_is_drawn_from_the_stated_range(self, clock, monkeypatch):
        seen = []
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: seen.append((low, high)) or 0.3)
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        provider._em_get(URL)

        assert seen == [(0.1, 0.5)]
        assert provider._EM_MIN_INTERVAL == 1.0
        assert provider._EM_JITTER == (0.1, 0.5)

    def test_a_request_that_comes_later_waits_for_nothing(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)
        provider._em_get(URL)
        clock.now += 10.0

        provider._em_get(URL)

        assert [c[0] for c in calls] == [0.0, 10.0]
        assert clock.waits == []


# ── threads ──


class TestThreads:
    def _install(self, monkeypatch) -> dict:
        """A clock the test moves by hand, at one instant; returns the dict holding it."""
        state = {"now": 0.0}
        monkeypatch.setattr(provider, "_em_next_at", 0.0)
        monkeypatch.setattr(provider, "_em_clock", lambda: state["now"])
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        return state

    def test_threads_that_wake_together_are_still_let_through_one_per_interval(self, monkeypatch):
        """Three threads ask at one instant. The first is let through; the other two are
        parked until the interval has passed, so they wake together. They are still let
        through one per interval, because each reads the clock and the queue again after
        sleeping — also when the clock has jumped and they wake long after they meant to."""
        state = self._install(monkeypatch)
        parked, waits, let_through = [], [], []

        def park(seconds):
            waits.append(seconds)
            raise _Parked

        monkeypatch.setattr(provider, "_em_sleep", park)

        def thread(name):
            try:
                provider._em_wait()
            except _Parked:
                parked.append(name)
                return
            let_through.append((name, state["now"]))

        thread("first")
        thread("second")
        thread("third")
        assert let_through == [("first", 0.0)]
        assert parked == ["second", "third"]
        assert waits == pytest.approx([1.3, 1.3])

        state["now"] = 10.0  # the clock jumps: both wake now, long after they meant to
        thread("second")
        thread("third")
        assert let_through == [("first", 0.0), ("second", 10.0)]
        assert parked == ["second", "third", "third"]
        assert waits == pytest.approx([1.3, 1.3, 1.3])

        state["now"] = 11.3
        thread("third")
        assert let_through == [("first", 0.0), ("second", 10.0), ("third", 11.3)]

    def test_a_start_is_granted_with_the_lock_held(self, monkeypatch):
        seen = []
        self._install(monkeypatch)

        def uniform(low, high):
            seen.append(provider._em_lock.locked())
            return 0.3

        monkeypatch.setattr(provider, "_em_uniform", uniform)
        provider._em_wait()

        assert seen == [True]

    def test_sleeping_happens_with_the_lock_free(self, monkeypatch):
        seen = []
        self._install(monkeypatch)

        def sleep(seconds):
            seen.append(provider._em_lock.locked())
            raise _Parked

        monkeypatch.setattr(provider, "_em_sleep", sleep)
        provider._em_wait()
        with pytest.raises(_Parked):
            provider._em_wait()

        assert seen == [False]

    def test_a_thread_that_wakes_early_waits_out_the_rest(self, clock, monkeypatch):
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        ends_early = [True]

        def sleep(seconds):
            if ends_early[0]:  # the first sleep ends halfway through
                ends_early[0] = False
                clock.waits.append(seconds)
                clock.now += seconds / 2
            else:
                clock.sleep(seconds)

        monkeypatch.setattr(provider, "_em_sleep", sleep)
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        provider._em_get(URL)
        provider._em_get(URL)

        assert [c[0] for c in calls] == pytest.approx([0.0, 1.3])
        assert clock.waits == pytest.approx([1.3, 0.65])


# ── a clock that does not move ──


class TestAClockThatDoesNotMove:
    """``_em_wait`` reads the clock again after every sleep. When a sleep leaves the clock
    where it was — a fake pair that does not match — the loop would spin for ever; it gives
    up instead."""

    def _frozen(self, monkeypatch, move_after=None) -> list:
        """A clock standing at 5.0 with the next moment at 6.3; every sleep is recorded,
        and moves the clock only once ``move_after`` sleeps have gone by (never, by default)."""
        now, sleeps = [5.0], []

        def sleep(seconds):
            sleeps.append(seconds)
            if len(sleeps) > provider._EM_MAX_STALLED_SLEEPS + 5:  # the guard itself broken: fail, do not spin
                raise AssertionError(f"the guard did not fire: {len(sleeps)} sleeps, clock at {now[0]}")
            if move_after is not None and len(sleeps) > move_after:
                now[0] += seconds

        monkeypatch.setattr(provider, "_em_next_at", 6.3)
        monkeypatch.setattr(provider, "_em_clock", lambda: now[0])
        monkeypatch.setattr(provider, "_em_sleep", sleep)
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        return sleeps

    def test_sleeps_that_leave_the_clock_where_it_was_end_in_an_error(self, monkeypatch):
        sleeps = self._frozen(monkeypatch)

        with pytest.raises(RuntimeError, match="the clock did not move across 1000 sleeps in a row"):
            provider._em_wait()

        assert len(sleeps) == provider._EM_MAX_STALLED_SLEEPS == 1000
        assert sleeps == pytest.approx([1.3] * 1000)

    def test_a_wait_of_exactly_nothing_is_let_through_without_sleeping(self, monkeypatch):
        """On a virtual clock this is the usual case, not an edge: a thread wakes exactly
        when the next moment has come."""
        now = [6.3]
        sleeps = []
        monkeypatch.setattr(provider, "_em_next_at", 6.3)
        monkeypatch.setattr(provider, "_em_clock", lambda: now[0])
        monkeypatch.setattr(provider, "_em_sleep", lambda seconds: sleeps.append(seconds))
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)

        provider._em_wait()  # wait == 0.0: let through, not slept on

        assert sleeps == []
        assert provider._em_next_at == pytest.approx(7.6)

    @pytest.mark.parametrize("lost", [2, provider._EM_MAX_STALLED_SLEEPS - 1])
    def test_sleeps_that_leave_the_clock_alone_are_waited_out_if_the_clock_then_moves(self, monkeypatch, lost):
        """Some sleeps cut short — one short of the limit, at most — then one that works: no
        error, and the moment is taken. It is sleeps in a row that count, and the count
        starts again when the clock moves."""
        sleeps = self._frozen(monkeypatch, move_after=lost)

        provider._em_wait()

        assert len(sleeps) == lost + 1
        assert sleeps == pytest.approx([1.3] * (lost + 1))
        assert provider._em_next_at == pytest.approx(6.3 + 1.3)

    def test_a_long_wait_made_of_many_short_sleeps_is_not_an_error(self, monkeypatch):
        """A thread that keeps waking early — about 1,300 sleeps of a millisecond each
        before its moment has come — is waiting, not stalled: the clock moves every time."""
        now, sleeps = [5.0], []
        monkeypatch.setattr(provider, "_em_next_at", 6.3)
        monkeypatch.setattr(provider, "_em_clock", lambda: now[0])
        monkeypatch.setattr(
            provider, "_em_sleep", lambda seconds: (sleeps.append(seconds), now.__setitem__(0, now[0] + 0.001))
        )
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)

        provider._em_wait()

        assert len(sleeps) == 1300
        assert provider._em_next_at == pytest.approx(6.3 + 1.3)

    def test_the_count_starts_again_whenever_the_clock_moves(self, monkeypatch):
        """Two runs of 600 lost sleeps with one working sleep between them: more lost sleeps
        in all than the limit, and none in a row. The clock moved in between, so the thread
        is waiting, not stalled."""
        lost_per_run = provider._EM_MAX_STALLED_SLEEPS * 3 // 5
        now, sleeps, position = [5.0], [], [0]

        def sleep(seconds):
            sleeps.append(seconds)
            position[0] += 1
            if position[0] == lost_per_run:  # the last sleep of a run works, and wakes early
                now[0] += 1.3 / 2
                position[0] = 0

        monkeypatch.setattr(provider, "_em_next_at", 6.3)
        monkeypatch.setattr(provider, "_em_clock", lambda: now[0])
        monkeypatch.setattr(provider, "_em_sleep", sleep)
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)

        provider._em_wait()

        assert len(sleeps) == 2 * lost_per_run
        assert provider._em_next_at == pytest.approx(7.6)

    def test_a_clock_that_steps_back_is_waited_out(self, monkeypatch):
        """The clock reads 4.0 after the first sleep (it stepped back a second), then moves:
        the wait is the longer for it, and nothing is raised."""
        now, sleeps = [5.0], []

        def sleep(seconds):
            sleeps.append(seconds)
            now[0] = now[0] - 1.0 if len(sleeps) == 1 else now[0] + seconds

        monkeypatch.setattr(provider, "_em_next_at", 6.3)
        monkeypatch.setattr(provider, "_em_clock", lambda: now[0])
        monkeypatch.setattr(provider, "_em_sleep", sleep)
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)

        provider._em_wait()

        assert sleeps == pytest.approx([1.3, 2.3])
        assert provider._em_next_at == pytest.approx(7.6)

    def test_the_clock_and_sleep_the_module_ships_with_do_move(self):
        """What the guard assumes of production: one real sleep moves the clock. The names
        are the ones read off the module at collection, not conftest's virtual pair."""
        before = MODULE_CLOCK()
        MODULE_SLEEP(0.001)  # a millisecond, for real

        assert MODULE_CLOCK() > before


# ── in flight ──


class TestInFlight:
    def _install(self, monkeypatch) -> _ThreadClock:
        clock = _ThreadClock()
        monkeypatch.setattr(provider, "_em_next_at", 0.0)
        monkeypatch.setattr(provider, "_em_clock", clock.now)
        monkeypatch.setattr(provider, "_em_sleep", clock.sleep)
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        return clock  # the semaphore is the module's own: its wiring is what is under test

    def test_at_most_ten_requests_are_in_flight_at_once(self, monkeypatch):
        """Fifteen threads ask while every answer is held back. Ten reach the transport and
        the other five wait for a slot; as answers come back the rest are let in. The
        semaphore is the one the module ships with."""

        self._install(monkeypatch)
        cap = provider._EM_MAX_IN_FLIGHT
        assert cap == 10
        entered = queue.Queue()
        release = threading.Event()
        failures = []
        counting = threading.Lock()
        count = {"now": 0, "peak": 0}

        def get(url, **kwargs):
            with counting:
                count["now"] += 1
                count["peak"] = max(count["peak"], count["now"])
            entered.put(url)
            release.wait(10)
            with counting:
                count["now"] -= 1
            return _response(200)

        monkeypatch.setattr(provider.requests, "get", get)

        def ask(index):
            try:
                for _ in range(2):
                    provider._em_get(f"https://x.cn/{index}")
            except Exception as error:  # reported below; nothing must raise
                failures.append(error)

        threads = [threading.Thread(target=ask, args=(index,), daemon=True) for index in range(cap + 5)]
        try:
            for thread in threads:
                thread.start()
            for _ in range(cap):
                entered.get(timeout=10)
            with pytest.raises(queue.Empty):
                entered.get(timeout=0.3)  # no eleventh request while ten are unanswered
            assert count == {"now": cap, "peak": cap}
        finally:
            # However the test ends, the answers are let out and the threads are waited for
            # here, while the stand-ins are still in place: a thread that outlived them
            # would go on asking, and reach the real ``requests.get``.
            release.set()
            deadline = time.monotonic() + 5
            for thread in threads:
                if thread.ident is not None:  # one the alarm kept from starting cannot be joined
                    thread.join(max(0.0, deadline - time.monotonic()))
        assert not any(thread.is_alive() for thread in threads)
        assert failures == []
        assert count == {"now": 0, "peak": cap}
        assert entered.qsize() == (cap + 5) * 2 - cap

    def test_its_threads_do_not_outlive_the_thread_test_when_that_fails_halfway(self, monkeypatch):
        """The thread test lets its threads out and waits for them however it ends. It is
        made to fail where they are all held back — its queue refuses — and no thread of it
        may still be running once it has: one that outlived the test's stand-ins would go on
        asking, and reach the real ``requests.get``."""
        before = threading.active_count()

        class Refusing(queue.Queue):
            def get(self, *args, **kwargs):
                raise RuntimeError("made to fail halfway")

        monkeypatch.setattr(queue, "Queue", Refusing)

        with pytest.raises(RuntimeError, match="made to fail halfway"):
            TestInFlight.test_at_most_ten_requests_are_in_flight_at_once(self, monkeypatch)

        assert threading.active_count() == before

    def _recorded(self, monkeypatch, answers, backoff=None) -> list:
        """A call of ``_em_get`` written as a list of events: the slot taken and given back,
        sleeps with their length, sends. ``answers`` is what the transport answers — one
        status, or one per send; ``backoff`` replaces the back-off waits."""
        events = []
        clock = _Clock()
        monkeypatch.setattr(provider, "_em_next_at", 0.0)
        monkeypatch.setattr(provider, "_em_clock", clock.monotonic)
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        if backoff is not None:
            monkeypatch.setattr(provider, "_EM_BACKOFF_SECONDS", backoff)

        def sleep(seconds):
            events.append(("sleep", round(seconds, 6)))
            clock.sleep(seconds)

        class Slots:
            def __enter__(self):
                events.append("slot taken")

            def __exit__(self, *exc_info):
                events.append("slot given back")

        def get(url, **kwargs):
            events.append("sent")
            return _response(answers[events.count("sent") - 1] if isinstance(answers, list) else answers)

        monkeypatch.setattr(provider, "_em_sleep", sleep)
        monkeypatch.setattr(provider, "_em_slots", Slots())
        monkeypatch.setattr(provider.requests, "get", get)
        return events

    def test_the_slot_is_taken_before_the_pace_turn_and_given_back_after_the_answer(self, monkeypatch):
        events = self._recorded(monkeypatch, 200)

        provider._em_get(URL)
        provider._em_get(URL)

        # the second request waits for its moment with the slot already taken
        assert events == [
            "slot taken", "sent", "slot given back",
            "slot taken", ("sleep", 1.3), "sent", "slot given back",
        ]

    def test_the_slot_is_held_through_a_backoff(self, monkeypatch):
        """A 429 is answered after a back-off, and the ask again takes its turn in the pace;
        the slot is held from before the first ask until after the second, not let go between.
        That is a choice, written on the card and in the provider: fewer in flight is never
        wrong, and the code is the simpler for it."""
        events = self._recorded(monkeypatch, [429, 200], backoff=(0.5,))

        provider._em_get(URL)

        assert events == [
            "slot taken", "sent", ("sleep", 0.5), ("sleep", 0.8), "sent", "slot given back",
        ]

    @pytest.mark.parametrize("status", OTHER_ERRORS)
    def test_the_slot_is_given_back_when_an_error_status_is_raised(self, clock, monkeypatch, status):
        calls = []
        _transport(monkeypatch, clock, _response(status), calls)
        slots = threading.Semaphore(1)
        monkeypatch.setattr(provider, "_em_slots", slots)

        with pytest.raises(requests.HTTPError):
            provider._em_get(URL)

        assert slots.acquire(timeout=1.0)  # one slot, one call already finished with it
        slots.release()

    @pytest.mark.parametrize("status", LIMITED)
    def test_the_slot_is_given_back_when_a_refusal_that_persists_is_raised(self, clock, monkeypatch, status):
        calls = []
        _transport(monkeypatch, clock, _response(status), calls)
        slots = threading.Semaphore(1)
        monkeypatch.setattr(provider, "_em_slots", slots)

        with pytest.raises(requests.HTTPError):
            provider._em_get(URL)

        assert slots.acquire(timeout=1.0)
        slots.release()

    def test_the_slot_is_given_back_when_the_wait_itself_fails(self, monkeypatch):
        """A clock that does not move makes ``_em_wait`` raise inside the slot."""
        monkeypatch.setattr(provider, "_em_next_at", 6.3)
        monkeypatch.setattr(provider, "_em_clock", lambda: 5.0)
        sleeps = []
        monkeypatch.setattr(provider, "_em_sleep", _sleep_that_never_moves(sleeps))
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        slots = threading.Semaphore(1)
        monkeypatch.setattr(provider, "_em_slots", slots)

        with pytest.raises(RuntimeError, match="the clock did not move"):
            provider._em_get(URL)

        assert slots.acquire(timeout=1.0)
        slots.release()

    def test_the_slot_is_given_back_when_the_transport_raises(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, ConnectionError("refused"), calls)
        slots = threading.Semaphore(1)
        monkeypatch.setattr(provider, "_em_slots", slots)

        with pytest.raises(ConnectionError):
            provider._em_get(URL)

        assert slots.acquire(timeout=1.0)
        slots.release()


# ── the semaphore the module ships with ──


class TestTheShippedSlots:
    def test_the_module_ships_one_semaphore_with_the_stated_number_of_places(self):
        """The tests that watch a slot being taken or given back put a stand-in semaphore of
        their own, and could get by with any capacity. This one takes the module's own, read
        off it at collection, and counts its places by taking them: one try more than there
        should be places, so that a larger capacity shows."""
        assert provider._em_slots is MODULE_SLOTS
        taken = 0
        for _ in range(provider._EM_MAX_IN_FLIGHT + 1):
            if not MODULE_SLOTS.acquire(blocking=False):
                break
            taken += 1
        for _ in range(taken):
            MODULE_SLOTS.release()

        assert taken == provider._EM_MAX_IN_FLIGHT == 10


# ── a 429 or a 403 ──


class TestBackoff:
    @pytest.mark.parametrize("status", LIMITED)
    def test_a_limited_answer_is_asked_again_after_a_backoff(self, clock, monkeypatch, status):
        refused, answered = _response(status), _response(200)
        calls = []
        _transport(monkeypatch, clock, [refused, answered], calls)

        assert provider._em_get(URL) is answered

        assert len(calls) == 2
        assert clock.waits == pytest.approx([2.0])

    @pytest.mark.parametrize("status", LIMITED)
    def test_the_backoff_grows_and_a_refusal_that_persists_is_raised(self, clock, monkeypatch, status):
        answers = [_response(status), _response(status), _response(status)]
        calls = []
        _transport(monkeypatch, clock, answers, calls)

        with pytest.raises(requests.HTTPError) as raised:
            provider._em_get(URL)

        assert str(raised.value) == f"Eastmoney answered {status} 3 times in a row: {URL}"
        assert raised.value.response is answers[-1]
        assert len(calls) == 3
        assert clock.waits == pytest.approx(list(provider._EM_BACKOFF_SECONDS))
        assert list(provider._EM_BACKOFF_SECONDS) == [2.0, 4.0]

    def test_a_retry_keeps_the_pace_too(self, clock, monkeypatch):
        monkeypatch.setattr(provider, "_EM_BACKOFF_SECONDS", (0.5,))
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        calls = []
        _transport(monkeypatch, clock, [_response(429), _response(200)], calls)

        provider._em_get(URL)

        # first start at 0.0, back-off 0.5 s, and the retry still waits for its 1.3 s slot
        assert [c[0] for c in calls] == pytest.approx([0.0, 1.3])
        assert clock.waits == pytest.approx([0.5, 0.8])

    @pytest.mark.parametrize("status", [200, 201, 301])
    def test_an_answer_that_is_not_an_error_is_returned_without_asking_again(self, clock, monkeypatch, status):
        calls = []
        _transport(monkeypatch, clock, _response(status), calls)

        assert provider._em_get(URL).status_code == status

        assert len(calls) == 1
        assert clock.waits == []

    @pytest.mark.parametrize("status", OTHER_ERRORS)
    def test_any_other_error_status_is_raised_at_once_and_not_asked_again(self, clock, monkeypatch, status):
        """400, 404, 500… are not worth asking again and must not be handed back: callers
        read the body without looking at the status, and an error whose body is JSON would
        be written up as "no data"."""
        refused = _response(status)
        calls = []
        _transport(monkeypatch, clock, refused, calls)

        with pytest.raises(requests.HTTPError) as raised:
            provider._em_get(URL)

        assert str(raised.value) == f"Eastmoney answered {status}: {URL}"
        assert raised.value.response is refused
        assert len(calls) == 1
        assert clock.waits == []

    def test_only_429_and_403_are_asked_again(self):
        assert list(provider._EM_LIMITED_STATUS) == LIMITED
        assert not set(OTHER_ERRORS) & set(LIMITED)

    def test_an_answer_without_a_status_is_returned_as_received(self, clock, monkeypatch):
        bare = object()
        calls = []
        _transport(monkeypatch, clock, bare, calls)

        assert provider._em_get(URL) is bare

        assert len(calls) == 1
        assert clock.waits == []

    def test_an_answer_whose_status_is_not_a_number_is_returned_as_received(self, clock, monkeypatch):
        """The provider tests' doubles are ``MagicMock`` objects that never set the status:
        the entry must not read one into them, nor compare one."""
        answer = MagicMock(name="answer")  # ``answer.status_code`` is a MagicMock
        calls = []
        _transport(monkeypatch, clock, answer, calls)

        assert provider._em_get(URL) is answer

        assert len(calls) == 1
        assert clock.waits == []

    def test_a_transport_error_is_raised_at_once_and_not_asked_again(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, ConnectionError("refused"), calls)

        with pytest.raises(ConnectionError, match="refused"):
            provider._em_get(URL)

        assert len(calls) == 1
        assert clock.waits == []


# ── sessions and arguments ──


class TestSessionAndArguments:
    def test_a_session_request_is_sent_by_that_session_and_paced_the_same(self, clock, monkeypatch):
        session = MagicMock()
        session.get.return_value = _response(200)
        monkeypatch.setattr(provider.requests, "get", MagicMock(side_effect=AssertionError("requests.get used")))

        provider._em_get(REPORTS_URL, session=session, params={"pageNo": "1"}, timeout=30)
        provider._em_get(REPORTS_URL, session=session, params={"pageNo": "1"}, timeout=30)

        expected = call(REPORTS_URL, params={"pageNo": "1"}, timeout=30)
        assert session.get.call_args_list == [expected, expected]
        assert len(clock.waits) == 1
        assert 1.1 <= clock.waits[0] <= 1.5

    def test_a_session_shown_a_429_is_asked_again_too(self, clock, monkeypatch):
        session = MagicMock()
        refused, answered = _response(429), _response(200)
        session.get.side_effect = [refused, answered]
        monkeypatch.setattr(provider.requests, "get", MagicMock(side_effect=AssertionError("requests.get used")))

        assert provider._em_get(REPORTS_URL, session=session, timeout=30) is answered

        assert session.get.call_count == 2
        assert clock.waits == pytest.approx([2.0])

    def test_a_session_that_keeps_refusing_raises_too(self, clock, monkeypatch):
        session = MagicMock()
        refused = _response(403)
        session.get.return_value = refused
        monkeypatch.setattr(provider.requests, "get", MagicMock(side_effect=AssertionError("requests.get used")))

        with pytest.raises(requests.HTTPError) as raised:
            provider._em_get(REPORTS_URL, session=session, timeout=30)

        assert raised.value.response is refused
        assert session.get.call_count == 3
        assert clock.waits == pytest.approx([2.0, 4.0])

    def test_a_session_shown_another_error_status_raises_at_once_too(self, clock, monkeypatch):
        session = MagicMock()
        refused = _response(503)
        session.get.return_value = refused
        monkeypatch.setattr(provider.requests, "get", MagicMock(side_effect=AssertionError("requests.get used")))

        with pytest.raises(requests.HTTPError) as raised:
            provider._em_get(REPORTS_URL, session=session, timeout=30)

        assert raised.value.response is refused
        assert session.get.call_count == 1
        assert clock.waits == []

    def test_arguments_reach_the_transport_untouched(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)
        kwargs = {
            "params": {"ut": "x"},
            "headers": {"User-Agent": "ua"},
            "timeout": 15,
            "proxies": {"http": None, "https": None},
        }
        url = "https://push2ex.eastmoney.com/getTopicZTPool"

        provider._em_get(url, **kwargs)

        assert len(calls) == 1
        assert calls[0][1] == url
        assert calls[0][2] == kwargs


# ── the provider's own methods ──

# The body the first review of the parent card used: JSON, so a caller that reads the body
# without looking at the status would take it for an answer.
REFUSAL_BODY = {"code": 403, "message": "forbidden"}


def _refusing_transport(monkeypatch, status: int, body: str) -> list:
    """Every request, with or without a session, is answered with the same refusal — its
    body JSON, or not JSON at all. Returns the list the URLs asked for land in."""
    refused = MagicMock(name=f"refused_{status}")
    refused.status_code = status
    if body == "json":
        refused.json.return_value = REFUSAL_BODY
    else:
        refused.json.side_effect = ValueError("Expecting value: line 1 column 1 (char 0)")
    asked = []

    def get(url, **kwargs):
        asked.append(url)
        return refused

    session = MagicMock()
    session.get.side_effect = get
    monkeypatch.setattr(provider.requests, "get", get)
    monkeypatch.setattr(provider.requests, "Session", MagicMock(return_value=session))
    # The provider's own per-endpoint limiter sleeps on the real clock when an endpoint is
    # asked twice within 0.2 s — which is what one test after another does. Not under test
    # here; taken out so that these tests do not wait for real.
    monkeypatch.setattr(provider, "_rate_limit", lambda *_args, **_kwargs: None)
    return asked


def _unavailable(*_args, **_kwargs):
    raise ConnectionError("not asked in this test")


# Every method that asks Eastmoney: how it is called, what it says when the request
# failed, what it says when there is no data, how many requests one call makes when the
# refusal is a 429 or a 403 (backed off twice, then raised).
REFUSED_CALLS = [
    ("research_report", lambda p: p.get_research_report("600519.SH"), "[DATA-011] REPORT_FAILED", "REPORT_NORMAL_NO_DATA", 3),
    ("ratings", lambda p: p.get_ratings("600519.SH"), "[DATA-012] RATINGS_FAILED", "RATINGS_NORMAL_NO_DATA", 3),
    ("insider_transactions", lambda p: p.get_insider_transactions("600519.SH", "2026-12-18"), "Insider transactions unavailable", "No insider transaction data found", 3),
    ("lhb_detail", lambda p: p.get_lhb_detail("600519.SH", "2026-12-18", force=True), "LHB_FAILED", "LHB_NORMAL_NO_DATA", 3),
    ("lhb_data", lambda p: p.get_lhb_data("2026-12-18"), "龙虎榜数据获取失败", "无龙虎榜数据", 3),
    ("margin_trading", lambda p: p.get_margin_trading("600519.SH"), "[DATA-010] MARGIN_FAILED", "MARGIN_NORMAL_NO_DATA", 3),
    ("buybacks", lambda p: p.get_buybacks("600519.SH"), "[DATA-013] BUYBACK_FAILED", "BUYBACK_NORMAL_NO_DATA", 3),
    ("hot_stocks", lambda p: p.get_hot_stocks(), "[DATA-016] HOT_STOCKS_FAILED", "HOT_STOCKS_NORMAL_NO_DATA", 3),
    ("zt_pool", lambda p: p.get_zt_pool("2026-12-18"), "ZT_POOL_FAILED", "ZT_POOL_NORMAL_NO_DATA", 3),
    ("news", lambda p: p.get_news("002138", "2026-01-01", "2026-01-10"), "News unavailable", None, 3),
    ("fund_flow", lambda p: p.get_individual_fund_flow("603629.SH"), "个股资金流向数据获取失败", "近期主力资金流向数据暂不可用", 3),
    ("board_fund_flow", lambda p: p.get_board_fund_flow(), "板块资金流向数据获取失败", "板块资金流向数据暂不可用", 3),
]
METHODS = [pytest.param(call, failed, no_data, asks, id=name) for name, call, failed, no_data, asks in REFUSED_CALLS]


class TestProviderMethodsGoThroughTheEntry:
    def test_two_provider_calls_in_a_row_are_paced(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        provider.CnAstockProvider().get_zt_pool("2026-12-18")
        provider.CnAstockProvider().get_hot_stocks()

        assert len(calls) == 2
        assert len(clock.waits) == 1
        assert 1.1 <= clock.waits[0] <= 1.5

    @pytest.mark.parametrize("status", LIMITED)
    @pytest.mark.parametrize("call, failed, no_data, asks", METHODS)
    def test_a_refusal_whose_body_is_json_is_reported_as_a_failure_never_as_no_data(
        self, monkeypatch, status, call, failed, no_data, asks
    ):
        asked = _refusing_transport(monkeypatch, status, "json")

        result = call(provider.CnAstockProvider())

        assert failed in result
        assert f"Eastmoney answered {status} 3 times in a row" in result
        if no_data:
            assert no_data not in result
        assert len(asked) == asks

    @pytest.mark.parametrize("status", OTHER_ERRORS)
    @pytest.mark.parametrize("call, failed, no_data, asks", METHODS)
    def test_an_error_status_whose_body_is_json_is_a_failure_too_and_is_not_asked_again(
        self, monkeypatch, status, call, failed, no_data, asks
    ):
        """What used to happen: a 500 or a 503 with a JSON body was handed back, and ten of
        these twelve methods wrote it up as "no data". Now every method says it failed, and
        the request is made once."""
        asked = _refusing_transport(monkeypatch, status, "json")

        result = call(provider.CnAstockProvider())

        assert failed in result
        assert f"Eastmoney answered {status}:" in result
        if no_data:
            assert no_data not in result
        assert len(asked) == 1

    def test_a_refusal_on_the_news_path_is_reported_as_unavailable(self, monkeypatch):
        """``get_global_news`` keeps only the error type for each source; the first source
        (财联社, not Eastmoney) reads the same JSON refusal as an answer with no items."""
        asked = _refusing_transport(monkeypatch, 403, "json")

        result = provider.CnAstockProvider().get_global_news("2026-12-18")

        assert result == "Global news unavailable: eastmoney: HTTPError"
        assert len(asked) == 4

    @pytest.mark.parametrize("status", [500, 503])
    def test_an_error_status_on_the_news_path_is_reported_as_unavailable_too(self, monkeypatch, status):
        asked = _refusing_transport(monkeypatch, status, "json")

        result = provider.CnAstockProvider().get_global_news("2026-12-18")

        assert result == "Global news unavailable: eastmoney: HTTPError"
        assert len(asked) == 2  # 财联社 once, Eastmoney once: an error status is not retried

    def test_a_refusal_whose_body_is_not_json_is_a_failure_too(self, monkeypatch):
        asked = _refusing_transport(monkeypatch, 403, "html")

        result = provider.CnAstockProvider().get_hot_stocks()

        assert "[DATA-016] HOT_STOCKS_FAILED" in result
        assert "HOT_STOCKS_NORMAL_NO_DATA" not in result
        assert len(asked) == 3

    def test_an_error_status_whose_body_is_not_json_is_a_failure_too(self, monkeypatch):
        asked = _refusing_transport(monkeypatch, 500, "html")

        result = provider.CnAstockProvider().get_hot_stocks()

        assert "[DATA-016] HOT_STOCKS_FAILED" in result
        assert "HOT_STOCKS_NORMAL_NO_DATA" not in result
        assert len(asked) == 1

    def test_a_refusal_on_the_kline_path_lands_in_the_error_list(self, monkeypatch):
        asked = _refusing_transport(monkeypatch, 403, "json")

        with pytest.raises(NotImplementedError, match="eastmoney: HTTPError: Eastmoney answered 403 3 times in a row"):
            provider.CnAstockProvider()._fetch_hist_df("600519.SH", "2026-12-01", "2026-12-18")

        assert len(asked) == 4  # 百度 once: its refusal body reads as an empty answer; then 东财 three times

    def test_a_refusal_on_the_fundamentals_path_lands_in_the_error_list(self, monkeypatch):
        """The one Eastmoney function whose caller had no test: 东财 is asked three times
        and refused; the Tencent and 巨潮 sources are stubbed as unreachable too — left
        alone they would be asked for real."""
        asked = _refusing_transport(monkeypatch, 403, "json")
        monkeypatch.setattr(provider.CnAstockProvider, "_tencent_quote", _unavailable)
        monkeypatch.setattr(provider, "_cninfo_profile", _unavailable)

        with pytest.raises(NotImplementedError) as raised:
            provider.CnAstockProvider().get_fundamentals("600519.SH")

        message = str(raised.value)
        assert message == (
            "cn_astock is temporarily unavailable for fundamentals: "
            "eastmoney push2: HTTPError; tencent quote: ConnectionError; cninfo profile: ConnectionError"
        )
        assert len(asked) == 3

    def test_an_error_status_on_the_fundamentals_path_lands_in_the_error_list_too(self, monkeypatch):
        asked = _refusing_transport(monkeypatch, 503, "json")
        monkeypatch.setattr(provider.CnAstockProvider, "_tencent_quote", _unavailable)
        monkeypatch.setattr(provider, "_cninfo_profile", _unavailable)

        with pytest.raises(NotImplementedError, match="eastmoney push2: HTTPError"):
            provider.CnAstockProvider().get_fundamentals("600519.SH")

        assert len(asked) == 1


# ── the rest of the suite ──


class TestTheRestOfTheSuiteDoesNotWait:
    def test_without_a_clock_the_entry_does_not_sleep_for_real(self, monkeypatch):
        calls = []
        monkeypatch.setattr(provider.requests, "get", lambda url, **kwargs: calls.append(url) or _response(200))

        started = time.monotonic()
        for _ in range(5):
            provider._em_get(URL)
        elapsed = time.monotonic() - started

        assert len(calls) == 5
        assert elapsed < 1.0  # five paced starts would take at least 4.4 s


# ── the clock and sleep the module ships with ──


class TestTheRealClock:
    def test_the_module_waits_on_the_clock_and_sleep_it_ships_with(self, monkeypatch):
        """Almost every test here replaces the clock, the sleep or both, so they would not
        notice the module being wired to the wrong functions. This one uses the names read
        off the module before conftest touched anything, with the interval cut to 200 ms and
        the bound set at half of it: what is measured is the time between being let through
        and the request, which a busy machine can stretch by more than a few milliseconds."""
        assert MODULE_CLOCK is time.monotonic
        assert MODULE_SLEEP is time.sleep
        assert MODULE_UNIFORM is random.uniform
        monkeypatch.setattr(provider, "_em_clock", MODULE_CLOCK)
        monkeypatch.setattr(provider, "_em_sleep", MODULE_SLEEP)
        monkeypatch.setattr(provider, "_em_uniform", MODULE_UNIFORM)
        monkeypatch.setattr(provider, "_EM_MIN_INTERVAL", 0.2)
        monkeypatch.setattr(provider, "_EM_JITTER", (0.0, 0.0))
        starts = []
        monkeypatch.setattr(
            provider.requests, "get",
            lambda url, **kwargs: starts.append(MODULE_CLOCK()) or _response(200),
        )

        for _ in range(3):
            provider._em_get(URL)

        gaps = [later - earlier for earlier, later in zip(starts, starts[1:])]
        assert len(gaps) == 2
        assert min(gaps) >= 0.1  # a module that never sleeps lands near zero
        assert max(gaps) < 5.0


# ── every Eastmoney request goes through the entry ──

# Read off the syntax tree, not run: every call that could send a request has to be on
# the list below, and every function that asks Eastmoney has to go through the entry.
# The reader names a transport by what it is called — an HTTP library or a name that
# library was imported as (``requests``, ``rq``), a name ending in ``session``, ``opener``
# or ``client`` (``self._session``, ``opener``) by its own last word — not a word further up
# its chain: ``self._session.headers`` is not one — something made on the spot by ``Session()``,
# ``session()``, ``build_opener()``, ``Client()``, ``PoolManager()``, ``HTTPConnection()``,
# each known by its exact name; anything asked to ``urlopen`` or to ``send`` — and counts a transport's method named
# without being called as well (``partial(requests.get)``, ``send = requests.get``,
# ``fn = getattr(requests, "get")``). A call to any AKShare function is a request too:
# AKShare sends on its own and cannot go through the entry. A name ending in something
# else — ``http_headers``, ``request_params`` — is not a transport, whatever it contains;
# a name says what the thing is at its end. A transport's class named in an annotation or
# in ``isinstance`` says what a thing is and sends nothing — so does one named as a base
# class, in a comparison, as the class ``typing.cast`` asks for; ``async def`` is read like
# ``def``. A transport made by a constructor (``httpx.Client()``, ``build_opener()``) is read
# even when kept under a name that says nothing; ``send`` is read on a session, not on a
# ``*_client`` of another kind.

# It is a guard against an ordinary mistake in a later edit, not against someone setting
# out to get round it. What it has been found not to see is pinned at ``KNOWN_NOT_SEEN`` below.

# How a call can reach a transport: the attribute or the name it is called through —
# ``Session`` and ``session`` make one.
WAYS = {"get", "post", "request", "head", "put", "delete", "patch", "urlopen", "open", "Session", "session"}
# A session's own way of sending, read only as a method — ``session.send(prepared)`` — and
# not as a name a call is made through: ``send`` is too common a name for a helper.
SESSION_WAY = "send"
# Constructors that make a transport: a call to one is a request in the making, and is read
# even when what it makes is kept under a name that says nothing (``c = httpx.Client()``).
CONSTRUCTORS = {"Client", "AsyncClient", "ClientSession", "PoolManager", "build_opener", "HTTPConnection", "HTTPSConnection"}
# ``send`` is read on a session — an HTTP library, a name it was imported as, a name ending in
# ``session`` or ``opener`` — and not on a ``*_client``: clients of other kinds send too.
SESSION_WORD = re.compile(r"(?:^|_)(session|opener)$", re.I)
# Transport classes, by which a class named where a class is named is told from a method.
CLASSES = CONSTRUCTORS | {"Session", "session"}

# What the object a request is called on can be called: the last word of its name.
TRANSPORT_WORD = re.compile(r"(?:^|_)(session|opener|client)$", re.I)
# What makes a transport when called, by its exact name — not by having a transport word
# somewhere in its name: ``ConnectionError``, imported by name from an HTTP library, is an
# exception. ``Session`` and ``session`` are the ones WAYS names besides the constructors.
MAKES_A_TRANSPORT = frozenset(CONSTRUCTORS | {"Session", "session"})
HTTP_LIBRARIES = {"requests", "urllib", "http", "httpx", "aiohttp", "urllib3"}
HTTP_METHODS = {"GET", "POST", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS"}
# A library's submodule that is named like a way of sending: ``urllib.request`` is a module.
MODULE_PATHS = {("urllib", "request")}
# The requests this file sends outside the entry — none of them to Eastmoney — the two
# places a session is opened for the entry to use, the opener ``_tencent_quote`` builds and
# the one it asks, and the one AKShare function it calls (巨潮), which sends on its own. The
# URL is the constant the call is given; None when it is built at run time.
OUTSIDE_THE_ENTRY = {
    ("_fetch_kline_baidu", "get", "https://finance.pae.baidu.com/selfselect/getstockquotation"),
    ("_sina_financial_report", "get", "https://quotes.sina.cn/cn/api/openapi.php/CompanyFinanceService.getFinanceReport2022"),
    ("get_global_news", "get", "https://www.cls.cn/nodeapi/telegraphList"),
    ("get_north_flow", "get", "https://data.hexin.cn/market/hsgtApi/method/dayChart/"),
    ("get_announcements", "post", "https://www.cninfo.com.cn/new/hisAnnouncement/query"),
    ("_tencent_quote", "build_opener", None),  # the opener built there, then asked
    ("_tencent_quote", "open", None),  # urllib; the URL is joined from the codes asked for
    ("_cninfo_profile", "akshare.stock_profile_cninfo", None),
    ("get_research_report", "Session", None),
    ("get_ratings", "Session", None),
}
# Every function that asks Eastmoney, and how many requests it sends through the entry.
ENTRY_CALLS = {
    "_eastmoney_datacenter": 1,  # 龙虎榜、融资融券、回购、股东变动……都走它
    "_fetch_kline_em": 1,
    "_eastmoney_stock_info": 1,
    "get_news": 1,
    "get_global_news": 1,
    "get_individual_fund_flow": 1,
    "get_board_fund_flow": 1,
    "get_research_report": 1,
    "get_ratings": 1,
    "get_zt_pool": 1,
    "get_hot_stocks": 1,
}


def _imported_as(tree: ast.AST) -> dict:
    """{name bound in this file: what it was imported as from an HTTP library} — ``import
    requests as rq`` gives ``rq: requests``, ``from requests import Session as S`` gives
    ``S: Session``."""

    def root(name: str) -> str:
        return name.split(".")[0]

    bound = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if root(alias.name) in HTTP_LIBRARIES:
                    bound[alias.asname or root(alias.name)] = root(alias.name)
        if isinstance(node, ast.ImportFrom) and node.module and root(node.module) in HTTP_LIBRARIES:
            for alias in node.names:
                if alias.name in WAYS or alias.name in MAKES_A_TRANSPORT:
                    bound[alias.asname or alias.name] = alias.name
    return bound


def _akshare_names(tree: ast.AST) -> tuple[set, dict]:
    """The names AKShare is reachable under in this file: the module's (``akshare``, ``ak``),
    and {name bound: function imported by name}."""

    def root(name: str) -> str:
        return name.split(".")[0]

    aliases, functions = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases.update(alias.asname or alias.name for alias in node.names if root(alias.name) == "akshare")
        if isinstance(node, ast.ImportFrom) and node.module and root(node.module) == "akshare":
            functions.update({alias.asname or alias.name: alias.name for alias in node.names})
    return aliases, functions


def _name_parts(node: ast.AST) -> tuple:
    """Where a name starts and the attributes after it: ``self._session.get`` gives
    ``("self", ["_session", "get"])``."""
    names = []
    while isinstance(node, ast.Attribute):
        names.append(node.attr)
        node = node.value
    return (node.id if isinstance(node, ast.Name) else ""), names


def _names_a_transport(node: ast.AST, imported_as: dict) -> bool:
    """Whether the object a method is called on says it is a transport: an HTTP library or a
    name it was imported as (``requests``, ``rq``), or something whose own last word is
    ``session``, ``opener`` or ``client`` (``self._session``, ``http_session``,
    ``self.http.session``). Only the object's own last word counts: on
    ``self._session.headers`` it is ``headers``, and a ``.get`` there is a lookup."""
    return _last_word_names_it(node, imported_as, TRANSPORT_WORD)


def _names_a_session(node: ast.AST, imported_as: dict) -> bool:
    """Whether the object asked to ``send`` is a session: an HTTP library or a name it was
    imported as (``requests``), or something whose own last word is ``session`` or ``opener``
    (``self._session``). A ``*_client`` is not read as one: clients of other kinds send too."""
    return _last_word_names_it(node, imported_as, SESSION_WORD)


def _last_word_names_it(node: ast.AST, imported_as: dict, last_word: re.Pattern) -> bool:
    """The object is an HTTP library or a name one was imported as, or its own last word —
    the attribute nearest the call, or the name itself when it has no attribute — matches
    ``last_word``. A word further up the chain (``self._session.headers``) does not count."""
    root, names = _name_parts(node)
    if root in HTTP_LIBRARIES or root in imported_as:
        return True
    return bool(last_word.search(names[0] if names else root))


def _way_of(call: ast.Call, imported_as: dict):
    """How a call might reach a transport, or None if it cannot. A transport is whatever
    is named like one (``requests``, ``session``, ``opener``…), is made by a constructor
    named like one, or is asked to ``urlopen``; ``d.get("data")`` on anything else is a
    lookup."""
    target = call.func
    if isinstance(target, ast.Attribute):
        if target.attr == "urlopen":
            return "urlopen"
        if target.attr in CONSTRUCTORS and not isinstance(target.value, ast.Call):
            return target.attr if _names_a_transport(target.value, imported_as) else None  # httpx.Client()
        if target.attr not in WAYS and target.attr != SESSION_WAY:
            return None
        if isinstance(target.value, ast.Call):  # made on the spot: requests.Session().get(url)
            made_by = target.value.func
            named = made_by.attr if isinstance(made_by, ast.Attribute) else getattr(made_by, "id", "")
            return target.attr if named in imported_as or named in MAKES_A_TRANSPORT else None
        names_it = _names_a_session if target.attr == SESSION_WAY else _names_a_transport
        return target.attr if names_it(target.value, imported_as) else None
    if isinstance(target, ast.Name):
        if target.id == "getattr":
            return _getattr_way(call, imported_as)  # a transport's method fetched by name
        if target.id in imported_as:
            return imported_as[target.id]
        return target.id if target.id in WAYS - {"open"} else None
    return None


def _getattr_way(getattr_call: ast.Call, imported_as: dict):
    """A transport's method fetched by name — ``getattr(requests, "get")``,
    ``getattr(session, "send")`` — called on the spot or bound to a name first: no
    difference."""
    args = getattr_call.args
    wanted = args[1] if len(args) >= 2 else None
    if (
        isinstance(wanted, ast.Constant) and isinstance(wanted.value, str)
        and (wanted.value in WAYS - {"open"} or wanted.value == SESSION_WAY)
        and (_names_a_session if wanted.value == SESSION_WAY else _names_a_transport)(args[0], imported_as)
    ):
        return wanted.value
    return None


def _is_a_cast(func: ast.AST) -> bool:
    """``cast(...)`` — ``typing.cast``, or ``cast`` imported from ``typing``."""
    return (isinstance(func, ast.Name) and func.id == "cast") or (isinstance(func, ast.Attribute) and func.attr == "cast")


def _names_a_class(tree: ast.AST) -> set:
    """Attribute nodes that only name a class: in an annotation, as the class argument of
    ``isinstance``/``issubclass``, as a base class, in a comparison (``type(s) is
    requests.Session``), as the class ``typing.cast`` asks for. ``s: requests.Session`` says
    what ``s`` is; it sends nothing."""
    named: set = set()
    for node in ast.walk(tree):
        annotations = []
        if isinstance(node, ast.arg):
            annotations.append(node.annotation)
        if isinstance(node, ast.AnnAssign):
            annotations.append(node.annotation)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            annotations.append(node.returns)
        for annotation in annotations:
            if annotation is not None:
                named.update(ast.walk(annotation))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"isinstance", "issubclass"}:
            for cls in node.args[1:]:
                named.update(ast.walk(cls))
        if isinstance(node, ast.ClassDef):  # class Only(requests.Session): names its base
            for base in node.bases + [keyword.value for keyword in node.keywords]:
                named.update(ast.walk(base))
        if isinstance(node, ast.Call) and _is_a_cast(node.func):  # typing.cast(requests.Session, s)
            named.update(ast.walk(node.args[0]) if node.args else [])
        if isinstance(node, ast.Compare):  # type(s) is requests.Session
            for side in [node.left, *node.comparators]:
                named.update(a for a in ast.walk(side) if isinstance(a, ast.Attribute) and a.attr in CLASSES)
    return named


def _akshare_call(call: ast.Call, aliases: set, functions: dict):
    """``akshare.<function>`` when the call is to an AKShare function, else None."""
    target = call.func
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id in aliases:
        return f"akshare.{target.attr}"
    if isinstance(target, ast.Name) and target.id in functions:
        return f"akshare.{functions[target.id]}"
    return None


def _url_argument(call: ast.Call):
    """The argument a request is sent to: the first, unless an HTTP method comes first."""
    args = list(call.args)
    if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str) and args[0].value.upper() in HTTP_METHODS:
        args = args[1:]
    return args[0] if args else None


def _requests_made(tree: ast.AST) -> tuple[list, dict]:
    """([(function, way, url)] for every call outside the entry that can reach a transport
    and every transport method named there without being called, {function: calls of
    `_em_get`}). A call's url is the constant it is given — when that looks like a URL — or
    the constant last assigned to that name above the call (in the function, or at module
    level); None when neither is found, and for a method that is only named."""
    imported_as = _imported_as(tree)
    akshare_aliases, akshare_functions = _akshare_names(tree)
    class_only = _names_a_class(tree)
    made: list = []
    entry: dict[str, int] = {}
    constants: dict[tuple[str, str], list[tuple[int, str]]] = {}

    def constant(node, function):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "://" in node.value:
            return node.value
        if isinstance(node, ast.Name):
            assigned = constants.get((function, node.id)) or constants.get(("<module>", node.id)) or []
            above = [value for line, value in assigned if line < node.lineno]
            if above:
                return above[-1]
        return None

    def visit(node, function, callee=None):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    constants.setdefault((function, target.id), []).append((node.lineno, node.value.value))
        if isinstance(node, ast.Call):
            if function != "_em_get":  # inside the entry the transport is called, as it should be
                way = _way_of(node, imported_as) or _akshare_call(node, akshare_aliases, akshare_functions)
                if way:
                    made.append((function, way, constant(_url_argument(node), function)))
            if isinstance(node.func, ast.Name) and node.func.id == "_em_get":
                entry[function] = entry.get(function, 0) + 1
            for child in ast.iter_child_nodes(node):
                visit(child, function, node.func if child is node.func else None)
            return
        if (
            function != "_em_get"
            and node is not callee  # the method a call is made through was read with the call
            and isinstance(node, ast.Attribute)
            and isinstance(node.ctx, ast.Load)
            and node not in class_only
            and (node.attr in WAYS or node.attr == SESSION_WAY)
            and (node.attr != SESSION_WAY or _names_a_session(node.value, imported_as))
            and not (isinstance(node.value, ast.Name) and (node.value.id, node.attr) in MODULE_PATHS)
            and _names_a_transport(node.value, imported_as)
        ):
            made.append((function, node.attr, None))  # a transport's method, named for something else to call
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(tree, "<module>")
    return made, entry


def _function_source(tree: ast.AST, name: str) -> str:
    lines = PROVIDER_FILE.read_text(encoding="utf-8").splitlines(keepends=True)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return "".join(lines[node.lineno - 1: node.end_lineno])
    raise AssertionError(f"no function {name}")


def test_nothing_reaches_a_transport_outside_the_entry_but_the_listed_requests():
    tree = ast.parse(PROVIDER_FILE.read_text(encoding="utf-8"))

    made, _ = _requests_made(tree)

    assert sorted(made, key=repr) == sorted(OUTSIDE_THE_ENTRY, key=repr)
    assert "https://qt.gtimg.cn/q=" in _function_source(tree, "_tencent_quote")
    assert "stock_profile_cninfo(" in _function_source(tree, "_cninfo_profile")


def test_every_eastmoney_function_sends_through_the_entry():
    _, entry = _requests_made(ast.parse(PROVIDER_FILE.read_text(encoding="utf-8")))

    assert entry == ENTRY_CALLS


SENDING = [
    ("import requests\n\ndef fetch(url):\n    r = requests.get(url)\n", [("fetch", "get", None)]),
    ("def fetch(url):\n    r = session.get(url)\n", [("fetch", "get", None)]),
    ("import requests\n\ndef fetch(url):\n    r = requests.Session().get(url)\n", [("fetch", "get", None), ("fetch", "Session", None)]),
    ("import requests\n\ndef fetch(url):\n    r = requests.request('GET', url)\n", [("fetch", "request", None)]),
    ("import requests\n\ndef fetch(url):\n    r = getattr(requests, 'get')(url)\n", [("fetch", "get", None)]),
    ("import requests\n\ndef fetch(url):\n    r = getattr(requests.session, 'request')('GET', url)\n", [("fetch", "request", None), ("fetch", "session", None)]),
    ("from requests import get\n\ndef fetch(url):\n    r = get(url)\n", [("fetch", "get", None)]),
    ("from requests import get as _get\n\ndef fetch(url):\n    r = _get(url)\n", [("fetch", "get", None)]),
    ("import requests as rq\n\ndef fetch(url):\n    r = rq.get(url)\n", [("fetch", "get", None)]),
    ("from requests import Session\n\ndef fetch(url):\n    r = Session().get(url)\n", [("fetch", "get", None), ("fetch", "Session", None)]),
    ("from requests import Session as S\n\ndef fetch(url):\n    r = S().get(url)\n", [("fetch", "get", None), ("fetch", "Session", None)]),
    ("import requests\n\ndef fetch(url):\n    s = requests.Session()\n    return s\n", [("fetch", "Session", None)]),
    ("def fetch(self, url):\n    r = self.session.post(url, data=payload)\n", [("fetch", "post", None)]),
    ("def fetch(self, url):\n    r = self._session.get(url)\n", [("fetch", "get", None)]),
    ("def fetch(url):\n    r = http_session.get(url)\n", [("fetch", "get", None)]),
    ("def fetch(self, url):\n    r = self._opener.open(url)\n", [("fetch", "open", None)]),
    ("def fetch(url):\n    r = opener.open(url)\n", [("fetch", "open", None)]),
    ("import urllib.request\n\ndef fetch(url):\n    r = urllib.request.urlopen(url)\n", [("fetch", "urlopen", None)]),
    ("import urllib.request\n\ndef fetch(url):\n    r = urllib.request.build_opener().open(url)\n", [("fetch", "open", None), ("fetch", "build_opener", None)]),
    ("from urllib.request import urlopen as uo\n\ndef fetch(url):\n    r = uo(url)\n", [("fetch", "urlopen", None)]),
    ("import httpx\n\ndef fetch(url):\n    r = httpx.get(url)\n", [("fetch", "get", None)]),
    ("import httpx\n\ndef fetch(url):\n    r = httpx.Client().get(url)\n", [("fetch", "get", None), ("fetch", "Client", None)]),
    ("import urllib3\n\ndef fetch(url):\n    r = urllib3.PoolManager().request('GET', url)\n", [("fetch", "request", None), ("fetch", "PoolManager", None)]),
    ("import http.client\n\ndef fetch(url):\n    r = http.client.HTTPConnection('x.cn').request('GET', url)\n", [("fetch", "request", None), ("fetch", "HTTPConnection", None)]),
    ("import functools, requests\n\ndef fetch(url):\n    r = functools.partial(requests.get)(url)\n", [("fetch", "get", None)]),
    ("import requests\n\ndef fetch(url):\n    send = requests.get\n    r = send(url)\n", [("fetch", "get", None)]),
    ("import requests\n\ndef fetch(url):\n    r = requests.get.__call__(url)\n", [("fetch", "get", None)]),
    ("def fetch(session, url):\n    probe = session.get\n    r = probe(url)\n", [("fetch", "get", None)]),
    ("import akshare as ak\n\ndef fetch():\n    df = ak.stock_zt_pool_em(date='20261218')\n", [("fetch", "akshare.stock_zt_pool_em", None)]),
    ("import akshare as aks\n\ndef fetch():\n    df = aks.stock_zt_pool_em(date='20261218')\n", [("fetch", "akshare.stock_zt_pool_em", None)]),
    ("import akshare as ak\n\ndef fetch():\n    df = ak.stock_zh_a_hist(symbol='600519')\n", [("fetch", "akshare.stock_zh_a_hist", None)]),
    ("from akshare import stock_zt_pool_em\n\ndef fetch():\n    df = stock_zt_pool_em(date='20261218')\n", [("fetch", "akshare.stock_zt_pool_em", None)]),
    ("from akshare import stock_zh_a_hist as hist\n\ndef fetch():\n    df = hist(symbol='600519')\n", [("fetch", "akshare.stock_zh_a_hist", None)]),
    ("import requests\n\ndef fetch(p):\n    r = requests.Session().send(p)\n", [("fetch", "send", None), ("fetch", "Session", None)]),
    ("def fetch(session, p):\n    r = session.send(p)\n", [("fetch", "send", None)]),
    ("import requests\n\ndef fetch(url):\n    s = requests.session()\n    return s.get(url)\n", [("fetch", "session", None)]),
    ("import requests\n\ndef fetch(url):\n    fn = getattr(requests, 'get')\n    r = fn(url)\n", [("fetch", "get", None)]),
    ("import httpx\n\nasync def fetch(url):\n    r = await httpx.AsyncClient().get(url)\n", [("fetch", "get", None), ("fetch", "AsyncClient", None)]),
    ("import requests\n\ndef fetch(p):\n    fn = getattr(requests, 'send')\n    r = fn(p)\n", [("fetch", "send", None)]),
    # a session's send, named without being called
    ("def fetch(session, p):\n    probe = session.send\n    return probe(p)\n", [("fetch", "send", None)]),
    ("import functools\n\ndef fetch(session, p):\n    sender = functools.partial(session.send)\n    return sender(p)\n", [("fetch", "send", None)]),
    ("def fetch(self, p):\n    handler = self._session.send\n    return handler(p)\n", [("fetch", "send", None)]),
    # a constructor imported under another name
    ("import http.client\nfrom http.client import HTTPConnection as HC\n\ndef fetch(url):\n    r = HC('x.cn').request('GET', url)\n", [("fetch", "request", None), ("fetch", "HTTPConnection", None)]),
    ("from urllib.request import build_opener as bo\n\ndef fetch(url):\n    r = bo().open(url)\n", [("fetch", "open", None), ("fetch", "build_opener", None)]),
    # a transport made and kept under a name that says nothing: the making is read
    ("import httpx\n\ndef fetch(url):\n    c = httpx.Client()\n    return c.get(url)\n", [("fetch", "Client", None)]),
    ("import aiohttp\n\nasync def fetch(url):\n    c = aiohttp.ClientSession()\n    r = await c.get(url)\n", [("fetch", "ClientSession", None)]),
    ("import urllib.request\n\ndef fetch(url):\n    o = urllib.request.build_opener()\n    r = o.open(url)\n", [("fetch", "build_opener", None)]),
    # an HTTPS connection made by hand: the making is read (the request sent on it afterwards
    # is not — KNOWN_NOT_SEEN)
    ("import http.client\n\ndef fetch(url):\n    conn = http.client.HTTPSConnection('x.cn')\n    r = conn.request('GET', url)\n", [("fetch", "HTTPSConnection", None)]),
    # send on an opener, named like one
    ("def fetch(p):\n    r = opener.send(p)\n", [("fetch", "send", None)]),
    ("def fetch(self, p):\n    r = self._opener.send(p)\n", [("fetch", "send", None)]),
    # a transport by the last word of the chain, whatever comes before it
    ("def fetch(self, url):\n    r = self.http.session.get(url)\n", [("fetch", "get", None)]),
    ("def fetch(ctx, url):\n    r = ctx.pool.opener.open(url)\n", [("fetch", "open", None)]),
]


@pytest.mark.parametrize("source, expected", SENDING, ids=[str(index) for index in range(len(SENDING))])
def test_the_reader_sees_every_way_of_sending_a_request(source, expected):
    made, _ = _requests_made(ast.parse(source))

    assert made == expected


NOT_SENDING = [
    "def read(path):\n    data = open(path)\n",  # the builtin
    "def read(answer):\n    rows = answer.get('data', {})\n",
    "def read(r):\n    body = r.json().get('data', {})\n",
    "def read(response):\n    after = response.headers.get('Retry-After')\n",
    "def read(df):\n    top = df.head()\n",
    "def read(path):\n    import zipfile\n    page = zipfile.ZipFile(path).open('a.txt')\n",
    "def read(url):\n    req = requests.Request(url)\n    error = requests.HTTPError('refused')\n",
    "def read(url):\n    r = _em_get(url)\n",
    # names that hold a transport word somewhere else than at the end (the second review of
    # the parent card: these four used to be read as requests)
    "def read(headers):\n    ua = http_headers.get('User-Agent')\n",
    "def read(params):\n    cb = request_params.get('cb')\n",
    "def read(info):\n    a = client_info.get('a')\n",
    "def read(opts):\n    a = urllib_opts.get('a')\n",
    "def read(state):\n    a = session_state.get('x')\n",
    "def read(ids):\n    a = client_ids.get('600519')\n",
    "def read(status):\n    code = http_status.get('code')\n",
    # getattr on whatever, not on a transport
    "def read(d):\n    a = getattr(d, 'get')('data')\n",
    "def read(obj):\n    a = getattr(payload, 'post', None)\n",
    # a helper called send: a name a call is made through, not a transport's method
    "def read(send, url):\n    return send(url)\n",
    # a transport's class named as a type says what a thing is; it sends nothing (a session
    # called through a name that only its type says is a session is not seen: KNOWN_NOT_SEEN)
    "import requests\n\ndef make(s: requests.Session):\n    return s\n",
    "import requests\n\ndef check(s):\n    return isinstance(s, requests.Session)\n",
    "import requests\n\ndef check(s):\n    return issubclass(type(s), requests.Session)\n",
    "import requests\n\ndef name() -> requests.Session:\n    return None\n",
    "import requests\n\nx: requests.Session = None\n",
    "import requests\n\nasync def name() -> requests.Session:\n    return None\n",
    # a transport's class named where a class is named: as a base, in a comparison, as the
    # class typing.cast asks for
    "import requests\n\nclass Only(requests.Session):\n    pass\n",
    "import requests\n\ndef check(s):\n    return type(s) is requests.Session\n",
    "import requests\n\ndef check(s):\n    return s.__class__ == requests.Session\n",
    "import typing, requests\n\ndef check(s):\n    return typing.cast(requests.Session, s)\n",
    "from typing import cast\nimport requests\n\ndef check(s):\n    return cast(requests.Session, s)\n",
    # send on a client of another kind: not a session, not read
    "def notify(notify_client, msg):\n    notify_client.send(msg)\n",
    "def notify(self, msg):\n    return self._client.send(msg)\n",
    "def notify(client, msg):\n    sender = client.send\n    return sender(msg)\n",
    "def notify(client, msg):\n    sender = getattr(client, 'send')\n    return sender(msg)\n",
    # a constructor's name on something that is not a transport: a method of another kind
    "def make(self):\n    return self.Client()\n",
    "def make(foo):\n    return foo.Client()\n",
    "def make(a):\n    return a.b.Client()\n",
    # a transport named further up the chain than the object asked: a lookup on something the
    # transport holds, not a request
    "def read(self):\n    ua = self._session.headers.get('User-Agent')\n",
    "def read(session):\n    p = session.proxies.get('http')\n",
    "def read(x):\n    v = x.session.y.get('k')\n",
    # an exception class imported by name from an HTTP library: its name holds a transport
    # word, and it is not a transport
    "from requests.exceptions import ConnectionError\n\ndef fetch(url):\n    try:\n        return _em_get(url)\n    except ConnectionError as error:\n        raise ConnectionError('x')\n",
]


@pytest.mark.parametrize("source", NOT_SENDING, ids=[str(index) for index in range(len(NOT_SENDING))])
def test_the_reader_leaves_alone_what_cannot_send_a_request(source):
    made, _ = _requests_made(ast.parse(source))

    assert made == []


# What the reader does not see, so that the header's claim is checked rather than asserted.
# Each is a way of getting a transport that names it nowhere: a module fetched at run time,
# or a transport held under a name that says nothing — in the code, even where a type
# annotation says it. Take an item off this list when the reader learns to see it.
KNOWN_NOT_SEEN = [
    ("import importlib, requests\n\ndef fetch(url):\n    r = importlib.import_module('requests').get(url)\n", "get"),
    ("import requests\n\ndef fetch(url):\n    r = __import__('requests').get(url)\n", "get"),
    ("import requests\n\ndef fetch(url):\n    s = requests.Session()\n    r = s.get(url)\n", "get"),
    ("import http.client\n\ndef fetch(url):\n    conn = http.client.HTTPConnection('x.cn')\n    r = conn.request('GET', url)\n", "request"),
    ("import requests\n\ndef fetch(s: requests.Session, url: str):\n    return s.get(url)\n", "get"),
    # found by the third review of this card: entry points and constructors the reader does
    # not name, ``open`` fetched by name, a function or method that is itself called
    # ``_em_get``, and what is sent on a transport after the making of it
    ("import httpx\n\ndef fetch(url):\n    with httpx.stream('GET', url) as answer:\n        body = answer.read()\n", "stream"),
    ("import urllib3\n\ndef fetch(url):\n    mgr = urllib3.ProxyManager('https://x.cn:8080')\n    r = mgr.request('GET', url)\n", "ProxyManager"),
    ("import urllib3\n\ndef fetch(url):\n    pool = urllib3.HTTPConnectionPool('x.cn')\n    r = pool.request('GET', url)\n", "HTTPConnectionPool"),
    ("import websocket\n\ndef fetch(url):\n    ws = websocket.create_connection(url)\n", "create_connection"),
    ("def fetch(p):\n    r = getattr(opener, 'open')(p)\n", "open"),
    ("def outer(url):\n    def _em_get(u):\n        return requests.get(u)\n    return _em_get(url)\n", "get"),
    ("class Downloader:\n    def _em_get(self, url):\n        return requests.get(url)\n", "get"),
    ("import httpx\n\ndef fetch(url):\n    c = httpx.Client()\n    return c.get(url)\n", "get"),
]


@pytest.mark.parametrize("source, unseen", KNOWN_NOT_SEEN, ids=[str(index) for index in range(len(KNOWN_NOT_SEEN))])
def test_what_the_reader_does_not_see_is_listed(source, unseen):
    made, _ = _requests_made(ast.parse(source))

    assert [m for m in made if m[1] == unseen] == []


def test_the_reader_reads_the_url_past_an_http_method():
    made, _ = _requests_made(ast.parse("def fetch():\n    r = requests.request('GET', 'https://x.cn/a')\n"))

    assert made == [("fetch", "request", "https://x.cn/a")]
