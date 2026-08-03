"""
dataio.py
=========

Data loading and cleaning for Module C, the Rock & Fluid Data Dashboard.

This module is kept separate from the Streamlit page for the same reason
:mod:`engineering` is: the cleaning logic is where the subtle bugs live, so it
needs to be unit-testable without a running Streamlit server.  Nothing here
imports Streamlit.

The functions are written for *real* core-analysis exports rather than
idealised ones.  Files in the wild arrive with inconsistent column names, a
porosity column that might be a fraction or a percentage, numbers stored as
text with thousands separators, and gaps where a plug was never measured.
Each of those is handled explicitly, and every adjustment is reported back so
the user can see what was changed rather than having it done silently.
"""

from __future__ import annotations

import io
from typing import Dict, List, Tuple

import pandas as pd

__all__ = [
    "COLUMN_ALIASES",
    "normalise_column_name",
    "coerce_numeric",
    "normalise_porosity",
    "load_csv",
    "prepare",
]


#: Alternative spellings mapped to the canonical column names the charts use.
#: Real core-analysis exports rarely agree on naming, so a small alias table
#: saves the user from having to rename columns before uploading.
COLUMN_ALIASES: Dict[str, str] = {
    "phi": "Porosity",
    "por": "Porosity",
    "poro": "Porosity",
    "porosity": "Porosity",
    "porosity_frac": "Porosity",
    "porosity_pct": "Porosity",
    "porosity_percent": "Porosity",
    "effective_porosity": "Porosity",
    "k": "Permeability",
    "perm": "Permeability",
    "permeability": "Permeability",
    "permeability_md": "Permeability",
    "kair": "Permeability",
    "k_air": "Permeability",
    "sw": "Water_Saturation",
    "water_saturation": "Water_Saturation",
    "depth": "Depth_m",
    "depth_m": "Depth_m",
    "md": "Depth_m",
    "sample": "Sample_ID",
    "sample_id": "Sample_ID",
    "well": "Well",
    "wellname": "Well",
    "well_name": "Well",
    "facies": "Facies",
    "lithology": "Facies",
    "rock_type": "Facies",
    "grain_density": "Grain_Density",
    "rhog": "Grain_Density",
}


def normalise_column_name(name: str) -> str:
    """Map a raw column header onto a canonical name where one is known.

    Matching is case-insensitive and ignores spaces, hyphens, dots, percent
    signs and bracketed units, so ``"Porosity (%)"``, ``"POROSITY_PCT"`` and
    ``"porosity"`` all resolve to ``"Porosity"``.  Unrecognised headers are
    kept — with whitespace trimmed and internal spaces turned into
    underscores — rather than discarded, because an unfamiliar column may still
    be the one the user wants to plot.

    Parameters
    ----------
    name : str
        The raw column header from the file.

    Returns
    -------
    str
        Canonical column name.

    Examples
    --------
    >>> normalise_column_name("PHI")
    'Porosity'
    >>> normalise_column_name("Permeability (mD)")
    'Permeability'
    >>> normalise_column_name("Some Other Field")
    'Some_Other_Field'
    """
    text = str(name).strip()

    # Drop a trailing bracketed unit, e.g. "Porosity (%)" or "Depth [m]".
    for opener, closer in (("(", ")"), ("[", "]")):
        if opener in text and text.rstrip().endswith(closer):
            text = text[: text.index(opener)].strip()

    key = (
        text.lower()
        .replace(" ", "_")
        .replace("-", "_")
        .replace(".", "")
        .replace("%", "")
        .strip("_")
    )
    compact = key.replace("_", "")

    for alias, canonical in COLUMN_ALIASES.items():
        if key == alias or compact == alias.replace("_", ""):
            return canonical

    return text.replace(" ", "_")


def coerce_numeric(frame: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Convert text columns to numbers wherever that is unambiguous.

    A column is converted only if at least 80 % of its non-empty values parse
    as numbers once thousands separators and percent signs are stripped.  That
    threshold keeps genuinely categorical columns (facies, well names) as text
    while rescuing numeric columns that arrived as strings.

    Parameters
    ----------
    frame : pandas.DataFrame
        The raw loaded data.

    Returns
    -------
    tuple of (pandas.DataFrame, list of str)
        The frame with numeric columns converted, and the names of the columns
        that were converted, so the user can be told what changed.

    Examples
    --------
    >>> import pandas as pd
    >>> raw = pd.DataFrame({"k": ["1,200", "350"], "facies": ["A", "B"]})
    >>> cleaned, changed = coerce_numeric(raw)
    >>> changed
    ['k']
    >>> cleaned["k"].tolist()
    [1200, 350]
    """
    frame = frame.copy()
    converted: List[str] = []

    for column in frame.columns:
        if pd.api.types.is_numeric_dtype(frame[column]):
            continue

        cleaned = (
            frame[column]
            .astype(str)
            .str.replace(",", "", regex=False)
            .str.replace("%", "", regex=False)
            .str.strip()
            .replace({"": None, "nan": None, "NaN": None, "NA": None,
                      "N/A": None, "-": None, "--": None, "None": None})
        )
        numeric = pd.to_numeric(cleaned, errors="coerce")
        non_empty = int(cleaned.notna().sum())

        if non_empty > 0 and numeric.notna().sum() / non_empty >= 0.8:
            frame[column] = numeric
            converted.append(str(column))

    return frame, converted


def normalise_porosity(frame: pd.DataFrame) -> Tuple[pd.DataFrame, str]:
    """Put porosity on a percentage basis regardless of how it was supplied.

    Core-analysis files express porosity either as a fraction (0–1) or as a
    percentage (0–100).  Mixing the two silently is a classic source of
    hundred-fold errors, so if the maximum value is at or below 1.0 the column
    is assumed to be a fraction, multiplied by 100, and the user is told what
    happened.

    Parameters
    ----------
    frame : pandas.DataFrame
        Data that may contain a ``Porosity`` column.  If it does not, or the
        column is not numeric, the frame is returned untouched.

    Returns
    -------
    tuple of (pandas.DataFrame, str)
        The adjusted frame and a note describing any conversion — an empty
        string when nothing was changed.

    Examples
    --------
    >>> import pandas as pd
    >>> adjusted, note = normalise_porosity(pd.DataFrame({"Porosity": [0.12, 0.25]}))
    >>> adjusted["Porosity"].tolist()
    [12.0, 25.0]
    >>> adjusted, note = normalise_porosity(pd.DataFrame({"Porosity": [12.0, 25.0]}))
    >>> note
    ''
    """
    if "Porosity" not in frame.columns:
        return frame, ""
    if not pd.api.types.is_numeric_dtype(frame["Porosity"]):
        return frame, ""

    values = frame["Porosity"].dropna()
    if values.empty:
        return frame, ""

    if float(values.max()) <= 1.0:
        frame = frame.copy()
        frame["Porosity"] = frame["Porosity"] * 100.0
        return frame, (
            f"Porosity looked like a fraction (maximum {values.max():.3f}), "
            "so it was multiplied by 100 to give percent."
        )
    return frame, ""


def load_csv(file_bytes: bytes, filename: str = "upload.csv") -> pd.DataFrame:
    """Read delimited text from raw bytes into a DataFrame.

    The delimiter is sniffed by pandas' Python engine, so comma, semicolon and
    whitespace-delimited files all work; a ``.tsv`` or ``.tab`` extension
    forces a tab delimiter.  A UTF-8 decode failure falls back to Latin-1
    rather than aborting, because exports from older logging software are
    frequently in a legacy codepage.

    Parameters
    ----------
    file_bytes : bytes
        Raw contents of the uploaded file.
    filename : str, optional
        Name of the file, used only to pick a fallback delimiter.

    Returns
    -------
    pandas.DataFrame
        The parsed data.

    Raises
    ------
    ValueError
        If the file is empty, cannot be parsed as delimited text, or parses to
        zero rows or zero columns.  The message is written to be shown directly
        to the user.
    """
    if not file_bytes:
        raise ValueError("The uploaded file is empty.")

    separator = "\t" if str(filename).lower().endswith((".tsv", ".tab")) else None

    try:
        frame = pd.read_csv(
            io.BytesIO(file_bytes),
            sep=separator,
            engine="python",
            skipinitialspace=True,
        )
    except UnicodeDecodeError:
        try:
            frame = pd.read_csv(
                io.BytesIO(file_bytes),
                sep=separator,
                engine="python",
                encoding="latin-1",
                skipinitialspace=True,
            )
        except (pd.errors.ParserError, pd.errors.EmptyDataError) as error:
            raise ValueError(f"The file could not be parsed: {error}") from None
    except pd.errors.EmptyDataError:
        raise ValueError("The file contains no readable data.") from None
    except pd.errors.ParserError as error:
        raise ValueError(f"The file could not be parsed as CSV: {error}") from None

    if frame.empty:
        raise ValueError("The file parsed successfully but contains no rows.")
    if frame.shape[1] == 0:
        raise ValueError("No columns were found — check the delimiter.")
    return frame


def prepare(frame: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Run the full cleaning pipeline and report every adjustment made.

    The steps, in order:

    1. Canonicalise column names via :func:`normalise_column_name`.
    2. Drop entirely blank rows and exact duplicates.
    3. Coerce text columns to numeric via :func:`coerce_numeric`.
    4. Put porosity on a percentage basis via :func:`normalise_porosity`.

    Parameters
    ----------
    frame : pandas.DataFrame
        Raw loaded data.

    Returns
    -------
    tuple of (pandas.DataFrame, list of str)
        The cleaned frame and human-readable notes about every adjustment.

    Raises
    ------
    ValueError
        If the input is not a DataFrame or has no columns.
    """
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("Expected a pandas DataFrame.")
    if frame.shape[1] == 0:
        raise ValueError("The data has no columns.")

    notes: List[str] = []

    original_columns = list(frame.columns)
    frame = frame.rename(
        columns={c: normalise_column_name(c) for c in frame.columns}
    )
    renamed = [
        f"`{old}` → `{new}`"
        for old, new in zip(original_columns, frame.columns)
        if str(old) != str(new)
    ]
    if renamed:
        notes.append("Standardised column names: " + ", ".join(renamed) + ".")

    before = len(frame)
    frame = frame.dropna(how="all").drop_duplicates()
    if len(frame) < before:
        notes.append(f"Removed {before - len(frame)} blank or duplicated row(s).")

    frame, converted = coerce_numeric(frame)
    if converted:
        notes.append(
            "Converted from text to numeric: "
            + ", ".join(f"`{c}`" for c in converted)
            + "."
        )

    frame, porosity_note = normalise_porosity(frame)
    if porosity_note:
        notes.append(porosity_note)

    return frame.reset_index(drop=True), notes
