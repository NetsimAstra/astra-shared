"""P2-34: supply the Cells group count to the A1 PFD reference check."""

import pytest

from astra_shared.earth_fixed_validation import occupied_cell_group_count


def cell(group=1, **updates):
    row = {"lat": 12, "lon": 34, "freq_group": group}
    row.update(updates)
    return row


@pytest.mark.parametrize(
    ("cells", "expected"),
    [
        ([cell(1), cell(2)], 2),
        ([cell(1), cell(1)], 1),
        ([cell(1), cell(2.0)], 2),
        ([{"lat": 12, "lon": 34}, cell(2)], 2),
        ([cell(1), cell("2")], 1),
        ([cell(1), cell(True)], 1),
        ([cell(1), cell(2), cell("2")], 2),
        ([cell(1), cell(2), cell(3, lat=95)], 2),
    ],
)
def test_multiple_card_occupied_groups_ignore_bad_rows(cells, expected):
    assert (
        occupied_cell_group_count(
            {"beam_mode": "multiple", "freq_reuse_factor": 3, "cells": cells}
        )
        == expected
    )


def test_single_card_cells_occupy_one_group():
    assert occupied_cell_group_count({"beam_mode": "single", "cells": [cell(2)]}) == 1


@pytest.mark.parametrize("mode", [None, "single"])
def test_default_single_card_occupies_only_group_one(mode):
    rf = {"cells": [cell(1), cell(2)]}
    if mode is not None:
        rf["beam_mode"] = mode
    assert occupied_cell_group_count(rf) == 1
    assert occupied_cell_group_count({**rf, "beam_mode": None}) == 1


def test_boolean_group_does_not_merge_with_valid_group():
    assert (
        occupied_cell_group_count(
            {
                "beam_mode": "multiple",
                "freq_reuse_factor": 3,
                "cells": [cell(True), cell(2)],
            }
        )
        == 1
    )


def test_group_above_reuse_factor_does_not_inflate_occupied_count():
    assert (
        occupied_cell_group_count(
            {
                "beam_mode": "multiple",
                "freq_reuse_factor": 2,
                "cells": [cell(1), cell(3)],
            }
        )
        == 1
    )


def test_absent_reuse_factor_defaults_to_three_but_explicit_null_does_not():
    rf = {"beam_mode": "multiple", "freq_reuse_factor": None, "cells": [cell(2)]}
    assert occupied_cell_group_count(rf) == 1
    assert (
        occupied_cell_group_count({**rf, "_raw_freq_reuse_factor_present": True}) == 0
    )


def test_malformed_list_does_not_claim_a_group():
    assert occupied_cell_group_count({"beam_mode": "multiple", "cells": "x"}) == 0


def test_out_of_range_reuse_factor_cannot_supply_occupied_groups():
    rf = {"beam_mode": "multiple", "freq_reuse_factor": 99, "cells": [cell(5)]}
    assert occupied_cell_group_count(rf) == 0


@pytest.mark.parametrize("mode", ["Multiple", " multiple "])
def test_multiple_token_variants_count_the_same_groups(mode):
    rf = {"beam_mode": mode, "freq_reuse_factor": 3, "cells": [cell(1), cell(2)]}
    assert occupied_cell_group_count(rf) == 2
