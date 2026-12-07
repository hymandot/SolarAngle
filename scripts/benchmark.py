import argparse
import json
import platform
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import psutil
import pvlib

from solarangle.analysis import prepare, solve
from solarangle.config import Orientation, Project, Site
from solarangle.energy import objective_mask
from solarangle.optimization import Objective, search_axis

CASES = {
    "denver": Project(),
    "cape-town": Project(site=Site(-33.92, 18.42, 25, "Africa/Johannesburg")),
}


def idle(*_):
    pass


def peak_rss():
    if sys.platform == "win32":
        return psutil.Process().memory_info().peak_wset
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value * (1 if sys.platform == "darwin" else 1024)


def angle_difference(first, second):
    distance = abs(first - second)
    return min(distance, 360 - distance)


def dense_reference(project, prepared):
    data = prepared
    mask = objective_mask(data.grid.days, project.objective)
    score = Objective(data.vectors, data.irradiance, data.grid.hours, mask, project.panel.albedo)
    best = None
    highest = -1
    count = 0
    start = perf_counter()
    for tilt in range(91):
        for azimuth in range(360) if tilt else [0]:
            orientation = Orientation(tilt, azimuth)
            value = score(orientation)
            count += 1
            if value > highest:
                best, highest = orientation, value
    tilts = search_axis(max(0, best.tilt - 1), min(90, best.tilt + 1), 0.1)
    azimuths = search_axis(best.azimuth - 1, best.azimuth + 1, 0.1)
    for tilt in tilts:
        for azimuth in azimuths:
            orientation = Orientation(float(tilt), float(azimuth % 360))
            value = score(orientation)
            count += 1
            if value > highest:
                best, highest = orientation, value
    return {
        "tilt_deg": best.tilt,
        "azimuth_deg": best.azimuth,
        "poa_kwh_m2": highest,
        "evaluations": count,
        "seconds": perf_counter() - start,
    }


def measured(project, prepared=None, steps=(10, 2, 0.5)):
    start = perf_counter()
    reused = prepared is not None
    if not reused:
        prepared = prepare(project, idle, idle)
    prep_seconds = perf_counter() - start if not reused else 0
    start = perf_counter()
    result = solve(project, prepared, idle, idle, steps)
    solve_seconds = perf_counter() - start
    best = result.search.best
    return {
        "minutes": project.step_minutes,
        "grid_deg": steps,
        "intervals": len(prepared.grid.starts),
        "tilt_deg": best.orientation.tilt,
        "azimuth_deg": best.orientation.azimuth,
        "poa_kwh_m2": best.irradiation,
        "electricity_kwh": result.electricity,
        "evaluations": result.search.count,
        "vs_horizontal_pct": result.improvement,
        "preparation_seconds": prep_seconds,
        "solve_seconds": solve_seconds,
    }


def convergence(project):
    prepared = prepare(project, idle, idle)
    reference = dense_reference(project, prepared)
    orientations = []
    for steps in ((20, 5, 1), (10, 2, 0.5), (5, 1, 0.25)):
        record = measured(project, prepared, steps)
        record["delta_vs_dense_poa_pct"] = 100 * (
            record["poa_kwh_m2"] / reference["poa_kwh_m2"] - 1
        )
        record["tilt_delta_deg"] = record["tilt_deg"] - reference["tilt_deg"]
        record["azimuth_delta_deg"] = angle_difference(
            record["azimuth_deg"], reference["azimuth_deg"]
        )
        orientations.append(record)
    temporal = [measured(replace(project, step_minutes=step)) for step in (60, 30, 15, 10, 5)]
    for record in temporal:
        record["delta_vs_5min_poa_pct"] = 100 * (
            record["poa_kwh_m2"] / temporal[-1]["poa_kwh_m2"] - 1
        )
    return {
        "dense_reference": reference,
        "orientation_convergence": orientations,
        "temporal_convergence": temporal,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=(*CASES, "stress"), default="denver")
    parser.add_argument("--convergence", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.case == "stress":
        project = replace(Project(), start=date(2020, 1, 1), end=date(2025, 1, 3), step_minutes=5)
    else:
        project = CASES[args.case]
    if args.convergence and args.case == "stress":
        parser.error("Use an annual site for convergence.")
    baseline = measured(project)
    result = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "pvlib": pvlib.__version__,
        "logical_cpu_count": psutil.cpu_count(),
        "case": args.case,
        "latitude": project.site.latitude,
        "longitude": project.site.longitude,
        "timezone": project.site.timezone,
        "start": project.start.isoformat(),
        "end": project.end.isoformat(),
        "default": baseline,
    }
    if args.convergence:
        result.update(convergence(project))
    result["peak_rss_mib"] = peak_rss() / 1024**2
    body = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(body, encoding="utf-8")
    print(body, end="")
    if args.check:
        elapsed = baseline["preparation_seconds"] + baseline["solve_seconds"]
        if elapsed > 90 or result["peak_rss_mib"] > 1536:
            raise SystemExit("Resource check exceeded 90 s or 1,536 MiB peak RSS.")


if __name__ == "__main__":
    main()
