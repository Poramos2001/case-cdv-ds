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

CDV_CSV_PATH: Final[str] = "etl/spes_casa_dos_ventos.csv"

# Data quality: reasons a detailed row is discarded during transformation.
REASON_DUPLICATE: Final[str] = "duplicate row"
REASON_NULL_WIND: Final[str] = "null val_ventoverificado"
REASON_NULL_GENERATION: Final[str] = "null val_geracaoverificada"
REASON_NULL_INVALID_WIND_FLAG: Final[str] = "null flg_dadoventoinvalido"
REASON_INVALID_WIND: Final[str] = "flg_dadoventoinvalido != 0"

DQ_REPORT_DIR: Final[str] = "data/dq_reports"
DQ_MAX_ROWS: Final[int] = 20

# Data loading: output paths and filenames
PROCESSED_DIR: Final[str] = "data/processed"
PROCESSED_COMPLEX_FILENAME: Final[str] = "complex.parquet"
PROCESSED_SPE_FILENAME: Final[str] = "spe.parquet"

# CdV colors for plotting
HEX_COLORS: Final[tuple[str]] = (
    "#ff0000",  # Total energies red
    "#e2e52b",  # Yellow
    "#82cc77",  # Greenish
    "#3ec1e1",  # Blue
)
