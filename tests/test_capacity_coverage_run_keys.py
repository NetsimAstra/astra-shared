"""MB-D46/MB-D231: the capacity keys on a Coverage run with cells.

A Coverage run in Earth-fixed beams mode with a non-empty cell list computes
capacity_bps from shannon_attenuation_factor and overhead_percent whatever the
digital-link setting, so it checks both. The caller says only whether the run
is a Coverage run (``coverage_run``); every other request keeps the
digital-link rule (alpha only with the link on and Auto MCS, OH only with the
link on).
"""

import math

import pytest

from astra_shared.earth_fixed_validation import validation_entries_for_codes
from astra_shared.param_parsing import RfParamParseError, parse_rf_params

CELL = {"label": "C1", "lat": 12.5, "lon": 77.25}
BASE = {
    "rf_schema_version": 2,
    "clutter_mode": "disabled",
    "pointing_mode": "earth_fixed",
    "cells": [CELL],
}
LINK_MODES = {
    "off": {"digital_link": False},
    "fixed": {"digital_link": True, "mcs_selection": "fixed"},
    "auto": {"digital_link": True, "mcs_selection": "auto"},
}
ALPHA = "shannon_attenuation_factor_invalid"
OH = "overhead_percent_invalid"


def codes(extra, **kwargs):
    parsed = parse_rf_params({**BASE, **extra}, collect_errors=True, **kwargs)
    return parsed["rf_param_errors"]


@pytest.mark.parametrize("link", sorted(LINK_MODES))
@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("shannon_attenuation_factor", 0, ALPHA),
        ("shannon_attenuation_factor", 1.5, ALPHA),
        ("shannon_attenuation_factor", math.nan, ALPHA),
        ("shannon_attenuation_factor", "nan", ALPHA),
        ("overhead_percent", 50, OH),
        ("overhead_percent", 60, OH),
        ("overhead_percent", math.inf, OH),
    ],
)
def test_coverage_run_with_cells_checks_both_keys_in_every_link_mode(link, field, value, code):
    assert code in codes({**LINK_MODES[link], field: value}, coverage_run=True)


@pytest.mark.parametrize("link", sorted(LINK_MODES))
def test_coverage_run_with_cells_accepts_the_range_ends(link):
    found = codes(
        {**LINK_MODES[link], "shannon_attenuation_factor": 1, "overhead_percent": 0},
        coverage_run=True,
    )
    assert ALPHA not in found and OH not in found
    found = codes(
        {**LINK_MODES[link], "shannon_attenuation_factor": 1e-9, "overhead_percent": 49.99},
        coverage_run=True,
    )
    assert ALPHA not in found and OH not in found


def test_coverage_run_uses_the_checked_values():
    parsed = parse_rf_params(
        {**BASE, "digital_link": False, "shannon_attenuation_factor": 1, "overhead_percent": 20},
        collect_errors=True,
        coverage_run=True,
    )
    assert parsed["shannon_attenuation_factor"] == 1.0
    assert parsed["overhead_percent"] == 20.0


@pytest.mark.parametrize(
    "extra",
    [
        {"shannon_attenuation_factor": 1.5},
        {"shannon_attenuation_factor": math.nan},
        {"overhead_percent": 60},
    ],
)
def test_a_run_that_is_not_coverage_keeps_main_rule_with_cells(extra):
    # Point Analysis, Footprint, RF log: the default and an explicit False.
    for kwargs in ({}, {"coverage_run": False}):
        found = codes({"digital_link": False, **extra}, **kwargs)
        assert ALPHA not in found and OH not in found


def test_a_run_that_is_not_coverage_keeps_main_defaults_for_hidden_values():
    parsed = parse_rf_params(
        {**BASE, "digital_link": False, "shannon_attenuation_factor": math.nan},
        collect_errors=True,
    )
    assert parsed["shannon_attenuation_factor"] == 0.6


@pytest.mark.parametrize(
    "extra",
    [
        {"cells": []},
        {"cells": None},
        {"pointing_mode": "nadir", "cells": []},
    ],
)
def test_coverage_run_without_cells_keeps_main_rule(extra):
    found = codes(
        {"digital_link": False, "shannon_attenuation_factor": 1.5, "overhead_percent": 60, **extra},
        coverage_run=True,
    )
    assert ALPHA not in found and OH not in found


def test_coverage_run_with_cells_on_nadir_keeps_main_rule():
    # Cells need Earth-fixed beams mode (refused by the request check, not
    # here); a nadir run computes no capacity_bps.
    found = codes(
        {"pointing_mode": "nadir", "digital_link": False,
         "shannon_attenuation_factor": 1.5, "overhead_percent": 60},
        coverage_run=True,
    )
    assert ALPHA not in found and OH not in found


def test_coverage_run_without_cells_still_checks_alpha_on_auto_as_on_main():
    found = codes(
        {"cells": [], "digital_link": True, "mcs_selection": "auto",
         "shannon_attenuation_factor": 1.5},
        coverage_run=True,
    )
    assert ALPHA in found


def test_cells_json_counts_as_a_cell_list():
    found = codes(
        {"cells": None, "cells_json": '[{"label": "C1", "lat": 1, "lon": 2}]',
         "digital_link": False, "shannon_attenuation_factor": 1.5},
        coverage_run=True,
    )
    assert ALPHA in found


def test_non_collect_mode_raises_the_typed_code():
    with pytest.raises(RfParamParseError) as caught:
        parse_rf_params(
            {**BASE, "digital_link": False, "shannon_attenuation_factor": 1.5},
            coverage_run=True,
        )
    assert caught.value.codes == [ALPHA]


def test_entries_keep_table_order_and_registry_text():
    parsed = parse_rf_params(
        {**BASE, "digital_link": False, "beam_hopping": "on",
         "illumination_pattern": "zigzag", "shannon_attenuation_factor": 1.5,
         "overhead_percent": 60, "dwell_s": -1},
        collect_errors=True,
        coverage_run=True,
    )
    entries = validation_entries_for_codes(parsed, parsed["rf_param_errors"])
    picked = [entry for entry in entries
              if entry["code"] in {"illumination_pattern_invalid", ALPHA, OH, "dwell_s_invalid"}]
    assert [entry["code"] for entry in picked] == [
        "illumination_pattern_invalid", ALPHA, OH, "dwell_s_invalid",
    ]
    messages = {entry["code"]: entry["message"] for entry in picked}
    assert messages[ALPHA] == "Shannon attenuation factor must be a finite number in (0, 1]."
    assert messages[OH] == "Overhead must be a finite percentage where 0 <= OH < 50."
