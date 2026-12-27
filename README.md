# GWA Calendar
A homeassistant calendar integration for the waste bin collection by GWA in Kreis Unna.

<p align="center">
  <img src="./img/calendar.jpg" alt="Calendar view" width="1000">
  <img src="./img/entities.jpg" alt="Entities" width="500">
</p>

## Setup
From the UI search and add the integration "GWA Calendar" and the guided setup will let you set your city, street and for which types of bins you want calendars created.
The selected bin types can be changed later via **Configure** on the integration.

## Usage
The GWA API gets polled for changes daily and the integration populates its calendars with all collection dates the API provides (the current year, and towards the end of the year also the next one). If the API is unreachable, the last fetched dates are used.
Each configured street becomes a device, and per bin type one calendar gets added that is named according to your street and the bin type (e.g. "Ackerstraße Biotonne"). This allows configuration for multiple locations, with separate colors per bin type in the calendar view.

### Next collection sensors
In addition to the calendars, two sensors are created per location:

| Sensor | State | Attributes |
|---|---|---|
| `<street> Next bin` (de: Nächste Tonne) | Bin type(s) collected next, comma separated if several are collected on the same day | `bins`, `date`, `days_until` |
| `<street> Next collection` (de: Nächste Abholung) | Date of the next collection | `bins`, `date`, `days_until` |

Bins are collected by 11:00, so a collection day is shown until 11:00 on that day; after that the sensors switch to the next collection. This way a collection on the following day is visible in time on the day before.

## Development
Tests use [pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component):

```bash
pip install -r requirements_test.txt
pytest
```

## Releasing
Bump `version` in `custom_components/gwa_calendar/manifest.json`, commit, then push a matching tag:

```bash
git tag v1.2.3 && git push origin v1.2.3
```

The release workflow checks that the tag matches the manifest version and creates the GitHub release (which HACS offers as update) with the commits since the previous tag as release notes.
