"""A Google Fit REST API client: sleep sessions, their stages and heart rate, as Oura-shaped documents.

Google Fit's cloud API is being retired: Google stopped new sign-ups in 2024 and supports it only until the end of
2026 (its successor is the Google Health API, providers/google_health.py). It is here for Google Cloud projects that
still have the Fitness API turned on.

A sleep is a session of activity type 72; its stages are the `com.google.sleep.segment` points inside it
(1 awake, 2 asleep, 3 out of bed, 4 light, 5 deep, 6 REM). A session without stages (a phone, an app that only logs
bed and wake times) is one stretch of sleep. Fit has no skin temperature or HRV, so readiness is empty.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from ..const import GOOGLE_FIT_API, GOOGLE_USERINFO
from .base import AWAKE, DEEP, LIGHT, REM, get_json, heart_rate_buckets, night_document

NAME = "Google Fit"
SLEEP_ACTIVITY = "72"
SEGMENTS = "derived:com.google.sleep.segment:com.google.android.gms:merged"
HEART = "derived:com.google.heart_rate.bpm:com.google.android.gms:merge_heart_rate_bpm"
STAGE = {1: AWAKE, 2: LIGHT, 3: AWAKE, 4: LIGHT, 5: DEEP, 6: REM}
STAGED = {4, 5, 6}
CHUNK = dt.timedelta(days=30)  # long ranges are read a month at a time
HR_DAYS = 3  # heart rate only for the newest nights: the plan reads last night's
MAX_PAGES = 50


class GoogleFitClient:
    name = NAME

    def __init__(self, session: OAuth2Session, tz: dt.tzinfo) -> None:
        self._session = session
        self._tz = tz  # Fit stores UTC times only: nights are put in Home Assistant's time zone
        self._hr: dict[tuple[str, int], list[tuple[dt.datetime, float]]] = {}

    def _bounds(self, start: dt.date, end: dt.date) -> tuple[dt.datetime, dt.datetime]:
        """The nights ending from `start` to `end`: from noon the day before start to the end of `end` (local)."""
        lo = dt.datetime.combine(start - dt.timedelta(days=1), dt.time(12), self._tz)
        hi = dt.datetime.combine(end + dt.timedelta(days=1), dt.time(0), self._tz)
        return lo, hi

    async def _sessions(self, lo: dt.datetime, hi: dt.datetime) -> list[dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        a = lo
        while a < hi:
            b = min(hi, a + CHUNK)
            params = {"startTime": _rfc(a), "endTime": _rfc(b), "activityType": SLEEP_ACTIVITY}
            seen = set()
            for _ in range(MAX_PAGES):
                page = await get_json(self._session, GOOGLE_FIT_API + "sessions", params, name=NAME) or {}
                for s in page.get("session") or []:
                    if str(s.get("activityType")) == SLEEP_ACTIVITY and s.get("id") and not s.get("deletedTimeMillis"):
                        out[s["id"]] = s
                nxt = page.get("nextPageToken")
                if not nxt or nxt in seen or not page.get("hasMoreData"):
                    break
                seen.add(nxt)
                params["pageToken"] = nxt
            a = b
        return list(out.values())

    async def _points(self, source: str, lo: dt.datetime, hi: dt.datetime) -> list[dict[str, Any]]:
        """A data source's points from lo to hi (a source the account doesn't have: none)."""
        out: list[dict[str, Any]] = []
        a = lo
        while a < hi:
            b = min(hi, a + CHUNK)
            url = f"{GOOGLE_FIT_API}dataSources/{source}/datasets/{_ns(a)}-{_ns(b)}"
            params: dict[str, str] = {}
            for _ in range(MAX_PAGES):
                page = await get_json(self._session, url, params, name=NAME, missing_ok=True) or {}
                out += page.get("point") or []
                nxt = page.get("nextPageToken")
                if not nxt or nxt == params.get("pageToken"):
                    break
                params["pageToken"] = nxt
            a = b
        return out

    async def sleeps(self, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
        lo, hi = self._bounds(start, end)
        sessions = await self._sessions(lo, hi)
        if not sessions:
            return []
        seg_lo = min(_ms(s["startTimeMillis"], self._tz) for s in sessions)
        seg_hi = max(_ms(s["endTimeMillis"], self._tz) for s in sessions)
        segs = []
        for p in await self._points(SEGMENTS, seg_lo, seg_hi + dt.timedelta(seconds=1)):
            v = (p.get("value") or [{}])[0].get("intVal")
            if v in STAGE and p.get("startTimeNanos") and p.get("endTimeNanos"):
                segs.append((_ns_time(p["startTimeNanos"], self._tz), _ns_time(p["endTimeNanos"], self._tz), int(v)))
        detail_from = end - dt.timedelta(days=HR_DAYS)
        out = []
        for s in sessions:
            a, b = _ms(s["startTimeMillis"], self._tz), _ms(s["endTimeMillis"], self._tz)
            if b <= a:
                continue
            mine = [(max(x, a), min(y, b), v) for x, y, v in segs if y > a and x < b]
            staged = any(v in STAGED for _, _, v in mine)
            segments = [(x, y, STAGE[v]) for x, y, v in mine] or [(a, b, LIGHT)]  # no stages: one stretch of sleep
            heart = await self._heart_rate(s["id"], int(s.get("modifiedTimeMillis") or 0), a, b) \
                if b.date() >= detail_from else None
            out.append(night_document(doc_id=f"fit-{s['id']}", start=a, end=b, segments=segments, staged=staged,
                                      heart_rate=heart))
        return out

    async def _heart_rate(self, key: str, version: int, a: dt.datetime, b: dt.datetime
                          ) -> list[tuple[dt.datetime, float]]:
        if (key, version) in self._hr:
            return self._hr[(key, version)]
        tz = self._tz

        def reading(p: dict[str, Any]) -> tuple[dt.datetime, float] | None:
            v = (p.get("value") or [{}])[0].get("fpVal")
            return (_ns_time(p["startTimeNanos"], tz), float(v)) if isinstance(v, (int, float)) and \
                p.get("startTimeNanos") else None

        readings = await heart_rate_buckets(await self._points(HEART, a, b), reading)
        self._hr = {k: v for k, v in self._hr.items() if k[0] != key}
        self._hr[(key, version)] = readings
        return readings

    async def readiness(self, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
        return []  # Google Fit has no skin temperature or HRV-balance score

    async def user_id(self) -> str:
        """The Google account's id (OpenID `sub`): Fit itself has no account endpoint."""
        data = await get_json(self._session, GOOGLE_USERINFO, name=NAME) or {}
        if not data.get("sub"):
            raise KeyError("sub")
        return f"google_fit-{data['sub']}"


def _rfc(t: dt.datetime) -> str:
    return t.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _ns(t: dt.datetime) -> int:
    return int(t.timestamp()) * 1_000_000_000


def _ms(v: str | int, tz: dt.tzinfo) -> dt.datetime:
    return dt.datetime.fromtimestamp(int(v) / 1000, tz)


def _ns_time(v: str | int, tz: dt.tzinfo) -> dt.datetime:
    return dt.datetime.fromtimestamp(int(v) / 1_000_000_000, tz)
