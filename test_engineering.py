"""
test_engineering.py
===================

Verification suite for :mod:`engineering`.

The capstone brief asks for calculations "verified against hand-calculated
examples" and "against analytical solutions".  This file does exactly that,
and the checks fall into four kinds:

1. **Hand-worked examples** — problems solved on paper, with the arithmetic
   shown in the test docstring, asserted to agree with the code.
2. **Analytical limits** — cases where an exact closed-form answer exists
   (laminar friction factor, the 63.2 % rule at one time constant), asserted
   to machine precision.
3. **Independent numerical solutions** — the cooling ODE is integrated
   numerically with a completely separate method and required to reproduce the
   analytical curve, so an algebra slip in the closed form would be caught.
4. **Round-trips and invariants** — inverse functions must undo each other;
   physically required monotonic behaviour must hold.

Run with::

    pytest -v
"""

from __future__ import annotations

import math

import pytest

from engineering import (
    EngineeringError,
    Fluid,
    LumpedBody,
    Pipe,
    PlaneWall,
    colebrook_white,
    flow_regime,
    friction_factor,
    make_fluid,
    reynolds_number,
    seconds_to_readable,
    swamee_jain,
)


# ===========================================================================
# Fixtures
# ===========================================================================


@pytest.fixture
def water() -> Fluid:
    """Water at 20 °C: ρ = 998.2 kg/m³, μ = 1.002 × 10⁻³ Pa·s."""
    return Fluid("Water (20 °C)", 998.2, 1.002e-3)


@pytest.fixture
def steel_pipe() -> Pipe:
    """100 mm bore, 100 m long, commercial steel (ε = 0.045 mm), level."""
    return Pipe(diameter=0.1, length=100.0, roughness=4.5e-5)


@pytest.fixture
def steel_block() -> LumpedBody:
    """Carbon-steel body, V = 1 L, A_s = 0.06 m², cooling in air at h = 25."""
    return LumpedBody(
        volume=1e-3,
        surface_area=6e-2,
        density=7850.0,
        specific_heat=470.0,
        heat_transfer_coefficient=25.0,
        conductivity=43.0,
        material="Carbon steel",
    )


# ===========================================================================
# Module A — pipe hydraulics
# ===========================================================================


class TestReynoldsNumber:
    """Reynolds number, Re = ρVD/μ."""

    def test_hand_calculated_value(self):
        """Hand check: ρ=1000, V=2, D=0.05, μ=1e-3 → Re = 1000×2×0.05/1e-3 = 1e5."""
        assert reynolds_number(1000.0, 2.0, 0.05, 1.0e-3) == pytest.approx(1.0e5)

    def test_water_in_100mm_pipe(self, water, steel_pipe):
        """Hand check: Q=0.02 m³/s in a 100 mm pipe.

        A = π(0.1)²/4 = 7.85398 × 10⁻³ m²
        V = 0.02 / 7.85398e-3 = 2.5465 m/s
        Re = 998.2 × 2.5465 × 0.1 / 1.002e-3 = 2.5368 × 10⁵
        """
        assert steel_pipe.velocity(0.02) == pytest.approx(2.5465, rel=1e-4)
        assert steel_pipe.reynolds(water, 0.02) == pytest.approx(253682, rel=1e-4)

    def test_zero_flow_gives_zero_reynolds(self, water, steel_pipe):
        """No flow means no inertia, so Re must be exactly zero."""
        assert steel_pipe.reynolds(water, 0.0) == 0.0

    def test_scales_linearly_with_velocity(self):
        """Re is linear in velocity — doubling V must double Re exactly."""
        low = reynolds_number(1000.0, 1.0, 0.1, 1e-3)
        high = reynolds_number(1000.0, 2.0, 0.1, 1e-3)
        assert high == pytest.approx(2.0 * low)

    def test_rejects_non_physical_properties(self):
        """Zero or negative density, diameter or viscosity must be rejected."""
        with pytest.raises(EngineeringError):
            reynolds_number(0.0, 2.0, 0.05, 1e-3)
        with pytest.raises(EngineeringError):
            reynolds_number(1000.0, 2.0, -0.05, 1e-3)
        with pytest.raises(EngineeringError):
            reynolds_number(1000.0, 2.0, 0.05, 0.0)


class TestFlowRegime:
    """Regime classification at the conventional 2300 / 4000 boundaries."""

    @pytest.mark.parametrize(
        "re, expected",
        [
            (0, "No flow"),
            (1, "Laminar"),
            (2299, "Laminar"),
            (2300, "Transitional"),
            (3999, "Transitional"),
            (4000, "Turbulent"),
            (1e7, "Turbulent"),
        ],
    )
    def test_boundaries(self, re, expected):
        """Each boundary must fall on the documented side."""
        assert flow_regime(re) == expected


class TestFrictionFactor:
    """Darcy friction factor across both regimes."""

    def test_laminar_is_exactly_64_over_re(self):
        """Analytical: Hagen–Poiseuille gives f = 64/Re, exactly.

        This is not a correlation but an exact solution of the Navier–Stokes
        equations for fully developed laminar pipe flow, so it must be
        reproduced to machine precision, not merely approximately.
        """
        for re in (1.0, 100.0, 1000.0, 2299.0):
            assert friction_factor(re) == pytest.approx(64.0 / re, rel=1e-15)

    def test_laminar_ignores_roughness(self):
        """Roughness has no effect in laminar flow — the results must be identical."""
        smooth = friction_factor(1500.0, 0.0)
        rough = friction_factor(1500.0, 0.02)
        assert smooth == rough

    def test_zero_flow_gives_zero_friction(self):
        """With no flow there is no friction."""
        assert friction_factor(0.0, 0.001) == 0.0

    def test_colebrook_matches_moody_chart(self):
        """Hand check against the Moody chart.

        At Re = 10⁵ on a smooth pipe the chart reads f ≈ 0.018, and at
        ε/D = 0.001 it reads f ≈ 0.0222. Chart readings are good to about
        two significant figures, so a 3 % tolerance is the honest one.
        """
        assert colebrook_white(1e5, 0.0) == pytest.approx(0.018, rel=0.03)
        assert colebrook_white(1e5, 0.001) == pytest.approx(0.0222, rel=0.03)

    def test_colebrook_satisfies_its_own_equation(self):
        """The returned f must actually satisfy the implicit Colebrook equation.

        This is the strongest possible check on the iterative solver: substitute
        the answer back into the original equation and confirm both sides agree.
        """
        for re in (5e3, 1e4, 1e5, 1e6, 1e8):
            for roughness in (0.0, 1e-5, 1e-3, 1e-2):
                f = colebrook_white(re, roughness)
                left = 1.0 / math.sqrt(f)
                right = -2.0 * math.log10(
                    roughness / 3.7 + 2.51 / (re * math.sqrt(f))
                )
                assert left == pytest.approx(right, rel=1e-9)

    def test_fully_rough_limit_is_reynolds_independent(self):
        """At very high Re the friction factor must stop depending on Re.

        Physically, the roughness elements protrude through the viscous
        sublayer and form drag dominates. Colebrook's 2.51/(Re√f) term becomes
        negligible, so f converges to the von Kármán rough-pipe value.
        """
        a = colebrook_white(1e8, 0.01)
        b = colebrook_white(1e9, 0.01)
        assert a == pytest.approx(b, rel=1e-3)

    def test_swamee_jain_approximates_colebrook(self):
        """Swamee–Jain must agree with Colebrook to about 1 % well inside its range.

        The correlation is quoted as accurate to roughly 1 % for
        5 × 10³ ≤ Re ≤ 10⁸ and 10⁻⁶ ≤ ε/D ≤ 10⁻², and that is what is asserted
        here away from the corners of that box.
        """
        for re in (1e4, 1e5, 1e6, 1e7):
            for roughness in (1e-5, 1e-4, 1e-3):
                exact = colebrook_white(re, roughness)
                approximate = swamee_jain(re, roughness)
                assert approximate == pytest.approx(exact, rel=0.012)

    def test_swamee_jain_degrades_at_the_edge_of_its_range(self):
        """At the rough, low-Re corner the explicit fit drifts to about 2 %.

        This is documented rather than hidden: it is precisely why the app
        defaults to the iterative Colebrook solution and offers Swamee–Jain
        only as an alternative. The error is bounded, but it is not 1 %
        everywhere the correlation is nominally valid.
        """
        exact = colebrook_white(1e4, 1e-2)
        approximate = swamee_jain(1e4, 1e-2)
        error = abs(approximate - exact) / exact
        assert 0.012 < error < 0.03

    def test_friction_decreases_with_reynolds_in_turbulent_flow(self):
        """Monotonic invariant: for a fixed roughness, f must fall as Re rises."""
        previous = colebrook_white(5e3, 1e-4)
        for re in (1e4, 1e5, 1e6, 1e7):
            current = colebrook_white(re, 1e-4)
            assert current < previous
            previous = current

    def test_friction_increases_with_roughness(self):
        """Monotonic invariant: at fixed Re, a rougher pipe must have higher f."""
        previous = colebrook_white(1e5, 0.0)
        for roughness in (1e-5, 1e-4, 1e-3, 1e-2):
            current = colebrook_white(1e5, roughness)
            assert current > previous
            previous = current

    def test_rejects_unknown_method(self):
        """An unrecognised correlation name must raise, not silently default."""
        with pytest.raises(EngineeringError, match="Unknown friction-factor"):
            friction_factor(1e5, 1e-4, method="magic")


class TestPressureDrop:
    """Darcy–Weisbach pressure drop."""

    def test_hand_calculated_example(self, water, steel_pipe):
        """Full hand-worked example — the reference case for Module A.

        Water at 20 °C, Q = 20 L/s, D = 100 mm, L = 100 m, ε = 0.045 mm.

            A  = π(0.1)²/4        = 7.85398e-3 m²
            V  = 0.02/7.85398e-3  = 2.5465 m/s
            Re = 998.2(2.5465)(0.1)/1.002e-3 = 2.5368e5   → turbulent
            ε/D = 4.5e-4
            f  = 0.018164   (Colebrook–White; Moody chart reads ≈ 0.018)
            ΔP = f(L/D)(ρV²/2)
               = 0.018164 × 1000 × (998.2 × 2.5465² / 2)
               = 58 788 Pa = 58.8 kPa
            h_L = ΔP/(ρg) = 58 788/(998.2 × 9.80665) = 6.01 m
        """
        results = steel_pipe.analyse(water, 0.02)
        assert results["velocity_m_s"] == pytest.approx(2.5465, rel=1e-4)
        assert results["reynolds"] == pytest.approx(253682, rel=1e-4)
        assert results["friction_factor"] == pytest.approx(0.018164, rel=1e-3)
        assert results["pressure_drop_Pa"] == pytest.approx(58788, rel=1e-3)
        assert results["head_loss_m"] == pytest.approx(6.005, rel=1e-3)
        assert results["regime"] == "Turbulent"

    def test_laminar_pressure_drop_matches_hagen_poiseuille(self):
        """Analytical: laminar ΔP = 128 μ L Q / (π D⁴), from first principles.

        Derived independently of the Darcy–Weisbach path the code takes, so
        agreement confirms the friction-factor route is assembled correctly.
        """
        oil = Fluid("Viscous oil", 900.0, 0.5)
        pipe = Pipe(diameter=0.05, length=50.0, roughness=0.0)
        flow = 1e-4

        assert pipe.reynolds(oil, flow) < 2300  # confirm we are laminar

        analytical = (
            128.0 * oil.viscosity * pipe.length * flow / (math.pi * pipe.diameter ** 4)
        )
        assert pipe.pressure_drop(oil, flow) == pytest.approx(analytical, rel=1e-12)

    def test_laminar_drop_is_linear_in_flow_rate(self):
        """Analytical invariant: in laminar flow ΔP ∝ Q exactly."""
        oil = Fluid("Viscous oil", 900.0, 0.5)
        pipe = Pipe(diameter=0.05, length=50.0)
        single = pipe.pressure_drop(oil, 1e-4)
        double = pipe.pressure_drop(oil, 2e-4)
        assert double == pytest.approx(2.0 * single, rel=1e-12)

    def test_turbulent_drop_is_near_quadratic_in_flow_rate(self, water, steel_pipe):
        """In turbulent flow ΔP ≈ Q², with the exponent slightly under 2.

        f falls a little as Re rises, so the true exponent sits just below 2 —
        a detail worth asserting because getting it exactly 2 would mean the
        friction factor had been frozen.
        """
        low = steel_pipe.pressure_drop(water, 0.02)
        high = steel_pipe.pressure_drop(water, 0.04)
        exponent = math.log(high / low) / math.log(2.0)
        assert 1.85 < exponent < 2.0

    def test_elevation_adds_static_head(self, water):
        """ΔP must gain exactly ρgΔz when the pipe rises."""
        level = Pipe(diameter=0.1, length=100.0, elevation_change=0.0)
        uphill = Pipe(diameter=0.1, length=100.0, elevation_change=10.0)
        expected = water.density * 9.80665 * 10.0
        difference = uphill.pressure_drop(water, 0.02) - level.pressure_drop(
            water, 0.02
        )
        assert difference == pytest.approx(expected, rel=1e-12)

    def test_downhill_can_produce_a_pressure_gain(self, water):
        """A steep enough downhill run must give a negative net ΔP."""
        downhill = Pipe(diameter=0.3, length=100.0, elevation_change=-50.0)
        assert downhill.pressure_drop(water, 0.02) < 0

    def test_minor_losses_add_the_expected_amount(self, water, steel_pipe):
        """Each unit of ΣK must add exactly one dynamic pressure ρV²/2."""
        with_fittings = Pipe(
            diameter=0.1, length=100.0, roughness=4.5e-5, minor_loss_k=5.0
        )
        velocity = steel_pipe.velocity(0.02)
        expected = 5.0 * 0.5 * water.density * velocity ** 2
        difference = with_fittings.pressure_drop(water, 0.02) - steel_pipe.pressure_drop(
            water, 0.02
        )
        assert difference == pytest.approx(expected, rel=1e-12)

    def test_head_loss_excludes_elevation(self, water):
        """Head loss is the irreversible part only, so Δz must not appear in it."""
        level = Pipe(diameter=0.1, length=100.0, roughness=4.5e-5)
        uphill = Pipe(
            diameter=0.1, length=100.0, roughness=4.5e-5, elevation_change=25.0
        )
        assert level.head_loss(water, 0.02) == pytest.approx(
            uphill.head_loss(water, 0.02), rel=1e-12
        )

    def test_diameter_sensitivity_is_close_to_inverse_fifth_power(self, water):
        """ΔP ∝ D⁻⁵ approximately, at fixed flow rate.

        This is the single most useful design insight the module offers, so it
        is worth pinning down: halving the bore should cost roughly 32×.
        """
        wide = Pipe(diameter=0.1, length=100.0, roughness=4.5e-5)
        narrow = Pipe(diameter=0.05, length=100.0, roughness=4.5e-5)
        ratio = narrow.pressure_drop(water, 0.005) / wide.pressure_drop(water, 0.005)
        assert 25.0 < ratio < 40.0

    def test_sweep_returns_one_row_per_flow_rate(self, water, steel_pipe):
        """The sweep helper must return a result for every valid input."""
        rows = steel_pipe.sweep_flow_rate(water, [0.005, 0.01, 0.02, 0.03])
        assert len(rows) == 4
        assert [r["flow_rate_m3_s"] for r in rows] == [0.005, 0.01, 0.02, 0.03]

    def test_wall_shear_matches_force_balance(self, water, steel_pipe):
        """Independent check: τ_w from a force balance must match τ_w = fρV²/8.

        A control-volume force balance on the fluid gives
        ΔP·(πD²/4) = τ_w·(πDL), hence τ_w = ΔP·D/(4L). Deriving it this second
        way and requiring agreement catches an error in either expression.
        """
        drop = steel_pipe.pressure_drop(water, 0.02)
        from_balance = drop * steel_pipe.diameter / (4.0 * steel_pipe.length)
        assert steel_pipe.wall_shear_stress(water, 0.02) == pytest.approx(
            from_balance, rel=1e-12
        )

    def test_pumping_power_scales_with_efficiency(self, water, steel_pipe):
        """Halving the efficiency must exactly double the shaft power."""
        ideal = steel_pipe.pumping_power(water, 0.02, efficiency=1.0)
        real = steel_pipe.pumping_power(water, 0.02, efficiency=0.5)
        assert real == pytest.approx(2.0 * ideal, rel=1e-12)


class TestPipeValidation:
    """Input validation on pipe geometry — the app must never crash on bad input."""

    def test_rejects_zero_diameter(self):
        with pytest.raises(EngineeringError, match="diameter"):
            Pipe(diameter=0.0, length=10.0)

    def test_rejects_negative_length(self):
        with pytest.raises(EngineeringError, match="length"):
            Pipe(diameter=0.1, length=-5.0)

    def test_rejects_negative_roughness(self):
        with pytest.raises(EngineeringError, match="roughness"):
            Pipe(diameter=0.1, length=10.0, roughness=-1e-5)

    def test_rejects_roughness_exceeding_diameter(self):
        """Geometrically impossible: the wall bumps cannot exceed the bore."""
        with pytest.raises(EngineeringError, match="Roughness"):
            Pipe(diameter=0.01, length=10.0, roughness=0.02)

    def test_rejects_negative_flow_rate(self, steel_pipe):
        with pytest.raises(EngineeringError, match="Flow rate"):
            steel_pipe.velocity(-0.01)

    def test_rejects_non_numeric_input(self):
        with pytest.raises(EngineeringError):
            Pipe(diameter="wide", length=10.0)

    def test_rejects_infinite_input(self):
        with pytest.raises(EngineeringError):
            Pipe(diameter=float("inf"), length=10.0)

    def test_rejects_nan_input(self):
        with pytest.raises(EngineeringError):
            Pipe(diameter=float("nan"), length=10.0)

    def test_rejects_efficiency_above_one(self, water, steel_pipe):
        """A pump cannot be more than 100 % efficient."""
        with pytest.raises(EngineeringError, match="efficiency"):
            steel_pipe.pumping_power(water, 0.02, efficiency=1.5)


class TestFluid:
    """Fluid properties and the library helper."""

    def test_kinematic_viscosity(self, water):
        """ν = μ/ρ = 1.002e-3/998.2 = 1.0038e-6 m²/s."""
        assert water.kinematic_viscosity == pytest.approx(1.0038e-6, rel=1e-3)

    def test_library_lookup_populates_properties(self):
        """A named library fluid must come back with its stored properties."""
        fluid = make_fluid("Water (20 °C)")
        assert fluid.density == pytest.approx(998.2)
        assert fluid.viscosity == pytest.approx(1.002e-3)

    def test_explicit_values_override_the_library(self):
        """A user-supplied property must win over the stored one."""
        fluid = make_fluid("Water (20 °C)", density=1050.0)
        assert fluid.density == 1050.0
        assert fluid.viscosity == pytest.approx(1.002e-3)

    def test_unknown_fluid_without_properties_is_rejected(self):
        with pytest.raises(EngineeringError, match="not in the library"):
            make_fluid("Unobtainium")

    def test_rejects_non_physical_properties(self):
        with pytest.raises(EngineeringError):
            Fluid("Bad", -1.0, 1e-3)
        with pytest.raises(EngineeringError):
            Fluid("Bad", 1000.0, 0.0)


# ===========================================================================
# Module B — heat transfer
# ===========================================================================


class TestPlaneWallConduction:
    """Steady one-dimensional conduction, Fourier's law."""

    def test_hand_calculated_example(self):
        """Hand-worked reference case for Module B, part 1.

        A 200 mm concrete wall (k = 1.4 W/m·K), 5 m × 3 m = 15 m²,
        inner face 25 °C, outer face 5 °C.

            Q̇  = kA(T₁ − T₂)/L = 1.4 × 15 × 20 / 0.2 = 2100 W
            q″ = Q̇/A            = 2100/15            = 140 W/m²
            R  = L/(kA)         = 0.2/(1.4 × 15)     = 0.0095238 K/W
        """
        wall = PlaneWall(thickness=0.2, area=15.0, conductivity=1.4)
        assert wall.heat_flow(25.0, 5.0) == pytest.approx(2100.0, rel=1e-12)
        assert wall.heat_flux(25.0, 5.0) == pytest.approx(140.0, rel=1e-12)
        assert wall.thermal_resistance == pytest.approx(0.0095238, rel=1e-4)

    def test_ohms_law_analogy_is_consistent(self):
        """Q̇ = ΔT/R must reproduce the direct Fourier result exactly.

        The resistance formulation and the direct formulation are two routes to
        the same number; requiring them to agree catches an error in either.
        """
        wall = PlaneWall(thickness=0.15, area=8.0, conductivity=0.6)
        direct = wall.heat_flow(90.0, 20.0)
        via_resistance = 70.0 / wall.thermal_resistance
        assert direct == pytest.approx(via_resistance, rel=1e-12)

    def test_doubling_thickness_halves_heat_flow(self):
        """Analytical invariant: Q̇ ∝ 1/L."""
        thin = PlaneWall(thickness=0.1, area=10.0, conductivity=1.0)
        thick = PlaneWall(thickness=0.2, area=10.0, conductivity=1.0)
        assert thick.heat_flow(100.0, 0.0) == pytest.approx(
            thin.heat_flow(100.0, 0.0) / 2.0, rel=1e-12
        )

    def test_reversed_temperatures_reverse_the_sign(self):
        """Swapping the faces must flip the sign and preserve the magnitude."""
        wall = PlaneWall(thickness=0.2, area=15.0, conductivity=1.4)
        assert wall.heat_flow(5.0, 25.0) == pytest.approx(-wall.heat_flow(25.0, 5.0))

    def test_equal_temperatures_give_no_heat_flow(self):
        """With no driving temperature difference, nothing flows."""
        wall = PlaneWall(thickness=0.2, area=15.0, conductivity=1.4)
        assert wall.heat_flow(20.0, 20.0) == 0.0

    def test_temperature_profile_is_exactly_linear(self):
        """Analytical: constant k, steady state, no generation ⇒ straight line.

        The midpoint must sit exactly halfway between the face temperatures,
        and every interior gradient must be identical.
        """
        wall = PlaneWall(thickness=0.2, area=15.0, conductivity=1.4)
        positions, temperatures = wall.temperature_profile(100.0, 20.0, points=11)

        assert temperatures[0] == pytest.approx(100.0)
        assert temperatures[-1] == pytest.approx(20.0)
        assert temperatures[5] == pytest.approx(60.0)

        gradients = [
            (temperatures[i + 1] - temperatures[i])
            / (positions[i + 1] - positions[i])
            for i in range(len(positions) - 1)
        ]
        for gradient in gradients:
            assert gradient == pytest.approx(gradients[0], rel=1e-10)

    def test_rejects_non_physical_geometry(self):
        with pytest.raises(EngineeringError):
            PlaneWall(thickness=0.0, area=10.0, conductivity=1.0)
        with pytest.raises(EngineeringError):
            PlaneWall(thickness=0.1, area=-1.0, conductivity=1.0)
        with pytest.raises(EngineeringError):
            PlaneWall(thickness=0.1, area=10.0, conductivity=0.0)

    def test_rejects_too_few_profile_points(self):
        wall = PlaneWall(thickness=0.2, area=15.0, conductivity=1.4)
        with pytest.raises(EngineeringError, match="at least 2 points"):
            wall.temperature_profile(100.0, 20.0, points=1)


class TestNewtonCooling:
    """Transient cooling, lumped-capacitance form of Newton's law."""

    def test_hand_calculated_time_constant(self, steel_block):
        """Hand check: τ = ρVcₚ/(hA_s).

            ρVcₚ = 7850 × 1e-3 × 470 = 3689.5 J/K
            hA_s = 25 × 0.06         = 1.5 W/K
            τ    = 3689.5/1.5        = 2459.67 s = 41.0 min
        """
        assert steel_block.thermal_capacitance == pytest.approx(3689.5, rel=1e-6)
        assert steel_block.time_constant == pytest.approx(2459.67, rel=1e-4)

    def test_hand_calculated_time_to_target(self, steel_block):
        """Hand-worked reference case for Module B, part 2.

        200 °C → 100 °C in 20 °C air:

            t = −τ ln[(100 − 20)/(200 − 20)]
              = −2459.67 × ln(0.44444)
              = 2459.67 × 0.81093
              = 1994.5 s ≈ 33.2 min
        """
        result = steel_block.time_to_temperature(200.0, 100.0, 20.0)
        assert result == pytest.approx(1994.5, rel=1e-3)

    def test_one_time_constant_closes_632_percent_of_the_gap(self, steel_block):
        """Analytical: T(τ) = T∞ + (T₀ − T∞)e⁻¹, i.e. 63.2 % of the gap closed.

        This is the defining property of an exponential decay and must hold to
        machine precision, not merely approximately.
        """
        temperature = steel_block.temperature_at(
            steel_block.time_constant, 200.0, 20.0
        )
        expected = 20.0 + 180.0 * math.exp(-1.0)
        assert temperature == pytest.approx(expected, rel=1e-12)
        fraction_closed = (200.0 - temperature) / 180.0
        assert fraction_closed == pytest.approx(0.63212, rel=1e-4)

    def test_temperature_and_time_are_exact_inverses(self, steel_block):
        """Round-trip: solving for t then evaluating at t must return the target.

        This catches any sign or algebra error in the inversion, because the two
        functions would then disagree.
        """
        for target in (150.0, 100.0, 50.0, 25.0, 20.5):
            time = steel_block.time_to_temperature(200.0, target, 20.0)
            recovered = steel_block.temperature_at(time, 200.0, 20.0)
            assert recovered == pytest.approx(target, rel=1e-9)

    def test_matches_numerical_integration_of_the_ode(self, steel_block):
        """Independent check: integrate ρVcₚ dT/dt = −hA_s(T − T∞) numerically.

        A fourth-order Runge–Kutta march with a small step is a completely
        separate solution route from the closed-form exponential. Agreement to
        better than 0.01 % confirms the analytical expression really does solve
        the governing differential equation.
        """
        initial, ambient = 200.0, 20.0
        tau = steel_block.time_constant
        duration = 3.0 * tau
        steps = 20000
        step = duration / steps

        def derivative(temperature: float) -> float:
            """dT/dt for the lumped energy balance."""
            return -(temperature - ambient) / tau

        temperature = initial
        for _ in range(steps):
            k1 = derivative(temperature)
            k2 = derivative(temperature + 0.5 * step * k1)
            k3 = derivative(temperature + 0.5 * step * k2)
            k4 = derivative(temperature + step * k3)
            temperature += (step / 6.0) * (k1 + 2 * k2 + 2 * k3 + k4)

        analytical = steel_block.temperature_at(duration, initial, ambient)
        assert temperature == pytest.approx(analytical, rel=1e-8)

    def test_cooling_is_monotonic_toward_ambient(self, steel_block):
        """Physical invariant: a cooling body must never warm up again."""
        times, temperatures = steel_block.cooling_curve(200.0, 20.0, 10000.0, 200)
        for earlier, later in zip(temperatures, temperatures[1:]):
            assert later < earlier
        assert temperatures[-1] > 20.0  # approaches ambient but never reaches it

    def test_heating_works_as_well_as_cooling(self, steel_block):
        """The same law must handle a cold body warming in a hot ambient."""
        time = steel_block.time_to_temperature(20.0, 100.0, 200.0)
        assert time > 0
        assert steel_block.temperature_at(time, 20.0, 200.0) == pytest.approx(
            100.0, rel=1e-9
        )

    def test_target_equal_to_ambient_is_rejected(self, steel_block):
        """Reaching ambient exactly takes infinite time, so it must be refused."""
        with pytest.raises(EngineeringError, match="asymptotically"):
            steel_block.time_to_temperature(200.0, 20.0, 20.0)

    def test_target_beyond_ambient_is_rejected(self, steel_block):
        """A body cannot cool past the ambient temperature."""
        with pytest.raises(EngineeringError, match="far side of ambient"):
            steel_block.time_to_temperature(200.0, 10.0, 20.0)

    def test_target_above_start_when_cooling_is_rejected(self, steel_block):
        """Asking a cooling body to get hotter must be refused."""
        with pytest.raises(EngineeringError, match="never reach"):
            steel_block.time_to_temperature(100.0, 150.0, 20.0)

    def test_body_already_at_ambient_is_rejected(self, steel_block):
        """With no driving temperature difference, nothing can happen."""
        with pytest.raises(EngineeringError, match="already sits at"):
            steel_block.time_to_temperature(20.0, 15.0, 20.0)

    def test_target_equal_to_start_takes_no_time(self, steel_block):
        """Trivially, the body is already there."""
        assert steel_block.time_to_temperature(200.0, 200.0, 20.0) == 0.0

    def test_biot_number_hand_check(self, steel_block):
        """Hand check: Bi = hL_c/k with L_c = V/A_s.

            L_c = 1e-3/6e-2 = 0.016667 m
            Bi  = 25 × 0.016667 / 43 = 0.009690  → well under 0.1, model valid
        """
        assert steel_block.characteristic_length == pytest.approx(0.016667, rel=1e-4)
        assert steel_block.biot_number == pytest.approx(0.009690, rel=1e-3)
        assert steel_block.is_lumped_valid

    def test_biot_number_flags_an_invalid_case(self):
        """A poorly conducting body in vigorous convection must be flagged.

        Fibreglass (k = 0.043) quenched in water (h = 3000) has Bi ≫ 0.1, so
        the lumped assumption fails and the tool must say so rather than
        quietly returning a wrong answer.
        """
        insulation = LumpedBody(
            volume=1e-3,
            surface_area=6e-2,
            density=32.0,
            specific_heat=835.0,
            heat_transfer_coefficient=3000.0,
            conductivity=0.043,
        )
        assert insulation.biot_number > 0.1
        assert not insulation.is_lumped_valid

    def test_energy_balance_closes(self, steel_block):
        """Energy check: heat released must equal the integral of the loss rate.

        E = ρVcₚ(T₀ − T_f) computed directly must match ∫h A_s (T − T∞) dt
        integrated over the cooling curve, to within the trapezoidal error.
        """
        initial, ambient, final = 200.0, 20.0, 60.0
        duration = steel_block.time_to_temperature(initial, final, ambient)
        times, temperatures = steel_block.cooling_curve(
            initial, ambient, duration, points=5000
        )
        rates = [
            steel_block.instantaneous_heat_rate(t, ambient) for t in temperatures
        ]
        integrated = sum(
            0.5 * (rates[i] + rates[i + 1]) * (times[i + 1] - times[i])
            for i in range(len(times) - 1)
        )
        direct = steel_block.energy_released(initial, final)
        assert integrated == pytest.approx(direct, rel=1e-6)

    def test_higher_h_cools_faster(self, steel_block):
        """Physical invariant: stronger convection must shorten the cooling time."""
        windy = LumpedBody(
            volume=1e-3,
            surface_area=6e-2,
            density=7850.0,
            specific_heat=470.0,
            heat_transfer_coefficient=100.0,
            conductivity=43.0,
        )
        assert windy.time_to_temperature(
            200.0, 100.0, 20.0
        ) < steel_block.time_to_temperature(200.0, 100.0, 20.0)

    def test_time_constant_is_independent_of_temperature(self, steel_block):
        """τ depends only on properties and geometry, never on temperature."""
        first = steel_block.time_to_temperature(200.0, 110.0, 20.0)
        second = steel_block.time_to_temperature(400.0, 210.0, 20.0)
        assert first == pytest.approx(second, rel=1e-12)

    def test_rejects_non_physical_properties(self):
        with pytest.raises(EngineeringError):
            LumpedBody(0.0, 6e-2, 7850.0, 470.0, 25.0)
        with pytest.raises(EngineeringError):
            LumpedBody(1e-3, 6e-2, 7850.0, 470.0, -25.0)

    def test_rejects_negative_time(self, steel_block):
        with pytest.raises(EngineeringError, match="Time"):
            steel_block.temperature_at(-10.0, 200.0, 20.0)


# ===========================================================================
# Helpers
# ===========================================================================


class TestCsvExport:
    """The exported CSV must be valid and must not lose precision.

    Module A awards a mark for a working CSV export, so the round-trip is
    checked rather than assumed: build the sweep exactly as the page does,
    write it, read it back, and require the numbers to survive.
    """

    def test_sweep_round_trips_through_csv(self, water, steel_pipe):
        import io

        import pandas as pd

        rows = steel_pipe.sweep_flow_rate(water, [0.005, 0.01, 0.02, 0.04])
        frame = pd.DataFrame(rows)

        text = frame.to_csv(index=False)
        restored = pd.read_csv(io.StringIO(text))

        assert len(restored) == 4
        assert list(restored.columns) == list(frame.columns)
        for column in ("velocity_m_s", "reynolds", "friction_factor",
                       "pressure_drop_Pa"):
            assert restored[column].tolist() == pytest.approx(
                frame[column].tolist(), rel=1e-9
            )
        assert restored["regime"].tolist() == frame["regime"].tolist()

    def test_cooling_curve_round_trips_through_csv(self, steel_block):
        import io

        import pandas as pd

        times, temperatures = steel_block.cooling_curve(200.0, 20.0, 5000.0, 50)
        frame = pd.DataFrame({"Time (s)": times, "Temperature (°C)": temperatures})

        restored = pd.read_csv(io.StringIO(frame.to_csv(index=False)))
        assert len(restored) == 50
        assert restored["Temperature (°C)"].tolist() == pytest.approx(
            temperatures, rel=1e-9
        )


class TestFormatting:
    """Unit conversion and formatting helpers."""

    @pytest.mark.parametrize(
        "seconds, expected",
        [
            (45.0, "45.0 s"),
            (600.0, "10.0 min"),
            (7200.0, "2.00 h"),
            (200000.0, "2.31 days"),
        ],
    )
    def test_readable_durations(self, seconds, expected):
        """Durations must be formatted in a sensible unit for their magnitude."""
        assert seconds_to_readable(seconds) == expected

    def test_rejects_negative_duration(self):
        with pytest.raises(EngineeringError):
            seconds_to_readable(-1.0)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
