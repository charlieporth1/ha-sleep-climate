"""Sign-in (OAuth2) through Home Assistant's application credentials: Oura, or Google (Google Health / Google Fit).

Each credential is one OAuth client. A Google OAuth client's id always ends in `.apps.googleusercontent.com`, so a
credential is a Google sign-in when its id does, and an Oura sign-in otherwise; the setup offers only the credentials of
the provider picked."""
from __future__ import annotations

import logging

from aiohttp import ClientResponseError

from homeassistant.components.application_credentials import (
    AuthImplementation,
    AuthorizationServer,
    ClientCredential,
)
from homeassistant.core import HomeAssistant

from .const import (
    GOOGLE_AUTHORIZE,
    GOOGLE_CLIENT_SUFFIX,
    GOOGLE_TOKEN,
    OAUTH2_AUTHORIZE,
    OAUTH2_TOKEN,
    OAUTH2_TOKEN_LEGACY,
)

_LOGGER = logging.getLogger(__name__)


class OuraImplementation(AuthImplementation):
    """Tries Oura's current token endpoint first, then the legacy one.

    The current endpoint goes first because a rejected authorization-code exchange uses up the single-use code; a
    refresh-token retry is always safe."""

    google = False

    async def _token_request(self, data: dict) -> dict:
        try:
            return await super()._token_request(data)
        except ClientResponseError as err:
            if self.token_url == OAUTH2_TOKEN_LEGACY or err.status not in (400, 401):
                raise
            _LOGGER.debug("Oura token endpoint returned %s; retrying the legacy endpoint", err.status)
            self.token_url = OAUTH2_TOKEN_LEGACY
            return await super()._token_request(data)


class GoogleImplementation(AuthImplementation):
    """Google's sign-in (the scopes come from the setup: Google Health's or Google Fit's)."""

    google = True

    @property
    def extra_authorize_data(self) -> dict:
        # offline + consent: Google only hands out a refresh token this way, and without one the sign-in would end
        # within the hour.
        return {**super().extra_authorize_data, "access_type": "offline", "prompt": "consent"}


def is_google_credential(client_id: str) -> bool:
    return client_id.strip().endswith(GOOGLE_CLIENT_SUFFIX)


async def async_get_authorization_server(hass: HomeAssistant) -> AuthorizationServer:
    return AuthorizationServer(authorize_url=OAUTH2_AUTHORIZE, token_url=OAUTH2_TOKEN)


async def async_get_auth_implementation(
    hass: HomeAssistant, auth_domain: str, credential: ClientCredential
) -> AuthImplementation:
    if is_google_credential(credential.client_id):
        return GoogleImplementation(
            hass, auth_domain, credential, AuthorizationServer(authorize_url=GOOGLE_AUTHORIZE, token_url=GOOGLE_TOKEN)
        )
    return OuraImplementation(
        hass, auth_domain, credential, AuthorizationServer(authorize_url=OAUTH2_AUTHORIZE, token_url=OAUTH2_TOKEN)
    )


async def async_get_description_placeholders(hass: HomeAssistant) -> dict[str, str]:
    return {
        "developer_url": "https://developer.ouraring.com/applications",
        "google_console_url": "https://console.cloud.google.com/apis/credentials",
        "redirect_url": "https://my.home-assistant.io/redirect/oauth",
    }
