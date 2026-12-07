from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from solarangle.analysis import prepare
from solarangle.config import Bounds, Orientation, Project, Site
from solarangle.persistence import save_project


def main():
    directory = Path(__file__).resolve().parents[1] / "examples"
    directory.mkdir(exist_ok=True)
    save_project(directory / "denver_clear_sky.json", Project())
    cape_town = Project(
        site=Site(-33.92, 18.42, 25, "Africa/Johannesburg"),
        bounds=Bounds(10, 70, 315, 45),
        custom=(Orientation(32, 0), Orientation(20, 45)),
        objective="JJA",
    )
    save_project(directory / "cape_town_winter.json", cape_town)
    weather = Project(start=date(2025, 6, 21), end=date(2025, 6, 23), step_minutes=60)
    prepared = prepare(weather, lambda: None, lambda *_: None)
    model = prepared.irradiance
    hours = np.arange(len(model.dni))
    dni = model.dni * (0.50 + 0.28 * np.cos(hours / 3.2))
    dhi = model.dhi * (1.05 + 0.22 * np.sin(hours / 4))
    ghi = dhi + dni * np.maximum(0, prepared.vectors[2])
    measurements = pd.DataFrame(
        {
            "timestamp": prepared.grid.starts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "ghi": ghi,
            "dni": dni,
            "dhi": dhi,
        }
    )
    measurements.loc[20, "dhi"] = np.nan
    measurements = measurements.drop([41, 42])
    path = directory / "denver_synthetic_weather.csv"
    measurements.to_csv(path, index=False, float_format="%.5f")
    save_project(directory / "denver_weather_example.json", replace(weather, weather_path=path))


if __name__ == "__main__":
    main()
