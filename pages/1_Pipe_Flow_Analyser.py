"""
Module A — Pipe Flow Analyser
=============================

Streamlit page implementing the pipe-hydraulics module of the capstone suite.

The page collects a fluid, a pipe geometry and a flow rate from the sidebar,
then reports velocity, Reynolds number, Darcy friction factor and pressure
drop.  It also sweeps flow rate across a user-set range to draw the system
curve, and lets the whole sweep be downloaded as a CSV.

All physics is delegated to :mod:`engineering`; this file only handles input,
layout and presentation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from engineering import (
    FLUID_LIBRARY,
    ROUGHNESS_LIBRARY,
    EngineeringError,
    Fluid,
    Pipe,
    m3s_to_bpd,
)
import theme
from ui import apply_preset, seed_defaults

st.set_page_config(page_title="Pipe Flow Analyser", page_icon="🔧", layout="wide")


# ---------------------------------------------------------------------------
# Input collection
# ---------------------------------------------------------------------------


def collect_fluid() -> Fluid:
    """Render the fluid-selection controls and build a :class:`Fluid`.

    Choosing a named fluid auto-populates density and viscosity from
    :data:`engineering.FLUID_LIBRARY`.  The fields stay editable so the user can
    nudge a property, and selecting "User-defined" starts from a blank slate.

    Returns
    -------
    Fluid
        The fluid described by the current sidebar state.

    Raises
    ------
    EngineeringError
        If the entered properties are non-physical.  The caller is responsible
        for catching this and showing the message.
    """
    st.sidebar.subheader("1 · Fluid")

    options = list(FLUID_LIBRARY.keys()) + ["User-defined"]
    choice = st.sidebar.selectbox(
        "Working fluid",
        options,
        index=0,
        key="fluid_choice",
        help=(
            "Picking a listed fluid fills in its reference density and "
            "viscosity at roughly 1 atm. You can still edit either value."
        ),
    )

    if choice == "User-defined":
        default_density, default_viscosity = 1000.0, 1.0
        name = st.sidebar.text_input("Fluid name", value="Custom fluid")
    else:
        properties = FLUID_LIBRARY[choice]
        default_density = float(properties["density"])
        default_viscosity = float(properties["viscosity"]) * 1000.0  # to cP
        name = choice

    # Repopulate the property fields whenever the fluid selection changes,
    # while leaving any value the user typed by hand alone in between.
    seed_defaults(
        {"fluid_density": default_density, "fluid_viscosity": default_viscosity}
    )
    apply_preset(
        "fluid_choice",
        choice,
        {"fluid_density": default_density, "fluid_viscosity": default_viscosity},
    )

    density = st.sidebar.number_input(
        "Density ρ (kg/m³)",
        key="fluid_density",
        min_value=0.01,
        max_value=25000.0,
        step=1.0,
        format="%.3f",
        help=(
            "Mass per unit volume. Water is about 1000, air about 1.2, a "
            "medium crude about 850."
        ),
    )
    viscosity_cp = st.sidebar.number_input(
        "Dynamic viscosity μ (cP)",
        key="fluid_viscosity",
        min_value=0.0001,
        max_value=100000.0,
        step=0.01,
        format="%.4f",
        help=(
            "Resistance to shear. 1 cP = 0.001 Pa·s, which is water at 20 °C. "
            "Honey is around 10 000 cP."
        ),
    )

    return Fluid(
        name=name,
        density=float(density),
        viscosity=float(viscosity_cp) / 1000.0,
    )


def collect_pipe() -> Pipe:
    """Render the pipe-geometry controls and build a :class:`Pipe`.

    Returns
    -------
    Pipe
        The pipe described by the current sidebar state.

    Raises
    ------
    EngineeringError
        If the geometry is non-physical (for example roughness larger than the
        bore).  The caller catches and reports it.
    """
    st.sidebar.subheader("2 · Pipe geometry")

    diameter_mm = st.sidebar.number_input(
        "Internal diameter D (mm)",
        key="pipe_diameter",
        min_value=0.1,
        max_value=5000.0,
        value=100.0,
        step=1.0,
        help=(
            "The bore the fluid actually flows through — not the nominal or "
            "outside diameter. Pressure drop scales roughly as 1/D⁵, so this "
            "is by far the most sensitive input on the page."
        ),
    )
    length = st.sidebar.number_input(
        "Pipe length L (m)",
        key="pipe_length",
        min_value=0.01,
        max_value=1_000_000.0,
        value=100.0,
        step=10.0,
        help="Developed length of the straight run, along the pipe axis.",
    )

    material = st.sidebar.selectbox(
        "Wall material",
        list(ROUGHNESS_LIBRARY.keys()),
        index=1,
        key="pipe_material",
        help=(
            "Sets the absolute wall roughness ε. In fully rough turbulent flow "
            "this is what fixes the friction factor."
        ),
    )
    default_roughness_mm = ROUGHNESS_LIBRARY[material] * 1000.0
    seed_defaults({"pipe_roughness": float(default_roughness_mm)})
    apply_preset("pipe_material", material,
                 {"pipe_roughness": float(default_roughness_mm)})
    roughness_mm = st.sidebar.number_input(
        "Absolute roughness ε (mm)",
        key="pipe_roughness",
        min_value=0.0,
        max_value=100.0,
        step=0.001,
        format="%.4f",
        help=(
            "Average height of the wall protrusions. New commercial steel is "
            "about 0.045 mm; heavily corroded line pipe can exceed 1 mm."
        ),
    )

    with st.sidebar.expander("Optional: elevation and fittings"):
        elevation = st.number_input(
            "Elevation change Δz (m)",
            key="pipe_elevation",
            min_value=-10000.0,
            max_value=10000.0,
            value=0.0,
            step=1.0,
            help=(
                "Outlet height minus inlet height. Positive means uphill, "
                "which adds static head. Negative (downhill) can make the net "
                "pressure change a gain."
            ),
        )
        minor_k = st.number_input(
            "Total minor loss coefficient ΣK",
            key="pipe_minor_k",
            min_value=0.0,
            max_value=1000.0,
            value=0.0,
            step=0.5,
            help=(
                "Sum of the K values for every fitting: ~0.9 per 90° elbow, "
                "~0.2 for a fully open gate valve, ~10 for a globe valve, "
                "0.5 for a sharp-edged entrance."
            ),
        )

    return Pipe(
        diameter=float(diameter_mm) / 1000.0,
        length=float(length),
        roughness=float(roughness_mm) / 1000.0,
        elevation_change=float(elevation),
        minor_loss_k=float(minor_k),
        label="Analysed segment",
    )


def collect_operating_point() -> tuple[float, str]:
    """Render the flow-rate control and friction-factor method selector.

    Returns
    -------
    tuple of (float, str)
        ``(flow_rate_m3_s, method)`` where ``method`` is the friction-factor
        correlation key understood by :func:`engineering.friction_factor`.
    """
    st.sidebar.subheader("3 · Operating point")

    flow_lps = st.sidebar.number_input(
        "Volumetric flow rate Q (L/s)",
        key="flow_rate",
        min_value=0.0,
        max_value=1_000_000.0,
        value=20.0,
        step=1.0,
        help=(
            "Volume of fluid passing a cross-section per second. "
            "1 L/s = 0.001 m³/s ≈ 543 bbl/day."
        ),
    )
    method_label = st.sidebar.radio(
        "Friction factor correlation",
        ["Colebrook–White (iterative)", "Swamee–Jain (explicit)"],
        index=0,
        key="friction_method",
        help=(
            "Colebrook–White is the reference implicit equation and is solved "
            "here by fixed-point iteration. Swamee–Jain is an explicit fit that "
            "agrees to within about 1 % over its valid range."
        ),
    )
    method = "colebrook" if method_label.startswith("Colebrook") else "swamee-jain"
    return float(flow_lps) / 1000.0, method


def collect_sweep_range(current_flow_lps: float) -> tuple[float, float, int]:
    """Render the controls that define the flow-rate sweep for the plot.

    Parameters
    ----------
    current_flow_lps : float
        The operating-point flow rate in L/s, used to set sensible defaults so
        the operating point always falls inside the plotted range.

    Returns
    -------
    tuple of (float, float, int)
        ``(min_lps, max_lps, n_points)``.
    """
    st.sidebar.subheader("4 · Sweep range for the plot")

    upper_default = max(current_flow_lps * 2.0, 1.0)
    minimum, maximum = st.sidebar.slider(
        "Flow-rate range (L/s)",
        key="sweep_range",
        min_value=0.0,
        max_value=float(max(upper_default * 2.5, 10.0)),
        value=(0.0, float(upper_default)),
        step=max(upper_default / 100.0, 0.01),
        help="The horizontal extent of the pressure-drop curve.",
    )
    points = st.sidebar.slider(
        "Number of points",
        key="sweep_points",
        min_value=20,
        max_value=500,
        value=150,
        step=10,
        help="More points give a smoother curve at a small computation cost.",
    )
    return float(minimum), float(maximum), int(points)


# ---------------------------------------------------------------------------
# Presentation
# ---------------------------------------------------------------------------


def render_metrics(results: dict, fluid: Fluid, pipe: Pipe) -> None:
    """Display the headline results for the single operating point.

    Parameters
    ----------
    results : dict
        Output of :meth:`engineering.Pipe.analyse`.
    fluid : Fluid
        The fluid analysed, used for contextual captions.
    pipe : Pipe
        The pipe analysed, used for contextual captions.

    Returns
    -------
    None
    """
    theme.section("Results at the operating point", number="A1",
                  note=f"{fluid.name} &middot; {pipe.diameter * 1000:.0f} mm &times; {pipe.length:.0f} m")

    first_row = st.columns(4)
    first_row[0].metric(
        "Velocity",
        f"{results['velocity_m_s']:.3f} m/s",
        help="Bulk mean velocity V = Q/A.",
    )
    first_row[1].metric(
        "Reynolds number",
        f"{results['reynolds']:,.0f}",
        help="Re = ρVD/μ — the ratio of inertial to viscous forces.",
    )
    first_row[2].metric(
        "Flow regime",
        results["regime"],
        help="Laminar below 2300, transitional to 4000, turbulent above.",
    )
    first_row[3].metric(
        "Friction factor",
        f"{results['friction_factor']:.5f}",
        help="Darcy f. The Fanning factor is one quarter of this value.",
    )

    second_row = st.columns(4)
    second_row[0].metric(
        "Pressure drop",
        f"{results['pressure_drop_kPa']:,.2f} kPa",
        help="Total ΔP including minor losses and elevation.",
    )
    second_row[1].metric(
        "Head loss",
        f"{results['head_loss_m']:.3f} m",
        help="Irreversible friction loss expressed as a fluid column height.",
    )
    second_row[2].metric(
        "Wall shear stress",
        f"{results['wall_shear_Pa']:.3f} Pa",
        help="τ_w = fρV²/8 — drives erosion and sand production.",
    )
    second_row[3].metric(
        "Hydraulic power",
        f"{results['hydraulic_power_W'] / 1000:,.3f} kW",
        help="P = QΔP — the power delivered to the fluid, before pump losses.",
    )

    third_row = st.columns(4)
    third_row[0].metric("Mass flow", f"{results['mass_flow_kg_s']:.3f} kg/s")
    third_row[1].metric(
        "Flow rate", f"{m3s_to_bpd(results['flow_rate_m3_s']):,.0f} bbl/day"
    )
    third_row[2].metric("Relative roughness ε/D", f"{pipe.relative_roughness:.2e}")
    third_row[3].metric(
        "Kinematic viscosity ν", f"{fluid.kinematic_viscosity:.3e} m²/s"
    )


def render_regime_notes(results: dict, pipe: Pipe) -> None:
    """Show engineering commentary and warnings for the current operating point.

    A calculator returns numbers; a tool tells the user when the numbers should
    not be trusted.  This function surfaces the three checks that most often
    catch students out: the transitional band, the entrance-length limit, and
    velocities outside normal design practice.

    Parameters
    ----------
    results : dict
        Output of :meth:`engineering.Pipe.analyse`.
    pipe : Pipe
        The analysed pipe.

    Returns
    -------
    None
    """
    regime = results["regime"]
    velocity = results["velocity_m_s"]

    if regime == "Laminar":
        st.info(
            "**Laminar flow.** Friction factor is the exact Hagen–Poiseuille "
            "result f = 64/Re, and wall roughness has no effect at all — "
            "the viscous sublayer submerges the roughness entirely. "
            "Pressure drop is directly proportional to flow rate here."
        )
    elif regime == "Transitional":
        st.warning(
            "**Transitional flow (2300 < Re < 4000).** This band is genuinely "
            "unpredictable: the flow can flicker between laminar and turbulent "
            "with no change in operating conditions. The turbulent correlation "
            "is applied, but treat the result as indicative only and design "
            "away from this region if you can."
        )
    elif regime == "Turbulent":
        st.success(
            "**Turbulent flow.** Colebrook–White applies. Pressure drop now "
            "scales roughly with the square of flow rate, so doubling the "
            "throughput costs about four times the pressure."
        )

    length_over_diameter = pipe.length / pipe.diameter
    if length_over_diameter < 50:
        st.warning(
            f"**Short pipe (L/D = {length_over_diameter:.0f}).** The "
            "correlations assume fully developed flow. Below roughly L/D = 50 "
            "the entrance region is a significant fraction of the run and the "
            "true pressure drop will be higher than shown."
        )

    if velocity > 0:
        if velocity > 6.0:
            st.warning(
                f"**High velocity ({velocity:.1f} m/s).** Liquid lines are "
                "usually designed below about 3–4 m/s to limit erosion, noise "
                "and water hammer. Consider a larger bore."
            )
        elif velocity < 0.3:
            st.info(
                f"**Low velocity ({velocity:.2f} m/s).** Below roughly "
                "0.9–1 m/s, solids and water can drop out and settle along the "
                "invert of the line."
            )


def build_sweep_frame(pipe: Pipe, fluid: Fluid, minimum_lps: float,
                      maximum_lps: float, points: int,
                      method: str) -> pd.DataFrame:
    """Evaluate the pipe across a range of flow rates and tabulate the result.

    Parameters
    ----------
    pipe : Pipe
        The pipe to analyse.
    fluid : Fluid
        The working fluid.
    minimum_lps, maximum_lps : float
        Sweep bounds in litres per second.
    points : int
        Number of sample points.
    method : str
        Friction-factor correlation key.

    Returns
    -------
    pandas.DataFrame
        One row per flow rate with tidy, unit-labelled column names.  Empty if
        the range collapses to nothing.
    """
    if maximum_lps <= minimum_lps:
        return pd.DataFrame()

    flow_rates = np.linspace(minimum_lps / 1000.0, maximum_lps / 1000.0, points)
    rows = pipe.sweep_flow_rate(fluid, flow_rates, method)
    if not rows:
        return pd.DataFrame()

    frame = pd.DataFrame(rows)
    frame.insert(1, "flow_rate_L_s", frame["flow_rate_m3_s"] * 1000.0)
    frame.insert(2, "flow_rate_bbl_day", frame["flow_rate_m3_s"].apply(m3s_to_bpd))
    return frame.rename(
        columns={
            "flow_rate_m3_s": "Flow rate (m³/s)",
            "flow_rate_L_s": "Flow rate (L/s)",
            "flow_rate_bbl_day": "Flow rate (bbl/day)",
            "velocity_m_s": "Velocity (m/s)",
            "reynolds": "Reynolds number",
            "regime": "Flow regime",
            "relative_roughness": "Relative roughness ε/D",
            "friction_factor": "Darcy friction factor",
            "pressure_drop_Pa": "Pressure drop (Pa)",
            "pressure_drop_kPa": "Pressure drop (kPa)",
            "pressure_drop_bar": "Pressure drop (bar)",
            "head_loss_m": "Head loss (m)",
            "wall_shear_Pa": "Wall shear stress (Pa)",
            "hydraulic_power_W": "Hydraulic power (W)",
            "mass_flow_kg_s": "Mass flow (kg/s)",
        }
    )


def render_sweep_plot(frame: pd.DataFrame, operating_flow_lps: float,
                      operating_drop_kpa: float, y_column: str) -> None:
    """Draw the interactive sweep chart with the operating point highlighted.

    Points are coloured by flow regime so the laminar-to-turbulent transition
    is visible as a kink in the curve rather than something the user has to
    take on trust.

    Parameters
    ----------
    frame : pandas.DataFrame
        Output of :func:`build_sweep_frame`.
    operating_flow_lps : float
        Current operating flow rate, L/s, marked on the chart.
    operating_drop_kpa : float
        Current operating pressure drop, kPa (only used when the y-axis is
        pressure drop).
    y_column : str
        Which column of ``frame`` to plot on the vertical axis.

    Returns
    -------
    None
    """
    if frame.empty:
        st.info("Widen the sweep range to draw a curve.")
        return

    colours = {
        "No flow": "#9ca3af",
        "Laminar": "#2563eb",
        "Transitional": "#f59e0b",
        "Turbulent": "#dc2626",
    }

    figure = go.Figure()
    for regime, group in frame.groupby("Flow regime", sort=False):
        figure.add_trace(
            go.Scatter(
                x=group["Flow rate (L/s)"],
                y=group[y_column],
                mode="markers",
                name=str(regime),
                marker=dict(size=6, color=colours.get(str(regime), "#111827")),
                hovertemplate=(
                    "Q = %{x:.3f} L/s<br>"
                    + y_column
                    + " = %{y:.4g}<extra>"
                    + str(regime)
                    + "</extra>"
                ),
            )
        )

    if y_column == "Pressure drop (kPa)":
        figure.add_trace(
            go.Scatter(
                x=[operating_flow_lps],
                y=[operating_drop_kpa],
                mode="markers+text",
                name="Operating point",
                text=["operating point"],
                textposition="top center",
                marker=dict(size=14, color="#111827", symbol="star"),
                hovertemplate="Operating point<extra></extra>",
            )
        )

    figure.update_layout(
        template="simple_white",
        font=dict(family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif", size=12),
        title_font_size=15,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        title=f"{y_column} versus flow rate",
        xaxis_title="Volumetric flow rate Q (L/s)",
        yaxis_title=y_column,
        hovermode="closest",
        height=520,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        margin=dict(l=60, r=30, t=70, b=60),
    )
    st.plotly_chart(figure, width="stretch")


def render_export(frame: pd.DataFrame, results: dict, fluid: Fluid,
                  pipe: Pipe) -> None:
    """Render the results table and the two CSV download buttons.

    Two exports are offered because they answer different questions: the sweep
    is for building a system curve, the single point is for pasting into a
    calculation sheet.

    Parameters
    ----------
    frame : pandas.DataFrame
        The sweep results.
    results : dict
        The single operating-point results.
    fluid : Fluid
        The analysed fluid, included in the single-point export.
    pipe : Pipe
        The analysed pipe, included in the single-point export.

    Returns
    -------
    None
    """
    theme.section("Data and export", number="A3", note="CSV")

    if frame.empty:
        st.info("No sweep data to export — widen the flow-rate range.")
    else:
        st.dataframe(frame, hide_index=True, width="stretch", height=320)
        st.download_button(
            label="⬇️ Download the full sweep as CSV",
            data=frame.to_csv(index=False).encode("utf-8"),
            file_name="pipe_flow_sweep.csv",
            mime="text/csv",
            width="stretch",
        )

    summary = pd.DataFrame(
        {
            "Quantity": [
                "Fluid",
                "Density (kg/m³)",
                "Dynamic viscosity (Pa·s)",
                "Pipe internal diameter (m)",
                "Pipe length (m)",
                "Absolute roughness (m)",
                "Relative roughness ε/D",
                "Elevation change (m)",
                "Minor loss coefficient ΣK",
                "Flow rate (m³/s)",
                "Velocity (m/s)",
                "Reynolds number",
                "Flow regime",
                "Darcy friction factor",
                "Pressure drop (Pa)",
                "Pressure drop (kPa)",
                "Head loss (m)",
                "Wall shear stress (Pa)",
                "Hydraulic power (W)",
                "Mass flow rate (kg/s)",
            ],
            "Value": [
                fluid.name,
                fluid.density,
                fluid.viscosity,
                pipe.diameter,
                pipe.length,
                pipe.roughness,
                pipe.relative_roughness,
                pipe.elevation_change,
                pipe.minor_loss_k,
                results["flow_rate_m3_s"],
                results["velocity_m_s"],
                results["reynolds"],
                results["regime"],
                results["friction_factor"],
                results["pressure_drop_Pa"],
                results["pressure_drop_kPa"],
                results["head_loss_m"],
                results["wall_shear_Pa"],
                results["hydraulic_power_W"],
                results["mass_flow_kg_s"],
            ],
        }
    )
    st.download_button(
        label="⬇️ Download this operating point as CSV",
        data=summary.to_csv(index=False).encode("utf-8"),
        file_name="pipe_flow_operating_point.csv",
        mime="text/csv",
        width="stretch",
    )


def render_worked_check() -> None:
    """Show the hand-worked example used to verify the implementation.

    The capstone brief asks for calculations verified against hand-calculated
    examples.  Rather than hide that in the test file, the check is reproduced
    on the page so a reader can confirm it themselves.

    Returns
    -------
    None
    """
    with st.expander("Verification against a hand-worked example"):
        st.markdown(
            """
**Problem.** Water at 20 °C (ρ = 998.2 kg/m³, μ = 1.002 × 10⁻³ Pa·s) flows at
20 L/s through 100 m of 100 mm commercial steel pipe (ε = 0.045 mm), level,
no fittings.

**By hand**

- `A = πD²/4 = π(0.1)²/4 = 7.854 × 10⁻³ m²`
- `V = Q/A = 0.020 / 7.854 × 10⁻³ = 2.546 m/s`
- `Re = ρVD/μ = 998.2 × 2.546 × 0.1 / 1.002 × 10⁻³ = 2.537 × 10⁵` → turbulent
- `ε/D = 0.045/100 = 4.5 × 10⁻⁴`
- Colebrook–White at that Re and ε/D gives `f = 0.01816`
  (the Moody chart reads about 0.018, consistent)
- `ΔP = f (L/D)(ρV²/2) = 0.01816 × 1000 × (998.2 × 2.546²/2) = 58.8 kPa`
- `h_L = ΔP/(ρg) = 58 788 / (998.2 × 9.807) = 6.01 m`

**Independent laminar check.** For Re = 1000 the exact Hagen–Poiseuille result
is `f = 64/Re = 0.064`, which the code reproduces to machine precision.

Both checks are asserted automatically in `test_engineering.py`.
            """
        )


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------


def main() -> None:
    """Compose and render the Pipe Flow Analyser page.

    All input validation errors raised by :mod:`engineering` are caught here
    and shown as a friendly message, so an impossible entry never produces a
    traceback in the browser.

    Returns
    -------
    None
    """
    theme.inject()
    theme.page_header(
        "Pipe Flow Analyser",
        lede=(
            "Steady, single-phase, incompressible flow in a circular pipe, "
            "solved with the Darcy&ndash;Weisbach equation and a "
            "Colebrook&ndash;White friction factor. Set the fluid, geometry and "
            "flow rate in the sidebar."
        ),
        eyebrow="Module A &middot; Hydraulics",
    )

    try:
        fluid = collect_fluid()
        pipe = collect_pipe()
        flow_rate, method = collect_operating_point()
        minimum_lps, maximum_lps, points = collect_sweep_range(flow_rate * 1000.0)
    except EngineeringError as error:
        st.error(f"**Invalid input.** {error}")
        st.stop()
        return

    st.sidebar.divider()
    st.sidebar.caption(str(fluid))
    st.sidebar.caption(str(pipe))

    if flow_rate == 0:
        st.info(
            "Flow rate is zero, so there is nothing to analyse. Enter a "
            "positive flow rate in the sidebar."
        )
        return

    try:
        results = pipe.analyse(fluid, flow_rate, method)
    except EngineeringError as error:
        st.error(f"**Calculation failed.** {error}")
        return

    render_metrics(results, fluid, pipe)
    render_regime_notes(results, pipe)

    theme.section("System curve", number="A2",
                  note="pressure drop versus flow rate")
    y_column = st.selectbox(
        "Vertical axis",
        [
            "Pressure drop (kPa)",
            "Head loss (m)",
            "Velocity (m/s)",
            "Reynolds number",
            "Darcy friction factor",
            "Hydraulic power (W)",
            "Wall shear stress (Pa)",
        ],
        index=0,
        key="y_axis",
        help="Every swept quantity is available, not just pressure drop.",
    )

    try:
        frame = build_sweep_frame(
            pipe, fluid, minimum_lps, maximum_lps, points, method
        )
    except EngineeringError as error:
        st.error(f"**Sweep failed.** {error}")
        return

    render_sweep_plot(
        frame, flow_rate * 1000.0, results["pressure_drop_kPa"], y_column
    )

    render_export(frame, results, fluid, pipe)
    render_worked_check()
    theme.footer(
        "Darcy&ndash;Weisbach with an iteratively solved Colebrook&ndash;White "
        "friction factor; laminar flow uses the exact result "
        "<code>f = 64/Re</code>. Verified against the hand-worked example above "
        "and the Moody chart."
    )


main()
