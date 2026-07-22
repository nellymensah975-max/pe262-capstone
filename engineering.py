"""
engineering.py
==============

Core engineering library for the PE 262 Capstone Project — the
*Fluid Flow & Heat Transfer Engineering Suite*.

This module contains **all** of the physics and mathematics used by the
Streamlit application.  The Streamlit pages are deliberately kept "thin":
they collect user input, call into the classes and functions defined here,
and render the results.  Keeping the engineering separate from the user
interface means the calculations can be unit-tested independently of
Streamlit (see ``test_engineering.py``).

Object-oriented design
----------------------
Three classes model the physical objects in the problem domain:

* :class:`Fluid`          — a working fluid (water, air, crude oil, custom)
* :class:`Pipe`           — a circular pipe of given diameter, length, roughness
* :class:`PlaneWall`      — a flat single-layer wall for 1-D conduction
* :class:`LumpedBody`     — a well-mixed solid body cooling by convection

Unit convention
---------------
Everything internal to this module is **strict SI**:

===========================  =========================
Quantity                     Unit
===========================  =========================
Length, diameter, thickness  metre (m)
Mass density                 kilogram per cubic metre (kg/m^3)
Dynamic viscosity            pascal-second (Pa.s)
Volumetric flow rate         cubic metre per second (m^3/s)
Velocity                     metre per second (m/s)
Pressure                     pascal (Pa)
Temperature                  degree Celsius (deg C) *
Thermal conductivity         watt per metre-kelvin (W/m.K)
Heat transfer coefficient    watt per square metre-kelvin (W/m^2.K)
Specific heat capacity       joule per kilogram-kelvin (J/kg.K)
Time                         second (s)
===========================  =========================

\\* Temperature is carried in degrees Celsius because every expression in
which it appears here is a *temperature difference*, and a difference of
1 deg C is identical to a difference of 1 K.  This keeps the user interface
natural without introducing error.

The Streamlit pages present friendlier units (mm, cP, L/s, kPa, hours) and
convert at the boundary.  Conversion helpers live at the bottom of this file.

Author:  PE 262 Capstone submission
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Tuple

__all__ = [
    "EngineeringError",
    "Fluid",
    "Pipe",
    "PlaneWall",
    "LumpedBody",
    "FLUID_LIBRARY",
    "MATERIAL_LIBRARY",
    "ROUGHNESS_LIBRARY",
    "reynolds_number",
    "friction_factor",
    "colebrook_white",
    "swamee_jain",
    "flow_regime",
    "GRAVITY",
]

# ---------------------------------------------------------------------------
# Physical constants
# ---------------------------------------------------------------------------

GRAVITY: float = 9.80665
"""Standard acceleration due to gravity, m/s^2."""


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class EngineeringError(ValueError):
    """Raised when a physically impossible or numerically unusable input is given.

    Deriving from :class:`ValueError` means callers that only catch
    ``ValueError`` still behave sensibly, while callers that want to
    distinguish *our* validation failures from generic Python ones can catch
    :class:`EngineeringError` specifically.  The Streamlit pages catch this
    class and show the message to the user instead of crashing with a
    traceback.
    """


def _require_positive(value: float, name: str, unit: str = "") -> float:
    """Validate that ``value`` is a finite, strictly positive number.

    Parameters
    ----------
    value : float
        The number to check.  Anything that cannot be coerced with ``float()``
        is rejected.
    name : str
        Human-readable name of the quantity, used in the error message.
    unit : str, optional
        Unit string appended to the error message for clarity.

    Returns
    -------
    float
        The validated value, coerced to ``float``.

    Raises
    ------
    EngineeringError
        If the value is not a number, is not finite, or is <= 0.
    """
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise EngineeringError(f"{name} must be a number, got {value!r}.") from None
    if not math.isfinite(value):
        raise EngineeringError(f"{name} must be a finite number, got {value!r}.")
    if value <= 0:
        suffix = f" {unit}" if unit else ""
        raise EngineeringError(
            f"{name} must be greater than zero, got {value:g}{suffix}."
        )
    return value


def _require_non_negative(value: float, name: str, unit: str = "") -> float:
    """Validate that ``value`` is a finite number greater than or equal to zero.

    Used for quantities such as pipe roughness, where exactly zero is
    physically meaningful (a perfectly smooth pipe).

    Parameters
    ----------
    value : float
        The number to check.
    name : str
        Human-readable name of the quantity.
    unit : str, optional
        Unit string appended to the error message.

    Returns
    -------
    float
        The validated value as a ``float``.

    Raises
    ------
    EngineeringError
        If the value is not a finite number, or is negative.
    """
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise EngineeringError(f"{name} must be a number, got {value!r}.") from None
    if not math.isfinite(value):
        raise EngineeringError(f"{name} must be a finite number, got {value!r}.")
    if value < 0:
        suffix = f" {unit}" if unit else ""
        raise EngineeringError(
            f"{name} cannot be negative, got {value:g}{suffix}."
        )
    return value


# ---------------------------------------------------------------------------
# Fluid
# ---------------------------------------------------------------------------


@dataclass
class Fluid:
    """A Newtonian working fluid characterised by density and dynamic viscosity.

    Properties are treated as constant (incompressible, isothermal flow), which
    is the standard assumption for single-phase liquid pipeline hydraulics and
    is acceptable for gases at low Mach number and small pressure drop.

    Parameters
    ----------
    name : str
        Label for the fluid, e.g. ``"Water (20 deg C)"``.
    density : float
        Mass density rho, kg/m^3.  Must be > 0.
    viscosity : float
        Dynamic (absolute) viscosity mu, Pa.s.  Must be > 0.
    specific_heat : float, optional
        Specific heat capacity c_p, J/kg.K.  Not used by the hydraulic
        calculations but carried so the same object can be reused for thermal
        work.  Default 4184 (water).
    thermal_conductivity : float, optional
        Thermal conductivity k, W/m.K.  Default 0.6 (water).

    Raises
    ------
    EngineeringError
        If density or viscosity is not a positive finite number.

    Examples
    --------
    >>> water = Fluid("Water", 998.0, 1.002e-3)
    >>> round(water.kinematic_viscosity, 9)
    1.004e-06
    """

    name: str
    density: float
    viscosity: float
    specific_heat: float = 4184.0
    thermal_conductivity: float = 0.6

    def __post_init__(self) -> None:
        """Validate the fluid properties immediately after construction.

        Raises
        ------
        EngineeringError
            If any property is non-physical.
        """
        self.density = _require_positive(self.density, "Fluid density", "kg/m^3")
        self.viscosity = _require_positive(self.viscosity, "Fluid viscosity", "Pa.s")
        self.specific_heat = _require_positive(
            self.specific_heat, "Specific heat capacity", "J/kg.K"
        )
        self.thermal_conductivity = _require_positive(
            self.thermal_conductivity, "Thermal conductivity", "W/m.K"
        )
        if not str(self.name).strip():
            self.name = "Unnamed fluid"

    @property
    def kinematic_viscosity(self) -> float:
        """Kinematic viscosity nu = mu / rho, in m^2/s.

        Returns
        -------
        float
            Kinematic viscosity in square metres per second.
        """
        return self.viscosity / self.density

    def as_dict(self) -> Dict[str, float]:
        """Return the fluid properties as a plain dictionary.

        Useful for building a pandas DataFrame or writing a CSV row.

        Returns
        -------
        dict
            Keys: ``name``, ``density_kg_m3``, ``viscosity_Pa_s``,
            ``kinematic_viscosity_m2_s``, ``specific_heat_J_kgK``,
            ``thermal_conductivity_W_mK``.
        """
        return {
            "name": self.name,
            "density_kg_m3": self.density,
            "viscosity_Pa_s": self.viscosity,
            "kinematic_viscosity_m2_s": self.kinematic_viscosity,
            "specific_heat_J_kgK": self.specific_heat,
            "thermal_conductivity_W_mK": self.thermal_conductivity,
        }

    def __str__(self) -> str:
        """Return a short human-readable description of the fluid."""
        return (
            f"{self.name}: rho = {self.density:.1f} kg/m^3, "
            f"mu = {self.viscosity * 1000:.3f} cP"
        )


#: Reference fluid properties at roughly atmospheric pressure and 20 deg C.
#: Sources: Cengel & Cimbala, *Fluid Mechanics* (property tables, App. A);
#: crude oil is a representative medium-gravity (~32 deg API) crude.
FLUID_LIBRARY: Dict[str, Dict[str, float]] = {
    "Water (20 °C)": {
        "density": 998.2,
        "viscosity": 1.002e-3,
        "specific_heat": 4182.0,
        "thermal_conductivity": 0.598,
    },
    "Water (60 °C)": {
        "density": 983.2,
        "viscosity": 4.67e-4,
        "specific_heat": 4185.0,
        "thermal_conductivity": 0.654,
    },
    "Air (20 °C, 1 atm)": {
        "density": 1.204,
        "viscosity": 1.825e-5,
        "specific_heat": 1005.0,
        "thermal_conductivity": 0.0257,
    },
    "Crude oil (medium, 20 °C)": {
        "density": 856.0,
        "viscosity": 0.0225,
        "specific_heat": 2000.0,
        "thermal_conductivity": 0.14,
    },
    "Natural gas (20 °C, 1 atm)": {
        "density": 0.717,
        "viscosity": 1.10e-5,
        "specific_heat": 2220.0,
        "thermal_conductivity": 0.033,
    },
    "Drilling mud (typical WBM)": {
        "density": 1200.0,
        "viscosity": 0.035,
        "specific_heat": 3500.0,
        "thermal_conductivity": 0.9,
    },
}

#: Typical absolute roughness values, in metres.
#: Source: Moody (1944) / Cengel & Cimbala Table 8-2.
ROUGHNESS_LIBRARY: Dict[str, float] = {
    "Drawn tubing / glass (smooth)": 1.5e-6,
    "Commercial steel": 4.5e-5,
    "Galvanised iron": 1.5e-4,
    "Cast iron": 2.6e-4,
    "Concrete (smooth)": 3.0e-4,
    "Riveted steel": 3.0e-3,
    "Custom": 4.5e-5,
}

#: Thermal conductivity, density and specific heat of common wall/body
#: materials.  ``k`` in W/m.K, ``rho`` in kg/m^3, ``cp`` in J/kg.K.
MATERIAL_LIBRARY: Dict[str, Dict[str, float]] = {
    "Carbon steel": {"k": 43.0, "rho": 7850.0, "cp": 470.0},
    "Stainless steel 304": {"k": 14.9, "rho": 7900.0, "cp": 477.0},
    "Copper": {"k": 401.0, "rho": 8933.0, "cp": 385.0},
    "Aluminium": {"k": 237.0, "rho": 2702.0, "cp": 903.0},
    "Concrete": {"k": 1.4, "rho": 2300.0, "cp": 880.0},
    "Fireclay brick": {"k": 1.0, "rho": 2000.0, "cp": 960.0},
    "Fibreglass insulation": {"k": 0.043, "rho": 32.0, "cp": 835.0},
    "Sandstone (reservoir rock)": {"k": 2.9, "rho": 2650.0, "cp": 920.0},
    "Custom": {"k": 45.0, "rho": 7800.0, "cp": 480.0},
}


# ---------------------------------------------------------------------------
# Friction factor correlations
# ---------------------------------------------------------------------------


def reynolds_number(density: float, velocity: float, diameter: float,
                    viscosity: float) -> float:
    """Compute the pipe Reynolds number Re = rho * V * D / mu.

    The Reynolds number is the ratio of inertial to viscous forces and is the
    single parameter that determines whether pipe flow is laminar, transitional
    or turbulent.

    Parameters
    ----------
    density : float
        Fluid density rho, kg/m^3.  Must be > 0.
    velocity : float
        Mean (bulk) velocity V, m/s.  May be zero, in which case Re = 0.
    diameter : float
        Internal pipe diameter D, m.  Must be > 0.
    viscosity : float
        Dynamic viscosity mu, Pa.s.  Must be > 0.

    Returns
    -------
    float
        Dimensionless Reynolds number.  Always >= 0 (the magnitude of the
        velocity is used, so reverse flow gives the same Re).

    Raises
    ------
    EngineeringError
        If density, diameter or viscosity is not positive.

    Examples
    --------
    >>> round(reynolds_number(1000.0, 2.0, 0.05, 1.0e-3))
    100000
    """
    density = _require_positive(density, "Density", "kg/m^3")
    diameter = _require_positive(diameter, "Diameter", "m")
    viscosity = _require_positive(viscosity, "Viscosity", "Pa.s")
    velocity = _require_non_negative(abs(float(velocity)), "Velocity", "m/s")
    return density * velocity * diameter / viscosity


def flow_regime(reynolds: float) -> str:
    """Classify a flow regime from the Reynolds number.

    The conventional pipe-flow boundaries are used: laminar below 2300,
    fully turbulent above 4000, transitional in between.  The transitional band
    is genuinely unpredictable in reality, which is why it is flagged rather
    than silently correlated.

    Parameters
    ----------
    reynolds : float
        Reynolds number.  Must be >= 0.

    Returns
    -------
    str
        One of ``"No flow"``, ``"Laminar"``, ``"Transitional"``,
        ``"Turbulent"``.
    """
    reynolds = _require_non_negative(reynolds, "Reynolds number")
    if reynolds == 0:
        return "No flow"
    if reynolds < 2300:
        return "Laminar"
    if reynolds < 4000:
        return "Transitional"
    return "Turbulent"


def colebrook_white(reynolds: float, relative_roughness: float,
                    tolerance: float = 1e-12, max_iterations: int = 100) -> float:
    """Solve the Colebrook-White equation for the Darcy friction factor.

    The Colebrook-White equation is implicit in ``f``::

        1 / sqrt(f) = -2 * log10( eps/(3.7 D) + 2.51 / (Re sqrt(f)) )

    It is solved here by fixed-point iteration on ``x = 1/sqrt(f)``, which
    converges monotonically and very quickly (typically 4-6 iterations to
    machine precision) because the right-hand side is a slowly varying
    logarithm.  The Swamee-Jain explicit approximation supplies the initial
    guess, which cuts the iteration count roughly in half.

    Parameters
    ----------
    reynolds : float
        Reynolds number.  Must be > 0.  For Re < 2300 the caller should use
        the laminar solution instead; this function does not check the regime.
    relative_roughness : float
        Relative roughness eps/D, dimensionless.  Must be >= 0.
    tolerance : float, optional
        Convergence tolerance on ``x = 1/sqrt(f)``.  Default 1e-12.
    max_iterations : int, optional
        Iteration cap.  Default 100.  Reaching the cap raises an error rather
        than returning a half-converged value.

    Returns
    -------
    float
        Darcy-Weisbach friction factor ``f`` (dimensionless).  Note this is
        the *Darcy* factor; the Fanning factor is one quarter of this.

    Raises
    ------
    EngineeringError
        If inputs are non-physical, or if the iteration fails to converge.

    Examples
    --------
    >>> round(colebrook_white(1e5, 0.0), 4)   # smooth pipe
    0.018
    """
    reynolds = _require_positive(reynolds, "Reynolds number")
    relative_roughness = _require_non_negative(
        relative_roughness, "Relative roughness"
    )

    # Initial guess from the Swamee-Jain explicit fit.
    f_guess = swamee_jain(reynolds, relative_roughness)
    x = 1.0 / math.sqrt(f_guess)

    for _ in range(max_iterations):
        x_new = -2.0 * math.log10(
            relative_roughness / 3.7 + 2.51 * x / reynolds
        )
        if abs(x_new - x) < tolerance:
            x = x_new
            break
        x = x_new
    else:
        raise EngineeringError(
            "Colebrook-White iteration failed to converge for "
            f"Re = {reynolds:g}, eps/D = {relative_roughness:g}."
        )

    if x <= 0:
        raise EngineeringError(
            "Colebrook-White produced a non-physical friction factor for "
            f"Re = {reynolds:g}, eps/D = {relative_roughness:g}."
        )
    return 1.0 / (x * x)


def swamee_jain(reynolds: float, relative_roughness: float) -> float:
    """Explicit Swamee-Jain approximation to the Darcy friction factor.

    ::

        f = 0.25 / [ log10( eps/(3.7 D) + 5.74 / Re^0.9 ) ]^2

    Valid for 5e3 <= Re <= 1e8 and 1e-6 <= eps/D <= 1e-2, where it agrees with
    Colebrook-White to within about 1 %.  It is used here as the starting guess
    for the iterative solution and is exposed publicly so the two can be
    compared in the app.

    Parameters
    ----------
    reynolds : float
        Reynolds number.  Must be > 0.
    relative_roughness : float
        Relative roughness eps/D.  Must be >= 0.

    Returns
    -------
    float
        Approximate Darcy friction factor.

    Raises
    ------
    EngineeringError
        If inputs are non-physical or the correlation argument degenerates.
    """
    reynolds = _require_positive(reynolds, "Reynolds number")
    relative_roughness = _require_non_negative(
        relative_roughness, "Relative roughness"
    )
    argument = relative_roughness / 3.7 + 5.74 / reynolds ** 0.9
    if argument <= 0:
        raise EngineeringError(
            "Swamee-Jain argument is non-positive; check Re and roughness."
        )
    denominator = math.log10(argument)
    if denominator == 0:
        raise EngineeringError(
            "Swamee-Jain correlation is singular for these inputs."
        )
    return 0.25 / (denominator ** 2)


def friction_factor(reynolds: float, relative_roughness: float = 0.0,
                    method: str = "colebrook") -> float:
    """Return the Darcy friction factor appropriate to the flow regime.

    Regime handling
    ---------------
    * ``Re = 0``  -> ``f = 0`` (no flow, no friction).
    * ``Re < 2300``  -> exact laminar (Hagen-Poiseuille) result ``f = 64 / Re``.
      Roughness has no effect in laminar flow.
    * ``Re >= 2300`` -> turbulent correlation.  The transitional band
      (2300-4000) is correlated with the turbulent expression, which is the
      usual engineering compromise; the app warns the user when operating
      there because the true value is not reliably predictable.

    Parameters
    ----------
    reynolds : float
        Reynolds number.  Must be >= 0.
    relative_roughness : float, optional
        Relative roughness eps/D.  Default 0 (hydraulically smooth).
    method : str, optional
        ``"colebrook"`` (default, iterative and accurate) or ``"swamee-jain"``
        (explicit approximation).  Case-insensitive; underscores and hyphens
        are interchangeable.

    Returns
    -------
    float
        Darcy friction factor.

    Raises
    ------
    EngineeringError
        If inputs are non-physical or ``method`` is unrecognised.

    Examples
    --------
    >>> round(friction_factor(1000), 4)      # laminar: 64/1000
    0.064
    """
    reynolds = _require_non_negative(reynolds, "Reynolds number")
    relative_roughness = _require_non_negative(
        relative_roughness, "Relative roughness"
    )
    if reynolds == 0:
        return 0.0
    if reynolds < 2300:
        return 64.0 / reynolds

    key = str(method).strip().lower().replace("_", "-")
    if key in ("colebrook", "colebrook-white"):
        return colebrook_white(reynolds, relative_roughness)
    if key in ("swamee-jain", "swameejain", "explicit"):
        return swamee_jain(reynolds, relative_roughness)
    raise EngineeringError(
        f"Unknown friction-factor method {method!r}. "
        "Use 'colebrook' or 'swamee-jain'."
    )


# ---------------------------------------------------------------------------
# Pipe
# ---------------------------------------------------------------------------


@dataclass
class Pipe:
    """A straight circular pipe of fixed diameter, length and wall roughness.

    Parameters
    ----------
    diameter : float
        Internal diameter D, m.  Must be > 0.
    length : float
        Pipe length L, m.  Must be > 0.
    roughness : float, optional
        Absolute wall roughness eps, m.  Must be >= 0.  Default 4.5e-5
        (commercial steel).
    elevation_change : float, optional
        Rise in elevation from inlet to outlet dz, m.  Positive means the
        outlet is *above* the inlet, which adds static head to the required
        pressure.  Default 0.
    minor_loss_k : float, optional
        Sum of minor (fitting) loss coefficients ``sum(K)``, dimensionless.
        Bends, valves and entrances are lumped into this single number.
        Default 0.
    label : str, optional
        Free-text name for the pipe segment.

    Raises
    ------
    EngineeringError
        If any dimension is non-physical.

    Examples
    --------
    >>> p = Pipe(diameter=0.1, length=100.0)
    >>> round(p.area, 6)
    0.007854
    """

    diameter: float
    length: float
    roughness: float = 4.5e-5
    elevation_change: float = 0.0
    minor_loss_k: float = 0.0
    label: str = "Pipe segment"

    def __post_init__(self) -> None:
        """Validate the pipe geometry immediately after construction.

        Raises
        ------
        EngineeringError
            If the diameter or length is not positive, if the roughness is
            negative, or if the roughness exceeds the pipe diameter (which
            would be geometrically impossible).
        """
        self.diameter = _require_positive(self.diameter, "Pipe diameter", "m")
        self.length = _require_positive(self.length, "Pipe length", "m")
        self.roughness = _require_non_negative(self.roughness, "Pipe roughness", "m")
        self.minor_loss_k = _require_non_negative(
            self.minor_loss_k, "Minor loss coefficient"
        )
        try:
            self.elevation_change = float(self.elevation_change)
        except (TypeError, ValueError):
            raise EngineeringError(
                f"Elevation change must be a number, got {self.elevation_change!r}."
            ) from None
        if not math.isfinite(self.elevation_change):
            raise EngineeringError("Elevation change must be a finite number.")
        if self.roughness >= self.diameter:
            raise EngineeringError(
                f"Roughness ({self.roughness:g} m) cannot be greater than or equal "
                f"to the pipe diameter ({self.diameter:g} m)."
            )

    # -- geometry -----------------------------------------------------------

    @property
    def area(self) -> float:
        """Internal cross-sectional flow area A = pi D^2 / 4, in m^2."""
        return math.pi * self.diameter ** 2 / 4.0

    @property
    def relative_roughness(self) -> float:
        """Relative roughness eps/D, dimensionless."""
        return self.roughness / self.diameter

    @property
    def volume(self) -> float:
        """Internal volume of the pipe, in m^3 (useful for hold-up/inventory)."""
        return self.area * self.length

    # -- hydraulics ---------------------------------------------------------

    def velocity(self, flow_rate: float) -> float:
        """Mean velocity from volumetric flow rate, V = Q / A.

        Parameters
        ----------
        flow_rate : float
            Volumetric flow rate Q, m^3/s.  Must be >= 0.

        Returns
        -------
        float
            Bulk mean velocity, m/s.

        Raises
        ------
        EngineeringError
            If ``flow_rate`` is negative or not a finite number.
        """
        flow_rate = _require_non_negative(flow_rate, "Flow rate", "m^3/s")
        return flow_rate / self.area

    def reynolds(self, fluid: "Fluid", flow_rate: float) -> float:
        """Reynolds number for a given fluid and volumetric flow rate.

        Parameters
        ----------
        fluid : Fluid
            The working fluid.
        flow_rate : float
            Volumetric flow rate Q, m^3/s.

        Returns
        -------
        float
            Reynolds number, dimensionless.

        Raises
        ------
        EngineeringError
            If ``fluid`` is not a :class:`Fluid` or the flow rate is invalid.
        """
        if not isinstance(fluid, Fluid):
            raise EngineeringError("fluid must be a Fluid instance.")
        return reynolds_number(
            fluid.density, self.velocity(flow_rate), self.diameter, fluid.viscosity
        )

    def friction_factor(self, fluid: "Fluid", flow_rate: float,
                        method: str = "colebrook") -> float:
        """Darcy friction factor for the given operating point.

        Parameters
        ----------
        fluid : Fluid
            The working fluid.
        flow_rate : float
            Volumetric flow rate Q, m^3/s.
        method : str, optional
            Correlation to use for turbulent flow.  See :func:`friction_factor`.

        Returns
        -------
        float
            Darcy friction factor, dimensionless.
        """
        return friction_factor(
            self.reynolds(fluid, flow_rate), self.relative_roughness, method
        )

    def pressure_drop(self, fluid: "Fluid", flow_rate: float,
                      method: str = "colebrook",
                      include_minor: bool = True,
                      include_elevation: bool = True) -> float:
        """Total pressure drop across the pipe using Darcy-Weisbach.

        The full expression evaluated is::

            dP = [ f * (L/D) + sum(K) ] * (rho V^2 / 2)  +  rho * g * dz

        The first bracket is the frictional (major) loss plus the minor losses
        from fittings; the second term is the static head change.  A negative
        result is possible and physically meaningful: a pipe running steeply
        downhill can gain pressure along its length.

        Parameters
        ----------
        fluid : Fluid
            The working fluid.
        flow_rate : float
            Volumetric flow rate Q, m^3/s.  Must be >= 0.
        method : str, optional
            Friction-factor correlation.  Default ``"colebrook"``.
        include_minor : bool, optional
            Include the ``sum(K)`` fitting losses.  Default True.
        include_elevation : bool, optional
            Include the ``rho g dz`` static term.  Default True.

        Returns
        -------
        float
            Pressure drop in pascals (Pa).  Positive means pressure is lost
            in the direction of flow.

        Examples
        --------
        >>> water = Fluid("Water", 998.0, 1.002e-3)
        >>> pipe = Pipe(diameter=0.1, length=100.0, roughness=4.5e-5)
        >>> dp = pipe.pressure_drop(water, 0.02)
        >>> round(dp / 1000, 1)          # kPa over 100 m
        58.8
        """
        velocity = self.velocity(flow_rate)
        dynamic_pressure = 0.5 * fluid.density * velocity ** 2

        f = self.friction_factor(fluid, flow_rate, method)
        loss_coefficient = f * self.length / self.diameter
        if include_minor:
            loss_coefficient += self.minor_loss_k

        drop = loss_coefficient * dynamic_pressure
        if include_elevation:
            drop += fluid.density * GRAVITY * self.elevation_change
        return drop

    def head_loss(self, fluid: "Fluid", flow_rate: float,
                  method: str = "colebrook") -> float:
        """Frictional head loss expressed as a height of fluid column.

        ``h_L = dP / (rho g)``.  Only the friction and minor-loss terms are
        included — the elevation change is excluded, since head loss is by
        definition the *irreversible* portion.

        Parameters
        ----------
        fluid : Fluid
            The working fluid.
        flow_rate : float
            Volumetric flow rate Q, m^3/s.
        method : str, optional
            Friction-factor correlation.

        Returns
        -------
        float
            Head loss in metres of the flowing fluid.
        """
        drop = self.pressure_drop(
            fluid, flow_rate, method, include_minor=True, include_elevation=False
        )
        return drop / (fluid.density * GRAVITY)

    def wall_shear_stress(self, fluid: "Fluid", flow_rate: float,
                          method: str = "colebrook") -> float:
        """Shear stress at the pipe wall, tau_w = f * rho * V^2 / 8, in Pa.

        Wall shear stress governs erosion and the onset of sand production,
        so it is a quantity petroleum engineers care about directly.

        Parameters
        ----------
        fluid : Fluid
            The working fluid.
        flow_rate : float
            Volumetric flow rate Q, m^3/s.
        method : str, optional
            Friction-factor correlation.

        Returns
        -------
        float
            Wall shear stress in pascals.
        """
        f = self.friction_factor(fluid, flow_rate, method)
        velocity = self.velocity(flow_rate)
        return f * fluid.density * velocity ** 2 / 8.0

    def pumping_power(self, fluid: "Fluid", flow_rate: float,
                      efficiency: float = 1.0, method: str = "colebrook") -> float:
        """Shaft power required to drive the flow, in watts.

        ``P = Q * dP / eta``.  With ``efficiency = 1`` this is the *hydraulic*
        power delivered to the fluid; with a realistic pump efficiency it is
        the shaft power the driver must supply.

        Parameters
        ----------
        fluid : Fluid
            The working fluid.
        flow_rate : float
            Volumetric flow rate Q, m^3/s.
        efficiency : float, optional
            Pump/driver efficiency eta, in (0, 1].  Default 1.0.
        method : str, optional
            Friction-factor correlation.

        Returns
        -------
        float
            Required power in watts.

        Raises
        ------
        EngineeringError
            If the efficiency is outside (0, 1].
        """
        efficiency = _require_positive(efficiency, "Pump efficiency")
        if efficiency > 1.0:
            raise EngineeringError(
                f"Pump efficiency cannot exceed 1.0, got {efficiency:g}."
            )
        drop = self.pressure_drop(fluid, flow_rate, method)
        return flow_rate * drop / efficiency

    def analyse(self, fluid: "Fluid", flow_rate: float,
                method: str = "colebrook") -> Dict[str, float]:
        """Run every hydraulic calculation for one operating point.

        This is the single call the Streamlit page makes, so that the page
        never has to know the order in which quantities depend on each other.

        Parameters
        ----------
        fluid : Fluid
            The working fluid.
        flow_rate : float
            Volumetric flow rate Q, m^3/s.
        method : str, optional
            Friction-factor correlation.

        Returns
        -------
        dict
            Keys (all SI unless the name says otherwise): ``flow_rate_m3_s``,
            ``velocity_m_s``, ``reynolds``, ``regime``, ``relative_roughness``,
            ``friction_factor``, ``pressure_drop_Pa``, ``pressure_drop_kPa``,
            ``pressure_drop_bar``, ``head_loss_m``, ``wall_shear_Pa``,
            ``hydraulic_power_W``, ``mass_flow_kg_s``.
        """
        velocity = self.velocity(flow_rate)
        re = self.reynolds(fluid, flow_rate)
        f = friction_factor(re, self.relative_roughness, method)
        drop = self.pressure_drop(fluid, flow_rate, method)
        return {
            "flow_rate_m3_s": flow_rate,
            "velocity_m_s": velocity,
            "reynolds": re,
            "regime": flow_regime(re),
            "relative_roughness": self.relative_roughness,
            "friction_factor": f,
            "pressure_drop_Pa": drop,
            "pressure_drop_kPa": drop / 1e3,
            "pressure_drop_bar": drop / 1e5,
            "head_loss_m": self.head_loss(fluid, flow_rate, method),
            "wall_shear_Pa": self.wall_shear_stress(fluid, flow_rate, method),
            "hydraulic_power_W": flow_rate * drop,
            "mass_flow_kg_s": flow_rate * fluid.density,
        }

    def sweep_flow_rate(self, fluid: "Fluid", flow_rates: Iterable[float],
                        method: str = "colebrook") -> List[Dict[str, float]]:
        """Analyse a whole range of flow rates in one call.

        Used to build the pressure-drop-versus-flow-rate curve.  Any individual
        operating point that fails validation is skipped rather than aborting
        the whole sweep, so one bad value cannot blank the plot.

        Parameters
        ----------
        fluid : Fluid
            The working fluid.
        flow_rates : iterable of float
            Volumetric flow rates to evaluate, m^3/s.
        method : str, optional
            Friction-factor correlation.

        Returns
        -------
        list of dict
            One :meth:`analyse` dictionary per successfully evaluated point,
            in input order.
        """
        results: List[Dict[str, float]] = []
        for q in flow_rates:
            try:
                results.append(self.analyse(fluid, q, method))
            except EngineeringError:
                continue
        return results

    def __str__(self) -> str:
        """Return a short human-readable description of the pipe."""
        return (
            f"{self.label}: D = {self.diameter * 1000:.1f} mm, "
            f"L = {self.length:.1f} m, eps/D = {self.relative_roughness:.2e}"
        )


# ---------------------------------------------------------------------------
# Heat transfer — conduction through a plane wall
# ---------------------------------------------------------------------------


@dataclass
class PlaneWall:
    """A single-layer flat wall conducting heat in one dimension, at steady state.

    Fourier's law for a plane wall of constant conductivity gives a linear
    temperature profile and a heat flow of::

        Q = k * A * (T_hot - T_cold) / L

    Parameters
    ----------
    thickness : float
        Wall thickness L, m.  Must be > 0.
    area : float
        Cross-sectional area normal to the heat flow A, m^2.  Must be > 0.
    conductivity : float
        Thermal conductivity k, W/m.K.  Must be > 0.
    material : str, optional
        Label for the wall material.

    Raises
    ------
    EngineeringError
        If any dimension or property is non-physical.

    Examples
    --------
    >>> wall = PlaneWall(thickness=0.2, area=15.0, conductivity=1.4)
    >>> round(wall.heat_flow(25.0, 5.0), 1)
    2100.0
    """

    thickness: float
    area: float
    conductivity: float
    material: str = "Wall"

    def __post_init__(self) -> None:
        """Validate the wall geometry and material property after construction.

        Raises
        ------
        EngineeringError
            If thickness, area or conductivity is not positive.
        """
        self.thickness = _require_positive(self.thickness, "Wall thickness", "m")
        self.area = _require_positive(self.area, "Wall area", "m^2")
        self.conductivity = _require_positive(
            self.conductivity, "Thermal conductivity", "W/m.K"
        )

    @property
    def thermal_resistance(self) -> float:
        """Conductive thermal resistance R = L / (k A), in K/W.

        Thermal resistance lets conduction problems be solved with the same
        series/parallel rules as an electrical circuit, with temperature
        difference playing the role of voltage and heat flow the role of
        current.

        Returns
        -------
        float
            Thermal resistance in kelvin per watt.
        """
        return self.thickness / (self.conductivity * self.area)

    def heat_flow(self, hot_temperature: float, cold_temperature: float) -> float:
        """Steady-state heat flow through the wall, in watts.

        Parameters
        ----------
        hot_temperature : float
            Temperature of the hot face, deg C.
        cold_temperature : float
            Temperature of the cold face, deg C.

        Returns
        -------
        float
            Heat flow Q in watts, positive in the direction hot -> cold.  A
            negative value simply means the "cold" face is actually hotter.

        Raises
        ------
        EngineeringError
            If either temperature is not a finite number.
        """
        delta = _finite(hot_temperature, "Hot-face temperature") - _finite(
            cold_temperature, "Cold-face temperature"
        )
        return self.conductivity * self.area * delta / self.thickness

    def heat_flux(self, hot_temperature: float, cold_temperature: float) -> float:
        """Heat flow per unit area, q'' = Q / A, in W/m^2.

        Parameters
        ----------
        hot_temperature : float
            Hot-face temperature, deg C.
        cold_temperature : float
            Cold-face temperature, deg C.

        Returns
        -------
        float
            Heat flux in watts per square metre.
        """
        return self.heat_flow(hot_temperature, cold_temperature) / self.area

    def temperature_profile(self, hot_temperature: float, cold_temperature: float,
                            points: int = 50) -> Tuple[List[float], List[float]]:
        """Temperature as a function of depth into the wall.

        For a single layer of constant ``k`` at steady state with no internal
        generation, the profile is exactly linear.  Returning it explicitly
        makes that result visible to the user rather than merely asserted.

        Parameters
        ----------
        hot_temperature : float
            Hot-face temperature, deg C (at x = 0).
        cold_temperature : float
            Cold-face temperature, deg C (at x = L).
        points : int, optional
            Number of sample points.  Must be >= 2.  Default 50.

        Returns
        -------
        tuple of (list, list)
            ``(positions_m, temperatures_C)``.

        Raises
        ------
        EngineeringError
            If ``points`` is less than 2.
        """
        if int(points) < 2:
            raise EngineeringError("Need at least 2 points for a profile.")
        points = int(points)
        hot = _finite(hot_temperature, "Hot-face temperature")
        cold = _finite(cold_temperature, "Cold-face temperature")
        positions = [self.thickness * i / (points - 1) for i in range(points)]
        temperatures = [
            hot + (cold - hot) * (x / self.thickness) for x in positions
        ]
        return positions, temperatures

    def __str__(self) -> str:
        """Return a short human-readable description of the wall."""
        return (
            f"{self.material} wall: L = {self.thickness * 1000:.0f} mm, "
            f"A = {self.area:.2f} m^2, k = {self.conductivity:.3g} W/m.K"
        )


# ---------------------------------------------------------------------------
# Heat transfer — Newton's law of cooling (lumped capacitance)
# ---------------------------------------------------------------------------


@dataclass
class LumpedBody:
    """A solid body cooling (or heating) by convection, treated as isothermal.

    The *lumped capacitance* model assumes the body's internal conduction is
    fast compared with the surface convection, so the whole body sits at one
    uniform temperature that varies only with time.  An energy balance then
    gives Newton's law of cooling::

        rho V c_p dT/dt = -h A_s (T - T_inf)

    whose analytical solution is a decaying exponential::

        T(t) = T_inf + (T_0 - T_inf) * exp(-t / tau),   tau = rho V c_p / (h A_s)

    The assumption is valid when the Biot number ``Bi = h L_c / k`` is below
    about 0.1 (``L_c = V / A_s``).  :attr:`biot_number` reports this so the
    user can check whether the model actually applies to their case — which is
    the difference between a calculator and an engineering tool.

    Parameters
    ----------
    volume : float
        Body volume V, m^3.  Must be > 0.
    surface_area : float
        Convecting surface area A_s, m^2.  Must be > 0.
    density : float
        Density rho, kg/m^3.  Must be > 0.
    specific_heat : float
        Specific heat capacity c_p, J/kg.K.  Must be > 0.
    heat_transfer_coefficient : float
        Convective coefficient h, W/m^2.K.  Must be > 0.
    conductivity : float, optional
        Thermal conductivity k, W/m.K, used only for the Biot number check.
        Default 45.0 (mild steel).
    material : str, optional
        Label for the material.

    Raises
    ------
    EngineeringError
        If any property is non-physical.

    Examples
    --------
    >>> body = LumpedBody(volume=1e-3, surface_area=6e-2, density=7850,
    ...                   specific_heat=470, heat_transfer_coefficient=25)
    >>> round(body.time_constant)
    2460
    """

    volume: float
    surface_area: float
    density: float
    specific_heat: float
    heat_transfer_coefficient: float
    conductivity: float = 45.0
    material: str = "Solid body"

    def __post_init__(self) -> None:
        """Validate all thermophysical properties after construction.

        Raises
        ------
        EngineeringError
            If any property is not a positive finite number.
        """
        self.volume = _require_positive(self.volume, "Volume", "m^3")
        self.surface_area = _require_positive(
            self.surface_area, "Surface area", "m^2"
        )
        self.density = _require_positive(self.density, "Density", "kg/m^3")
        self.specific_heat = _require_positive(
            self.specific_heat, "Specific heat capacity", "J/kg.K"
        )
        self.heat_transfer_coefficient = _require_positive(
            self.heat_transfer_coefficient, "Heat transfer coefficient", "W/m^2.K"
        )
        self.conductivity = _require_positive(
            self.conductivity, "Thermal conductivity", "W/m.K"
        )

    @property
    def mass(self) -> float:
        """Mass of the body, m = rho V, in kg."""
        return self.density * self.volume

    @property
    def thermal_capacitance(self) -> float:
        """Total heat capacity, C = rho V c_p, in J/K.

        This is the energy required to raise the whole body by one kelvin.
        """
        return self.density * self.volume * self.specific_heat

    @property
    def time_constant(self) -> float:
        """Thermal time constant tau = rho V c_p / (h A_s), in seconds.

        After one time constant the body has closed 63.2 % of the initial
        temperature gap to ambient; after roughly five it is thermally
        settled for practical purposes.
        """
        return self.thermal_capacitance / (
            self.heat_transfer_coefficient * self.surface_area
        )

    @property
    def characteristic_length(self) -> float:
        """Characteristic length L_c = V / A_s, in m."""
        return self.volume / self.surface_area

    @property
    def biot_number(self) -> float:
        """Biot number Bi = h L_c / k, dimensionless.

        The ratio of internal conduction resistance to surface convection
        resistance.  The lumped model is accurate to within about 5 % when
        ``Bi <= 0.1``; above that a temperature gradient develops inside the
        body and a full transient conduction solution is needed.
        """
        return (
            self.heat_transfer_coefficient
            * self.characteristic_length
            / self.conductivity
        )

    @property
    def is_lumped_valid(self) -> bool:
        """``True`` when ``Bi <= 0.1`` and the lumped assumption is defensible."""
        return self.biot_number <= 0.1

    def temperature_at(self, time: float, initial_temperature: float,
                       ambient_temperature: float) -> float:
        """Body temperature after a given elapsed time, in deg C.

        Evaluates ``T(t) = T_inf + (T_0 - T_inf) exp(-t / tau)``.

        Parameters
        ----------
        time : float
            Elapsed time t, s.  Must be >= 0.
        initial_temperature : float
            Body temperature at t = 0, deg C.
        ambient_temperature : float
            Surrounding fluid temperature T_inf, deg C, assumed constant.

        Returns
        -------
        float
            Body temperature at time ``t``, deg C.

        Raises
        ------
        EngineeringError
            If ``time`` is negative or any temperature is not finite.
        """
        time = _require_non_negative(time, "Time", "s")
        t0 = _finite(initial_temperature, "Initial temperature")
        t_inf = _finite(ambient_temperature, "Ambient temperature")
        return t_inf + (t0 - t_inf) * math.exp(-time / self.time_constant)

    def time_to_temperature(self, initial_temperature: float,
                            target_temperature: float,
                            ambient_temperature: float) -> float:
        """Time required to reach a target temperature, in seconds.

        Inverting the cooling law gives::

            t = -tau * ln( (T_target - T_inf) / (T_0 - T_inf) )

        Because the exponential only *approaches* ambient asymptotically, a
        target at or beyond ambient is unreachable in finite time.  Rather than
        returning ``inf`` silently, this raises a descriptive error, so the
        user learns *why* their request is impossible.

        Parameters
        ----------
        initial_temperature : float
            Starting body temperature T_0, deg C.
        target_temperature : float
            Desired body temperature T_target, deg C.
        ambient_temperature : float
            Surrounding fluid temperature T_inf, deg C.

        Returns
        -------
        float
            Time in seconds.  Returns 0.0 if the target equals the start.

        Raises
        ------
        EngineeringError
            If the initial and ambient temperatures are equal (nothing drives
            the process), or if the target lies at or beyond ambient, or on
            the wrong side of the starting temperature.

        Examples
        --------
        >>> body = LumpedBody(1e-3, 6e-2, 7850, 470, 25)
        >>> t = body.time_to_temperature(200.0, 100.0, 20.0)
        >>> round(t)
        1995
        """
        t0 = _finite(initial_temperature, "Initial temperature")
        target = _finite(target_temperature, "Target temperature")
        t_inf = _finite(ambient_temperature, "Ambient temperature")

        driving = t0 - t_inf
        remaining = target - t_inf

        if math.isclose(t0, target, abs_tol=1e-12):
            return 0.0
        if math.isclose(driving, 0.0, abs_tol=1e-12):
            raise EngineeringError(
                "The body already sits at the ambient temperature "
                f"({t_inf:g} °C), so its temperature will never change."
            )
        if math.isclose(remaining, 0.0, abs_tol=1e-12):
            raise EngineeringError(
                f"The target ({target:g} °C) equals the ambient temperature. "
                "Newton's law of cooling approaches ambient asymptotically, so "
                "this is only reached after infinite time. Pick a target a "
                "little short of ambient."
            )
        if remaining / driving <= 0:
            raise EngineeringError(
                f"The target ({target:g} °C) is on the far side of ambient "
                f"({t_inf:g} °C) from the start ({t0:g} °C). The body can only "
                "move toward ambient, never past it."
            )
        if abs(remaining) > abs(driving):
            direction = "cool" if driving > 0 else "warm"
            raise EngineeringError(
                f"The body starts at {t0:g} °C and can only {direction} toward "
                f"{t_inf:g} °C, so it will never reach {target:g} °C."
            )
        return -self.time_constant * math.log(remaining / driving)

    def cooling_curve(self, initial_temperature: float,
                      ambient_temperature: float,
                      duration: float,
                      points: int = 200) -> Tuple[List[float], List[float]]:
        """Sample the cooling curve over a time window.

        Parameters
        ----------
        initial_temperature : float
            Body temperature at t = 0, deg C.
        ambient_temperature : float
            Ambient temperature, deg C.
        duration : float
            Total time window to plot, s.  Must be > 0.
        points : int, optional
            Number of samples.  Must be >= 2.  Default 200.

        Returns
        -------
        tuple of (list, list)
            ``(times_s, temperatures_C)``.

        Raises
        ------
        EngineeringError
            If ``duration`` is not positive or ``points`` is below 2.
        """
        duration = _require_positive(duration, "Duration", "s")
        if int(points) < 2:
            raise EngineeringError("Need at least 2 points for a cooling curve.")
        points = int(points)
        times = [duration * i / (points - 1) for i in range(points)]
        temperatures = [
            self.temperature_at(t, initial_temperature, ambient_temperature)
            for t in times
        ]
        return times, temperatures

    def instantaneous_heat_rate(self, temperature: float,
                                ambient_temperature: float) -> float:
        """Convective heat loss at a given body temperature, in watts.

        ``Q = h A_s (T - T_inf)``.  Positive means the body is losing heat.

        Parameters
        ----------
        temperature : float
            Current body temperature, deg C.
        ambient_temperature : float
            Ambient temperature, deg C.

        Returns
        -------
        float
            Heat transfer rate in watts.
        """
        delta = _finite(temperature, "Body temperature") - _finite(
            ambient_temperature, "Ambient temperature"
        )
        return self.heat_transfer_coefficient * self.surface_area * delta

    def energy_released(self, initial_temperature: float,
                        final_temperature: float) -> float:
        """Total heat given up between two body temperatures, in joules.

        ``E = rho V c_p (T_0 - T_final)``.

        Parameters
        ----------
        initial_temperature : float
            Starting temperature, deg C.
        final_temperature : float
            Ending temperature, deg C.

        Returns
        -------
        float
            Energy released in joules (positive when cooling).
        """
        delta = _finite(initial_temperature, "Initial temperature") - _finite(
            final_temperature, "Final temperature"
        )
        return self.thermal_capacitance * delta

    def __str__(self) -> str:
        """Return a short human-readable description of the body."""
        return (
            f"{self.material}: m = {self.mass:.2f} kg, "
            f"tau = {self.time_constant / 60:.1f} min, Bi = {self.biot_number:.3f}"
        )


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _finite(value: float, name: str) -> float:
    """Validate that ``value`` is a finite number of any sign.

    Temperatures may legitimately be negative, so they cannot use
    :func:`_require_positive`; this checks only for finiteness.

    Parameters
    ----------
    value : float
        The number to check.
    name : str
        Human-readable name used in the error message.

    Returns
    -------
    float
        The validated value as a ``float``.

    Raises
    ------
    EngineeringError
        If the value is not a finite number.
    """
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise EngineeringError(f"{name} must be a number, got {value!r}.") from None
    if not math.isfinite(value):
        raise EngineeringError(f"{name} must be a finite number, got {value!r}.")
    return value


def make_fluid(name: str, density: float | None = None,
               viscosity: float | None = None, **kwargs: float) -> Fluid:
    """Build a :class:`Fluid`, filling gaps from :data:`FLUID_LIBRARY`.

    If ``name`` matches a library entry and no overrides are supplied, the
    stored reference properties are used.  Any explicitly supplied value wins,
    which is how the "user-defined" fluid option in the app works.

    Parameters
    ----------
    name : str
        Fluid name; matched against :data:`FLUID_LIBRARY`.
    density : float, optional
        Override density, kg/m^3.
    viscosity : float, optional
        Override dynamic viscosity, Pa.s.
    **kwargs
        Further :class:`Fluid` fields (``specific_heat``,
        ``thermal_conductivity``).

    Returns
    -------
    Fluid
        The constructed fluid.

    Raises
    ------
    EngineeringError
        If the name is unknown and density/viscosity were not both supplied.
    """
    defaults = dict(FLUID_LIBRARY.get(name, {}))
    if density is not None:
        defaults["density"] = density
    if viscosity is not None:
        defaults["viscosity"] = viscosity
    defaults.update({k: v for k, v in kwargs.items() if v is not None})

    if "density" not in defaults or "viscosity" not in defaults:
        raise EngineeringError(
            f"Fluid {name!r} is not in the library, so density and viscosity "
            "must both be supplied."
        )
    return Fluid(name=name, **defaults)


# -- unit conversion helpers -------------------------------------------------


def lps_to_m3s(litres_per_second: float) -> float:
    """Convert litres per second to cubic metres per second.

    Parameters
    ----------
    litres_per_second : float
        Flow rate in L/s.

    Returns
    -------
    float
        Flow rate in m^3/s.
    """
    return _finite(litres_per_second, "Flow rate") / 1000.0


def m3s_to_lps(cubic_metres_per_second: float) -> float:
    """Convert cubic metres per second to litres per second.

    Parameters
    ----------
    cubic_metres_per_second : float
        Flow rate in m^3/s.

    Returns
    -------
    float
        Flow rate in L/s.
    """
    return _finite(cubic_metres_per_second, "Flow rate") * 1000.0


def m3s_to_bpd(cubic_metres_per_second: float) -> float:
    """Convert cubic metres per second to oil-field barrels per day.

    One US barrel is 0.158987294928 m^3, and there are 86 400 s in a day.

    Parameters
    ----------
    cubic_metres_per_second : float
        Flow rate in m^3/s.

    Returns
    -------
    float
        Flow rate in bbl/day.
    """
    return _finite(cubic_metres_per_second, "Flow rate") * 86400.0 / 0.158987294928


def mm_to_m(millimetres: float) -> float:
    """Convert millimetres to metres.

    Parameters
    ----------
    millimetres : float
        Length in mm.

    Returns
    -------
    float
        Length in m.
    """
    return _finite(millimetres, "Length") / 1000.0


def cp_to_pas(centipoise: float) -> float:
    """Convert centipoise to pascal-seconds (1 cP = 0.001 Pa.s).

    Parameters
    ----------
    centipoise : float
        Dynamic viscosity in cP.

    Returns
    -------
    float
        Dynamic viscosity in Pa.s.
    """
    return _finite(centipoise, "Viscosity") / 1000.0


def pas_to_cp(pascal_seconds: float) -> float:
    """Convert pascal-seconds to centipoise.

    Parameters
    ----------
    pascal_seconds : float
        Dynamic viscosity in Pa.s.

    Returns
    -------
    float
        Dynamic viscosity in cP.
    """
    return _finite(pascal_seconds, "Viscosity") * 1000.0


def seconds_to_readable(seconds: float) -> str:
    """Format a duration in seconds as a compact human-readable string.

    Parameters
    ----------
    seconds : float
        Duration in seconds.  Must be >= 0.

    Returns
    -------
    str
        e.g. ``"45 s"``, ``"12.3 min"``, ``"2.05 h"``, ``"1.4 days"``.
    """
    seconds = _require_non_negative(seconds, "Duration", "s")
    if seconds < 90:
        return f"{seconds:.1f} s"
    if seconds < 5400:
        return f"{seconds / 60:.1f} min"
    if seconds < 172800:
        return f"{seconds / 3600:.2f} h"
    return f"{seconds / 86400:.2f} days"


if __name__ == "__main__":  # pragma: no cover
    # A tiny self-demonstration so the module is useful when run directly.
    water = make_fluid("Water (20 °C)")
    pipe = Pipe(diameter=0.1, length=100.0, roughness=4.5e-5, label="Demo line")
    print(water)
    print(pipe)
    for key, value in pipe.analyse(water, 0.02).items():
        print(f"  {key:>22}: {value}")
