from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import Orientation, Project
from .energy import aggregate, electric_energy, objective_mask
from .geometry import SolarPosition, TimeGrid, make_time_grid, solar_position, sun_vectors
from .irradiance import Irradiance, Plane, clear_sky, import_weather, transpose
from .optimization import Candidate, Objective, Search, optimize


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Prepared:
    grid: TimeGrid
    solar: SolarPosition
    irradiance: Irradiance
    vectors: tuple[np.ndarray, ...]


@dataclass(frozen=True)
class Result:
    project: Project
    prepared: Prepared
    search: Search
    comparisons: tuple[tuple[str, Candidate], ...]
    plane: Plane
    tables: dict[str, pd.DataFrame]
    coverage: float | None
    objective_coverage: float | None
    warnings: tuple[str, ...]

    @property
    def electricity(self):
        return electric_energy(self.search.best.irradiation, self.project.panel)

    @property
    def improvement(self):
        horizontal = self.comparisons[1][1].irradiation
        if horizontal > 0 and self.project.panel.losses < 1:
            return 100 * (self.search.best.irradiation / horizontal - 1)
        return None


def prepare(project, check_cancel, progress):
    progress(2, "Building the local-time grid")
    grid = make_time_grid(project)
    if not len(grid.starts):
        raise ValueError("The chosen local date range contains no elapsed time.")
    check_cancel()
    progress(8, "Calculating solar position")
    solar = solar_position(grid.midpoints, project.site)
    check_cancel()
    progress(19, "Preparing irradiance")
    source = (
        import_weather(project.weather_path, grid, solar, check_cancel)
        if project.weather_path is not None
        else clear_sky(grid, solar, project.site)
    )
    check_cancel()
    return Prepared(grid, solar, source, sun_vectors(solar))


def daylight_coverage(weights, observed, eligible):
    hours = np.sum(weights[eligible])
    return float(np.sum(weights[eligible & observed]) / hours * 100) if hours else None


def solve(project, prepared, check_cancel, progress, steps=(10, 2, 0.5)):
    grid, solar, model, vectors = (
        prepared.grid,
        prepared.solar,
        prepared.irradiance,
        prepared.vectors,
    )
    mask = objective_mask(grid.days, project.objective)
    if not mask.any():
        raise ValueError(
            f"No intervals match the {project.objective} objective in this date range."
        )
    daylight = solar.elevation > 0
    coverage = daylight_coverage(grid.hours, model.observed, daylight)
    objective_coverage = daylight_coverage(grid.hours, model.observed, daylight & mask)
    if objective_coverage == 0:
        raise ValueError("No complete daylight weather observations match the selected objective.")
    warnings = []
    if coverage is not None and coverage < 100:
        warnings.append(
            f"Daylight coverage is {coverage:.1f}% across the date range. Weather gaps are "
            "excluded from energy totals without infilling or extrapolation."
        )
    if objective_coverage is not None and objective_coverage < 100:
        warnings.append(
            f"Daylight coverage for the optimization objective is {objective_coverage:.1f}%."
        )
    if model.nighttime_records:
        warnings.append(f"Set {model.nighttime_records:,} positive nighttime records to zero.")
    if model.inconsistent_records:
        warnings.append(
            f"{model.inconsistent_records:,} daylight records disagree with horizontal irradiance "
            "closure. Measured channels are retained."
        )
    comparisons = (
        ("Horizontal", Orientation(0, 0)),
        (
            "Latitude tilt",
            Orientation(abs(project.site.latitude), 180 if project.site.latitude >= 0 else 0),
        ),
        *((f"Custom {index}", orientation) for index, orientation in enumerate(project.custom, 1)),
    )
    score = Objective(vectors, model, grid.hours, mask, project.panel.albedo)
    search = optimize(
        score,
        project.bounds,
        [orientation for _, orientation in comparisons],
        check_cancel,
        progress,
        steps,
    )
    if search.best.irradiation == 0:
        warnings.append(
            "The objective has zero irradiation. No orientation advantage can be inferred."
        )
    results = (("Best evaluated", search.best),) + tuple(
        (name, Candidate(orientation, score(orientation), project.bounds.contains(orientation)))
        for name, orientation in comparisons
    )
    if any(not entry.eligible for _, entry in results):
        warnings.append("Baselines outside the search bounds are shown for comparison only.")
    check_cancel()
    progress(95, "Integrating calendar totals")
    plane = transpose(model, vectors, search.best.orientation, project.panel.albedo)
    horizontal = transpose(model, vectors, Orientation(0, 0), project.panel.albedo)
    totals = aggregate(grid, solar, model, plane, horizontal, project.panel)
    check_cancel()
    progress(100, "Analysis complete")
    return Result(
        project,
        prepared,
        search,
        results,
        plane,
        totals,
        coverage,
        objective_coverage,
        tuple(warnings),
    )


def run(project, check_cancel=lambda: None, progress=lambda value, message: None):
    return solve(project, prepare(project, check_cancel, progress), check_cancel, progress)
