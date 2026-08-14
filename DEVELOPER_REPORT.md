# Developer Report

**Fluid Flow & Heat Transfer Engineering Suite** — PE 262 Capstone
Nelly Mensah · August 2026

**Live app:** <https://pe262-capstone-bxcnry5sscmappskwc8xrvy.streamlit.app/> · **Repository:** <https://github.com/nellymensah975-max/pe262-capstone>

---

## One interesting engineering insight the app reveals

**Pipe diameter is not one design variable among several — it dominates every
other one, and the app makes that impossible to ignore.**

Sweeping bore at a fixed 20 L/s of water through 1 km of commercial steel:

| Bore | Velocity | Reynolds number | Friction factor | Pressure drop | Pumping power |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50 mm | 10.19 m/s | 5.07 × 10⁵ | 0.01978 | **20 484 kPa** | 410 kW |
| 75 mm | 4.53 m/s | 3.38 × 10⁵ | 0.01862 | 2 539 kPa | 51 kW |
| 100 mm | 2.55 m/s | 2.54 × 10⁵ | 0.01816 | **588 kPa** | 11.8 kW |
| 150 mm | 1.13 m/s | 1.69 × 10⁵ | 0.01809 | 77 kPa | 1.5 kW |
| 200 mm | 0.64 m/s | 1.27 × 10⁵ | 0.01841 | 19 kPa | 0.4 kW |

Halving the bore from 100 mm to 50 mm multiplies the pressure drop by **34.8**
and the pumping power with it. Doubling it from 100 mm to 200 mm cuts the drop
by a factor of 32.

The exponent is the point. Fitting the sweep gives ΔP ∝ D⁻⁵·¹², and the
Darcy–Weisbach equation explains why almost exactly. At fixed volumetric flow,
V = Q/A ∝ D⁻², so V² ∝ D⁻⁴; combined with the explicit L/D term that gives
ΔP ∝ D⁻⁵ before the friction factor has moved at all. The observed −5.12 rather
than a clean −5 is the friction factor itself drifting: it climbs from 0.01809
to 0.01978 as the bore narrows, because relative roughness ε/D rises while
Reynolds number rises too, and in this range the roughness effect wins.

What makes this worth stating is the *asymmetry in the consequences of being
wrong*. Underestimating the required flow rate by 10 % costs about 20 % in
pressure — recoverable with a bigger pump. Specifying a bore 20 % too small
costs a factor of three, which is usually not recoverable at all: the pump does
not exist, or the line is already in the ground. The table above is the argument
for spending the extra money on diameter at the design stage, and it is
visible on the page in about ten seconds of moving one slider.

The same structure appears in Module B. A body's cooling time scales with
ρVcₚ/(hA_s) — volume over surface area — so halving a sphere's diameter roughly
halves the time to cool. Geometry, not material choice, is again the dominant
term.

---

## One technical challenge I overcame

**Adding `key` arguments to widgets so they could be tested silently broke the
auto-population the brief requires — and it broke in the worst possible way.**

Module A must fill in a fluid's density and viscosity when it is selected, while
keeping both editable. The obvious implementation passes the preset as the
widget's `value=`, recomputed from the dropdown on each run. That works
perfectly — until the widgets are given `key`s so the interface tests can
address them by name rather than by position.

A keyed widget is bound to `st.session_state`, and from that moment the stored
value wins: `value=` is only consulted to seed the very first render. So
selecting "Crude oil" changed the dropdown while density stayed at water's
998.2 kg/m³. Nothing errored. Nothing looked wrong. The app simply computed a
confident, precise Reynolds number for a fluid that was not the one on screen —
off by a factor of 22 in viscosity, which moves the flow from laminar to
turbulent and changes the friction factor by an order of magnitude.

The fix is `ui.apply_preset()`. It stores the previous selection in a hidden
session-state slot and writes new defaults into the dependent widgets *only* on
the run where the selection actually changed. Presets therefore repopulate, and
a value the engineer typed by hand survives every unrelated re-run in between.

Two things about this were more instructive than the fix itself. First, the bug
was introduced by making the code *more* testable — the naive version is correct
right up to the moment you try to verify it. Second, it was found by a test that
changes the dropdown and reads back the number, not by using the app, where the
wrong number is entirely plausible. Six tests now guard the behaviour across
both pages.

The same test run caught two more issues before deployment rather than after:
`pandas.DataFrame.style` silently depends on `jinja2`, which is not in
`requirements.txt` and would have crashed Module C on Streamlit Cloud while
working fine locally; and a misplaced keyword argument that was a hard syntax
error only reachable when the page was actually executed. Writing 47 interface
tests alongside the 83 physics tests was the difference between finding those
three in an afternoon and finding them in front of a marker.

---

## One thing I would add with more time

**A pump-curve intersection, turning the analyser into a design tool.**

The app currently answers "what pressure does this flow rate cost?". The
question an engineer actually has is the reverse: "given this pump, what flow
rate will I get?" The operating point is where the pump's head–flow curve
crosses the system curve the app already draws — so most of the machinery is in
place. I would let the user enter a manufacturer's curve as three points, fit a
quadratic H = a − bQ², solve for the intersection with Brent's method, and plot
both curves with the operating point marked. That single addition converts the
module from a calculator into something you would size a pump with, and it would
also expose NPSH margin, which is where real pump selections go wrong.

Two smaller additions I would make next. Module B ignores radiation, so a hot
body in still air really cools faster than predicted; adding an εσ(T⁴ − T_sur⁴)
term would require a numerical integration instead of the closed form, which is
a worthwhile trade for accuracy above about 200 °C. And Module C would benefit
from a Winland R35 calculation to convert the porosity–permeability crossplot
into flow-unit classification — the natural next question once you have seen the
three facies separate on the log axis.
