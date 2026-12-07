import numpy as np
import pandas as pd

from .config import MONTHS, SEASONS


def integrate(irradiance, hours):
    return float(np.sum(irradiance * hours, dtype=np.float64) / 1000)


def electric_energy(irradiation, panel):
    return irradiation * panel.area * panel.efficiency * (1 - panel.losses)


def calendar_seasons(days):
    months = days.month.to_numpy()
    season = np.asarray(SEASONS)[(months % 12) // 3]
    year = days.year.to_numpy() + (months == 12)
    return year, season


def objective_mask(days, objective):
    if objective == "annual":
        return np.ones(len(days), dtype=bool)
    if objective in SEASONS:
        return calendar_seasons(days)[1] == objective
    return days.month.to_numpy() == MONTHS.index(objective) + 1


def aggregate(grid, solar, irradiance, plane, baseline, panel):
    daylight = solar.elevation > 0
    data = pd.DataFrame(
        {
            "hours": grid.hours,
            "observed_hours": grid.hours * irradiance.observed,
            "daylight_hours": grid.hours * daylight,
            "observed_daylight_hours": grid.hours * daylight * irradiance.observed,
            "ghi_kwh_m2": irradiance.ghi * grid.hours / 1000,
            "direct_kwh_m2": plane.direct * grid.hours / 1000,
            "diffuse_kwh_m2": plane.diffuse * grid.hours / 1000,
            "ground_kwh_m2": plane.ground * grid.hours / 1000,
            "poa_kwh_m2": plane.total * grid.hours / 1000,
            "electricity_kwh": electric_energy(plane.total * grid.hours / 1000, panel),
            "horizontal_electricity_kwh": electric_energy(
                baseline.total * grid.hours / 1000, panel
            ),
        }
    )
    years, seasons = calendar_seasons(grid.days)
    groups = {
        "daily": grid.days.to_period("D"),
        "monthly": grid.days.to_period("M"),
        "seasonal": pd.Index(np.char.add(np.char.add(years.astype(str), " "), seasons)),
        "annual": grid.days.to_period("Y"),
    }
    tables = {}
    for name, periods in groups.items():
        table = data.groupby(periods, sort=False).sum().rename_axis("period")
        hours = table.daylight_hours.where(table.daylight_hours > 0)
        table["daylight_coverage_pct"] = table.observed_daylight_hours.div(hours) * 100
        no_daylight_data = (table.daylight_hours > 0) & (table.observed_daylight_hours == 0)
        table.loc[no_daylight_data, table.columns.str.contains("kwh")] = np.nan
        tables[name] = table
    return tables
