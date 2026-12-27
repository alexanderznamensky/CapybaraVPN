"""Constants for the CapybaraVPN integration."""

DOMAIN = "capybaravpn"
PLATFORMS = ["sensor", "binary_sensor"]

BASE_URL = "https://capybara.direct"
CONF_BASE_URL = "base_url"


def get_base_url(entry) -> str:
    """Return the effective URL, including legacy entries without a URL."""
    return entry.options.get(CONF_BASE_URL, entry.data.get(CONF_BASE_URL, BASE_URL))

CONF_SCAN_INTERVAL = "scan_interval_minutes"
DEFAULT_SCAN_INTERVAL_MINUTES = 60
MIN_SCAN_INTERVAL_MINUTES = 5
MAX_SCAN_INTERVAL_MINUTES = 1440
