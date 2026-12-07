from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from pvlib.solarposition import get_solarposition

from .config import Orientation, Project, Site


@dataclass(frozen=True)
class TimeGrid:
    starts: pd.DatetimeIndex
    midpoints: pd.DatetimeIndex
    days: pd.DatetimeIndex
    hours: np.ndarray
    zone: ZoneInfo


@dataclass(frozen=True)
class SolarPosition:
    elevation: np.ndarray
    zenith: np.ndarray
    apparent_zenith: np.ndarray
    azimuth: np.ndarray


def first_true(lower, upper, predicate):
    while lower < upper:
        mid = (lower + upper) // 2
        if predicate(mid):
            upper = mid
        else:
            lower = mid + 1
    return lower


def midnight_boundaries(day, zone):
    naive = datetime.combine(day, time.min)
    first, second = sorted(naive.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1))
    lower, upper = int(first.timestamp()), int(second.timestamp())
    if first.astimezone(zone).replace(tzinfo=None) != naive:
        return (
            first_true(
                lower, upper, lambda stamp: datetime.fromtimestamp(stamp, zone).date() >= day
            ),
        )
    if lower != upper and datetime.fromtimestamp(upper - 1, zone).date() < day:
        rollback = first_true(
            lower, upper - 1, lambda stamp: datetime.fromtimestamp(stamp, zone).date() < day
        )
        return lower, rollback, upper
    return (lower,)


def make_time_grid(project: Project) -> TimeGrid:
    zone = ZoneInfo(project.site.timezone)
    count = (project.end - project.start).days + 2
    boundaries = np.array(
        sorted(
            {
                bound
                for index in range(count)
                for bound in midnight_boundaries(project.start + timedelta(days=index), zone)
            }
        ),
        dtype=np.int64,
    )
    segment_dates = [datetime.fromtimestamp(int(bound), zone).date() for bound in boundaries[:-1]]
    days = pd.DatetimeIndex(segment_dates)
    included = np.array([project.start <= day <= project.end for day in segment_dates], dtype=bool)
    step_seconds = project.step_minutes * 60
    day_lengths = np.diff(boundaries)
    intervals = np.where(included, (day_lengths + step_seconds - 1) // step_seconds, 0)
    day_indices = np.repeat(np.arange(len(days)), intervals)
    offsets = np.arange(len(day_indices)) - np.repeat(np.cumsum(intervals) - intervals, intervals)
    start_seconds = boundaries[day_indices] + offsets * step_seconds
    durations = np.minimum(step_seconds, boundaries[day_indices + 1] - start_seconds)
    return TimeGrid(
        pd.to_datetime(start_seconds, unit="s", utc=True),
        pd.to_datetime(start_seconds + durations / 2, unit="s", utc=True),
        days.take(day_indices),
        durations / 3600,
        zone,
    )


def solar_position(times: pd.DatetimeIndex, site: Site) -> SolarPosition:
    solar = get_solarposition(
        times, site.latitude, site.longitude, altitude=site.altitude, method="nrel_numpy"
    )
    return SolarPosition(
        solar.elevation.to_numpy(dtype=np.float64),
        solar.zenith.to_numpy(dtype=np.float64),
        solar.apparent_zenith.to_numpy(dtype=np.float64),
        solar.azimuth.to_numpy(dtype=np.float64) % 360,
    )


def sun_vectors(solar: SolarPosition):
    zenith, azimuth = np.deg2rad(solar.apparent_zenith), np.deg2rad(solar.azimuth)
    horizontal = np.sin(zenith)
    return horizontal * np.sin(azimuth), horizontal * np.cos(azimuth), np.cos(zenith)


def panel_normal(orientation: Orientation):
    tilt, azimuth = np.deg2rad([orientation.tilt, orientation.azimuth])
    return np.sin(tilt) * np.sin(azimuth), np.sin(tilt) * np.cos(azimuth), np.cos(tilt)


def incidence_cosine(vectors, orientation):
    east, north, up = vectors
    normal_east, normal_north, normal_up = panel_normal(orientation)
    return np.clip(east * normal_east + north * normal_north + up * normal_up, -1, 1)


def incidence_angle(vectors, orientation):
    return np.rad2deg(np.arccos(incidence_cosine(vectors, orientation)))
