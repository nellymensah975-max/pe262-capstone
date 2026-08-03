"""
make_sample_data.py
===================

Generate the synthetic core-analysis dataset bundled with Module C.

The dataset is *synthetic but not arbitrary*: it is built from the physical
relationships that govern real reservoir rock, so the dashboard demonstrates
genuine behaviour rather than noise.

Construction
------------
* Three facies with distinct depositional character: a clean, well-sorted
  channel sand; a poorer shoreface sand; and a tight, cemented interval.
* Porosity is drawn from a truncated normal distribution per facies.
* Permeability follows the Kozeny–Carman-style log-linear trend
  ``log10(k) = a + b * porosity``, with facies-dependent slope and intercept
  and log-normal scatter — which is why permeability spans four orders of
  magnitude while porosity spans a factor of three.
* Water saturation follows an inverse-permeability relationship, reproducing
  the observed rule that tight rock holds more irreducible water.
* A handful of permeability values are deleted, because real core reports
  always have gaps and the dashboard should be seen coping with them.

Run with::

    python make_sample_data.py
"""

from __future__ import annotations

import numpy as np
import pandas as pd

RANDOM_SEED = 262  # Fixed so the dataset is reproducible, as course data should be.

#: Per-facies parameters.
#: ``phi_mean``/``phi_sd``  — porosity in percent.
#: ``a``/``b``              — coefficients of log10(k) = a + b*phi.
#: ``scatter``              — standard deviation of log10(k) about the trend.
FACIES = {
    "Channel sand": {
        "n": 48,
        "phi_mean": 24.0,
        "phi_sd": 3.2,
        "a": -1.30,
        "b": 0.165,
        "scatter": 0.22,
        "depth_from": 2450.0,
        "depth_to": 2495.0,
    },
    "Shoreface sand": {
        "n": 45,
        "phi_mean": 17.5,
        "phi_sd": 3.0,
        "a": -1.55,
        "b": 0.160,
        "scatter": 0.28,
        "depth_from": 2495.0,
        "depth_to": 2540.0,
    },
    "Cemented sand": {
        "n": 27,
        "phi_mean": 9.0,
        "phi_sd": 2.4,
        "a": -1.95,
        "b": 0.150,
        "scatter": 0.32,
        "depth_from": 2540.0,
        "depth_to": 2570.0,
    },
}


def generate() -> pd.DataFrame:
    """Build the synthetic core-analysis dataset.

    Returns
    -------
    pandas.DataFrame
        Columns: ``Sample_ID``, ``Well``, ``Depth_m``, ``Facies``,
        ``Porosity``, ``Permeability``, ``Water_Saturation``,
        ``Grain_Density``.
    """
    rng = np.random.default_rng(RANDOM_SEED)
    records: list[dict] = []
    sample_number = 1

    for facies, parameters in FACIES.items():
        count = int(parameters["n"])

        porosity = rng.normal(
            parameters["phi_mean"], parameters["phi_sd"], size=count
        )
        porosity = np.clip(porosity, 2.0, 34.0)

        log_permeability = (
            parameters["a"]
            + parameters["b"] * porosity
            + rng.normal(0.0, parameters["scatter"], size=count)
        )
        permeability = 10.0 ** log_permeability

        # Irreducible water rises as permeability falls (Timur-like behaviour).
        water_saturation = np.clip(
            0.62 - 0.115 * np.log10(np.maximum(permeability, 1e-4))
            + rng.normal(0.0, 0.035, size=count),
            0.05,
            0.95,
        )

        depths = np.sort(
            rng.uniform(parameters["depth_from"], parameters["depth_to"], size=count)
        )
        grain_density = rng.normal(2.65, 0.02, size=count)

        for index in range(count):
            records.append(
                {
                    "Sample_ID": f"P-{sample_number:03d}",
                    "Well": "NELLY-1" if depths[index] < 2510 else "NELLY-2",
                    "Depth_m": round(float(depths[index]), 2),
                    "Facies": facies,
                    "Porosity": round(float(porosity[index]), 2),
                    "Permeability": round(float(permeability[index]), 3),
                    "Water_Saturation": round(float(water_saturation[index]), 3),
                    "Grain_Density": round(float(grain_density[index]), 3),
                }
            )
            sample_number += 1

    frame = pd.DataFrame(records).sort_values("Depth_m").reset_index(drop=True)

    # Real core reports have gaps: blank out a few permeability readings.
    missing_indices = rng.choice(len(frame), size=6, replace=False)
    frame.loc[missing_indices, "Permeability"] = np.nan

    return frame


def main() -> None:
    """Generate the dataset and write it to ``data/sample_core_data.csv``.

    Returns
    -------
    None
    """
    frame = generate()
    output = "data/sample_core_data.csv"
    frame.to_csv(output, index=False)
    print(f"Wrote {len(frame)} rows to {output}")
    print(frame.groupby("Facies")[["Porosity", "Permeability"]].describe().T)


if __name__ == "__main__":
    main()
