"""Support for VELUX KLF 200 devices."""
import logging

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.typing import ConfigType
from pyvlx import PyVLX
from pyvlx.exception import PyVLXException

from .const import DOMAIN, LOGGER, PLATFORMS
from .helpers import async_close_connection
from .pyvlx_patches import apply_pyvlx_patches

apply_pyvlx_patches()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up velux component from config entry."""

    pyvlx: PyVLX = PyVLX(
        host=entry.data[CONF_HOST],
        password=entry.data[CONF_PASSWORD],
    )

    # Every failure after this point must close the connection again,
    # otherwise the session slot on the KLF 200 stays occupied.
    try:
        await pyvlx.connect()
        _async_register_gateway(hass, entry, pyvlx)
        # Load nodes (devices) and scenes from API
        await pyvlx.load_nodes()
        await pyvlx.load_scenes()
    except (OSError, PyVLXException) as ex:
        await async_close_connection(pyvlx)
        raise ConfigEntryNotReady(f"Unable to connect to KLF 200: {ex}") from ex
    except BaseException:
        await async_close_connection(pyvlx)
        raise

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = pyvlx

    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        await async_close_connection(pyvlx)
        raise

    async def on_hass_stop(event):
        """Close connection when hass stops."""
        LOGGER.debug("Velux interface terminated")
        await pyvlx.disconnect()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, on_hass_stop)
    )

    return True


def _async_register_gateway(
    hass: HomeAssistant, entry: ConfigEntry, pyvlx: PyVLX
) -> None:
    """Add the KLF 200 as bridge device to the device registry."""
    connections = set()
    mac_address = hass.data.get(dr.CONNECTION_NETWORK_MAC)
    if mac_address is not None:
        connections = {(dr.CONNECTION_NETWORK_MAC, mac_address)}

    version = pyvlx.klf200.version
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, str(entry.unique_id))},
        connections=connections,
        manufacturer="Velux",
        name=entry.unique_id,
        model="KLF200",
        # pyvlx reports hardwareversion as int, the device registry
        # only accepts strings.
        hw_version=_version_str(version.hardwareversion if version else None),
        sw_version=_version_str(version.softwareversion if version else None),
    )


def _version_str(value: object) -> str | None:
    """Return a version value as string as required by the device registry."""
    return None if value is None else str(value)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unloading the Velux platform."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        pyvlx: PyVLX = hass.data[DOMAIN].pop(entry.entry_id)
        # Disconnect from KLF200
        await pyvlx.disconnect()
    return unload_ok


async def async_remove_config_entry_device(
    hass: HomeAssistant, config_entry: ConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Remove a config entry from a device."""
    return True
