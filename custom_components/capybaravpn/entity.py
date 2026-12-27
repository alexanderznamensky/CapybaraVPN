"""Base entity classes for CapybaraVPN."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class CapybaraVPNEntity(CoordinatorEntity):
    """Base CapybaraVPN entity attached to one VPN subscription device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, client_id: str) -> None:
        super().__init__(coordinator)
        self.client_id = client_id

    def _key_data(self) -> dict | None:
        for item in self.coordinator.data.get("keys", []):
            cid = (
                item.get("details", {}).get("client_id")
                or item.get("key", {}).get("client_id")
            )
            if cid == self.client_id:
                return item
        return None

    @property
    def available(self) -> bool:
        return self._key_data() is not None

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data or {}
        return {
            "data_stale": bool(data.get("_stale", False)),
            "api_errors": data.get("_errors", []),
        }

    @property
    def device_info(self) -> DeviceInfo:
        item = self._key_data() or {}
        details = item.get("details", {})
        tariff_name = details.get("tariff_name") or "VPN subscription"
        short_id = self.client_id[:8]

        return DeviceInfo(
            identifiers={(DOMAIN, self.client_id)},
            name=f"CapybaraVPN {short_id}",
            manufacturer="CapybaraVPN",
            model=tariff_name,
            configuration_url=f"{self.coordinator.client.base_url}/dashboard",
        )
