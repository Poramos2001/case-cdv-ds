def run(first_month=None, last_month=None) -> None:
    """
    ETL main function, runs the pipeline for the specified month range, if no
    range is specified, it will run for the last six months, including the
    current one.

    Args:
        first_month (str, optional): First parquet month as 'MM'. Defaults to None.
        last_month (str, optional): Last parquet month as 'MM'. Defaults to None.

    Returns:
        None
    """
    # from etl.extract import extract_data
    # from etl.transform import transform_data
    # from etl.load import load_data

    # # Data extraction
    # raw_data = extract_data(first_month, last_month)

    # # Data transformation
    # transformed_data = transform_data(raw_data)

    # # Data loading
    # load_data(transformed_data)
    pass
