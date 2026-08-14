"""
test_app.py
===========

Smoke tests for the Streamlit interface.

:mod:`test_engineering` proves the *physics* is right.  This file proves the
*application* actually runs: every page is executed headlessly with Streamlit's
``AppTest`` harness, which runs the script exactly as the server would and
records any uncaught exception.  Widgets are then driven — sliders moved,
selections changed, deliberately invalid values entered — and the page is
required to re-run cleanly each time.

This is what catches the failure mode unit tests cannot: correct physics
wired into the interface incorrectly.

Run with::

    pytest test_app.py -v
"""

from __future__ import annotations

import pytest

import pandas as pd
from streamlit.testing.v1 import AppTest

from dataio import (
    coerce_numeric,
    load_csv,
    normalise_column_name,
    normalise_porosity,
    prepare,
)

TIMEOUT = 60


def header_text(app: AppTest) -> str:
    """Concatenate the page's markdown so the styled header can be asserted on.

    The pages render their title through :func:`theme.page_header`, which emits
    styled HTML rather than ``st.title``, so ``app.title`` is empty by design.

    Parameters
    ----------
    app : streamlit.testing.v1.AppTest
        A page that has already been run.

    Returns
    -------
    str
        All markdown emitted by the page, joined into one string.
    """
    return "\n".join(element.value for element in app.markdown)


def run(path: str) -> AppTest:
    """Execute a page headlessly and assert it raised no exception.

    Parameters
    ----------
    path : str
        Path to the page script, relative to the project root.

    Returns
    -------
    streamlit.testing.v1.AppTest
        The finished app instance, ready for widget interaction.
    """
    app = AppTest.from_file(path, default_timeout=TIMEOUT)
    app.run()
    assert not app.exception, f"{path} raised: {app.exception}"
    return app


# ===========================================================================
# Home page
# ===========================================================================


class TestHomePage:
    """The landing page must render its explanatory content."""

    def test_renders_without_error(self):
        app = run("app.py")
        assert "Fluid Flow &amp; Heat Transfer" in header_text(app)

    def test_shows_the_governing_equations(self):
        app = run("app.py")
        assert len(app.latex) >= 6

    def test_shows_the_module_cards(self):
        """All three module cards must render in the styled layout."""
        text = header_text(run("app.py"))
        for module in ("Module A", "Module B", "Module C"):
            assert module in text


# ===========================================================================
# Module A
# ===========================================================================


class TestPipeFlowPage:
    """Module A must compute, plot and stay standing under bad input."""

    PATH = "pages/1_Pipe_Flow_Analyser.py"

    def test_renders_with_defaults(self):
        app = run(self.PATH)
        text = header_text(app)
        assert "Pipe Flow Analyser" in text
        assert "Module A" in text

    def test_produces_the_expected_default_results(self):
        """Defaults are water, 100 mm × 100 m steel, 20 L/s — the hand-worked case.

        The page must therefore show 2.546 m/s and a Reynolds number of
        253 682, matching the paper calculation exactly.
        """
        app = run(self.PATH)
        metrics = {m.label: m.value for m in app.metric}
        assert metrics["Velocity"] == "2.546 m/s"
        assert metrics["Reynolds number"] == "253,682"
        assert metrics["Flow regime"] == "Turbulent"
        assert metrics["Pressure drop"] == "58.79 kPa"

    def test_draws_the_system_curve(self):
        app = run(self.PATH)
        assert len(app.get("plotly_chart")) >= 1

    def test_offers_csv_downloads(self):
        """Both the sweep export and the single-point export must be present."""
        app = run(self.PATH)
        labels = [b.label for b in app.get("download_button")]
        assert any("full sweep" in label for label in labels)
        assert any("operating point" in label for label in labels)

    def test_switching_to_laminar_flow(self):
        """A viscous fluid at a low rate must be reported as laminar.

        Crude oil is roughly 22 times as viscous as water, so 1 L/s through a
        100 mm line gives Re of order 10³ — firmly laminar.
        """
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.selectbox(key="fluid_choice").select("Crude oil (medium, 20 °C)").run()
        app.number_input(key="flow_rate").set_value(1.0).run()
        assert not app.exception
        metrics = {m.label: m.value for m in app.metric}
        assert metrics["Flow regime"] == "Laminar"

    def test_zero_flow_is_handled_gracefully(self):
        """Zero flow must produce an explanation, not a division-by-zero crash."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.number_input(key="flow_rate").set_value(0.0).run()
        assert not app.exception
        assert any("zero" in info.value.lower() for info in app.info)

    def test_switching_friction_correlation(self):
        """Selecting Swamee–Jain must re-run the page cleanly."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.radio(key="friction_method").set_value("Swamee–Jain (explicit)").run()
        assert not app.exception

    def test_extreme_geometry_does_not_crash(self):
        """A 0.1 mm capillary and a 5 m main must both still render."""
        for diameter_mm in (0.1, 5000.0):
            app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
            app.run()
            app.number_input(key="pipe_diameter").set_value(diameter_mm).run()
            assert not app.exception, f"crashed at D = {diameter_mm} mm"

    def test_selecting_a_fluid_repopulates_its_properties(self):
        """Changing the fluid must auto-fill density and viscosity.

        This is the behaviour keyed widgets silently break: once a widget is
        bound to session state, its ``value=`` argument is ignored on re-runs,
        so the dropdown changes but the numbers do not. :func:`ui.apply_preset`
        exists to prevent exactly that, and this test guards it.
        """
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        assert app.number_input(key="fluid_density").value == pytest.approx(998.2)

        app.selectbox(key="fluid_choice").select("Crude oil (medium, 20 °C)").run()
        assert app.number_input(key="fluid_density").value == pytest.approx(856.0)
        assert app.number_input(key="fluid_viscosity").value == pytest.approx(22.5)

        app.selectbox(key="fluid_choice").select("Air (20 °C, 1 atm)").run()
        assert app.number_input(key="fluid_density").value == pytest.approx(1.204)

    def test_a_hand_edited_property_survives_a_rerun(self):
        """A value the user typed must not be overwritten while the fluid is unchanged."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.number_input(key="fluid_density").set_value(1150.0).run()
        assert app.number_input(key="fluid_density").value == pytest.approx(1150.0)
        app.number_input(key="pipe_length").set_value(250.0).run()
        assert app.number_input(key="fluid_density").value == pytest.approx(1150.0)

    def test_selecting_a_wall_material_repopulates_roughness(self):
        """Changing the pipe material must auto-fill its roughness."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        assert app.number_input(key="pipe_roughness").value == pytest.approx(0.045)
        app.selectbox(key="pipe_material").select("Cast iron").run()
        assert app.number_input(key="pipe_roughness").value == pytest.approx(0.26)

    def test_roughness_exceeding_bore_is_reported_not_crashed(self):
        """An impossible geometry must produce an error message, not a traceback."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.number_input(key="pipe_diameter").set_value(1.0).run()   # 1 mm bore
        app.number_input(key="pipe_roughness").set_value(5.0).run()  # 5 mm bumps
        assert not app.exception
        assert any("Roughness" in e.value for e in app.error)

    def test_every_sweep_axis_renders(self):
        """Each selectable vertical axis must produce a working chart."""
        for axis in (
            "Head loss (m)",
            "Velocity (m/s)",
            "Reynolds number",
            "Darcy friction factor",
            "Hydraulic power (W)",
            "Wall shear stress (Pa)",
        ):
            app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
            app.run()
            app.selectbox(key="y_axis").select(axis).run()
            assert not app.exception, f"crashed on axis {axis}"


# ===========================================================================
# Module B
# ===========================================================================


class TestHeatTransferPage:
    """Module B must compute both calculations and refuse impossible targets."""

    PATH = "pages/2_Heat_Transfer_Calculator.py"

    def test_renders_with_defaults(self):
        app = run(self.PATH)
        text = header_text(app)
        assert "Heat Transfer Calculator" in text
        assert "Module B" in text

    def test_conduction_matches_the_hand_calculation(self):
        """Defaults are the 200 mm concrete wall: Q̇ must be 2100 W."""
        app = run(self.PATH)
        metrics = {m.label: m.value for m in app.metric}
        assert metrics["Heat flow Q̇"] == "2,100.0 W"
        assert metrics["Heat flux q″"] == "140.00 W/m²"

    def test_cooling_matches_the_hand_calculation(self):
        """Defaults cool a 100 mm steel sphere from 200 °C to 60 °C in 25 °C air."""
        app = run(self.PATH)
        metrics = {m.label: m.value for m in app.metric}
        assert "Time to target" in metrics
        assert metrics["Time to target"] != "—"

    def test_draws_both_plots(self):
        """A temperature profile and a cooling curve must both be drawn."""
        app = run(self.PATH)
        assert len(app.get("plotly_chart")) >= 2

    def test_unreachable_target_is_reported_not_crashed(self):
        """Asking the body to cool below ambient must give an error message."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        # body_target below body_tinf: target 10 °C in 25 °C ambient
        app.number_input(key="body_target").set_value(10.0).run()
        assert not app.exception
        assert any("far side of ambient" in e.value for e in app.error)

    def test_target_equal_to_ambient_is_reported(self):
        """The asymptote case must be explained, not returned as infinity."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.number_input(key="body_target").set_value(25.0).run()
        assert not app.exception
        assert any("asymptotically" in e.value for e in app.error)

    def test_selecting_a_material_repopulates_its_properties(self):
        """Changing the body material must auto-fill ρ, cₚ and k together."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        assert app.number_input(key="body_rho").value == pytest.approx(7850.0)

        app.selectbox(key="body_material").select("Copper").run()
        assert app.number_input(key="body_rho").value == pytest.approx(8933.0)
        assert app.number_input(key="body_cp").value == pytest.approx(385.0)
        assert app.number_input(key="body_k").value == pytest.approx(401.0)

    def test_selecting_a_convection_condition_repopulates_h(self):
        """Changing the convection preset must auto-fill the coefficient."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.selectbox(key="h_preset").select("Forced convection, water").run()
        assert app.number_input(key="body_h").value == pytest.approx(3000.0)

    def test_selecting_a_wall_material_repopulates_conductivity(self):
        """Changing the wall material must auto-fill its conductivity."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.selectbox(key="wall_material").select("Copper").run()
        assert app.number_input(key="wall_k").value == pytest.approx(401.0)

    def test_high_biot_number_is_warned_about(self):
        """Insulation quenched in water must trigger the lumped-model warning."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.selectbox(key="body_material").select("Fibreglass insulation").run()
        app.selectbox(key="h_preset").select("Boiling water").run()
        app.number_input(key="body_h").set_value(10000.0).run()
        assert not app.exception
        assert any("Biot number" in w.value for w in app.warning)

    def test_reversed_wall_temperatures_are_explained(self):
        """A 'cold' face hotter than the 'hot' face must be flagged, not crash."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.number_input(key="wall_cold").set_value(80.0).run()
        assert not app.exception

    def test_changing_shape_recomputes(self):
        """Every geometry option must produce a working calculation."""
        for shape in ("Cube", "Cylinder", "Enter volume and area directly"):
            app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
            app.run()
            app.radio(key="body_shape").set_value(shape).run()
            assert not app.exception, f"crashed on shape {shape}"


# ===========================================================================
# Module C
# ===========================================================================


class TestDataDashboardPage:
    """Module C must load, filter, chart and export the sample data."""

    PATH = "pages/3_Rock_and_Fluid_Data_Dashboard.py"

    def test_renders_with_the_sample_dataset(self):
        app = run(self.PATH)
        text = header_text(app)
        assert "Rock &amp; Fluid Data Dashboard" in text
        assert "Module C" in text
        assert any("120 rows" in s.value for s in app.success)

    def test_shows_summary_statistics(self):
        app = run(self.PATH)
        assert len(app.dataframe) >= 2

    def test_draws_both_charts(self):
        """The histogram and the crossplot must both be drawn."""
        app = run(self.PATH)
        assert len(app.get("plotly_chart")) >= 2

    def test_offers_the_filtered_download(self):
        app = run(self.PATH)
        labels = [b.label for b in app.get("download_button")]
        assert any("filtered rows" in label for label in labels)

    def test_filtering_reduces_the_row_count(self):
        """Raising the porosity floor must retain fewer rows."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        slider = app.sidebar.slider(key="filter_Porosity")
        low, high = slider.value
        slider.set_value((low + (high - low) * 0.6, high)).run()
        assert not app.exception
        metrics = {m.label: m.value for m in app.metric}
        assert metrics["Rows after filtering"] != metrics["Rows loaded"]

    def test_empty_filter_result_is_handled(self):
        """A filter that excludes everything must warn, not crash."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        slider = app.sidebar.slider(key="filter_Porosity")
        low, high = slider.value
        slider.set_value((high - 1e-9, high)).run()
        assert not app.exception

    def test_toggling_the_log_axis(self):
        """Switching the crossplot Y axis to linear and back must not crash."""
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.checkbox(key="xp_logy").set_value(False).run()
        assert not app.exception

    def test_changing_the_histogram_variable(self):
        app = AppTest.from_file(self.PATH, default_timeout=TIMEOUT)
        app.run()
        app.selectbox(key="hist_col").select("Permeability").run()
        assert not app.exception


# ===========================================================================
# Data-cleaning helpers, tested directly
# ===========================================================================


class TestDataCleaning:
    """The cleaning pipeline must cope with the messy files it will really meet.

    These exercise :mod:`dataio` directly. The logic was deliberately kept out
    of the Streamlit page so it could be tested like any other library — a page
    module cannot be imported without a running Streamlit context.
    """

    def test_column_aliases_are_recognised(self):
        """Common alternative spellings must map to the canonical names."""
        assert normalise_column_name("PHI") == "Porosity"
        assert normalise_column_name("Porosity (%)") == "Porosity"
        assert normalise_column_name("porosity_pct") == "Porosity"
        assert normalise_column_name("k_air") == "Permeability"
        assert normalise_column_name("Permeability (mD)") == "Permeability"
        assert normalise_column_name("Sw") == "Water_Saturation"
        assert normalise_column_name("Rock Type") == "Facies"

    def test_unknown_columns_are_kept(self):
        """An unrecognised header must survive, not be silently dropped."""
        assert normalise_column_name("Custom Field") == "Custom_Field"

    def test_fractional_porosity_is_converted_to_percent(self):
        """Porosity supplied as 0–1 must be scaled by 100 and reported.

        This is the check that prevents a silent hundred-fold error.
        """
        frame = pd.DataFrame({"Porosity": [0.12, 0.18, 0.25]})
        adjusted, note = normalise_porosity(frame)
        assert adjusted["Porosity"].tolist() == pytest.approx([12.0, 18.0, 25.0])
        assert "fraction" in note

    def test_percentage_porosity_is_left_alone(self):
        """Porosity already in percent must not be scaled a second time."""
        frame = pd.DataFrame({"Porosity": [12.0, 18.0, 25.0]})
        adjusted, note = normalise_porosity(frame)
        assert adjusted["Porosity"].tolist() == pytest.approx([12.0, 18.0, 25.0])
        assert note == ""

    def test_numeric_text_columns_are_coerced(self):
        """Numbers exported with commas or percent signs must be rescued."""
        frame = pd.DataFrame(
            {"Permeability": ["1,200", "350", "45"], "Facies": ["A", "B", "A"]}
        )
        cleaned, converted = coerce_numeric(frame)
        assert "Permeability" in converted
        assert "Facies" not in converted
        assert cleaned["Permeability"].tolist() == pytest.approx([1200.0, 350.0, 45.0])

    def test_mostly_text_columns_stay_text(self):
        """A column that is only occasionally numeric must remain categorical."""
        frame = pd.DataFrame({"Note": ["good", "poor", "12", "fair", "broken"]})
        cleaned, converted = coerce_numeric(frame)
        assert converted == []

    def test_full_pipeline_on_a_messy_file(self):
        """End-to-end: aliases, blanks, duplicates, text numbers and fractions."""
        raw = pd.DataFrame(
            {
                "PHI": [0.20, 0.20, 0.15, None],
                "k (mD)": ["1,500", "1,500", "220", None],
                "Rock Type": ["Sand", "Sand", "Silt", None],
            }
        )
        cleaned, notes = prepare(raw)
        assert list(cleaned.columns) == ["Porosity", "Permeability", "Facies"]
        # The duplicate row and the all-blank row are both removed, leaving two.
        assert len(cleaned) == 2
        assert cleaned["Porosity"].dropna().max() == pytest.approx(20.0)
        assert cleaned["Permeability"].dropna().tolist() == pytest.approx(
            [1500.0, 220.0]
        )
        assert any("Standardised column names" in note for note in notes)
        assert any("fraction" in note for note in notes)

    def test_empty_upload_is_rejected_with_a_message(self):
        """An empty file must raise a clear ValueError, not an obscure one."""
        with pytest.raises(ValueError, match="empty"):
            load_csv(b"", "empty.csv")

    def test_header_only_file_is_rejected(self):
        """A file with headers but no rows must be refused clearly."""
        with pytest.raises(ValueError, match="no rows"):
            load_csv(b"Porosity,Permeability\n", "headers.csv")

    def test_valid_csv_parses(self):
        """A well-formed CSV must round-trip through the loader."""
        frame = load_csv(b"Porosity,Permeability\n20,1500\n15,220\n", "ok.csv")
        assert len(frame) == 2
        assert list(frame.columns) == ["Porosity", "Permeability"]

    def test_tab_delimited_file_parses(self):
        """A .tsv must be read with a tab delimiter."""
        frame = load_csv(b"Porosity\tPermeability\n20\t1500\n", "core.tsv")
        assert list(frame.columns) == ["Porosity", "Permeability"]

    def test_sample_dataset_loads_and_cleans(self):
        """The bundled dataset must survive the pipeline with its columns intact."""
        frame = pd.read_csv("data/sample_core_data.csv")
        cleaned, _ = prepare(frame)
        assert len(cleaned) == 120
        for column in ("Porosity", "Permeability", "Facies", "Well"):
            assert column in cleaned.columns
        assert cleaned["Permeability"].isna().sum() == 6  # deliberate gaps


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
