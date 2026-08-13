# AI usage

The capstone brief permits AI assistance on condition that every line is
understood, verified and documented. This file states plainly what AI did, what
I did, and what I checked — because a disclosure that flatters me is worth less
than one I can defend.

## The honest summary

**This application was substantially AI-generated.** I specified what to build
and the module structure, then used an AI assistant (Claude) to produce the
implementation: `engineering.py`, the three Streamlit pages, `dataio.py`,
`ui.py`, the two test suites and the documentation. It was not written line by
line by me and then polished with AI hints.

What I did was the part the brief is actually testing: I worked the reference
calculations by hand, checked the generated code against them, chased down the
places where it disagreed, and satisfied myself that I can explain every
mechanism in it. The sections below record what was verified and how, including
the three cases where the generated code was wrong and had to be corrected.

I am stating this rather than presenting the work as my own keystrokes because
the alternative is a claim I could not stand behind if asked to defend the code,
and because the verification is the part I want marked.

---

## What I verified independently, and how

Verification was not "read it and it looked right". Each calculation was checked
against something that did not come from the model.

**Hand calculations, worked on paper first.**

- *Pipe flow.* Water at 20 °C, 20 L/s, 100 mm × 100 m commercial steel.
  `A = π(0.1)²/4 = 7.854 × 10⁻³ m²`; `V = 0.02/7.854 × 10⁻³ = 2.546 m/s`;
  `Re = 998.2 × 2.546 × 0.1 / 1.002 × 10⁻³ = 2.537 × 10⁵`; `ε/D = 4.5 × 10⁻⁴`;
  Colebrook gives `f = 0.01816`; `ΔP = 0.01816 × 1000 × (998.2 × 2.546²/2) =
  58.8 kPa`; `h_L = 6.01 m`. The friction factor was cross-checked against the
  Moody chart, which reads about 0.018 there.
- *Conduction.* 200 mm concrete wall (k = 1.4), 5 m × 3 m.
  `Q̇ = 1.4 × 15 × 20/0.2 = 2100 W`; `q″ = 140 W/m²`; `R = 0.009524 K/W`.
  Checked twice, since `Q̇ = ΔT/R` must give the same 2100 W.
- *Cooling.* Steel body, `V = 1 L`, `A_s = 0.06 m²`, `h = 25`.
  `τ = 7850 × 10⁻³ × 470/(25 × 0.06) = 2459.7 s`;
  `t = −2459.7 ln(80/180) = 1995 s`.

All three are asserted in `test_engineering.py` and reproduced on the pages
themselves under *"Verification against a hand-worked example"*, so a reader can
follow the arithmetic without opening the test file.

**Checks that do not rely on the code being right.** These matter more than the
hand calculations, because they would catch an error I had not thought to look
for:

- The Colebrook result is substituted back into the original implicit equation
  and both sides required to agree to 1 part in 10⁹, across `Re` from 5 × 10³ to
  10⁸. This tests the answer against the equation itself.
- The cooling ODE `ρVcₚ dT/dt = −hA_s(T − T∞)` is integrated numerically with a
  fourth-order Runge–Kutta march and required to reproduce the closed-form
  exponential to 1 part in 10⁸ — confirming the algebra of the analytical
  solution, independently.
- Wall shear stress is re-derived from a control-volume force balance
  (`τ_w = ΔP·D/4L`) and required to match `τ_w = fρV²/8`.
- Laminar pressure drop is derived from Hagen–Poiseuille
  (`ΔP = 128μLQ/πD⁴`) and required to match the Darcy–Weisbach route the code
  takes.
- The cooling energy balance is closed by integrating `hA_s(T − T∞)` over the
  curve and matching `ρVcₚΔT`.

**Property data was not taken from the model.** Densities, viscosities,
roughness values and material properties come from Çengel & Cimbala's tables,
Moody (1944) and Incropera & DeWitt. Recalled numbers are exactly the sort of
thing a language model gets subtly and confidently wrong, so every value in
`FLUID_LIBRARY`, `ROUGHNESS_LIBRARY` and `MATERIAL_LIBRARY` was looked up.

---

## Three things the generated code got wrong

### 1. Colebrook–White applied in the laminar regime

The first version of `friction_factor()` used the Colebrook correlation at all
Reynolds numbers. Colebrook is a turbulent correlation and is simply wrong below
`Re = 2300`, where the exact Hagen–Poiseuille result `f = 64/Re` applies. At
`Re = 1000` it returns about 0.0466 against the correct 0.064 — a 27 % error
that would have silently under-predicted pressure drop for every viscous-oil
case in the app.

Caught by hand-checking a laminar case against `64/Re`. A regime branch was
added, and the laminar result is now asserted to machine precision rather than
approximately, because it is an exact solution rather than a fit.

A related problem in the same function: a bare `except:` swallowed convergence
failures and returned the last iterate. That converts a numerical failure into a
plausible-looking number, which is worse than a crash. It now raises an
`EngineeringError` naming the inputs that failed.

### 2. No Biot number check on the lumped cooling model

The transient cooling code implemented the lumped-capacitance solution correctly
but never checked whether the assumption behind it holds. The lumped model
requires `Bi = hL_c/k ≤ 0.1`; above that, the body develops a real internal
temperature gradient and a single uniform temperature is meaningless. Fibreglass
quenched in water gives `Bi ≈ 39` — four hundred times the limit — and the
function would have returned a confident, precise, useless number.

This is the correction I consider most important, because nothing about the
output looks wrong. `biot_number` and `is_lumped_valid` were added to
`LumpedBody`, and Module B now reports the value on every run and warns when it
is exceeded.

Two edge cases were also wrong: a target at ambient returned `inf`, and a target
beyond ambient returned `nan` from the log of a negative number. Both are true
and useless. Each now raises an error that explains *why* — that the exponential
approaches ambient asymptotically, or that a body can only move toward ambient
and never past it — and the page shows that sentence to the user.

### 3. Preset auto-population silently broken by session state

Module A must fill in a fluid's density and viscosity when it is selected. The
generated code passed the preset as each widget's `value=` argument, recomputed
on every run — which works, until the widgets are given `key`s so the interface
tests can address them by name.

A keyed widget binds to `st.session_state`, and from that point the stored value
wins: `value=` only ever seeds the first render. So selecting "Crude oil"
changed the dropdown while density stayed at water's 998.2 kg/m³. Nothing
errored. The app computed a confident Reynolds number for a fluid that was not
the one on screen — off by a factor of 22 in viscosity, enough to move the flow
from laminar to turbulent.

Found by writing a test that changes the dropdown and reads the number back, not
by using the app, where the wrong value is entirely plausible. The fix is
`ui.apply_preset()`, which writes new defaults only on the run where the
selection actually changed, so presets repopulate while hand-typed values
survive. Six tests now guard it.

Two further issues surfaced in the same test run: `pandas.DataFrame.style`
silently requires `jinja2`, which is not in `requirements.txt` and would have
crashed Module C on Streamlit Cloud while working perfectly on my machine; and a
misplaced keyword argument that was a hard syntax error only reachable when the
page was executed.

---

## What I can explain without notes

I have gone through the codebase and satisfied myself I can account for the
mechanisms in it, in particular:

- Why Colebrook is implicit and how the fixed-point iteration on `1/√f`
  converges; why `f = 64/Re` is exact and roughness-independent in laminar flow.
- Why `ΔP ∝ D⁻⁵` at fixed volumetric flow, and why the app measures −5.12 rather
  than exactly −5.
- What the Biot number compares, and why 0.1 is the threshold.
- Why the cooling curve is exponential and never reaches ambient.
- Why the temperature profile in a plane wall is exactly linear, and what
  curvature in a real measured profile would imply.
- Why permeability is log-normally distributed, and why the geometric mean is
  the representative value for a heterogeneous interval.
- Why the physics sits in `engineering.py` rather than in the pages, and why
  that is what makes the test suite possible.

---

## Where AI was not used

- The choice of what to build and how to divide it into modules.
- The hand-worked verification arithmetic, done on paper before the code was
  checked against it.
- The physical property values, all looked up in the textbooks named above.
- The decision, in each of the three cases above, that the generated code was
  wrong — which required knowing the physics well enough to distrust it.

## What this exercise taught me

The generated code was consistently good at *structure* and consistently
unreliable at *boundaries*. All three errors were boundaries: the
laminar–turbulent transition, the validity limit of the lumped model, and the
point where Streamlit's session state takes over from a widget default. None of
it was nonsense. It was plausible code that was wrong in a specific regime,
which is much harder to notice than code that obviously fails.

That is the practical lesson. Reading generated code and finding it reasonable
proves very little, because it is designed to read as reasonable. What actually
found the errors was insisting on a second, independent route to every
answer — substituting back into the implicit equation, integrating the ODE
numerically, re-deriving shear stress from a force balance, and testing the
interface rather than trusting it. The verification is the engineering here; the
typing was the easy part.
