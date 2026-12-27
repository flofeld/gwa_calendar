# GWA Calendar
A homeassistant calendar integration for the waste bin collection by GWA in Kreis Unna.

<p align="center">
  <img src="./img/calendar.jpg" alt="Calendar view" width="1000">
  <img src="./img/entities.jpg" alt="Entities" width="500">
</p>

## Setup
From the UI search and add the integration "GWA Calendar" and the guided setup will let you set your city, street and for which types of bins you want calendars created.

## Usage
The GWA API gets polled for changes daily and the integration populates its calendars with the collection dates of the current year. This limitation is imposed by the API itself.
Per bin type one calendar gets added that is named according to your selected street and the bin type. This allows configuration for multiple locations.

### Next collection sensors
In addition to the calendars, two sensors are created per location:

| Sensor | State | Attributes |
|---|---|---|
| `<street> Next bin` | Bin type(s) collected next, comma separated if several are collected on the same day | `bins`, `date`, `days_until` |
| `<street> Next collection` | Date of the next collection | `bins`, `date`, `days_until` |

Bins are collected by 11:00, so a collection day is shown until 11:00 on that day; after that the sensors switch to the next collection. This way a collection on the following day is visible in time on the day before.
