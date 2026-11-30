import math

import pytest

from astra_shared.grid_planning import (
    ENGINE_MAX_GRID_POINTS,
    find_admitted_step,
    materialize_axes,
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
    latitudes, _ = materialize_axes(plan)
    assert latitudes[-1] == pytest.approx(90.0)
