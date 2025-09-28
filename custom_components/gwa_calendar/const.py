"""Constants for the GWA Calendar integration."""

DOMAIN = "gwa_calendar"

API_BASE_URL = "https://abfallapp.regioit.de/abfall-app-unna/rest"
CURRENT_YEAR = "2025"

# Update interval - once per day with randomization
UPDATE_INTERVAL_HOURS = 24
UPDATE_INTERVAL_RANDOMIZATION_HOURS = 2  # +/- 2 hours randomization

# Configuration keys
CONF_CITY_ID = "city_id"
CONF_STREET_ID = "street_id"
CONF_SELECTED_BINS = "selected_bins"

# Storage keys
STORAGE_VERSION = 1
STORAGE_KEY = "gwa_calendar_data"
