"""Settled SQ-10 to SQ-12 cases: the first ground-list source is authoritative."""

import json

import pytest

from astra_shared.earth_fixed_validation import (
    validate_earth_fixed_request,
    validation_entries_for_codes,
)
from astra_shared.param_parsing import parse_rf_params


TARGET = {"target_id": "T1", "target_lat": 0, "target_lon": 0}
CELL = {"label": "C1", "lat": 0, "lon": 0}
BASE = {"rf_schema_version": 1, "clutter_mode": "disabled", "pointing_mode": "earth_fixed"}


def codes(*, analysis_mode="coverage", **input_rf):
    rf = parse_rf_params({**BASE, **input_rf}, collect_errors=True)
    errors = validate_earth_fixed_request(rf, analysis_mode=analysis_mode)
    return [item["code"] for item in validation_entries_for_codes(rf, errors)]


@pytest.mark.parametrize("input_rf,own_code", [
    ({"targets": "x"}, "targets_not_list"),
    ({"targets_json": "{"}, "invalid_targets_json"),
    ({"targets_json": "null"}, "targets_not_list"),
])
def test_bad_targets_source_keeps_target_required_row(input_rf, own_code):
    result = codes(**input_rf)
    assert result == [own_code, "earth_fixed_targets_required"]


def test_bad_target_and_bad_cells_each_keep_applicable_rows():
    result = codes(targets=[{**TARGET, "target_lat": "x"}], cells="x")
    assert result == ["target_lat_invalid", "earth_fixed_targets_required", "cells_not_list"]


def test_targets_conflict_uses_first_list_and_suppresses_empty_target_row():
    result = codes(targets_json="[]", targets=[TARGET])
    assert result == ["conflicting_targets_sources"]
    multiple = codes(beam_mode="multiple", targets_json="[]", targets=[TARGET])
    assert multiple == ["conflicting_targets_sources"]


def test_multiple_bad_target_keeps_list_row_but_not_empty_target_row():
    result = codes(beam_mode="multiple", targets=[{**TARGET, "target_lat": "x"}])
    assert result == ["target_lat_invalid", "earth_fixed_multiple_requires_cells"]


def test_unselected_bad_targets_do_not_emit_own_row():
    selected = json.dumps([TARGET])
    unselected = [{**TARGET, "target_lat": "x"}]
    result = codes(targets_json=selected, targets=unselected)
    assert result == ["conflicting_targets_sources"]
    multiple = codes(beam_mode="multiple", targets_json=selected, targets=unselected)
    assert multiple == ["conflicting_targets_sources", "earth_fixed_multiple_requires_cells"]


def test_targets_messages_count_selected_list_not_larger_other_source():
    other = [TARGET, {**TARGET, "target_id": "T2"}]
    rf = parse_rf_params({**BASE, "beam_mode": "multiple", "targets_json": json.dumps([TARGET]),
                          "targets": other}, collect_errors=True)
    errors = validate_earth_fixed_request(rf, analysis_mode="coverage")
    rendered = validation_entries_for_codes(rf, errors)
    message = next(item["message"] for item in rendered
                   if item["code"] == "earth_fixed_multiple_requires_cells")
    assert "1 targets" in message
    assert "2 targets" not in message


def test_both_lists_message_uses_selected_targets_count():
    other = [TARGET, {**TARGET, "target_id": "T2"}]
    rf = parse_rf_params({**BASE, "targets_json": json.dumps([TARGET]),
                          "targets": other, "cells": [CELL]}, collect_errors=True)
    rendered = validation_entries_for_codes(
        rf, validate_earth_fixed_request(rf, analysis_mode="coverage"))
    message = next(item["message"] for item in rendered
                   if item["code"] == "earth_fixed_targets_and_cells")
    assert "1 targets and 1 cells" in message


def test_empty_selected_targets_do_not_create_both_lists_row():
    result = codes(targets_json="[]", targets=[TARGET], cells=[CELL])
    assert "earth_fixed_targets_and_cells" not in result
    assert "conflicting_targets_sources" in result


def test_invalid_first_cells_json_never_reads_inline_cells():
    result = codes(beam_mode="multiple", targets=[TARGET], cells_json="{", cells=[{**CELL, "lat": 95}])
    assert result == ["invalid_cells_json"]
    footprint = codes(analysis_mode="footprint", beam_mode="multiple", targets=[TARGET],
                      cells_json="{", cells=[{**CELL, "lat": 95}])
    assert footprint == ["earth_fixed_footprint_unsupported", "invalid_cells_json"]


def test_empty_first_cells_list_keeps_multiple_targets_row():
    result = codes(beam_mode="multiple", targets=[TARGET], cells_json="[]", cells=[CELL])
    assert result == ["earth_fixed_multiple_requires_cells", "conflicting_cells_sources"]


def test_nonlist_first_cells_source_hides_list_dependent_rows():
    result = codes(targets=[TARGET], cells_json='"x"', cells=[CELL])
    assert result == ["conflicting_cells_sources", "cells_not_list"]


def test_malformed_cells_without_targets_does_not_add_target_row_at_point():
    assert codes(analysis_mode="rf_log", cells="x") == ["cells_not_list"]


def test_non_earth_fixed_with_empty_first_cells_list_has_no_cells_row():
    result = codes(pointing_mode="earth_moving", cells_json="[]", cells=[CELL])
    assert result == ["conflicting_cells_sources"]


def test_cells_count_uses_first_nonempty_list_even_if_shorter():
    other = [CELL, {**CELL, "label": "C2"}]
    rf = parse_rf_params({**BASE, "targets": [TARGET], "cells_json": json.dumps([CELL]),
                          "cells": other}, collect_errors=True)
    errors = validate_earth_fixed_request(rf, analysis_mode="coverage")
    rendered = validation_entries_for_codes(rf, errors)
    message = next(item["message"] for item in rendered
                   if item["code"] == "earth_fixed_targets_and_cells")
    assert "1 targets and 1 cells" in message


def test_point_with_empty_first_cells_list_keeps_only_conflict():
    assert codes(analysis_mode="point", cells_json="[]", cells=[CELL]) == [
        "conflicting_cells_sources"
    ]


def test_invalid_cell_row_still_counts_as_sent_outside_earth_fixed():
    result = codes(pointing_mode="earth_moving", cells=[False])
    assert "cells_require_earth_fixed" in result


def test_both_lists_count_sent_targets_even_when_one_row_is_invalid():
    rf = parse_rf_params({**BASE, "targets": [TARGET, {**TARGET, "target_lat": "x"}],
                          "cells": [CELL]}, collect_errors=True)
    rendered = validation_entries_for_codes(
        rf, validate_earth_fixed_request(rf, analysis_mode="coverage"))
    message = next(item["message"] for item in rendered
                   if item["code"] == "earth_fixed_targets_and_cells")
    assert "2 targets and 1 cells" in message


def test_multiple_targets_and_invalid_cell_row_never_add_requires_cells():
    result = codes(beam_mode="multiple", targets=[TARGET], cells=[False])
    assert "earth_fixed_targets_and_cells" in result
    assert "earth_fixed_multiple_requires_cells" not in result


def test_cell_cap_message_counts_sent_rows_before_invalid_rows_are_filtered():
    rf = parse_rf_params({**BASE, "cells": [None] * 1001}, collect_errors=True)
    rendered = validation_entries_for_codes(
        rf, validate_earth_fixed_request(rf, analysis_mode="coverage"))
    message = next(item["message"] for item in rendered if item["code"] == "cells_too_many")
    assert "got 1001" in message
