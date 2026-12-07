from dataclasses import dataclass
from datetime import date
from math import isfinite
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SEASONS = ("DJF", "MAM", "JJA", "SON")
STEPS = (5, 10, 15, 30, 60)


def bounded(name: str, value: float, lower: float, upper: float) -> None:
    if type(value) not in (int, float) or not isfinite(value) or not lower <= value <= upper:
        raise ValueError(f"{name} must be a number from {lower:g} to {upper:g}.")


@dataclass(frozen=True)
class Site:
    latitude: float = 39.74
    longitude: float = -104.99
    altitude: float = 1609
    timezone: str = "America/Denver"

    def __post_init__(self):
        bounded("Latitude", self.latitude, -90, 90)
        bounded("Longitude", self.longitude, -180, 180)
        bounded("Altitude", self.altitude, -500, 9000)
        if not isinstance(self.timezone, str) or not self.timezone:
            raise ValueError("Enter an IANA timezone such as America/Denver.")
        try:
            ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValueError(f"Unknown IANA timezone: {self.timezone}") from error


@dataclass(frozen=True)
class Panel:
    area: float = 2
    efficiency: float = 0.20
    losses: float = 0.14
    albedo: float = 0.20

    def __post_init__(self):
        bounded("Panel area (m²)", self.area, 0.01, 1_000_000)
        bounded("Efficiency", self.efficiency, 0.001, 1)
        bounded("System losses", self.losses, 0, 1)
        bounded("Ground albedo", self.albedo, 0, 1)


@dataclass(frozen=True)
class Orientation:
    tilt: float = 35
    azimuth: float = 180

    def __post_init__(self):
        bounded("Tilt", self.tilt, 0, 90)
        bounded("Azimuth", self.azimuth, 0, 360)
        object.__setattr__(self, "azimuth", self.azimuth % 360)


@dataclass(frozen=True)
class Bounds:
    tilt_min: float = 0
    tilt_max: float = 90
    azimuth_start: float = 0
    azimuth_end: float = 360

    def __post_init__(self):
        bounded("Minimum tilt", self.tilt_min, 0, 90)
        bounded("Maximum tilt", self.tilt_max, self.tilt_min, 90)
        bounded("Start azimuth", self.azimuth_start, 0, 360)
        bounded("End azimuth", self.azimuth_end, 0, 360)

    @property
    def azimuth_span(self):
        difference = self.azimuth_end - self.azimuth_start
        return 360 if difference == 360 else difference % 360

    def contains(self, orientation: Orientation) -> bool:
        offset = (orientation.azimuth - self.azimuth_start) % 360
        return self.tilt_min <= orientation.tilt <= self.tilt_max and (
            offset <= self.azimuth_span + 1e-8 or 360 - offset < 1e-8
        )


@dataclass(frozen=True)
class Project:
    site: Site = Site()
    panel: Panel = Panel()
    start: date = date(2025, 1, 1)
    end: date = date(2025, 12, 31)
    step_minutes: int = 15
    objective: str = "annual"
    bounds: Bounds = Bounds()
    custom: tuple[Orientation, ...] = (Orientation(),)
    weather_path: Path | None = None

    def __post_init__(self):
        if type(self.start) is not date or type(self.end) is not date:
            raise ValueError("Use valid start and end dates.")
        if not date(1900, 1, 1) <= self.start <= self.end <= date(2100, 12, 31):
            raise ValueError("Choose ordered dates between 1900 and 2100.")
        if (self.end - self.start).days >= 1830:
            raise ValueError("Choose a date range of at most 1,830 local days.")
        if type(self.step_minutes) is not int or self.step_minutes not in STEPS:
            raise ValueError(f"Choose an interval of {', '.join(map(str, STEPS))} minutes.")
        choices = ("annual", *SEASONS, *MONTHS)
        if self.objective not in choices:
            raise ValueError("Choose a valid annual, seasonal or monthly objective.")
        if not isinstance(self.site, Site) or not isinstance(self.panel, Panel):
            raise ValueError("Use a valid site and panel.")
        if not isinstance(self.bounds, Bounds):
            raise ValueError("Use valid orientation constraints.")
        if not isinstance(self.custom, tuple) or len(self.custom) > 12:
            raise ValueError("Use at most 12 custom orientations.")
        if any(not isinstance(orientation, Orientation) for orientation in self.custom):
            raise ValueError("Use valid custom orientations.")
        if self.weather_path is not None and not isinstance(self.weather_path, Path):
            raise ValueError("Use a valid weather CSV path.")
