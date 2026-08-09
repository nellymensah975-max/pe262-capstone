# AI usage

The capstone brief permits AI assistance on condition that every line is
understood, verified and documented. This file records where AI was used, what
was checked against an independent source, and what had to be corrected.

The honest summary: AI was useful for structure and for surfacing edge cases,
and unreliable on numbers. Nothing numerical was accepted without being checked
against a textbook value, an analytical limit, or an independently derived
result — and that checking caught real errors, listed below.

---

## Prompt 1 — Colebrook–White solver

> "Write a Python function that solves the Colebrook–White equation for the
> Darcy friction factor given Reynolds number and relative roughness. It must
> converge reliably and raise a clear error if it does not."

**What was suggested.** A fixed-point iteration on `x = 1/√f`, seeded with the
Swamee–Jain explicit approximation and capped at a maximum iteration count.

**What was verified.**

- The returned `f` was substituted back into the original implicit equation and
  both sides required to agree to 1 part in 10⁹, across `Re` from 5 × 10³ to
  10⁸ and `ε/D` from 0 to 10⁻². This is the decisive check: it tests the answer
  against the equation itself rather than against another approximation.
  (`test_colebrook_satisfies_its_own_equation`)
- Two Moody chart readings were checked by hand: `f ≈ 0.018` at `Re = 10⁵` on a
  smooth pipe, and `f ≈ 0.0222` at `ε/D = 0.001`. Both agree within the ~2 %
  that a chart can be read to.
- The fully rough limit was confirmed: at `Re = 10⁸` and `10⁹` with the same
  roughness, `f` must stop changing, and it does.

**What was corrected.**

1. **The laminar regime was missing.** The suggested function applied Colebrook
   at all Reynolds numbers. Colebrook is a turbulent correlation and is simply
   wrong below `Re = 2300`, where the exact Hagen–Poiseuille result `f = 64/Re`
   applies. At `Re = 1000` the difference is large: Colebrook gives about
   0.0466 against the correct 0.064 — an error of 27 % that would silently
   under-predict pressure drop for every viscous-oil case in the app. A regime
   check was added in `friction_factor()`, and the laminar branch is asserted
   to machine precision, not approximately, because it is an exact solution
   rather than a fit.

2. **A bare `except:` swallowed convergence failures**, returning the last
   iterate. That turns a numerical failure into a plausible-looking number,
   which is worse than a crash. It was replaced with an explicit
   `EngineeringError` naming the `Re` and `ε/D` that failed.

3. The initial guess was originally a fixed `f = 0.02`. Seeding from
   Swamee–Jain instead roughly halves the iteration count, and gave a free
   second implementation to cross-check against — which is how the ~2 %
   divergence at the rough, low-`Re` corner of Swamee–Jain's valid range was
   noticed and documented in
   `test_swamee_jain_degrades_at_the_edge_of_its_range`.

---

## Prompt 2 — Newton's law of cooling, inverted for time

> "Given a body cooling by convection, write a function that returns the time
> to reach a target temperature, and explain what happens at the edge cases."

**What was suggested.** The correct inversion,
`t = −τ · ln[(T_target − T∞)/(T₀ − T∞)]`, together with the observation that
the logarithm's argument must be positive.

**What was verified.**

- Hand-worked case: a carbon-steel body, `V = 1 L`, `A_s = 0.06 m²`,
  `h = 25 W/m²·K`, cooling 200 °C → 100 °C in 20 °C air.
  `τ = 7850 × 10⁻³ × 470 / (25 × 0.06) = 2459.7 s`;
  `t = −2459.7 × ln(0.4444) = 1994.5 s`. The code returns 1994.5 s.
- The 63.2 % rule at one time constant is asserted to machine precision.
- `time_to_temperature` and `temperature_at` are required to be exact inverses
  across five targets.
- **Independent numerical solution.** The governing ODE
  `ρVcₚ dT/dt = −hA_s(T − T∞)` was integrated with a fourth-order Runge–Kutta
  march over 20 000 steps and required to reproduce the closed-form exponential
  to 1 part in 10⁸. This confirms the analytical expression really does solve
  the differential equation, independently of the algebra.

**What was corrected.**

1. **No Biot number check.** This was the most important correction in the
   project, and the suggestion did not mention it. The lumped-capacitance model
   assumes the body is at one uniform temperature, which is only defensible
   when `Bi = hL_c/k ≤ 0.1`. Without that check the function returns a
   confident, precise, wrong answer for anything poorly conducting or
   vigorously cooled — fibreglass quenched in water gives `Bi ≈ 39`, four
   hundred times the limit, and the model is meaningless there. `biot_number`
   and `is_lumped_valid` were added to `LumpedBody`, and Module B reports the
   value on every run and warns when it is exceeded.

2. **Edge cases returned `inf` or `nan` instead of explaining.** Asking for a
   target at ambient produced `inf`; asking for one beyond ambient produced
   `nan` from the logarithm of a negative number. Both are true but useless.
   Each case now raises an `EngineeringError` that says *why* — that Newton's
   law approaches ambient asymptotically, or that a body can only move toward
   ambient and never past it — and the page shows that sentence to the user.

3. The suggested version assumed cooling. The sign logic was generalised so a
   cold body warming in a hot ambient works identically, and that case is
   tested.

---

## Prompt 3 — Streamlit inputs driven by a preset selection

> "In Streamlit, how do I make a dropdown auto-populate several number inputs
> with preset values, while still letting the user edit them afterwards?"

**What was suggested.** Pass the preset as the `value=` argument of each
`st.number_input`, recomputed from the dropdown on every run.

**What was verified.** By writing an interface test that changes the dropdown
and then reads back the number input — which is how the failure below was
found, before deployment rather than after.

**What was corrected.**

**The suggested approach does not work once the widgets have a `key`.** A keyed
widget is bound to `st.session_state`, and from that point the stored value
wins: `value=` is only used to seed the first render. So selecting "Crude oil"
changed the dropdown while density stayed at water's 998.2 kg/m³ — the app
would then have computed a confidently wrong Reynolds number for the wrong
fluid, with nothing on screen to indicate it.

This is worth recording because the naive version *appears* to work: it is
correct until keys are added for testability, and then it fails silently. The
fix is `ui.apply_preset()`, which remembers the previous selection and writes
new defaults into session state only on the run where the selection actually
changed — so presets repopulate, but a value typed by hand survives in between.
Six tests now guard this behaviour across both pages
(`test_selecting_a_fluid_repopulates_its_properties`,
`test_a_hand_edited_property_survives_a_rerun`, and four others).

---

## Where AI was not used

- The choice of what to build, which modules to include, and how to split the
  code into `engineering.py` / `dataio.py` / `ui.py` / pages.
- All hand-worked verification arithmetic, which was done on paper first and
  then written into the test docstrings.
- The physical property values, which were taken from Çengel & Cimbala's
  property tables, Moody (1944) for roughness, and Incropera & DeWitt for
  materials and convection coefficients — not from a model's recall, which is
  exactly the sort of thing it gets subtly wrong.
- The synthetic dataset design in `make_sample_data.py`: the facies-dependent
  log-linear porosity–permeability trend, the inverse relationship between
  permeability and irreducible water saturation, and the deliberate data gaps.

## What this exercise taught me

AI was consistently good at *structure* — the shape of an iterative solver, the
right way to lay out a Streamlit page — and consistently unreliable at
*boundaries*. Every one of the three corrections above was a boundary: the
laminar/turbulent transition, the validity limit of the lumped model, and the
point at which Streamlit's session state takes over from a widget's default.
The suggested code was never nonsense; it was plausible code that was wrong in
a specific regime, which is the harder kind of wrong to notice.

The practical consequence is that the tests are not decoration. Writing the
verification first, and insisting on an *independent* route to each answer —
substituting back into the implicit equation, integrating the ODE numerically,
re-deriving wall shear from a force balance — is what turned assistance into
something I could defend line by line.
