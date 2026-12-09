import pytest

from astra_shared.earth_fixed_validation import (
    earth_fixed_beams_mode,
    earth_fixed_list_kind,
    request_validation_error_envelope,
    validate_b1_cell_entries,
    validate_earth_fixed_request,
)


CELL = {"label": "C1", "lat": 0.0, "lon": 0.0, "freq_group": 1, "pol": "A"}
TARGET = {"target_id": "T1", "target_lat": 0.0, "target_lon": 0.0}


@pytest.mark.parametrize(
    ("rf", "expected"),
    [
        ({"pointing_mode": "earth_fixed", "cells": [CELL]}, "cells"),
        ({"pointing_mode": "earth_fixed", "targets": [TARGET]}, "targets"),
        (
            {"pointing_mode": "earth_fixed", "targets": [TARGET], "cells": [CELL]},
            "both",
        ),
        ({"pointing_mode": "earth_fixed", "cells": None, "targets": []}, None),
        ({"pointing_mode": "earth_fixed", "cells": "bad"}, None),
        ({"pointing_mode": "nadir", "cells": [CELL]}, None),
    ],
)
def test_earth_fixed_list_kind_table(rf, expected):
    assert earth_fixed_list_kind(rf) == expected


@pytest.mark.parametrize(
    ("rf", "expected"),
    [
        ({"pointing_mode": "earth_fixed", "beam_mode": "multiple", "cells": []}, True),
        (
            {
                "pointing_mode": "earth_fixed",
                "beam_mode": "multiple",
                "targets": [TARGET],
            },
            True,
        ),
        (
            {"pointing_mode": "earth_fixed", "beam_mode": "single", "cells": [CELL]},
            True,
        ),
        (
            {
                "pointing_mode": "earth_fixed",
                "beam_mode": "single",
                "cells": [CELL],
                "targets": [TARGET],
            },
            False,
        ),
        ({"pointing_mode": "earth_fixed", "beam_mode": "single", "cells": []}, False),
        ({"pointing_mode": "earth_fixed", "cells": [CELL]}, True),
        ({"pointing_mode": "earth_fixed", "beam_mode": None, "cells": [CELL]}, True),
        ({"pointing_mode": "earth_fixed", "beam_mode": "Multiple", "cells": []}, True),
        (
            {"pointing_mode": "earth_fixed", "beam_mode": " multiple ", "cells": []},
            True,
        ),
        ({"pointing_mode": "nadir", "beam_mode": "multiple", "cells": [CELL]}, False),
    ],
)
def test_c15_earth_fixed_beams_mode_uses_card_and_ground_list(rf, expected):
    assert earth_fixed_beams_mode(rf) is expected


@pytest.mark.parametrize(
    "rf",
    [
        {"pointing_mode": "earth_fixed", "beam_mode": "single", "targets": [TARGET]},
        {"pointing_mode": "earth_moving", "beam_mode": "single"},
        {"pointing_mode": "nadir", "beam_mode": "multiple"},
    ],
)
def test_cell_coordinate_row_is_checked_even_outside_cells_only_mode(rf):
    errors = validate_earth_fixed_request(
        {**rf, "cells": [{**CELL, "lat": 95, "freq_group": 9}]},
        analysis_mode="coverage",
    )
    assert "cell_lat_out_of_range" in errors
    if rf["beam_mode"] == "multiple":
        assert "cell_freq_group_invalid" in errors


def test_cells_coverage_is_accepted_with_required_assignment_rule():
    errors = validate_earth_fixed_request(
        {
            "pointing_mode": "earth_fixed",
            "assignment_rule": "highest_elevation",
            "cells": [CELL],
        },
        analysis_mode="coverage",
    )
    assert errors == []


def test_both_lists_and_earth_moving_cells_use_frozen_codes():
    both = validate_earth_fixed_request(
        {
            "pointing_mode": "earth_fixed",
            "assignment_rule": "highest_elevation",
            "cells": [CELL],
            "targets": [TARGET],
        },
        analysis_mode="coverage",
    )
    assert "earth_fixed_targets_and_cells" in both
    moving = validate_earth_fixed_request(
        {"pointing_mode": "nadir", "cells": [CELL]}, analysis_mode="coverage"
    )
    assert moving == ["cells_require_earth_fixed"]


def test_cells_point_and_footprint_are_refused_by_analysis_code():
    rf = {
        "pointing_mode": "earth_fixed",
        "assignment_rule": "highest_elevation",
        "cells": [CELL],
    }
    assert "cells_point_analysis_unsupported" in validate_earth_fixed_request(
        rf, analysis_mode="point"
    )
    assert "earth_fixed_footprint_unsupported" in validate_earth_fixed_request(
        rf, analysis_mode="footprint"
    )


def test_cell_ranges_colours_and_assignment_are_validated():
    rf = {
        "pointing_mode": "earth_fixed",
        "beam_mode": "multiple",
        "freq_reuse_factor": 2,
        "dual_pol": False,
        "assignment_rule": "highest_cn",
        "cells": [{**CELL, "lat": 95, "lon": 181, "freq_group": True, "pol": "C"}],
    }
    errors = validate_earth_fixed_request(rf, analysis_mode="coverage")
    assert errors == [
        "assignment_rule_cells_highest_elevation_only",
        "cell_lat_out_of_range",
        "cell_lon_out_of_range",
        "cell_freq_group_invalid",
        "cell_pol_invalid",
    ]


@pytest.mark.parametrize("value", [10**400, None, True, "2", 1.5, []])
def test_bad_frequency_group_never_raises(value):
    rf = {
        "pointing_mode": "earth_fixed",
        "beam_mode": "multiple",
        "freq_reuse_factor": 2,
        "assignment_rule": "highest_elevation",
        "cells": [{**CELL, "freq_group": value}],
    }
    assert "cell_freq_group_invalid" in validate_earth_fixed_request(
        rf, analysis_mode="coverage"
    )


@pytest.mark.parametrize("value", [None, True, "C", []])
def test_bad_polarization_never_raises(value):
    rf = {
        "pointing_mode": "earth_fixed",
        "beam_mode": "multiple",
        "assignment_rule": "highest_elevation",
        "cells": [{**CELL, "pol": value}],
    }
    assert "cell_pol_invalid" in validate_earth_fixed_request(
        rf, analysis_mode="coverage"
    )


def test_footprint_refusal_hides_the_empty_list_row():
    assert validate_earth_fixed_request(
        {"pointing_mode": "earth_fixed"}, analysis_mode="footprint"
    ) == ["earth_fixed_footprint_unsupported"]


def test_freq_group_must_not_exceed_frequency_group_count():
    rf = {
        "pointing_mode": "earth_fixed",
        "beam_mode": "multiple",
        "freq_reuse_factor": 2,
        "dual_pol": True,
        "assignment_rule": "highest_elevation",
        "cells": [{**CELL, "freq_group": 3}],
    }
    assert validate_earth_fixed_request(rf, analysis_mode="coverage") == [
        "cell_freq_group_invalid"
    ]


def test_sense_b_requires_dual_polarization_on_multiple_card():
    rf = {
        "pointing_mode": "earth_fixed",
        "beam_mode": "multiple",
        "freq_reuse_factor": 2,
        "dual_pol": False,
        "assignment_rule": "highest_elevation",
        "cells": [{**CELL, "pol": "B"}],
    }
    assert validate_earth_fixed_request(rf, analysis_mode="coverage") == [
        "cell_pol_b_requires_dual_pol"
    ]


def test_single_card_keeps_parked_cell_colours_without_validating_them():
    rf = {
        "pointing_mode": "earth_fixed",
        "beam_mode": "single",
        "freq_reuse_factor": 1,
        "dual_pol": False,
        "assignment_rule": "highest_elevation",
        "cells": [{**CELL, "freq_group": 9, "pol": "B"}],
    }
    assert validate_earth_fixed_request(rf, analysis_mode="coverage") == []


def test_malformed_nonempty_cells_do_not_add_empty_set_error():
    rf = {
        "pointing_mode": "earth_fixed",
        "assignment_rule": "highest_elevation",
        "cells": [],
        "rf_param_errors": ["cell_coordinate_invalid"],
        "rf_param_error_entries": [
            {
                "code": "cell_coordinate_invalid",
                "occurrence": {"cell_index": 1, "key": "lat"},
                "value": "x",
            }
        ],
    }
    assert validate_earth_fixed_request(rf, analysis_mode="coverage") == [
        "cell_coordinate_invalid"
    ]


def test_occurrence_entries_keep_two_cells_that_fail_the_same_rule():
    rf = {
        "pointing_mode": "earth_fixed",
        "beam_mode": "multiple",
        "freq_reuse_factor": 2,
        "dual_pol": True,
        "cells": [
            {**CELL, "label": "C1", "lat": 95},
            {**CELL, "label": "C2", "lat": -95},
        ],
    }
    entries = validate_b1_cell_entries(rf)
    assert [entry["code"] for entry in entries] == [
        "cell_lat_out_of_range",
        "cell_lat_out_of_range",
    ]
    assert [entry["occurrence"]["cell_index"] for entry in entries] == [1, 2]

    envelope = request_validation_error_envelope(entries)
    assert [entry["occurrence"]["cell_index"] for entry in envelope["errors"]] == [1, 2]


def test_footprint_precedes_s465_and_hides_empty_cells():
    rf = {
        "pointing_mode": "earth_fixed",
        "assignment_rule": "highest_elevation",
        "rx_pattern": "s465",
        "cells": [],
    }
    assert validate_earth_fixed_request(rf, analysis_mode="footprint") == [
        "earth_fixed_footprint_unsupported",
        "rx_pattern_s465_unsupported",
    ]
