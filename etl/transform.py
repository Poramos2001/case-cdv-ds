"""Transformation of the extracted ONS COFF data, with a data quality report."""

import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

from etl.constants import (
    CDV_CSV_PATH,
    DQ_MAX_ROWS,
    DQ_REPORT_DIR,
    REASON_DUPLICATE,
    REASON_INVALID_WIND,
    REASON_NULL_GENERATION,
    REASON_NULL_INVALID_WIND_FLAG,
    REASON_NULL_WIND,
)

LOGGER = logging.getLogger(__name__)

_SPE_REPORT_COLUMNS = ["nom_conjuntousina", "nom_usina", "din_instante"]
_SPE_REASONS = (
    REASON_DUPLICATE,
    REASON_NULL_WIND,
    REASON_NULL_GENERATION,
    REASON_NULL_INVALID_WIND_FLAG,
    REASON_INVALID_WIND,
)
_COMPLEX_REPORT_COLUMNS = ["nom_usina", "din_instante"]
_COMPLEX_REASONS = (REASON_DUPLICATE,)


def _clean_spe(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split the detailed data into kept rows and discarded rows.

    A row is discarded if it is a duplicate (first occurrence is kept), has a
    null `val_ventoverificado`, `val_geracaoverificada` or
    `flg_dadoventoinvalido`, or has a non-zero `flg_dadoventoinvalido`. A row
    breaking several rules is discarded once, with every reason listed.

    Returns:
        (kept, discarded): `discarded` only has the columns used in the report
        plus `reason`.
    """
    flag = df["flg_dadoventoinvalido"]
    rules = {
        REASON_DUPLICATE: df.duplicated(keep="first"),
        REASON_NULL_WIND: df["val_ventoverificado"].isna(),
        REASON_NULL_GENERATION: df["val_geracaoverificada"].isna(),
        REASON_NULL_INVALID_WIND_FLAG: flag.isna(),
        REASON_INVALID_WIND: flag.notna() & flag.fillna(0).ne(0),
    }

    masks = pd.DataFrame(rules).astype(bool)
    discard = masks.any(axis=1)

    # Only the (few) discarded rows need their reasons spelled out.
    reasons = masks[discard].apply(
        lambda row: "; ".join(row.index[row]), axis=1
    )
    discarded = df.loc[discard, _SPE_REPORT_COLUMNS].assign(reason=reasons)
    return df.loc[~discard], discarded


def _filter_cdv_spes(df: pd.DataFrame) -> pd.DataFrame:
    """Keep only the Casa dos Ventos SPEs and add their `projeto`.

    The `ceg_core` (e.g. '033682-3' in 'EOL.CV.MA.033682-3.01') is matched
    against the `ceg` column of the CDV csv.
    """
    projects = pd.read_csv(CDV_CSV_PATH, dtype=str).set_index("ceg")["projeto"]

    df = df.assign(ceg_core=df["ceg"].str.split(".").str[-2])
    df["projeto"] = df["ceg_core"].map(projects)
    kept = df.loc[df["projeto"].notna()]
    LOGGER.info(
        "CDV filter: kept %d of %d rows (%d SPEs)",
        len(kept),
        len(df),
        kept["ceg_core"].nunique(),
    )
    return kept


def _clean_complex(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split the complex data into kept rows and discarded duplicate rows
    (first occurrence is kept)."""
    duplicated = df.duplicated(keep="first")
    discarded = df.loc[duplicated, _COMPLEX_REPORT_COLUMNS].assign(
        reason=REASON_DUPLICATE
    )
    return df.loc[~duplicated], discarded


def _format_rows(
    discarded: pd.DataFrame, limit: int | None
) -> list[str]:
    shown = discarded if limit is None else discarded.head(limit)
    lines = [
        "  " + " | ".join(str(value) for value in row)
        for row in shown.itertuples(index=False)
    ]
    if limit is not None and len(discarded) > limit:
        lines.append(f"  ... and {len(discarded) - limit} more")
    return lines


def _build_dq_report(
    name: str,
    reasons: tuple[str, ...],
    raw: pd.DataFrame,
    kept: pd.DataFrame,
    discarded: pd.DataFrame,
    limit: int | None,
) -> str:
    total = len(raw)
    pct = len(discarded) / total * 100 if total else 0.0
    lines = [
        f"Data quality report ({name} data)",
        f"Rows in: {total} | kept: {len(kept)} | "
        f"discarded: {len(discarded)} ({pct:.2f}%)",
    ]

    lines.append("Discarded rows by reason (a row may have several):")
    if discarded.empty:
        lines.append("  none")
    else:
        for label in reasons:
            matches = discarded["reason"].str.contains(label, regex=False)
            count = int(matches.sum())
            lines.append(f"  {label}: {count}")

        columns = " | ".join(discarded.columns)
        lines.append(f"Discarded rows ({columns}):")
        lines.extend(_format_rows(discarded, limit))

    lines.append("Null percentage per column (after cleaning):")
    null_pct = kept.isna().mean().mul(100).sort_values(ascending=False)
    lines.extend(f"  {col}: {value:.2f}%" for col, value in null_pct.items())
    return "\n".join(lines)


def _log_dq_report(
    name: str,
    reasons: tuple[str, ...],
    raw: pd.DataFrame,
    kept: pd.DataFrame,
    discarded: pd.DataFrame,
    max_rows: int,
) -> None:
    """Log the data quality report. If more than `max_rows` rows were
    discarded, the full report is also written to `DQ_REPORT_DIR`."""
    LOGGER.info(
        "\n%s",
        _build_dq_report(name, reasons, raw, kept, discarded, limit=max_rows),
    )
    if len(discarded) > max_rows:
        report_dir = Path(DQ_REPORT_DIR)
        report_dir.mkdir(parents=True, exist_ok=True)
        path = (
            report_dir
            / f"dq_report_{name}_{datetime.now():%Y%m%d_%H%M%S}.log"
        )
        path.write_text(
            _build_dq_report(name, reasons, raw, kept, discarded, limit=None)
            + "\n",
            encoding="utf-8",
        )
        LOGGER.info("Full data quality report written to %s", path)


def transform_data(
    raw_complex: pd.DataFrame,
    raw_spe: pd.DataFrame,
    max_rows: int = DQ_MAX_ROWS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Transform the extracted data and log a data quality report.

    The detailed (SPE) data is cleaned, filtered to the CDV SPEs and gets its
    project. The complex data only has its duplicate rows dropped. A data
    quality report is logged for each.

    Args:
        raw_complex: Eolic complex level data, only duplicate rows are
            dropped (first occurrence is kept).
        raw_spe: Detailed data.
        max_rows: Maximum number of discarded rows shown in each log report.
            If more rows than this were discarded, the full report is also
            written to `data/dq_reports/`.

    Returns:
        (complex, spe): the transformed dataframes.
    """
    spe, spe_discarded = _clean_spe(raw_spe)
    _log_dq_report(
        "detailed", _SPE_REASONS, raw_spe, spe, spe_discarded, max_rows
    )
    spe = _filter_cdv_spes(spe)

    complex_, complex_discarded = _clean_complex(raw_complex)
    _log_dq_report(
        "complex",
        _COMPLEX_REASONS,
        raw_complex,
        complex_,
        complex_discarded,
        max_rows,
    )

    return complex_, spe
