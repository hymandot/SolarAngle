# SolarAngle

SolarAngle is an offline desktop application for choosing the orientation of a fixed solar panel and estimating plane-of-array irradiation and electricity. It uses pvlib solar geometry and Ineichen clear-sky modeling, with an optional measured-irradiance CSV. The single-window app runs on the CPU and uses local files. The portable Windows build includes the Python runtime, Qt, turbidity data and IANA timezones.

**Theoretical clear-sky potential** assumes a cloud-free atmosphere with climatological turbidity. **Weather-based estimates** use supplied measurements and reflect only the available intervals. Both are model estimates. Actual generation also depends on the installation, operational conditions and equipment.

## Install and run

**Windows x86-64** — Download the **SolarAngle-Windows-x64** artifact from a successful workflow. Open the artifact, extract the enclosed `SolarAngle-Windows-x64.zip` completely, then double-click `SolarAngle.exe` inside the extracted `SolarAngle` folder. Keep `_internal` with the executable. End users need neither Python nor internet access once the files are extracted. [Windows builds and verification](https://github.com/hymandot/SolarAngle/actions/workflows/ci.yml)

**Linux x86-64** — Run from the source checkout or build a local portable folder. A current glibc-based desktop with Qt platform libraries is needed. A portable Linux build requires compatible host libraries.

The [portable quick-start guide](QUICK_START.md) also ships with the application. The [technical paper](TECHNICAL_PAPER.md) describes the equations, validation and measured performance. [Third-party notices](THIRD_PARTY_NOTICES.md) cover the bundled libraries and data.

## Configure and run a project

1. Open a JSON project in [`examples/`](examples), or set a location, IANA timezone, inclusive date range, and timestep in the sidebar.
2. Enter panel area, efficiency, losses, albedo, and orientation bounds. Tilt is measured from horizontal. Azimuth runs clockwise from geographic north.
3. Select clear sky or import interval-average irradiance as CSV. Use the `timestamp,ghi,dni,dhi` header, with an explicit UTC offset on interval-start timestamps and W/m² for each irradiance value. Choose the CSV timestep in the app. Incomplete intervals reduce coverage and are left unfilled.
4. Run optimization, compare the selected orientation with the baseline panels, and export CSV, figures, and a standalone HTML report.

The project uses Python, PySide6, PyQtGraph, and pvlib. Review [the model and validation](TECHNICAL_PAPER.md) for the assumptions behind the energy estimates.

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

## Code layout

- `solarangle/config.py` and `persistence.py` define validated project inputs and versioned JSON.
- `geometry.py`, `irradiance.py`, `energy.py` and `optimization.py` implement the numerical model, integration and search.
- `analysis.py` orchestrates preparation, search, comparisons and calendar summaries.
- `gui.py`, `gui_settings.py` and `visualization.py` manage desktop interaction and scientific charts.
- `exporting.py` writes CSV, PNG and printable HTML. `scripts/` contains example generation, experiments and packaging.

SolarAngle source is distributed under the [MIT license](LICENSE).
