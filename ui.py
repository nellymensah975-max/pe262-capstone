"""
ui.py
=====

Small shared helpers for the Streamlit interface.

Only one problem is solved here, but it is solved in one place so all three
pages behave identically.

The preset problem
------------------
Several inputs in this app are *driven* by a selection: choosing "Crude oil"
should fill in that fluid's density and viscosity, choosing "Copper" should
fill in copper's thermal conductivity.  The fields must stay editable
afterwards, because an engineer will often want to nudge one property.

Streamlit makes this subtle.  A widget given a ``key`` is bound to
``st.session_state``, and from that point on the stored value wins — the
``value=`` argument is only ever used to seed the very first render.  So the
naive implementation, passing a fresh default on every re-run, silently stops
working the moment a key is added: the dropdown changes but the numbers do not.

:func:`apply_preset` fixes this by remembering the last selection and writing
new defaults into session state *before* the dependent widgets are created,
but only on the run where the selection actually changed.  Edits the user makes
in between are therefore preserved, and a fresh selection still repopulates.
"""

from __future__ import annotations

from typing import Any, Dict

import streamlit as st

__all__ = ["apply_preset", "seed_defaults"]


def seed_defaults(defaults: Dict[str, Any]) -> None:
    """Seed session-state values for keyed widgets on their first render only.

    Widgets that read their value from ``st.session_state`` should not also be
    given a ``value=`` argument, because the two can disagree.  Seeding here
    keeps the initial values in one readable place instead.

    Parameters
    ----------
    defaults : dict
        Mapping of widget key to the value it should start with.  Keys already
        present in session state are left untouched.

    Returns
    -------
    None
    """
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def apply_preset(driver_key: str, driver_value: Any,
                 dependents: Dict[str, Any]) -> bool:
    """Push preset values into dependent widgets when a selection changes.

    On the first run, and on every run where ``driver_value`` differs from the
    value seen last time, each entry in ``dependents`` is written into
    ``st.session_state``.  On all other runs nothing happens, so a value the
    user typed by hand survives until they change the driving selection again.

    This must be called *before* the dependent widgets are instantiated —
    Streamlit will not accept a session-state write to a key belonging to a
    widget that has already been created during the current run.

    Parameters
    ----------
    driver_key : str
        Key of the driving widget (a selectbox, typically).  Used to build the
        name of the hidden slot that remembers the previous selection.
    driver_value : Any
        The driving widget's current value.
    dependents : dict
        Mapping of dependent widget key to the value it should take whenever
        the driver changes.

    Returns
    -------
    bool
        ``True`` if the presets were applied on this run (that is, the
        selection changed), ``False`` otherwise.  Useful if the caller wants to
        show a note about what was repopulated.

    Examples
    --------
    ::

        material = st.selectbox("Material", options, key="mat")
        apply_preset("mat", material, {"k": LIBRARY[material]["k"]})
        conductivity = st.number_input("k (W/m·K)", key="k")
    """
    memo_key = f"_preset_memo_{driver_key}"
    if st.session_state.get(memo_key, object()) != driver_value:
        st.session_state[memo_key] = driver_value
        for key, value in dependents.items():
            st.session_state[key] = value
        return True
    return False
