"""Places to stay per district, from the OpenStreetMap extract that `fetch_osm_lodging.py` saves.

A place belongs to the geoBoundaries district polygon that holds its point (the centre, for a building
outline). Pulse districts that share one polygon (a district created after 2021 and its parent) carry the
same row. `lodging` counts hotels, guest houses, hostels, motels, resorts, chalets and holiday apartments;
`hotels` counts the tag "hotel" alone. Run as `python -I prepare_osm_lodging.py` from `analysis/`: the
script adds its own folder to the import path, so nothing is loaded from beside the downloaded file.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
import shapely
from prepare_district_crosswalk import FOLDER as BOUNDARIES
from prepare_district_crosswalk import load
from prepare_ookla_speedtest import holder
from prepare_pulse import DATA

FOLDER = DATA / "osm_lodging"


def main():
    elements = json.loads((FOLDER / "raw" / "india_lodging_overpass.json").read_text())["elements"]
    rows = []
    for e in elements:
        where = e if e["type"] == "node" else e.get("center")
        if where and "lat" in where:
            rows.append((e["type"], e["id"], where["lat"], where["lon"], e.get("tags", {}).get("tourism")))
    places = pd.DataFrame(rows, columns=["kind", "id", "lat", "lon", "tourism"]).drop_duplicates(["kind", "id"])
    polygons = load()[0].sort_values(["state", "district"], ignore_index=True)
    owner, doubles = holder(shapely.STRtree(shapely.points(places.lon.to_numpy(), places.lat.to_numpy())), polygons.geometry)
    places["polygon"] = owner
    inside = places[places.polygon.ge(0)]
    print(f"{len(places)} mapped places in the box, {len(inside)} in an Indian district polygon, {doubles} on a shared edge")
    print(inside.tourism.value_counts().to_string())

    counts = pd.DataFrame({"lodging": inside.groupby("polygon").size(), "hotels": inside[inside.tourism.eq("hotel")].groupby("polygon").size()})
    counts = counts.reindex(range(len(polygons))).fillna(0).astype(int)
    pulse = pd.read_csv(BOUNDARIES / "pulse_district_centroids.csv")
    pulse = pulse[pulse.polygon_source.ne("none")]
    number = {key: i for i, key in enumerate(zip(polygons.state, polygons.district))}
    pulse = pulse.assign(polygon=[number[key] for key in zip(pulse.state, pulse.polygon_name)])
    out = pulse[["state", "district", "polygon_name", "districts_sharing_polygon", "area_km2", "polygon"]].merge(counts, left_on="polygon", right_index=True).drop(columns="polygon")
    assert out.drop_duplicates(["state", "polygon_name"]).lodging.sum() == len(inside)
    out.to_csv(FOLDER / "district.csv", index=False)
    print(out.sort_values("lodging", ascending=False).head(12).to_string(index=False))
    print("districts with none mapped:", int(out.lodging.eq(0).sum()), "of", len(out), "; median", out.lodging.median())


if __name__ == "__main__":
    main()
