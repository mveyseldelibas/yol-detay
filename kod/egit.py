"""TR-Yol-Detay serit modeli: OSM'de 'lanes' girilmis tasit yollari (10 il) ile toplam serit sayisini tahmin eder.
Ozellikler: yol sinifi, tek yon, hiz siniri, bina arasi koridor (medyan, %25), sol/sag bina uzakligi, iki yanda bina orani,
100 m icindeki bina sayisi, uzunluk, kopru, ad/ref var mi.
Olcum: IL DISARIDA (leave-one-province-out): her il, o ili hic gormemis modelle tahmin edilir. Taban: sinif basina en sik serit.
Cikti: model/serit_model.joblib, model/olcum.json, model/ornek_tahmin.parquet"""
import json
from pathlib import Path

import geopandas as gpd
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

K = Path(__file__).resolve().parents[1]
M = K / "model"; M.mkdir(exist_ok=True)
SINIF = ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "service",
         "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"]
OZ = ["sinif", "tek_yon", "maxspeed_n", "koridor_med_m", "koridor_p25_m", "sol_med_m", "sag_med_m", "iki_yan_oran",
      "bina_100m", "uzunluk_m", "kopru", "adli", "refli"]


def hazirla(df):
    X = pd.DataFrame({"sinif": df.highway.map({s: i for i, s in enumerate(SINIF)}).fillna(-1).astype(int),
                      "tek_yon": df.tek_yon.astype(int), "maxspeed_n": df.maxspeed_n,
                      "koridor_med_m": df.koridor_med_m, "koridor_p25_m": df.koridor_p25_m, "sol_med_m": df.sol_med_m,
                      "sag_med_m": df.sag_med_m, "iki_yan_oran": df.iki_yan_oran, "bina_100m": df.bina_100m,
                      "uzunluk_m": df.uzunluk_m, "kopru": df.get("bridge").notna().astype(int) if "bridge" in df else 0,
                      "adli": df.get("name").notna().astype(int), "refli": df.get("ref").notna().astype(int)})
    return X[OZ]


def model():
    return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, max_leaf_nodes=31, l2_regularization=1.0,
                                          categorical_features=[0], class_weight=None, random_state=0)


def etiket(df):
    return np.clip(np.round(df.lanes_osm.values), 1, 6).astype(int)


def olc(y, p):
    return {"n": int(len(y)), "dogru": round(float((y == p).mean()), 3), "pm1": round(float((np.abs(y - p) <= 1).mean()), 3),
            "mae": round(float(np.abs(y - p).mean()), 3)}


if __name__ == "__main__":
    fs = sorted((K / "veri").glob("ozellik_*_etiketli.parquet"))
    D = pd.concat([gpd.read_parquet(f) for f in fs], ignore_index=True)
    D = D[D.lanes_osm.notna() & (D.lanes_osm >= 1) & (D.lanes_osm <= 12)].reset_index(drop=True)
    X, Y = hazirla(D), etiket(D)
    print("etiketli yol", len(D), "il", D.il.nunique(), "serit dagilimi", dict(zip(*np.unique(Y, return_counts=True))))
    sonuc = {}; tum_p = np.zeros(len(D), int); tum_b = np.zeros(len(D), int)
    for il in sorted(D.il.unique()):
        te = (D.il == il).values; tr = ~te
        m = model().fit(X[tr], Y[tr]); p = m.predict(X[te])
        mod = pd.Series(Y[tr]).groupby(D.highway[tr].values).agg(lambda s: s.mode().iloc[0])
        b = D.highway[te].map(mod).fillna(1).astype(int).values
        tum_p[te] = p; tum_b[te] = b
        sonuc[il] = {"model": olc(Y[te], p), "taban_sinif": olc(Y[te], b)}
        print(il, sonuc[il], flush=True)
    genel = {"model": olc(Y, tum_p), "taban_sinif": olc(Y, tum_b)}
    # yalniz koridoru olculmus yollar (bina arasi bilgi var)
    k = D.koridor_med_m.notna().values
    genel_koridor = {"n": int(k.sum()), "model": olc(Y[k], tum_p[k]), "taban_sinif": olc(Y[k], tum_b[k])}
    # sinif bazinda
    sinif = {}
    for h in ["primary", "secondary", "tertiary", "residential", "trunk", "motorway"]:
        s = (D.highway == h).values
        if s.sum() >= 50: sinif[h] = {"model": olc(Y[s], tum_p[s]), "taban_sinif": olc(Y[s], tum_b[s])}
    olcum = {"yontem": "il disarida (leave-one-province-out)", "etiket": "OSM lanes (toplam, 1-6'ya kirpilmis)",
             "genel": genel, "koridorlu_yollar": genel_koridor, "sinif_bazinda": sinif, "il_bazinda": sonuc}
    json.dump(olcum, open(M / "olcum.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"genel": genel, "koridorlu": genel_koridor, "sinif": sinif}, ensure_ascii=False, indent=1))
    son = model().fit(X, Y)
    joblib.dump({"model": son, "ozellikler": OZ, "siniflar": SINIF}, M / "serit_model.joblib")
    D.assign(lanes_tahmin_loo=tum_p, lanes_taban=tum_b)[["osm_id", "il", "highway", "lanes_osm", "lanes_tahmin_loo", "lanes_taban", "koridor_med_m", "geometry"]].to_parquet(M / "ornek_tahmin.parquet")
