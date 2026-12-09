"""SQ-49: Cells transport codes occupy their L5951 table position."""

from astra_shared.earth_fixed_validation import (
    validate_earth_fixed_request,
    validation_entries_for_codes,
)
from astra_shared.param_parsing import parse_rf_params


BASE = {"rf_schema_version": 1, "clutter_mode": "disabled", "pointing_mode": "earth_fixed"}
CELL = {"label": "C1", "lat": 0, "lon": 0}
TARGET = {"target_lat": 0, "target_lon": 0}


def codes(**fields):
    rf = parse_rf_params({**BASE, **fields}, collect_errors=True)
    raw = validate_earth_fixed_request(rf, analysis_mode="coverage")
    return [entry["code"] for entry in validation_entries_for_codes(rf, raw)]


def test_unreadable_cells_follows_earlier_steer_row():
    result = codes(cells_json="{", max_steer_deg=95)
    assert result.index("max_steer_deg_out_of_range") < result.index("invalid_cells_json")


def test_conflict_follows_multiple_targets_row_and_precedes_later_cell_row():
    result = codes(beam_mode="multiple", targets=[TARGET], cells_json="[]",
                   cells=[{**CELL, "lat": 95}])
    assert result.index("earth_fixed_multiple_requires_cells") < result.index("conflicting_cells_sources")
    result = codes(cells_json='[{"label":"C1","lat":95,"lon":0}]', cells=[CELL])
    assert result.index("conflicting_cells_sources") < result.index("cell_lat_out_of_range")


def test_lattice_hold_precedes_conflict():
    result = codes(pointing_mode="lattice_hold", cells_json="[]", cells=[CELL])
    assert result.index("pointing_mode_lattice_hold_unsupported") < result.index("conflicting_cells_sources")
