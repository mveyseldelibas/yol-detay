"""Yol Detay veri seti paketi.

Girdi: detay.py ciktisi (yol_detay_<il>.parquet) ve nokta_cek.py ciktisi (nokta_<il>.parquet).
Cikti (YD_CIKTI, varsayilan ../hf):
  yollar/<il>.parquet    : her tasit yolu (OSM way) bir satir, LineString, WGS84 (GeoParquet)
  noktalar/<il>.parquet  : yaya gecidi, trafik isigi, durak, dur/yol ver, hiz kesici (OSM dugumleri)
  ozet.json, ozet_il.csv : kaynak etiketi dagilimi (adet ve km)

Kullanim:
  python paket.py ozet            # yalniz sutunlarla dagilim (geometri okunmaz, hafif)
  python paket.py yaz [il_no ...] # GeoParquet dosyalari (il basina; bos RAM >= YD_RAM_GB beklenir)
Ortam: YD_GIRDI (detay/nokta klasorleri, ; ile ayrilir; ../veri her zaman eklenir), YD_CIKTI, YD_RAM_GB (varsayilan 2; 15 MB'tan kucuk il dosyalari icin 1)."""
import json, os, subprocess, sys, time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

K = Path(__file__).resolve().parents[1]
# girdi klasorleri (sirayla aranir): zincirin ciktisi ve bu klasorde uretilen eksik iller (eksik_iller.sh)
GIRDILER = [Path(x) for x in os.environ.get("YD_GIRDI", "").split(os.pathsep) if x] + [K / "veri"]


def bul(ad):
    for g in GIRDILER:
        if (g / ad).exists():
            return g / ad
    return GIRDILER[0] / ad
CIKTI = Path(os.environ.get("YD_CIKTI", K / "hf"))
RAM_GB = float(os.environ.get("YD_RAM_GB", "2"))

ILLER = {"01": "Adana", "02": "Adiyaman", "03": "Afyonkarahisar", "04": "Agri", "05": "Amasya", "06": "Ankara", "07": "Antalya",
         "08": "Artvin", "09": "Aydin", "10": "Balikesir", "11": "Bilecik", "12": "Bingol", "13": "Bitlis", "14": "Bolu", "15": "Burdur",
         "16": "Bursa", "17": "Canakkale", "18": "Cankiri", "19": "Corum", "20": "Denizli", "21": "Diyarbakir", "22": "Edirne",
         "23": "Elazig", "24": "Erzincan", "25": "Erzurum", "26": "Eskisehir", "27": "Gaziantep", "28": "Giresun", "29": "Gumushane",
         "30": "Hakkari", "31": "Hatay", "32": "Isparta", "33": "Mersin", "34": "Istanbul", "35": "Izmir", "36": "Kars",
         "37": "Kastamonu", "38": "Kayseri", "39": "Kirklareli", "40": "Kirsehir", "41": "Kocaeli", "42": "Konya", "43": "Kutahya",
         "44": "Malatya", "45": "Manisa", "46": "Kahramanmaras", "47": "Mardin", "48": "Mugla", "49": "Mus", "50": "Nevsehir",
         "51": "Nigde", "52": "Ordu", "53": "Rize", "54": "Sakarya", "55": "Samsun", "56": "Siirt", "57": "Sinop", "58": "Sivas",
         "59": "Tekirdag", "60": "Tokat", "61": "Trabzon", "62": "Tunceli", "63": "Sanliurfa", "64": "Usak", "65": "Van",
         "66": "Yozgat", "67": "Zonguldak", "68": "Aksaray", "69": "Bayburt", "70": "Karaman", "71": "Kirikkale", "72": "Batman",
         "73": "Sirnak", "74": "Bartin", "75": "Ardahan", "76": "Igdir", "77": "Yalova", "78": "Karabuk", "79": "Kilis",
         "80": "Osmaniye", "81": "Duzce"}

SERIT_K = {"osm": "osm_etiketi", "model": "model_tahmini", "sinif_kurali": "sinif_varsayilani"}
GECIT = {"gecit", "gecit_isikli", "gecit_cizgisiz"}


def etiketle(d):
    """detay.py kaynak kodlarini veri setindeki acik etiketlere cevirir."""
    d["serit_kaynak"] = d.serit_kaynak.map(SERIT_K)
    g = d.genislik_kaynak.astype(str)
    d["genislik_kaynak"] = np.where(g == "osm_width", "osm_etiketi",
                                    np.where(g == "bina_arasi_koridor", "bina_arasi_koridor", "serit_x_standart"))
    k = d.kaldirim_kaynak.astype(str).values
    olculdu = np.isfinite(d.sol_med_m.values) | np.isfinite(d.sag_med_m.values)
    d["kaldirim_kaynak"] = np.select([k == "osm", (k == "cikarim") & olculdu, k == "cikarim"],
                                     ["osm_etiketi", "bina_boslugu_cikarimi", "varsayilan_2m"], "varsayilan_yok")
    return d


def iller():
    return sorted({p.stem.split("_")[-1] for g in GIRDILER for p in g.glob("yol_detay_*.parquet")})


def ozet():
    SUT = ["highway", "serit", "serit_kaynak", "genislik_kaynak", "kaldirim_kaynak", "sol_med_m", "sag_med_m",
           "kaldirim_sol_m", "kaldirim_sag_m", "uzunluk_m"]
    satir, hepsi = [], []
    for n in iller():
        d = etiketle(pq.read_table(bul(f"yol_detay_{n}.parquet"), columns=SUT).to_pandas())
        d["km"] = d.uzunluk_m / 1000
        nk = bul(f"nokta_{n}.parquet")
        tur = pq.read_table(nk, columns=["tur"]).to_pandas().tur.value_counts() if nk.exists() else pd.Series(dtype=int)
        r = {"il_no": n, "il": ILLER[n], "yol": len(d), "km": round(d.km.sum(), 1),
             "gecit": int(tur.reindex(list(GECIT)).fillna(0).sum()), "isik": int(tur.get("isik", 0)), "durak": int(tur.get("durak", 0))}
        for alan in ("serit_kaynak", "kaldirim_kaynak", "genislik_kaynak"):
            for e, v in d.groupby(alan).km.agg(["size", "sum"]).iterrows():
                r[f"{alan}:{e}:adet"] = int(v["size"]); r[f"{alan}:{e}:km"] = round(v["sum"], 1)
        satir.append(r); hepsi.append(d.assign(il_no=n).drop(columns=["sol_med_m", "sag_med_m"]))
        print(n, len(d), flush=True)
    t = pd.concat(hepsi, ignore_index=True)

    def dag(alan, by=None):
        g = t.groupby([by, alan] if by else alan).km.agg(adet="size", km="sum")
        if by:
            return {b: {e: {"adet": int(v.adet), "km": round(v.km, 1)} for e, v in x.droplevel(0).iterrows()}
                    for b, x in g.groupby(level=0)}
        return {e: {"adet": int(v.adet), "pay_adet": round(v.adet / len(t), 4), "km": round(v.km, 1),
                    "pay_km": round(v.km / t.km.sum(), 4)} for e, v in g.iterrows()}

    o = {"il_sayisi": t.il_no.nunique(), "iller": sorted(t.il_no.unique().tolist()),
         "eksik_iller": sorted(set(ILLER) - set(t.il_no.unique())),
         "yol": len(t), "km": round(t.km.sum(), 1),
         "serit_kaynak": dag("serit_kaynak"), "kaldirim_kaynak": dag("kaldirim_kaynak"), "genislik_kaynak": dag("genislik_kaynak"),
         "serit_kaynak_sinif": dag("serit_kaynak", "highway"),
         "serit_dagilim": {int(k): int(v) for k, v in t.serit.value_counts().sort_index().items()},
         "kaldirimli_km": round(t.km[(t.kaldirim_sol_m > 0) | (t.kaldirim_sag_m > 0)].sum(), 1),
         "nokta": {k: int(sum(r[k] for r in satir)) for k in ("gecit", "isik", "durak")}}
    CIKTI.mkdir(parents=True, exist_ok=True)
    json.dump(o, open(CIKTI / "ozet.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    pd.DataFrame(satir).fillna(0).to_csv(CIKTI / "ozet_il.csv", index=False)
    print(json.dumps({k: o[k] for k in ("il_sayisi", "eksik_iller", "yol", "km", "serit_kaynak", "kaldirim_kaynak", "genislik_kaynak", "nokta")},
                     ensure_ascii=False, indent=1))


def bos_ram_gb():
    try:
        s = subprocess.run(["powershell", "-NoProfile", "-c", "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
                           capture_output=True, text=True).stdout
        return int(s.strip()) / 1024 / 1024
    except Exception:
        return 99


def yaz(liste):
    import geopandas as gpd
    (CIKTI / "yollar").mkdir(parents=True, exist_ok=True); (CIKTI / "noktalar").mkdir(parents=True, exist_ok=True)
    for n in liste:
        ad = f"{n}_{ILLER[n]}"
        if (CIKTI / "yollar" / f"{ad}.parquet").exists():
            continue
        gerek = RAM_GB if (bul(f"yol_detay_{n}.parquet")).stat().st_size > 15e6 else min(RAM_GB, 1.0)  # kucuk il hafif is
        while (r := bos_ram_gb()) < gerek:
            print(f"{n} bos RAM {r:.2f} GB < {gerek} GB, bekleniyor", flush=True); time.sleep(120)
        t0 = time.time()
        d = etiketle(gpd.read_parquet(bul(f"yol_detay_{n}.parquet")))
        nk = bul(f"nokta_{n}.parquet")
        p = gpd.read_parquet(nk) if nk.exists() else gpd.GeoDataFrame(columns=["osm_id", "tur", "etiket", "geometry"], geometry="geometry", crs=4326)
        for c in ("gecit_sayisi", "isik_sayisi", "durak_sayisi"):
            d[c] = 0
        if len(p):
            # nokta -> en yakin tasit yolu (12 m icinde); UTM 36N metre olcusu (Turkiye icin yeterli)
            yu = d[["geometry"]].to_crs(32636); pu = p[["tur", "geometry"]].to_crs(32636)
            j = gpd.sjoin_nearest(pu, yu, how="inner", max_distance=12)
            j = j[~j.index.duplicated()]
            for c, turler in (("gecit_sayisi", GECIT), ("isik_sayisi", {"isik", "gecit_isikli"}), ("durak_sayisi", {"durak"})):
                s = j[j.tur.isin(turler)].groupby("index_right").size()
                d.loc[s.index, c] = s.values
            p["yol_osm_id"] = pd.Series(d.osm_id.values[j.index_right.values], index=j.index).reindex(p.index).astype("Int64")
            del yu, pu, j
        y = d[["osm_id", "highway", "name", "ref", "tek_yon", "serit", "serit_kaynak", "lanes_osm", "tasit_genislik_m",
               "genislik_kaynak", "kaldirim_sol_m", "kaldirim_sag_m", "kaldirim_kaynak", "gecit_sayisi", "isik_sayisi",
               "durak_sayisi", "maxspeed_kmh", "surface", "bridge", "bina_100m", "koridor_med_m", "uzunluk_m", "geometry"]].copy()
        y.insert(0, "il_no", n)
        y["uzunluk_m"] = y.uzunluk_m.round(1); y["koridor_med_m"] = y.koridor_med_m.round(1)
        y.to_parquet(CIKTI / "yollar" / f"{ad}.parquet", compression="zstd", write_covering_bbox=True)
        p.insert(0, "il_no", n)
        p.to_parquet(CIKTI / "noktalar" / f"{ad}.parquet", compression="zstd")
        print(n, len(y), len(p), round(time.time() - t0, 1), "sn", flush=True)
        del d, p, y


if __name__ == "__main__":
    if sys.argv[1] == "ozet":
        ozet()
    elif sys.argv[1] == "yaz":
        yaz(sys.argv[2:] or iller())
