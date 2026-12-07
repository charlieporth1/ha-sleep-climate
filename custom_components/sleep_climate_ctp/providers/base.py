"""What every sleep-data provider shares: its errors, one GET with the sign-in checked, and the night document.

The planner (engine/planner.py) reads Oura API v2 `sleep` documents. Every other provider turns its own nights into that
same shape here (night_document), so the rules, the AI biorhythm and the saved history work the same whichever tracker
the sleeper wears.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import math
import re
import statistics
from typing import Any, Protocol

from aiohttp import ClientError, ClientResponseError

# The sleep stages, in the letters of Oura's `sleep_phase_5_min`: 1 deep, 2 light, 3 REM, 4 awake.
DEEP, LIGHT, REM, AWAKE = "1", "2", "3", "4"
EPOCH_S = 300
LONG_SLEEP_MIN = 180  # without a main-sleep flag from the provider: a sleep this long (or more) is a night's sleep
HR_BUCKET_S = 300  # the lowest heart rate is the lowest 5-minute average (single readings are too noisy)


class ProviderAuthError(Exception):
    """The sign-in needs renewing."""


class ProviderError(Exception):
    """The provider couldn't be reached or answered with an error."""


class AccountNotLinkedError(ProviderError):
    """Google Health: the Google account isn't linked to Google Health yet (done once in the Google Health app)."""


class SleepProvider(Protocol):
    """What the coordinator and the setup ask of a provider."""

    async def sleeps(self, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
        """Oura-shaped `sleep` documents for the nights ending from start to end."""

    async def readiness(self, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
        """Oura-shaped `daily_readiness` documents (day, temperature_deviation, contributors); [] if there are none."""

    async def user_id(self) -> str:
        """A stable id of the account (one sleeper per account)."""


async def get_json(session: Any, url: str, params: dict[str, str] | None = None, *, name: str,
                   missing_ok: bool = False) -> dict[str, Any] | None:
    """One GET on the OAuth2 session: 401 = sign in again; 403 = sign in again, unless the API isn't turned on in the
    sleeper's Cloud project (then signing in again wouldn't help); 404 with missing_ok = None (no such data)."""
    try:
        resp = await session.async_request("get", url, params=params)
        if resp.status == 404 and missing_ok:
            return None
        if resp.status in (400, 401, 403):
            body = await _body(resp)
            reason = _reason(body)
            if resp.status == 400 and reason == "ACCOUNT_NOT_LINKED":
                raise AccountNotLinkedError(f"{name}: the Google account isn't linked to Google Health yet")
            if resp.status == 403 and reason in ("SERVICE_DISABLED", "accessNotConfigured"):
                raise ProviderError(f"{name}: the API isn't enabled in your Google Cloud project")
            if resp.status in (401, 403):
                raise ProviderAuthError(f"{name} answered {resp.status}" + (f" ({reason})" if reason else ""))
        resp.raise_for_status()
        return await resp.json()
    except ClientResponseError as err:
        raise ProviderError(f"{name} answered {err.status}") from err
    except ClientError as err:
        raise ProviderError(f"{name}: {err}") from err


async def _body(resp: Any) -> Any:
    try:
        return await resp.json(content_type=None)
    except (ClientError, ValueError):
        return None


def _reason(body: Any) -> str | None:
    """The machine-readable reason of a Google error ({"error": {"status", "details": [{"reason"}], "errors": ...}})."""
    err = body.get("error") if isinstance(body, dict) else None
    if not isinstance(err, dict):
        return None
    for d in err.get("details") or []:
        if isinstance(d, dict) and d.get("reason"):
            return str(d["reason"])
    for e in err.get("errors") or []:
        if isinstance(e, dict) and e.get("reason"):
            return str(e["reason"])
    return err.get("status") if isinstance(err.get("status"), str) else None


_FRACTION = re.compile(r"(\.\d{1,6})\d*")


def parse_time(value: str) -> dt.datetime:
    """An RFC 3339 time ("2026-03-01T06:30:00.123456789Z") as an aware datetime (nanoseconds cut to microseconds)."""
    v = _FRACTION.sub(r"\1", value.strip()).replace("Z", "+00:00").replace("z", "+00:00")
    t = dt.datetime.fromisoformat(v)
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def parse_offset(value: str | None) -> dt.timedelta | None:
    """A Google duration ("-28800s") as a timedelta."""
    if not value:
        return None
    try:
        return dt.timedelta(seconds=float(str(value).rstrip("s")))
    except ValueError:
        return None


def night_document(*, doc_id: str, start: dt.datetime, end: dt.datetime,
                   segments: list[tuple[dt.datetime, dt.datetime, str]], staged: bool, main: bool | None = None,
                   heart_rate: list[tuple[dt.datetime, float]] | None = None, hrv: float | None = None) -> dict[str, Any]:
    """One night as an Oura `sleep` document.

    start/end: in bed (aware, in the sleeper's local time: the planner reads clock times off them).
    segments: (from, to, stage letter); time not covered counts as awake.
    staged: the tracker told deep, light and REM apart. A night that only knows asleep/awake keeps its sleep as light
            and says staged=False, so the rules about deep sleep and REM leave it out.
    main: the provider's own "main sleep of the day" flag, if it has one.
    heart_rate: (time, bpm) readings during the night, for the average and the lowest 5-minute average.
    """
    span = max(0.0, (end - start).total_seconds())
    segs = sorted((max(a, start), min(b, end), c) for a, b, c in segments if b > start and a < end)
    phases = []
    j = 0
    for k in range(math.ceil(span / EPOCH_S)):
        mid = start + dt.timedelta(seconds=k * EPOCH_S + EPOCH_S / 2)
        while j < len(segs) and segs[j][1] <= mid:
            j += 1
        phases.append(segs[j][2] if j < len(segs) and segs[j][0] <= mid else AWAKE)
    secs = dict.fromkeys((DEEP, LIGHT, REM, AWAKE), 0.0)
    for a, b, c in segs:
        secs[c] += (b - a).total_seconds()
    asleep = secs[DEEP] + secs[LIGHT] + secs[REM]
    secs[AWAKE] = max(0.0, span - asleep)  # time in bed not asleep, gaps included
    first = next((a for a, _, c in segs if c != AWAKE), None)
    hr = [v for _, v in heart_rate or [] if v]
    minutes = span / 60
    return {
        "id": doc_id,
        "day": end.date().isoformat(),  # the morning the night ends on, local (as Oura's `day`)
        "type": "long_sleep" if (main if main is not None else minutes >= LONG_SLEEP_MIN) else "sleep",
        "bedtime_start": start.isoformat(), "bedtime_end": end.isoformat(),
        "sleep_phase_5_min": "".join(phases),
        "latency": round((first - start).total_seconds()) if first else None,
        "deep_sleep_duration": round(secs[DEEP]) if staged else None,
        "rem_sleep_duration": round(secs[REM]) if staged else None,
        "awake_time": round(secs[AWAKE]), "total_sleep_duration": round(asleep),
        "efficiency": round(100 * asleep / span) if span else None,
        "average_heart_rate": round(statistics.fmean(hr), 1) if hr else None,
        "lowest_heart_rate": _lowest(heart_rate or [], start),
        "average_hrv": round(hrv) if hrv is not None else None,
        "staged": staged,
    }


async def heart_rate_buckets(raw: list[Any], parse: Any) -> list[tuple[dt.datetime, float]]:
    """A night's heart-rate readings as 5-minute averages, worked out in a worker thread.

    Google stores heart rate as often as once a second (about 28,800 readings a night): parsing that on Home
    Assistant's event loop froze all of Home Assistant for a minute or more. parse(item) -> (aware datetime, bpm) or
    None. The averages give the same night average and lowest 5-minute value the planner reads, at ~100 values a
    night."""
    return await asyncio.get_running_loop().run_in_executor(None, _buckets, raw, parse)


def _buckets(raw: list[Any], parse: Any) -> list[tuple[dt.datetime, float]]:
    sums: dict[int, list[float]] = {}
    for item in raw:
        try:
            got = parse(item)
        except (TypeError, ValueError, KeyError):
            continue
        if got and got[1]:
            b = sums.setdefault(int(got[0].timestamp() // HR_BUCKET_S), [0.0, 0])
            b[0] += got[1]
            b[1] += 1
    return [(dt.datetime.fromtimestamp(k * HR_BUCKET_S, dt.UTC), s / n) for k, (s, n) in sorted(sums.items())]


def _lowest(readings: list[tuple[dt.datetime, float]], start: dt.datetime) -> int | None:
    buckets: dict[int, list[float]] = {}
    for t, v in readings:
        if v:
            buckets.setdefault(int((t - start).total_seconds() // HR_BUCKET_S), []).append(v)
    return round(min(statistics.fmean(b) for b in buckets.values())) if buckets else None


def date_dict(d: dict[str, Any] | None) -> str | None:
    """A Google date ({"year", "month", "day"}) as "YYYY-MM-DD"."""
    try:
        return dt.date(int(d["year"]), int(d["month"]), int(d["day"])).isoformat()  # type: ignore[index]
    except (TypeError, KeyError, ValueError):
        return None
