"""Flatten map and category data without mixing the two release vintages."""

import json
import re
import tarfile
from collections import defaultdict
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"


def normalize(name):
    return " ".join(
        re.sub(r"[^a-z0-9]+", " ", name.lower().replace("&", " and ")).split()
    )


def build(folder):
    rows = defaultdict(list)
    root = DATA / folder
    (archive,) = (root / "raw").glob("*.tar.gz")
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            if not member.isfile() or not member.name.endswith(".json"):
                continue
            parts = member.name.split("/")
            parts = parts[parts.index("data") + 1 :]
            view, kind = parts[:2]
            year, quarter = int(parts[-2]), int(parts[-1][0])
            state = (
                normalize(parts[parts.index("state") + 1])
                if "state" in parts
                else "india"
            )
            payload = json.load(tar.extractfile(member))
            assert payload["success"], member.name
            body = payload["data"]
            loc = {"year": year, "quarter": quarter, "state": state}
            rows["inventory"].append(dict(view=view, kind=kind, **loc))
            if view == "aggregated" and kind == "transaction":
                for category in body["transactionData"]:
                    (metric,) = category["paymentInstruments"]
                    rows["categories"].append(
                        dict(
                            **loc,
                            category=category["name"],
                            payment_count=metric["count"],
                            value_inr=metric.get("amount"),
                        )
                    )
            if view != "map":
                continue
            level = "state" if state == "india" else "district"
            if kind in ("transaction", "insurance"):
                values = []
                for item in body.get("hoverDataList") or []:
                    (metric,) = item["metric"]
                    values.append(
                        (
                            item["name"],
                            {
                                kind + "_count": metric["count"],
                                kind + "_value_inr": metric.get("amount"),
                            },
                        )
                    )
            else:
                values = []
                for name, detail in (body.get("hoverData") or {}).items():
                    entry = {
                        "registered_" + kind + "s": detail.get(
                            "registeredCount", detail.get("registeredUsers")
                        )
                    }
                    if "appOpens" in detail:
                        entry["app_opens"] = detail["appOpens"]
                    values.append((name, entry))
            for name, metrics in values:
                geo = (
                    {"state": normalize(name)}
                    if level == "state"
                    else {"state": state, "district": name}
                )
                rows[level + ":" + kind].append(
                    dict(year=year, quarter=quarter, **geo, **metrics)
                )
    for level in ("state", "district"):
        keys = ["state", "year", "quarter"] + (
            ["district"] if level == "district" else []
        )
        tables = [
            pd.DataFrame(v).set_index(keys)
            for k, v in rows.items()
            if k.startswith(level + ":")
        ]
        assert all(t.index.is_unique for t in tables)
        panel = pd.concat(tables, axis=1).sort_index()
        for metric in panel.columns.difference(
            ["transaction_value_inr", "insurance_value_inr"]
        ):
            panel[metric] = panel[metric].astype("Int64")
        panel.to_csv(root / (level + "_quarter.csv.gz"))
    cats = pd.DataFrame(rows["categories"]).sort_values(
        ["state", "year", "quarter", "category"]
    )
    assert not cats.duplicated(["state", "year", "quarter", "category"]).any()
    cats.to_csv(root / "transaction_categories.csv.gz", index=False)
    coverage = (
        pd.DataFrame(rows["inventory"])
        .groupby(["view", "kind", "year", "quarter"])
        .size()
    )
    coverage.rename("json_files").to_csv(root / "coverage.csv")


if __name__ == "__main__":
    for folder in ["phonepe_pulse", "phonepe_pulse_legacy"]:
        build(folder)
