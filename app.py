"""
app.py
======

Home page of the *Fluid Flow & Heat Transfer Engineering Suite*, the PE 262
capstone application.

Streamlit builds a multi-page app automatically from a ``pages/`` directory
sitting next to this file.  This module is therefore the landing page: it
explains what the suite does, states the governing equations and assumptions
up front, and points the user at the four module pages.

Run locally with::

    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

import theme
from engineering import FLUID_LIBRARY, MATERIAL_LIBRARY, ROUGHNESS_LIBRARY

st.set_page_config(
    page_title="Fluid Flow & Heat Transfer Suite",
    page_icon="🛢️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def render_hero() -> None:
    """Draw the page title, subtitle and a one-line statement of purpose.

    Returns
    -------
    None
    """
    theme.page_header(
        "Fluid Flow &amp; Heat Transfer Engineering Suite",
        lede=(
            "A working toolkit for pipeline hydraulics, thermal analysis and "
            "reservoir-data screening. Every number this app produces comes "
            "from an equation you can see on the page, with its assumptions "
            "and limits of validity stated alongside it. Nothing is a black box."
        ),
        eyebrow="PE 262 &middot; Capstone Project",
    )


def render_module_cards() -> None:
    """Draw the three-across summary cards for the calculation modules.

    Returns
    -------
    None
    """
    theme.section("What's inside", number="01", note="three calculation modules")
    left, middle, right = st.columns(3, gap="medium")

    cards = [
        (
            left,
            "Module A",
            "Pipe Flow Analyser",
            "Velocity, Reynolds number, Darcy friction factor and pressure drop "
            "for a pipe segment. Sweeps flow rate to draw the system curve, and "
            "exports every point to CSV.",
            "Darcy&ndash;Weisbach &middot; Colebrook&ndash;White &middot; Swamee&ndash;Jain",
        ),
        (
            middle,
            "Module B",
            "Heat Transfer Calculator",
            "Steady conduction through a flat wall, plus transient cooling of a "
            "body by convection with a live cooling curve and a Biot number "
            "validity check.",
            "Fourier&rsquo;s law &middot; Newton&rsquo;s law of cooling",
        ),
        (
            right,
            "Module C",
            "Rock &amp; Fluid Data Dashboard",
            "Upload a core-analysis CSV, screen it with live filters, view "
            "summary statistics, a porosity histogram and a porosity&ndash;"
            "permeability crossplot, then download the subset.",
            "pandas &middot; Plotly &middot; CSV round-trip",
        ),
    ]

    for column, badge, title, body, meta in cards:
        with column:
            st.markdown(
                f'<div class="pe-card">'
                f'<span class="pe-badge">{badge}</span>'
                f"<h4>{title}</h4><p>{body}</p>"
                f'<div class="pe-meta">{meta}</div></div>',
                unsafe_allow_html=True,
            )


def render_equations() -> None:
    """Display the governing equations used throughout the suite.

    Returns
    -------
    None
    """
    theme.section("Governing equations", number="02")

    hydraulics, thermal = st.columns(2)

    with hydraulics:
        st.markdown("**Pipe hydraulics**")
        st.latex(r"Re = \frac{\rho V D}{\mu}")
        st.latex(
            r"\frac{1}{\sqrt{f}} = -2\log_{10}"
            r"\!\left(\frac{\varepsilon/D}{3.7} + \frac{2.51}{Re\sqrt{f}}\right)"
        )
        st.latex(
            r"\Delta P = \left(f\frac{L}{D} + \sum K\right)"
            r"\frac{\rho V^{2}}{2} + \rho g \Delta z"
        )
        st.caption(
            "Laminar flow (Re < 2300) uses the exact result f = 64/Re instead "
            "of the turbulent correlation."
        )

    with thermal:
        st.markdown("**Heat transfer**")
        st.latex(r"\dot{Q} = \frac{kA\,(T_1 - T_2)}{L}")
        st.latex(
            r"T(t) = T_\infty + (T_0 - T_\infty)\,e^{-t/\tau}, \qquad "
            r"\tau = \frac{\rho V c_p}{h A_s}"
        )
        st.latex(r"Bi = \frac{h L_c}{k}, \qquad L_c = \frac{V}{A_s}")
        st.caption(
            "The lumped-capacitance cooling model is valid when Bi ≤ 0.1; "
            "the app checks this for you and warns when it is violated."
        )


def render_assumptions() -> None:
    """Display the modelling assumptions, in an expander.

    Being explicit about assumptions is the difference between a calculator and
    an engineering tool, so they are stated on the landing page rather than
    buried in a report.

    Returns
    -------
    None
    """
    with st.expander("Assumptions and limits of validity", expanded=False):
        st.markdown(
            """
**Pipe flow**

- Steady, fully developed, single-phase, incompressible flow in a circular pipe.
- Constant fluid properties — no heating, no pressure-dependent density.
- Entrance effects neglected; correct for `L/D` greater than roughly 50.
- The transitional band `2300 < Re < 4000` is correlated with the turbulent
  expression. Real behaviour there is not reliably predictable and the app
  flags it.
- Minor losses are lumped into a single `ΣK`, applied at the mean velocity.

**Conduction**

- One-dimensional, steady state, single homogeneous layer.
- Constant thermal conductivity; no internal heat generation.
- Surface temperatures are prescribed — contact and film resistances are not
  included.

**Transient cooling**

- Lumped capacitance: the body is at one uniform temperature at any instant.
- Constant `h`, constant properties, constant ambient temperature.
- Convection only. Radiation is not included, so predictions for hot bodies in
  still air will cool faster in reality than the model suggests.
            """
        )


def render_reference_data() -> None:
    """Display the built-in property libraries, in an expander.

    Returns
    -------
    None
    """
    with st.expander("Built-in reference data", expanded=False):
        st.markdown("**Fluids** (≈ 1 atm, temperature as labelled)")
        st.dataframe(
            {
                "Fluid": list(FLUID_LIBRARY.keys()),
                "ρ (kg/m³)": [v["density"] for v in FLUID_LIBRARY.values()],
                "μ (cP)": [
                    round(v["viscosity"] * 1000, 4) for v in FLUID_LIBRARY.values()
                ],
                "cₚ (J/kg·K)": [
                    v["specific_heat"] for v in FLUID_LIBRARY.values()
                ],
                "k (W/m·K)": [
                    v["thermal_conductivity"] for v in FLUID_LIBRARY.values()
                ],
            },
            hide_index=True,
            width="stretch",
        )

        st.markdown("**Pipe wall roughness**")
        st.dataframe(
            {
                "Material": [k for k in ROUGHNESS_LIBRARY if k != "Custom"],
                "ε (mm)": [
                    round(v * 1000, 4)
                    for k, v in ROUGHNESS_LIBRARY.items()
                    if k != "Custom"
                ],
            },
            hide_index=True,
            width="stretch",
        )

        st.markdown("**Solid materials**")
        st.dataframe(
            {
                "Material": [k for k in MATERIAL_LIBRARY if k != "Custom"],
                "k (W/m·K)": [
                    v["k"] for k, v in MATERIAL_LIBRARY.items() if k != "Custom"
                ],
                "ρ (kg/m³)": [
                    v["rho"] for k, v in MATERIAL_LIBRARY.items() if k != "Custom"
                ],
                "cₚ (J/kg·K)": [
                    v["cp"] for k, v in MATERIAL_LIBRARY.items() if k != "Custom"
                ],
            },
            hide_index=True,
            width="stretch",
        )

        st.caption(
            "Sources: Çengel & Cimbala, *Fluid Mechanics: Fundamentals and "
            "Applications*, property tables Appendix A; Moody (1944) roughness "
            "values; Incropera & DeWitt, *Fundamentals of Heat and Mass "
            "Transfer*, Appendix A."
        )


def render_sidebar() -> None:
    """Draw the shared sidebar content for the landing page.

    Returns
    -------
    None
    """
    with st.sidebar:
        st.markdown("### Navigation")
        st.markdown(
            "Use the page list above to open a module. Each page keeps its own "
            "inputs in the sidebar."
        )
        st.divider()
        st.markdown("### About")
        st.markdown(
            "**Course:** PE 262 — Computing & Software Engineering  \n"
            "**Deliverable:** Capstone project (20 marks)"
        )
        st.caption(
            "All physics lives in `engineering.py` so it can be unit-tested "
            "independently of the interface."
        )


def main() -> None:
    """Compose and render the landing page.

    Returns
    -------
    None
    """
    theme.inject()
    render_sidebar()
    render_hero()
    render_module_cards()
    render_equations()
    theme.section("Detail", number="03")
    render_assumptions()
    render_reference_data()

    theme.footer(
        "Built with Streamlit. All calculations are verified against "
        "hand-worked examples, analytical limits and independent numerical "
        "solutions &mdash; 130 automated tests in "
        "<code>test_engineering.py</code> and <code>test_app.py</code>.<br>"
        "AI assistance is disclosed in <code>AI_USAGE.md</code>."
    )


# Streamlit executes this script top to bottom on every interaction, with
# ``__name__`` set to "__main__", so a plain call renders the page.
main()
