# Finansal etki raporu — Sentetik A
**Santral:** Sentetik A  ·  **Dönem:** 2026 53. hafta (28 Aralık – 3 Ocak)

## Durum
<b>SENARYO HESABI</b>. Senaryo fiyatı, varsayılan sistem yönü ya da seçilen pozisyon senaryosu kullanıldı; tutarlar varsayımsaldır, karar için tek başına okunmaz. İşaret: artı = santral lehine (alacak), eksi = santral aleyhine (borç).

## Kimlik ve dönem
|                  | Değer                                                                          |
|:-----------------|:-------------------------------------------------------------------------------|
| Santral          | Sentetik A                                                                     |
| Kurulu güç (kWp) | 1000.0                                                                         |
| Dönem            | 2026 53. hafta (28 Aralık – 3 Ocak) (2026-12-28 – 2027-01-04, Europe/Istanbul) |
| Dönem türü       | hafta                                                                          |
| Saat             | 168                                                                            |
| Üretim girdisi   | SCADA ölçümü                                                                   |
| Hesap sözlüğü    | 2026-11-11                                                                     |
| Hesap durumu     | gece kaydı                                                                     |
| Hesap zamanı     | 2026-12-22T13:20:14+00:00                                                      |

## Üretim ve program
|                               | Değer                                               |
|:------------------------------|:----------------------------------------------------|
| Planlanan üretim (MWh)        | 45.195                                              |
| Program kaynağı               | PVQuant önerisi (0 saat bildirilen, 168 saat öneri) |
| Gerçekleşen üretim (MWh)      | 50.649                                              |
| Ölçülen saat                  | 168 / 168                                           |
| Ölçüm sınırı                  | tesis brüt AC (SCADA)                               |
| Ölçüm kapsaması (%)           | 100.0                                               |
| Gün öncesi tahmin (MWh)       | 45.195                                              |
| Üretim ve program farkı (MWh) | 5.454                                               |
| Fark (%)                      | 12.07                                               |
| Yön                           | fazla                                               |
| Ortak saat                    | 168                                                 |

## Finansal sonuç bileşenleri
|    | Bileşen                                                                     |   Net (TL) |   Alacak (TL) |   Borç (TL) | Nitelik        | Toplama girer   | Kapsam (saat)   | Kaynak                                                                | Kural sürümü                         |
|---:|:----------------------------------------------------------------------------|-----------:|--------------:|------------:|:---------------|:----------------|:----------------|:----------------------------------------------------------------------|:-------------------------------------|
|  0 | Enerji satışı                                                               |  134310.94 |     134310.94 |        0.00 | senaryo        | evet            | 168 / 168       | gerçekleşen üretim × PTF (tarife girilmedi)                           | —                                    |
|  1 | Enerji dengesizlik tutarı                                                   |    7100.49 |       7100.49 |        0.00 | senaryo, kısmi | evet            | 96 / 168        | PVQuant yeniden hesabı (Doğruluk ve Mutabakat ile aynı saatlik hesap) | edt-2026-V100-edta_ayrik+kupst-14907 |
|  2 | KGÜP sapma tutarı (KÜPST)                                                   |    -250.93 |          0.00 |      250.93 | senaryo        | evet            | 168 / 168       | kural tablosu                                                         | edt-2026-V100-edta_ayrik+kupst-14907 |
|  3 | Enerji dengesizlik tutarı, 2027 saatleri (Ön hesap — kurum teyidi bekliyor) |    6253.00 |       6253.00 |        0.00 | senaryo        | hayır           | 72 / 168        | PVQuant ön hesabı (2026 formülü, 2027 teslim saatleri)                | edt-2026-V100-edta_ayrik+kupst-14907 |
|  4 | DSG içinde enerji dengesizlik tutarı (Ön hesap — kurum teyidi bekliyor)     |    9132.00 |       9132.00 |        0.00 | senaryo        | hayır           | 168 / 168       | DSG «DSG-M2», 2 üye, dağıtım: sapma payına göre                       | —                                    |
|  5 | Dengesizlik teminatı (gösterge)                                             |     nan    |        nan    |      nan    | eksik          | hayır           | —               | EPİAŞ teminat tanımı                                                  | —                                    |
|  6 | Üretim düşüklüğü (gelir kaybı tahmini)                                      |     nan    |        nan    |      nan    | eksik          | hayır           | —               | kayıp ayrışımı                                                        | —                                    |
|  7 | Kullanılabilirlik sözleşme açığı (kıyas tabanı)                             |     nan    |        nan    |      nan    | eksik          | hayır           | —               | santral ayarı                                                         | —                                    |
|  8 | İleriye dönük maruziyet (senaryo)                                           |     nan    |        nan    |      nan    | eksik          | hayır           | —               | —                                                                     | —                                    |

## Toplam
<b>126.697 TL</b> net (alacak 126.948 TL, borç 251 TL); nitelik <b>senaryo</b>; toplanan: satis_geliri, dengesizlik, kupst; eksik: yok; kısmi: dengesizlik (bu kalemler ölçümü ve programı olan saatlerin yalnız bir bölümünde hesaplandı; toplam kesin değildir). nakit merceği (C1): pozisyon × fiyat + EDT(+) − EDT(−) − KÜPST (net; resmî satırlar, DSG, referans gelir, kayıp, göstergeler, üretim düşüklüğü ve maruziyet toplama girmez).

## Ön hesap — kurum teyidi bekliyor
<b>6.253 TL</b> — 2027-01-01 – 2027-01-03 teslim günlerinin (72 saat) enerji dengesizlik tutarı, <b>Ön hesap — kurum teyidi bekliyor</b>. Bu tutar yukarıdaki toplama KATILMADI; toplam bu yüzden kesin değildir. 2026 dengesizlik formülü 2027 saatlerine uygulandı (kurum teyidi bekleniyor). Uygulanan formülün dayanağı: DUY m.110(1)-(2) (RG 29.12.2025-33122 Md.17); Karar 14030 (k/l); Karar 14911 (V = 100; «yayımı takip eden fatura dönemi» → 1.11.2026 çıkarım, EPİAŞ uygulama duyurusu bulunamadı); EPİAŞ günlük bülteni 01.11.2026 12:00 P(+) = 94,00 = 100·(1−0,06) — V = 100 ile tutarlı; ikinci bağımsız kaynak (müşteri Kasım bildirimi) beklenir (T-05, AK-0015); EDTA/EDTB dönem bazlı max/min (RG 19.10.2026-33405 Md.22); AFL 4500: Karar 14459 (RG 3.4.2026-33213 s.47) Ön hesap: 1.1.2027 sonrası saatlerde dengesizlik formülü için kurum teyidi bekleniyor; tutar 2026 formülüyle hesaplandı. Kesin toplam, kapanış, rapor toplamı, fatura, kesin üye payı ve uyarı eşiği olarak kullanılmaz.

## Resmî bildirimle karşılaştırma
Resmî karşılık aylık EPİAŞ bildiriminden alınır; gün, hafta, çeyrek ve yıl dönemlerinde yalnız PVQuant hesabı gösterilir (ay dönemini seçin).

## Fiyat kaynakları
EPİAŞ saatlik fiyat ve sistem yönü: 0 saat; senaryo fiyatı: 168 saat (sistem yönü dengede varsayıldı: 168 saat). Satış fiyatı: tarife yok, ortalama 2.652 TL/MWh.

## Sözleşme varsayımları
|                  | Değer                      |
|:-----------------|:---------------------------|
| Satış tarifesi   | tarife yok                 |
| Tarife özeti     | tarife yok                 |
| Piyasa pozisyonu | satış programa eşit        |
| YEKDEM rejimi    | YEKDEM dışı / belirtilmedi |
| Piyasa segmenti  | lisansli_serbest           |
| LÜY istisnası    | hayır                      |
| Üretim girdisi   | scada                      |
| Senaryo          | yok                        |

## Kural sürümleri ve dayanak
|    | Bileşen                                                                     | Kural sürümü                         | Dayanak                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
|---:|:----------------------------------------------------------------------------|:-------------------------------------|:-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
|  0 | Enerji dengesizlik tutarı                                                   | edt-2026-V100-edta_ayrik+kupst-14907 | DUY m.110(1)-(2) (RG 29.12.2025-33122 Md.17); Karar 14030 (k/l); Karar 14911 (V = 100; «yayımı takip eden fatura dönemi» → 1.11.2026 çıkarım, EPİAŞ uygulama duyurusu bulunamadı); EPİAŞ günlük bülteni 01.11.2026 12:00 P(+) = 94,00 = 100·(1−0,06) — V = 100 ile tutarlı; ikinci bağımsız kaynak (müşteri Kasım bildirimi) beklenir (T-05, AK-0015); EDTA/EDTB dönem bazlı max/min (RG 19.10.2026-33405 Md.22); AFL 4500: Karar 14459 (RG 3.4.2026-33213 s.47) |
|  1 | KGÜP sapma tutarı (KÜPST)                                                   | edt-2026-V100-edta_ayrik+kupst-14907 | Karar 14907 Md.1(1) net sapma, Md.2(1)(f), Md.3(1)(b) (RG 19.10.2026-33405); Md.7 «takip eden fatura dönemi» → 1.11.2026 çıkarım                                                                                                                                                                                                                                                                                                                                 |
|  2 | Enerji dengesizlik tutarı, 2027 saatleri (Ön hesap — kurum teyidi bekliyor) | edt-2026-V100-edta_ayrik+kupst-14907 | DUY m.110(1)-(2) (RG 29.12.2025-33122 Md.17); Karar 14030 (k/l); Karar 14911 (V = 100; «yayımı takip eden fatura dönemi» → 1.11.2026 çıkarım, EPİAŞ uygulama duyurusu bulunamadı); EPİAŞ günlük bülteni 01.11.2026 12:00 P(+) = 94,00 = 100·(1−0,06) — V = 100 ile tutarlı; ikinci bağımsız kaynak (müşteri Kasım bildirimi) beklenir (T-05, AK-0015); EDTA/EDTB dönem bazlı max/min (RG 19.10.2026-33405 Md.22); AFL 4500: Karar 14459 (RG 3.4.2026-33213 s.47) |

## Üretim düşüklüğü
Üretim düşüklüğü sınıfı yok.

## Üretim düşüklüğü notu
Program farkı: eksik 0,0 MWh, fazla 5,5 MWh (PVQuant önerisi); tahmin hatası hesaplanmadı; enerji performansı —. Üretim düşüklüğü, hava tahmini girdili fizik beklentisi ile gerçekleşen arasındaki farkın neden sınıflarıdır; TL karşılığı satış fiyatıyla gelir kaybı tahminidir, fatura ya da uzlaştırma kalemi değildir ve dengesizlik satırıyla toplanmaz (aynı saatlerin farklı tabanı). Program ile gerçekleşen arasındaki fark tahmin hatasıdır; mali karşılığı enerji dengesizlik satırındadır, burada ikinci kez sayılmaz.

## İleriye dönük maruziyet (senaryo)
İleriye dönük maruziyet senaryodur: gelecek günlerin programı × son dönemde planlanan MWh başına gerçekleşen net uzlaştırma tutarının dağılımı (çeyrekler). Fiyat, sistem yönü ve sapma geleceği bilinmez; bin TL'ye yuvarlanır, vaat değildir. Gelecek günler için program ya da tahmin yok.

## Ne yapmalı
|    | Tür   | Gözlem                                                                                                                                                                             | Sayfa     |
|---:|:------|:-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:----------|
|  0 | eylem | Üretim programınız ile gerçekleşen üretim arasındaki fark %12,1 (fazla üretim). Güncel tahmini Tahminler, gün içi program düzeltme önerisini KGÜP sayfasında kontrol edin.         | kgup      |
|  1 | eylem | Bu dönemdeki mali etki, eksik piyasa verisi nedeniyle kesinleştirilemedi: 168 saatte senaryo fiyatı kullanıldı. EPİAŞ piyasa verisi bağlantısını Ayarlar sayfasından kontrol edin. | kurulus   |
|  2 | bilgi | Resmî karşılık aylık EPİAŞ bildiriminden alınır; gün, hafta, çeyrek ve yıl dönemlerinde yalnız PVQuant hesabı gösterilir (ay dönemini seçin).                                      | —         |
|  3 | eylem | Satış tarifesi girilmediğinden gelir piyasa fiyatı varsayımıyla hesaplandı; Santral ayarlarından satış tarifesini girin.                                                           | santralim |
|  4 | bilgi | Bildirilen KGÜP yüklü olmadığından program PVQuant önerisidir; TPYS'ye bildirdiğiniz dosyayı KGÜP sayfasından yüklerseniz hesap fiilî programla yapılır.                           | kgup      |
|  5 | bilgi | Kullanılabilirlik sözleşme eşiği girilmediğinden sözleşme açığı hesaplanmadı; O&M sözleşmenizdeki eşiği Santral ayarlarına girebilirsiniz.                                         | santralim |

## Veri kalitesi sınırları
• Satış geliri santral ayarlarındaki tarifeyle gerçekleşen üretimin çarpımıdır; fatura ya da EPİAŞ uzlaştırma sonucu değildir. Uzlaştırma kalemleri (dengesizlik, KGÜP sapma tutarı) bu tutara dâhil değildir.<br>• Santral ayarlarında satış tarifesi girilmediğinden gelir piyasa fiyatı (PTF) varsayımıyla hesaplandı; senaryo niteliğindedir.<br>• Resmî karşılık aylık EPİAŞ bildiriminden alınır; gün, hafta, çeyrek ve yıl dönemlerinde yalnız PVQuant hesabı gösterilir (ay dönemini seçin).<br>• Enerji dengesizlik tutarı ve KGÜP sapma tutarı PVQuant'ın EPİAŞ saatlik fiyatı ve sistem yönüyle yeniden hesabıdır; EPİAŞ uzlaştırma sonucu değildir. İşaret: artı santral lehine (alacak), eksi aleyhine (borç).<br>• Toplam, 2027 saatlerinin enerji dengesizlik tutarını içermez (ön hesap; kurum teyidi bekliyor) — bu toplam kesin değildir.<br>• Kısmi: tutar, ölçümü ve programı olan 168 saatin 96 saatinde hesaplandı; kalan 72 saatin tutarı bu toplamda yok.<br>• 168 saatte senaryo fiyatı kullanıldı, sistem yönü dengede varsayıldı; tutar senaryo niteliğindedir.<br>• 2027 teslim saatlerinin (72 saat) enerji dengesizlik tutarı bu satırda yok; ön hesap olarak ayrı satırda (Ön hesap — kurum teyidi bekliyor).<br>• Ön hesap: 1.1.2027 sonrası saatlerde dengesizlik formülü için kurum teyidi bekleniyor; tutar 2026 formülüyle hesaplandı. Kesin toplam, kapanış, rapor toplamı, fatura, kesin üye payı ve uyarı eşiği olarak kullanılmaz.<br>• Senaryo fiyatı / varsayılan sistem yönü kullanılan saatler içerir.<br>• DSG içindeki tutar tek başına dengesizlik tutarının yerine geçer, onunla toplanmaz; üyelik ve dağıtım anahtarı sözleşme verisi olmadığından senaryo niteliğindedir.<br>• Tek başına 13.353 TL; netleşme farkı -4.221 TL (artı = lehte. varsayımsal); üye payı %65,9,<br>• Üye eşiği %4,9 (PH = max(A, F)).<br>• Risk katsayısı girilmedi ya da yeterli ay yok; tutar verilmez.<br>• Beklenen üretim verisi yok.<br>• Sözleşme eşiği girilmedi ya da kullanılabilirlik hesaplanamadı.<br>• Gelecek günler için program yok.

## Formüller
Enerji satışı = Σ(gerçekleşen MWh × tarife fiyatı). Enerji dengesizlik tutarı = Σ saatlik EDT (EDT(+) alacak, EDT(−) borç; 19.10.2026'dan EDTA/EDTB ayrık toplama, DUY m.110); fiyatlar P(−) = max(V, PTF, SMF)·(1+k), P(+) = min(PTF, SMF)·(1−l). KGÜP sapma tutarı = Σ KÜPSM × max(taban, PTF, SMF) × n; KÜPSM = max(0, |sapma| − m × BUDÜP). Toplam = enerji satışı + dengesizlik + KGÜP sapma tutarı (net, artı santral lehine). Üretim düşüklüğü = Σ max(beklenen − gerçek, 0) × satış fiyatı, neden sınıfına göre (toplanmaz). İleriye dönük maruziyet = gelecek program (MWh) × son dönemin günlük (EDT net − KÜPST) / planlanan MWh oranının çeyrekleri (toplanmaz).

## Yeniden üretim kimliği
Hesap sözlüğü 2026-11-11; kural sürümü edt-2026-V100-edta_ayrik+kupst-14907; üretim girdisi scada; tarife özeti —; yazılım —; kayıt bd5ac542-b344-4052-b0a3-a2297fbb297d; hesap zamanı 2026-12-22T13:20:14+00:00. Bu rapor resmî uzlaştırma belgesi değildir; EPİAŞ bildirimi esastır. Aynı dönem, aynı girdi ve aynı sözlükle aynı sonuç üretilir.

---
Hava verisi: ECMWF Open Data (IFS / AIFS) (CC BY 4.0) · ICON-EU (DWD Open Data) (CC BY 4.0) · GFS / GEFS (NOAA NCEP) (Kamu malı (public domain)) · PVGIS v5.3 (SARAH-3, ERA5) (CC BY 4.0) · Gerçekleşme: santral SCADA'sı · Fizik modeli: pvlib. Veriler PVQuant tarafından işlenmiştir; kaynaklar bu ürünü desteklemez.
