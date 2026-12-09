"""R12 cases that distinguish the posted single-row broken builds."""

from astra_shared.cell_lattice import validate_cell_lattice_inputs
from astra_shared.earth_fixed_validation import (
    _B1_TABLE_ORDER,
    EARTH_FIXED_VALIDATION_REGISTRY,
    validate_earth_fixed_request,
    validation_entries_for_codes,
)
from astra_shared.param_parsing import parse_rf_params


BASE = {"rf_schema_version": 1, "clutter_mode": "disabled"}
CELL = {"label": "C1", "lat": 0, "lon": 0}
TARGET = {"target_id": "T1", "target_lat": 0, "target_lon": 0}


def rows(*, mode="coverage", entry_point=None, **fields):
    rf = parse_rf_params({**BASE, **fields}, collect_errors=True)
    codes = validate_earth_fixed_request(rf, analysis_mode=mode, entry_point=entry_point)
    return validation_entries_for_codes(rf, codes)


def codes(**fields):
    return [row["code"] for row in rows(**fields)]


def test_table_order_uses_spec_lines_for_cells_and_pointing():
    assert _B1_TABLE_ORDER["assignment_rule_cells_highest_elevation_only"] < _B1_TABLE_ORDER["cell_not_object"]
    assert _B1_TABLE_ORDER["cell_lat_out_of_range"] < _B1_TABLE_ORDER["cell_pol_invalid"]
    assert _B1_TABLE_ORDER["earth_fixed_targets_and_cells"] < _B1_TABLE_ORDER["earth_fixed_analysis_mode_unsupported"]
    assert codes(pointing_mode="earth_fixed", beam_mode="multiple", cells=[5, CELL],
                 assignment_rule="nearest").index("assignment_rule_cells_highest_elevation_only") < \
           codes(pointing_mode="earth_fixed", beam_mode="multiple", cells=[5, CELL],
                 assignment_rule="nearest").index("cell_not_object")


def test_footprint_both_lists_is_import_only():
    fields = dict(pointing_mode="earth_fixed", beam_mode="multiple",
                  targets=[TARGET], cells=[CELL])
    imported = rows(mode="footprint", entry_point="ui_import", **fields)
    import_codes = [item["code"] for item in imported
                    if not EARTH_FIXED_VALIDATION_REGISTRY[item["code"]].get("run_only")]
    assert import_codes == ["earth_fixed_targets_and_cells"]
    running = rows(mode="footprint", **fields)
    assert "earth_fixed_targets_and_cells" not in [item["code"] for item in running]
    assert "earth_fixed_footprint_unsupported" in [item["code"] for item in running]


def test_single_nonfinite_tx_precedes_duplicate_cell_label():
    duplicate = [CELL, CELL]
    result = codes(pointing_mode="earth_fixed", beam_mode="single",
                   tx_power_dbw=float("inf"), cells=duplicate)
    assert result.index("tx_power_dbw_invalid") < result.index("cell_label_duplicate")


def test_bad_colour_shape_is_independent_of_bad_reuse_factor():
    lattice = {"centre_lat": 0, "centre_lon": 0, "cell_diameter_km": 90,
               "rows": 1, "columns": 1, "colours": 5}
    result = validate_cell_lattice_inputs(lattice, n_f=9)
    assert [item["code"] for item in result] == ["cell_lattice_colours_invalid"]


def test_fractional_column_count_does_not_create_false_product_entry():
    lattice = {"centre_lat": 0, "centre_lon": 0, "cell_diameter_km": 90,
               "rows": 1001, "columns": 2.5, "colours": 1}
    result = validate_cell_lattice_inputs(lattice)
    assert "cell_lattice_too_many" not in [item["code"] for item in result]


def test_malformed_row_still_counts_as_sent_in_moving_mode():
    result = codes(pointing_mode="earth_moving", cells=[False])
    assert "cells_require_earth_fixed" in result


def test_moving_mode_row_reports_received_non_object_count():
    result = rows(pointing_mode="earth_moving", cells=[None])
    entry = next(row for row in result if row["code"] == "cells_require_earth_fixed")
    assert "got 1 cells" in entry["message"]


def test_invalid_cell_row_still_counts_for_both_lists():
    result = codes(pointing_mode="earth_fixed", beam_mode="multiple",
                   targets=[TARGET], cells=[False])
    assert "earth_fixed_targets_and_cells" in result
    assert "earth_fixed_multiple_requires_cells" not in result


def test_sent_malformed_cell_keeps_moving_mode_row():
    result = codes(pointing_mode="earth_moving", cells=[False])
    assert "cells_require_earth_fixed" in result


def test_sent_invalid_cells_count_is_not_filtered_to_zero():
    result = rows(pointing_mode="earth_fixed", cells=[None] * 1001)
    cap = next(row for row in result if row["code"] == "cells_too_many")
    assert "got 1001" in cap["message"]


def test_both_lists_count_unusable_target_row_as_sent():
    result = rows(pointing_mode="earth_fixed", beam_mode="multiple",
                  targets=[TARGET, {**TARGET, "target_lat": "x"}], cells=[CELL])
    both = next(row for row in result if row["code"] == "earth_fixed_targets_and_cells")
    assert "2 targets and 1 cells" in both["message"]


def test_both_lists_row_suppresses_multiple_targets_only_row():
    result = codes(pointing_mode="earth_fixed", beam_mode="multiple",
                   targets=[TARGET], cells=[False])
    assert "earth_fixed_targets_and_cells" in result
    assert "earth_fixed_multiple_requires_cells" not in result
