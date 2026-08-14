"""
Module C — Rock & Fluid Data Dashboard
======================================

Streamlit page implementing the data-analysis module of the capstone suite.

The user uploads a CSV of core-analysis or fluid data (or loads the bundled
sample set), sees summary statistics, screens the data with live filters, and
views two charts: a porosity histogram and a porosity–permeability crossplot.
The filtered subset can be downloaded as a valid CSV.

The page is written to cope with *real* files rather than idealised ones, but
that logic lives in :mod:`dataio` so it can be unit-tested without a running
Streamlit server.  This file handles only input, layout and presentation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import theme
from dataio import load_csv, prepare

st.set_page_config(
    page_title="Rock & Fluid Data Dashboard", page_icon="📊", layout="wide"
)

SAMPLE_PATH = "data/sample_core_data.csv"


@st.cache_data(show_spinner=False)
def cached_load(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """Parse an uploaded file, caching on its contents.

    Wrapping :func:`dataio.load_csv` in Streamlit's cache means moving a slider
    does not re-parse the file on every re-run.

    Parameters
    ----------
    file_bytes : bytes
        Raw contents of the uploaded file.
    filename : str
        Name of the file, used to pick a fallback delimiter.

    Returns
    -------
    pandas.DataFrame
        The parsed data.

    Raises
    ------
    ValueError
        Propagated from :func:`dataio.load_csv` when the file is unreadable.
    """
    return load_csv(file_bytes, filename)


# ---------------------------------------------------------------------------
# Filtering
# ---------------------------------------------------------------------------


def build_filters(frame: pd.DataFrame) -> pd.DataFrame:
    """Render sidebar filter controls and return the filtered subset.

    Numeric columns get a range slider, low-cardinality text columns get a
    multi-select.  The user chooses which columns to filter on, so the sidebar
    does not fill with twenty sliders for a wide file.

    Parameters
    ----------
    frame : pandas.DataFrame
        The cleaned data.

    Returns
    -------
    pandas.DataFrame
        Rows satisfying every active filter.
    """
    st.sidebar.subheader("Filters")

    numeric_columns = [
        c for c in frame.columns if pd.api.types.is_numeric_dtype(frame[c])
    ]
    categorical_columns = [
        c
        for c in frame.columns
        if c not in numeric_columns and frame[c].nunique(dropna=True) <= 40
    ]

    if not numeric_columns and not categorical_columns:
        st.sidebar.info("No filterable columns were found in this file.")
        return frame

    default_numeric = [c for c in ("Porosity", "Permeability") if c in numeric_columns]
    chosen_numeric = st.sidebar.multiselect(
        "Numeric columns to filter on",
        numeric_columns,
        default=default_numeric or numeric_columns[:1],
        help=(
            "Pick a column to reveal a range slider for it. For example, "
            "choose Porosity to screen for samples above a cut-off."
        ),
    )

    mask = pd.Series(True, index=frame.index)

    for column in chosen_numeric:
        series = frame[column].dropna()
        if series.empty:
            continue
        low, high = float(series.min()), float(series.max())
        if np.isclose(low, high):
            st.sidebar.caption(f"`{column}` is constant at {low:g} — not filtered.")
            continue
        step = (high - low) / 100.0
        selected_low, selected_high = st.sidebar.slider(
            f"{column} range",
            min_value=low,
            max_value=high,
            value=(low, high),
            step=step,
            key=f"filter_{column}",
        )
        mask &= frame[column].between(selected_low, selected_high) | frame[
            column
        ].isna()

    if categorical_columns:
        chosen_categorical = st.sidebar.multiselect(
            "Category columns to filter on",
            categorical_columns,
            default=[c for c in ("Facies", "Well") if c in categorical_columns],
            help="Pick a column to reveal a checklist of its values.",
        )
        for column in chosen_categorical:
            values = sorted(frame[column].dropna().unique().tolist())
            selected = st.sidebar.multiselect(
                f"{column}",
                values,
                default=values,
                key=f"cat_{column}",
            )
            if selected:
                mask &= frame[column].isin(selected)

    drop_incomplete = st.sidebar.checkbox(
        "Drop rows missing porosity or permeability",
        value=False,
        help=(
            "Useful before crossplotting — a sample with no permeability "
            "reading cannot appear on the crossplot anyway."
        ),
    )
    if drop_incomplete:
        for column in ("Porosity", "Permeability"):
            if column in frame.columns:
                mask &= frame[column].notna()

    return frame[mask]


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------


def render_overview(raw: pd.DataFrame, filtered: pd.DataFrame,
                    notes: list[str]) -> None:
    """Display row counts, cleaning notes and the data preview.

    Parameters
    ----------
    raw : pandas.DataFrame
        The full cleaned dataset before filtering.
    filtered : pandas.DataFrame
        The subset surviving the filters.
    notes : list of str
        Messages describing what the cleaning step changed.

    Returns
    -------
    None
    """
    columns = st.columns(4)
    columns[0].metric("Rows loaded", f"{len(raw):,}")
    columns[1].metric(
        "Rows after filtering",
        f"{len(filtered):,}",
        delta=f"{len(filtered) - len(raw):+,}" if len(filtered) != len(raw) else None,
    )
    columns[2].metric("Columns", f"{raw.shape[1]:,}")
    retained = (len(filtered) / len(raw) * 100) if len(raw) else 0.0
    columns[3].metric("Retained", f"{retained:.1f} %")

    if notes:
        with st.expander("What was cleaned on load", expanded=False):
            for note in notes:
                st.markdown(f"- {note}")

    missing = raw.isna().sum()
    missing = missing[missing > 0]
    if not missing.empty:
        st.caption(
            "Missing values: "
            + ", ".join(f"`{c}` ({n})" for c, n in missing.items())
        )

    theme.section("Filtered data", number="C1",
                  note=f"{len(filtered):,} of {len(raw):,} rows")
    if filtered.empty:
        st.warning(
            "No rows satisfy the current filters. Widen a range in the sidebar."
        )
    else:
        st.dataframe(filtered, width="stretch", height=340)


def render_statistics(filtered: pd.DataFrame) -> None:
    """Display summary statistics for the filtered numeric columns.

    Parameters
    ----------
    filtered : pandas.DataFrame
        The filtered dataset.

    Returns
    -------
    None
    """
    theme.section("Summary statistics", number="C2")
    numeric = filtered.select_dtypes(include="number")
    if numeric.empty:
        st.info("No numeric columns to summarise.")
        return

    summary = numeric.describe().T
    summary["missing"] = filtered[numeric.columns].isna().sum()
    summary = summary.rename(
        columns={
            "count": "Count",
            "mean": "Mean",
            "std": "Std dev",
            "min": "Minimum",
            "25%": "P25",
            "50%": "Median",
            "75%": "P75",
            "max": "Maximum",
            "missing": "Missing",
        }
    )
    # Rounded rather than styled: pandas' .style accessor needs jinja2, which
    # is not a declared dependency and would fail on a clean deployment.
    st.dataframe(summary.round(4), width="stretch")

    if "Permeability" in numeric.columns:
        permeability = numeric["Permeability"].dropna()
        positive = permeability[permeability > 0]
        if len(positive) > 1:
            geometric_mean = float(np.exp(np.log(positive).mean()))
            arithmetic_mean = float(permeability.mean())
            left, right = st.columns(2)
            left.metric("Arithmetic mean permeability", f"{arithmetic_mean:,.2f} mD")
            right.metric("Geometric mean permeability", f"{geometric_mean:,.2f} mD")
            st.caption(
                "Permeability is log-normally distributed, so the geometric "
                "mean is the representative value for a heterogeneous "
                "interval. The arithmetic mean is pulled upward by a handful "
                "of high-permeability samples and will overstate deliverability."
            )


def render_charts(filtered: pd.DataFrame) -> None:
    """Draw the porosity histogram and the porosity–permeability crossplot.

    Parameters
    ----------
    filtered : pandas.DataFrame
        The filtered dataset.

    Returns
    -------
    None
    """
    theme.section("Charts", number="C3", note="histogram and crossplot")

    if filtered.empty:
        st.info("Nothing to plot — no rows survive the current filters.")
        return

    numeric_columns = [
        c for c in filtered.columns if pd.api.types.is_numeric_dtype(filtered[c])
    ]
    if not numeric_columns:
        st.info("No numeric columns available to plot.")
        return

    left, right = st.columns(2)

    # --- Chart 1: distribution histogram --------------------------------
    with left:
        default_index = (
            numeric_columns.index("Porosity")
            if "Porosity" in numeric_columns
            else 0
        )
        histogram_column = st.selectbox(
            "Histogram variable",
            numeric_columns,
            index=default_index,
            key="hist_col",
        )
        bins = st.slider("Number of bins", 5, 80, 25, key="hist_bins")

        series = filtered[histogram_column].dropna()
        if series.empty:
            st.info(f"`{histogram_column}` has no values in the filtered set.")
        else:
            figure = px.histogram(
                filtered,
                x=histogram_column,
                nbins=bins,
                color_discrete_sequence=["#2563eb"],
            )
            figure.add_vline(
                x=float(series.mean()),
                line_dash="dash",
                line_color="#dc2626",
                annotation_text=f"mean {series.mean():.2f}",
                annotation_position="top right",
            )
            figure.add_vline(
                x=float(series.median()),
                line_dash="dot",
                line_color="#16a34a",
                annotation_text=f"median {series.median():.2f}",
                annotation_position="top left",
            )
            unit = " (%)" if histogram_column == "Porosity" else ""
            figure.update_layout(
        template="simple_white",
        font=dict(family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif", size=12),
        title_font_size=15,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
                title=f"Distribution of {histogram_column}",
                xaxis_title=f"{histogram_column}{unit}",
                yaxis_title="Number of samples",
                height=460,
                bargap=0.05,
                margin=dict(l=60, r=30, t=70, b=60),
            )
            st.plotly_chart(figure, width="stretch")

    # --- Chart 2: crossplot ---------------------------------------------
    with right:
        x_default = (
            numeric_columns.index("Porosity")
            if "Porosity" in numeric_columns
            else 0
        )
        y_default = (
            numeric_columns.index("Permeability")
            if "Permeability" in numeric_columns
            else min(1, len(numeric_columns) - 1)
        )
        x_column = st.selectbox(
            "Crossplot X", numeric_columns, index=x_default, key="xp_x"
        )
        y_column = st.selectbox(
            "Crossplot Y", numeric_columns, index=y_default, key="xp_y"
        )

        colour_options = ["(none)"] + [
            c
            for c in filtered.columns
            if filtered[c].nunique(dropna=True) <= 12 and c not in (x_column, y_column)
        ]
        colour_choice = st.selectbox(
            "Colour by", colour_options, index=0, key="xp_colour"
        )

        log_y = st.checkbox(
            "Logarithmic Y axis",
            value=(y_column == "Permeability"),
            key="xp_logy",
            help=(
                "Permeability spans orders of magnitude and is log-normally "
                "distributed, so a log axis is the standard presentation. On "
                "log-linear axes the porosity–permeability trend becomes a "
                "straight line."
            ),
        )

        plot_data = filtered[[x_column, y_column]].dropna()
        if log_y:
            plot_data = plot_data[plot_data[y_column] > 0]

        if plot_data.empty:
            st.info("No paired values available for these two columns.")
        else:
            source = filtered.loc[plot_data.index]
            figure = px.scatter(
                source,
                x=x_column,
                y=y_column,
                color=None if colour_choice == "(none)" else colour_choice,
                log_y=log_y,
                opacity=0.8,
                color_discrete_sequence=px.colors.qualitative.Bold,
            )
            figure.update_traces(marker=dict(size=9, line=dict(width=0.5, color="white")))

            trend = fit_trend(plot_data[x_column], plot_data[y_column], log_y)
            if trend is not None:
                x_line, y_line, label = trend
                figure.add_trace(
                    go.Scatter(
                        x=x_line,
                        y=y_line,
                        mode="lines",
                        name=label,
                        line=dict(color="#111827", width=2, dash="dash"),
                        hoverinfo="skip",
                    )
                )

            figure.update_layout(
        template="simple_white",
        font=dict(family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif", size=12),
        title_font_size=15,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
                title=f"{y_column} versus {x_column}",
                xaxis_title=x_column + (" (%)" if x_column == "Porosity" else ""),
                yaxis_title=y_column + (" (mD)" if y_column == "Permeability" else ""),
                height=460,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
                margin=dict(l=60, r=30, t=70, b=60),
            )
            st.plotly_chart(figure, width="stretch")

            if (
                x_column == "Porosity"
                and y_column == "Permeability"
                and len(plot_data) > 2
            ):
                render_poroperm_note(plot_data, log_y)


def fit_trend(x: pd.Series, y: pd.Series, log_y: bool):
    """Fit a straight line (in log-Y space if requested) for the crossplot.

    Parameters
    ----------
    x, y : pandas.Series
        Paired, already-cleaned data.
    log_y : bool
        Fit ``log10(y)`` against ``x`` instead of ``y`` against ``x``.

    Returns
    -------
    tuple or None
        ``(x_values, y_values, label)`` for the fitted line, or ``None`` if
        there are too few points or the fit is degenerate.
    """
    if len(x) < 3 or x.nunique() < 2:
        return None
    try:
        target = np.log10(y) if log_y else y
        slope, intercept = np.polyfit(x, target, 1)
        x_line = np.linspace(float(x.min()), float(x.max()), 50)
        predicted = slope * x_line + intercept
        y_line = 10 ** predicted if log_y else predicted
        correlation = float(np.corrcoef(x, target)[0, 1])
        label = f"fit (R² = {correlation ** 2:.3f})"
        return x_line, y_line, label
    except (np.linalg.LinAlgError, ValueError, TypeError):
        return None


def render_poroperm_note(plot_data: pd.DataFrame, log_y: bool) -> None:
    """Comment on the strength of the porosity–permeability relationship.

    Parameters
    ----------
    plot_data : pandas.DataFrame
        Two columns, ``Porosity`` and ``Permeability``, already cleaned.
    log_y : bool
        Whether permeability is being viewed on a log axis.

    Returns
    -------
    None
    """
    porosity = plot_data["Porosity"]
    permeability = plot_data["Permeability"]
    linear_r = float(np.corrcoef(porosity, permeability)[0, 1])

    message = (
        f"Correlation of porosity with permeability: **R = {linear_r:.3f}** "
        f"(R² = {linear_r ** 2:.3f}) on linear axes."
    )
    positive = permeability > 0
    if positive.sum() > 2:
        log_r = float(
            np.corrcoef(porosity[positive], np.log10(permeability[positive]))[0, 1]
        )
        message += (
            f" Against **log₁₀(permeability)** it rises to **R = {log_r:.3f}** "
            f"(R² = {log_r ** 2:.3f})."
        )
        if abs(log_r) > abs(linear_r) + 0.02:
            message += (
                " That improvement is the point: porosity and permeability are "
                "related exponentially, not linearly, so the honest way to "
                "read this crossplot is on a log permeability axis."
            )
    st.caption(message)
    if not log_y:
        st.caption("Tick *Logarithmic Y axis* above to see the trend straighten out.")


def render_download(filtered: pd.DataFrame) -> None:
    """Render the download button for the filtered subset.

    Parameters
    ----------
    filtered : pandas.DataFrame
        The filtered dataset.

    Returns
    -------
    None
    """
    theme.section("Export", number="C4", note="CSV")
    if filtered.empty:
        st.info("Nothing to download — no rows survive the current filters.")
        return

    csv_bytes = filtered.to_csv(index=False).encode("utf-8")
    st.download_button(
        f"⬇️ Download the {len(filtered):,} filtered rows as CSV",
        data=csv_bytes,
        file_name="filtered_core_data.csv",
        mime="text/csv",
        width="stretch",
    )

    numeric = filtered.select_dtypes(include="number")
    if not numeric.empty:
        st.download_button(
            "⬇️ Download the summary statistics as CSV",
            data=numeric.describe().T.to_csv().encode("utf-8"),
            file_name="filtered_core_data_statistics.csv",
            mime="text/csv",
            width="stretch",
        )


def render_expected_format() -> None:
    """Explain what the page expects in an uploaded file.

    Returns
    -------
    None
    """
    with st.expander("What kind of CSV does this accept?"):
        st.markdown(
            """
Any delimited text file with a header row. The page works with whatever
columns it finds, but it recognises these names (in any capitalisation, with
spaces, hyphens or underscores) and treats them specially:

| Canonical name | Also accepted | Meaning |
| --- | --- | --- |
| `Porosity` | `phi`, `por`, `poro`, `porosity_pct` | Pore volume as a fraction of bulk volume. Supply it as a fraction or a percentage — if the maximum is at or below 1.0 the page converts to percent and tells you. |
| `Permeability` | `k`, `perm`, `k_air`, `permeability_md` | Absolute permeability in millidarcies. |
| `Water_Saturation` | `sw` | Fraction of pore space filled with water. |
| `Depth` | `depth_m`, `md` | Sample depth. |
| `Facies` | `lithology`, `rock_type` | Rock type label — used to colour the crossplot. |
| `Well` | `well_name` | Well identifier. |
| `Sample_ID` | `sample` | Plug or sample number. |

On load the page also drops fully blank and duplicated rows, and converts
text columns to numbers when at least 80 % of their values parse cleanly —
which rescues columns exported with stray units or thousands separators.
            """
        )


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------


def main() -> None:
    """Compose and render the Rock & Fluid Data Dashboard page.

    Returns
    -------
    None
    """
    theme.inject()
    theme.page_header(
        "Rock &amp; Fluid Data Dashboard",
        lede=(
            "Upload a core-analysis or fluid-property CSV, screen it with live "
            "filters, and read it through summary statistics, a distribution "
            "histogram and a porosity&ndash;permeability crossplot."
        ),
        eyebrow="Module C &middot; Data",
    )

    with st.sidebar:
        st.subheader("Data source")
        uploaded = st.file_uploader(
            "Upload a CSV",
            type=["csv", "txt", "tsv", "tab"],
            help="Anything delimited with a header row. Tabs are handled too.",
        )
        use_sample = st.checkbox(
            "Use the bundled sample dataset",
            value=uploaded is None,
            help=(
                "120 synthetic core plugs across three facies, with a "
                "realistic log-linear porosity–permeability trend and some "
                "deliberately missing values."
            ),
        )

    frame: pd.DataFrame | None = None
    source_label = ""

    if uploaded is not None and not use_sample:
        try:
            frame = cached_load(uploaded.getvalue(), uploaded.name)
            source_label = uploaded.name
        except ValueError as error:
            st.error(f"**Could not read that file.** {error}")
            st.stop()
            return
    elif use_sample:
        try:
            frame = pd.read_csv(SAMPLE_PATH)
            source_label = "bundled sample dataset"
        except FileNotFoundError:
            st.error(
                f"**Sample dataset not found** at `{SAMPLE_PATH}`. "
                "Upload a CSV instead."
            )
            st.stop()
            return
        except (pd.errors.ParserError, pd.errors.EmptyDataError) as error:
            st.error(f"**The sample dataset could not be parsed.** {error}")
            st.stop()
            return

    if frame is None:
        st.info(
            "Upload a CSV in the sidebar, or tick **Use the bundled sample "
            "dataset** to explore the dashboard straight away."
        )
        render_expected_format()
        return

    try:
        cleaned, notes = prepare(frame)
    except (ValueError, TypeError, KeyError) as error:
        st.error(f"**Could not prepare that data.** {error}")
        return

    st.success(f"Loaded **{len(cleaned):,} rows** from {source_label}.")

    filtered = build_filters(cleaned)

    render_overview(cleaned, filtered, notes)
    render_statistics(filtered)
    render_charts(filtered)
    render_download(filtered)
    render_expected_format()
    theme.footer(
        "Column names, numeric coercion and the porosity fraction-versus-percent "
        "check are handled in <code>dataio.py</code>, which is unit-tested "
        "independently of this page."
    )


main()
