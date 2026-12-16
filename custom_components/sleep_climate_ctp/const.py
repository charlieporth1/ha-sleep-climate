"""Constants for Sleep Climate."""
from __future__ import annotations

from typing import Final

DOMAIN: Final = "sleep_climate_ctp"

OAUTH2_AUTHORIZE: Final = "https://cloud.ouraring.com/oauth/authorize"
# Oura's live token endpoint for apps made in the current developer portal; the older one is kept as a fallback for
# apps from the legacy portal.
OAUTH2_TOKEN: Final = "https://moi.ouraring.com/oauth/v2/ext/oauth-token"
OAUTH2_TOKEN_LEGACY: Final = "https://api.ouraring.com/oauth/token"
OAUTH2_SCOPES: Final = ["personal", "daily"]
OURA_API: Final = "https://api.ouraring.com/v2/usercollection/"

# Where the nights come from, picked at setup (entry data). Entries from before there was a choice are Oura.
CONF_PROVIDER: Final = "provider"
CONF_ACCOUNT: Final = "account"  # the sleep-data account's id (the entry's unique id stays the first one's)
CONF_AI_NIGHTS: Final = "ai_nights"  # recent nights the AI biorhythm reads
AI_NIGHTS_CHOICES: Final = (14, 24, 34)
DEFAULT_AI_NIGHTS: Final = 14
PROVIDER_OURA: Final = "oura"
PROVIDER_GOOGLE_HEALTH: Final = "google_health"
PROVIDER_GOOGLE_FIT: Final = "google_fit"

# Google sign-in (Google Health and Google Fit): one OAuth client in a Google Cloud project.
GOOGLE_AUTHORIZE: Final = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN: Final = "https://oauth2.googleapis.com/token"
GOOGLE_CLIENT_SUFFIX: Final = ".apps.googleusercontent.com"  # every Google OAuth client id ends with this
GOOGLE_HEALTH_API: Final = "https://health.googleapis.com/v4/users/me/"
GOOGLE_HEALTH_SCOPES: Final = [
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly",
]
GOOGLE_FIT_API: Final = "https://www.googleapis.com/fitness/v1/users/me/"
GOOGLE_FIT_SCOPES: Final = [
    "openid",  # the account id (Fit has no account endpoint of its own)
    "https://www.googleapis.com/auth/fitness.sleep.read",
    "https://www.googleapis.com/auth/fitness.heart_rate.read",
]
GOOGLE_USERINFO: Final = "https://openidconnect.googleapis.com/v1/userinfo"

# Options (one config entry = one sleeper: their sleep-tracker account and their side of the bed)
CONF_NAME: Final = "name"
CONF_CLIMATE: Final = "climate_entity"
CONF_PRESET: Final = "preset"
CONF_PROGRAM: Final = "program"
CONF_MY_PROGRAM: Final = "my_program"  # your own biorhythm, kept while the recommended program runs
CONF_PROGRAM_SOURCE: Final = "program_source"  # "recommended" (a PRESET, from the studies) or "mine" (your biorhythm)
CONF_WAKE_RAMP: Final = "wake_ramp"  # [{"temp", "minutes"}, ...]: replaces the before-waking and wake phases
CONF_MORNINGS: Final = "mornings"
CONF_HVAC_MODE: Final = "hvac_mode"
CONF_TEMP_MIN: Final = "temp_min"
CONF_TEMP_MAX: Final = "temp_max"
CONF_FAN_MIN: Final = "fan_min"
CONF_FAN_MAX: Final = "fan_max"
CONF_LENGTH: Final = "length"
CONF_AI_TASK: Final = "ai_task_entity"
CONF_AI_PROGRAM: Final = "ai_program"  # the AI designs the whole night (engine/ai_program.py) instead of the program
CONF_POPUP: Final = "popup"
CONF_POPUP_PEOPLE: Final = "popup_people"
CONF_POPUP_TO: Final = "popup_to"  # "starter" (default) or "people": who sees it when nobody in particular started it
CONF_ROOM_SENSOR: Final = "room_sensor"

RULES: Final = ["best", "usual", "sleep_target", "fixed"]
DEFAULT_LENGTH: Final = 480
DEFAULT_FAN_RANGE: Final = (20, 50)

UPDATE_MINUTES: Final = 30
PLAN_FRESH_HOURS: Final = 3
HISTORY_DAYS: Final = 730  # the best-wake search reads up to 2 years of nights
RECENT_DAYS: Final = 7  # refreshed every update
BASELINE_DAYS: Final = 150  # nights the nightly plan looks at

EVENT_STARTED: Final = f"{DOMAIN}_started"
EVENT_FINISHED: Final = f"{DOMAIN}_finished"
EVENT_NOTE: Final = f"{DOMAIN}_note"
OFF_GRACE_S: Final = 30  # off this long while a program runs = switched off (by hand: the program ends)
MAX_RESUMES: Final = 12  # an automation switching the bed off more often than this in a night ends the program
UNAVAILABLE_WAIT_S: Final = 180
# The switch-off at a program's end failed (the device's cloud or link down): tried again this often, this many times
OFF_RETRY_S: Final = 60
OFF_TRIES: Final = 10
