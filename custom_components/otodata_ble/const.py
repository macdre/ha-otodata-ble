"""Constants for otodata_ble."""

DOMAIN = "otodata_ble"

# Bluetooth SIG company ID for Otodata (0x03B1).
MANUFACTURER_ID = 945

MANUFACTURER = "Otodata"

# Tank capacity option, in the unit of the unit_of_measurement option.
CONF_CAPACITY = "capacity"

# Set in the entry data once the monitor has sent a level in an OTOTELE packet.
CONF_SENDS_TELEMETRY = "sends_telemetry"
