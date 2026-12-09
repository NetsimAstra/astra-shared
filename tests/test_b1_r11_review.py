"""Round 11 boundary cases that distinguish the reviewed broken builds."""

import pytest

from astra_shared.cell_lattice import validate_cell_lattice_inputs
from astra_shared.earth_fixed_validation import (
    EARTH_FIXED_VALIDATION_REGISTRY,
    validate_b1_cell_entries,
    validate_earth_fixed_request,
    validation_entries_for_codes,
)
from astra_shared.param_parsing import parse_rf_params


BASE = {"rf_schema_version": 1, "clutter_mode": "disabled"}
CELL = {"label": "C1", "lat": 0, "lon": 0}
TARGET = {"target_id": "T1", "target_lat": 0, "target_lon": 0}


def parsed(**rf):
    return parse_rf_params({**BASE, **rf}, collect_errors=True)


def entries(rf, mode="coverage"):
    codes = validate_earth_fixed_request(rf, analysis_mode=mode)
    return [item["code"] for item in validation_entries_for_codes(rf, codes)]


@pytest.mark.parametrize("mode", ["nadir", "earth_moving", "lattice_hold", "bogus", "", None])
def test_both_lists_row_applies_only_to_earth_fixed(mode):
    rf = parsed(pointing_mode=mode, targets=[TARGET], cells=[CELL])
    assert "earth_fixed_targets_and_cells" not in entries(rf)


@pytest.mark.parametrize("mode", ["earth_fixed", "targeted", " earth-fixed "])
def test_both_lists_row_kept_for_every_earth_fixed_spelling(mode):
    assert "earth_fixed_targets_and_cells" in entries(
        parsed(pointing_mode=mode, targets=[TARGET], cells=[CELL])
    )


@pytest.mark.parametrize("cells", ["x", {}, 5])
def test_malformed_cells_hide_multiple_requires_cells(cells):
    codes = entries(parsed(pointing_mode="earth_fixed", beam_mode="multiple", targets=[TARGET], cells=cells))
    assert "cells_not_list" in codes
    assert "earth_fixed_multiple_requires_cells" not in codes


def test_targets_only_multiple_still_requires_cells():
    assert "earth_fixed_multiple_requires_cells" in entries(
        parsed(pointing_mode="earth_fixed", beam_mode="multiple", targets=[TARGET])
    )


@pytest.mark.parametrize("dual", [0, 0.0, None, "true"])
def test_invalid_dual_does_not_add_sense_b_entry(dual):
    rf = parsed(pointing_mode="earth_fixed", beam_mode="multiple", dual_pol=dual,
                cells=[{**CELL, "pol": "B"}])
    assert "cell_pol_b_requires_dual_pol" not in [item["code"] for item in validate_b1_cell_entries(rf)]


@pytest.mark.parametrize("dual", [False, None])
def test_false_or_absent_dual_still_rejects_sense_b(dual):
    data = {"dual_pol": dual} if dual is False else {}
    rf = parsed(pointing_mode="earth_fixed", beam_mode="multiple",
                cells=[{**CELL, "pol": "B"}], **data)
    assert "cell_pol_b_requires_dual_pol" in [item["code"] for item in validate_b1_cell_entries(rf)]


@pytest.mark.parametrize("colours,n_f", [(3, 2), (4, 3)])
@pytest.mark.parametrize("dual", ["true", None, 0, 1])
def test_independent_colour_pair_is_checked_even_with_invalid_dual(colours, n_f, dual):
    lattice = {"centre_lat": 0, "centre_lon": 0, "cell_diameter_km": 90,
               "rows": 1, "columns": 1, "colours": colours}
    codes = [item["code"] for item in validate_cell_lattice_inputs(lattice, n_f=n_f, dual_pol=dual)]
    assert "cell_lattice_colours_invalid" in codes


@pytest.mark.parametrize("dual", ["true", None, 0, 1])
def test_four_colours_two_groups_skips_pair_only_for_invalid_dual(dual):
    lattice = {"centre_lat": 0, "centre_lon": 0, "cell_diameter_km": 90,
               "rows": 1, "columns": 1, "colours": 4}
    codes = [item["code"] for item in validate_cell_lattice_inputs(
        lattice, n_f=2, dual_pol=dual)]
    assert "cell_lattice_colours_invalid" not in codes
    assert "cell_lattice_colours_invalid" in [item["code"] for item in
                                              validate_cell_lattice_inputs(lattice, n_f=2, dual_pol=False)]


def test_invalid_reuse_factor_does_not_hide_independent_colour_shape_entry():
    lattice = {"centre_lat": 0, "centre_lon": 0, "cell_diameter_km": 90,
               "rows": 1, "columns": 1, "colours": 5}
    codes = [item["code"] for item in validate_cell_lattice_inputs(
        lattice, n_f=9, dual_pol=False)]
    assert "cell_lattice_colours_invalid" in codes


def test_cell_latitude_row_precedes_cell_polarization_row():
    rf = parsed(pointing_mode="earth_fixed", beam_mode="multiple",
                cells=[{**CELL, "lat": 95, "pol": "X"}])
    ordered = entries(rf)
    assert ordered.index("cell_lat_out_of_range") < ordered.index("cell_pol_invalid")


def test_s465_is_run_only_and_kept_at_run():
    assert EARTH_FIXED_VALIDATION_REGISTRY["rx_pattern_s465_unsupported"]["run_only"] is True
    assert "rx_pattern_s465_unsupported" in entries(
        parsed(pointing_mode="earth_fixed", rx_pattern="s465", cells=[CELL])
    )


@pytest.mark.parametrize("code", [
    "pointing_mode_lattice_hold_unsupported", "earth_fixed_multiple_requires_cells",
    "cells_point_analysis_unsupported", "earth_fixed_analysis_mode_unsupported",
    "rx_pattern_s465_unsupported", "cell_lattice_row_out_of_range",
    "cell_lattice_colours_invalid",
])
def test_parked_run_rows_are_not_import_or_open_checks(code):
    assert EARTH_FIXED_VALIDATION_REGISTRY[code]["run_only"] is True


def test_non_list_cells_does_not_create_a_false_both_lists_row():
    rf = parsed(pointing_mode="earth_fixed", beam_mode="multiple",
                targets=[TARGET], cells="x")
    ordered = entries(rf)
    assert "cells_not_list" in ordered
    assert "earth_fixed_targets_and_cells" not in ordered
    assert "earth_fixed_multiple_requires_cells" not in ordered


def test_raw_list_presence_and_count_survive_invalid_rows():
    moving = entries(parsed(pointing_mode="earth_moving", cells=[False]))
    assert "cells_require_earth_fixed" in moving
    multiple = entries(parsed(pointing_mode="earth_fixed", beam_mode="multiple",
                              targets=[TARGET], cells=[False]))
    assert "earth_fixed_targets_and_cells" in multiple
    assert "earth_fixed_multiple_requires_cells" not in multiple
    rf = parsed(pointing_mode="earth_fixed", cells=[False])
    rendered = validation_entries_for_codes(
        rf, validate_earth_fixed_request(rf, analysis_mode="coverage")
    )
    message = next(item["message"] for item in rendered if item["code"] == "cell_not_object")
    assert "cell 1" in message


def test_footprint_import_retains_both_lists_but_run_hides_it():
    rf = parsed(pointing_mode="earth_fixed", targets=[TARGET], cells=[CELL])
    imported = validate_earth_fixed_request(
        rf, analysis_mode="footprint", entry_point="ui_import"
    )
    run = validate_earth_fixed_request(rf, analysis_mode="footprint")
    assert "earth_fixed_targets_and_cells" in imported
    assert "earth_fixed_targets_and_cells" not in run
    assert "earth_fixed_footprint_unsupported" in run


def test_spec_line_order_and_no_row_precedence():
    rf = parsed(pointing_mode="lattice_hold", max_steer_deg=95,
                cells=[{**CELL, "label": "X"}, {**CELL, "label": "X"}])
    ordered = entries(rf)
    assert ordered.index("cell_label_duplicate") < ordered.index("max_steer_deg_out_of_range")
    assert ordered.index("max_steer_deg_out_of_range") < ordered.index("pointing_mode_lattice_hold_unsupported")
    rf = parsed(pointing_mode="lattice_hold", cells=[CELL], cells_json="[]")
    ordered = entries(rf)
    assert ordered.index("pointing_mode_lattice_hold_unsupported") < ordered.index("conflicting_cells_sources")


def test_capacity_row_is_between_illumination_and_dwell():
    rf = parsed(rf_schema_version=2, pointing_mode="earth_fixed", beam_mode="multiple", cells=[CELL],
                digital_link=True, mcs_selection="auto", overhead_percent=60,
                beam_hopping="bogus", illumination_pattern="bogus", dwell_s=0)
    ordered = entries(rf)
    assert ordered.index("beam_hopping_invalid") < ordered.index("illumination_pattern_invalid")
    assert ordered.index("illumination_pattern_invalid") < ordered.index("overhead_percent_invalid")
    assert ordered.index("overhead_percent_invalid") < ordered.index("dwell_s_invalid")


def test_lattice_derived_rows_use_valid_domain_edges():
    base = {"centre_lat": 0, "centre_lon": 0, "cell_diameter_km": 90,
            "rows": 10, "columns": 1, "colours": 1}
    def codes(**changes):
        return [item["code"] for item in validate_cell_lattice_inputs({**base, **changes})]

    assert "cell_lattice_row_out_of_range" in codes(cell_diameter_km=10001)
    assert "cell_lattice_row_out_of_range" not in codes(cell_diameter_km=-5000)
    assert "cell_lattice_too_many" not in codes(rows=2.5, columns=1001)
    assert "cell_lattice_too_many" not in codes(rows=1001, columns=2.5)


def test_cells_and_list_rows_keep_spec_order_across_sources():
    rf = parsed(pointing_mode="earth_fixed", beam_mode="multiple",
                cells=[5, CELL], assignment_rule="nearest")
    ordered = entries(rf)
    assert ordered.index("assignment_rule_cells_highest_elevation_only") < ordered.index(
        "cell_not_object"
    )

    rf = parsed(pointing_mode="earth_fixed", beam_mode="multiple",
                cells=[{**CELL, "lat": 95, "pol": "X"}])
    ordered = entries(rf)
    assert ordered.index("cell_lat_out_of_range") < ordered.index("cell_pol_invalid")

    rf = parsed(pointing_mode="earth_fixed", beam_mode="multiple",
                targets=[TARGET], cells=[5, CELL])
    ordered = entries(rf)
    assert ordered.index("earth_fixed_targets_and_cells") < ordered.index(
        "cell_not_object"
    )


def test_nonfinite_tx_keeps_multiple_table_order_and_single_legacy_order():
    duplicate = [{**CELL, "label": "X"}, {**CELL, "label": "X"}]
    multiple = parsed(pointing_mode="earth_fixed", beam_mode="multiple",
                      tx_power_dbw=float("inf"), cells=duplicate)
    ordered = entries(multiple)
    assert ordered.index("cell_label_duplicate") < ordered.index("tx_power_dbw_invalid")
    single = parsed(pointing_mode="earth_fixed", beam_mode="single",
                    tx_power_dbw=float("inf"), cells=[{**CELL, "lat": 95}])
    ordered = entries(single)
    assert ordered.index("tx_power_dbw_invalid") < ordered.index("cell_lat_out_of_range")
    single_duplicate = parsed(pointing_mode="earth_fixed", beam_mode="single",
                              tx_power_dbw=float("inf"), cells=duplicate)
    ordered = entries(single_duplicate)
    assert ordered.index("tx_power_dbw_invalid") < ordered.index("cell_label_duplicate")
