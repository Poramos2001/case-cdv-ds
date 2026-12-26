from typing import Final

# Constants for S3 data extraction
COFF_URL_TEMPLATE: Final[str] = (
    "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_tm/RESTRICAO_COFF_EOLICA_{YYYY}_{MM}.parquet"
)
COFF_DETAIL_URL_TEMPLATE: Final[str] = (
    "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_detail_tm/RESTRICAO_COFF_EOLICA_DETAIL_{YYYY}_{MM}.parquet"
)
AWS_REGION = "sa-east-1"
DEFAULT_MONTHS = 6

# Error codes S3 returns for HEAD/GET on a key that does not exist.
MISSING_OBJECT_CODES = ("404", "NoSuchKey", "NotFound")