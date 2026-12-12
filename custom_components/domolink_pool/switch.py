"""Switch platform for DomoLink Pool Control (sidebar panel toggle)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_SHOW_SIDEBAR_PANEL, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up DomoLink Pool Control switch platform."""
    async_add_entities([DomolinkPoolPanelSwitch(hass, entry)], True)


class DomolinkPoolPanelSwitch(SwitchEntity):
    """Switch to show/hide the DomoLink Pool Control sidebar panel."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:dock-left"
    _attr_name = "Panneau Barre Latérale"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the sidebar panel switch."""
        self.hass = hass
        self.entry = entry
        self._attr_unique_id = f"domolink_pool_{entry.entry_id}_panel_switch"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.entry_id)},
            name="DomoLink Pool Piscine",
            manufacturer="DomoLink",
            model="Pool Control Universel",
        )

    @property
    def is_on(self) -> bool:
        """Return True if the sidebar panel is enabled."""
        return bool(
            self.entry.options.get(
                CONF_SHOW_SIDEBAR_PANEL,
                self.entry.data.get(CONF_SHOW_SIDEBAR_PANEL, True),
            )
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable sidebar panel."""
        await self._async_set_state(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable sidebar panel."""
        await self._async_set_state(False)

    async def _async_set_state(self, enabled: bool) -> None:
        """Update entry options and refresh panel registration."""
        from . import _async_register_panel, _async_remove_panel

        new_options = dict(self.entry.options)
        new_options[CONF_SHOW_SIDEBAR_PANEL] = enabled
        self.hass.config_entries.async_update_entry(self.entry, options=new_options)

        if enabled:
            _async_register_panel(self.hass)
        else:
            _async_remove_panel(self.hass)

        self.async_write_ha_state()
