"""UI configuration flow for CapybaraVPN."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import OptionsFlowWithReload
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD

from .api import CapybaraVPNAuthError, CapybaraVPNClient, CapybaraVPNConnectionError
from .const import (
    BASE_URL,
    CONF_BASE_URL,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
    get_base_url,
)


def _normalize_base_url(value: str) -> str:
    """Accept an HTTPS origin, with an optional trailing slash."""
    value = value.strip()
    if any(c.isspace() or c in "\\?#" or ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Invalid URL")
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.path not in ("", "/")
        or parts.query
        or parts.fragment
        or "%" in parts.netloc
    ):
        raise ValueError("Invalid URL")
    # Accessing port also checks that it is numeric and in range.
    if parts.port == 0:
        raise ValueError("Invalid port")
    return f"https://{parts.netloc.lower()}"


def _current_interval(entry) -> int:
    return int(
        entry.options.get(
            CONF_SCAN_INTERVAL,
            entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES),
        )
    )


def _settings_fields(url: str, interval: int) -> dict[Any, Any]:
    return {
        vol.Required(CONF_BASE_URL, default=url): str,
        vol.Required(CONF_SCAN_INTERVAL, default=interval): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_SCAN_INTERVAL_MINUTES, max=MAX_SCAN_INTERVAL_MINUTES),
        ),
    }


def _setup_schema(
    *,
    email: str | None = None,
    password: str | None = None,
    url: str = BASE_URL,
    interval: int = DEFAULT_SCAN_INTERVAL_MINUTES,
) -> vol.Schema:
    """Schema for initial/reconfigure flows."""
    fields = {
        vol.Required(CONF_EMAIL, default=email if email is not None else vol.UNDEFINED): str,
        vol.Required(CONF_PASSWORD, default=password if password is not None else vol.UNDEFINED): str,
        **_settings_fields(url, interval),
    }
    return vol.Schema(fields)


async def _validate_credentials(
    email: str, password: str, base_url: str
) -> dict[str, Any]:
    """Validate credentials on the selected server."""
    client = CapybaraVPNClient(email=email, password=password, base_url=base_url)
    try:
        await client.login()
        return await client.get_me()
    finally:
        await client.close()


class CapybaraVPNOptionsFlow(OptionsFlowWithReload):
    """Configure URL and polling without recreating the account."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Save settings even if the current API is temporarily unavailable."""
        entry = self.config_entry
        url = get_base_url(entry)
        interval = _current_interval(entry)
        errors: dict[str, str] = {}

        if user_input is not None:
            url = user_input[CONF_BASE_URL]
            interval = int(user_input[CONF_SCAN_INTERVAL])
            try:
                base_url = _normalize_base_url(url)
            except ValueError:
                errors[CONF_BASE_URL] = "invalid_url"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        **entry.options,
                        CONF_BASE_URL: base_url,
                        CONF_SCAN_INTERVAL: interval,
                    },
                )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_settings_fields(url, interval)),
            errors=errors,
        )


class CapybaraVPNConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure CapybaraVPN."""

    VERSION = 2

    @staticmethod
    def async_get_options_flow(config_entry):
        """Return options flow handler."""
        return CapybaraVPNOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle initial setup."""
        errors: dict[str, str] = {}
        email = None
        url = BASE_URL
        interval = DEFAULT_SCAN_INTERVAL_MINUTES

        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            password = user_input[CONF_PASSWORD]
            url = user_input[CONF_BASE_URL]
            interval = int(user_input[CONF_SCAN_INTERVAL])

            try:
                base_url = _normalize_base_url(url)
            except ValueError:
                errors[CONF_BASE_URL] = "invalid_url"
            else:
                await self.async_set_unique_id(email.lower())
                self._abort_if_unique_id_configured()
                try:
                    me = await _validate_credentials(email, password, base_url)
                except CapybaraVPNAuthError:
                    errors["base"] = "invalid_auth"
                except CapybaraVPNConnectionError:
                    errors["base"] = "cannot_connect"
                except Exception:
                    errors["base"] = "unknown"
                else:
                    return self.async_create_entry(
                        title=me.get("email", email),
                        data={
                            CONF_EMAIL: email,
                            CONF_PASSWORD: password,
                            CONF_BASE_URL: base_url,
                            CONF_SCAN_INTERVAL: interval,
                        },
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=_setup_schema(email=email, url=url, interval=interval),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Reconfigure credentials, URL and polling interval."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        email = entry.data[CONF_EMAIL]
        password = entry.data[CONF_PASSWORD]
        url = get_base_url(entry)
        interval = _current_interval(entry)

        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            password = user_input[CONF_PASSWORD]
            url = user_input[CONF_BASE_URL]
            interval = int(user_input[CONF_SCAN_INTERVAL])
            try:
                base_url = _normalize_base_url(url)
            except ValueError:
                errors[CONF_BASE_URL] = "invalid_url"
            else:
                try:
                    me = await _validate_credentials(email, password, base_url)
                except CapybaraVPNAuthError:
                    errors["base"] = "invalid_auth"
                except CapybaraVPNConnectionError:
                    errors["base"] = "cannot_connect"
                except Exception:
                    errors["base"] = "unknown"
                else:
                    await self.async_set_unique_id(email.lower())
                    self._abort_if_unique_id_mismatch(reason="wrong_account")

                    # Keep options in sync so prior options cannot override the
                    # values just saved through reconfigure. No listener is used.
                    self.hass.config_entries.async_update_entry(
                        entry,
                        options={
                            **entry.options,
                            CONF_BASE_URL: base_url,
                            CONF_SCAN_INTERVAL: interval,
                        },
                    )
                    return self.async_update_reload_and_abort(
                        entry,
                        data_updates={
                            CONF_EMAIL: email,
                            CONF_PASSWORD: password,
                            CONF_BASE_URL: base_url,
                            CONF_SCAN_INTERVAL: interval,
                        },
                        title=me.get("email", email),
                    )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_setup_schema(
                email=email, password=password, url=url, interval=interval
            ),
            errors=errors,
        )
