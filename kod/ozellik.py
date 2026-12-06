"""TR-Yol-Detay: il bazinda tasit yollari icin ozellik tablosu.
Kaynaklar: atlas yol katmani (OSM, sinif, uzunluk), ham OSM etiketleri (oneway, lanes, width, maxspeed, sidewalk, lit,
surface, turn:lanes), atlas bina tabanlari (OSM + Microsoft Global ML Building Footprints).
Bina arasi koridor: yol boyunca her 10 m'de bir nokta; iki yana 40 m'lik dik isin; isinin ilk kestigi binaya uzaklik.
Yol basina: sol/sag medyan uzaklik, iki yanda bina bulunan nokta orani, koridor = sol + sag (iki yan da varsa).
Cikti: veri/ozellik_<il>.parquet (WGS84 geometri + ozellikler). Kullanim: python ozellik.py <il_no> [--etiketli]"""
import json, os, sys, time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely

K = Path(__file__).resolve().parents[1]
A = Path(os.environ.get("YD_ATLAS", K.parent / "turkiye-3b-atlas"))  # atlas: cikti/yol, cikti/bina, ham/osm_il
OUT = K / "veri"; OUT.mkdir(exist_ok=True)
TASIT = ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "service",
         "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"]
ETIKET = ["oneway", "lanes", "lanes:forward", "lanes:backward", "width", "maxspeed", "sidewalk", "lit", "surface",
          "turn:lanes", "parking:both", "parking:left", "parking:right", "junction", "bridge"]
ISIN, ADIM = 40.0, 10.0


def sayi(v):
    try:
        return float(str(v).split(";")[0].replace(",", ".").replace("m", "").strip())
    except Exception:
        return np.nan


def utm(lon):
    return 32600 + int((lon + 180) // 6) + 1


def ham_etiket(il_no, idler):
    t = pq.read_table(A / "ham" / "osm_il" / "yol" / f"il={il_no}", columns=["osm_id", "t"]).to_pydict()
    ids = set(int(i) for i in idler); out = {}
    for i, s in zip(t["osm_id"], t["t"]):
        if i in ids:
            d = json.loads(s); out[i] = {k: d.get(k) for k in ETIKET}
    return pd.DataFrame.from_dict(out, orient="index")


def koridor(lines_m, bina_m):
    """lines_m: metrik LineString dizisi. Donus: (sol_med, sag_med, iki_yan_oran, nokta_sayisi)."""
    tree = shapely.STRtree(bina_m)
    L = shapely.length(lines_m)
    yi, dd = [], []
    for i, l in enumerate(L):
        d = np.arange(ADIM / 2, l, ADIM) if l > ADIM else np.array([l / 2])
        yi.append(np.full(len(d), i)); dd.append(d)
    yi = np.concatenate(yi); dd = np.concatenate(dd)
    p = shapely.line_interpolate_point(lines_m[yi], dd)
    a = shapely.line_interpolate_point(lines_m[yi], np.maximum(dd - 1, 0)); b = shapely.line_interpolate_point(lines_m[yi], np.minimum(dd + 1, L[yi]))
    P = shapely.get_coordinates(p); dx, dy = (shapely.get_coordinates(b) - shapely.get_coordinates(a)).T
    n = np.hypot(dx, dy); n[n == 0] = 1; nx, ny = -dy / n, dx / n
    res = {}
    for yan, s in (("sol", 1), ("sag", -1)):
        Q = np.stack([P, P + s * ISIN * np.c_[nx, ny]], 1)
        isin = shapely.linestrings(Q)
        ri, bi = tree.query(isin, predicate="intersects")
        uz = np.full(len(P), np.nan)
        if len(ri):
            kes = shapely.intersection(isin[ri], bina_m[bi])
            dist = shapely.distance(p[ri], kes)
            s_ = pd.Series(dist).groupby(ri).min()
            uz[s_.index.values] = s_.values
        # yolun icinden gecen bina (0 uzaklik) olcumu bozar
        uz[uz < 0.5] = np.nan
        res[yan] = uz
    df = pd.DataFrame({"y": yi, "sol": res["sol"], "sag": res["sag"]})
    df["iki"] = df.sol.notna() & df.sag.notna(); df["kor"] = np.where(df.iki, df.sol + df.sag, np.nan)
    g = df.groupby("y")
    o = pd.DataFrame({"sol_med_m": g.sol.median(), "sag_med_m": g.sag.median(), "iki_yan_oran": g.iki.mean(),
                      "koridor_med_m": g.kor.median(), "koridor_p25_m": g.kor.quantile(0.25), "nokta": g.size()})
    return o.reindex(range(len(lines_m)))


def bina_oku(il_no, yol_m, ep):
    """Bina tabanlarini parca parca okur; yalniz yollara 120 m'den yakin olanlari tutar (bellek icin)."""
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, ep, always_xy=True)
    alan = shapely.STRtree(shapely.buffer(yol_m, 120, quad_segs=2))
    pf = pq.ParquetFile(A / "cikti" / "bina" / f"il={il_no}" / "bina.parquet"); out = []
    for bt in pf.iter_batches(batch_size=200_000, columns=["geometry"]):
        g = shapely.from_wkb(bt.column(0).to_numpy(zero_copy_only=False))
        g = shapely.transform(g, lambda c: np.c_[tr.transform(c[:, 0], c[:, 1])])
        ok = shapely.is_valid(g) & ~shapely.is_empty(g)
        g = g[ok]
        gi, _ = alan.query(g, predicate="intersects")
        out.append(g[np.unique(gi)])
    return np.concatenate(out) if out else np.array([])


def il(il_no, etiketli=False):
    t0 = time.time()
    y = gpd.read_parquet(A / "cikti" / "yol" / f"il={il_no}" / "yol.parquet")
    y = y[y.highway.isin(TASIT) & ~y.tunnel.isin(["yes", "building_passage", "culvert"])].reset_index(drop=True)
    y["osm_id"] = pd.to_numeric(y.osm_id, errors="coerce").astype("Int64")
    e = ham_etiket(il_no, y.osm_id.dropna().values)
    y = y.drop(columns=[c for c in ("surface", "bridge", "maxspeed") if c in y.columns]).join(e, on="osm_id")
    if etiketli: y = y[y["lanes"].notna()].reset_index(drop=True)
    y["lanes_osm"] = y["lanes"].map(sayi); y["width_osm"] = y["width"].map(sayi); y["maxspeed_n"] = y["maxspeed"].map(sayi)
    y["tek_yon"] = y["oneway"].isin(["yes", "1", "true", "-1"]) | y["junction"].isin(["roundabout"]) | y.highway.isin(["motorway", "motorway_link"])
    ep = utm(float(y.geometry.iloc[0].centroid.x)) if len(y) else 32636
    ym = y.to_crs(ep)
    bm = bina_oku(il_no, ym.geometry.values, ep)
    k = koridor(ym.geometry.values, bm)
    tree = shapely.STRtree(bm)
    mid = shapely.line_interpolate_point(ym.geometry.values, 0.5, normalized=True)
    ri, _ = tree.query(shapely.buffer(mid, 100), predicate="intersects")
    yog = np.bincount(ri, minlength=len(ym))
    o = pd.concat([y.drop(columns=["lanes", "width", "maxspeed"]), k], axis=1)
    o["bina_100m"] = yog; o["il"] = il_no
    o["uzunluk_m"] = shapely.length(ym.geometry.values)
    o = gpd.GeoDataFrame(o, geometry="geometry", crs=4326)
    ad = OUT / f"ozellik_{il_no}{'_etiketli' if etiketli else ''}.parquet"
    o.to_parquet(ad)
    print(il_no, "yol", len(o), "etiketli" if etiketli else "", "bina", len(bm), "koridor_var", int(o.koridor_med_m.notna().sum()),
          round(time.time() - t0, 1), "sn", flush=True)


if __name__ == "__main__":
    et = "--etiketli" in sys.argv
    for a in [x for x in sys.argv[1:] if not x.startswith("--")]:
        il(a, et)
