import csv
from dataclasses import dataclass
from itertools import batched

import numpy as np
import pandas as pd
from pvlib import atmosphere, clearsky, irradiance

from .config import Orientation, Site
from .geometry import SolarPosition, TimeGrid, incidence_cosine

CLEAR_SKY = "Theoretical clear-sky potential"
WEATHER = "Weather-based estimate"
CHANNELS = ["ghi", "dni", "dhi"]
MAX_WEATHER_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class Irradiance:
    ghi: np.ndarray
    dni: np.ndarray
    dhi: np.ndarray
    observed: np.ndarray
    source: str
    nighttime_records: int = 0
    inconsistent_records: int = 0


@dataclass(frozen=True)
class Plane:
    direct: np.ndarray
    diffuse: np.ndarray
    ground: np.ndarray

    @property
    def total(self):
        return self.direct + self.diffuse + self.ground


def clear_sky(grid: TimeGrid, solar: SolarPosition, site: Site) -> Irradiance:
    daylight = solar.elevation > 0
    values = np.zeros((len(grid.starts), 3), dtype=np.float64)
    if daylight.any():
        times = grid.midpoints[daylight]
        zenith = solar.apparent_zenith[daylight]
        relative = atmosphere.get_relative_airmass(zenith, model="kastenyoung1989")
        absolute = atmosphere.get_absolute_airmass(relative, atmosphere.alt2pres(site.altitude))
        turbidity = clearsky.lookup_linke_turbidity(times, site.latitude, site.longitude)
        data = clearsky.ineichen(
            zenith,
            absolute,
            turbidity.to_numpy(),
            altitude=site.altitude,
            dni_extra=irradiance.get_extra_radiation(times).to_numpy(),
        )
        for index, channel in enumerate(CHANNELS):
            values[daylight, index] = data[channel]
    return Irradiance(*values.T, np.ones(len(grid.starts), dtype=bool), CLEAR_SKY)


def import_weather(path, grid: TimeGrid, solar: SolarPosition, check_cancel) -> Irradiance:
    if path.stat().st_size > MAX_WEATHER_BYTES:
        raise ValueError("Weather CSV must be 64 MiB or smaller.")
    values = np.full((len(grid.starts), 3), np.nan, dtype=np.float64)
    latest = None
    outside_grid = 0
    earliest, latest_day = grid.days.min(), grid.days.max()
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            columns = next(reader, [])
            missing_columns = set(["timestamp", *CHANNELS]) - set(columns)
            if missing_columns:
                raise ValueError(f"Missing weather columns: {', '.join(sorted(missing_columns))}.")
            if len(columns) != len(set(columns)):
                raise ValueError("Weather CSV contains duplicate column names.")
            for batch in batched((row for row in reader if row), 40_000):
                check_cancel()
                if any(len(row) != len(columns) for row in batch):
                    raise ValueError(
                        "Every weather CSV record must match the number of CSV columns."
                    )
                chunk = pd.DataFrame.from_records(batch, columns=columns)
                valid_offsets = chunk.timestamp.str.fullmatch(
                    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})",
                    na=False,
                )
                if not valid_offsets.all():
                    raise ValueError("Use ISO timestamps with Z or an explicit numeric UTC offset.")
                timestamps = pd.DatetimeIndex(
                    pd.to_datetime(chunk.timestamp, format="ISO8601", utc=True)
                )
                if timestamps.has_duplicates or not timestamps.is_monotonic_increasing:
                    raise ValueError("Weather timestamps must be unique and sorted in UTC.")
                if len(timestamps) and latest is not None and timestamps[0] <= latest:
                    raise ValueError("Weather timestamps must be unique and sorted in UTC.")
                if len(timestamps):
                    latest = timestamps[-1]
                channels = chunk[CHANNELS].replace(r"^\s*$", np.nan, regex=True)
                raw = channels.apply(pd.to_numeric, errors="raise").to_numpy(dtype=np.float64)
                invalid = ~np.isnan(raw) & (~np.isfinite(raw) | (raw < 0) | (raw > 2000))
                if invalid.any():
                    raise ValueError("Weather irradiance must be blank or finite and 0–2,000 W/m².")
                indices = grid.starts.get_indexer(timestamps)
                matched = indices >= 0
                if not matched.all():
                    local_days = (
                        timestamps[~matched].tz_convert(grid.zone).tz_localize(None).normalize()
                    )
                    outside_grid += np.count_nonzero(
                        (local_days >= earliest) & (local_days <= latest_day)
                    )
                values[indices[matched]] = raw[matched]
    except (csv.Error, UnicodeError) as error:
        raise ValueError(f"Invalid weather CSV: {error}") from error
    if outside_grid:
        raise ValueError(
            f"{outside_grid:,} weather timestamps inside the date range do not align with "
            "interval starts. Check timezone and time step."
        )
    complete = np.isfinite(values).all(axis=1)
    daylight = solar.elevation > 0
    if not complete.any() or (daylight.any() and not (complete & daylight).any()):
        raise ValueError(
            "Weather CSV contains no complete overlapping observations for the modeled sunlight."
        )
    nighttime = int(np.count_nonzero(complete & ~daylight & (values > 0).any(axis=1)))
    horizontal_beam = values[:, 1] * np.maximum(np.cos(np.deg2rad(solar.apparent_zenith)), 0)
    error = np.abs(values[:, 0] - values[:, 2] - horizontal_beam)
    tolerance = np.maximum(75, 0.2 * values[:, 0])
    inconsistent = int(np.count_nonzero(complete & daylight & (error > tolerance)))
    values[~complete | ~daylight] = 0
    return Irradiance(*values.T, complete, WEATHER, nighttime, inconsistent)


def transpose(source: Irradiance, vectors, orientation: Orientation, albedo: float) -> Plane:
    tilt = np.deg2rad(orientation.tilt)
    sky_view = (1 + np.cos(tilt)) / 2
    return Plane(
        source.dni * np.maximum(incidence_cosine(vectors, orientation), 0),
        source.dhi * sky_view,
        source.ghi * albedo * (1 - sky_view),
    )
