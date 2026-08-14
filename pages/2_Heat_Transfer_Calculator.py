"""
Module B — Heat Transfer Calculator
===================================

Streamlit page implementing the thermal module of the capstone suite.

Two calculations are provided, in separate tabs:

1. **Steady conduction through a flat wall** — Fourier's law for a single
   homogeneous layer, with the resulting linear temperature profile plotted.
2. **Transient cooling by convection** — Newton's law of cooling in its
   lumped-capacitance form, giving the time to cool from an initial
   temperature to a target in a constant ambient, with the cooling curve
   plotted and a Biot-number validity check.

Every input carries a *physical* description rather than just a variable name,
so the user is told what the quantity means and what a typical value looks
like.  All physics lives in :mod:`engineering`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from engineering import (
    MATERIAL_LIBRARY,
    EngineeringError,
    LumpedBody,
    PlaneWall,
    seconds_to_readable,
)
import theme
from ui import apply_preset, seed_defaults

st.set_page_config(
    page_title="Heat Transfer Calculator", page_icon="🌡️", layout="wide"
)


#: Representative convective heat-transfer coefficients, W/m².K.
#: Source: Incropera & DeWitt, Table 1.1.
CONVECTION_PRESETS: dict[str, float] = {
    "Free convection, air (still room air)": 10.0,
    "Forced convection, air (fan or light wind)": 50.0,
    "Forced convection, air (strong wind)": 150.0,
    "Free convection, water": 500.0,
    "Forced convection, water": 3000.0,
    "Boiling water": 10000.0,
    "Custom": 25.0,
}


# ---------------------------------------------------------------------------
# Tab 1 — steady conduction through a plane wall
# ---------------------------------------------------------------------------


def collect_wall_inputs() -> tuple[PlaneWall, float, float]:
    """Render the conduction inputs and build a :class:`PlaneWall`.

    Returns
    -------
    tuple of (PlaneWall, float, float)
        ``(wall, hot_face_temperature_C, cold_face_temperature_C)``.

    Raises
    ------
    EngineeringError
        If the geometry or conductivity is non-physical.
    """
    left, right = st.columns(2)

    with left:
        st.markdown("#### The wall")
        material = st.selectbox(
            "Wall material",
            list(MATERIAL_LIBRARY.keys()),
            index=4,
            key="wall_material",
            help=(
                "Sets the thermal conductivity k — how readily the material "
                "passes heat. Metals conduct hundreds of times better than "
                "insulation."
            ),
        )
        default_k = float(MATERIAL_LIBRARY[material]["k"])
        seed_defaults({"wall_k": default_k})
        apply_preset("wall_material", material, {"wall_k": default_k})
        conductivity = st.number_input(
            "Thermal conductivity k (W/m·K)",
            min_value=0.001,
            max_value=2000.0,
            step=0.1,
            format="%.4f",
            key="wall_k",
            help=(
                "**Physically:** the heat in watts that flows through a 1 m "
                "cube of the material when its two opposite faces differ by "
                "1 °C. Copper ≈ 400, steel ≈ 43, concrete ≈ 1.4, fibreglass "
                "insulation ≈ 0.04."
            ),
        )
        thickness_mm = st.number_input(
            "Wall thickness L (mm)",
            min_value=0.1,
            max_value=10000.0,
            value=200.0,
            step=10.0,
            key="wall_thickness",
            help=(
                "**Physically:** how far heat has to travel to cross the wall. "
                "Doubling the thickness halves the heat flow, because the "
                "conduction resistance is proportional to L."
            ),
        )
        area = st.number_input(
            "Wall area A (m²)",
            min_value=0.0001,
            max_value=100000.0,
            value=15.0,
            step=0.5,
            key="wall_area",
            help=(
                "**Physically:** the surface the heat flows through, measured "
                "perpendicular to the flow direction. A 5 m × 3 m wall is "
                "15 m²."
            ),
        )

    with right:
        st.markdown("#### The temperatures")
        hot = st.number_input(
            "Hot-face temperature T₁ (°C)",
            min_value=-273.0,
            max_value=5000.0,
            value=25.0,
            step=1.0,
            key="wall_hot",
            help=(
                "**Physically:** the surface temperature of the warm side of "
                "the wall — the inside face of a heated room, or the process "
                "side of a furnace lining."
            ),
        )
        cold = st.number_input(
            "Cold-face temperature T₂ (°C)",
            min_value=-273.0,
            max_value=5000.0,
            value=5.0,
            step=1.0,
            key="wall_cold",
            help=(
                "**Physically:** the surface temperature of the cool side. "
                "Note this is the *surface* temperature, not the air "
                "temperature beyond it — film resistance is not included here."
            ),
        )
        st.caption(
            "Only the temperature *difference* matters for the heat flow, so "
            "a 1 °C step is identical to a 1 K step."
        )

    wall = PlaneWall(
        thickness=float(thickness_mm) / 1000.0,
        area=float(area),
        conductivity=float(conductivity),
        material=material,
    )
    return wall, float(hot), float(cold)


def render_wall_results(wall: PlaneWall, hot: float, cold: float) -> None:
    """Display the conduction results, profile plot and export.

    Parameters
    ----------
    wall : PlaneWall
        The wall being analysed.
    hot : float
        Hot-face temperature, °C.
    cold : float
        Cold-face temperature, °C.

    Returns
    -------
    None
    """
    heat_flow = wall.heat_flow(hot, cold)
    flux = wall.heat_flux(hot, cold)

    theme.section("Results", number="B1", note="steady state")

    columns = st.columns(4)
    columns[0].metric(
        "Heat flow Q̇",
        f"{heat_flow:,.1f} W",
        help="Total heat crossing the wall per second, at steady state.",
    )
    columns[1].metric(
        "Heat flux q″",
        f"{flux:,.2f} W/m²",
        help="Heat flow per unit area — independent of how big the wall is.",
    )
    columns[2].metric(
        "Thermal resistance R",
        f"{wall.thermal_resistance:.5f} K/W",
        help="R = L/(kA). Series walls add resistances, exactly like resistors.",
    )
    columns[3].metric(
        "Temperature difference ΔT",
        f"{hot - cold:,.1f} °C",
        help="The driving force. Heat flow is directly proportional to it.",
    )

    if abs(heat_flow) > 0:
        daily_energy = abs(heat_flow) * 24 / 1000.0
        st.caption(
            f"Sustained, that is **{daily_energy:,.1f} kWh per day** of heat "
            "crossing the wall."
        )

    if hot < cold:
        st.info(
            "The 'cold' face is actually the warmer one, so heat is flowing in "
            "the opposite direction. The negative sign simply records that."
        )

    positions, temperatures = wall.temperature_profile(hot, cold, points=60)
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=[p * 1000 for p in positions],
            y=temperatures,
            mode="lines",
            name="Temperature",
            line=dict(width=3, color="#dc2626"),
            fill="tozeroy",
            fillcolor="rgba(220,38,38,0.08)",
            hovertemplate="x = %{x:.1f} mm<br>T = %{y:.2f} °C<extra></extra>",
        )
    )
    figure.update_layout(
        template="simple_white",
        font=dict(family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif", size=12),
        title_font_size=15,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        title="Temperature profile through the wall",
        xaxis_title="Distance from hot face (mm)",
        yaxis_title="Temperature (°C)",
        height=420,
        margin=dict(l=60, r=30, t=70, b=60),
    )
    st.plotly_chart(figure, width="stretch")
    st.caption(
        "The profile is exactly straight. With constant conductivity, no "
        "internal heat generation and steady state, Fourier's law forces a "
        "linear gradient — curvature in a measured profile is evidence that "
        "one of those three assumptions has failed."
    )

    export = pd.DataFrame(
        {
            "Position from hot face (m)": positions,
            "Position from hot face (mm)": [p * 1000 for p in positions],
            "Temperature (°C)": temperatures,
        }
    )
    st.download_button(
        "⬇️ Download the temperature profile as CSV",
        data=export.to_csv(index=False).encode("utf-8"),
        file_name="wall_temperature_profile.csv",
        mime="text/csv",
    )


def render_wall_verification() -> None:
    """Show the hand-worked conduction check, in an expander.

    Returns
    -------
    None
    """
    with st.expander("Verification against a hand-worked example"):
        st.markdown(
            """
**Problem.** A 200 mm concrete wall (k = 1.4 W/m·K) measures 5 m × 3 m.
The inner face sits at 25 °C, the outer at 5 °C.

**By hand**

- `A = 5 × 3 = 15 m²`
- `Q̇ = kA(T₁ − T₂)/L = 1.4 × 15 × (25 − 5) / 0.2 = 2100 W`
- `q″ = Q̇/A = 2100/15 = 140 W/m²`
- `R = L/(kA) = 0.2/(1.4 × 15) = 0.009524 K/W`
- Check: `Q̇ = ΔT/R = 20/0.009524 = 2100 W` ✓

Enter those values above and the page returns exactly 2100 W. The same case is
asserted in `test_engineering.py`.
            """
        )


# ---------------------------------------------------------------------------
# Tab 2 — transient cooling
# ---------------------------------------------------------------------------


def collect_cooling_inputs() -> tuple[LumpedBody, float, float, float]:
    """Render the transient-cooling inputs and build a :class:`LumpedBody`.

    Returns
    -------
    tuple of (LumpedBody, float, float, float)
        ``(body, initial_temperature_C, target_temperature_C,
        ambient_temperature_C)``.

    Raises
    ------
    EngineeringError
        If any thermophysical property or dimension is non-physical.
    """
    left, right = st.columns(2)

    with left:
        st.markdown("#### The body")
        material = st.selectbox(
            "Material",
            list(MATERIAL_LIBRARY.keys()),
            index=0,
            key="body_material",
            help="Sets density, specific heat and conductivity.",
        )
        properties = MATERIAL_LIBRARY[material]
        body_presets = {
            "body_rho": float(properties["rho"]),
            "body_cp": float(properties["cp"]),
            "body_k": float(properties["k"]),
        }
        seed_defaults(body_presets)
        apply_preset("body_material", material, body_presets)

        shape = st.radio(
            "Shape",
            ["Sphere", "Cube", "Cylinder", "Enter volume and area directly"],
            index=0,
            horizontal=False,
            key="body_shape",
            help=(
                "Volume and surface area are what the model actually needs; "
                "choosing a shape just computes them from one dimension."
            ),
        )
        volume, surface_area = collect_geometry(shape)

        density = st.number_input(
            "Density ρ (kg/m³)",
            min_value=1.0,
            max_value=25000.0,
            step=10.0,
            key="body_rho",
            help=(
                "**Physically:** mass packed into each cubic metre. Together "
                "with specific heat it sets how much energy the body stores, "
                "and therefore how slowly it cools."
            ),
        )
        specific_heat = st.number_input(
            "Specific heat capacity cₚ (J/kg·K)",
            min_value=1.0,
            max_value=10000.0,
            step=10.0,
            key="body_cp",
            help=(
                "**Physically:** the energy needed to raise 1 kg of the "
                "material by 1 °C. Water is unusually high at 4182; steel is "
                "about 470, so a kilogram of steel cools nearly nine times "
                "faster than a kilogram of water under the same conditions."
            ),
        )
        conductivity = st.number_input(
            "Thermal conductivity k (W/m·K)",
            min_value=0.001,
            max_value=2000.0,
            step=1.0,
            key="body_k",
            help=(
                "**Physically:** how fast heat spreads *inside* the body. "
                "Used only to check the Biot number, which tells us whether "
                "treating the body as one uniform temperature is defensible."
            ),
        )

    with right:
        st.markdown("#### The cooling environment")
        preset = st.selectbox(
            "Convection condition",
            list(CONVECTION_PRESETS.keys()),
            index=1,
            key="h_preset",
            help=(
                "Sets a representative heat-transfer coefficient. Moving air "
                "removes heat several times faster than still air; water "
                "faster again by an order of magnitude."
            ),
        )
        default_h = float(CONVECTION_PRESETS[preset])
        seed_defaults({"body_h": default_h})
        apply_preset("h_preset", preset, {"body_h": default_h})
        coefficient = st.number_input(
            "Heat transfer coefficient h (W/m²·K)",
            min_value=0.1,
            max_value=100000.0,
            step=1.0,
            key="body_h",
            help=(
                "**Physically:** the heat removed from each square metre of "
                "surface for every 1 °C the surface sits above the surrounding "
                "fluid. Still air ≈ 5–25, moving air ≈ 25–250, flowing water "
                "≈ 500–10 000."
            ),
        )

        st.markdown("#### The temperatures")
        initial = st.number_input(
            "Initial body temperature T₀ (°C)",
            min_value=-273.0,
            max_value=5000.0,
            value=200.0,
            step=5.0,
            key="body_t0",
            help=(
                "**Physically:** how hot the body is at the moment the clock "
                "starts — a casting just poured, a pipeline shut in, a core "
                "sample fresh from the oven."
            ),
        )
        target = st.number_input(
            "Target temperature T_target (°C)",
            min_value=-273.0,
            max_value=5000.0,
            value=60.0,
            step=5.0,
            key="body_target",
            help=(
                "**Physically:** the temperature you are waiting for — safe to "
                "handle, ready to machine, cool enough to move. It must lie "
                "between the start and the ambient temperature, because the "
                "body can only move toward ambient and never past it."
            ),
        )
        ambient = st.number_input(
            "Ambient temperature T∞ (°C)",
            min_value=-273.0,
            max_value=5000.0,
            value=25.0,
            step=1.0,
            key="body_tinf",
            help=(
                "**Physically:** the temperature of the surrounding fluid, "
                "assumed large enough that the body does not warm it. This is "
                "the floor the body approaches but never quite reaches."
            ),
        )

    body = LumpedBody(
        volume=volume,
        surface_area=surface_area,
        density=float(density),
        specific_heat=float(specific_heat),
        heat_transfer_coefficient=float(coefficient),
        conductivity=float(conductivity),
        material=material,
    )
    return body, float(initial), float(target), float(ambient)


def collect_geometry(shape: str) -> tuple[float, float]:
    """Compute volume and surface area from the chosen shape and dimension.

    Parameters
    ----------
    shape : str
        One of ``"Sphere"``, ``"Cube"``, ``"Cylinder"``, or
        ``"Enter volume and area directly"``.

    Returns
    -------
    tuple of (float, float)
        ``(volume_m3, surface_area_m2)``.
    """
    if shape == "Sphere":
        diameter_mm = st.number_input(
            "Sphere diameter (mm)",
            min_value=0.1,
            max_value=100000.0,
            value=100.0,
            step=5.0,
            key="sphere_d",
            help="V = πD³/6 and A = πD² are computed from this.",
        )
        radius = float(diameter_mm) / 2000.0
        return (4.0 / 3.0) * np.pi * radius ** 3, 4.0 * np.pi * radius ** 2

    if shape == "Cube":
        side_mm = st.number_input(
            "Cube side length (mm)",
            min_value=0.1,
            max_value=100000.0,
            value=100.0,
            step=5.0,
            key="cube_a",
            help="V = a³ and A = 6a² are computed from this.",
        )
        side = float(side_mm) / 1000.0
        return side ** 3, 6.0 * side ** 2

    if shape == "Cylinder":
        diameter_mm = st.number_input(
            "Cylinder diameter (mm)",
            min_value=0.1,
            max_value=100000.0,
            value=80.0,
            step=5.0,
            key="cyl_d",
        )
        length_mm = st.number_input(
            "Cylinder length (mm)",
            min_value=0.1,
            max_value=100000.0,
            value=200.0,
            step=5.0,
            key="cyl_l",
            help="Both ends are counted in the surface area.",
        )
        radius = float(diameter_mm) / 2000.0
        length = float(length_mm) / 1000.0
        volume = np.pi * radius ** 2 * length
        area = 2.0 * np.pi * radius * length + 2.0 * np.pi * radius ** 2
        return volume, area

    volume = st.number_input(
        "Volume V (m³)",
        min_value=1e-9,
        max_value=100000.0,
        value=1e-3,
        step=1e-4,
        format="%.6f",
        key="direct_v",
        help="**Physically:** how much material there is to cool.",
    )
    area = st.number_input(
        "Convecting surface area A_s (m²)",
        min_value=1e-9,
        max_value=100000.0,
        value=6e-2,
        step=1e-3,
        format="%.6f",
        key="direct_a",
        help=(
            "**Physically:** the area actually exposed to the cooling fluid. "
            "A face bolted to a cold plate is not convecting and should be "
            "excluded."
        ),
    )
    return float(volume), float(area)


def render_cooling_results(body: LumpedBody, initial: float, target: float,
                           ambient: float) -> None:
    """Display the transient-cooling results, curve and export.

    Parameters
    ----------
    body : LumpedBody
        The cooling body.
    initial : float
        Initial body temperature, °C.
    target : float
        Target temperature, °C.
    ambient : float
        Ambient temperature, °C.

    Returns
    -------
    None
    """
    theme.section("Results", number="B2", note="lumped capacitance")

    try:
        time_to_target = body.time_to_temperature(initial, target, ambient)
        target_reachable = True
    except EngineeringError as error:
        st.error(f"**Unreachable target.** {error}")
        time_to_target = None
        target_reachable = False

    columns = st.columns(4)
    columns[0].metric(
        "Time to target",
        seconds_to_readable(time_to_target) if target_reachable else "—",
        help="Solved from t = −τ ln[(T_target − T∞)/(T₀ − T∞)].",
    )
    columns[1].metric(
        "Time constant τ",
        seconds_to_readable(body.time_constant),
        help=(
            "τ = ρVcₚ/(hA_s). After one τ the body has closed 63.2 % of the "
            "gap to ambient; after 5τ it is settled for practical purposes."
        ),
    )
    columns[2].metric(
        "Mass",
        f"{body.mass:,.3f} kg",
        help="m = ρV.",
    )
    columns[3].metric(
        "Biot number",
        f"{body.biot_number:.4f}",
        delta="lumped model valid" if body.is_lumped_valid else "model strained",
        delta_color="normal" if body.is_lumped_valid else "inverse",
        help="Bi = hL_c/k. The lumped assumption holds when Bi ≤ 0.1.",
    )

    if not body.is_lumped_valid:
        st.warning(
            f"**Biot number is {body.biot_number:.3f}, above the 0.1 limit.** "
            "The body's inside cannot keep up with its surface, so a real "
            "temperature gradient develops within it. The lumped model will "
            "*under*-predict the time to cool the centre. Use a smaller body, "
            "a lower h, or a higher-conductivity material — or move to a full "
            "transient conduction solution."
        )
    else:
        st.success(
            f"**Biot number is {body.biot_number:.4f} (≤ 0.1).** Internal "
            "conduction is fast compared with surface convection, so treating "
            "the body as one uniform temperature is accurate to within a few "
            "per cent."
        )

    if target_reachable:
        energy = body.energy_released(initial, target)
        initial_rate = body.instantaneous_heat_rate(initial, ambient)
        final_rate = body.instantaneous_heat_rate(target, ambient)
        secondary = st.columns(3)
        secondary[0].metric("Heat released reaching target", f"{energy / 1000:,.1f} kJ")
        secondary[1].metric("Initial heat loss rate", f"{initial_rate:,.1f} W")
        secondary[2].metric("Heat loss rate at target", f"{final_rate:,.1f} W")
        st.caption(
            "The heat loss rate falls as the body cools, because the driving "
            "temperature difference shrinks. That is why the last few degrees "
            "always take the longest."
        )

    render_cooling_plot(body, initial, target, ambient, time_to_target)


def render_cooling_plot(body: LumpedBody, initial: float, target: float,
                        ambient: float, time_to_target: float | None) -> None:
    """Draw the interactive cooling curve and offer it as a CSV.

    The plotted window defaults to whichever is larger of five time constants
    or 1.2 times the time to target, so the asymptotic approach to ambient is
    always visible.  A slider lets the user stretch or compress the window and
    the curve redraws immediately.

    Parameters
    ----------
    body : LumpedBody
        The cooling body.
    initial, target, ambient : float
        Temperatures in °C.
    time_to_target : float or None
        Time to reach the target in seconds, or ``None`` if unreachable.

    Returns
    -------
    None
    """
    theme.section("Cooling curve", number="B3", note="live")

    baseline = max(
        body.time_constant * 5.0,
        (time_to_target or 0.0) * 1.2,
        1.0,
    )
    window_multiplier = st.slider(
        "Time window (multiples of the default)",
        min_value=0.1,
        max_value=4.0,
        value=1.0,
        step=0.1,
        help=(
            "Stretch or compress the horizontal axis. The curve and every "
            "marker update immediately."
        ),
    )
    duration = baseline * window_multiplier

    try:
        times, temperatures = body.cooling_curve(
            initial, ambient, duration, points=400
        )
    except EngineeringError as error:
        st.error(f"**Could not build the curve.** {error}")
        return

    unit, divisor = pick_time_unit(duration)
    scaled_times = [t / divisor for t in times]

    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=scaled_times,
            y=temperatures,
            mode="lines",
            name="Body temperature",
            line=dict(width=3, color="#dc2626"),
            hovertemplate=f"t = %{{x:.3f}} {unit}<br>T = %{{y:.2f}} °C<extra></extra>",
        )
    )
    figure.add_hline(
        y=ambient,
        line_dash="dash",
        line_color="#2563eb",
        annotation_text=f"Ambient {ambient:g} °C (asymptote)",
        annotation_position="bottom right",
    )
    figure.add_hline(
        y=target,
        line_dash="dot",
        line_color="#16a34a",
        annotation_text=f"Target {target:g} °C",
        annotation_position="top right",
    )

    if time_to_target is not None and time_to_target <= duration:
        figure.add_trace(
            go.Scatter(
                x=[time_to_target / divisor],
                y=[target],
                mode="markers+text",
                name="Target reached",
                text=[f"  {seconds_to_readable(time_to_target)}"],
                textposition="middle right",
                marker=dict(size=14, color="#16a34a", symbol="star"),
                hovertemplate="Target reached<extra></extra>",
            )
        )

    tau = body.time_constant
    if tau <= duration:
        figure.add_trace(
            go.Scatter(
                x=[tau / divisor],
                y=[body.temperature_at(tau, initial, ambient)],
                mode="markers",
                name="One time constant τ",
                marker=dict(size=11, color="#f59e0b", symbol="diamond"),
                hovertemplate="One time constant: 63.2 % of the gap closed"
                "<extra></extra>",
            )
        )

    figure.update_layout(
        template="simple_white",
        font=dict(family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif", size=12),
        title_font_size=15,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        title="Newton's law of cooling — temperature versus time",
        xaxis_title=f"Time ({unit})",
        yaxis_title="Body temperature (°C)",
        height=520,
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        margin=dict(l=60, r=30, t=70, b=60),
    )
    st.plotly_chart(figure, width="stretch")
    st.caption(
        "The curve is a decaying exponential, never a straight line. It "
        "approaches ambient asymptotically, which is why asking for the body "
        "to reach ambient exactly gives an infinite answer."
    )

    export = pd.DataFrame(
        {
            "Time (s)": times,
            f"Time ({unit})": scaled_times,
            "Temperature (°C)": temperatures,
            "Heat loss rate (W)": [
                body.instantaneous_heat_rate(t, ambient) for t in temperatures
            ],
        }
    )
    st.download_button(
        "⬇️ Download the cooling curve as CSV",
        data=export.to_csv(index=False).encode("utf-8"),
        file_name="cooling_curve.csv",
        mime="text/csv",
    )


def pick_time_unit(duration_seconds: float) -> tuple[str, float]:
    """Choose a readable time unit for an axis spanning ``duration_seconds``.

    Parameters
    ----------
    duration_seconds : float
        Total span of the axis, in seconds.

    Returns
    -------
    tuple of (str, float)
        ``(unit_label, divisor)``; divide seconds by the divisor to get the
        labelled unit.
    """
    if duration_seconds < 180:
        return "s", 1.0
    if duration_seconds < 10800:
        return "min", 60.0
    if duration_seconds < 259200:
        return "h", 3600.0
    return "days", 86400.0


def render_cooling_verification() -> None:
    """Show the analytical verification of the cooling model, in an expander.

    Returns
    -------
    None
    """
    with st.expander("Verification against the analytical solution"):
        st.markdown(
            r"""
**Problem.** A carbon-steel body of volume 1 × 10⁻³ m³ and surface area
6 × 10⁻² m² (ρ = 7850 kg/m³, cₚ = 470 J/kg·K) starts at 200 °C and cools in
air at 20 °C with h = 25 W/m²·K. How long to reach 100 °C?

**By hand**

- `τ = ρVcₚ/(hA_s) = 7850 × 1e−3 × 470 / (25 × 6e−2) = 3689.7/1.5 = 2459.8 s`
- `t = −τ ln[(100 − 20)/(200 − 20)] = −2459.8 × ln(0.4444) = 1995 s ≈ 33.3 min`

**Two independent checks the code passes**

1. At `t = τ` exactly, the model must have closed 63.2 % of the gap:
   `T(τ) = T∞ + (T₀ − T∞)e⁻¹`, so `T(2459.8 s) = 20 + 180 × 0.3679 = 86.2 °C`.
2. `time_to_temperature` and `temperature_at` must be exact inverses — feeding
   a time into one and its answer into the other returns the original value to
   machine precision.

Both are asserted in `test_engineering.py`, along with a numerical integration
of the underlying differential equation that reproduces the analytical curve.
            """
        )


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------


def main() -> None:
    """Compose and render the Heat Transfer Calculator page.

    Returns
    -------
    None
    """
    theme.inject()
    theme.page_header(
        "Heat Transfer Calculator",
        lede=(
            "Steady conduction through a flat wall, and transient cooling of a "
            "body by convection. Every input is described physically, not just "
            "by its symbol &mdash; hover the <strong>?</strong> beside any field."
        ),
        eyebrow="Module B &middot; Thermal",
    )

    with st.sidebar:
        st.markdown("### About this module")
        st.markdown(
            "**Tab 1** solves Fourier's law for a single-layer plane wall at "
            "steady state.\n\n"
            "**Tab 2** solves Newton's law of cooling in its lumped-"
            "capacitance form, and checks the Biot number so you know whether "
            "the answer is trustworthy."
        )
        st.divider()
        st.caption(
            "Radiation is not included. For a hot body in still air, real "
            "cooling will be somewhat faster than predicted here."
        )

    conduction_tab, cooling_tab = st.tabs(
        ["① Conduction through a wall", "② Cooling of a body"]
    )

    with conduction_tab:
        st.markdown(
            "Heat crossing a flat wall at steady state, from Fourier's law "
            "`Q̇ = kA(T₁ − T₂)/L`."
        )
        try:
            wall, hot, cold = collect_wall_inputs()
        except EngineeringError as error:
            st.error(f"**Invalid input.** {error}")
        else:
            render_wall_results(wall, hot, cold)
            render_wall_verification()
            theme.footer(
                "Fourier&rsquo;s law for a single homogeneous layer at steady "
                "state. Verified against the hand-worked example above."
            )

    with cooling_tab:
        st.markdown(
            "How long a body takes to cool, from Newton's law of cooling "
            "`T(t) = T∞ + (T₀ − T∞)e^(−t/τ)`."
        )
        try:
            body, initial, target, ambient = collect_cooling_inputs()
        except EngineeringError as error:
            st.error(f"**Invalid input.** {error}")
        else:
            render_cooling_results(body, initial, target, ambient)
            render_cooling_verification()
            theme.footer(
                "Lumped-capacitance form of Newton&rsquo;s law of cooling. The "
                "Biot number is checked on every run; radiation is not modelled."
            )


main()
