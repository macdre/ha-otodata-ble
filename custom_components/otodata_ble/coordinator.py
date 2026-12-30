"""Turn Bluetooth advertisements into Otodata updates."""

import logging
from dataclasses import dataclass, replace

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.components.bluetooth.passive_update_processor import (
    PassiveBluetoothProcessorCoordinator,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.typing import UNDEFINED

from .const import CONF_SENDS_TELEMETRY, MANUFACTURER, MANUFACTURER_ID
from .parser import (
    OtodataInfo,
    OtodataTelemetry,
    PacketType,
    get_packet_type,
    parse_info,
    parse_name_level,
    parse_telemetry,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class OtodataUpdate:
    """
    What one advertisement told us.

    Each advertisement carries one packet type, so at most one of info and
    telemetry is set. The local name can hold a level next to any of them.
    """

    rssi: int
    info: OtodataInfo | None = None
    telemetry: OtodataTelemetry | None = None
    name_telemetry: OtodataTelemetry | None = None


type OtodataCoordinator = PassiveBluetoothProcessorCoordinator[OtodataUpdate | None]
type OtodataConfigEntry = ConfigEntry[OtodataCoordinator]


def parse_service_info(service_info: BluetoothServiceInfoBleak) -> OtodataUpdate | None:
    """Decode an advertisement, or return None if it has no Otodata packet."""
    payload = service_info.manufacturer_data.get(MANUFACTURER_ID)
    if payload is None:
        _LOGGER.debug(
            "Ignoring advertisement from %s without Otodata data: %s",
            service_info.address,
            service_info.manufacturer_data,
        )
        return None
    # Log every payload so captures can be used to decode more fields.
    _LOGGER.debug(
        "Advertisement from %s rssi=%s name=%r: %s",
        service_info.address,
        service_info.rssi,
        service_info.name,
        payload.hex(),
    )
    name_telemetry = parse_name_level(service_info.name)
    match get_packet_type(payload):
        case PacketType.INFO:
            return OtodataUpdate(
                rssi=service_info.rssi,
                info=parse_info(payload),
                name_telemetry=name_telemetry,
            )
        case PacketType.TELEMETRY:
            return OtodataUpdate(
                rssi=service_info.rssi,
                telemetry=parse_telemetry(payload),
                name_telemetry=name_telemetry,
            )
        case PacketType.STATUS:
            # Not decoded yet; still counts for signal strength.
            return OtodataUpdate(rssi=service_info.rssi, name_telemetry=name_telemetry)
        case None:
            return None


@callback
def async_apply_name_level(
    hass: HomeAssistant, entry: OtodataConfigEntry, update: OtodataUpdate
) -> OtodataUpdate:
    """
    Use the level in the name until the monitor has sent an OTOTELE packet.

    Some monitors never send OTOTELE, so the name is all they have. For the
    others OTOTELE is more precise and more recent. They can go hours between
    OTOTELE packets, so having seen one is saved to outlast a restart.
    """
    if entry.data.get(CONF_SENDS_TELEMETRY):
        return update
    if update.telemetry is not None:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_SENDS_TELEMETRY: True}
        )
        return update
    return replace(update, telemetry=update.name_telemetry)


@callback
def async_update_device_info(
    hass: HomeAssistant, entry: OtodataConfigEntry, info: OtodataInfo
) -> None:
    """
    Record the model and serial in the device registry.

    They arrive in their own packet, often after the sensors exist, so they
    can't be set when the sensors create the device.
    """
    assert entry.unique_id is not None  # noqa: S101
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_BLUETOOTH, entry.unique_id)},
        name=entry.title,
        manufacturer=MANUFACTURER,
        model=info.model or UNDEFINED,
        serial_number=str(info.serial),
    )
