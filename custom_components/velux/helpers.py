"""Helpers for the Velux integration."""
from __future__ import annotations

import asyncio

from pyvlx import PyVLX
from pyvlx.exception import PyVLXException

from .const import LOGGER


async def async_close_connection(pyvlx: PyVLX) -> None:
    """Close the connection to the KLF 200 cleanly, without rebooting it.

    pyvlx.disconnect() reboots the gateway, so a setup that is retried right
    afterwards (or the entry setup that follows a successful config flow
    check) would hit a rebooting KLF 200. A connection that is simply left
    open keeps one of the very few session slots of the KLF 200 occupied and
    blocks the next attempt. Both are avoided here: stop the heartbeat,
    switch off the house status monitor if it is on, and always close the
    socket.
    """
    try:
        await pyvlx.heartbeat.stop()
        if pyvlx.connection.connected and pyvlx.klf200.house_status_monitor_enabled:
            await pyvlx.klf200.house_status_monitor_disable(pyvlx=pyvlx, timeout=5)
    except (PyVLXException, OSError) as err:
        LOGGER.debug("Cleanup of KLF 200 connection failed: %s", err)
    finally:
        if pyvlx.connection.transport is not None or pyvlx.connection.connected:
            pyvlx.connection.disconnect()
        if pyvlx.connection.tasks:
            await asyncio.gather(*pyvlx.connection.tasks, return_exceptions=True)
