import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from solarangle.analysis import Cancelled, run
from solarangle.config import Project, Site
from solarangle.exporting import export_bundle
from solarangle.irradiance import WEATHER
from solarangle.persistence import open_project, save_project

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "denver_weather_example.json"


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (" " * (256 * 1024 + 1), "exceeds 256 KiB"),
        ('{"version": 1, "fields":' + "[" * 2000 + "]" * 2000 + "}", "invalid fields"),
    ],
    ids=("oversize-file", "deeply-nested-json"),
)
def test_project_load_bounds(tmp_path, content, message):
    path = tmp_path / "project.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        open_project(path)


def test_project_round_trip_and_weather_example(tmp_path):
    project = open_project(EXAMPLE)
    saved = tmp_path / "example.json"
    save_project(saved, project)
    assert open_project(saved) == project
    stored_path = Path(json.loads(saved.read_text(encoding="utf-8"))["weather_path"])
    different_drives = saved.drive.casefold() != project.weather_path.drive.casefold()
    assert stored_path.is_absolute() == different_drives

    local_weather = tmp_path / "weather.csv"
    local_weather.write_bytes(project.weather_path.read_bytes())
    local_project = replace(project, weather_path=local_weather)
    save_project(saved, local_project)
    assert Path(json.loads(saved.read_text(encoding="utf-8"))["weather_path"]) == Path(
        "weather.csv"
    )
    assert open_project(saved) == local_project
    saved.write_text('{"version": 999}', encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported"):
        open_project(saved)
    saved.write_text('{"version": 1}', encoding="utf-8")
    with pytest.raises(ValueError, match="invalid fields"):
        open_project(saved)
    result = run(project)
    assert result.prepared.irradiance.source == WEATHER
    assert result.prepared.irradiance.inconsistent_records == 0
    assert 85 < result.coverage < 100
    assert result.warnings
    assert np.count_nonzero(~result.prepared.irradiance.observed) == 3
    assert result.search.best.irradiation > 0
    for name in ("daily", "monthly", "seasonal", "annual"):
        assert result.tables[name].electricity_kwh.sum() == pytest.approx(result.electricity)


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("time,ghi,dni,dhi\n", "Missing weather columns"),
        ("timestamp,ghi,ghi,dni,dhi\n", "duplicate column"),
        ("timestamp,ghi,dni,dhi\n2025-01-01T10:00,500,700,100\n", "explicit numeric UTC offset"),
        ("timestamp,ghi,dni,dhi\n2025-01-01T10:00Z,500,700,100,2\n", "number of CSV columns"),
        ("timestamp,ghi,dni,dhi\n2025-01-01T10:00Z,500,-700,100\n", "finite"),
        ("timestamp,ghi,dni,dhi\n2025-01-01T10:00Z,inf,700,100\n", "finite"),
        ("timestamp,ghi,dni,dhi\n2025-01-01T10:00Z,500,seven,100\n", "Unable to parse"),
        ("timestamp,ghi,dni,dhi\n2025-01-01T10:05Z,500,700,100\n", "do not align"),
        ("timestamp,ghi,dni,dhi\n2025-01-01T00:00Z,500,700,100\n", "no complete overlapping"),
        (
            "timestamp,ghi,dni,dhi\n2025-01-01T13:00Z,500,700,100\n2025-01-01T14:00+01:00,500,700,100\n",
            "unique and sorted",
        ),
    ],
)
def test_weather_rejects_malformed_and_misaligned_inputs(tmp_path, text, error):
    path = tmp_path / "weather.csv"
    path.write_text(text, encoding="utf-8")
    day = date(2025, 1, 1)
    project = Project(
        site=Site(0, 0, 0, "UTC"), start=day, end=day, step_minutes=60, weather_path=path
    )
    with pytest.raises(ValueError, match=error):
        run(project)


def test_dst_weather_offsets_and_nighttime(tmp_path):
    path = tmp_path / "weather.csv"
    path.write_text(
        "timestamp,ghi,dni,dhi\n"
        "2024-11-03T01:00-06:00,20,20,20\n"
        "2024-11-03T01:00-07:00,20,20,20\n"
        "2024-11-03T12:00-07:00,100,700,100\n",
        encoding="utf-8",
    )
    day = date(2024, 11, 3)
    result = run(Project(start=day, end=day, step_minutes=60, weather_path=path))
    source = result.prepared.irradiance
    assert source.observed.sum() == 3
    assert source.nighttime_records == 2
    assert source.inconsistent_records == 1
    assert np.all(source.dni[result.prepared.solar.elevation < 0] == 0)
    assert result.tables["daily"].hours.iloc[0] == 25


def test_export_contents_and_cancel_cleanup(tmp_path):
    result = run(open_project(EXAMPLE))
    destination = export_bundle(tmp_path, result, {"solar_path": b"image"}, date(2025, 6, 22))
    assert {file.name for file in destination.iterdir()} == {
        "annual.csv",
        "comparison.csv",
        "daily.csv",
        "heatmap.csv",
        "intervals.csv",
        "monthly.csv",
        "near_optimal.csv",
        "report.html",
        "seasonal.csv",
        "solar_path.png",
    }
    intervals = pd.read_csv(destination / "intervals.csv")
    assert len(intervals) == 72
    assert intervals.poa_total_w_m2.isna().sum() == 3
    assert intervals.electricity_kwh.sum() == pytest.approx(result.electricity, rel=1e-7)
    assert "Weather-based estimate" in (destination / "report.html").read_text(encoding="utf-8")

    def cancel():
        raise Cancelled

    with pytest.raises(Cancelled):
        export_bundle(tmp_path, result, {}, date(2025, 6, 22), cancel)
    assert list(tmp_path.iterdir()) == [destination]


def test_month_without_sunlight_measurements_is_blank():
    result = run(replace(open_project(EXAMPLE), end=date(2025, 7, 1)))
    assert np.isnan(result.tables["monthly"].loc["2025-07", "electricity_kwh"])
