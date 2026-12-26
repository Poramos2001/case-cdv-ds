import logging
import sys
from pathlib import Path

import pandas as pd

from etl.constants import PROCESSED_DIR
from etl.extract import ONSExtractor
from etl.helpers import build_month_range
from etl.load import load_data
from etl.transform import transform_data


def run(
    first_date: str | None = None, last_date: str | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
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
        tuple[pd.DataFrame, pd.DataFrame]: The transformed eolic complex level
            data and the transformed detailed data, the same ones written to
            the processed parquet files.
    """
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, stream=sys.stdout)

    months = build_month_range(first_date, last_date)

    # Data extraction
    logging.info(
        f"Extracting data from {months[0][0]}-{months[0][1]} to "
        f"{months[-1][0]}-{months[-1][1]}\n"
    )
    raw_complex, raw_spe = ONSExtractor().extract_range(months)

    # Data transformation
    logging.info("\n\nTransforming data\n")
    transformed_complex, transformed_spe = transform_data(raw_complex, raw_spe)

    # Data loading
    logging.info("\n\nLoading data\n")
    load_data(
        transformed_complex, transformed_spe, output_dir=Path(PROCESSED_DIR)
    )

    return transformed_complex, transformed_spe
