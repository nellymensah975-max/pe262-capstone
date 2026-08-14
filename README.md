# Fluid Flow & Heat Transfer Engineering Suite

**PE 262 Capstone Project — a deployed, multi-page engineering web application.**

A working toolkit for pipeline hydraulics, thermal analysis and reservoir-data
screening. Every number it produces comes from an equation stated on the page,
with its assumptions and limits of validity declared alongside.

**Live app:** <https://pe262-capstone-bxcnry5sscmappskwc8xrvy.streamlit.app/>  
**Repository:** <https://github.com/nellymensah975-max/pe262-capstone>

---

## What it does

| Module | Page | What it solves |
| --- | --- | --- |
| **A** | Pipe Flow Analyser | Velocity, Reynolds number, Darcy friction factor and pressure drop for a pipe segment. Sweeps flow rate to draw the system curve. Exports every point to CSV. |
| **B** | Heat Transfer Calculator | Steady conduction through a flat wall (Fourier), and transient cooling of a body by convection (Newton) with a live cooling curve and a Biot-number validity check. |
| **C** | Rock & Fluid Data Dashboard | Upload a core-analysis CSV, screen it with live filters, read it through summary statistics, a porosity histogram and a porosity–permeability crossplot, then download the filtered subset. |
| **D** | — | Code quality: OOP core library, docstrings throughout, error handling on every input, 131 automated tests, deployment. |

### Module A — Pipe Flow Analyser

Solves the Darcy–Weisbach equation with a friction factor from Colebrook–White
(solved iteratively) or Swamee–Jain (explicit):

```
Re = ρVD/μ
1/√f = −2 log₁₀( (ε/D)/3.7 + 2.51/(Re√f) )     (turbulent)
f    = 64/Re                                    (laminar, exact)
ΔP   = ( f·L/D + ΣK )·ρV²/2 + ρgΔz
```

Six fluids and six pipe-wall materials are built in with reference properties,
auto-populated on selection and editable afterwards. Optional elevation change
and lumped fitting losses. Reports velocity, Re, flow regime, `f`, ΔP, head
loss, wall shear stress, hydraulic power, mass flow and field flow rate in
bbl/day. Warns on transitional flow, short `L/D`, and velocities outside normal
design practice.

### Module B — Heat Transfer Calculator

**Conduction (tab 1)** — Fourier's law for a single-layer plane wall, with the
resulting linear temperature profile plotted and the thermal resistance
reported so walls can be combined in series.

**Cooling (tab 2)** — the lumped-capacitance form of Newton's law of cooling:

```
T(t) = T∞ + (T₀ − T∞)·e^(−t/τ),   τ = ρVcₚ/(hA_s)
t    = −τ·ln[ (T_target − T∞)/(T₀ − T∞) ]
Bi   = hL_c/k,   L_c = V/A_s
```

The Biot number is computed and checked on every run. The lumped model is only
accurate for `Bi ≤ 0.1`; above that the app says so rather than quietly
returning a wrong answer. Impossible targets — at or beyond ambient, or on the
wrong side of the starting temperature — are explained rather than returned as
infinity or a crash. Every input carries a physical description, not just a
symbol.

### Module C — Rock & Fluid Data Dashboard

Accepts any delimited text file with a header row. Written for real exports
rather than idealised ones: it sniffs the delimiter, falls back to Latin-1 on a
decode failure, recognises alternative column spellings (`PHI`, `k_air`,
`Porosity (%)`, `Rock Type`…), drops blank and duplicated rows, converts
text columns to numbers when at least 80 % of values parse, and detects whether
porosity arrived as a fraction or a percentage — a silent hundred-fold error
otherwise. Every adjustment it makes is reported back to the user.

A 120-plug synthetic dataset is bundled, built from a facies-dependent
Kozeny–Carman-style log-linear porosity–permeability trend (see
`make_sample_data.py`), including deliberate gaps.

---

## Running it locally

```bash
git clone https://github.com/nellymensah975-max/pe262-capstone.git
cd pe262-capstone
pip install -r requirements.txt
streamlit run app.py
```

The app opens at <http://localhost:8501>.

### Running the tests

```bash
pytest -v                              # all 131 tests
pytest test_engineering.py -v          # physics only
pytest test_app.py -v                  # interface only
python -m doctest engineering.py dataio.py -v   # worked examples in docstrings
```

### Regenerating the sample dataset

```bash
python make_sample_data.py
```

---

## Project layout

```
pe262-capstone/
├── app.py                                  Landing page: equations, assumptions, reference data
├── engineering.py                          Core physics library — Fluid, Pipe, PlaneWall, LumpedBody
├── dataio.py                               CSV loading and cleaning for Module C
├── ui.py                                   Shared Streamlit helper for preset-driven inputs
├── theme.py                                Shared stylesheet and page-header helpers
├── make_sample_data.py                     Generates the bundled core-analysis dataset
├── pages/
│   ├── 1_Pipe_Flow_Analyser.py             Module A
│   ├── 2_Heat_Transfer_Calculator.py       Module B
│   └── 3_Rock_and_Fluid_Data_Dashboard.py  Module C
├── data/
│   └── sample_core_data.csv                120 synthetic core plugs, three facies
├── test_engineering.py                     83 physics tests
├── test_app.py                             48 interface tests
├── requirements.txt
├── AI_USAGE.md                             AI disclosure, independent verification, corrections
├── DEVELOPER_REPORT.md                     Source of the one-page submission PDF
└── .streamlit/config.toml                  Theme
```

### Why the code is split this way

The physics is in `engineering.py`, the data cleaning in `dataio.py`, and the
Streamlit pages contain only input collection, layout and presentation. That
separation is what makes the calculations testable: `pytest` can verify the
Colebrook solver against the Moody chart without a browser anywhere in sight.
It is also why `test_app.py` can exist as a *separate* concern — it checks that
correct physics has been wired into the interface correctly, which is a
different failure mode entirely.

---

## Object-oriented design

Four classes model the physical objects in the problem domain:

| Class | Represents | Key members |
| --- | --- | --- |
| `Fluid` | A Newtonian working fluid | `density`, `viscosity`, `kinematic_viscosity` |
| `Pipe` | A straight circular pipe | `area`, `relative_roughness`, `velocity()`, `reynolds()`, `friction_factor()`, `pressure_drop()`, `head_loss()`, `wall_shear_stress()`, `pumping_power()`, `analyse()`, `sweep_flow_rate()` |
| `PlaneWall` | A single-layer flat wall | `thermal_resistance`, `heat_flow()`, `heat_flux()`, `temperature_profile()` |
| `LumpedBody` | A solid cooling by convection | `time_constant`, `biot_number`, `is_lumped_valid`, `temperature_at()`, `time_to_temperature()`, `cooling_curve()`, `energy_released()` |

Validation lives in `__post_init__`, so an object cannot be constructed in a
non-physical state at all — a `Pipe` whose roughness exceeds its bore raises
immediately rather than producing a plausible-looking wrong number later.

---

## Verification

All calculations are verified, not assumed. The 131 tests fall into four kinds:

1. **Hand-worked examples.** Problems solved on paper, with the arithmetic
   written into the test docstring. The reference hydraulics case (water,
   20 L/s, 100 mm × 100 m steel → ΔP = 58.8 kPa) and the reference conduction
   case (200 mm concrete wall → 2100 W) are both reproduced on the pages
   themselves, under *"Verification against a hand-worked example"*.
2. **Analytical limits.** `f = 64/Re` in laminar flow, the Hagen–Poiseuille
   pressure drop `ΔP = 128μLQ/πD⁴` derived independently, and the 63.2 % rule
   at one time constant — all asserted to machine precision.
3. **Independent numerical solutions.** The Colebrook result is substituted
   back into its own implicit equation. The cooling ODE is integrated with a
   fourth-order Runge–Kutta march and required to reproduce the closed-form
   exponential. Wall shear stress is re-derived from a control-volume force
   balance. The cooling energy balance is closed by numerical integration.
4. **Invariants and round-trips.** `time_to_temperature` and `temperature_at`
   must be exact inverses. Friction factor must fall monotonically with Re and
   rise with roughness. Cooling must be monotonic. Exported CSVs must
   round-trip without loss of precision.

```
$ pytest -q
131 passed
```

---

## Deploying to Streamlit Community Cloud

1. Push this folder to a public GitHub repository.
2. Sign in at <https://share.streamlit.io> with the same GitHub account.
3. **New app** → select the repository and branch → set **Main file path** to
   `app.py`.
4. **Deploy.** Dependencies install automatically from `requirements.txt`; the
   `pages/` folder is picked up as the navigation sidebar with no extra config.
5. Paste the resulting URL into the **Live app** line at the top of this file
   and commit.

One deployment note worth knowing: `pandas.DataFrame.style` needs `jinja2`,
which is not a declared dependency here. The summary-statistics table therefore
uses `.round()` instead. This was caught by the interface tests before
deployment, not after.

---

## Assumptions and limits of validity

**Pipe flow** — steady, fully developed, single-phase, incompressible flow in a
circular pipe; constant properties; entrance effects neglected (correct for
`L/D` above roughly 50, and the app warns below it); the transitional band
`2300 < Re < 4000` is correlated with the turbulent expression and flagged;
minor losses lumped into one `ΣK` at the mean velocity.

**Conduction** — one-dimensional, steady state, single homogeneous layer,
constant `k`, no internal generation; surface temperatures prescribed, so
contact and film resistances are excluded.

**Transient cooling** — lumped capacitance (uniform body temperature), constant
`h` and properties, constant ambient; convection only, so a hot body in still
air will really cool faster than predicted because radiation is not modelled.

---

## Author

Nelly Mensah — PE 262, Computing & Software Engineering. Capstone project, 20 marks.

This application was substantially AI-generated and then verified against
hand-worked examples, analytical limits and independent numerical solutions.
The full disclosure, including three errors found and corrected, is in
[`AI_USAGE.md`](AI_USAGE.md).
