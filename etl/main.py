from etl.extract import ONSExtractor
from etl.helpers import build_month_range


def run(first_date: str | None = None, last_date: str | None = None) -> None:
    """
    ETL main function, runs the pipeline for the specified date range, if no
    range is specified, it will run for the last six months, including the
    current one.

    Args:
        first_date (str, optional): First month as 'YYYY-MM'. Defaults to None.
        last_date (str, optional): Last month as 'YYYY-MM'. Defaults to None.

    Raises:
        ValueError: If only one of the dates is given, or the range is invalid.

    Returns:
        None
    """
    months = build_month_range(first_date, last_date)

    # from etl.transform import transform_data
    # from etl.load import load_data

    # Data extraction
    raw_complex, raw_spe = ONSExtractor().extract_range(months)

    # # Data transformation
    # transformed_data = transform_data(raw_data)

    # # Data loading
    # load_data(transformed_data)
