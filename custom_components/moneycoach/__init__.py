"""The MoneyCoach integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import MoneyCoachClient
from .const import CONF_SCAN_INTERVAL, CONF_TOKEN, DEFAULT_SCAN_INTERVAL, DOMAIN
from .coordinator import MoneyCoachCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]

MoneyCoachConfigEntry = ConfigEntry[MoneyCoachCoordinator]


async def async_setup_entry(
    hass: HomeAssistant, entry: MoneyCoachConfigEntry
) -> bool:
    """Set up MoneyCoach from a config entry."""
    session = async_get_clientsession(hass)
    client = MoneyCoachClient(
        session,
        entry.data[CONF_URL],
        entry.data[CONF_TOKEN],
    )

    scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    coordinator = MoneyCoachCoordinator(hass, entry, client, scan_interval)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: MoneyCoachConfigEntry
) -> None:
    """Reload the entry when options change (e.g. scan interval)."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: MoneyCoachConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
