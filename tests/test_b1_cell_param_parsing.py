import json

import pytest

from astra_shared.param_parsing import RfParamParseError, parse_rf_params


BASE = {
    "rf_schema_version": 1,
    "clutter_mode": "disabled",
    "clutter_percentile": 50.0,
}
CELL = {"label": "C1", "lat": 12.5, "lon": 77.25}


def parse(extra=None, **kwargs):
    return parse_rf_params({**BASE, **(extra or {})}, **kwargs)


def errors(extra):
    return parse(extra, collect_errors=True)["rf_param_errors"]


def test_b1_defaults_are_normalized_in_one_place():
    rf = parse()
    assert rf["cells"] == []
    assert rf["cell_lattice"] is None
    assert rf["beam_hopping"] == "off"
    assert rf["illumination_pattern"] == "interleaved"
    assert rf["dwell_s"] == 0.001
    assert rf["rx_pattern"] == "isotropic"


def test_cell_defaults_and_null_values():
    rf = parse(
        {
            "pointing_mode": "earth_fixed",
            "cells": [{"lat": 1, "lon": 2}],
            "cell_lattice": None,
        }
    )
    assert rf["cells"] == [
        {"label": "Cell-1", "lat": 1, "lon": 2, "freq_group": 1, "pol": "A"}
    ]
    assert parse({"cells": None})["cells"] == []
    assert rf["cell_lattice"] is None


def test_cells_json_decodes_and_agrees_with_native_cells():
    rf = parse(
        {
            "pointing_mode": "earth_fixed",
            "cells": [CELL],
            "cells_json": json.dumps([CELL]),
        }
    )
    assert rf["cells"][0]["label"] == "C1"
    assert rf["cells"][0]["freq_group"] == 1
    assert "conflicting_cells_sources" not in rf.get("rf_param_errors", [])


@pytest.mark.parametrize("value", ["bad", 3, {"lat": 0}, True])
def test_cells_must_be_a_list_without_raising_in_collect_mode(value):
    assert "cells_not_list" in errors({"cells": value})


@pytest.mark.parametrize("value", ["x", True, None, float("inf"), 10**400])
def test_cell_coordinate_type_is_strict_and_overflow_safe(value):
    codes = errors({"cells": [{"lat": value, "lon": value}]})
    assert "cell_coordinate_invalid" in codes


def test_cell_row_and_label_errors_are_typed():
    assert "cell_not_object" in errors({"cells": ["not an object"]})
    assert "cell_label_invalid" in errors(
        {"cells": [{"label": 7, "lat": 0, "lon": 0}]}
    )
    assert "cell_label_duplicate" in errors(
        {
            "cells": [
                {"label": "same", "lat": 0, "lon": 0},
                {"label": "same", "lat": 1, "lon": 1},
            ]
        }
    )


def test_cells_sources_use_strict_json_equality():
    native = [{**CELL, "freq_group": True}]
    encoded = [{**CELL, "freq_group": 1}]
    assert "conflicting_cells_sources" in errors(
        {"cells": native, "cells_json": json.dumps(encoded)}
    )


def test_malformed_cells_json_and_lattice_are_typed():
    assert "invalid_cells_json" in errors({"cells_json": "not json"})
    assert "cell_lattice_not_object" in errors({"cell_lattice": "2x4"})


def test_lattice_fields_are_validated_in_order_without_silent_normalization():
    parsed = parse(
        {
            "beam_mode": "multiple",
            "freq_reuse_factor": 2,
            "dual_pol": False,
            "cell_lattice": {
                "centre_lat": 81,
                "centre_lon": 181,
                "cell_diameter_km": 0,
                "rows": "4",
                "columns": 8,
                "colours": 4,
            },
        },
        collect_errors=True,
    )
    assert parsed["rf_param_errors"] == [
        "cell_lattice_centre_lat_out_of_range",
        "cell_lattice_input_invalid",
        "cell_lattice_colours_invalid",
    ]
    assert [entry["occurrence"]["key"] for entry in parsed["rf_param_error_entries"]] == [
        "centre_lat",
        "centre_lon",
        "cell_diameter_km",
        "rows",
        "colours",
    ]


def test_lattice_dimension_limit_precedes_per_field_input_errors():
    parsed = parse(
        {
            "beam_mode": "single",
            "cell_lattice": {
                "centre_lat": 0,
                "centre_lon": 0,
                "cell_diameter_km": 90,
                "rows": 1001,
                "columns": 1,
                "colours": 1,
            },
        },
        collect_errors=True,
    )
    assert parsed["rf_param_errors"] == [
        "cell_lattice_row_out_of_range",
        "cell_lattice_too_many",
    ]


def test_lattice_huge_integer_dimensions_never_iterate_or_raise():
    parsed = parse(
        {
            "beam_mode": "single",
            "cell_lattice": {
                "centre_lat": 0,
                "centre_lon": 0,
                "cell_diameter_km": 90,
                "rows": 10**400,
                "columns": 1,
                "colours": 1,
            },
        },
        collect_errors=True,
    )
    assert parsed["rf_param_errors"] == [
        "cell_lattice_row_out_of_range",
        "cell_lattice_too_many",
    ]


@pytest.mark.parametrize(
    "value", ["0.002", True, None, [], float("inf"), 10**400, 0, -1, 86_400.1]
)
def test_dwell_s_requires_a_finite_in_range_json_number(value):
    assert "dwell_s_invalid" in errors({"dwell_s": value})


@pytest.mark.parametrize("value", [5e-324, 0.002, 86_400])
def test_dwell_s_accepts_finite_numbers_at_frozen_bounds(value):
    assert parse({"dwell_s": value})["dwell_s"] == value


@pytest.mark.parametrize(
    ("key", "value", "code"),
    [
        ("beam_hopping", "random", "beam_hopping_invalid"),
        ("illumination_pattern", "random", "illumination_pattern_invalid"),
        ("rx_pattern", "random", "rx_pattern_invalid"),
    ],
)
def test_b1_choice_values_have_typed_errors(key, value, code):
    assert code in errors({key: value})


def test_multiple_beam_default_resolves_to_pre_scheduled():
    rf = parse({"beam_mode": "multiple", "beams": [{}, {}]})
    assert rf["beam_hopping"] == "pre_scheduled"


def test_parked_single_card_beams_do_not_enable_hopping():
    rf = parse({"beam_mode": "single", "beams": [{}, {}]})
    assert rf["beam_hopping"] == "off"


def test_resolved_active_beam_count_overrides_parked_multiple_rows():
    rf = parse(
        {
            "beam_mode": "multiple",
            "beams": [{}, {}],
        },
        active_beam_count=1,
    )
    assert rf["beam_hopping"] == "off"


def test_earth_fixed_cells_satisfy_parser_ground_list_requirement():
    rf = parse({"pointing_mode": "earth_fixed", "cells": [CELL]})
    assert rf["cells"]


def test_cells_without_pointing_mode_keep_the_engine_specific_code():
    parsed = parse({"cells": [CELL]}, collect_errors=True)
    assert parsed["rf_param_errors"] == ["cells_pointing_mode_missing"]


@pytest.mark.parametrize("value", ["nearest", "highest_cn"])
def test_cells_use_the_cells_specific_assignment_rule_code(value):
    parsed = parse(
        {
            "pointing_mode": "earth_fixed",
            "assignment_rule": value,
            "cells": [CELL],
        },
        collect_errors=True,
    )
    assert parsed["rf_param_errors"] == [
        "assignment_rule_cells_highest_elevation_only"
    ]


def test_both_lists_hide_the_cells_assignment_rule_code():
    parsed = parse(
        {
            "pointing_mode": "earth_fixed",
            "assignment_rule": "nearest",
            "cells": [CELL],
            "targets": [
                {"target_id": "T1", "target_lat": 0.0, "target_lon": 0.0}
            ],
        },
        collect_errors=True,
    )
    assert "assignment_rule_cells_highest_elevation_only" not in parsed[
        "rf_param_errors"
    ]


def test_coordinate_failures_keep_one_occurrence_per_key():
    parsed = parse(
        {"pointing_mode": "earth_fixed", "cells": [{"lat": "x", "lon": None}]},
        collect_errors=True,
    )
    assert parsed["rf_param_errors"] == ["cell_coordinate_invalid"]
    assert [entry["occurrence"] for entry in parsed["rf_param_error_entries"]] == [
        {"cell_index": 1, "key": "lat"},
        {"cell_index": 1, "key": "lon"},
    ]


def test_non_collect_mode_raises_the_same_typed_code():
    with pytest.raises(RfParamParseError) as caught:
        parse({"dwell_s": "0.002"})
    assert caught.value.codes == ["dwell_s_invalid"]
