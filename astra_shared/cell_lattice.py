"""Reference cell-lattice generator for Multi-Beam B1.

The browser has a JavaScript mirror of this contract.  Keep this module free of
UI state so Shared tests can be the reference for geometry, colour assignment,
longitude wrapping, and rounding.
"""

from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP


WGS84_SEMI_MAJOR_M = 6_378_137.0
WGS84_ECCENTRICITY_SQUARED = 6.69437999014e-3
MAX_CELLS = 1_000
_COORDINATE_SCALE = 1_000_000


class CellLatticeError(ValueError):
    """A stable generator refusal that must produce no partial cell list."""

    def __init__(self, code: str, field: str, value: object):
        self.code = code
        self.field = field
        self.value = value
        # Python refuses to stringify very large integers by default.  The
        # refusal itself must remain typed, not turn into ValueError.
        try:
            shown = repr(value)
        except ValueError:
            shown = "<integer too large to display>"
        super().__init__(f"{field}: {code} (got {shown})")

    def __str__(self) -> str:
        return self.args[0]


def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _require_finite_number(
    value: object,
    field: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
    minimum_inclusive: bool = True,
) -> float:
    if not _is_finite_number(value):
        raise CellLatticeError("cell_lattice_input_invalid", field, value)
    result = float(value)
    if minimum is not None:
        below = result < minimum if minimum_inclusive else result <= minimum
        if below:
            raise CellLatticeError("cell_lattice_input_invalid", field, value)
    if maximum is not None and result > maximum:
        raise CellLatticeError("cell_lattice_input_invalid", field, value)
    return result


def _require_integer(value: object, field: str, *, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CellLatticeError("cell_lattice_input_invalid", field, value)
    if (
        not _is_finite_number(value)
        or value < 1
        or (maximum is not None and value > maximum)
        or int(value) != value
    ):
        raise CellLatticeError("cell_lattice_input_invalid", field, value)
    return int(value)


def validate_cell_lattice_inputs(
    lattice: object,
    *,
    n_f: object = None,
    dual_pol: object = False,
    single_card: bool = False,
) -> list[dict]:
    """Return all ordered input failures without constructing lattice rows."""
    if lattice is None:
        return []
    if not isinstance(lattice, dict):
        return [
            {
                "code": "cell_lattice_not_object",
                "occurrence": {"key": "cell_lattice"},
                "value": lattice,
            }
        ]

    invalid: list[dict] = []
    centre: list[dict] = []
    outer: list[dict] = []
    count: list[dict] = []
    colours_errors: list[dict] = []

    def entry(code: str, field: str, value: object, **context) -> dict:
        return {
            "code": code,
            "occurrence": {"key": field},
            "field_name": field,
            "value": value,
            **context,
        }

    raw_lat = lattice.get("centre_lat")
    raw_lon = lattice.get("centre_lon")
    raw_diameter = lattice.get("cell_diameter_km")
    raw_rows = lattice.get("rows")
    raw_columns = lattice.get("columns")
    raw_colours = lattice.get("colours")

    lat_valid = _is_finite_number(raw_lat)
    lon_valid = _is_finite_number(raw_lon)
    diameter_valid = (
        _is_finite_number(raw_diameter) and 0 < float(raw_diameter) <= 10_000
    )

    def valid_dimension(value: object) -> bool:
        return (
            _is_finite_number(value) and 1 <= value <= MAX_CELLS and int(value) == value
        )

    rows_valid = valid_dimension(raw_rows)
    columns_valid = valid_dimension(raw_columns)
    # Independent derived rows still run when a dimension exceeds its own cap.
    # They only need whole, positive, finite operands.
    rows_computable = (
        _is_finite_number(raw_rows) and raw_rows >= 1 and int(raw_rows) == raw_rows
    )
    columns_computable = (
        _is_finite_number(raw_columns)
        and raw_columns >= 1
        and int(raw_columns) == raw_columns
    )
    diameter_computable = _is_finite_number(raw_diameter) and raw_diameter > 0

    if lat_valid and abs(float(raw_lat)) > 80:
        centre.append(
            entry("cell_lattice_centre_lat_out_of_range", "centre_lat", raw_lat)
        )
    elif not lat_valid:
        invalid.append(
            entry(
                "cell_lattice_input_invalid",
                "centre_lat",
                raw_lat,
                range="a finite number from -80 to 80",
            )
        )
    if not lon_valid or not -180 <= float(raw_lon) <= 180:
        invalid.append(
            entry(
                "cell_lattice_input_invalid",
                "centre_lon",
                raw_lon,
                range="a finite number from -180 to 180",
            )
        )
    if not diameter_valid:
        invalid.append(
            entry(
                "cell_lattice_input_invalid",
                "cell_diameter_km",
                raw_diameter,
                range="a finite number above 0 and at most 10000",
            )
        )
    if not rows_valid:
        invalid.append(
            entry(
                "cell_lattice_input_invalid",
                "rows",
                raw_rows,
                range="a whole number from 1 to 1000",
            )
        )
    if not columns_valid:
        invalid.append(
            entry(
                "cell_lattice_input_invalid",
                "columns",
                raw_columns,
                range="a whole number from 1 to 1000",
            )
        )

    cell_count = (
        int(raw_rows) * int(raw_columns)
        if rows_computable and columns_computable
        else None
    )
    if cell_count is not None and cell_count > MAX_CELLS:
        count.append(
            entry(
                "cell_lattice_too_many",
                "rows_columns",
                cell_count,
                rows=raw_rows,
                columns=raw_columns,
                count=cell_count,
            )
        )

    if lat_valid and diameter_computable and rows_computable:
        lat0 = math.radians(float(raw_lat))
        sin_lat = math.sin(lat0)
        curvature = 1.0 - WGS84_ECCENTRICITY_SQUARED * sin_lat * sin_lat
        radius_m = (
            WGS84_SEMI_MAJOR_M * (1.0 - WGS84_ECCENTRICITY_SQUARED) / (curvature**1.5)
        )
        # Match generate_cell_lattice: multiply the row offset in radians
        # before converting to degrees. For a single row the offset is zero
        # even when an independently invalid diameter overflows in metres.
        diameter_m = float(raw_diameter) * 1_000.0
        row_step_rad = (math.sqrt(3.0) / 2.0) * diameter_m / radius_m
        offset = (
            0.0
            if raw_rows == 1
            else math.degrees(((raw_rows - 1) / 2.0) * row_step_rad)
        )
        outer_lat = float(raw_lat) + math.copysign(offset, float(raw_lat) or 1.0)
        if abs(outer_lat) > 90:
            display_lat = (
                _round_half_away_from_zero(outer_lat, 2)
                if math.isfinite(outer_lat) and abs(outer_lat) < 1e20
                else (outer_lat if math.isfinite(outer_lat) else "infinite")
            )
            outer.append(
                entry(
                    "cell_lattice_row_out_of_range", "rows", raw_rows, lat=display_lat
                )
            )

    if not single_card:
        colours_valid = valid_dimension(raw_colours) and raw_colours <= 4
        n_f = 3 if n_f is None else n_f
        nf_valid = valid_dimension(n_f) and n_f <= 8
        accepted_shape = colours_valid and raw_colours in {1, 3, 4}
        pair_valid = (
            (raw_colours <= n_f or (raw_colours == 4 and n_f == 2 and dual_pol is True))
            if accepted_shape and nf_valid
            else True
        )
        if not accepted_shape or (
            nf_valid
            and not pair_valid
            and not (raw_colours == 4 and n_f == 2 and not isinstance(dual_pol, bool))
        ):
            colours_errors.append(
                entry("cell_lattice_colours_invalid", "colours", raw_colours, n_f=n_f)
            )

    return centre + outer + count + invalid + colours_errors


def _round_half_away_from_zero(value: float, digits: int = 6) -> float:
    # Scaling the float before adding 0.5 can manufacture a half-way value
    # from a coordinate that is actually below it (for example C276).
    quantum = Decimal(1).scaleb(-digits)
    rounded = Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)
    return float(rounded) if rounded else 0.0


def _wrap_longitude(lon_deg: float) -> float:
    """Reduce to the specification's open/closed interval (-180, 180]."""
    reduced = math.fmod(lon_deg, 360.0)
    if reduced > 180.0:
        reduced -= 360.0
    if reduced <= -180.0:
        reduced += 360.0
    return reduced


def default_cell_lattice_colours(
    n_f: int, *, dual_pol: bool = False, single_card: bool = False
) -> int:
    """Return the frozen default reuse-colour count."""
    if single_card:
        return 1
    if n_f >= 4 or (n_f == 2 and dual_pol):
        return 4
    if n_f == 3:
        return 3
    return 1


def _validate_colour_plan(
    colours: object, n_f: object, dual_pol: object
) -> tuple[int, int, bool]:
    try:
        colours_i = _require_integer(colours, "colours", maximum=4)
    except CellLatticeError as exc:
        raise CellLatticeError(
            "cell_lattice_colours_invalid", "colours", colours
        ) from exc
    n_f_i = _require_integer(n_f, "n_f", maximum=8)
    if not isinstance(dual_pol, bool):
        raise CellLatticeError("cell_lattice_colours_invalid", "dual_pol", dual_pol)
    accepted = colours_i in {1, 3, 4} and (
        n_f_i >= colours_i or (colours_i == 4 and n_f_i == 2 and dual_pol)
    )
    if not accepted:
        raise CellLatticeError("cell_lattice_colours_invalid", "colours", colours)
    return colours_i, n_f_i, dual_pol


def _colour_for(row: int, column: int, colours: int) -> int:
    if colours == 4:
        return 1 + ((column - row // 2) % 2) + 2 * (row % 2)
    if colours == 3:
        return 1 + ((column - row // 2 - row) % 3)
    return 1


def _group_and_sense(colour: int, n_f: int, dual_pol: bool) -> tuple[int, str]:
    if colour <= n_f:
        return colour, "A"
    if n_f == 2 and dual_pol and colour in (3, 4):
        return colour - 2, "B"
    raise CellLatticeError("cell_lattice_colours_invalid", "colours", colour)


def generate_cell_lattice(
    centre_lat: object,
    centre_lon: object,
    cell_diameter_km: object,
    rows: object,
    columns: object,
    colours: object,
    n_f: object = 3,
    dual_pol: object = False,
) -> list[dict]:
    """Generate the B1 cell list, or raise before returning any cells.

    Rows are ordered south-to-north and columns west-to-east.  Coordinates are
    wrapped before being rounded to six decimal places, half away from zero.
    """
    lat0_deg = _require_finite_number(centre_lat, "centre_lat")
    if abs(lat0_deg) > 80.0:
        raise CellLatticeError(
            "cell_lattice_centre_lat_out_of_range", "centre_lat", centre_lat
        )
    lon0_deg = _require_finite_number(
        centre_lon, "centre_lon", minimum=-180.0, maximum=180.0
    )
    diameter_km = _require_finite_number(
        cell_diameter_km,
        "cell_diameter_km",
        minimum=0.0,
        maximum=10_000.0,
        minimum_inclusive=False,
    )
    row_count = _require_integer(rows, "rows", maximum=MAX_CELLS)
    column_count = _require_integer(columns, "columns", maximum=MAX_CELLS)
    if row_count * column_count > MAX_CELLS:
        raise CellLatticeError(
            "cell_lattice_too_many", "rows_columns", row_count * column_count
        )
    colours_i, n_f_i, dual_pol_b = _validate_colour_plan(colours, n_f, dual_pol)

    lat0_rad = math.radians(lat0_deg)
    sin_lat = math.sin(lat0_rad)
    curvature = 1.0 - WGS84_ECCENTRICITY_SQUARED * sin_lat * sin_lat
    radius_n_m = WGS84_SEMI_MAJOR_M / math.sqrt(curvature)
    radius_m_m = (
        WGS84_SEMI_MAJOR_M * (1.0 - WGS84_ECCENTRICITY_SQUARED) / (curvature**1.5)
    )
    diameter_m = diameter_km * 1_000.0
    row_step_rad = (math.sqrt(3.0) / 2.0) * diameter_m / radius_m_m
    column_step_rad = diameter_m / (radius_n_m * math.cos(lat0_rad))

    row_latitudes = [
        lat0_deg + math.degrees((row - (row_count - 1) / 2.0) * row_step_rad)
        for row in range(row_count)
    ]
    outer_latitude = max(row_latitudes, key=lambda value: abs(value))
    if abs(outer_latitude) > 90.0:
        raise CellLatticeError("cell_lattice_row_out_of_range", "rows", outer_latitude)

    cells: list[dict] = []
    for row, latitude in enumerate(row_latitudes):
        for column in range(column_count):
            longitude = lon0_deg + math.degrees(
                (column - (column_count - 1) / 2.0 + (0.5 if row % 2 else 0.0))
                * column_step_rad
            )
            longitude = _round_half_away_from_zero(_wrap_longitude(longitude))
            if longitude <= -180.0:
                longitude = 180.0
            latitude_rounded = _round_half_away_from_zero(latitude)
            colour = _colour_for(row, column, colours_i)
            group, sense = _group_and_sense(colour, n_f_i, dual_pol_b)
            index = len(cells) + 1
            cells.append(
                {
                    "label": f"C{index:02d}",
                    "lat": latitude_rounded,
                    "lon": longitude,
                    "freq_group": group,
                    "pol": sense,
                }
            )
    return cells
