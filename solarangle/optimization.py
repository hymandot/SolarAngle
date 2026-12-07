from dataclasses import dataclass

import numpy as np

from .config import Bounds, Orientation
from .geometry import panel_normal


@dataclass(frozen=True)
class Candidate:
    orientation: Orientation
    irradiation: float
    eligible: bool = True


@dataclass(frozen=True)
class Search:
    best: Candidate
    near: tuple[Candidate, ...]
    near_count: int
    count: int
    tilts: np.ndarray
    azimuths: np.ndarray
    heatmap: np.ndarray


class Objective:
    def __init__(self, vectors, model, hours, mask, albedo):
        beam = model.dni * hours / 1000
        active = mask & (beam > 0)
        self.east, self.north, self.up = (component[active] for component in vectors)
        self.beam = beam[active]
        self.diffuse = np.sum(model.dhi[mask] * hours[mask]) / 1000
        self.ground = np.sum(model.ghi[mask] * hours[mask]) * albedo / 1000

    def __call__(self, orientation):
        east, north, up = panel_normal(orientation)
        cosine = self.east * east + self.north * north + self.up * up
        beam = np.sum(np.clip(cosine, 0, 1) * self.beam)
        sky_view = (1 + up) / 2
        return float(beam + self.diffuse * sky_view + self.ground * (1 - sky_view))


def search_axis(lower, upper, step, include_upper=True):
    points = lower + np.arange(int(np.ceil((upper - lower) / step))) * step
    points = points[points < upper - 1e-8]
    if include_upper or not len(points):
        points = np.append(points, upper)
    return points


def optimize(score, bounds: Bounds, baselines, check_cancel, progress, steps=(10, 2, 0.5)):
    tilts = search_axis(bounds.tilt_min, bounds.tilt_max, steps[0])
    azimuths = search_axis(0, bounds.azimuth_span, steps[0], bounds.azimuth_span < 360)
    cache = {}

    def evaluate(tilt, azimuth):
        check_cancel()
        key = (round(float(tilt), 10), round(float(azimuth % 360), 10) % 360)
        if key not in cache:
            orientation = Orientation(float(tilt), float(azimuth % 360))
            cache[key] = Candidate(orientation, score(orientation))
        return cache[key]

    def distance(first, second):
        azimuth = abs(first.orientation.azimuth - second.orientation.azimuth)
        return max(
            abs(first.orientation.tilt - second.orientation.tilt), min(azimuth, 360 - azimuth)
        )

    heatmap = np.empty((len(tilts), len(azimuths)), dtype=np.float64)
    for row, tilt in enumerate(tilts):
        for column, offset in enumerate(azimuths):
            heatmap[row, column] = evaluate(tilt, offset + bounds.azimuth_start).irradiation
        progress(30 + int(43 * (row + 1) / len(tilts)), "Evaluating coarse grid")
    for orientation in baselines:
        if bounds.contains(orientation):
            evaluate(orientation.tilt, orientation.azimuth)
    for index, (radius, step) in enumerate(zip(steps, steps[1:]), start=1):
        seeds = []
        for candidate in sorted(cache.values(), key=lambda entry: -entry.irradiation):
            if all(distance(candidate, previous) > radius for previous in seeds):
                seeds.append(candidate)
            if len(seeds) == 3:
                break
        for seed in seeds:
            tilt = seed.orientation.tilt
            angle = (seed.orientation.azimuth - bounds.azimuth_start) % 360
            if 360 - angle < 1e-8:
                angle = 0
            angle_low, angle_high = angle - radius, angle + radius
            if bounds.azimuth_span < 360:
                angle_low, angle_high = max(0, angle_low), min(bounds.azimuth_span, angle_high)
            local_tilts = search_axis(
                max(bounds.tilt_min, tilt - radius), min(bounds.tilt_max, tilt + radius), step
            )
            local_angles = search_axis(angle_low, angle_high, step)
            for tilt in local_tilts:
                for offset in local_angles:
                    evaluate(tilt, offset + bounds.azimuth_start)
        progress(73 + int(19 * index / (len(steps) - 1)), "Refining promising orientations")
    ordered = sorted(cache.values(), key=lambda entry: -entry.irradiation)
    best = ordered[0]
    near = [
        candidate
        for candidate in ordered
        if best.irradiation > 0 and candidate.irradiation >= 0.99 * best.irradiation
    ]
    representative = []
    for candidate in near:
        if candidate.orientation.tilt == 0 and any(
            previous.orientation.tilt == 0 for previous in representative
        ):
            continue
        if all(distance(candidate, previous) >= 2 for previous in representative):
            representative.append(candidate)
        if len(representative) == 12:
            break
    return Search(
        best,
        tuple(representative),
        len(near),
        len(cache),
        tilts,
        azimuths + bounds.azimuth_start,
        heatmap,
    )
