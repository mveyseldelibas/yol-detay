"""Yol uzeri noktalar (OSM, ODbL): yaya gecidi, trafik isigi, dur/yol ver, otobus duragi, hiz kesici.
Il siniri yerine il yol katmaninin kapsama kutusu kullanilir (Overpass bbox). Cikti: veri/nokta_<il>.parquet
Kullanim: python nokta_cek.py <il_no> ..."""
import json, os, sys, time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
import shapely

K = Path(__file__).resolve().parents[1]
A = Path(os.environ.get("YD_ATLAS", K.parent / "turkiye-3b-atlas"))  # atlas: cikti/yol, cikti/bina, ham/osm_il
UA = {"User-Agent": "tr-yol-detay/1.0 (open data research)"}
SORGU = """[out:json][timeout:600];
(node["highway"~"^(crossing|traffic_signals|stop|give_way|bus_stop|speed_camera)$"]({s},{w},{n},{e});
 node["crossing"]({s},{w},{n},{e});
 node["traffic_calming"]({s},{w},{n},{e});
 node["public_transport"="platform"]["bus"="yes"]({s},{w},{n},{e}););
out body;"""


def cek(q):
    for d in range(6):
        u = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"][d % 2]
        try:
            r = requests.post(u, data={"data": q}, headers=UA, timeout=900)
            if r.ok: return r.json()["elements"]
            print("http", r.status_code, flush=True)
        except Exception as ex:
            print("hata", ex, flush=True)
        time.sleep(20 * (d + 1))
    raise SystemExit("overpass yanit vermedi")


def tur(t):
    h, c = t.get("highway"), t.get("crossing")
    if h == "traffic_signals": return "isik"
    if h == "crossing" or c:
        if c in ("traffic_signals",) or t.get("crossing:signals") == "yes": return "gecit_isikli"
        if c in ("unmarked", "no"): return "gecit_cizgisiz"
        return "gecit"
    if h in ("stop", "give_way"): return h
    if h == "bus_stop" or t.get("public_transport") == "platform": return "durak"
    if h == "speed_camera": return "radar"
    if t.get("traffic_calming"): return "hiz_kesici"
    return "diger"


def il(il_no):
    y = gpd.read_parquet(A / "cikti" / "yol" / f"il={il_no}" / "yol.parquet", columns=["geometry"])
    w, s, e, n = y.total_bounds
    el = cek(SORGU.format(s=s, w=w, n=n, e=e))
    sinir = shapely.union_all(shapely.buffer(y.geometry.values, 0.0005, quad_segs=1)); shapely.prepare(sinir)
    rows = [{"osm_id": x["id"], "tur": tur(x.get("tags", {})), "etiket": json.dumps(x.get("tags", {}), ensure_ascii=False),
             "geometry": shapely.Point(x["lon"], x["lat"])} for x in el]
    g = gpd.GeoDataFrame(rows, geometry="geometry", crs=4326) if rows else gpd.GeoDataFrame(columns=["osm_id", "tur", "etiket", "geometry"], crs=4326)
    g = g[shapely.contains_xy(sinir, g.geometry.x.values, g.geometry.y.values)].reset_index(drop=True)  # il yollarina yakin
    (K / "veri").mkdir(exist_ok=True); g.to_parquet(K / "veri" / f"nokta_{il_no}.parquet")
    print(il_no, len(g), g.tur.value_counts().to_dict(), flush=True)


if __name__ == "__main__":
    for a in sys.argv[1:]: il(a)
