"""Tarayici gosterimi icin kucuk GeoJSON dosyalari: birkac sehir merkezi (~4 x 3 km).
Girdi: paket.py yaz ciktisi (hf/yollar, hf/noktalar; bbox ile okunur, il dosyasinin tamami bellege alinmaz).
Cikti: web/veri/<alan>.json  {yollar: FeatureCollection, noktalar: FeatureCollection, ozet: {...}}
Kisa alan adlari (boyut icin): s serit, sk serit kaynagi (o osm / m model / v sinif varsayilani), w tasit yolu genisligi m,
ks/kg sol/sag kaldirim m, kk kaldirim kaynagi (b bina boslugu / d varsayilan 2 m / y yok varsayimi), ty tek yon, h sinif.
Kullanim: python demo_hazirla.py"""
import json, math
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

K = Path(__file__).resolve().parents[1]
HF = K / "hf"; OUT = K / "web" / "veri"; OUT.mkdir(parents=True, exist_ok=True)
ALANLAR = {  # ad: (il dosyasi, merkez lon, lat, yari genislik derece lon, lat, baslik)
    "istanbul": ("34_Istanbul", 28.962, 41.010, 0.026, 0.014, "İstanbul · Tarihî Yarımada"),
    "ankara": ("06_Ankara", 32.857, 39.919, 0.024, 0.016, "Ankara · Kızılay"),
    "izmir": ("35_Izmir", 27.140, 38.428, 0.024, 0.016, "İzmir · Konak–Alsancak"),
    "trabzon": ("61_Trabzon", 39.722, 41.003, 0.024, 0.012, "Trabzon · Merkez"),
    "sakarya": ("54_Sakarya", 30.401, 40.779, 0.024, 0.016, "Sakarya · Adapazarı"),
}
SK = {"osm_etiketi": "o", "model_tahmini": "m", "sinif_varsayilani": "v"}
KK = {"bina_boslugu_cikarimi": "b", "varsayilan_2m": "d", "varsayilan_yok": "y", "osm_etiketi": "o"}
GECIT = {"gecit", "gecit_isikli", "gecit_cizgisiz"}


def yuvarla(g):
    return shapely.set_precision(g, 1e-6)


def alan(ad, dosya, lon, lat, dx, dy, baslik):
    bbox = (lon - dx, lat - dy, lon + dx, lat + dy)
    y = gpd.read_parquet(HF / "yollar" / f"{dosya}.parquet", bbox=bbox)
    kutu = shapely.box(*bbox)
    y = y[y.intersects(kutu)].copy()
    y["geometry"] = yuvarla(y.geometry.intersection(kutu))
    y = y[~y.geometry.is_empty & y.geometry.geom_type.isin(["LineString", "MultiLineString"])]
    yp = gpd.GeoDataFrame({
        "id": y.osm_id.astype("int64"), "h": y.highway, "ad": y["name"].fillna(""), "s": y.serit.astype(int),
        "sk": y.serit_kaynak.map(SK), "w": y.tasit_genislik_m.round(1), "ks": y.kaldirim_sol_m.round(1),
        "kg": y.kaldirim_sag_m.round(1), "kk": y.kaldirim_kaynak.map(KK), "ty": y.tek_yon.astype(int),
        "g": y.gecit_sayisi.astype(int), "v": y.maxspeed_kmh.fillna(0).astype(int), "lo": y.lanes_osm.fillna(0).astype(int)},
        geometry=y.geometry.values, crs=4326)
    p = gpd.read_parquet(HF / "noktalar" / f"{dosya}.parquet")  # noktalar kucuk; tamami okunur
    p = p[p.within(kutu)].copy()
    # gecit yonu: bagli yolun o noktadaki dogrultusu (derece, kuzeyden saat yonunde); zebra cizgileri yola paralel
    um = 32636
    yu = y.set_index("osm_id").geometry.to_crs(um)
    yu = yu[~yu.index.duplicated()]
    yon, gen = [], []
    for r in p.itertuples():
        yid = r.yol_osm_id
        if r.tur in GECIT and not pd.isna(yid) and int(yid) in yu.index:
            line = yu.loc[int(yid)]
            pt = gpd.GeoSeries([r.geometry], crs=4326).to_crs(um).iloc[0]
            d = line.project(pt); a = line.interpolate(max(d - 2, 0)); b = line.interpolate(min(d + 2, line.length))
            yon.append(round(math.degrees(math.atan2(b.x - a.x, b.y - a.y)) % 360, 1))
            gen.append(float(y.loc[y.osm_id == int(yid), "tasit_genislik_m"].iloc[0]))
        else:
            yon.append(None); gen.append(None)
    pp = gpd.GeoDataFrame({"t": p.tur.values, "yon": yon, "w": gen}, geometry=yuvarla(p.geometry).values, crs=4326)
    km = y.uzunluk_m.sum() / 1000  # alan disina tasan parcalar dahil; ozet icin kesilmis uzunluk kullan
    yk = y.to_crs(um); kl = yk.length / 1000
    oz = {"baslik": baslik, "merkez": [lon, lat], "bbox": bbox, "yol": len(y), "km": round(kl.sum(), 1),
          "serit_kaynak_km": {k: round(kl[y.serit_kaynak.values == k].sum(), 1) for k in SK},
          "kaldirim_kaynak_km": {k: round(kl[y.kaldirim_kaynak.values == k].sum(), 1) for k in KK},
          "kaldirimli_km": round(kl[(y.kaldirim_sol_m.values > 0) | (y.kaldirim_sag_m.values > 0)].sum(), 1),
          "nokta": {k: int((p.tur == k).sum()) for k in sorted(p.tur.unique())}}
    o = {"ozet": oz, "yollar": json.loads(yp.to_json(drop_id=True)), "noktalar": json.loads(pp.to_json(drop_id=True))}
    s = json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    (OUT / f"{ad}.json").write_text(s, encoding="utf-8")
    print(ad, len(yp), len(pp), f"{len(s)/1e6:.2f} MB", oz["serit_kaynak_km"], flush=True)
    return oz


if __name__ == "__main__":
    import sys
    sec = sys.argv[1:] or list(ALANLAR)
    dizin_p = OUT / "alanlar.json"
    dizin = json.loads(dizin_p.read_text(encoding="utf-8")) if dizin_p.exists() else {}
    for a in sec:
        if (HF / "yollar" / f"{ALANLAR[a][0]}.parquet").exists():
            dizin[a] = alan(a, *ALANLAR[a])
        else:
            print(a, "il dosyasi yok (once paket.py yaz)")
    dizin_p.write_text(json.dumps({k: dizin[k] for k in ALANLAR if k in dizin}, ensure_ascii=False, indent=1), encoding="utf-8")
