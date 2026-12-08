# SolarAngle

[![Tests and Windows packaging](https://github.com/hymandot/SolarAngle/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/hymandot/SolarAngle/actions/workflows/ci.yml)

SolarAngle compares tilt and azimuth for fixed solar panels. It estimates irradiation on the panel and the resulting electricity using either a pvlib clear-sky model or measured irradiance from a CSV. The desktop app runs offline and exports plots, data, and a standalone HTML report.

![SolarAngle showing estimated energy across a grid of tilt and azimuth angles](verification/desktop-heatmap.png)

## Install and run

**Windows x64.** Download `SolarAngle-Windows-x64` from a successful [workflow run](https://github.com/hymandot/SolarAngle/actions/workflows/ci.yml). Extract the enclosed ZIP and open `SolarAngle/SolarAngle.exe`. Keep `_internal` beside the executable. The bundle includes Python, Qt, turbidity data, and the IANA time zone database.

**Linux x86-64.** Run from source or package a build on a compatible glibc-based desktop with Qt platform libraries. See the [desktop guide](QUICK_START.md) for a first run.

## Compare panel orientations

1. Open a JSON project in [`examples/`](examples), or set a location, IANA timezone, inclusive date range, and timestep in the sidebar.
2. Enter panel area, efficiency, losses, albedo, and orientation bounds. Tilt is measured from horizontal. Azimuth runs clockwise from geographic north.
3. Select clear sky or import interval-average irradiance as CSV. Use the `timestamp,ghi,dni,dhi` header, with an explicit UTC offset on interval-start timestamps and W/m² for each irradiance value. Choose the CSV timestep in the app. Incomplete intervals reduce coverage and are left unfilled.
4. Run optimization, compare the selected orientation with the baseline panels, and export CSV, figures, and a standalone HTML report.

Clear-sky runs model cloud-free potential. Weather-based runs use only the intervals present in the input, so check coverage before comparing totals. Both modes estimate generation from the entered panel efficiency and losses. Actual output also depends on equipment and site conditions.

## Develop and reproduce

Use 64-bit CPython 3.12. The CI workflow selects 3.12.10. The recorded Linux validation used 3.12.14. Dependency files pin runtime and development requirements including their transitive Python dependencies. Use wheels from the configured Python package index when preparing a build. On Debian/Ubuntu, headless Qt needs `libegl1`, `libgl1` and `libxkbcommon0`. A visible X11 session may additionally need `libxcb-cursor0` and other XCB libraries.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m solarangle
```

On Windows PowerShell, create the environment with `py -3.12 -m venv .venv` and activate it with `& .\.venv\Scripts\Activate.ps1`. You can also use `.\.venv\Scripts\python.exe` in place of `python`. To launch into an example, pass the path to its JSON as the first argument.

```bash
python -m ruff check .
python -m ruff format --check .
python -m pytest -q
python -m scripts.benchmark --case denver --convergence --check --output verification/denver.json
python -m scripts.benchmark --case cape-town --convergence --check --output verification/cape-town.json
python -m scripts.benchmark --case stress --check --output verification/stress.json
python -m solarangle --smoke-test build/source-smoke
python -m scripts.make_examples
```

The pytest GUI cases default to Qt’s offscreen platform. To exercise the packaged timezone database when running from source, set `PYTHONTZPATH` to an empty string. The smoke-test command writes chart PNGs, a report, interval and summary exports, UI screenshots, and a machine-readable verdict to the output directory.

To build and archive the application on the current host:

```bash
python -m scripts.package --archive
```

Build Windows binaries on a Windows x64 host. The result is under `dist/SolarAngle-Windows-x64.zip`. GitHub Actions runs native Linux and Windows tests, builds the Windows ZIP with PyInstaller, extracts the ZIP, smoke-tests clear-sky and weather-based analyses from outside the bundle, and uploads verified build artifacts if the job succeeds. The Windows test strips Python-related path settings and forces bundled IANA data. Source installs and builds need package access or a wheel cache. The application uses local resources at runtime.

## How the model is organized

- `solarangle/config.py` and `persistence.py` define validated project inputs and versioned JSON.
- `geometry.py`, `irradiance.py`, `energy.py` and `optimization.py` implement the numerical model, integration and search.
- `analysis.py` orchestrates preparation, search, comparisons and calendar summaries.
- `gui.py`, `gui_settings.py` and `visualization.py` manage desktop interaction and scientific charts.
- `exporting.py` writes CSV, PNG and printable HTML. `scripts/` contains example generation, experiments and packaging.

[Model and equations](TECHNICAL_PAPER.md) · [Verification results](verification/README.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
