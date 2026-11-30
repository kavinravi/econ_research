"""Build monthly PhonePe and all-app UPI tables from the archived Payments Report files."""

import json
from decimal import Decimal
from pathlib import Path

import pandas as pd

from prepare_sources import save, state

FOLDER = Path(__file__).resolve().parents[1] / "data" / "npci_upi"


def load(path):
    return json.loads(path.read_text(), parse_float=Decimal)


def payments(month, count, crore):
    return {
        "year": int(month[:4]),
        "month": int(month[5:]),
        "transaction_count": count,
        "transaction_value_inr": None if crore is None else int(crore * 10_000_000),
    }


def write(name, rows, keys):
    frame = pd.DataFrame(rows)
    for col in ["transaction_count", "transaction_value_inr"]:
        frame[col] = pd.array([row[col] for row in rows], dtype="Int64")
        assert frame[col].dropna().ge(0).all()
    save("npci_upi", name, frame, keys + ["year", "month"])


def main():
    raw = FOLDER / "raw"
    phonepe = load(raw / "phonepe.json")
    archived = set(phonepe["archived"])
    india = []
    for values in phonepe["months"]:
        row = dict(zip(phonepe["cols"], values, strict=True))
        record = payments(row["ym"], row["vol"], row["val"])
        record["from_archived_table"] = row["ym"] in archived
        india.append(record)
    write("phonepe_india_month.csv", india, [])

    states, districts = [], []
    for entry in load(raw / "states_index.json")["states"]:
        history = load(raw / "states" / (entry["slug"] + ".json"))
        assert history["slug"] == entry["slug"]
        geography = state(history["name"])
        for month, count, crore, _share in history["months"]:
            states.append({"state": geography, **payments(month, count, crore)})
        for district, periods in history["district_hist"].items():
            for month, count, crore in periods:
                districts.append({
                    "state": geography,
                    "district_source_slug": district,
                    **payments(month, count, crore),
                })
    write("all_upi_state_month.csv", states, ["state"])
    write("all_upi_district_month.csv", districts, ["state", "district_source_slug"])


if __name__ == "__main__":
    main()
