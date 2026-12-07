"""Where a sleeper's nights come from: Oura, Google Health or Google Fit (picked at setup, one per sleeper)."""
from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from ..const import (
    GOOGLE_FIT_SCOPES,
    GOOGLE_HEALTH_SCOPES,
    OAUTH2_SCOPES,
    PROVIDER_GOOGLE_FIT,
    PROVIDER_GOOGLE_HEALTH,
    PROVIDER_OURA,
)
from .base import AccountNotLinkedError, ProviderAuthError, ProviderError, SleepProvider
from .google_fit import GoogleFitClient
from .google_health import GoogleHealthClient
from .oura import OuraClient

__all__ = [
    "AccountNotLinkedError", "ProviderAuthError", "ProviderError", "SleepProvider", "PROVIDERS", "client_for",
    "is_google", "provider_name", "scopes_for",
]

PROVIDERS = (PROVIDER_OURA, PROVIDER_GOOGLE_HEALTH, PROVIDER_GOOGLE_FIT)
_NAMES = {PROVIDER_OURA: "Oura", PROVIDER_GOOGLE_HEALTH: "Google Health", PROVIDER_GOOGLE_FIT: "Google Fit"}
_SCOPES = {PROVIDER_OURA: OAUTH2_SCOPES, PROVIDER_GOOGLE_HEALTH: GOOGLE_HEALTH_SCOPES,
           PROVIDER_GOOGLE_FIT: GOOGLE_FIT_SCOPES}


def is_google(provider: str) -> bool:
    return provider in (PROVIDER_GOOGLE_HEALTH, PROVIDER_GOOGLE_FIT)


def provider_name(provider: str | None) -> str:
    return _NAMES.get(provider or PROVIDER_OURA, "Oura")


def scopes_for(provider: str) -> list[str]:
    return _SCOPES[provider]


def client_for(hass: HomeAssistant, provider: str | None, session: Any) -> SleepProvider:
    """The client for a sleeper's provider (entries made before there was a choice are Oura)."""
    tz = dt_util.get_default_time_zone()
    if provider == PROVIDER_GOOGLE_HEALTH:
        return GoogleHealthClient(session, tz)
    if provider == PROVIDER_GOOGLE_FIT:
        return GoogleFitClient(session, tz)
    return OuraClient(session)
