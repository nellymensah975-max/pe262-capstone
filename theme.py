"""
theme.py
========

Shared visual styling for the Streamlit interface.

Streamlit's defaults are functional but flat: metrics float unanchored on the
page, section headings carry no hierarchy, and a dense engineering readout ends
up as an undifferentiated grid of numbers.  This module injects one stylesheet
that gives the whole suite a consistent look, so a reader can tell at a glance
which numbers are results, which are inputs, and which are commentary.

Design decisions, and why
-------------------------
* **Metrics are cards.** Each result sits in a bordered panel with a coloured
  left edge. Grouping the readout visually is what turns twelve numbers into
  three readable rows.
* **One accent colour** (a deep blue) for structure, with amber and red
  reserved exclusively for warnings and errors. Colour is used to mean
  something, not to decorate.
* **Restrained density.** Tighter line height and smaller label type let a full
  operating point fit above the fold without scrolling.
* **Light and dark both handled.** Colours are declared as CSS custom
  properties and overridden under ``prefers-color-scheme: dark``, so the app
  stays legible whichever theme the viewer's browser requests.

Every page calls :func:`inject` once, immediately after ``set_page_config``.
"""

from __future__ import annotations

import streamlit as st

__all__ = ["inject", "page_header", "section", "footer"]


_CSS = """
<style>
:root {
    --accent:        #1d4ed8;
    --accent-soft:   #dbeafe;
    --accent-dark:   #1e3a8a;
    --ink:           #0f172a;
    --ink-soft:      #475569;
    --ink-faint:     #94a3b8;
    --surface:       #ffffff;
    --surface-alt:   #f8fafc;
    --line:          #e2e8f0;
    --radius:        10px;
}

@media (prefers-color-scheme: dark) {
    :root {
        --accent:      #60a5fa;
        --accent-soft: #1e3a5f;
        --accent-dark: #93c5fd;
        --ink:         #f1f5f9;
        --ink-soft:    #cbd5e1;
        --ink-faint:   #64748b;
        --surface:     #0f172a;
        --surface-alt: #1e293b;
        --line:        #334155;
    }
}

/* ---- page rhythm ---------------------------------------------------- */

.block-container {
    padding-top: 2.4rem;
    padding-bottom: 3rem;
    max-width: 1320px;
}

/* ---- page header ---------------------------------------------------- */

.pe-header {
    border-left: 4px solid var(--accent);
    padding: 0.15rem 0 0.15rem 1rem;
    margin-bottom: 0.35rem;
}
.pe-header .pe-eyebrow {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.13em;
    text-transform: uppercase;
    color: var(--accent);
    margin-bottom: 0.2rem;
}
.pe-header h1 {
    font-size: 1.95rem !important;
    font-weight: 700 !important;
    line-height: 1.18 !important;
    color: var(--ink) !important;
    margin: 0 !important;
    padding: 0 !important;
}
.pe-header .pe-lede {
    font-size: 0.94rem;
    line-height: 1.55;
    color: var(--ink-soft);
    margin-top: 0.5rem;
    max-width: 62rem;
}

/* ---- section headings ------------------------------------------------ */

.pe-section {
    display: flex;
    align-items: baseline;
    gap: 0.6rem;
    margin: 1.6rem 0 0.9rem 0;
    padding-bottom: 0.45rem;
    border-bottom: 1px solid var(--line);
}
.pe-section .pe-num {
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    color: var(--surface);
    background: var(--accent);
    border-radius: 4px;
    padding: 0.16rem 0.42rem;
    line-height: 1;
}
.pe-section .pe-title {
    font-size: 1.06rem;
    font-weight: 650;
    color: var(--ink);
}
.pe-section .pe-note {
    font-size: 0.8rem;
    color: var(--ink-faint);
    margin-left: auto;
}

/* ---- metric cards ---------------------------------------------------- */

div[data-testid="stMetric"] {
    background: var(--surface-alt);
    border: 1px solid var(--line);
    border-left: 3px solid var(--accent);
    border-radius: var(--radius);
    padding: 0.75rem 0.9rem 0.7rem 0.9rem;
    transition: border-color 120ms ease, transform 120ms ease;
}
div[data-testid="stMetric"]:hover {
    border-left-color: var(--accent-dark);
    transform: translateY(-1px);
}
div[data-testid="stMetricLabel"] p {
    font-size: 0.76rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.02em;
    color: var(--ink-soft) !important;
    text-transform: none;
}
div[data-testid="stMetricValue"] {
    font-size: 1.5rem !important;
    font-weight: 680 !important;
    line-height: 1.2 !important;
    color: var(--ink) !important;
    font-variant-numeric: tabular-nums;
}
div[data-testid="stMetricDelta"] {
    font-size: 0.74rem !important;
}

/* ---- sidebar --------------------------------------------------------- */

section[data-testid="stSidebar"] {
    border-right: 1px solid var(--line);
}
section[data-testid="stSidebar"] .block-container {
    padding-top: 1.6rem;
}
section[data-testid="stSidebar"] h3 {
    font-size: 0.78rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--accent) !important;
    margin-top: 1.15rem !important;
    margin-bottom: 0.5rem !important;
    padding-bottom: 0.3rem;
    border-bottom: 1px solid var(--line);
}
section[data-testid="stSidebar"] label p {
    font-size: 0.82rem !important;
    font-weight: 550 !important;
    color: var(--ink-soft) !important;
}

/* ---- callouts -------------------------------------------------------- */

div[data-testid="stAlert"] {
    border-radius: var(--radius);
    border-width: 0 0 0 3px;
    font-size: 0.88rem;
}

/* ---- charts and tables ----------------------------------------------- */

div[data-testid="stPlotlyChart"] {
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 0.5rem;
    background: var(--surface);
}
div[data-testid="stDataFrame"] {
    border-radius: var(--radius);
    overflow: hidden;
    border: 1px solid var(--line);
}

/* ---- buttons --------------------------------------------------------- */

div[data-testid="stDownloadButton"] button {
    border-radius: 7px;
    font-weight: 600;
    font-size: 0.86rem;
    border: 1px solid var(--accent);
    color: var(--accent);
    transition: background 120ms ease, color 120ms ease;
}
div[data-testid="stDownloadButton"] button:hover {
    background: var(--accent);
    color: #ffffff;
    border-color: var(--accent);
}

/* ---- tabs ------------------------------------------------------------ */

button[data-baseweb="tab"] {
    font-weight: 600 !important;
    font-size: 0.94rem !important;
}

/* ---- expanders ------------------------------------------------------- */

details[data-testid="stExpander"] {
    border: 1px solid var(--line);
    border-radius: var(--radius);
    background: var(--surface-alt);
}

/* ---- module cards on the landing page -------------------------------- */

.pe-card {
    background: var(--surface-alt);
    border: 1px solid var(--line);
    border-top: 3px solid var(--accent);
    border-radius: var(--radius);
    padding: 1.1rem 1.15rem;
    height: 100%;
}
.pe-card .pe-badge {
    display: inline-block;
    font-size: 0.66rem;
    font-weight: 700;
    letter-spacing: 0.11em;
    text-transform: uppercase;
    color: var(--accent);
    background: var(--accent-soft);
    border-radius: 4px;
    padding: 0.2rem 0.46rem;
    margin-bottom: 0.6rem;
}
.pe-card h4 {
    font-size: 1.02rem;
    font-weight: 660;
    color: var(--ink);
    margin: 0 0 0.5rem 0;
}
.pe-card p {
    font-size: 0.87rem;
    line-height: 1.55;
    color: var(--ink-soft);
    margin: 0 0 0.7rem 0;
}
.pe-card .pe-meta {
    font-size: 0.73rem;
    color: var(--ink-faint);
    font-family: ui-monospace, "SFMono-Regular", Menlo, monospace;
    border-top: 1px solid var(--line);
    padding-top: 0.55rem;
}

/* ---- footer ---------------------------------------------------------- */

.pe-footer {
    margin-top: 2.2rem;
    padding-top: 0.9rem;
    border-top: 1px solid var(--line);
    font-size: 0.78rem;
    color: var(--ink-faint);
    line-height: 1.6;
}

/* ---- hide Streamlit chrome we do not need ---------------------------- */

#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
</style>
"""


def inject() -> None:
    """Inject the shared stylesheet into the current page.

    Call once per page, immediately after ``st.set_page_config``.  Streamlit
    re-runs the whole script on every interaction, so this runs on each rerun;
    that is harmless, as the browser simply replaces an identical style block.

    Returns
    -------
    None
    """
    st.markdown(_CSS, unsafe_allow_html=True)


def page_header(title: str, lede: str = "", eyebrow: str = "") -> None:
    """Render a page title block with an optional eyebrow label and lede.

    Parameters
    ----------
    title : str
        The page title.
    lede : str, optional
        A short paragraph beneath the title explaining what the page solves.
    eyebrow : str, optional
        A small uppercase label above the title, e.g. ``"Module A"``.

    Returns
    -------
    None
    """
    parts = ['<div class="pe-header">']
    if eyebrow:
        parts.append(f'<div class="pe-eyebrow">{eyebrow}</div>')
    parts.append(f"<h1>{title}</h1>")
    if lede:
        parts.append(f'<div class="pe-lede">{lede}</div>')
    parts.append("</div>")
    st.markdown("".join(parts), unsafe_allow_html=True)


def section(title: str, number: str = "", note: str = "") -> None:
    """Render a section heading with an optional numbered badge and right note.

    Parameters
    ----------
    title : str
        The section heading text.
    number : str, optional
        Short badge text shown to the left, e.g. ``"1"`` or ``"A"``.
    note : str, optional
        Small right-aligned note, e.g. a units reminder or row count.

    Returns
    -------
    None
    """
    badge = f'<span class="pe-num">{number}</span>' if number else ""
    right = f'<span class="pe-note">{note}</span>' if note else ""
    st.markdown(
        f'<div class="pe-section">{badge}'
        f'<span class="pe-title">{title}</span>{right}</div>',
        unsafe_allow_html=True,
    )


def footer(text: str) -> None:
    """Render a small muted footer note.

    Parameters
    ----------
    text : str
        The footer text. May contain inline HTML.

    Returns
    -------
    None
    """
    st.markdown(f'<div class="pe-footer">{text}</div>', unsafe_allow_html=True)
