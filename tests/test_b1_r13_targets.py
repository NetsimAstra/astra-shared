"""Round 13: the kept targets source and every reader agree with main's rows."""

import json

import pytest

from astra_shared.earth_fixed_validation import (
    validate_earth_fixed_request,
    validation_entries_for_codes,
)
from astra_shared.param_parsing import parse_rf_params


BASE = {"rf_schema_version": 1, "clutter_mode": "disabled", "pointing_mode": "earth_fixed"}
TARGET = {"target_lat": 10, "target_lon": 20}


def result(**fields):
    rf = parse_rf_params({**BASE, **fields}, collect_errors=True)
    codes = validate_earth_fixed_request(rf, analysis_mode="coverage")
    entries = validation_entries_for_codes(rf, codes)
    return rf, [item["code"] for item in entries], entries


@pytest.mark.parametrize("encoded,inline", [
    ([{"target_lat": "10", "target_lon": 20}], [TARGET]),
    ([{**TARGET, "unused": "ignored"}], [TARGET]),
    ([{**TARGET, "target_alt_km": 0}], [TARGET]),
    ([{**TARGET, "target_id": "target-1"}], [TARGET]),
    ([{**TARGET, "label": "Target-1"}], [TARGET]),
])
def test_equivalent_normalized_lists_do_not_conflict(encoded, inline):
    rf, codes, _ = result(targets_json=json.dumps(encoded), targets=inline)
    assert codes == []
    assert rf["targets"][0]["target_id"] == "target-1"


@pytest.mark.parametrize("encoded,own_code", [
    ("null", "targets_not_list"),
    ('"x"', "targets_not_list"),
    ("5", "targets_not_list"),
    ("{}", "targets_not_list"),
    ("{", "invalid_targets_json"),
])
def test_bad_encoded_source_keeps_inline_rows_and_count(encoded, own_code):
    rf, codes, _ = result(beam_mode="multiple", targets_json=encoded, targets=[TARGET])
    assert codes == [own_code, "earth_fixed_multiple_requires_cells"]
    assert rf["_raw_targets_count"] == 1
    assert len(rf["targets"]) == 1


def test_bad_encoded_source_with_empty_inline_list_keeps_target_refusal():
    _, codes, _ = result(targets_json="null", targets=[])
    assert codes == ["targets_not_list", "earth_fixed_targets_required"]


@pytest.mark.parametrize("encoded", ["{", "null"])
def test_bad_encoded_source_keeps_bad_inline_row(encoded):
    _, codes, _ = result(targets_json=encoded, targets=[{"target_lat": "x", "target_lon": 20}])
    own = "invalid_targets_json" if encoded == "{" else "targets_not_list"
    assert codes == [own, "target_lat_invalid", "earth_fixed_targets_required"]


def test_kept_row_error_precedes_conflict():
    _, codes, _ = result(targets_json=json.dumps([{"target_lat": "x", "target_lon": 20}]),
                         targets=[TARGET])
    assert codes == ["target_lat_invalid", "conflicting_targets_sources"]


def test_unkept_bad_row_does_not_add_its_row_code():
    _, codes, _ = result(targets_json=json.dumps([TARGET]),
                         targets=[TARGET, {"target_lat": "x", "target_lon": 20}])
    assert codes == ["conflicting_targets_sources"]


def test_unkept_non_list_only_adds_conflict():
    _, codes, _ = result(targets_json=json.dumps([TARGET]), targets="x")
    assert codes == ["conflicting_targets_sources"]


def test_cells_source_precedence_is_unchanged():
    cell = {"label": "C1", "lat": 0, "lon": 0}
    for encoded, expected in [("{", ["invalid_cells_json"]),
                              ("5", ["conflicting_cells_sources", "cells_not_list"])]:
        _, codes, _ = result(cells_json=encoded, cells=[cell])
        assert codes == expected


@pytest.mark.parametrize("fields", [
    {"targets": []}, {"targets": None},
    {"targets_json": "[]"}, {"targets_json": None}, {},
])
def test_empty_targets_coverage_uses_cells_entry(fields):
    _, codes, entries = result(beam_mode="multiple", **fields)
    assert codes == ["cells_required"]
    assert entries[0]["message"] == (
        "cells: the earth_fixed mode needs at least one cell, and the cell list is empty. "
        "Add a cell to the list."
    )


def test_nonempty_targets_coverage_has_no_empty_cells_entry():
    _, codes, _ = result(targets=[TARGET])
    assert "cells_required" not in codes


def test_empty_targets_point_keeps_target_refusal():
    rf = parse_rf_params({**BASE, "targets": []}, collect_errors=True)
    entries = validation_entries_for_codes(rf, validate_earth_fixed_request(rf, analysis_mode="point"))
    assert "earth_fixed_targets_required" in [entry["code"] for entry in entries]
    assert "cells_required" not in [entry["code"] for entry in entries]
