import base64
import csv
from html import escape
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp
from uuid import uuid4

import numpy as np
import pandas as pd

from .energy import electric_energy
from .geometry import incidence_angle


def comparison_frame(result):
    entries = []
    best = result.search.best.irradiation
    for name, candidate in result.comparisons:
        entries.append(
            {
                "configuration": name,
                "tilt_deg": candidate.orientation.tilt,
                "azimuth_deg": candidate.orientation.azimuth,
                "objective_poa_kwh_m2": candidate.irradiation,
                "objective_electricity_kwh": electric_energy(
                    candidate.irradiation, result.project.panel
                ),
                "percent_of_best": 100 * candidate.irradiation / best if best else None,
                "within_bounds": candidate.eligible,
            }
        )
    return pd.DataFrame(entries)


def near_frame(result):
    best = result.search.best.irradiation
    return pd.DataFrame(
        [
            (
                entry.orientation.tilt,
                entry.orientation.azimuth,
                entry.irradiation,
                100 * entry.irradiation / best,
            )
            for entry in result.search.near
        ],
        columns=["tilt_deg", "azimuth_deg", "objective_poa_kwh_m2", "percent_of_best"],
    )


def write_intervals(path, result, check_cancel, progress):
    data = result.prepared
    grid, solar, model, plane = data.grid, data.solar, data.irradiance, result.plane
    headers = [
        "interval_start_utc",
        "solar_midpoint_local",
        "duration_hours",
        "solar_elevation_deg",
        "solar_zenith_deg",
        "apparent_zenith_deg",
        "solar_azimuth_deg",
        "incidence_deg",
        "source_record_complete",
        "ghi_w_m2",
        "dni_w_m2",
        "dhi_w_m2",
        "poa_direct_w_m2",
        "poa_diffuse_w_m2",
        "poa_ground_w_m2",
        "poa_total_w_m2",
        "electricity_kwh",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerow(headers)
        for start in range(0, len(grid.starts), 20_000):
            check_cancel()
            part = slice(start, start + 20_000)
            aoi = incidence_angle(
                tuple(component[part] for component in data.vectors), result.search.best.orientation
            )
            solar_flow = [
                model.ghi[part],
                model.dni[part],
                model.dhi[part],
                plane.direct[part],
                plane.diffuse[part],
                plane.ground[part],
            ]
            total = solar_flow[3] + solar_flow[4] + solar_flow[5]
            flows = [
                *solar_flow,
                total,
                electric_energy(total * grid.hours[part] / 1000, result.project.panel),
            ]
            missing = ~model.observed[part]
            output = pd.DataFrame(
                dict(
                    zip(
                        headers,
                        [
                            grid.starts[part].astype(str),
                            grid.midpoints[part].tz_convert(grid.zone).astype(str),
                            grid.hours[part],
                            solar.elevation[part],
                            solar.zenith[part],
                            solar.apparent_zenith[part],
                            solar.azimuth[part],
                            aoi,
                            model.observed[part],
                            *(np.where(missing, np.nan, values) for values in flows),
                        ],
                    )
                )
            )
            output.to_csv(handle, index=False, header=False, float_format="%.8g")
            progress(
                20 + int(70 * min(part.stop, len(grid.starts)) / len(grid.starts)),
                "Writing interval CSV",
            )


def report_html(result, images, solar_day):
    project, search = result.project, result.search
    site, panel, bounds = project.site, project.panel, project.bounds
    source = escape(result.prepared.irradiance.source)
    warnings = "".join(f"<li>{escape(item)}</li>" for item in result.warnings)
    if warnings:
        warnings = f"<h2>Data and comparison warnings</h2><ul>{warnings}</ul>"
    improvement = f"{result.improvement:+.2f}%" if result.improvement is not None else "Unavailable"
    rows = comparison_frame(result).to_html(
        index=False, float_format=lambda value: f"{value:.2f}", na_rep="—"
    )
    near = near_frame(result).to_html(index=False, float_format=lambda value: f"{value:.2f}")
    summaries = "".join(
        f"<h3>{name.title()}</h3>"
        + result.tables[name][["poa_kwh_m2", "electricity_kwh", "daylight_coverage_pct"]].to_html(
            float_format=lambda value: f"{value:.2f}", na_rep="—"
        )
        for name in ("monthly", "seasonal", "annual")
    )
    descriptions = {
        "solar_path": f"Solar path · {solar_day}",
        "orientation": "Optimized panel orientation",
        "monthly": "Monthly electricity · optimized and horizontal",
        "heatmap": "Coarse search objective",
        "comparison": "Objective electricity by orientation",
    }
    figures = "".join(
        f'<figure><img alt="{escape(descriptions[name])}" src="data:image/png;base64,'
        f'{base64.b64encode(data).decode()}"><figcaption>{escape(descriptions[name])}</figcaption></figure>'
        for name, data in images.items()
    )
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>SolarAngle analysis</title>
<style>
body{{font:15px system-ui,sans-serif;color:#162c39;margin:2.5rem auto;max-width:980px;padding:0 1rem}}
small,figcaption{{color:#536773}} h1{{margin-bottom:.25rem}} table{{border-collapse:collapse;font-size:.88rem}}
th,td{{border:1px solid #dbe5e8;padding:.35rem .55rem}} th{{background:#edf5f4}}
figure{{margin:1rem 0;break-inside:avoid}} img{{max-width:100%;max-height:420px}} tr{{break-inside:avoid}}
@media print{{body{{margin:0;padding:0}} h2,h3{{break-after:avoid}}}}
</style>
<h1>SolarAngle</h1><small>Fixed-panel orientation analysis</small>
<h2>{source}</h2>
<p>{site.latitude:g}°, {site.longitude:g}° · {site.altitude:g} m · {escape(site.timezone)}<br>
{project.start} through {project.end} inclusive · {project.step_minutes} min · {escape(project.objective)} objective<br>
Panel {panel.area:g} m² · efficiency {panel.efficiency:.1%} · losses {panel.losses:.1%} · albedo {panel.albedo:g}<br>
Tilt {bounds.tilt_min:g}–{bounds.tilt_max:g}° · clockwise azimuth {bounds.azimuth_start:g}° to {bounds.azimuth_end:g}°</p>
<h2>Best evaluated orientation</h2>
<p>{search.best.orientation.tilt:g}° tilt · {search.best.orientation.azimuth:g}° azimuth from geographic north<br>
{search.best.irradiation:,.2f} kWh/m² on the plane · {result.electricity:,.2f} kWh estimated electricity<br>
Change versus horizontal {improvement} · {search.count:,} evaluated orientations</p>
<p>The search is discrete and provides no continuous-global-optimum guarantee. Figures are estimates under
fixed, monofacial, unshaded, constant-efficiency assumptions. Actual electricity depends on site,
weather and system behavior. The clear-sky model represents theoretical potential.</p>
{warnings}
<h2>Objective comparison</h2>{rows}
<h2>Orientation sensitivity</h2>
<p>{search.near_count:,} evaluated configurations reached 99% of the best positive objective. The table
lists representative configurations separated by at least 2° in tilt or circular azimuth.</p>{near}
<h2>Calendar totals</h2>{summaries}
<h2>Charts</h2>{figures}
</html>"""


def export_bundle(
    parent,
    result,
    images,
    solar_day,
    check_cancel=lambda: None,
    progress=lambda value, message: None,
):
    parent = Path(parent)
    path = Path(mkdtemp(prefix=".solarangle-", dir=parent))
    destination = parent / f"SolarAngle-{result.project.end.isoformat()}-{uuid4().hex[:8]}"
    try:
        progress(5, "Writing tables and figures")
        for name, table in result.tables.items():
            table.to_csv(path / f"{name}.csv", float_format="%.8g")
        comparison_frame(result).to_csv(path / "comparison.csv", index=False, float_format="%.8g")
        near_frame(result).to_csv(path / "near_optimal.csv", index=False, float_format="%.8g")
        search = result.search
        tilts, azimuths = np.meshgrid(search.tilts, search.azimuths, indexing="ij")
        pd.DataFrame(
            {
                "tilt_deg": tilts.ravel(),
                "azimuth_deg": azimuths.ravel() % 360,
                "objective_poa_kwh_m2": search.heatmap.ravel(),
            }
        ).to_csv(path / "heatmap.csv", index=False, float_format="%.8g")
        for name, data in images.items():
            (path / f"{name}.png").write_bytes(data)
        write_intervals(path / "intervals.csv", result, check_cancel, progress)
        check_cancel()
        (path / "report.html").write_text(report_html(result, images, solar_day), encoding="utf-8")
        check_cancel()
        path.rename(destination)
    except BaseException:
        rmtree(path, ignore_errors=True)
        raise
    progress(100, "Export complete")
    return destination
