"""onchain-paper on 2026-12-01: Jupiter's /price/v3 answered HTTP 429 while onchain-meme's run of 04:16:01 to
04:16:21 held the shared keyless quota; the client gave up after 1, 2 and 4 s (the run's whole 7 s) and
onchain-sol-book was blocked. The daily and hourly runs now wait it out (book.PatientJupiter)."""

import json
import random

import pytest

from lab.onchain import book as B
from lab.onchain import jupiter as J
from lab.onchain import mints as M

START = 1_796_098_574.0          # 2026-12-01 04:16:14 UTC, onchain-paper's start


class Burst:
    """Jupiter's keyless tier while another job spends the quota: 429 without a header until `until` s after the
    start, then the prices."""

    def __init__(self, until: float):
        self.t, self.until, self.calls, self.slept = START, START + until, 0, []

    def fetch(self, url, timeout):
        self.calls += 1
        if self.t < self.until:
            return 429, {}, b'{"message":"Too many requests"}'
        return 200, {}, json.dumps({M.USDC.mint: {"usdPrice": 1.0}, M.SOL.mint: {"usdPrice": 150.0}}).encode()

    def sleep(self, s):
        self.slept.append(s)
        self.t += s

    def clock(self):
        return self.t


def test_the_old_client_gives_up_inside_a_meme_run_as_on_2026_12_01():
    net = Burst(until=7.5)            # 04:16:14 to 04:16:21: the rest of onchain-meme's run
    c = J.Jupiter(fetch=net.fetch, sleep=net.sleep, clock=net.clock)
    with pytest.raises(J.QuoteError, match="gave up after 4 tries .*HTTP 429"):
        c.prices([M.USDC.mint, M.SOL.mint])
    assert [w for w in net.slept if w >= 1] == [1.0, 2.0, 4.0]   # and the pacing's 0.1 s: the failed run's 7 s
    assert sum(net.slept) == pytest.approx(7.1)


@pytest.mark.parametrize("until", [7.5, 20.0, 60.0])
def test_the_patient_client_waits_out_a_meme_run_and_a_whole_minute_of_429(until):
    net = Burst(until)
    c = B.PatientJupiter(fetch=net.fetch, sleep=net.sleep, clock=net.clock, rng=random.Random(1))
    got = c.prices([M.USDC.mint, M.SOL.mint])
    assert got == {M.USDC.mint: 1.0, M.SOL.mint: 150.0}
    assert net.t - START >= until


def test_the_patient_waits_grow_with_jitter_and_still_give_up():
    net = Burst(until=10_000.0)       # Jupiter down for good: the run still fails, nothing booked
    c = B.PatientJupiter(fetch=net.fetch, sleep=net.sleep, clock=net.clock, rng=random.Random(7))
    with pytest.raises(J.QuoteError, match="gave up after 6 tries"):
        c.prices([M.USDC.mint])
    waits = net.slept
    assert len(waits) == B.PATIENT_RETRIES
    for w, base in zip(waits, (5.0, 10.0, 20.0, 40.0, 40.0)):
        assert base <= w <= 1.5 * base
    assert 115.0 <= sum(waits) <= 172.5                     # about 2 to 3 minutes, inside the job's 20 minutes
    other = B.PatientJupiter(rng=random.Random(8))
    assert [other._wait_for({}, a) for a in range(5)] != waits   # two jobs do not come back together


def test_the_patient_client_keeps_a_longer_wait_jupiter_asks_for():
    c = B.PatientJupiter(rng=random.Random(1), clock=lambda: START)
    assert c._wait_for({"Retry-After": "25"}, 0) == 25.0
    assert c._wait_for({"x-ratelimit-reset": str(int(START + 30))}, 0) == pytest.approx(30.0)
    assert 5.0 <= c._wait_for({"Retry-After": "1"}, 0) <= 7.5   # never shorter than its own backoff


def test_a_bad_request_still_fails_at_once():
    calls = []

    def fetch(url, timeout):
        calls.append(url)
        return 400, {}, b"bad mint"
    c = B.PatientJupiter(fetch=fetch, sleep=lambda s: None)
    with pytest.raises(J.QuoteError, match="HTTP 400"):
        c.prices([M.USDC.mint])
    assert len(calls) == 1


def test_the_daily_and_hourly_runs_use_the_patient_client(monkeypatch):
    seen = []

    def step(client, **kw):
        seen.append(type(client))
        return {"date": "2026-12-01"}

    def mark_only(client, name=None, **kw):
        seen.append(type(client))
        return None
    monkeypatch.setattr(B, "step", step)
    monkeypatch.setattr(B, "mark_only", mark_only)
    assert B.main([]) == 0 and B.main(["--mark"]) == 0
    assert seen and all(t is B.PatientJupiter for t in seen)
