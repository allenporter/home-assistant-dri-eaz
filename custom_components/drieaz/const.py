"""Constants for the Dri-Eaz integration."""

from __future__ import annotations

DOMAIN = "drieaz"

CONF_DEVICE_KIND = "device_kind"
CONF_MODEL_NAME = "model_name"
CONF_SERIAL_NUMBER = "serial_number"
CONF_WIFI_MAC = "wifi_mac_address"

# Polling cadence while the dehumidifier is running: fast enough to track
# temperature/RH/drying cycles without monopolizing ESPHome BLE proxy slots.
ACTIVE_SCAN_INTERVAL_SECONDS = 60

# Backed-off polling cadence while the unit is off/standby; passive BLE
# advertisements still wake the coordinator immediately on state changes.
IDLE_SCAN_INTERVAL_SECONDS = 300

# Whole-hour runtime & maintenance counters (JobHours, LifeHours, FilterClean,
# CoilClean) only increment once per hour; reset_job_hours refreshes immediately.
SLOW_COUNTER_INTERVAL_SECONDS = 3600

MIN_HUMIDITY = 30
MAX_HUMIDITY = 90

MODE_HUMIDISTAT = "humidistat"
MODE_CONTINUOUS = "continuous"
