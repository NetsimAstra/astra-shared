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


def test_malformed_list_does_not_claim_a_group():
    assert occupied_cell_group_count({"beam_mode": "multiple", "cells": "x"}) == 0
