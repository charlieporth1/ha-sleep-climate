"""A Google Health API (v4) client: sleep stages, heart rate, HRV and skin temperature, as Oura-shaped documents.

Google Health (the successor of the Fitbit Web API and of Google Fit's cloud API) holds the nights of Fitbit and Pixel
Watch wearers. Sleep is read with `dataPoints:reconcile`, which merges overlapping records from several sources (`list`
can count a night twice). See https://developers.google.com/health.
"""
from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from ..const import GOOGLE_HEALTH_API
from .base import (
    AWAKE,
    DEEP,
    LIGHT,
    REM,
    date_dict,
    get_json,
    heart_rate_buckets,
    night_document,
    parse_offset,
    parse_time,
)

_LOGGER = logging.getLogger(__name__)
NAME = "Google Health"
STAGE = {"DEEP": DEEP, "LIGHT": LIGHT, "REM": REM, "AWAKE": AWAKE, "ASLEEP": LIGHT, "RESTLESS": AWAKE}
STAGED = {"DEEP", "LIGHT", "REM"}
SLEEP_PAGE = "25"  # the most Google Health returns per page for sleep
SAMPLE_PAGE = "10000"
DETAIL_DAYS = 16  # daily HRV is read for the nights this recent (what the plan and the AI look at)
HR_DAYS = 3  # heart rate (up to one reading a second) only for the newest nights: the plan reads last night's
MAX_PAGES = 200


class GoogleHealthClient:
    name = NAME

    def __init__(self, session: OAuth2Session, tz: dt.tzinfo) -> None:
        self._session = session
        self._tz = tz  # for a time stored without its UTC offset: Home Assistant's time zone
        # A night's heart rate, read once: by data point name and its update time (an edited night is read again).
        self._hr: dict[tuple[str, str], list[tuple[dt.datetime, float]]] = {}

    async def _pages(self, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        params = dict(params)
        for _ in range(MAX_PAGES):
            page = await get_json(self._session, GOOGLE_HEALTH_API + path, params, name=NAME) or {}
            out += page.get("dataPoints") or []
            nxt = page.get("nextPageToken")
            if not nxt:
                break
            params["pageToken"] = nxt
        return out

    async def _daily(self, path: str, field: str, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
        """A daily data type's records from start to end (end not included)."""
        f = f'{field}.date >= "{start.isoformat()}" AND {field}.date < "{end.isoformat()}"'
        points = await self._pages(f"dataTypes/{path}/dataPoints", {"filter": f, "pageSize": SAMPLE_PAGE})
        _LOGGER.debug("%s %s..%s: %d points%s", path, start, end, len(points),
                      f" (first: {sorted(points[0])})" if points else "")
        return points

    async def sleeps(self, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
        f = (f'sleep.interval.civil_end_time >= "{start.isoformat()}" '
             f'AND sleep.interval.civil_end_time < "{(end + dt.timedelta(days=1)).isoformat()}"')
        points = await self._pages("dataTypes/sleep/dataPoints:reconcile", {"filter": f, "pageSize": SLEEP_PAGE})
        _LOGGER.debug("sleep %s..%s: %d nights", start, end, len(points))
        detail_from = end - dt.timedelta(days=DETAIL_DAYS)
        hrv: dict[str, float] = {}
        for p in await self._daily("daily-heart-rate-variability", "daily_heart_rate_variability",
                                   max(start, detail_from), end + dt.timedelta(days=1)):
            d = p.get("dailyHeartRateVariability") or {}
            day, v = date_dict(d.get("date")), d.get("averageHeartRateVariabilityMilliseconds")
            if day and isinstance(v, (int, float)):
                hrv[day] = float(v)
        out = []
        for p in points:
            night = await self._night(p, detail_from, hrv)
            if night:
                out.append(night)
        return out

    async def _night(self, p: dict[str, Any], detail_from: dt.date, hrv: dict[str, float]) -> dict[str, Any] | None:
        s = p.get("sleep") or {}
        iv = s.get("interval") or {}
        if not iv.get("startTime") or not iv.get("endTime"):
            return None
        meta = s.get("metadata") or {}
        if meta.get("nap"):
            main: bool | None = False
        else:
            main = meta.get("mainSleep", meta.get("main"))
        start = _local(iv["startTime"], iv.get("startUtcOffset"), self._tz)
        end = _local(iv["endTime"], iv.get("endUtcOffset"), self._tz)
        tz = end.tzinfo
        segments, staged = [], s.get("type") == "STAGES"
        for st in s.get("stages") or []:
            code = STAGE.get(st.get("type") or "")
            if not code or not st.get("startTime") or not st.get("endTime"):
                continue
            staged = staged or st["type"] in STAGED
            segments.append((parse_time(st["startTime"]).astimezone(tz), parse_time(st["endTime"]).astimezone(tz), code))
        doc_id = p.get("dataPointName") or p.get("name") or f"gh-{start.isoformat()}"
        heart = None
        if end.date() >= detail_from + dt.timedelta(days=DETAIL_DAYS - HR_DAYS):
            heart = await self._heart_rate(doc_id, s.get("updateTime") or "", start, end)
        return night_document(doc_id=doc_id, start=start, end=end, segments=segments, staged=staged,
                              main=bool(main) if main is not None else None, heart_rate=heart,
                              hrv=hrv.get(end.date().isoformat()))

    async def _heart_rate(self, key: str, version: str, start: dt.datetime, end: dt.datetime
                          ) -> list[tuple[dt.datetime, float]]:
        if (key, version) in self._hr:
            return self._hr[(key, version)]
        utc = lambda t: t.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        f = (f'heart_rate.sample_time.physical_time >= "{utc(start)}" '
             f'AND heart_rate.sample_time.physical_time < "{utc(end)}"')
        raw = await self._pages("dataTypes/heart-rate/dataPoints", {"filter": f, "pageSize": SAMPLE_PAGE})
        readings = await heart_rate_buckets(raw, _heart_reading)
        _LOGGER.debug("heart-rate %s..%s: %d readings -> %d 5-minute averages%s", start, end, len(raw), len(readings),
                      f" (first: {sorted(raw[0])})" if raw else "")
        self._hr = {k: v for k, v in self._hr.items() if k[0] != key}
        self._hr[(key, version)] = readings
        return readings

    async def readiness(self, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
        """Skin temperature against the sleeper's baseline, per night (Fitbit and Pixel Watch measure it in sleep).

        Google Health has no readiness score or HRV-balance score like Oura's, so the rule that answers those stays
        quiet; the skin temperature rule works as with Oura."""
        out = []
        for p in await self._daily("daily-sleep-temperature-derivations", "daily_sleep_temperature_derivations",
                                   start, end + dt.timedelta(days=1)):
            d = p.get("dailySleepTemperatureDerivations") or {}
            day, night, base = date_dict(d.get("date")), d.get("nightlyTemperatureCelsius"), d.get("baselineTemperatureCelsius")
            if not day or not isinstance(night, (int, float)) or not isinstance(base, (int, float)):
                continue
            out.append({"day": day, "temperature_deviation": round(night - base, 2), "temperature_trend_deviation": None,
                        "score": None, "contributors": {}})
        return out

    async def user_id(self) -> str:
        data = await get_json(self._session, GOOGLE_HEALTH_API + "identity", name=NAME) or {}
        uid = data.get("healthUserId") or data.get("legacyUserId")
        if not uid:
            raise KeyError("healthUserId")
        return f"google_health-{uid}"


def _heart_reading(p: dict[str, Any]) -> tuple[dt.datetime, float] | None:
    h = p.get("heartRate") or {}
    t = (h.get("sampleTime") or {}).get("physicalTime")
    return (parse_time(t), float(h.get("beatsPerMinute"))) if t else None


def _local(value: str, offset: str | None, tz: dt.tzinfo) -> dt.datetime:
    """A time in the sleeper's local time then: the offset Google stored with it, else Home Assistant's time zone."""
    off = parse_offset(offset)
    return parse_time(value).astimezone(dt.timezone(off) if off is not None else tz)
