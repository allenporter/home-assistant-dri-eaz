"""Constants for the Dri-Eaz integration."""

from __future__ import annotations

DOMAIN = "drieaz"

CONF_DEVICE_KIND = "device_kind"
CONF_MODEL_NAME = "model_name"
CONF_SERIAL_NUMBER = "serial_number"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_SCAN_INTERVAL_SECONDS = 60
MIN_SCAN_INTERVAL_SECONDS = 30
MAX_SCAN_INTERVAL_SECONDS = 300

MIN_HUMIDITY = 30
MAX_HUMIDITY = 90

MODE_HUMIDISTAT = "humidistat"
MODE_CONTINUOUS = "continuous"
