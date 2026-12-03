import pytest

from astra_shared.earth_fixed_validation import (
    earth_fixed_list_kind,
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
