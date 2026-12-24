from datetime import date, datetime

from etl.constants import DEFAULT_MONTHS


def _parse_year_month(value: str) -> tuple[int, int]:
    try:
        parsed = datetime.strptime(value, "%Y-%m")
    except ValueError:
        raise ValueError(
            f"Invalid year-month {value!r}, expected 'YYYY-MM'"
        ) from None
    return parsed.year, parsed.month


def build_month_range(
    first_date: str | None = None, last_date: str | None = None
) -> list[tuple[int, int]]:
    """Build an inclusive, chronologically ordered list of (year, month) pairs.

    If both dates are None, the range is the last six months, including the
    current one. If both are given, they are the range bounds. Giving only one
    of them is an error.

    Args:
        first_date (str, optional): First month as 'YYYY-MM'.
        last_date (str, optional): Last month as 'YYYY-MM'.

    Raises:
        ValueError: If only one date is given, a date is malformed, or
            first_date is after last_date.
    """
    if (first_date is None) != (last_date is None):
        raise ValueError(
            "first_date and last_date must both be given or both be None"
        )

    # NOTE: Here each month is converted to a zero-based index
    if first_date is None or last_date is None:
        today = date.today()
        end = today.year * 12 + today.month - 1
        start = end - (DEFAULT_MONTHS - 1)
    else:
        first_year, first_month = _parse_year_month(first_date)
        last_year, last_month = _parse_year_month(last_date)
        start = first_year * 12 + first_month - 1
        end = last_year * 12 + last_month - 1
        if start > end:
            raise ValueError(
                f"first_date {first_date!r} is after last_date {last_date!r}"
            )

    months = []
    for index in range(start, end + 1):
        year, month_index = divmod(index, 12)
        months.append((year, month_index + 1))
    return months
