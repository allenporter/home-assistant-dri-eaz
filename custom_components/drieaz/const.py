"""Constants for the Dri-Eaz integration."""

from __future__ import annotations

DOMAIN = "drieaz"

CONF_DEVICE_KIND = "device_kind"
CONF_MODEL_NAME = "model_name"
CONF_SERIAL_NUMBER = "serial_number"

DEFAULT_SCAN_INTERVAL_SECONDS = 60

MIN_HUMIDITY = 25
MAX_HUMIDITY = 80

MODE_HUMIDISTAT = "humidistat"
MODE_CONTINUOUS = "continuous"
