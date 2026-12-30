# PVQuant — Müşteri alım kılavuzu (gerçek veriyle ilk 30 gün) — T1, 08.12.2026

Amaç: bir müşteri santralini sıfırdan, tekrarlanabilir adımlarla ve kanıtla servise almak. Her adımın «hazır» ölçütü ve kullanılan mevcut araç yazılıdır;
yeni mekanizma icat edilmez. Üretimde her yazma işlemi yetki ve iz (denetim izi, jobs_log) ister. Çekirdek model, eşikler ve finansal mantık değişmez.

## 0. Ön koşullar (operasyon)
- Canlı sürüm ve D4 PASS (son: 6f5bc65, DB v2681). Yedek + geri dönüş etiketleri (`scripts/yedek_al.sh`, `:canli-<sha>`).
- Uyarı kanalı çalışır (`scripts/uyari_kanali_test.py`; son kanıt 07.12). Sentry DSN **boş** (T4, ayrı yetki).
- Müşteri sözleşmesi/veri erişim izni (SCADA, bulut hesabı ya da OSOS yetkisi). Hukuki kalıp ürün dışıdır (yol haritası §3-4).

## 1. Kiracı (müşteri hesabı)
- Yol: Yönetim paneli (`/yonetim`, platform kullanıcısı) → **Kiracı oluştur** (`platform_service.kiraci_olustur`: firma, yönetici e-postası, plan).
  Yönetici parolası rastgele üretilir ve kimseye gösterilmez; **davet bağlantısı** e-postayla gider (SMTP yoksa yalnız «sahip» rolüne yanıtta düşer).
- Hazır ölçütü: kiracı `active`, plan/modüller doğru (`kiraci_abonelik`, `plan_modulleri`), yönetici ilk girişini yaptı (2FA isteğe bağlı).
- Yalıtım: tüm veri RLS ile kiracı bağlamında; operatör müşteri verisini yalnız salt-okunur bağlamda görür.

## 2. Santral kaydı (künye)
- Yol: müşteri paneli **Santralim → Santral ekle** ya da `POST /v1/plants` (`plant_service.olustur`).
- Zorunlu: ad, enlem/boylam, saat dilimi, `capacity_kwp` (DC). Şiddetle önerilen: `ac_limit_kw` (kırpma ve AC aşım kontrolü), eğim/azimut (ya da tracker),
  `panel_tech` (mono | bifacial; eski kayıtlarda `monofacial` → `mono` eşlenir), devreye alma / kabul tarihi (DSG lisans eşikleri, R-4).
- Hazır ölçütü: künye tamam; `santral_kunye` ve PlantSpec doğrulaması hatasız (yanlış teknoloji adı kalibrasyonu 2 ay sessizce engelledi — 01.10 vakası).

## 3. Veri (tahmini besleyen yollar: dosya ve canlı; bulut bağlayıcı bugün yalnız kıyas içindir)
| Yol | Araç | Not |
|---|---|---|
| Dosya (CSV/XLSX) | **Santralim → Veri yükle** → önizleme (`preview_file`: kodlama, ayraç, başlık satırı, sütun eşleme, zaman damgası konvansiyonu) → onay → kayıt (`yukle_ve_kaydet`) | Şablon: `Time, Active Power(kW), [POA Irradiance(W/m2)], [Ambient Temperature(°C)], [Wind Speed(m/s)]`; kaynak saat dilimi ve damga tipi (aralık başı/sonu) sorulur; 5/15 dk veri saate toplanır (`kapsama_dk`) |
| Bulut bağlayıcı (**tahmini beslemez**) | FusionSolar, Sungrow iSolarCloud, SolarEdge (OAuth), Growatt, Solis — `bulut_kimlik` (sırlar kasada, KEK) → saatlik çekim işi | **Gerçek hesapla doğrulanmadı** (beş bağlayıcının sicil durumu `uygulandi_dogrulanmadi`, `io/bulut/temel.py`). Çekim yalnız ham tabloya (`bulut_saatlik_ham`) ve «birim doğrulandı» işaretinden sonra gölge tabloya (`kaynak_saatlik`) yazar; `scada_hourly`'ye YAZMAZ: tahmin, doğruluk ve kalibrasyon bu veriyi okumaz, müşteri yalnız «Kaynak kıyası» kartını görür (`bulut_cekis_service.py` belge dizesi). Geçmiş doldurma yok: her çekim bugün ve dünü ister. Müşteriye veri yolu olarak ÖNERİLMEZ; alımda dosya yolu kullanılır |
| Canlı (edge) | Modbus TCP / SunSpec / IEC 60870-5-104 — `edge_toplayici` + profil | Sahada toplayıcı kurulumu ister; tam saatler `scada_hourly`'ye yazılır. Kurulum paketi ve imzalı güncelleme yok (referans betik); gerçek sahada doğrulanmadı |
- Hazır ölçütü: `veri_ozeti` → ≥ 60 gün ölçüm, son ölçüm ≤ 30 gün (tazelik), sayaç/EPİAŞ varsa uzlaştırma serisiyle tutarlı. Kalibrasyon örneklemi
  (13.12 K-1 düzeltmesi; eski metin «≥500 temiz gündüz saati (Mod B kapısı)» diyordu, 500 Mod C/hibrit eşiğidir):
  - **Mod B (fizik kalibrasyonu, `calib_service.mod_b_kapisi`):** ≥ **100** temizlenmiş gündüz saati (`MOD_B_ASGARI_SAAT`) **ve** örneklem dışı holdout
    (≥ 72 saat, ≥ 10 takvim günü) **ve** tavanlar (holdout WMAPE ≤ 35, |toplam sapma| ≤ 30, varsa önceki aktif holdout + 3 pt). Asgari saat tek başına
    uygunluk demek değildir; kapı üçünü birden ister.
  - **Mod C / hibrit artık modeli (`hybrid_residual`):** ≥ **500** temiz gündüz saati (eğitim asgarisi) + ≥ 30 gün gölge pilotu + aktivasyon yetkisi;
    müşteriye KAPALI (PVQUANT_MOD_C_MUSTERI=kapali). Onboarding kararı değildir.
- **Kalibrasyon penceresi (önemli):** iki pencere sınıfı vardır ve künyede ayrı yazılır (`pencere.sinif`):
  - **Operasyonel (işletme dönemi):** yalnız **NWP arşiv kesimi (02.10.2026 06:00 UTC) sonrası** ölçüm, tahminle aynı kendi NWP kaynağı (G2-C1).
  - **Tarihsel (geçmiş dönem):** tüm ölçüm; kesim öncesi meteo dış zincirden (CAMS → PVGIS ≤2023 → NASA POWER), kesim öncesi kendi NWP arşivi hiç okunmaz
    (sızıntı yok). Otomatik seçim: kesim sonrası temiz gündüz saati < 100 **ve** kesim öncesi ölçüm varsa tarihsel; aksi hâlde operasyonel.
  - Yalnız geçmiş veri getiren yeni müşteride **Mod A → B geçişi ilk gün mümkündür** (tarihsel pencere kapıdan geçerse); ~2 ay Mod A köprüsü ZORUNLU DEĞİLDİR
    (eski metin 08.12 03:40'tan önceki duruma aitti). Kesim sonrası ≥100 gündüz saati birikince aylık iş otomatik olarak operasyonel pencereye geçer; farklı
    kaynak/sınıf arasında challenger kıyası atlanır, tavanlar aynen uygulanır (K-2 kıyası ayrı karar).
  - `kalibrasyon_kos.py --plant <id>` çıktısındaki `veri.pencere` bunu gösterir; panelde Santralim → «Hava verisi kaynakları» kartı «Kalibrasyon penceresi»
    satırları (13.12 K-3): sınıf, kaynak ve işletme dönemi ölçümü n/100 (ilerleme = örneklem; uygunluk iddiası değil).
- **Tarihsel pencere (08.12, dal `urun-tarihsel-kalibrasyon`):** yalnız geçmiş veri getiren müşteri için `--pencere tarihsel` (otomatik: kesim sonrası <100 gündüz
  saati ve kesim öncesi ölçüm varsa) — TÜM ölçüm, meteo dış zincirden (**CAMS Radiation**: `PVQUANT_CAMS_EMAIL`; yoksa PVGIS ≤2023 / NASA POWER). Kesim öncesi kendi
  NWP arşivi hiçbir zaman okunmaz. Kapılar aynı; künyede `pencere.sinif=tarihsel`, `meteo_kaynak=cams`. Challenger kıyası yalnız aynı kaynak/sınıf arasında (farklıysa
  atlanır, tavanlar aynen). CAMS yoksa operasyonel pencereye düşer ve sebep künyeye yazılır. Mod A → B geçişi ilk gün mümkün; kesim sonrası veri birikince aylık iş
  kendi NWP'siyle operasyonel kalibrasyon üretir.
- **Sıcaklık/rüzgar tamamlama (08.12, dal `urun-tarihsel-sicaklik`):** CAMS yalnız ışınım verir; kesim öncesi dönemde sıcaklık/rüzgar zinciri
  kendi NWP arşivi → **ERA5 (Copernicus CDS; `PVQUANT_CDS_KEY` + `cdsapi` paketi gerekirse)** → **NASA POWER (hesap istemez; varsayılan çalışan yol)**;
  ayar `PVQUANT_TARIHSEL_SICAKLIK_YEDEGI` otomatik|era5|nasa_power|kapali. Kapsama <%80 ise kaynak sayılmaz; künye `sicaklik_kaynagi`. Her kaynak
  ücretsiz ve ticari kullanıma açık (Hakkında › lisanslar); Open-Meteo ücretsiz katmanı kullanılmaz. Önbellek `<nwp_dizin>/nasa|era5/`.

## 4. Veri kalitesi taraması (T2 — yalnız rapor, veri değiştirilmez)
- `veri_kalite_tarama.santral_tara(tenant, plant, ghi=…)` üç imza: **zaman kayması** (güç–ışınım aylık gecikme ≠ 0, ≥2 ay), **AC aşımı** (güç > AC sınırı×1,01),
  **kış üretim kaybı** (GHI ≥ 2 kWh/m²·gün iken özgül verim < 0,30). Işınım yoksa ölçülen POA proxy; o da yoksa yalnız AC aşımı.
- Uyarı = «doğrulanmış arıza» değildir; kaynak (işletmeci/sayaç/EPİAŞ) teyidi istenir. Kayma varsa kaynağın zaman damgası konvansiyonu düzeltilerek dosya **yeniden yüklenir** (veri kaydırılmaz).

## 5. Kalibrasyon
- Otomatik: ayın 1'i `aylik_kalibrasyon` (+ ertesi gün yeniden deneme). Elle: `scripts/kalibrasyon_kos.py --plant <id> [--yaz]` (kuru uygunluk → yaz).
- Mod B kabul kapısı (değişmez; `calib_service.mod_b_kapisi`): ≥ **100** temizlenmiş gündüz saati (`MOD_B_ASGARI_SAAT`), örneklem dışı holdout hesaplanmış, holdout WMAPE ≤ 35,
  |toplam sapma| ≤ 30, holdout ≥ 72 sa / ≥ 10 takvim günü, η_BoS kelepçeye dayanmaz, challenger ≤ şampiyon + 3 pt. (K7 19.12.2026: eski metin «≥500 temiz saat» diyordu —
  500, Mod C/hibrit **eğitim** asgarisidir (`hybrid_residual.fit`), Mod B kapısı değil; §3 ile aynı.)
  Red → kalibrasyon yazılmaz, mevcut korunur, **sebep çıktıda** (`mod_b_kapisi`).
- Mod C adayı: hibrit, servis edilen kalibrasyona bağlı eğitilir; C kapısı geçerse `aday` (active=false, onay bekler). Müşteri C servisi: küresel bayrak +
  santral onayı + terfi (`scripts/mod_c_aktivasyon.py`) — ayrı yetki; gölge ≥30 g kanıtı önce.

## 6. Tahmin, karne, finansal etki, uyarılar
- Tahmin: 02:00 UTC yayın koşusu (+ gün içi); ilk koşu kalibrasyon sonrası otomatik. Künye: mode, kalibrasyon_id, NWP koşu zamanı, geri_dusus.
- Karne: `gece_skill` — ölçüm geldikçe gün+kova WMAPE, PICP; ilk dolu karne ≥ 3 gün ölçüm sonrası. Doğruluk sayfası.
- Finansal Etki Merkezi: girdiler tarife/segment/sözleşme (`params_json`), fiilî program (KGÜP) ve uzlaştırma bildirimi; `uretim_ozeti` hesap durumu «doğrulanmadı» etiketlerini açık gösterir.
- Uyarılar: `alarm_service.tara` (veri tazeliği, üretim sapması…), hizmet uyarısı tek kanal; alıcı `PVQ_ALARM_TO`.

## 7. Prova (yerel, tekrarlanabilir)
```bash
PVQ_DB_URL=<yerel test DB> PYTHONPATH=src .venv/bin/python3 scripts/onboarding_prova.py --dosya <csv|xlsx> --kwp <DC kWp> --lat <> --lon <> \
  [--ac-limit <kW>] [--donusturucu zenodo_konya --yil 2025 --ghi-sutun "GHI(W/m2)"] [--hibrit] --cikti prova.json
```
Adımlar 0–11 (DB kapısı → kiracı → santral → dönüştürücü → içe alma → veri özeti → kalite taraması → kalibrasyon → tahmin → karne → FEM → alarm);
ilk FAIL'de durur, JSON rapor yazar. Yerel olmayan DB'ye `--uretim-onayi` olmadan yazmaz. Üretimde yalnız salt-okunur kontroller çalıştırılır (D4/D5 kalıbı).
İlk prova 08.12: Konya KTÜN çatı seti (Zenodo 19245713, 7.080 saat, 1,4 kW) — sonuç `11_URUN_TAMAMLAMA_YOL_HARITASI` ekinde.

## 8. Kabul kontrol listesi (müşteri başına)
☐ kiracı aktif + yönetici girişi · ☐ künye tam (kWp, AC, eğim/azimut, teknoloji, tarihler) · ☐ veri ≥60 g (öneri) ve Mod B kapısı için ≥100 temizlenmiş gündüz saati + holdout ≥72 sa/10 gün
(Mod C adayı ayrıca ≥500 temiz gündüz saati), tazelik ≤30 g (öneri; otomatik kalibrasyon ölçüm 60 günden eskiyse koşmaz, `KALIBRASYON_TAZELIK_GUN`) · ☐ kalite taraması: uyarılar
teyit edildi · ☐ Mod B kalibrasyon yazıldı (kapı kaydı) · ☐ ilk yayın koşusu künyesi (mode B) · ☐ 3 gün sonra karne dolu · ☐ FEM girdileri (tarife/segment) ve
«doğrulanmadı» alanları müşteriyle netleşti · ☐ uyarı alıcısı doğru · ☐ müşteri Mod C: KAPALI (ayrı karar).
☐ **Pilot hazırlığı kartı (17.12.2026, §51):** santral bilgileri (panel tipi, bifasiyal, izleyici, AC sınırı, ölçüm sınırı, devreye alma tarihi) «doğrulandı» — beyan/varsayılan/eksik kalmadı (onay müşteri/operatör eylemi, `PUT /v1/plants/{id}/pilot-hazirlik/onay`) · ☐ devreye alma rampası / kapasite basamağı taraması «imza yok» ya da işletmeci teyidiyle kalibrasyon penceresi başlangıcı önerilen tarihe çekildi (tavsiye; otomatik kırpma yok).

## 9. Kalibrasyon uygunluğu — tek doğru tablo ve müşteriye anlatım (K7, 19.12.2026)
Kaynak: yürütülen kod (`src/pvquant/services/calib_service.py`, `models_v2/hybrid_residual.py`, `services/forecast_service.py`, `apps/worker/main.py`).
Sınıflar: **ZORUNLU TEKNİK** (kod reddeder) · **KABUL KOŞULU** (model yazılır/yazılmaz) · **ÖNERİ** (belge; kod zorlamaz) · **OPERASYON POLİTİKASI** · **KULLANILMAYAN AYAR** · **DOĞRULANMADI**.

| Model | Girdi | Gündüz saati | Takvim | Holdout | Kabul eşikleri | Öneri (geçmiş) | Tazelik | Geçmezse | Otomatik devreye alma | Müşteriye açık mı | Kaynak |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Mod A** (fiziksel) | santral künyesi + hava verisi; ölçüm gerekmez | — | — | — | — | — | — | — | kalibrasyon kaydı yoksa tahmin A'dır (`forecast_service`: `cal is None → mode "A"`) | evet | `forecast_service.py:130` |
| **Mod B** (kalibre fizik) | geçerli ölçüm (uzlaştırma kalite süzgeci), kalibrasyon penceresi | ≥ **100** temizlenmiş gündüz saati (**ZORUNLU TEKNİK**; `n_valid_hours` = ölçüm > 1 kW) | — | ≥ **72 sa** ve ≥ **10 takvim günü**, zaman sırasıyla son %20 (**KABUL KOŞULU**) | holdout WMAPE ≤ **35**, uydurma sonrası \|toplam sapma\| ≤ **30**, η_BoS kelepçe (0,70–0,99) içinde, challenger ≤ önceki aktif + **3 pt** (**KABUL KOŞULU**) | ≥ 60 gün ölçüm (**ÖNERİ**, kod zorlamaz) | son ölçüm ≤ 30 gün (**ÖNERİ**); otomatik iş ölçüm **> 60 gün** eskiyse koşmaz (`KALIBRASYON_TAZELIK_GUN`, **OPERASYON POLİTİKASI**) | kayıt yazılmaz, **mevcut model (şampiyon) korunur**, sebep `kapi_kaydi`/jobs_log | aylık iş (`aylik_kalibrasyon`, ayın 1'i + ertesi gün tek yeniden deneme) kapıyı geçerse kayıt **aktif** olur ve sonraki yayın koşusu B'yi kullanır | evet | `calib_service.py:59-65, 83-121, 478-494, 898-905`; `worker/main.py:983` |
| **Mod C** (hibrit artık) | aktif Mod B şampiyon kalibrasyonu + ölçüm | ≥ **500** temiz gündüz saati eğitim (**ZORUNLU TEKNİK**), dilimler ≥100 eğitim / ≥24 doğrulama / ≥24 holdout | — | kronolojik üç dilim | C kapısı + champion/challenger (aday ≤ şampiyon + 3 pt) | — | — | artefakt yazılmaz ya da `reddedildi`; şampiyon korunur | **HAYIR** — artefakt her zaman `active=false` (aday); servis için `mod_c_musteri=acik` ∧ sha16 onay listesi ∧ santral onayı (`mod_c_aktivasyon_service.onay_yaz`) ∧ bağ doğrulaması gerekir | **hayır** (`PVQUANT_MOD_C_MUSTERI=kapali`) | `hybrid_residual.py:673-686`; `calib_service.py:743-801`; `forecast_service.py:134-150` |
| **Mod C gölge** | aday/şampiyon artefakt | — | ≥ 30 gün gölge protokolü (**OPERASYON POLİTİKASI**) | — | `GOLGE_ESIKLER` yalnız bilgi (WMAPE ≤ 25, PICP80 75–85, sapma ≤ 5) | — | — | — | hayır (kanıt raporu, kabul kararı değil) | hayır | `golge_service.py:167, 344` |
| `config.min_valid_hours_calibration = 1500` | — | — | — | — | — | — | — | — | — | — | **KULLANILMAYAN AYAR**: yalnız `models_v2/selector.py` okur; `selector` hiçbir modülce içe aktarılmıyor (src/apps/scripts/tests); canlı yolda değil. Kaldırma ayrı paket. |

Eşikler birbirine EKLENMEZ: 100 saat Mod B'nin giriş koşulu, 500 saat Mod C'nin eğitim koşulu; 72 sa / 10 gün Mod B holdout dilimine aittir. Gözlem sayısı tek başına
kalibrasyon yazdırmaz (holdout metriği, sapma ve tavanlar da gerekir). Eski «3 ay / 12 ay» ve «Mod B ≥500 saat» ifadeleri hiçbir kod yoluna karşılık gelmez (K4 #120 ve bu düzeltme).

**Müşteriye anlatım (onboarding metni):**
- *Hemen ne alırsınız:* santral bilgileriniz ve profesyonel hava verisiyle saatlik üretim tahmini (fiziksel model, Mod A); her gece yayımlanır, gün içinde güncellenir. Ölçüm yüklemeniz gerekmez.
- *Hangi veriyi sağlarsınız:* geçerli saatlik üretim ölçümü (SCADA dosyası, bulut bağlantısı ya da sayaç/EPİAŞ serisi). Öneri: en az 60 günlük geçmiş; son ölçüm 30 günden eski olmasın.
- *Kalibrasyon ne zaman uygun olur:* ölçümünüzde en az 100 temizlenmiş gündüz saati biriktiğinde ve bunun zaman sırasıyla son %20'si en az 72 saat / 10 günlük bir doğrulama dilimi oluşturduğunda model santralinize uyarlanır (Mod B).
- *Neden reddedilebilir:* doğrulama dilimindeki hata (WMAPE) %35'i aşarsa, uydurma sonrası toplam sapma %30'u aşarsa, parametre kelepçeye dayanırsa ya da yeni model öncekinden 3 puandan fazla kötüyse kayıt yazılmaz.
- *Hangi tahmin aktif kalır:* reddedilen kalibrasyon hiçbir şeyi bozmaz; o ana kadar aktif olan model (ilk kez ise fiziksel model) kullanılmaya devam eder, sebep kayda geçer.
- *Başarı nasıl ölçülür:* Doğruluk sayfası her gece günün tahminini gerçekleşen üretimle karşılaştırır; referans modeller aynı saatlerde yan yana yazılır. Sabit bir doğruluk artışı vaat edilmez.
- *Mevcut müşteriler nasıl yenilenir:* her ayın 1'inde kalibrasyon otomatik denenir (ölçüm 60 günden eskiyse denenmez); kapı geçilirse yeni kalibrasyon aktif olur, geçilmezse mevcut korunur.
- *Hibrit model (Mod C):* ≥500 temiz gündüz saatiyle eğitilir, gölgede ≥30 gün izlenir; müşteriye açılması ayrı onay ister ve kendiliğinden olmaz.

## Ek — Hava verisi kaynak seçimi (08.12.2026, Adaptif Meteoroloji M2)
Santralim › «Hava verisi kaynakları» kartı: son kalibrasyonda kullanılan ışınım / sıcaklık / rüzgar kaynağı (istenen → kullanılan, kapsama, deneme sırası, kaynak ve lisans). «Kaynak seçimi ve kalibrasyonu çalıştır» (editör/yönetici): her bileşen için **otomatik** (bugünkü sıra) ya da kayıttaki bir kaynak; kimliği tanımlı olmayan kaynak (ör. CDS anahtarı yoksa ERA5/ERA5-Land) listede görünür ama seçilemez. Çalıştırma iki adımlıdır (özet + «Onayla ve çalıştır»). Kural: elle seçilen kaynak dönemi kapsamıyorsa yerine başka kaynak konmaz, kalibrasyon yapılmaz ve sebep gösterilir; kabul şartları, formül ve eşikler değişmez. Komut satırı eşdeğeri: `scripts/kalibrasyon_kos.py --plant <id> --yaz --meteo-plan ghi=cams,temp=era5,wind=nasa_power`. Kaynaklar arasında doğruluk üstünlüğü iddiası yoktur; karşılaştırma ayrı deney (M3) gerektirir.

## Ek — Kaynakları karşılaştır (09.12.2026, Adaptif Meteoroloji M3; yalnız rapor)
Santralim › «Hava verisi kaynakları» › «Kaynakları karşılaştır»: Plan 1 her zaman otomatik seçim, en çok 3 elle plan eklenir; iki adımlı onay; arka planda sırayla uydurulur (ilerleme ve iptal); sonuç kompakt tablodur: kullanılan kaynaklar, kapsama, kabul durumu (Mod B kabul şartları aynen), WMAPE/MAE/RMSE/MBE ve n. Yöntem: aynı ölçüm dönemi; zaman sırasıyla eğitim %60 → kaynak-seçim doğrulaması %20 → dokunulmamış son dilim %20; metrikler tüm planların tahmin ürettiği ortak saatlerde. **Kayıt yazılmaz, mevcut ayar değişmez, kaynak terfisi yoktur**; sayısal fark tek başına üstünlük göstermez. Komut satırı: `scripts/kalibrasyon_kos.py --plant <id> --deney "otomatik;temp=era5;temp=nasa_power"` (yerel doğrulama için `--scada-dosya` + `--plant-json`).

## Ek — Kanıt tabanı ve bölgesel öneri (09.12.2026, Adaptif Meteoroloji M4)
Karşılaştırma bittikten sonra «Sonucu kanıt tabanına ekle…» (editör/yönetici): iki adımlı onay; isteğe bağlı **anonim paylaşım** kutusu (bölgesel öneri için; kiracı ve santral kimliği paylaşılmaz). Kayıt yalnız eklenir (değiştirilemez), aynı rapor ikinci kez yazılmaz; her satır deney kimliği, yazılım sürümü ve onay vereni taşır. «Bölgesel öneri» satırı santralın yaklaşık coğrafi bölgesi (7 bölge; koordinat kutuları) için yalnız anonim paylaşıma açık kanıtlardan hesaplanır. Muhafazakâr eşikler: en az 3 farklı santral (santral başına en yeni deney sayılır), kaynak-seçim doğrulama diliminde en az 72 ortak saat, kapsama ≥ 0,9, otomatik seçime göre medyan ≥ 1,0 puan daha düşük WMAPE ve deneylerin ≥ %75'inde aynı yönde fark, karşılaştırılabilir doğrulama penceresi (uzunluk farkı ≤ 120 gün). Sağlanmazsa yüzeyde yalnız **«Kanıt yetersiz — varsayılan kaynak zinciri»** görünür; sıralama yapılmaz. Öneri bir gözlemdir, otomatik varsayılan ve aktif model değişmez. Göç `v2682_meteo_deneyleri` (RLS, yalnız ekleme) üretime ayrı yetkiyle uygulanır.

## Ek — Kalıcı kaynak tercihi (16.12.2026, Adaptif Meteoroloji M6)
Santralim › «Kaynak seçimi ve kalibrasyonu çalıştır»: seçim «Tercih olarak kaydet» ile santrala yazılır (editör/yönetici, açık onay, denetim izi); aylık otomatik kalibrasyon kayıtlı tercihi kullanır; «Kayıtlı tercihi sil (otomatik)» otomatik zincire döndürür. Şeffaflık satırı: Önerilen (literatür) · Kayıtlı tercih · Son kalibrasyonda kullanılan. Ayrıntı: docs/ADAPTIF-METEO-M6-KALICI-TERCIH.md.
