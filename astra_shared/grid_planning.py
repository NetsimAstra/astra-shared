"""Exact, bounded planning for Astra coverage grids.

The radio engine owns grid generation.  This module mirrors its axis rules so
clients can count and admit a request before allocating a potentially very
large mesh.  Materialisation is intentionally separate from planning.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Callable, Literal

import numpy as np

ENGINE_MIN_STEP_KM = 0.001
ENGINE_MAX_STEP_KM = 100.0
ENGINE_MAX_GRID_POINTS = 100_000
POLYGON_MAX_STEP_KM = 25.0
_LAT_KM_TO_DEG = 1.0 / 110.574


@dataclass(frozen=True)
class GridAxisPlan:
    """Non-allocating description of one production grid axis."""

    start: float
    stop: float
    requested_step: float
    actual_step: float
    first_index: int
    count: int


@dataclass(frozen=True)
class GridPlan:
    """A non-materialised pair of grid axes and their engine bounds."""

    mode: Literal["bbox", "span"]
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

    @property
    def latitude(self) -> GridAxisPlan:
        return GridAxisPlan(
            self.lat_start,
            self.lat_stop,
            self.lat_step_deg,
            _arange_step(self.lat_start, self.lat_step_deg),
            0,
            self.lat_steps,
        )

    @property
    def longitude(self) -> GridAxisPlan:
        return GridAxisPlan(
            self.lon_start,
            self.lon_stop,
            self.lon_step_deg,
            _arange_step(self.lon_start, self.lon_step_deg),
            0,
            self.lon_steps,
        )


@dataclass(frozen=True)
class StepPlan:
    """A requested step and the exact admitted result of coarsening it."""

    requested_step_km: float
    effective_step_km: float
    point_count: int
    adjusted: bool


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


def materialize_grid_axes(plan: GridPlan, *, max_points: int) -> tuple[np.ndarray, np.ndarray]:
    """Materialise admitted axes, rejecting the plan before any allocation."""
    if not isinstance(max_points, int) or isinstance(max_points, bool) or max_points < 1:
        raise ValueError("max_points must be a positive integer")
    if plan.point_count > max_points:
        raise ValueError(
            f"grid has {plan.point_count:,} points, above the materialization limit of {max_points:,}"
        )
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


def materialize_axes(plan: GridPlan) -> tuple[np.ndarray, np.ndarray]:
    """Compatibility alias for callers already holding an admitted plan.

    New admission boundaries must call :func:`materialize_grid_axes` with their
    configured limit.  This alias preserves source compatibility only.
    """
    return materialize_grid_axes(plan, max_points=plan.point_count)


def coarsen_step_to_limit(
    count_at_step: Callable[[float], int],
    requested_step_km: float,
    point_limit: int,
    max_step_km: float,
) -> StepPlan:
    """Apply the approved repeat/re-count rule without allocating a grid.

    The requested step is counted first (D-A).  Intermediate candidates keep
    full precision so the approved AOI-14 repeat is reproducible.  API callers
    that serialize a recommendation round upward to 0.001 km and re-count.
    """
    _validate_step(requested_step_km)
    _validate_step(max_step_km)
    if requested_step_km > max_step_km:
        raise ValueError("requested_step_km must not exceed max_step_km")
    if not isinstance(point_limit, int) or isinstance(point_limit, bool) or point_limit < 1:
        raise ValueError("point_limit must be a positive integer")

    step = float(requested_step_km)
    count = int(count_at_step(step))
    if count <= point_limit:
        return StepPlan(step, step, count, False)

    while step < max_step_km:
        scale = max(math.sqrt(count / point_limit), 1.001)
        candidate = min(float(max_step_km), step * scale)
        if candidate <= step:
            candidate = min(float(max_step_km), step * 1.001)
        step = candidate
        count = int(count_at_step(step))
        if count <= point_limit:
            return StepPlan(float(requested_step_km), step, count, True)
    raise ValueError(f"no step up to {max_step_km:g} km fits the {point_limit:,}-point limit")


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

    try:
        step_plan = coarsen_step_to_limit(
            lambda step: planner(step).point_count,
            requested_step_km,
            limit,
            max_step_km,
        )
    except ValueError:
        return AdmissionResult(False, None, None, False, planner(max_step_km).point_count)
    admitted = planner(step_plan.effective_step_km)
    return AdmissionResult(
        True,
        step_plan.effective_step_km,
        admitted,
        step_plan.adjusted,
        planner(max_step_km).point_count,
    )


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
    if not -90.0 <= south <= 90.0 or not -90.0 <= north <= 90.0:
        raise ValueError("bbox latitude must be within [-90, 90]")
    if west > east:
        raise ValueError("antimeridian-crossing bboxes are not supported")
    if south > north:
        raise ValueError("bbox south must not exceed north")
