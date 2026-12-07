# SolarAngle quick start

1. **Open SolarAngle.** The app runs the included Denver clear-sky example on launch. Change the settings in the sidebar or choose **Open project**. Example projects and the example CSV are in the `examples` folder.
2. **Configure location and period.** Enter signed latitude and longitude, altitude in metres and the local IANA timezone. Longitude is positive east. Start and end are inclusive local dates. Choose a time step and an annual, seasonal or monthly objective. Annual uses all selected dates. `DJF`, `MAM`, `JJA` and `SON` describe the selected months in either hemisphere.
3. **Configure the panel.** Enter active area, efficiency, system losses and albedo. Tilt starts at horizontal. Azimuth runs clockwise from geographic north. For the entire compass use `0°–360°`. An arc such as `350°–10°` crosses north. Identical bearings restrict the search to one azimuth. Scroll the sidebar to add up to 12 **Custom comparisons**. Orientations outside the search bounds remain visible as reference comparisons.
4. **Choose irradiance.** Leave the irradiance field at **Clear sky** for theoretical potential, or select **CSV…** to use measured inputs. See the format below.
5. **Run optimization.** The top cards describe the selected objective. The solar path shows geometric elevation from the horizon to the zenith, and hovering a point shows local time and incidence. **Monthly energy** shows the full date range at the selected orientation. **Orientation search** shows the coarse objective by bearing and tilt, the refined best result and representative alternatives within 1% of its irradiation. **Compare panels** includes horizontal, latitude tilt and custom orientations. Use **Cancel** to stop a run.
6. **Save and export.** **Save project** stores inputs in versioned JSON. Keep the source weather CSV at the linked location when moving a project. **Export results** writes a new folder with CSV tables, five PNG figures and a self-contained `report.html`. Open the report locally in a browser and use Print or Save as PDF.

## Weather CSV

Use comma-separated UTF-8 and these exact column names:

```csv
timestamp,ghi,dni,dhi
2025-06-21T18:00:00Z,791.75,760.00,95.00
```

The illustrative row only shows the format. For a complete runnable example open `examples/denver_weather_example.json`. Its three-day CSV is synthetic, generated from the clear-sky model with deterministic channel variation and three gaps. Use it to exercise CSV import and coverage reporting.

Each timestamp identifies the **start** of an interval, with `Z` or a numeric UTC offset such as `-06:00`. Select the same timestep in SolarAngle as in the weather file. Supply interval-average GHI, DNI and DHI in W/m². Rows must be chronologically sorted and unique in UTC. Convert hour-ending timestamps to interval starts before importing. If source values are hourly energy rather than average power, convert them to W/m². The final interval of a local day can be shorter when a timezone shift is a fraction of the configured step.

Blanks and absent intervals count as missing. A row is complete only when all three channels are available. SolarAngle reports daylight coverage without filling or extrapolating gaps. For weather-based periods with daylight and zero complete daylight observations, production totals are blank. Records outside the date range are ignored for energy integration. Read **Model assumptions** and the warnings below the charts before comparing estimates.

## Examples

| Project | Demonstrates |
|---|---|
| `denver_clear_sky.json` | Full-year clear-sky analysis in a DST timezone |
| `cape_town_winter.json` | Southern Hemisphere, JJA objective and north-crossing azimuth constraints |
| `denver_weather_example.json` | Three-day synthetic weather CSV, hourly interval matching and gap coverage |

The MVP models fixed, monofacial, unshaded panels. The electrical estimate uses constant efficiency and one combined loss factor. Battery storage, tracking, electrical circuits, inverter behavior and temperature-dependent efficiency are outside the model.
