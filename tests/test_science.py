from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest
from pvlib import irradiance as reference
from pvlib.location import Location

from solarangle.analysis import Cancelled, prepare, run
from solarangle.config import Bounds, Orientation, Panel, Project, Site
from solarangle.energy import calendar_seasons, electric_energy, integrate
from solarangle.geometry import (
    SolarPosition,
    incidence_angle,
    make_time_grid,
    solar_position,
    sun_vectors,
)
from solarangle.irradiance import Irradiance, transpose


def vectors(zenith, azimuth):
    zenith = np.asarray(zenith, dtype=np.float64)
    return sun_vectors(SolarPosition(90 - zenith, zenith, zenith, np.array(azimuth, dtype=float)))


def test_required_analytical_cases():
    sun = vectors([60], [180])
    weather = Irradiance(
        np.array([500.0]), np.array([800.0]), np.array([100.0]), np.array([True]), "Test"
    )
    flat = transpose(weather, sun, Orientation(0, 0), 0.2)
    assert incidence_angle(sun, Orientation(0, 0))[0] == pytest.approx(60)
    assert flat.direct[0] == pytest.approx(400)
    assert flat.total[0] == pytest.approx(500)
    tilted = transpose(weather, sun, Orientation(60, 180), 0.2)
    assert tilted.direct[0] == pytest.approx(800)
    assert tilted.diffuse[0] == pytest.approx(75)
    assert tilted.ground[0] == pytest.approx(25)
    assert transpose(weather, sun, Orientation(90, 0), 0.2).direct[0] == 0
    irradiation = integrate(np.full(10, 800.0), np.full(10, 0.5))
    assert irradiation == 4
    assert electric_energy(irradiation, Panel(losses=0)) == 1.6
    assert electric_energy(irradiation, Panel(losses=0.25)) == pytest.approx(1.2)


def test_spa_reference_position_and_longitude():
    time = pd.DatetimeIndex(["2003-10-17T19:30:30Z"])
    site = Site(39.742476, -105.1786, 1830.14, "America/Denver")
    result = solar_position(time, site)
    assert result.azimuth[0] == pytest.approx(194.34024, abs=0.003)
    assert result.apparent_zenith[0] == pytest.approx(50.11162, abs=0.003)
    assert result.elevation[0] + result.zenith[0] == pytest.approx(90)
    left = solar_position(time, Site(0, -180, 0, "UTC"))
    right = solar_position(time, Site(0, 180, 0, "UTC"))
    np.testing.assert_allclose(left.azimuth, right.azimuth, atol=1e-10)
    np.testing.assert_allclose(left.zenith, right.zenith, atol=1e-10)
    a = solar_position(time, Site(0, 0, 0, "UTC"))
    assert abs(a.zenith[0] - left.zenith[0]) > 30


def test_clear_sky_and_transposition_pvlib():
    project = Project(start=date(2025, 6, 21), end=date(2025, 6, 21), step_minutes=15)
    data = prepare(project, lambda: None, lambda *_: None)
    site = project.site
    location = Location(site.latitude, site.longitude, tz=site.timezone, altitude=site.altitude)
    times = data.grid.midpoints
    source = location.get_clearsky(times, model="ineichen")
    day = data.solar.elevation > 0
    for channel in ("ghi", "dni", "dhi"):
        actual = getattr(data.irradiance, channel)
        np.testing.assert_allclose(actual[day], source[channel].to_numpy()[day], atol=1e-9)
        assert np.all(actual[~day] == 0)
    orientation = Orientation(47.0, 193.0)
    expected = reference.get_total_irradiance(
        orientation.tilt,
        orientation.azimuth,
        data.solar.apparent_zenith,
        data.solar.azimuth,
        data.irradiance.dni,
        data.irradiance.ghi,
        data.irradiance.dhi,
        albedo=project.panel.albedo,
        model="isotropic",
    )
    actual = transpose(data.irradiance, data.vectors, orientation, project.panel.albedo)
    for name, component in (
        ("direct", "direct"),
        ("sky_diffuse", "diffuse"),
        ("ground_diffuse", "ground"),
        ("global", "total"),
    ):
        np.testing.assert_allclose(getattr(actual, component), expected[f"poa_{name}"], atol=1e-9)
    np.testing.assert_allclose(
        incidence_angle(data.vectors, orientation),
        reference.aoi(
            orientation.tilt, orientation.azimuth, data.solar.apparent_zenith, data.solar.azimuth
        ),
        atol=1e-9,
    )
    np.testing.assert_allclose(
        transpose(data.irradiance, data.vectors, Orientation(0, 360), 0).total,
        data.irradiance.ghi,
        atol=1e-9,
    )
    assert Orientation(25, 360) == Orientation(25, 0)


@pytest.mark.parametrize(
    ("zone", "day", "hours"),
    [
        ("America/Denver", date(2024, 3, 10), 23),
        ("America/Denver", date(2024, 11, 3), 25),
        ("Australia/Lord_Howe", date(2024, 4, 7), 24.5),
        ("America/Santiago", date(2024, 9, 8), 23),
        ("Pacific/Apia", date(2011, 12, 30), 0),
        ("Asia/Kathmandu", date(2024, 2, 29), 24),
        ("America/St_Johns", date(1988, 10, 29), 26 - 1 / 60),
        ("America/St_Johns", date(1988, 10, 30), 24 + 1 / 60),
    ],
)
def test_time_grid(zone, day, hours):
    grid = make_time_grid(Project(site=Site(timezone=zone), start=day, end=day, step_minutes=60))
    assert grid.hours.sum() == pytest.approx(hours)
    assert grid.starts.is_unique
    assert all(value.date() == day for value in grid.midpoints.tz_convert(zone))
    if zone == "Australia/Lord_Howe":
        assert grid.hours[-1] == 0.5


@pytest.mark.parametrize(
    ("site", "facing"), [(Site(), 180), (Site(-33.92, 18.42, 25, "Africa/Johannesburg"), 0)]
)
def test_calendar_and_hemisphere(site, facing):
    project = Project(site=site, start=date(2024, 1, 1), end=date(2024, 12, 31), step_minutes=60)
    result = run(project)
    difference = abs(result.search.best.orientation.azimuth - facing)
    assert min(difference, 360 - difference) < 15
    assert result.search.best.orientation.tilt > 12
    assert result.tables["annual"].hours.iloc[0] == 8784
    assert len(result.tables["daily"]) == 366
    assert len(result.tables["monthly"]) == 12
    assert len(result.tables["seasonal"]) == 5
    assert "2025 DJF" in result.tables["seasonal"].index
    for table in result.tables.values():
        assert table.poa_kwh_m2.sum() == pytest.approx(result.search.best.irradiation)
        assert table.electricity_kwh.sum() == pytest.approx(result.electricity)
    assert all(
        result.search.best.irradiation >= entry.irradiation for _, entry in result.comparisons
    )
    assert result.search.near[0] == result.search.best
    np.testing.assert_array_equal(
        calendar_seasons(pd.DatetimeIndex(["2024-12-01", "2025-01-01"]))[0], [2025, 2025]
    )


def test_wrapped_constraints_and_objectives():
    project = Project(
        site=Site(-33.92, 18.42, 25, "Africa/Johannesburg"),
        start=date(2025, 3, 1),
        end=date(2025, 5, 31),
        step_minutes=60,
        bounds=Bounds(11.25, 42.8, 350, 10),
        objective="Apr",
        custom=(Orientation(22, 355), Orientation(9, 180)),
    )
    result = run(project)
    assert project.bounds.contains(result.search.best.orientation)
    assert [entry.eligible for _, entry in result.comparisons] == [True, False, True, True, False]
    assert all(
        result.search.best.irradiation >= entry.irradiation
        for _, entry in result.comparisons
        if entry.eligible
    )
    assert result.tables["monthly"].loc["2025-04", "poa_kwh_m2"] == pytest.approx(
        result.search.best.irradiation
    )
    result = run(replace(project, objective="MAM"))
    assert result.tables["seasonal"].loc["2025 MAM", "poa_kwh_m2"] == pytest.approx(
        result.search.best.irradiation
    )
    single = run(replace(project, bounds=Bounds(10, 10, 360, 0)))
    assert single.search.best.orientation == Orientation(10, 0)
    assert single.search.count == 1


@pytest.mark.parametrize(
    ("day", "polar_day"), [(date(2025, 6, 21), True), (date(2025, 12, 21), False)]
)
def test_polar_conditions(day, polar_day):
    result = run(Project(site=Site(90, 0, 0, "UTC"), start=day, end=day, step_minutes=30))
    assert (
        (result.prepared.solar.elevation > 0).all()
        if polar_day
        else (result.prepared.solar.elevation < 0).all()
    )
    assert bool(result.search.best.irradiation > 0) == polar_day
    if not polar_day:
        assert np.all(result.plane.total == 0)
        assert result.improvement is None
        assert result.search.near == ()


def test_invalid_and_cancelled():
    with pytest.raises(ValueError, match="Latitude"):
        Site(latitude=float("nan"))
    with pytest.raises(ValueError, match="Longitude"):
        Site(longitude=181)
    with pytest.raises(ValueError, match="timezone"):
        Site(timezone="America/Nowhere")
    with pytest.raises(ValueError, match="Maximum tilt"):
        Bounds(80, 5)
    with pytest.raises(ValueError, match="No intervals"):
        run(Project(start=date(2025, 5, 1), end=date(2025, 5, 1), objective="Dec"))
    status = []

    def cancel():
        if status and status[-1] >= 30:
            raise Cancelled

    with pytest.raises(Cancelled):
        run(Project(), cancel, lambda value, _: status.append(value))
    assert 30 <= status[-1] < 100
