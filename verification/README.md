# Acceptance and verification

Checks ran in Codex Cloud on Linux x86-64 using a clean virtual environment and the pinned dependencies. Qt used the offscreen platform, and `PYTHONTZPATH` was cleared to exercise the bundled IANA data. The workspace began without a Git repository or remote.

| Acceptance criterion | Status | Evidence |
|---|---|---|
| Configure location, dates, timezone, panel and orientation constraints | Passed | Desktop settings and validated versioned project inputs |
| Offline clear-sky modeling and measured CSV workflow | Passed | pvlib reference tests and extracted Linux smoke tests for both sources |
| Solar geometry, incidence, three POA components and dimensional integration | Passed | Analytical cases and pvlib comparisons |
| Local calendar sums, Northern and Southern sites, polar and nighttime handling | Passed | Numerical tests, including fractional transitions, date-skipping and a rollback across midnight |
| Annual, seasonal and monthly bounded search, eligible-baseline floor, near-optimal results and wraparound | Passed | Numerical tests and dense sampled reference comparisons |
| Single-window interactive plots, cancellation, project reopen and CSV, PNG and HTML exports | Passed | Headless GUI, numerical and export tests, plus extracted-build smoke tests |
| Orientation and temporal convergence, runtime and peak memory | Passed | Denver, Cape Town and 527,040-interval stress runs. See the [technical paper](../TECHNICAL_PAPER.md). |
| Format, lint and pinned dependencies | Passed | Ruff check and format, pip dependency check, 33 pytest cases. PyQtGraph emitted upstream exporter deprecation warnings. |
| Packaged Linux desktop, including bundled IANA and turbidity data | Passed | PyInstaller ZIP extracted outside the source tree and tested with both source modes |
| Windows x64 dependency resolution and native Windows workflow configuration | Passed | Binary wheel download for CPython 3.12.10 and structural YAML check |
| Native Windows tests, Windows ZIP smoke test and 4 GB Windows machine behavior | Unverified | The available Cloud executor is Linux. The configured GitHub Actions job builds and tests the Windows artifact on a native runner. |

The default 2025 Denver and Cape Town runs took 0.398 s and 0.329 s for preparation and solving. Peak RSS across the full convergence experiments was 193.3 MiB and 194.4 MiB. The 1,830-day Denver stress run took 4.722 s with 369.5 MiB peak RSS. These are Linux results. Clear-sky production figures are theoretical estimates, and the weather example deliberately uses synthetic data.

## Evidence files

- [Denver benchmark and convergence](denver.json)
- [Cape Town benchmark and convergence](cape-town.json)
- [Maximum-range stress check](stress.json)
- [Extracted Linux clear-sky smoke test](linux-frozen-clear.json)
- [Extracted Linux weather smoke test](linux-frozen-weather.json)
- [Desktop heatmap preview](desktop-heatmap.png)
- [Printable weather example](weather-report.html)
- [Sample exports for both source modes](SolarAngle-sample-exports.zip)
