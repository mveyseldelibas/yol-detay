---
license: odbl
language:
- tr
- en
pretty_name: Yol Detay – Türkiye road lanes, widths, sidewalks and crossings
tags:
- geospatial
- gis
- openstreetmap
- roads
- geoparquet
- turkey
- urban
size_categories:
- 1M<n<10M
task_categories:
- tabular-classification
configs:
- config_name: yollar
  data_files: "yollar/*.parquet"
  default: true
- config_name: noktalar
  data_files: "noktalar/*.parquet"
---

# Yol Detay (TR-Yol-Detay)

Türkiye'deki taşıt yolları için şerit sayısı, taşıt yolu genişliği, iki yandaki kaldırım genişliği ve yol üzerindeki yaya geçidi,
trafik ışığı ve durak sayıları. **Her değerin kaynağı ayrı bir sütunda:** `osm_etiketi`, `model_tahmini` ya da varsayılan.
81 il, 1.979.069 yol parçası (OSM way), 788.961 km. İl başına bir GeoParquet dosyası (WGS84).

![Yol Detay](yol-detay.gif)

Kod, tarayıcı gösterimi ve model sınaması: https://github.com/mveyseldelibas/yol-detay

## Dosyalar

| Klasör / dosya | İçerik |
|---|---|
| `yollar/<il_no>_<il>.parquet` | Taşıt yolları, LineString, bir satır bir OSM way |
| `noktalar/<il_no>_<il>.parquet` | Yaya geçidi, trafik ışığı, durak, dur/yol ver, hız kesici, radar (OSM düğümleri), bağlı yolun `yol_osm_id`'si |
| `ozet.json`, `ozet_il.csv` | Kaynak etiketi dağılımı (Türkiye ve il başına, adet ve km) |
| `model/serit_model.joblib`, `model/olcum.json`, `model/sinif_secim.json` | Şerit modeli (scikit-learn), il dışarıda sınama sonuçları, sınıf başına seçim |

```python
import geopandas as gpd
y = gpd.read_parquet("yollar/61_Trabzon.parquet")
y[y.serit_kaynak == "osm_etiketi"]          # yalnız OSM'de etiketli şerit sayıları
```

## Sütunlar (`yollar/`)

| Sütun | Açıklama |
|---|---|
| `il_no`, `osm_id`, `highway`, `name`, `ref` | OSM yolu ve sınıfı (14 taşıt yolu sınıfı) |
| `tek_yon` | OSM `oneway` |
| `serit` | Toplam şerit sayısı (1–8) |
| `serit_kaynak` | `osm_etiketi` (OSM `lanes`), `model_tahmini`, `sinif_varsayilani` (sınıfın en sık şerit sayısı) |
| `lanes_osm` | Ham OSM `lanes` değeri (yoksa boş) |
| `tasit_genislik_m` | Taşıt yolu genişliği (m) |
| `genislik_kaynak` | `osm_etiketi` (OSM `width`), `serit_x_standart` (şerit × 3,0–3,6 m), `bina_arasi_koridor` (iki yanı binalı dar yolda koridora sığdırıldı) |
| `kaldirim_sol_m`, `kaldirim_sag_m` | Kaldırım genişliği (m), OSM çizgisinin yönüne göre sol ve sağ; 0 = yok |
| `kaldirim_kaynak` | `bina_boslugu_cikarimi`, `varsayilan_2m` (boşluk ölçülemedi), `varsayilan_yok` (kırsal ya da kaldırımsız sınıf) |
| `gecit_sayisi`, `isik_sayisi`, `durak_sayisi` | Yola 12 m içinde en yakın OSM yaya geçidi, trafik ışığı, otobüs durağı sayısı |
| `maxspeed_kmh`, `surface`, `bridge` | OSM etiketleri |
| `bina_100m`, `koridor_med_m` | Çevredeki bina sayısı, bina arası koridorun medyanı (m): çıkarımın girdileri |
| `uzunluk_m`, `geometry` | Uzunluk (m), LineString (EPSG:4326) |

## Kaynak etiketinin dağılımı

| Değer | OSM etiketi | Model tahmini | Varsayılan |
|---|---|---|---|
| Şerit (yol parçası) | %3,5 | %88,1 | %8,4 |
| Şerit (uzunluk) | %7,4 | %84,8 | %7,7 |
| Taşıt yolu genişliği | %0,05 | — | şerit × standart %99,8, koridor %0,1 |
| Kaldırım | 0 | bina boşluğundan çıkarım %58,9 | 2 m %2,1, yok %39,1 |

Şerit bilgisinin OSM'den gelme payı sınıfa göre çok değişiyor (uzunlukla): otoyol %98, ana yol %60, birincil %39, ikincil %17, üçüncül %3, sokak %0,7.

Kaldırımda OSM etiketi 0: ham OSM çıkarımımız `sidewalk` etiketini içermiyordu. Sonraki sürümde okunacak.

## Şerit modeli

HistGradientBoosting; girdiler yol sınıfı, tek yön, hız sınırı, bina arası koridor (her 10 m'de iki yana 40 m ışın), çevredeki bina sayısı,
uzunluk, köprü, ad/numara. Etiket OSM `lanes` (1–6), 10 ilde 37.362 yol. Her il sırayla dışarıda bırakılarak sınandı.

| İl dışarıda | Tam doğru | ±1 şerit |
|---|---|---|
| Sınıf kuralı | %62,3 | %95,5 |
| Model | %62,5 | %95,7 |
| Sınıf başına seçim (bu sette) | %63,9 | |
| Sokak: model / kural | %75,3 / %62,2 | %98,6 / %99,0 |
| Otoyol: model / kural | %47,1 / %61,6 | %95,3 / %96,4 |

Genel kazanç küçük. Model sokak, üçüncül, sınıfsız, servis, ana yol ve otoyol bağlantılarında; sınıf kuralı otoyol, birincil, ikincil ve
diğer bağlantılarda kullanıldı. Etiketli örneklerin çoğu büyük yollardan olduğu için mahalle aralarındaki tahmin en az sınanmış kısımdır.

## Sınırlar

- Ölçüm değil. Şerit sayılarının çoğu tahmin; kaldırım genişlikleri bina tabanlarından çıkarım (bahçe, otopark ve ön bahçe kaldırım sanılabilir; üst sınır bu yüzden 2,5–3,5 m).
- Şerit çizgisi, dönüş şeridi, park şeridi yok. Bisiklet yolu yok.
- Noktalar OSM'deki kadar: küçük illerde (Bayburt 1, Ardahan 7) çok az geçit ve durak etiketli; sıfır, "yok" anlamına gelmez.
- Yollar Kasım 2026 başındaki OSM çıkarımından (9 Kasım'da işlendi); noktalar 28 Kasım – 7 Aralık 2026 arasında Overpass'tan alındı.

## Lisans ve atıf

Yollar ve noktalar © OpenStreetMap katkıcıları, ODbL 1.0. Bina tabanları: OSM ve Microsoft Global ML Building Footprints (ODbL).
Bu veri seti ODbL 1.0 ile yayımlanır; kullanırken "© OpenStreetMap katkıcıları" atfı gereklidir.

## English

Drivable roads in Turkey (all 81 provinces, 1.98 M OSM ways, 789,000 km) with lane count, carriageway width, left/right sidewalk width and the
number of pedestrian crossings, traffic signals and bus stops on each road. Every value has a source column:
`osm_etiketi` (OSM tag), `model_tahmini` (model estimate), or a default (`sinif_varsayilani` = most common lane count of the class,
`varsayilan_2m`, `varsayilan_yok`). Lane counts are OSM-tagged on 3.5% of ways (7.4% of length) and estimated elsewhere; the lane model,
validated leave-one-province-out, is only marginally better than the class rule overall (62.5% vs 62.3% exact, 95.7% within one lane),
better on residential streets (75% vs 62%) and worse on motorways, so each class uses whichever won. Sidewalks are inferred from the gap
between building footprints and the carriageway on urban roads; OSM `sidewalk` tags were not in our extract. One GeoParquet file per
province (WGS84) in `yollar/` (roads) and `noktalar/` (points). Data © OpenStreetMap contributors, ODbL 1.0; building footprints from OSM and
Microsoft Global ML Building Footprints (ODbL).
Code, browser demo and model validation: https://github.com/mveyseldelibas/yol-detay
