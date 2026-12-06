# Yol Detay

Türkiye'deki taşıt yollarının şerit sayısı, taşıt yolu genişliği, iki yandaki kaldırım genişliği ve üzerindeki yaya geçitleri, trafik ışıkları
ve duraklar. Her değerin yanında nereden geldiği yazıyor: OSM etiketi mi, model tahmini mi, sınıf varsayılanı mı.
Yanında küçük bir tarayıcı gösterimi var: yakınlaşınca yollar metre ölçeğinde şeritleri, kaldırımı, bordürü ve zebrasıyla çiziliyor.

- Veri seti: https://huggingface.co/datasets/mvdelibas/tr-yol-detay
- Gösterim: `web/` (beş şehir merkezi; aşağıya bakın)
- Aynı veri 3B şehir görünümünde: https://huggingface.co/spaces/mvdelibas/turkiye-3b-sehir-demo

![Yol Detay](web/yol-detay.gif)

## Neden

OSM'de Türkiye yollarının geometrisi iyi, ama yolun kaç şeritli, ne kadar geniş olduğu ve kaldırımı olup olmadığı çoğunlukla yazmıyor.
3B şehir modeli, yaya rotası, gürültü ya da afet sonrası erişim gibi işler ise tam bu bilgiyi istiyor. Bu set boşluğu dolduruyor
ve neyin ölçüm, neyin tahmin olduğunu saklamıyor.

## Ne var, nereden geliyor

| Alan | Kaynak | Açıklama |
|---|---|---|
| `geometry`, `highway`, `name`, `ref`, `tek_yon`, `maxspeed_kmh`, `surface`, `bridge` | OSM | Yolun kendisi. Taşıt yolu sınıfları: otoyoldan servis yoluna 14 sınıf. |
| `serit` | `serit_kaynak` | OSM `lanes` etiketi varsa o (`osm_etiketi`). Yoksa sınıfa göre ya şerit modeli (`model_tahmini`) ya da o sınıfta en sık görülen şerit sayısı (`sinif_varsayilani`). Hangi sınıfta hangisinin kullanılacağı il dışarıda sınamayla seçildi. |
| `tasit_genislik_m` | `genislik_kaynak` | OSM `width` varsa o. Yoksa şerit × standart şerit genişliği (otoyol 3,6, ana yol 3,5, birincil 3,4, diğer 3,0 m). İki yanı binayla çevrili ve bina arası koridor bundan darsa koridora sığdırılır (`bina_arasi_koridor`). |
| `kaldirim_sol_m`, `kaldirim_sag_m` | `kaldirim_kaynak` | Kentsel yollarda (100 m içinde ≥ 10 bina) bina ile taşıt yolu kenarı arasındaki boşluktan çıkarım (`bina_boslugu_cikarimi`; 1,2 m ile ana yolda 3,5, diğerlerinde 2,5 m arası). Boşluk ölçülemediyse 2 m (`varsayilan_2m`). Kırsalda ve otoyol, ana yol, servis gibi sınıflarda kaldırım yok sayılır (`varsayilan_yok`). Sol/sağ, OSM çizgisinin yönüne göredir. |
| `gecit_sayisi`, `isik_sayisi`, `durak_sayisi` | OSM düğümleri | Yola 12 m içinde en yakın olan yaya geçidi, trafik ışığı ve otobüs durağı sayısı. Noktaların kendisi `noktalar/` altında. |
| `bina_100m`, `koridor_med_m` | türetilmiş | Yol çevresindeki bina sayısı, bina arası koridorun medyanı (çıkarımın girdisi). |

Bina tabanları: OSM ve Microsoft Global ML Building Footprints (ikisi de ODbL).

## Kaynak etiketinin dağılımı

81 il, 1.979.069 yol parçası, 788.961 km.

| Değer | OSM etiketi | Model tahmini | Varsayılan |
|---|---|---|---|
| Şerit sayısı (yol parçası) | 69.944 (%3,5) | 1.743.350 (%88,1) | 165.775 (%8,4) |
| Şerit sayısı (uzunluk) | 58.766 km (%7,4) | 669.152 km (%84,8) | 61.042 km (%7,7) |
| Taşıt yolu genişliği (yol parçası) | 1.057 (%0,05) | — | şerit × standart 1.976.030 (%99,8), koridora sığdırılmış 1.982 (%0,1) |
| Kaldırım (yol parçası) | 0 | bina boşluğundan çıkarım 1.165.000 (%58,9) | 2 m 41.216 (%2,1), kaldırım yok 772.853 (%39,1) |

Sınıfa göre şerit bilgisinin OSM'den gelme payı (uzunlukla): otoyol %98, ana yol %60, otoyol bağlantı %46, birincil %39, ikincil %17,
üçüncül %3, sokak %0,7. Yani büyük yollarda çoğu ölçüm, mahalle aralarında neredeyse tamamı tahmin.

Noktalar: 41.627 yaya geçidi, 13.748 trafik ışığı, 44.315 durak (OSM).

Kaldırımda OSM etiketinin 0 olmasının nedeni: kullandığımız ham OSM çıkarımı `sidewalk` etiketini içermiyor. Türkiye'de bu etiket
zaten az kullanılıyor, ama var olanlar bir sonraki sürümde okunacak.

## Şerit modeli ne kadar iyi

HistGradientBoosting sınıflandırıcı. Girdiler yalnız açık veri: yol sınıfı, tek yön, hız sınırı, bina arası koridor (yol boyunca her 10 m'de
iki yana 40 m'lik dik ışın, ilk kestiği binaya uzaklık), çevredeki bina sayısı, uzunluk, köprü, ad ve numara var mı.
Etiket: OSM `lanes` (toplam, 1–6). 10 ildeki 37.362 etiketli yol; her il sırayla dışarıda bırakılarak sınandı (model o ili hiç görmedi).

| Sınama (il dışarıda) | Tam doğru | ±1 şerit | Ortalama hata |
|---|---|---|---|
| Sınıf kuralı (sınıfın en sık şerit sayısı) | %62,3 | %95,5 | 0,43 |
| Model | %62,5 | %95,7 | 0,43 |
| Sınıf başına seçim (sette kullanılan) | %63,9 | | |
| Sokak, model / sınıf kuralı | %75,3 / %62,2 | %98,6 / %99,0 | 0,26 / 0,39 |
| Üçüncül, model / sınıf kuralı | %70,9 / %67,1 | | |
| Otoyol, model / sınıf kuralı | %47,1 / %61,6 | | |

Dürüst okuma: genel kazanç küçük. Model sokaklarda ve üçüncül yollarda sınıf kuralından belirgin iyi, otoyolda ve birincil yolda kötü;
bu yüzden o sınıflarda sınıf kuralı kullanıldı. Etiketli örneklerin çoğu büyük yollardan; mahalle aralarındaki tahminler bu yüzden en az
sınanmış kısım. Ayrıntı: `model/olcum.json`, `model/sinif_secim.json`.

## Hazır iller

81 ilin hepsi hazır. 73 il 3B şehir zincirinin çıktısından; zincirin işlemediği 8 il (Artvin, Gümüşhane, Rize, Siirt, Tunceli, Bayburt,
Ardahan, Kilis) ve Bartın'ın noktaları `kod/eksik_iller.sh` ile aynı kodla bu klasörde üretildi. İl başına sayılar: `hf/ozet_il.csv`.

## Gösterim

`web/index.html`: MapLibre GL ve OpenFreeMap altlığı. Beş bölge: İstanbul Tarihî Yarımada, Ankara Kızılay, İzmir Konak–Alsancak,
Trabzon merkez, Sakarya Adapazarı (her biri ~4 × 3 km, 0,6–0,9 MB). Yakınlaşınca (≥ 15) taşıt yolu ve kaldırım metre ölçeğinde,
şerit çizgileri ve yaya geçitleri (yola göre döndürülmüş zebra) ≥ 16,5'te çizilir. "Kaynağa göre renk" kipi her yolu şerit bilgisinin
kaynağına göre boyar. Bir yola tıklayınca değerler ve kaynakları görünür.

```
python -m http.server 8817 -d web
```

Şerit çizgileri yalnız üçüncül ve üstü yollarda çizilir. Çift yönlü yolda şerit sayısı çiftse ortaya düz çizgi konur. Bu bir gösterim
kuralı; gerçek yol çizgisi verisi değil.

## Klasörler

- `kod/ozellik.py`: il başına taşıt yolu öznitelikleri (OSM etiketleri, bina arası koridor)
- `kod/egit.py`: şerit modeli ve il dışarıda sınama → `model/olcum.json`, `model/sinif_secim.json`
- `kod/detay.py`: şerit, genişlik, kaldırım ve kaynakları
- `kod/nokta_cek.py`: OSM Overpass'tan geçit, ışık, durak, dur/yol ver, hız kesici
- `kod/eksik_iller.sh`: verilen iller için ozellik → detay → nokta sırasını çalıştırır (çıktı `veri/`)
- `kod/paket.py`: veri seti dosyaları (`ozet` dağılımı ölçer, `yaz` GeoParquet yazar)
- `kod/demo_hazirla.py`: gösterim için bölge dosyaları
- `kod/video.py`: başsız Chrome ile tanıtım videosu ve GIF
- `hf/`: veri seti kartı, özet dosyaları; `hf/yollar/`, `hf/noktalar/` (~400 MB) ve `model/serit_model.joblib` depoda yok, veri setinde duruyor

`ozellik.py` ve `nokta_cek.py`, il başına OSM yol ve bina katmanlarını (GeoParquet) `YD_ATLAS` ortam değişkeninin gösterdiği klasörden okur
(`cikti/yol/il=NN/`, `cikti/bina/il=NN/`, `ham/osm_il/yol/il=NN/`). Sıra: `ozellik.py` → `egit.py` → `detay.py`, `nokta_cek.py` → `paket.py yaz`.

## Kaynaklar ve lisans

Yollar ve noktalar © OpenStreetMap katkıcıları (ODbL). Bina tabanları: OSM ve Microsoft Global ML Building Footprints (ODbL).
Veri seti ODbL 1.0, kod MIT lisanslı. Altlık harita: [OpenFreeMap](https://openfreemap.org) (OpenMapTiles, OSM).

## English

**Yol Detay** ("road detail") is an open dataset of drivable roads in Turkey (all 81 provinces, 1.98 million OSM ways, 789,000 km)
with lane count, carriageway width, sidewalk width on each side, and the pedestrian crossings, traffic signals and bus stops on them.
Every value carries a source label: an OSM tag, a model estimate, or a default.

- **Lanes:** OSM `lanes` where tagged (3.5% of ways, 7.4% of length; 98% of motorway length but 0.7% of residential streets).
  Otherwise a per-class choice between a gradient-boosting model and the most common lane count of that road class, picked by
  leave-one-province-out validation. Honest result: the model barely beats the class rule overall (62.5% vs 62.3% exact, 95.7% within one lane);
  it helps on residential streets (75% vs 62%) and hurts on motorways, so the rule is used there.
- **Carriageway width:** lanes × a standard lane width, squeezed to the building-to-building corridor where that is narrower; OSM `width` is rare (0.05%).
- **Sidewalks:** inferred from the gap between buildings and the carriageway edge on urban roads (59% of ways), 2 m default where the gap
  could not be measured (2%), none on rural roads and on classes without kerbs (39%). OSM `sidewalk` tags were not in our extract; the next version will read them.
- **Points:** 41,627 crossings, 13,748 signals and 44,315 bus stops from OSM, linked to the nearest road within 12 m.

Files: one GeoParquet per province (`yollar/` roads, `noktalar/` points, WGS84), plus `ozet.json` and `ozet_il.csv` with the source breakdown.
The browser demo in `web/` draws five city centres at metre scale (carriageway, sidewalks, kerbs, lane markings, rotated zebra crossings) and can
colour every road by the source of its lane count. Lane markings in the demo are a drawing rule, not surveyed paint data.

Data © OpenStreetMap contributors (ODbL); building footprints from OSM and Microsoft Global ML Building Footprints (ODbL).
Dataset: ODbL 1.0. Code: MIT.
