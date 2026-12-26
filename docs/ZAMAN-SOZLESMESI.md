# Zaman sözleşmesi (Faz 4 F4-D, v2.599)

Tarih: 12 Kasım 2026. Kod: `src/pvquant/zaman.py` (saf, tek yer). Testler: `tests/test_zaman_v2599.py`. İlgili: `docs/VERI-KALITESI.md`
(`scada_hourly.kaynak_damga_tipi`), `docs/TAHMIN-ARSIVI.md`.

## Kurallar

1. **Saklama UTC, tz-aware.** `scada_hourly.ts_utc`, `forecast_values.ts_utc`, `sayac_saatlik.ts_utc`, `meteo_*.ts_utc` hep UTC. Yerel
   gösterim arayüzde; hesap yerel güne ihtiyaç duyarsa `zaman.santral_gunu` / `zaman.piyasa_gunu` kullanır.
2. **Aralık başı.** Saatlik satır damgası aralığın BAŞIdır: 10:00 = 10:00–11:00 üretimi/tahmini. Bu, arşivin tek konvansiyonudur.
   Kaynak başka konvansiyon kullanıyorsa yükleme yolunda çevrilir ve kaynağın konvansiyonu künyeye yazılır (`kaynak_damga_tipi`:
   `aralik_basi` | `aralik_sonu` | `anlik`; `TransformSpec.damga_duzeltme`: `saat-1`, `adim_geri`).
   - Hour-ending dosya (saat kolonu 1–24): saat−1 (24 → 23:00 aynı gün). Eskiden `mod 24` 24'ü günün 00:00'ına yığıyordu (hata).
   - «24:00» damgası = ertesi gün 00:00 (sayaç OSOS kuralıyla aynı; `transform._yirmi_dort_sifirla`).
   - Aralık sonu damgalı 15 dk/saatlik dosya: `damga_tipi="aralik_sonu"` → bir adım geri. API: `POST /v1/plants/{id}/scada` form alanı
     `damga_tipi` (varsayılan `aralik_basi`).
   - Anlık ölçüm (`anlik`): kaydırılmaz; o anı izleyen aralığın temsilcisi sayılır, künye bunu söyler.
3. **Piyasa dilimi tek tanım.** `zaman.PIYASA_TZ = "Europe/Istanbul"`; `IST` / `IST_AD` / `PIYASA_TZ` adları (12 modül) buna bağlıdır.
   Bekçi: kodda başka `= "Europe/Istanbul"` ataması yok (SQL içindeki `AT TIME ZONE 'Europe/Istanbul'` metinleri ayrı; F4-D sonrası rötuş).
   Türkiye 2016'dan beri yaz saati uygulamaz; DST mantığı yalnız yabancı dilimli kaynak dosyalar içindir (Europe/Berlin testi).
4. **Günler.** Piyasa günü (uzlaştırma, KGÜP, DGP, program kesimi) İstanbul takvim günüdür: `zaman.gun_basi_utc(gun)`,
   `zaman.program_kesimi(gun)` (D-1 15:30; 2024 ve öncesi 16:00 — `kurallar.kgup_kesim`). Santral günü (`plants.tz`) rapor/dönem
   kırpması içindir. **`skill_daily.date` UTC günüdür** (worker `df.ts_utc.dt.date`): karne günü = UTC günü; piyasa gününe geçiş
   AYRI karar (geçmiş satırlar yeniden hesaplanmadan karşılaştırılamaz).
5. **Dönem kodları** tek çözümleyiciden: `ext/platform/finans.donem_cozumle` (gün/hafta/ay/çeyrek/yıl; süren dönem bugüne kırpılır;
   gelecek dönem hata; yerel dilimde 23/25 saatlik gün). `aylik_rapor_service.donem_cozumle` ona devreder (yalnız ay/çeyrek/yıl kabul eder).
6. **15 dakika politikası.** Arşiv saatliktir; gerçek 15 dk tahmin ÜRETİLMEZ ve iddia edilmez. `ext/tahmin/alt_saatlik.saatlikten_15dk`
   saatlik değeri açık gök profiliyle DAĞITIR; çıktı `attrs["yontem"]` = «saatlik dağıtım (açık gök profili) — 15 dk ölçüm ya da tahmin
   değildir»; saatlik girdide olmayan saat 0 değil EKSİK (NaN) kalır (eski `fillna(0)` kaldırıldı). Toplayıcı 15 dk tablosu
   `attrs["dagitim_yontemi"]` taşır. Piyasanın 15 dk'ya geçişi doğrulanınca (kural sicili bayrağı, F4-F) tahmin çözünürlüğü ayrı paketle açılır.
7. **Yaz saati geçişi** (yabancı dilim): satır düşmez, bayraklanır (`dst_ambiguous`; v2.598 M4).
8. **Enerji korunur.** Saatliğe indirgemede enerji TOPLANIR, güç ORTALANIR; boş saat enerjisi 0 değil NaN (`eksik`).

## Bilinen açık noktalar

- SQL metinlerinde `AT TIME ZONE 'Europe/Istanbul'` literal'leri (dengesizlik, kgup) — F4-D'de dokunulmadı; `kgup_kesim_sql` gibi
  üretici bir yardımcıya taşınması sonraki rötuş.
- `skill_daily.date` UTC günü (madde 4) — belgelendi, değiştirilmedi.
- Web yükleme sihirbazında `damga_tipi` seçimi yok (API alanı var); F4-K.

## Dönem: takvim, «sürüyor mu» ve hesap anı (T4.5-C)

- **Takvim** — dönemin tam aralığı `[bas, takvim_bit)`; `takvim_gun`, `takvim_saat`. Aralık 744 saattir; bu tek başına hata değildir.
- **Pencere** — `[bas, bit)`: süren dönemde bugün dâhil kırpılır (`kirpildi`). Dönemin son gününde pencere takvim sonudur (`kirpildi = false`).
- **Sürüyor mu** — `suruyor = bas ≤ bugün < takvim_bit`. Son gün dâhildir: gün bitmeden dönem kapanmaz. «Süren dönem» etiketi buna bağlıdır.
- **Hesap anı ve tamamlanan saat** — dönem sözlüğünde yoktur (her çağrıda değişir; sözlük kayıtlı hesapların girdi özetine girer).
  `finans.tamamlanan_saat(donem, simdi)` ayrı saf işlevdir. Henüz yaşanmamış saat eksik ölçüm değildir.
- **Girdi özeti** — `DONEM_EK_ALANLAR` kayıtlı hesap özetinin dışında tutulur; geçmiş dönemlerin özeti değişmez, tutar yeniden yazılmaz.
- **«Bugün» kimin günü** — sunucuda ve istemcide aynı: santrale bağlı işlevde santralin dilimi (`plants.tz`), piyasa işlevinde
  (portföy, mutabakat, paylaşım bitişi) `PIYASA_TZ`. İstemci cihazın saat dilimini hiçbir gün hesabında kullanmaz
  (`web/src/lib/takvim.ts`); saatler de piyasa dilimiyle yazılır.

## Beklenen – gerçekleşen karşılaştırması: tek aralık, ortak günler (T4.5-D)

- **Tek aralık** — «Beklenen – gerçekleşen» şablonu iki tarafı aynı yerel tarih aralığından okur: santralın yerel gününe göre tamamlanmış son
  `gun` gün, `[bugün − gun, bugün)`. Ölçüm sorgusunun UTC sınırları bu yerel günlerin başlangıç anlarıdır (yaz saati günleri 23/25 saat).
  İçinde bulunulan gün karşılaştırmaya girmez: beklentisi tam gün, ölçümü yarımdır.
- **Ortak günler** — toplam, fark ve oran yalnız iki değerin de bulunduğu günlerden hesaplanır. Yalnız beklentisi ya da yalnız ölçümü olan günler
  toplamlara girmez; sayıları «Kapsam» tablosunda gösterilir. Dönem raporunun özet sapması ve ay satırlarının sapması aynı kuralı kullanır.
- **Eksik ≠ sıfır** — değeri olmayan gün sıfır kWh sayılmaz. Ölçülen sıfır üretim veridir; ortak gündeyse toplama ve orana girer.
- **Hesaplanamayan oran** — ortak gün yoksa ya da beklenen toplamı sıfırsa oran yazılmaz (tabloda «—»); sıfır ya da sonsuz üretilmez.
- **Excel** — saatlik sayfada isteğe bağlı fizik kolonlarında (DC güç, POA, hücre sıcaklığı) değeri olmayan saat boş hücredir; gerçek sıfır
  sayısal 0 olarak yazılır.

## Karşılaştırma: kısmi gün, enerji kaynağı ve saat etiketi (T4.5-Ek, 21.12.2026)

- **Kısmi gün tam gün gibi değerlendirilmez.** Günlük karşılaştırmada (dönem raporu özeti/ay satırları ve «Beklenen – gerçekleşen» şablonu) bir gün
  ancak GÜNDÜZ saat başlarının hepsi (saat ortasında güneş yüksekliği > 0°) geçerli ölçülmüşse tamdır; gece saatlerinin eksikliği günü kısmi yapmaz.
  Konum yoksa günün bütün saatleri gerekir. Kısmi günler karşılaştırma dışıdır ve sayıları gösterilir (`aylik_rapor_service.gun_kapsami`).
- **Karşılaştırılan toplamlar ortak günlerden.** Dönem raporunda «Üretim/Beklenen, karşılaştırılan günler» yalnız iki değeri de bulunan tam günlerden
  (`ozet.karsilastirma`); «bütün dönem» toplamları (`ozet.uretim_kwh`, `ozet.beklenen_kwh`; dış API sözleşmesi) ayrı gösterilir.
- **Enerji kaynağı tek:** dönem raporu ve şablon `COALESCE(energy_kwh, power_kw)` toplar (enerji kaydı yoksa güç × 1 saat). `report_service` ve
  `paylasim_service` hâlâ `sum(power_kw)` kullanır — inceleme bulgusu, bu pakette değiştirilmedi.
- **Saat etiketi.** Panelde piyasa saatleri «TSİ» etiketiyle (`bicim.zamanTr`), santrale bağlı saatler santralin yerel saati + dilim kısa adıyla
  (`saatDilimiEtiketi`, örn. «GMT+9»). Yabancı santralin yerel saati korunur.
