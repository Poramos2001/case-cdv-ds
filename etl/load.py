"""Loading of the transformed ONS COFF data into local Parquet files."""

import logging
from pathlib import Path

import pandas as pd

from etl.constants import PROCESSED_COMPLEX_FILENAME, PROCESSED_SPE_FILENAME

LOGGER = logging.getLogger(__name__)


def load_data(
    complex_df: pd.DataFrame, spe_df: pd.DataFrame, output_dir: Path
) -> None:
    """Write the transformed dataframes as Parquet files, replacing any
    previous run's files.

    Args:
        complex_df: Transformed eolic complex level data.
        spe_df: Transformed detailed data.
        output_dir: Directory for the files, created if it does not exist.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    for df, filename in (
        (complex_df, PROCESSED_COMPLEX_FILENAME),
        (spe_df, PROCESSED_SPE_FILENAME),
    ):
        path = output_dir / filename
        df.to_parquet(path, index=False)
        LOGGER.info("Wrote %d rows to %s", len(df), path)
