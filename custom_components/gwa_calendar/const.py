"""Constants for the GWA Calendar integration."""

from datetime import time

DOMAIN = "gwa_calendar"

API_BASE_URL = "https://abfallapp.regioit.de/abfall-app-unna/rest"
REQUEST_TIMEOUT = 30  # seconds, per API request

# Update interval - once per day with randomization
UPDATE_INTERVAL_HOURS = 24
UPDATE_INTERVAL_RANDOMIZATION_HOURS = 2  # +/- 2 hours randomization

# Bins are collected by this local time; afterwards the next collection is shown
COLLECTION_CUTOFF = time(11, 0)

# Configuration keys
CONF_CITY_ID = "city_id"
CONF_STREET_ID = "street_id"
CONF_SELECTED_BINS = "selected_bins"

# Storage
STORAGE_VERSION = 1
STORAGE_KEY = "gwa_calendar"
LEGACY_STORAGE_KEY = "gwa_calendar_data"  # used by config entry version 1
