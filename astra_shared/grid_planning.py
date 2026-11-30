"""Exact, bounded planning for Astra coverage grids.

The radio engine owns grid generation.  This module mirrors its axis rules so
clients can count and admit a request before allocating a potentially very
large mesh.  Materialisation is intentionally separate from planning.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Callable

import numpy as np

ENGINE_MIN_STEP_KM = 0.001
ENGINE_MAX_STEP_KM = 100.0
ENGINE_MAX_GRID_POINTS = 100_000
_LAT_KM_TO_DEG = 1.0 / 110.574


@dataclass(frozen=True)
class GridPlan:
    """A non-materialised pair of grid axes and their engine bounds."""

    mode: str
    lat_start: float
    lat_stop: float
    lat_step_deg: float
    lon_start: float
    lon_stop: float
    lon_step_deg: float
    lat_steps: int
    lon_steps: int
    bounds: dict
    span_center_lat: float | None = None
    capped_longitude: bool = False

    @property
    def point_count(self) -> int:
        return self.lat_steps * self.lon_steps


@dataclass(frozen=True)
class AdmissionResult:
    """Outcome of a requested-step-first bounded coarsening search."""

    accepted: bool
    effective_step_km: float | None
    plan: GridPlan | None
    adjusted: bool
    point_count_at_max_step: int


def _arange_step(start: float, step: float) -> float:
    """Match NumPy's effective arange increment without allocating an axis."""
    effective = float(np.float64(start + step) - np.float64(start))
    if not math.isfinite(effective) or effective <= 0.0:
        raise ValueError("grid step is too small for its coordinate magnitude")
    return effective


def _arange_count(start: float, stop: float, step: float) -> int:
    """Count ``np.arange(start, stop, step)`` without allocating it."""
    if stop <= start:
        return 0
    effective = _arange_step(start, step)
    return max(0, int(math.ceil((stop - start) / effective)))


def _kept_span_lat_count(start: float, stop: float, step: float, centre_lat: float) -> tuple[int, float, float]:
    """Return kept pole-safe rows and their first/last coordinate.

    Radio #71 retains rows within 1e-9 of a pole, clips those rows to the pole,
    and uses the centre latitude if a coarse request would otherwise contain no
    valid row.
    """
    total = _arange_count(start, stop, step)
    if total == 0:
        return 1, float(centre_lat), float(centre_lat)
    actual = _arange_step(start, step)
    first = max(0, int(math.ceil((-90.0 - 1e-9 - start) / actual)))
    last = min(total - 1, int(math.floor((90.0 + 1e-9 - start) / actual)))
    if first > last:
        return 1, float(centre_lat), float(centre_lat)
    first_value = float(np.clip(start + first * actual, -90.0, 90.0))
    last_value = float(np.clip(start + last * actual, -90.0, 90.0))
    return last - first + 1, first_value, last_value


def plan_bbox_grid(bbox: tuple[float, float, float, float], step_km: float) -> GridPlan:
    """Plan the engine's bbox grid with its centre-latitude and 1e-9 rule."""
    west, south, east, north = (float(value) for value in bbox)
    _validate_step(step_km)
    _validate_bbox(west, south, east, north)
    centre_lat = (south + north) / 2.0
    lon_km_to_deg = 1.0 / (111.320 * math.cos(math.radians(centre_lat)) + 1e-9)
    lat_step = step_km * _LAT_KM_TO_DEG
    lon_step = step_km * lon_km_to_deg
    lat_stop = north + lat_step * 0.5
    lon_stop = east + lon_step * 0.5
    lat_steps = _arange_count(south, lat_stop, lat_step)
    lon_steps = _arange_count(west, lon_stop, lon_step)
    bounds = {
        "west": west,
        "south": south,
        "east": east,
        "north": north,
        "latSteps": lat_steps,
        "lonSteps": lon_steps,
        "effectiveLatStepDeg": lat_step,
        "effectiveLonStepDeg": lon_step,
        "boundsSchemaVersion": 2,
        "latStep": lat_step,
        "lonStep": lon_step,
    }
    return GridPlan("bbox", south, lat_stop, lat_step, west, lon_stop, lon_step, lat_steps, lon_steps, bounds)


def plan_span_grid(center_lat: float, center_lon: float, span_km: float, step_km: float) -> GridPlan:
    """Plan Radio #71's pole-safe centre/span grid without allocating axes."""
    _validate_step(step_km)
    if not math.isfinite(span_km) or span_km <= 0.0:
        raise ValueError("span_km must be finite and > 0")
    raw_lon_km_to_deg = 1.0 / (111.320 * math.cos(math.radians(center_lat)))
    capped = raw_lon_km_to_deg > 180.0 / span_km
    lon_km_to_deg = min(raw_lon_km_to_deg, 180.0 / span_km)
    lat_start = center_lat - span_km * _LAT_KM_TO_DEG
    lat_end = center_lat + span_km * _LAT_KM_TO_DEG
    lon_start = center_lon - span_km * lon_km_to_deg
    lon_end = center_lon + span_km * lon_km_to_deg
    lat_step = step_km * _LAT_KM_TO_DEG
    lon_step = step_km * lon_km_to_deg
    lat_steps, first_lat, last_lat = _kept_span_lat_count(
        lat_start, lat_end + lat_step * 0.5, lat_step, center_lat
    )
    lon_steps = _arange_count(lon_start, lon_end + lon_step * 0.5, lon_step)
    if capped and lon_steps > 1:
        last_lon = lon_start + (lon_steps - 1) * _arange_step(lon_start, lon_step)
        if abs(last_lon - lon_start - 360.0) < 1e-9:
            lon_steps -= 1
    south = float(lat_start) if lat_start >= -90.0 else first_lat
    north = float(lat_end) if lat_end <= 90.0 else last_lat
    if south > north:
        north = last_lat
    bounds = {
        "west": float(lon_start),
        "south": south,
        "east": float(lon_end),
        "north": north,
        "latSteps": lat_steps,
        "lonSteps": lon_steps,
        "effectiveLatStepDeg": lat_step,
        "effectiveLonStepDeg": lon_step,
        "boundsSchemaVersion": 2,
        "latStep": lat_step,
        "lonStep": lon_step,
    }
    return GridPlan(
        "span", lat_start, lat_end + lat_step * 0.5, lat_step, lon_start,
        lon_end + lon_step * 0.5, lon_step, lat_steps, lon_steps, bounds,
        span_center_lat=float(center_lat), capped_longitude=capped,
    )


def materialize_axes(plan: GridPlan) -> tuple[np.ndarray, np.ndarray]:
    """Materialise axes only after admission, using the production axis rules."""
    lat = np.arange(plan.lat_start, plan.lat_stop, plan.lat_step_deg)
    lon = np.arange(plan.lon_start, plan.lon_stop, plan.lon_step_deg)
    if plan.mode == "bbox":
        lat = np.clip(lat, -90.0, 90.0)
    else:
        keep = (lat >= -90.0 - 1e-9) & (lat <= 90.0 + 1e-9)
        lat = np.clip(lat[keep], -90.0, 90.0)
        if lat.size == 0:
            lat = np.array([float(plan.span_center_lat)])
        if plan.capped_longitude and lon.size > 1 and abs(lon[-1] - lon[0] - 360.0) < 1e-9:
            lon = lon[:-1]
    return lat, lon


def find_admitted_step(
    planner: Callable[[float], GridPlan], *, requested_step_km: float, limit: int,
    max_step_km: float = ENGINE_MAX_STEP_KM,
) -> AdmissionResult:
    """Accept the requested step first, otherwise repeatedly coarsen and recount.

    The repeated scale is the approved bounded search.  It deliberately does
    not claim monotonicity for centre/span grids; every proposed step is counted
    again before it is returned.
    """
    _validate_step(requested_step_km)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("limit must be a positive integer")
    requested = planner(requested_step_km)
    if requested.point_count <= limit:
        return AdmissionResult(True, requested_step_km, requested, False, planner(max_step_km).point_count)

    step = requested_step_km
    current = requested
    while step < max_step_km:
        scale = max(math.sqrt(current.point_count / limit), 1.001)
        candidate = min(max_step_km, math.ceil(step * scale * 1000.0) / 1000.0)
        if candidate <= step:
            candidate = min(max_step_km, math.ceil((step + 0.001) * 1000.0) / 1000.0)
        current = planner(candidate)
        step = candidate
        if current.point_count <= limit:
            return AdmissionResult(True, step, current, True, planner(max_step_km).point_count)
    return AdmissionResult(False, None, None, False, current.point_count)


def _validate_step(step_km: float) -> None:
    if isinstance(step_km, bool):
        raise ValueError("step_km must be a finite number")
    try:
        value = float(step_km)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("step_km must be a finite number") from None
    if not math.isfinite(value) or not ENGINE_MIN_STEP_KM <= value <= ENGINE_MAX_STEP_KM:
        raise ValueError(f"step_km must be within [{ENGINE_MIN_STEP_KM}, {ENGINE_MAX_STEP_KM}]")


def _validate_bbox(west: float, south: float, east: float, north: float) -> None:
    """Validate the rectangular geometry supported by this release."""
    values = (west, south, east, north)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("bbox coordinates must be finite")
    if not -180.0 <= west <= 180.0 or not -180.0 <= east <= 180.0:
        raise ValueError("bbox longitude must be within [-180, 180]")
    if not -90.0 <= south <= 90.0 or not -90.0 <= north <= 90.0:
        raise ValueError("bbox latitude must be within [-90, 90]")
    if west > east:
        raise ValueError("antimeridian-crossing bboxes are not supported")
    if south > north:
        raise ValueError("bbox south must not exceed north")
