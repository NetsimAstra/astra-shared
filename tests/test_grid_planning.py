import math

import numpy as np
import pytest

from astra_shared.grid_planning import (
    ENGINE_MAX_GRID_POINTS,
    POLYGON_MAX_STEP_KM,
    coarsen_step_to_limit,
    find_admitted_step,
    materialize_grid_axes,
    plan_bbox_grid,
    plan_span_grid,
)


def test_bbox_plan_counts_endpoint_inclusive_grid_without_materialising_axes():
    plan = plan_bbox_grid((0.0, 0.0, 1.0, 1.0), 50.0)

    assert plan.point_count == plan.lat_steps * plan.lon_steps
    assert plan.point_count > 0
    assert plan.bounds["latSteps"] == plan.lat_steps
    assert plan.bounds["lonSteps"] == plan.lon_steps


def test_span_plan_keeps_pole_tolerance_and_removes_duplicate_world_meridian():
    plan = plan_span_grid(88.0, 0.0, 1000.0, 100.0)

    assert (plan.lat_steps, plan.lon_steps, plan.point_count) == (13, 20, 260)
    assert plan.bounds["south"] <= plan.bounds["north"]


def test_admission_checks_requested_step_before_searching_coarser_steps():
    plan = plan_span_grid(0.0, 0.0, 25050.0, 99.91)

    result = find_admitted_step(
        lambda step: plan_span_grid(0.0, 0.0, 25050.0, step),
        requested_step_km=99.91,
        limit=ENGINE_MAX_GRID_POINTS,
    )

    assert plan.point_count == 99898
    assert result.accepted
    assert result.effective_step_km == pytest.approx(99.91)
    assert result.adjusted is False


def test_admission_reports_no_solution_when_every_step_through_100_km_exceeds_cap():
    result = find_admitted_step(
        lambda step: plan_span_grid(0.0, 0.0, 25050.0, step),
        requested_step_km=10.0,
        limit=1_000,
    )

    assert result.accepted is False
    assert result.effective_step_km is None
    assert result.point_count_at_max_step > 1_000


def test_bbox_plan_retains_a_pole_clipped_endpoint():
    plan = plan_bbox_grid((0.0, 89.4, 1.0, 89.99), 100.0)
    latitudes, _ = materialize_grid_axes(plan, max_points=ENGINE_MAX_GRID_POINTS)
    assert latitudes[-1] == pytest.approx(90.0)


def test_ordered_wide_bbox_is_valid_under_i1_amendment():
    plan = plan_bbox_grid((-200.0, -1.0, 200.0, 1.0), 100.0)
    assert plan.bounds["west"] == -200.0
    assert plan.bounds["east"] == 200.0
    assert plan.point_count > 0


def test_materializer_rejects_before_numpy_allocates(monkeypatch):
    plan = plan_bbox_grid((0.0, 0.0, 10.0, 10.0), 0.001)
    calls = []

    def forbidden(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("allocation must not be attempted")

    monkeypatch.setattr(np, "arange", forbidden)
    with pytest.raises(ValueError, match="above the materialization limit"):
        materialize_grid_axes(plan, max_points=ENGINE_MAX_GRID_POINTS)
    assert calls == []


def test_huge_span_planning_and_admission_do_not_allocate_axes(monkeypatch):
    monkeypatch.setattr(np, "arange", lambda *args, **kwargs: pytest.fail("np.arange allocated"))
    monkeypatch.setattr(np, "meshgrid", lambda *args, **kwargs: pytest.fail("meshgrid allocated"))

    plan = plan_span_grid(0.0, 0.0, 25_050.0, 0.001)
    result = find_admitted_step(
        lambda step: plan_span_grid(0.0, 0.0, 25_050.0, step),
        requested_step_km=0.001,
        limit=ENGINE_MAX_GRID_POINTS,
    )

    assert plan.point_count > ENGINE_MAX_GRID_POINTS
    assert result.accepted


def test_aoi14_t15_repeated_coarsening_pins_both_passes():
    bbox = (70.0, 10.0, 79.0, 19.0)
    requested = plan_bbox_grid(bbox, 2.0)
    first_step = 2.0 * math.sqrt(requested.point_count / ENGINE_MAX_GRID_POINTS)
    first = plan_bbox_grid(bbox, first_step)
    admitted = coarsen_step_to_limit(
        lambda step: plan_bbox_grid(bbox, step).point_count,
        2.0,
        ENGINE_MAX_GRID_POINTS,
        100.0,
    )

    assert requested.point_count == 242_514
    assert first_step == pytest.approx(3.1146, abs=0.00005)
    assert first.point_count == 100_152
    assert admitted.effective_step_km == pytest.approx(3.1177, abs=0.00005)
    assert admitted.point_count == 99_840


def test_configured_cap_equality_is_admitted_without_adjustment():
    fixed = lambda _step: 5_000
    result = coarsen_step_to_limit(fixed, 2.0, 5_000, 100.0)
    assert result.effective_step_km == 2.0
    assert result.point_count == 5_000
    assert result.adjusted is False


def test_polygon_public_ceiling_matches_approved_contract():
    assert POLYGON_MAX_STEP_KM == 25.0


@pytest.mark.parametrize("side_km,step_km", [(50, 20), (100, 40), (1000, 80)])
def test_span_plan_count_matches_materialized_axes_at_half_step(side_km, step_km):
    plan = plan_span_grid(-9.0, 17.2, side_km / 2, step_km)
    latitude, longitude = materialize_grid_axes(plan, max_points=ENGINE_MAX_GRID_POINTS)
    assert (plan.lat_steps, plan.lon_steps) == (latitude.size, longitude.size)
    assert plan.point_count == latitude.size * longitude.size
    assert (plan.bounds["latSteps"], plan.bounds["lonSteps"]) == (latitude.size, longitude.size)


def test_south_pole_plan_exposes_first_kept_latitude_index():
    plan = plan_span_grid(-88.0, 0.0, 1000.0, 100.0)
    latitude, _ = materialize_grid_axes(plan, max_points=ENGINE_MAX_GRID_POINTS)
    assert plan.latitude.first_index > 0
    assert plan.latitude.start + plan.latitude.first_index * plan.latitude.actual_step == pytest.approx(latitude[0])
