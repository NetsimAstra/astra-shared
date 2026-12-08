import json
from pathlib import Path

import pytest

from astra_shared.cell_lattice import (
    CellLatticeError,
    _round_half_away_from_zero,
    default_cell_lattice_colours,
    generate_cell_lattice,
)


def generate(**overrides):
    values = {
        "centre_lat": 0.0,
        "centre_lon": 0.0,
        "cell_diameter_km": 90.0,
        "rows": 4,
        "columns": 8,
        "colours": 4,
        "n_f": 4,
        "dual_pol": False,
    }
    values.update(overrides)
    return generate_cell_lattice(**values)


def test_checked_in_parity_fixture_matches_shared_generator():
    fixture_path = Path(__file__).parent / "fixtures" / "b1_cell_lattice_cases.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert fixture["schema_version"] == 1
    assert {case["name"] for case in fixture["cases"]} == {
        "worked_example",
        "antimeridian",
        "wrap_rounds_to_positive_180",
    }
    for case in fixture["cases"]:
        assert generate_cell_lattice(**case["input"]) == case["expected"]
    for case in fixture["spot_checks"]:
        assert generate_cell_lattice(**case["input"])[case["index"]] == case["expected"]


def test_worked_example_geometry_offset_labels_and_colours():
    cells = generate()
    assert len(cells) == 32
    assert cells[0] == {
        "label": "C01",
        "lat": pytest.approx(-1.057329, abs=1e-5),
        "lon": pytest.approx(-2.829693, abs=1e-5),
        "freq_group": 1,
        "pol": "A",
    }
    assert cells[8]["lon"] == pytest.approx(-2.425451, abs=1e-5)
    assert [cell["freq_group"] for cell in cells[:16]] == [
        1,
        2,
        1,
        2,
        1,
        2,
        1,
        2,
        3,
        4,
        3,
        4,
        3,
        4,
        3,
        4,
    ]


def test_dual_polarization_maps_four_colours_to_two_groups():
    cells = generate(rows=1, columns=4, n_f=2, dual_pol=True)
    assert [(c["freq_group"], c["pol"]) for c in cells] == [
        (1, "A"),
        (2, "A"),
        (1, "A"),
        (2, "A"),
    ]
    cells = generate(rows=2, columns=2, n_f=2, dual_pol=True)
    assert {(c["freq_group"], c["pol"]) for c in cells} == {
        (1, "A"),
        (2, "A"),
        (1, "B"),
        (2, "B"),
    }


def test_three_colour_pattern_and_c100_label():
    cells = generate(rows=10, columns=10, colours=3, n_f=3)
    assert cells[-1]["label"] == "C100"
    assert [c["freq_group"] for c in cells[:10]] == [1, 2, 3, 1, 2, 3, 1, 2, 3, 1]
    assert [c["freq_group"] for c in cells[10:14]] == [3, 1, 2, 3]
    assert [c["freq_group"] for c in cells[20:24]] == [1, 2, 3, 1]


def test_exact_cell_cap_and_label_after_c99():
    cells = generate(rows=25, columns=40, colours=3, n_f=3, cell_diameter_km=0.001)
    assert len(cells) == 1000
    assert cells[99]["label"] == "C100"
    assert cells[-1]["label"] == "C1000"
    assert [
        (cell["freq_group"], cell["pol"])
        for cell in generate(rows=2, columns=4, n_f=2, dual_pol=True)[:8]
    ] == [
        (1, "A"),
        (2, "A"),
        (1, "A"),
        (2, "A"),
        (1, "B"),
        (2, "B"),
        (1, "B"),
        (2, "B"),
    ]


@pytest.mark.parametrize(
    ("n_f", "dual_pol", "single_card", "expected"),
    [
        (1, False, False, 1),
        (2, False, False, 1),
        (2, True, False, 4),
        (3, False, False, 3),
        (4, False, False, 4),
        (4, False, True, 1),
    ],
)
def test_default_colour_count(n_f, dual_pol, single_card, expected):
    assert (
        default_cell_lattice_colours(n_f, dual_pol=dual_pol, single_card=single_card)
        == expected
    )


def test_antimeridian_wrap_and_rounding_stay_in_frozen_interval():
    cells = generate(centre_lon=180.0, rows=1, columns=3, colours=1, n_f=1)
    assert all(-180.0 < cell["lon"] <= 180.0 for cell in cells)
    assert -180.0 not in [cell["lon"] for cell in cells]
    assert _round_half_away_from_zero(0.0000005) == 0.000001
    assert _round_half_away_from_zero(-0.0000005) == -0.000001


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"centre_lat": 81}, "cell_lattice_centre_lat_out_of_range"),
        ({"cell_diameter_km": 0}, "cell_lattice_input_invalid"),
        ({"cell_diameter_km": 10_000.1}, "cell_lattice_input_invalid"),
        ({"rows": 0}, "cell_lattice_input_invalid"),
        ({"rows": 2.5}, "cell_lattice_input_invalid"),
        ({"rows": True}, "cell_lattice_input_invalid"),
        ({"rows": 40, "columns": 26}, "cell_lattice_too_many"),
        ({"rows": 1001, "columns": 1}, "cell_lattice_input_invalid"),
        ({"colours": 2}, "cell_lattice_colours_invalid"),
        (
            {"colours": 4, "n_f": 2, "dual_pol": False},
            "cell_lattice_colours_invalid",
        ),
        (
            {"centre_lat": 80, "cell_diameter_km": 10_000, "rows": 2},
            "cell_lattice_row_out_of_range",
        ),
    ],
)
def test_invalid_lattice_refuses_without_partial_output(overrides, code):
    with pytest.raises(CellLatticeError) as caught:
        generate(**overrides)
    assert caught.value.code == code


def test_whole_float_and_dimension_bounds():
    assert len(generate(rows=4.0, columns=1.0)) == 4
    assert len(generate(rows=1000, columns=1, cell_diameter_km=0.001)) == 1000
    for dimension in (1001, 10**4000):
        with pytest.raises(CellLatticeError) as caught:
            generate(rows=dimension, columns=1)
        assert caught.value.code == "cell_lattice_input_invalid"


def test_parity_fixture_patterns_labels_and_refusals():
    fixture = json.loads(
        (Path(__file__).parent / "fixtures" / "b1_cell_lattice_cases.json").read_text()
    )
    for case in fixture["pattern_cases"]:
        cells = generate_cell_lattice(**case["input"])
        assert [c["freq_group"] for c in cells] == case["groups"], case["name"]
        assert [c["pol"] for c in cells] == case["senses"], case["name"]
        assert [c["label"] for c in cells] == [
            f"C{i:02d}" for i in range(1, len(cells) + 1)
        ]
    for case in fixture["refusals"]:
        with pytest.raises(CellLatticeError) as caught:
            generate_cell_lattice(**case["input"])
        assert caught.value.code == case["code"]


def test_validator_accepts_exact_cap_and_rejects_above():
    from astra_shared.cell_lattice import validate_cell_lattice_inputs

    lattice = dict(
        centre_lat=0,
        centre_lon=0,
        cell_diameter_km=0.001,
        rows=25,
        columns=40,
        colours=3,
    )
    assert validate_cell_lattice_inputs(lattice, n_f=3) == []
    codes = [
        e["code"]
        for e in validate_cell_lattice_inputs(dict(lattice, columns=41), n_f=3)
    ]
    assert "cell_lattice_too_many" in codes


@pytest.mark.parametrize(
    "rows,diameter",
    [
        (10, 857.6521887304124),
        (28, 285.8840629101375),
    ],
)
def test_validator_and_generator_agree_at_pole_boundary(rows, diameter):
    from astra_shared.cell_lattice import validate_cell_lattice_inputs

    lattice = dict(
        centre_lat=60,
        centre_lon=0,
        cell_diameter_km=diameter,
        rows=rows,
        columns=1,
        colours=1,
    )
    refused_by_validator = any(
        item["code"] == "cell_lattice_row_out_of_range"
        for item in validate_cell_lattice_inputs(lattice, n_f=3)
    )
    try:
        generate_cell_lattice(**lattice, n_f=3)
    except CellLatticeError as exc:
        refused_by_generator = exc.code == "cell_lattice_row_out_of_range"
    else:
        refused_by_generator = False
    assert refused_by_validator == refused_by_generator


def test_one_row_outer_latitude_survives_independent_diameter_overflow():
    from astra_shared.cell_lattice import validate_cell_lattice_inputs

    lattice = dict(
        centre_lat=92,
        centre_lon=0,
        cell_diameter_km=1e308,
        rows=1,
        columns=1,
        colours=1,
    )
    codes = [item["code"] for item in validate_cell_lattice_inputs(lattice, n_f=3)]
    assert "cell_lattice_input_invalid" in codes
    assert "cell_lattice_row_out_of_range" in codes


@pytest.mark.parametrize("colours", [0, 5])
def test_generator_and_validator_use_same_colour_error(colours):
    from astra_shared.cell_lattice import validate_cell_lattice_inputs

    lattice = dict(
        centre_lat=0,
        centre_lon=0,
        cell_diameter_km=1,
        rows=1,
        columns=1,
        colours=colours,
    )
    assert "cell_lattice_colours_invalid" in [
        item["code"] for item in validate_cell_lattice_inputs(lattice, n_f=3)
    ]
    with pytest.raises(CellLatticeError) as caught:
        generate_cell_lattice(**lattice, n_f=3)
    assert caught.value.code == "cell_lattice_colours_invalid"


def test_extreme_cell_count_message_is_bounded():
    from astra_shared.earth_fixed_validation import validation_error_detail

    detail = validation_error_detail(
        "cell_lattice_too_many",
        {"rows": 1e300, "columns": 1e300, "count": 10**600},
    )
    assert "…" in detail["message"]
    assert len(detail["message"]) < 200


@pytest.mark.parametrize(
    "before,after",
    [
        ("cell_count > MAX_CELLS", "cell_count >= MAX_CELLS"),
        ("((column - row // 2 - row) % 3)", "((column - row) % 3)"),
        ('return colour - 2, "B"', 'return 5 - colour, "B"'),
    ],
)
def test_review_lattice_mutants_are_detected(before, after):
    import astra_shared.cell_lattice as lattice

    source = Path(lattice.__file__).read_text()
    assert before in source
    mutated = {}
    exec(compile(source.replace(before, after, 1), "mutated_lattice", "exec"), mutated)
    fixture = json.loads(
        (Path(__file__).parent / "fixtures" / "b1_cell_lattice_cases.json").read_text()
    )
    detected = False
    for case in fixture["pattern_cases"]:
        cells = mutated["generate_cell_lattice"](**case["input"])
        detected |= [c["freq_group"] for c in cells] != case["groups"]
        detected |= [c["pol"] for c in cells] != case["senses"]
    exact_cap = dict(
        centre_lat=0,
        centre_lon=0,
        cell_diameter_km=0.001,
        rows=25,
        columns=40,
        colours=3,
    )
    detected |= bool(mutated["validate_cell_lattice_inputs"](exact_cap, n_f=3))
    assert detected, (before, after)
