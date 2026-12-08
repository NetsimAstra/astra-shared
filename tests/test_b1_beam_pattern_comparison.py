"""R1 comparison of the resolved beam table, peak and nominal scan angle."""

from copy import deepcopy

import pytest

from astra_shared.earth_fixed_validation import (
    compare_b1_beam_pattern,
    validate_b1_beam_entries,
)


TABLE = {
    "psi_deg": [0, 10],
    "phi_deg": [0, 90],
    "gain_dbi": [[0, -2], [-3, -5]],
    "enabled": True,
    "validation": {"is_valid": True},
}


def beam(**overrides):
    return {
        "label": "B1",
        "pattern": "left.csv",
        "pattern_table": deepcopy(TABLE),
        "pattern_peak_gain_dbi": 30,
        "max_gain_dbi": 40,
        "scan_state_deg": 0,
        **overrides,
    }


def mismatch(first, second):
    return compare_b1_beam_pattern(first, second, {"antenna_model": "custom"})


def test_equal_inline_tables_ignore_filename_enabled_and_validation_record():
    first = beam()
    other = beam(pattern="right.csv")
    other["pattern_table"]["enabled"] = False
    other["pattern_table"]["validation"] = {"is_valid": False, "errors": ["old"]}
    other["max_gain_dbi"] = 35
    assert mismatch(first, other) is None
    rf = {
        "pointing_mode": "earth_fixed",
        "beam_mode": "multiple",
        "antenna_model": "custom",
        "beams": [first, other],
    }
    assert not any(
        item["code"] == "earth_fixed_beam_pattern_mismatch"
        for item in validate_b1_beam_entries(rf)
    )


@pytest.mark.parametrize(
    "metadata",
    [
        {"filename": "other.csv"},
        {"frequency_hz": 12_000_000_000},
        {"source_format": "csv"},
        {"schema_version": 7},
    ],
)
def test_equal_tables_ignore_file_and_metadata_fields(metadata):
    other = beam(pattern="other.csv")
    other["pattern_table"].update(metadata)
    assert mismatch(beam(), other) is None


def test_pattern_names_without_inline_tables_do_not_enter_engine_comparison():
    first = beam(pattern_table=None, pattern="a.csv")
    other = beam(pattern_table=None, pattern="b.csv")
    assert mismatch(first, other) is None


def test_different_inline_tables_override_equal_pattern_names():
    other = beam()
    other["pattern_table"]["gain_dbi"][0][0] = 1
    assert mismatch(beam(), other) == "pattern"


@pytest.mark.parametrize("swap", [False, True])
def test_table_on_one_beam_only_differs_in_both_orders(swap):
    first, other = beam(), beam(pattern_table=None)
    if swap:
        first, other = other, first
    assert mismatch(first, other) == "pattern"


def test_csv_peak_takes_precedence_over_typed_row_gain():
    assert mismatch(beam(max_gain_dbi=40), beam(max_gain_dbi=35)) is None
    assert mismatch(beam(), beam(pattern_peak_gain_dbi=25)) == "max_gain_dbi"


def test_out_of_range_csv_peak_falls_back_to_typed_gain():
    first = beam(pattern_table=None, pattern_peak_gain_dbi=150)
    other = beam(pattern_table=None, pattern_peak_gain_dbi=30)
    assert mismatch(first, other) == "max_gain_dbi"
    assert mismatch(other, first) == "max_gain_dbi"


def test_itu_s672_gain_below_minimum_cannot_create_gain_mismatch():
    first = beam(pattern_table=None, pattern_peak_gain_dbi=None, max_gain_dbi=9)
    other = beam(pattern_table=None, pattern_peak_gain_dbi=None, max_gain_dbi=20)
    rf = {"antenna_model": "itu_s672"}
    assert compare_b1_beam_pattern(first, other, rf) is None
    assert compare_b1_beam_pattern(other, first, rf) is None


def test_invalid_gain_does_not_hide_independent_scan_difference():
    first = beam(pattern_table=None, pattern_peak_gain_dbi=None, max_gain_dbi=61)
    other = beam(
        pattern_table=None,
        pattern_peak_gain_dbi=None,
        max_gain_dbi=40,
        scan_state_deg=1,
    )
    assert mismatch(first, other) == "scan_state_deg"
    assert (
        mismatch(
            first, beam(pattern_table=None, pattern_peak_gain_dbi=None, max_gain_dbi=40)
        )
        is None
    )


def test_invalid_scan_does_not_create_pattern_mismatch():
    first = beam(scan_state_deg=91)
    assert mismatch(first, beam()) is None


@pytest.mark.parametrize(
    "gain,expected", [(20.009999, None), (20.01, None), (20.010001, "max_gain_dbi")]
)
def test_gain_tolerance_is_inclusive(gain, expected):
    first = beam(pattern_table=None, pattern_peak_gain_dbi=None, max_gain_dbi=20)
    other = beam(pattern_table=None, pattern_peak_gain_dbi=None, max_gain_dbi=gain)
    assert mismatch(first, other) == expected
