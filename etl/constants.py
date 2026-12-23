from typing import Final

AWS_REGION = "sa-east-1"

COFF_URL_TEMPLATE: Final[str] = (
    "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_tm/RESTRICAO_COFF_EOLICA_2026_{MM}.parquet"
)
COFF_DETAIL_URL_TEMPLATE: Final[str] = (
    "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_detail_tm/RESTRICAO_COFF_EOLICA_DETAIL_2026_{MM}.parquet"
)
