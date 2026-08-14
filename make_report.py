"""Build the one-page developer report PDF for the PE 262 capstone submission."""
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph,
                               Spacer, Table, TableStyle)

ACCENT = colors.HexColor("#1d4ed8")
DARK = colors.HexColor("#0f172a")
GREY = colors.HexColor("#475569")
RULE = colors.HexColor("#cbd5e1")

styles = getSampleStyleSheet()
S = {}
S["title"] = ParagraphStyle("t", parent=styles["Normal"], fontName="Helvetica-Bold",
                            fontSize=15, leading=17.5, textColor=DARK, spaceAfter=2)
S["sub"] = ParagraphStyle("s", parent=styles["Normal"], fontName="Helvetica",
                          fontSize=8.4, leading=10.5, textColor=GREY, spaceAfter=1)
S["h"] = ParagraphStyle("h", parent=styles["Normal"], fontName="Helvetica-Bold",
                        fontSize=9.8, leading=11.5, textColor=ACCENT,
                        spaceBefore=7, spaceAfter=3.5)
S["b"] = ParagraphStyle("b", parent=styles["Normal"], fontName="Helvetica",
                        fontSize=8.25, leading=10.6, textColor=DARK,
                        alignment=TA_JUSTIFY, spaceAfter=4.5)
S["cell"] = ParagraphStyle("c", parent=styles["Normal"], fontName="Helvetica",
                           fontSize=7.4, leading=8.8, textColor=DARK)
S["cellh"] = ParagraphStyle("ch", parent=S["cell"], fontName="Helvetica-Bold",
                            textColor=colors.white)
S["foot"] = ParagraphStyle("f", parent=styles["Normal"], fontName="Helvetica-Oblique",
                           fontSize=7.2, leading=9, textColor=GREY, spaceBefore=5)

story = []
A = story.append

A(Paragraph("Developer Report &mdash; Fluid Flow &amp; Heat Transfer Engineering Suite", S["title"]))
A(Paragraph("PE 262 Capstone Project &nbsp;&bull;&nbsp; Nelly Mensah &nbsp;&bull;&nbsp; August 2026", S["sub"]))
A(Paragraph("Live app: <font color='#1d4ed8'>pe262-capstone-bxcnry5sscmappskwc8xrvy.streamlit.app</font>"
            " &nbsp;&bull;&nbsp; Repository: "
            "<font color='#1d4ed8'>github.com/nellymensah975-max/pe262-capstone</font>"
            " &nbsp;&bull;&nbsp; 131 automated tests passing", S["sub"]))
A(Spacer(1, 3))

# ---------------- Insight ----------------
A(Paragraph("1 &nbsp;&middot;&nbsp; An engineering insight the app reveals", S["h"]))
A(Paragraph(
    "<b>Pipe diameter is not one design variable among several &mdash; it dominates every other one, "
    "and the app makes that impossible to ignore.</b> Sweeping bore at a fixed 20 L/s of water through "
    "1 km of commercial steel gives:", S["b"]))

rows = [
    ["Bore", "Velocity", "Reynolds no.", "Friction factor", "Pressure drop", "Pumping power"],
    ["50 mm", "10.19 m/s", "5.07 &times; 10<super>5</super>", "0.01978", "20 484 kPa", "410 kW"],
    ["75 mm", "4.53 m/s", "3.38 &times; 10<super>5</super>", "0.01862", "2 539 kPa", "51 kW"],
    ["100 mm", "2.55 m/s", "2.54 &times; 10<super>5</super>", "0.01816", "588 kPa", "11.8 kW"],
    ["150 mm", "1.13 m/s", "1.69 &times; 10<super>5</super>", "0.01809", "77 kPa", "1.5 kW"],
    ["200 mm", "0.64 m/s", "1.27 &times; 10<super>5</super>", "0.01841", "19 kPa", "0.4 kW"],
]
data = [[Paragraph(c, S["cellh"] if i == 0 else S["cell"]) for c in r] for i, r in enumerate(rows)]
tbl = Table(data, colWidths=[20*mm, 24*mm, 28*mm, 30*mm, 30*mm, 29*mm], hAlign="LEFT")
tbl.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), DARK),
    ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#dbeafe")),
    ("ROWBACKGROUNDS", (0, 1), (-1, 2), [colors.white, colors.HexColor("#f8fafc")]),
    ("ROWBACKGROUNDS", (0, 4), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ("GRID", (0, 0), (-1, -1), 0.4, RULE),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ("TOPPADDING", (0, 0), (-1, -1), 2.6),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
    ("LEFTPADDING", (0, 0), (-1, -1), 4),
]))
A(tbl)
A(Spacer(1, 4))
A(Paragraph(
    "Halving the bore from 100 mm to 50 mm multiplies the pressure drop by <b>34.8</b>, and the pumping "
    "power with it. Doubling it to 200 mm cuts the drop by a factor of 32.", S["b"]))
A(Paragraph(
    "The exponent is the point. Fitting the sweep gives &Delta;P &prop; D<super>-5.12</super>, and "
    "Darcy&ndash;Weisbach explains why almost exactly: at fixed volumetric flow V = Q/A &prop; "
    "D<super>-2</super>, so V<super>2</super> &prop; D<super>-4</super>, which combined with the explicit "
    "L/D term gives &Delta;P &prop; D<super>-5</super> before the friction factor has moved at all. The "
    "observed &minus;5.12 rather than a clean &minus;5 is the friction factor itself drifting, climbing "
    "from 0.01809 to 0.01978 as the bore narrows because relative roughness &epsilon;/D rises faster than "
    "the Reynolds-number effect relieves it.", S["b"]))
A(Paragraph(
    "What makes this worth stating is the <b>asymmetry in the consequences of being wrong</b>. "
    "Underestimating the required flow rate by 10&nbsp;% costs about 20&nbsp;% in pressure &mdash; "
    "recoverable with a bigger pump. Specifying a bore 20&nbsp;% too small costs a factor of three, which "
    "usually is not recoverable at all: the pump does not exist, or the line is already in the ground. "
    "That table is the argument for spending money on diameter at the design stage, and it appears in "
    "about ten seconds of moving one slider. The same structure governs Module B, where cooling time "
    "scales with &rho;Vc<sub>p</sub>/(hA<sub>s</sub>) &mdash; volume over surface area. Geometry, not "
    "material choice, is again the dominant term.", S["b"]))

# ---------------- Challenge ----------------
A(Paragraph("2 &nbsp;&middot;&nbsp; A technical challenge I overcame", S["h"]))
A(Paragraph(
    "<b>Adding <font face='Courier'>key</font> arguments so the widgets could be tested silently broke "
    "the auto-population the brief requires &mdash; and it broke in the worst possible way.</b>", S["b"]))
A(Paragraph(
    "Module A must fill in a fluid's density and viscosity when it is selected, while keeping both "
    "editable. The obvious implementation passes the preset as the widget's "
    "<font face='Courier'>value=</font>, recomputed on each run. That works perfectly until the widgets "
    "are given keys so the interface tests can address them by name rather than position. A keyed widget "
    "binds to <font face='Courier'>st.session_state</font>, and from that moment the stored value wins: "
    "<font face='Courier'>value=</font> is only consulted to seed the first render.", S["b"]))
A(Paragraph(
    "So selecting &ldquo;Crude oil&rdquo; changed the dropdown while density stayed at water's "
    "998.2 kg/m<super>3</super>. Nothing errored. Nothing looked wrong. The app simply computed a "
    "confident, precise Reynolds number for a fluid that was not the one on screen &mdash; off by a "
    "factor of 22 in viscosity, enough to move the flow from laminar to turbulent and change the "
    "friction factor by an order of magnitude.", S["b"]))
A(Paragraph(
    "The fix is <font face='Courier'>ui.apply_preset()</font>, which remembers the previous selection and "
    "writes new defaults into session state <i>only</i> on the run where the selection actually changed. "
    "Presets repopulate; a value typed by hand survives every unrelated re-run in between. Two things "
    "were more instructive than the fix. First, the bug was introduced by making the code <i>more</i> "
    "testable &mdash; the naive version is correct right up to the moment you try to verify it. Second, "
    "it was found by a test that changes the dropdown and reads back the number, not by using the app, "
    "where the wrong value is entirely plausible.", S["b"]))
A(Paragraph(
    "The same test run caught two more issues before deployment rather than after: "
    "<font face='Courier'>DataFrame.style</font> silently depends on jinja2, which is not in "
    "<font face='Courier'>requirements.txt</font> and would have crashed Module C on Streamlit Cloud "
    "while working fine locally; and a misplaced keyword argument that was a hard syntax error only "
    "reachable when the page was executed. Writing 48 interface tests alongside the 83 physics tests was "
    "the difference between finding those three in an afternoon and finding them in front of a marker.",
    S["b"]))

# ---------------- Future ----------------
A(Paragraph("3 &nbsp;&middot;&nbsp; One thing I would add with more time", S["h"]))
A(Paragraph(
    "<b>A pump-curve intersection, turning the analyser into a design tool.</b> The app currently answers "
    "&ldquo;what pressure does this flow rate cost?&rdquo;. The question an engineer actually has is the "
    "reverse: &ldquo;given this pump, what flow rate will I get?&rdquo; The operating point is where the "
    "pump's head&ndash;flow curve crosses the system curve the app already draws, so most of the "
    "machinery is in place. I would let the user enter a manufacturer's curve as three points, fit "
    "H = a &minus; bQ<super>2</super>, solve for the intersection with Brent's method, and plot both "
    "curves with the operating point marked. That single addition converts the module from a calculator "
    "into something you would size a pump with, and it would expose NPSH margin &mdash; where real pump "
    "selections go wrong.", S["b"]))
A(Paragraph(
    "Two smaller additions would follow. Module B ignores radiation, so a hot body in still air really "
    "cools faster than predicted; adding an &epsilon;&sigma;(T<super>4</super> &minus; "
    "T<sub>sur</sub><super>4</super>) term would force a numerical integration in place of the closed "
    "form, a worthwhile trade above roughly 200&nbsp;&deg;C. And Module C would benefit from a Winland "
    "R35 calculation to turn the porosity&ndash;permeability crossplot into flow-unit classification "
    "&mdash; the natural next question once the three facies are seen to separate on the log axis.",
    S["b"]))

A(Paragraph(
    "This application was substantially AI-generated, then verified against hand-worked examples, "
    "analytical limits and independent numerical solutions. The full disclosure, including three errors "
    "found and corrected, is in AI_USAGE.md.", S["foot"]))


def decorate(canvas, doc):
    """Draw the accent rule at the top of the page."""
    canvas.saveState()
    canvas.setStrokeColor(ACCENT)
    canvas.setLineWidth(2.2)
    y = A4[1] - 13 * mm
    canvas.line(15 * mm, y, A4[0] - 15 * mm, y)
    canvas.restoreState()


doc = BaseDocTemplate("PE262_Developer_Report.pdf", pagesize=A4,
                      leftMargin=15*mm, rightMargin=15*mm,
                      topMargin=16*mm, bottomMargin=12*mm,
                      title="PE 262 Capstone - Developer Report",
                      author="Nelly Mensah")
frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
doc.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=decorate)])
doc.build(story)
print("built")
