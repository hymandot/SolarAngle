# SolarAngle technical paper

## Abstract

SolarAngle estimates irradiance and idealized electrical energy for a fixed, monofacial, unshaded plane. The application uses pvlib’s implementation of the NREL Solar Position Algorithm (SPA), the Ineichen clear-sky model or user-supplied irradiance, isotropic transposition, and time-weighted numerical integration. A bounded search reports the best evaluated orientation. For two annual clear-sky cases, the default search differed from a dense sampled reference by 0.00046% and 0.00053% of plane-of-array irradiation. These differences measure search resolution for those cases. Accuracy against actual generation requires field measurements.

## Coordinates and solar geometry

Latitude is relative to the equator and longitude is positive east of Greenwich. Site altitude is in metres. The IANA timezone controls civil days, sample boundaries and reporting. SPA receives the UTC instant and geographic coordinates, so longitude sets the site’s geographic offset independently of civil time.

The spherical altitude relation is

```text
sin(e) = sin(φ) sin(δ) + cos(φ) cos(δ) cos(H)
```

Here `φ` is geographic latitude, `δ` is solar declination, `H` is local solar hour angle and `e` is geometric elevation. Geometric zenith is `90° − e`. This relation explains the latitude, seasonal and time-of-day dependence. Production angles come from pvlib `get_solarposition(method="nrel_numpy")`, which uses the SPA ephemeris and topocentric corrections. pvlib provides both geometric and refraction-adjusted apparent angles. It estimates pressure from site altitude and uses its default temperature for refraction. The application checks the geometric horizon to zero irradiance and uses apparent zenith for incidence and transposition. It shows geometric elevation and zenith in the solar-path tooltip and exports both zenith conventions.

Azimuth is clockwise from geographic north. Tilt `β` ranges from horizontal to vertical. In east, north, up coordinates, for solar apparent zenith `z`, solar azimuth `A`, and panel azimuth `γ`:

```text
sun    = (sin(z) sin(A), sin(z) cos(A), cos(z))
normal = (sin(β) sin(γ), sin(β) cos(γ), cos(β))
cos(i) = sun · normal
       = cos(z) cos(β) + sin(z) sin(β) cos(A − γ)
i      = acos(clip(cos(i), −1, 1))
```

Azimuth is periodic and 360° is equivalent to 0°. A horizontal surface has no physical orientation preference in azimuth. Positive dot products illuminate the front face. A negative value makes the direct contribution zero for a monofacial panel.

## Irradiance inputs

### Clear sky

Ineichen parameterizes cloud-free irradiance with altitude, solar zenith, pressure-corrected airmass, extraterrestrial irradiance and Linke turbidity. The Kasten–Young 1989 model yields relative airmass, then measured pressure is approximated with pvlib’s altitude-to-pressure relation. pvlib interpolates its bundled monthly Linke turbidity climatology in time and looks up the site on the dataset grid. The model uses pvlib’s default extraterrestrial irradiance and no optional Perez enhancement. The three outputs are global horizontal irradiance (GHI), direct normal irradiance (DNI) and diffuse horizontal irradiance (DHI). For modeled samples with the geometric Sun at or below zero elevation, all three are zero. Clear-sky output is theoretical potential and uses no measured weather, horizon obstruction or shading.

### Weather

A weather row supplies interval-average GHI, DNI and DHI in W/m². The timestamp is the start of the modeled interval, with an explicit UTC offset or UTC marker. Input is normalized to UTC and joined to exact interval starts without interpolation. Blank channels or absent rows exclude the whole interval from weather totals. Daylight coverage divides complete daylight interval hours by all modeled daylight interval hours. Positive inputs at night are zeroed. Daylight records are flagged when the absolute residual of `GHI − DHI − DNI cos(z)` exceeds the larger of 75 W/m² or 20% of GHI. The residual is diagnostic since the channels are interval averages and the angle is a midpoint sample. The application retains the supplied daytime channels and warns when closure checks fail. It rejects duplicate or out-of-order instants, misaligned in-range timestamps, malformed fields, and nonblank irradiance outside 0–2,000 W/m².

### Plane-of-array transposition

```text
beam_POA    = DNI × max(cos(i), 0)
diffuse_POA = DHI × (1 + cos(β)) / 2
ground_POA  = GHI × albedo × (1 − cos(β)) / 2
total_POA   = beam_POA + diffuse_POA + ground_POA
```

The two factors are the fractions of the plane's view occupied by the sky and ground. The model assumes uniform diffuse sky radiance and Lambertian ground of constant albedo. For `β = 0`, the result is `DNI × cos(z) + DHI` when the Sun is above the horizon. This equals GHI for physically consistent inputs, including the complete modeled clear-sky samples. Weather measurements can violate closure and yield a different horizontal estimate.

## Time integration and electrical estimate

Each selected local day is bounded by the first UTC instant at that day's midnight or civil-date transition. The application steps in elapsed seconds from each boundary, clips the last interval to the day boundary and evaluates solar geometry at interval midpoints. Leap dates and 23-, 24-, 25-hour or fractional-shift days are handled in elapsed time. A civil date skipped by a timezone transition contributes zero elapsed time. If a rollback crosses midnight, each segment is assigned to its actual civil date. Repeated local clock times correspond to distinct UTC instants. Weather input is treated as an interval mean and uses midpoint angles for projection.

```text
irradiation (kWh/m²) = Σ irradiance_j (W/m²) × Δt_j (h) / 1,000
electricity (kWh)    = irradiation × area (m²) × efficiency × (1 − loss_fraction)
```

This converts power per area to energy per area, then applies the panel’s area and dimensionless conversion factors. Daily, monthly, seasonal and annual sums use the same local-day weights. Seasons are DJF, MAM, JJA and SON in both hemispheres, with December grouped into the following year’s DJF. Boundary periods may be partial. A weather reporting period with modeled daylight and no complete daylight observations has blank energy fields. A period entirely in polar night can have a modeled zero. The annual objective uses all dates in the range, without annualizing partial or multi-year selections. Seasonal and monthly objectives include every occurrence of their selected months. Calendar summaries use all dates at the chosen orientation.

## Bounded orientation search

The search precomputes the time grid, Sun vectors and irradiance once. It caches the diffuse and ground energies and the daylight beam weights within the objective. Each orientation uses a vectorized dot product and a weighted sum. Memory scales with the number of intervals plus the number of evaluated candidates, instead of constructing a candidate-by-time matrix. The date range is capped at 1,830 local days and CSV files at 64 MiB. Imports and interval exports run in bounded chunks. Search and export run in a Qt worker thread with cooperative cancellation. Solar geometry and data prep may finish a vectorized call before observing a cancellation.

The initial grid uses 10° spacing in both dimensions plus the constraint endpoints. It evaluates a clockwise azimuth arc, which can span the wrap at north. Each refinement selects up to three promising evaluated points separated by the previous grid spacing in the larger of the tilt and circular-azimuth differences. It samples neighborhoods at 2° and then 0.5°, within bounds. Feasible horizontal, latitude-tilt and custom baselines enter the candidate set before refinement. The winning objective is at least as large as any feasible evaluated baseline by construction. Baselines at larger objective values can occur if they are outside the search bounds. The objective maximizes plane-of-array irradiation. For fixed positive conversion factors this also maximizes estimated electricity. At 100% system losses all electricity estimates are zero.

Results include a coarse-grid heatmap, the discrete winner, percentage change from horizontal when defined, and representative evaluated orientations attaining at least 99% of the positive best irradiation. The number of near-optimal points depends on sampling density. Reported angles are sampled candidates. The algorithm provides no continuous-global-optimum certificate, particularly when weather, orientation constraints or multiple comparable peaks produce a complex objective surface.

## Validation

Tests cover physical and dimensional identities, direct comparisons to pvlib, calendar sums, Northern and Southern Hemisphere sites, nighttime, polar day and night, leap years, daylight-saving cases including a half-hour transition and a skipped civil date, malformed weather inputs, constrained baselines, project persistence, GUI operations, reporting and cancellation.

| Reproducible check | Observed |
|---|---|
| 800 W/m² DNI at 60° incidence | 400 W/m² direct POA |
| Horizontal plate, physically consistent 500 W/m² GHI | 500 W/m² total POA |
| 800 W/m² over five hours | 4 kWh/m² |
| 4 kWh/m² on 2 m² at 20% efficiency | 1.6 kWh before losses |
| Clear-sky channels, AOI and the three POA components | Matched pvlib reference functions within test tolerances |
| Feasible orientation comparisons | Best evaluated value met or exceeded all feasible baselines in the cases tested |
| Geometric nighttime and bearing wrap | Zero modeled nighttime irradiance and identical 0°/360° bearings |

The SPA reference uses the published NREL example near 39.74°N, 105.18°W. The test allows a 0.003° deviation due to pvlib default refraction and time parameters. Reference transposition uses pvlib’s `get_total_irradiance(model="isotropic")` and AOI calculation uses its `aoi` function. The independently calculated analytical cases check the equations without another library.

### Benchmark method

The experiments targeted 2025 at Denver (39.74°N, 104.99°W, 1,609 m) and Cape Town (33.92°S, 18.42°E, 25 m) with full azimuth and tilt bounds, 0.20 albedo, and the same panel and loss factors. The Cloud executor was Linux x86-64 on an AMD EPYC 7763 with three logical CPUs and an 8 GiB cgroup memory limit. Python 3.12.14 used NumPy 2.2.6, pandas 2.2.3 and pvlib 0.13.1. The default timings below are single runs from process-level reproductions and exclude import time and GUI rendering. Peak RSS includes the process imports and all work in each invocation. The annual convergence processes also ran the dense and temporal sweeps, including a 5-minute year. Results vary with CPU, package version and system load. Consult [raw Denver](verification/denver.json), [raw Cape Town](verification/cape-town.json) and [raw stress data](verification/stress.json).

| Case | Intervals | Best tilt / azimuth | POA kWh/m² | Est. kWh | vs. horizontal | Prep + solve | Peak RSS |
|---|---:|---|---:|---:|---:|---:|---:|
| Denver 2025, 15 min | 35,040 | 36.5° / 180° | 2,604.527 | 895.957 | +19.638% | 0.398 s | 193.3 MiB |
| Cape Town 2025, 15 min | 35,040 | 32.0° / 0° | 2,463.100 | 847.307 | +14.280% | 0.329 s | 194.4 MiB |
| Denver 1,830-day stress, 5 min | 527,040 | 37.0° / 180° | 13,049.517 | 4,489.034 | +19.737% | 4.722 s | 369.5 MiB |

Orientation convergence holds the temporal step at 15 minutes. The reference samples every integer tilt and azimuth then 0.1° within 1° of its best point. It uses the same objective and is a discrete comparator. The reference evaluated 32,842 points, versus 910 default points for Denver and 886 for Cape Town. The two default tilts differed from their references by 0.2° and both azimuths matched. The reference runs took 2.469 s and 2.384 s respectively with the site inputs already prepared.

| Coarse / middle / final grid | Denver POA change vs. reference | Cape Town POA change vs. reference |
|---|---:|---:|
| 20° / 5° / 1° | −0.001163% | −0.000197% |
| 10° / 2° / 0.5° | −0.000461% | −0.000532% |
| 5° / 1° / 0.25° | −0.000040% | −0.000024% |

The local grids sample different coordinates at each resolution. A coarser run may land closer to the reference, as in the first two Cape Town rows. Temporal convergence reoptimizes at each step and compares against the sampled 5-minute result. The 5-minute run serves as a discrete time reference.

| Time step | Denver POA change vs. 5 min | Cape Town POA change vs. 5 min |
|---|---:|---:|
| 60 min | +0.011428% | +0.001381% |
| 30 min | +0.008601% | +0.004189% |
| 15 min | −0.000403% | +0.000670% |
| 10 min | +0.000107% | +0.000042% |

## Limitations

The model excludes terrain and obstacle shading, angular optical or spectral effects, anisotropic diffuse sky, rear-side capture, tracking, temperature-dependent module efficiency, inverter behavior, circuit behavior, batteries, snow, and time-varying device losses or albedo. Clear-sky turbidity is climatological and spatially sampled. Weather estimates depend on input quality, the period sampled, and whether missing intervals are representative. Weather mode requires all three channels from a local CSV and reports estimates over the observed intervals.

Midpoint projection can miss fast variation during long intervals, particularly near sunrise and sunset. Using geometric elevation as the cutoff omits refracted or twilight light with the Sun below the geometric horizon. Civil-time results depend on the rules in the active timezone database. Optimized orientations and convergence values here pertain to the input cases and sampling described. Windows-specific runtime and packaged behavior require the native CI job.

## References

- Reda, I. and Andreas, A. **Solar Position Algorithm for Solar Radiation Applications**. NREL/TP-560-34302, revised January 2008. [NREL report](https://www.nrel.gov/docs/fy08osti/34302.pdf)
- Ineichen, P. and Perez, R. **A new airmass independent formulation for the Linke turbidity coefficient**. Solar Energy 73(3), 151–157, 2002. [DOI](https://doi.org/10.1016/S0038-092X(02)00045-2)
- Kasten, F. and Young, A. T. **Revised optical air mass tables and approximation formula**. Applied Optics 28(22), 4735–4738, 1989. [DOI](https://doi.org/10.1364/AO.28.004735)
- pvlib Python 0.13.1. [Solar position](https://pvlib-python.readthedocs.io/en/v0.13.1/reference/generated/pvlib.solarposition.get_solarposition.html), [clear sky](https://pvlib-python.readthedocs.io/en/v0.13.1/reference/generated/pvlib.clearsky.ineichen.html), [transposition](https://pvlib-python.readthedocs.io/en/v0.13.1/reference/generated/pvlib.irradiance.get_total_irradiance.html)
