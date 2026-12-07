"""Google Health and Google Fit nights, turned into the Oura-shaped documents the planner reads."""
from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from custom_components.sleep_climate_ctp.engine import planner, program
from custom_components.sleep_climate_ctp.providers import ProviderAuthError, ProviderError
from custom_components.sleep_climate_ctp.providers.base import AccountNotLinkedError, night_document
from custom_components.sleep_climate_ctp.providers.google_fit import GoogleFitClient
from custom_components.sleep_climate_ctp.providers.google_health import GoogleHealthClient

from .conftest import oura_history

PST = dt.timezone(dt.timedelta(hours=-8))


class FakeResponse:
    def __init__(self, status: int, body: Any) -> None:
        self.status, self._body = status, body

    async def json(self, content_type: str | None = "application/json") -> Any:
        return self._body

    def raise_for_status(self) -> None:
        if self.status >= 400:
            from aiohttp import ClientResponseError

            raise ClientResponseError(None, (), status=self.status)  # type: ignore[arg-type]


class FakeSession:
    """Answers by the first route whose key is in the URL; records every request."""

    def __init__(self, routes: dict[str, Any]) -> None:
        self.routes, self.calls = routes, []

    async def async_request(self, method: str, url: str, params: dict[str, str] | None = None, **_: Any):
        self.calls.append((url, dict(params or {})))
        for key, answer in self.routes.items():
            if key in url:
                if callable(answer):
                    answer = answer(url, params or {})
                return answer if isinstance(answer, FakeResponse) else FakeResponse(200, answer)
        return FakeResponse(404, {})


def t(h: int, m: int = 0, day: int = 18) -> dt.datetime:
    return dt.datetime(2026, 11, day, h, m, tzinfo=PST)


# ---------- the night document ----------
def test_night_document_stages_and_numbers() -> None:
    start, end = t(22, 30, 17), t(6, 30)
    segs = [(start, start + dt.timedelta(minutes=15), "4"),  # 15 min to fall asleep
            (start + dt.timedelta(minutes=15), start + dt.timedelta(minutes=75), "1"),  # 60 min deep
            (start + dt.timedelta(minutes=75), end - dt.timedelta(minutes=60), "2"),
            (end - dt.timedelta(minutes=60), end, "3")]  # 60 min REM
    d = night_document(doc_id="n1", start=start, end=end, segments=segs, staged=True, main=True,
                       heart_rate=[(start + dt.timedelta(minutes=k), 50 + k % 10) for k in range(480)], hrv=41.6)
    assert d["day"] == "2026-11-18" and d["type"] == "long_sleep"
    assert len(d["sleep_phase_5_min"]) == 96 and d["sleep_phase_5_min"][:3] == "444"
    assert d["sleep_phase_5_min"][3:15] == "1" * 12 and d["sleep_phase_5_min"].endswith("3" * 12)
    assert d["latency"] == 15 * 60 and d["deep_sleep_duration"] == 3600 and d["rem_sleep_duration"] == 3600
    assert d["total_sleep_duration"] == 465 * 60 and d["awake_time"] == 15 * 60 and d["efficiency"] == 97
    assert d["average_heart_rate"] == 54.5 and d["lowest_heart_rate"] == 52 and d["average_hrv"] == 42
    # The planner reads it like an Oura night.
    n = planner.night_metrics(d)
    assert n["deep"] == 60 and n["staged"] and n["end_min"] == 6 * 60 + 30


def test_unstaged_night_has_no_deep_sleep_numbers() -> None:
    start, end = t(23, 0, 17), t(7, 0)
    d = night_document(doc_id="c", start=start, end=end, segments=[(start, end, "2")], staged=False)
    assert d["deep_sleep_duration"] is None and d["rem_sleep_duration"] is None and d["staged"] is False
    n = planner.night_metrics(d)
    assert n["deep"] is None and n["rem"] is None and n["total"] == 480


def test_short_sleep_without_a_main_flag_is_a_nap() -> None:
    d = night_document(doc_id="nap", start=t(14), end=t(15), segments=[(t(14), t(15), "2")], staged=False)
    assert d["type"] == "sleep"


def test_unstaged_nights_dont_fire_the_deep_sleep_rule() -> None:
    """A Google night that only knows asleep / awake has no deep sleep to compare: the rule needs staged nights."""
    today = dt.date(2026, 11, 18)
    docs = oura_history(today)
    for d in docs[-3:]:  # the last three nights: asleep / awake only
        d.update(staged=False, deep_sleep_duration=None, rem_sleep_duration=None,
                 sleep_phase_5_min=d["sleep_phase_5_min"].replace("1", "2").replace("3", "2"))
    nights = planner.nights_by_day(docs)
    profile = {"normal": program.preset("warm_air", "°F"), "unit": "°F", "fan_min": 20, "fan_max": 50,
               "mornings": {}, "length": 480}
    p = planner.plan(nights, {}, profile, today)
    assert not any("deep sleep lately" in (c.get("short") or "") for c in p["changes"])
    assert p["facts"]["deep"] is None


# ---------- Google Health ----------
def gh_sleep(name: str, start: str, end: str, stages: list[tuple[str, str, str]], *, kind: str = "STAGES",
             main: bool = True, nap: bool = False) -> dict:
    return {"dataPointName": f"users/me/dataTypes/sleep/dataPoints/{name}", "sleep": {
        "interval": {"startTime": start, "startUtcOffset": "-28800s", "endTime": end, "endUtcOffset": "-28800s"},
        "type": kind, "updateTime": "2026-11-18T15:00:00Z",
        "stages": [{"startTime": a, "endTime": b, "type": s} for a, b, s in stages],
        "metadata": {"mainSleep": main, "nap": nap}}}


GH_NIGHT = gh_sleep("n1", "2026-11-18T06:30:00Z", "2026-11-18T14:30:00.123456789Z", [
    ("2026-11-18T06:30:00Z", "2026-11-18T06:45:00Z", "AWAKE"),
    ("2026-11-18T06:45:00Z", "2026-11-18T08:15:00Z", "DEEP"),
    ("2026-11-18T08:15:00Z", "2026-11-18T13:30:00Z", "LIGHT"),
    ("2026-11-18T13:30:00Z", "2026-11-18T14:30:00Z", "REM"),
])


def gh_routes(**extra: Any) -> dict[str, Any]:
    return {
        "sleep/dataPoints:reconcile": {"dataPoints": [GH_NIGHT, gh_sleep(
            "nap", "2026-11-18T22:00:00Z", "2026-11-18T22:40:00Z",
            [("2026-11-18T22:00:00Z", "2026-11-18T22:40:00Z", "ASLEEP")], kind="CLASSIC", main=False, nap=True)],
            "nextPageToken": ""},
        "daily-heart-rate-variability": {"dataPoints": [{"dailyHeartRateVariability": {
            "date": {"year": 2026, "month": 11, "day": 18}, "averageHeartRateVariabilityMilliseconds": 38.2}}]},
        "heart-rate/dataPoints": {"dataPoints": [
            {"heartRate": {"sampleTime": {"physicalTime": f"2026-11-18T{7 + k // 60:02d}:{k % 60:02d}:00Z"},
                           "beatsPerMinute": str(50 + k % 4)}} for k in range(120)]},
        "daily-sleep-temperature-derivations": {"dataPoints": [{"dailySleepTemperatureDerivations": {
            "date": {"year": 2026, "month": 11, "day": 18}, "nightlyTemperatureCelsius": 34.5,
            "baselineTemperatureCelsius": 33.95}}]},
        "identity": {"name": "users/me/identity", "healthUserId": "111111256096816351"},
        **extra,
    }


async def test_google_health_nights() -> None:
    s = FakeSession(gh_routes())
    c = GoogleHealthClient(s, PST)  # type: ignore[arg-type]
    docs = await c.sleeps(dt.date(2026, 11, 11), dt.date(2026, 11, 19))
    night, nap = docs
    assert night["day"] == "2026-11-18" and night["type"] == "long_sleep" and night["staged"]
    assert night["bedtime_start"] == "2026-11-17T22:30:00-08:00"  # local, from the offset Google stored
    assert night["deep_sleep_duration"] == 90 * 60 and night["latency"] == 15 * 60
    assert night["average_hrv"] == 38 and night["lowest_heart_rate"] is not None
    assert nap["type"] == "sleep" and nap["staged"] is False  # a nap: not a night
    sleep_call = next(p for u, p in s.calls if "reconcile" in u)
    assert sleep_call["pageSize"] == "25"
    assert sleep_call["filter"] == ('sleep.interval.civil_end_time >= "2026-11-11" '
                                    'AND sleep.interval.civil_end_time < "2026-11-20"')
    # A night's heart rate is read once (until Google says the night changed).
    reads = sum("heart-rate/dataPoints" in u for u, _ in s.calls)
    await c.sleeps(dt.date(2026, 11, 11), dt.date(2026, 11, 19))
    assert sum("heart-rate/dataPoints" in u for u, _ in s.calls) == reads
    ready = await c.readiness(dt.date(2026, 11, 11), dt.date(2026, 11, 19))
    assert ready == [{"day": "2026-11-18", "temperature_deviation": 0.55, "temperature_trend_deviation": None,
                      "score": None, "contributors": {}}]
    assert await c.user_id() == "google_health-111111256096816351"


async def test_google_health_pages() -> None:
    def pages(url: str, params: dict) -> dict:
        if params.get("pageToken") == "p2":
            return {"dataPoints": [GH_NIGHT], "nextPageToken": ""}
        return {"dataPoints": [], "nextPageToken": "p2"}

    c = GoogleHealthClient(FakeSession(gh_routes(**{"sleep/dataPoints:reconcile": pages})), PST)  # type: ignore[arg-type]
    assert len(await c.sleeps(dt.date(2026, 11, 11), dt.date(2026, 11, 19))) == 1


async def test_google_health_errors() -> None:
    expired = FakeSession({"": FakeResponse(401, {"error": {"status": "UNAUTHENTICATED"}})})
    with pytest.raises(ProviderAuthError):
        await GoogleHealthClient(expired, PST).sleeps(dt.date(2026, 11, 11), dt.date(2026, 11, 19))  # type: ignore[arg-type]
    unlinked = FakeSession({"identity": FakeResponse(400, {"error": {
        "status": "FAILED_PRECONDITION", "details": [{"reason": "ACCOUNT_NOT_LINKED"}]}})})
    with pytest.raises(AccountNotLinkedError):
        await GoogleHealthClient(unlinked, PST).user_id()  # type: ignore[arg-type]
    # The API not turned on in the Cloud project: signing in again wouldn't help, so it isn't an auth error.
    off = FakeSession({"": FakeResponse(403, {"error": {"status": "PERMISSION_DENIED",
                                                         "details": [{"reason": "SERVICE_DISABLED"}]}})})
    with pytest.raises(ProviderError) as err:
        await GoogleHealthClient(off, PST).sleeps(dt.date(2026, 11, 11), dt.date(2026, 11, 19))  # type: ignore[arg-type]
    assert not isinstance(err.value, ProviderAuthError)


# ---------- Google Fit ----------
def ms(t_: dt.datetime) -> str:
    return str(int(t_.timestamp() * 1000))


def ns(t_: dt.datetime) -> str:
    return str(int(t_.timestamp()) * 1_000_000_000)


def fit_routes(stages: bool = True) -> dict[str, Any]:
    start, end = t(22, 30, 17), t(6, 30)
    sessions = {"session": [
        {"id": "s1", "activityType": 72, "startTimeMillis": ms(start), "endTimeMillis": ms(end),
         "modifiedTimeMillis": "1"},
        {"id": "walk", "activityType": 7, "startTimeMillis": ms(t(9)), "endTimeMillis": ms(t(10))},
    ]}
    seg = [(start, start + dt.timedelta(minutes=20), 1), (start + dt.timedelta(minutes=20), start + dt.timedelta(hours=2), 5),
           (start + dt.timedelta(hours=2), end - dt.timedelta(hours=1), 4), (end - dt.timedelta(hours=1), end, 6)]

    def segments(url: str, params: dict) -> dict:
        return {"point": [{"startTimeNanos": ns(a), "endTimeNanos": ns(b), "value": [{"intVal": v}]}
                          for a, b, v in seg]} if stages else {"point": []}

    return {
        "fitness/v1/users/me/sessions": sessions,
        "com.google.sleep.segment": segments,
        "com.google.heart_rate.bpm": {"point": [
            {"startTimeNanos": ns(start + dt.timedelta(minutes=k)), "endTimeNanos": ns(start + dt.timedelta(minutes=k)),
             "value": [{"fpVal": 52.0 + k % 3}]} for k in range(60)]},
        "openidconnect": {"sub": "1234567890"},
    }


async def test_google_fit_nights() -> None:
    s = FakeSession(fit_routes())
    c = GoogleFitClient(s, PST)  # type: ignore[arg-type]
    (night,) = await c.sleeps(dt.date(2026, 11, 11), dt.date(2026, 11, 19))  # the walk isn't a night
    assert night["day"] == "2026-11-18" and night["type"] == "long_sleep" and night["staged"]
    assert night["bedtime_start"] == "2026-11-17T22:30:00-08:00"
    assert night["latency"] == 20 * 60 and night["deep_sleep_duration"] == 100 * 60
    assert night["rem_sleep_duration"] == 60 * 60 and night["average_heart_rate"] == 53.0
    assert await c.readiness(dt.date(2026, 11, 11), dt.date(2026, 11, 19)) == []
    assert await c.user_id() == "google_fit-1234567890"


async def test_google_fit_session_without_stages() -> None:
    """A phone or an app that only logs bed and wake times: one stretch of sleep, not staged."""
    c = GoogleFitClient(FakeSession(fit_routes(stages=False)), PST)  # type: ignore[arg-type]
    (night,) = await c.sleeps(dt.date(2026, 11, 11), dt.date(2026, 11, 19))
    assert night["staged"] is False and night["deep_sleep_duration"] is None
    assert night["total_sleep_duration"] == 8 * 3600 and set(night["sleep_phase_5_min"]) == {"2"}


async def test_heart_rate_is_only_read_for_the_newest_nights() -> None:
    """Heart rate comes as often as once a second: it is read for the last 3 nights only (it froze Home Assistant
    when 16 nights of per-second readings were parsed at setup)."""
    s = FakeSession(gh_routes())
    c = GoogleHealthClient(s, PST)  # type: ignore[arg-type]
    await c.sleeps(dt.date(2026, 11, 11), dt.date(2026, 11, 29))  # the night of Nov 18 is 11 days old now
    assert not any("heart-rate/dataPoints" in u for u, _ in s.calls)


async def test_heart_rate_buckets_keep_average_and_lowest() -> None:
    from custom_components.sleep_climate_ctp.providers.base import heart_rate_buckets

    start = t(23, 0, 17)
    raw = [(start + dt.timedelta(seconds=k), 50.0 + (k // 300) % 4) for k in range(3600)]  # 1 reading a second
    buckets = await heart_rate_buckets(raw, lambda x: x)
    assert len(buckets) == 12
    d = night_document(doc_id="hr", start=start, end=start + dt.timedelta(hours=1),
                       segments=[(start, start + dt.timedelta(hours=1), "2")], staged=False, heart_rate=buckets)
    assert d["average_heart_rate"] == 51.5 and d["lowest_heart_rate"] == 50
