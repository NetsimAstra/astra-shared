"""Reference cell-lattice generator for Multi-Beam B1.

The browser has a JavaScript mirror of this contract.  Keep this module free of
UI state so Shared tests can be the reference for geometry, colour assignment,
longitude wrapping, and rounding.
"""

from __future__ import annotations

import math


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
        super().__init__(f"{field}: {code} (got {value!r})")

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


def _require_integer(value: object, field: str, *, maximum: int = 1_000) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CellLatticeError("cell_lattice_input_invalid", field, value)
    if value < 1 or value > maximum:
        raise CellLatticeError("cell_lattice_input_invalid", field, value)
    return value


def _round_half_away_from_zero(value: float, digits: int = 6) -> float:
    scale = 10**digits
    rounded = math.floor(abs(value) * scale + 0.5) / scale
    return math.copysign(rounded, value) if rounded else 0.0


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


def _validate_colour_plan(colours: object, n_f: object, dual_pol: object) -> tuple[int, int, bool]:
    colours_i = _require_integer(colours, "colours", maximum=4)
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
    n_f: object,
    dual_pol: object,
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
    row_count = _require_integer(rows, "rows")
    column_count = _require_integer(columns, "columns")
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
        WGS84_SEMI_MAJOR_M
        * (1.0 - WGS84_ECCENTRICITY_SQUARED)
        / (curvature ** 1.5)
    )
    diameter_m = diameter_km * 1_000.0
    row_step_rad = (math.sqrt(3.0) / 2.0) * diameter_m / radius_m_m
    column_step_rad = diameter_m / (radius_n_m * math.cos(lat0_rad))

    row_latitudes = [
        lat0_deg
        + math.degrees((row - (row_count - 1) / 2.0) * row_step_rad)
        for row in range(row_count)
    ]
    outer_latitude = max(row_latitudes, key=lambda value: abs(value))
    if abs(outer_latitude) > 90.0:
        raise CellLatticeError(
            "cell_lattice_row_out_of_range", "rows", outer_latitude
        )

    cells: list[dict] = []
    for row, latitude in enumerate(row_latitudes):
        for column in range(column_count):
            longitude = lon0_deg + math.degrees(
                (
                    column
                    - (column_count - 1) / 2.0
                    + (0.5 if row % 2 else 0.0)
                )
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
