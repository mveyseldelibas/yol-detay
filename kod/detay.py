"""TR-Yol-Detay veri seti (il): her tasit yolu icin serit, tasit yolu genisligi, kaldirim (sol/sag) ve kaynaklari.
Serit: OSM 'lanes' varsa o (kaynak osm); yoksa sinifa gore model ya da sinif kurali (model/sinif_secim.json, il disarida
olcumle secildi). Genislik: OSM 'width' varsa o; yoksa serit x serit genisligi; bina arasi koridor daha darsa koridora sigdirilir.
Kaldirim: OSM 'sidewalk' varsa o; yoksa kentsel ve kaldirimli sinifta, bina ile tasit yolu arasindaki bosluktan (1,2 m; ust sinir ana yolda 3,5, digerlerinde 2,5 m);
bosluk olculmemisse 2 m varsayilan. Cikti: veri/yol_detay_<il>.parquet. Kullanim: python detay.py <il_no> ...
Not: ozellik_<il>.parquet once ozellik.py ile uretilmeli."""
import json, sys
from pathlib import Path

import geopandas as gpd
import joblib
import numpy as np
import pandas as pd

from egit import hazirla

K = Path(__file__).resolve().parents[1]
M = joblib.load(K / "model" / "serit_model.joblib")
SEC = json.load(open(K / "model" / "sinif_secim.json"))
OL = json.load(open(K / "model" / "olcum.json", encoding="utf-8"))
SINIF_MOD = {}  # sinif kurali: egitim verisinde sinifin en sik serit sayisi
_d = pd.concat([gpd.read_parquet(f) for f in sorted((K / "veri").glob("ozellik_*_etiketli.parquet"))])
SINIF_MOD = _d.groupby("highway").lanes_osm.agg(lambda s: int(np.clip(np.round(s.mode().iloc[0]), 1, 6))).to_dict()
SERIT_M = {"motorway": 3.6, "trunk": 3.5, "motorway_link": 3.5, "trunk_link": 3.5, "primary": 3.4, "primary_link": 3.3}
KALDIRIMLI = {"primary", "secondary", "tertiary", "residential", "unclassified", "primary_link", "secondary_link", "tertiary_link", "living_street"}


def sayi(v):
    try:
        return float(str(v).split(";")[0].replace(",", ".").replace("m", "").strip())
    except Exception:
        return np.nan


def il(il_no):
    d = gpd.read_parquet(K / "veri" / f"ozellik_{il_no}.parquet")
    p = M["model"].predict(hazirla(d))
    kural = d.highway.map(SINIF_MOD).fillna(1).astype(int).values
    tahmin = np.where(d.highway.map(SEC).fillna("taban") == "model", p, kural)
    osm = d.lanes_osm.values
    d["serit"] = np.where(np.isfinite(osm), np.clip(np.round(osm), 1, 8), tahmin).astype(int)
    d["serit_kaynak"] = np.where(np.isfinite(osm), "osm", np.where(d.highway.map(SEC).fillna("taban") == "model", "model", "sinif_kurali"))
    sg = d.highway.map(SERIT_M).fillna(3.0).values
    gen = d.serit.values * sg
    gk = np.where(np.isfinite(d.width_osm.values) & (d.width_osm.values >= 2.5), d.width_osm.values, np.nan)
    d["genislik_kaynak"] = np.where(np.isfinite(gk), "osm_width", "serit_x_" + pd.Series(sg).astype(str).values)
    gen = np.where(np.isfinite(gk), gk, gen)
    kor = d.koridor_med_m.values
    sig = np.isfinite(kor) & (d.iki_yan_oran.values >= 0.5) & (kor - 1.0 < gen)
    gen = np.where(sig, np.maximum(kor - 1.0, 2.6), gen)
    d.loc[sig, "genislik_kaynak"] = "bina_arasi_koridor"
    d["tasit_genislik_m"] = np.round(gen, 2)
    kentsel = d.bina_100m.values >= 10
    sw = d["sidewalk"].astype(str).str.lower().values
    sol = np.full(len(d), np.nan); sag = np.full(len(d), np.nan); kk = np.full(len(d), "yok", dtype=object)
    for i in range(len(d)):
        if sw[i] in ("both", "left", "right", "no", "none", "separate"):
            kk[i] = "osm"
            sol[i] = 2.0 if sw[i] in ("both", "left") else 0.0; sag[i] = 2.0 if sw[i] in ("both", "right") else 0.0
        elif kentsel[i] and d.highway.values[i] in KALDIRIMLI:
            kk[i] = "cikarim"
            for yan, arr in (("sol_med_m", sol), ("sag_med_m", sag)):
                b = d[yan].values[i]
                ust = 3.5 if d.highway.values[i] in ("primary", "secondary", "primary_link", "secondary_link") else 2.5  # bahce/on bosluk kaldirim degil
                arr[i] = float(np.clip(b - gen[i] / 2 - 0.5, 1.2, ust)) if np.isfinite(b) and b - gen[i] / 2 >= 1.7 else (1.2 if np.isfinite(b) else 2.0)
        else:
            sol[i] = sag[i] = 0.0
    d["kaldirim_sol_m"] = np.round(sol, 2); d["kaldirim_sag_m"] = np.round(sag, 2); d["kaldirim_kaynak"] = kk
    keep = ["osm_id", "highway", "name", "ref", "tek_yon", "serit", "serit_kaynak", "lanes_osm", "tasit_genislik_m",
            "genislik_kaynak", "kaldirim_sol_m", "kaldirim_sag_m", "kaldirim_kaynak", "koridor_med_m", "sol_med_m",
            "sag_med_m", "iki_yan_oran", "bina_100m", "maxspeed_n", "lit", "surface", "turn:lanes", "bridge", "uzunluk_m", "geometry"]
    o = d[[c for c in keep if c in d.columns]].rename(columns={"maxspeed_n": "maxspeed_kmh", "turn:lanes": "turn_lanes"})
    o.to_parquet(K / "veri" / f"yol_detay_{il_no}.parquet")
    print(il_no, len(o), o.serit_kaynak.value_counts().to_dict(), o.genislik_kaynak.value_counts().head(4).to_dict(),
          o.kaldirim_kaynak.value_counts().to_dict())
    print(o.groupby("highway").tasit_genislik_m.describe()[["count", "min", "50%", "max"]].round(1).to_string())


if __name__ == "__main__":
    for a in sys.argv[1:]: il(a)
