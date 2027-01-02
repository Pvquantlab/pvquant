# Mod C aktivasyon iş akışı (07.12.2026) — mühendislik tamamlama (M1–M5)

Kapsam: kalibrasyon → yönetişimli artefakt → onay → gölge → aktivasyon → izleme → geri dönüş/otomatik B düşüşü. Çekirdek (`calibration.py`, `models_v2`, LightGBM, eşikler, `mod_c_bekcisi.ml_artefakti_sec`) değişmedi; bu belge mevcut servisleri bağlayan İŞLETME araçlarını ve adımları tanımlar. **30 günlük gölge gözlemi ve gerçek veri performansı yazılım tamamlamanın parçası DEĞİLDİR**; ticari doğrulama / üretim aktivasyonu gereği olarak §6'da ayrı kayıtlıdır.

## 1. Bileşenler (canlı a807bb2 + bu dal)
| Adım | Bileşen | Araç / iş | Durum |
|---|---|---|---|
| Kalibrasyon (B ve hibrit C) | `calib_service.kalibre_et(hibrit=True)`; tazelik kapısı `kalibrasyon_bayat_mi` (≤30 g); panel teknolojisi eşlemesi `panel_teknolojisi()` (`monofacial`→`mono`) | worker `aylik_kalibrasyon` (ayın 1'i) + ertesi gün yeniden deneme; **`scripts/kalibrasyon_kos.py --plant … [--yaz] [--bayat-yoksay]`** (M2: tek santral, varsayılan kuru) | var |
| Yönetişimli artefakt | `ml_models` v2676: `artefakt_sha16/sha256`, `surum`, `onay_durumu` (`aday`=onay bekliyor / `sampiyon` / `reddedildi` / `emekli` / `eski`), `holdout_json`, `kiyas_json`, değişmezlik tetikleyicisi; champion/challenger ±3 pt; **07.12 ayrışma: `kalibre_et` artefaktı HER ZAMAN `active=false` yazar, bağ `training_report_json.kalibrasyon_baglami` (servis kalibrasyon id + η_BoS/BG), idempotent (sha256+bağ)** | `kalibre_et` yazar; terfi `onay_yaz(acik)` | var |
| Onay / aktivasyon / kapatma / geri alma | `mod_c_aktivasyon` (yalnız ekleme, RLS); `mod_c_aktivasyon_service.onay_yaz / sampiyonu_geri_al`; **07.12: `onay_yaz(acik)` = TERFİ (aynı işlemde bağ = aktif kalibrasyon ∧ dosya sha256 ∧ durum ∈ {aday, sampiyon, emekli} doğrulanır; uyumsuz → ValueError)** | **`scripts/mod_c_aktivasyon.py liste | durum | ac | kapat | geri-al [--kuru]`** (M3) | var |
| Bekçi (fail-closed) | `mod_c_bekcisi.ml_artefakti_sec`: kayıt yok → sha16 → küresel kesici → ortam listesi → santral onayı → **kalibrasyon bağı (07.12: `hibrit_kalibrasyon_uyumsuz`)** → pickle → kod uyumu; aksi B + `geri_dusus`; `hibrit_basarisiz` → B; aday varken aktif yoksa künye `mod_c_santral_onaysiz` | `durum` çıktısındaki `bekci_on_hukmu` (`on_karar`, M3) | var |
| Gölge | `golge_service.golge_motoru_calistir` (sabah yayın sonrası, aynı NWP, `etiket='golge'`, müşteri yüzeyinde görünmez), devre kesici; `golge_hazirlik_kontrolu`; haftalık rapor (pzt 06:20 UTC); kanıt `scripts/golge_kanit_topla.py` | env: `GOLGE_ETKIN`, `GOLGE_SANTRALLER`, `GOLGE_MODLAR`, `MOD_C_GOLGE`, `MOD_C_ONAYLI_ARTEFAKT` | var |
| İzleme | `mod_c_izleme` (06:45 UTC): artefakt yaşı 90 g, bozulma 5 pt, kapsama, hata işleri, devre kesici, onaysız C → `hizmet_uyari` | **`scripts/uyari_kanali_test.py [--gonder]`** (M4: kanal kanıtı) | var |
| Otomatik B düşüşü | bekçi + `tahmin_uret` (`hibrit_basarisiz`), künye `geri_dusus`; kapatma → ertesi koşuda B | test_mod_c_aktivasyon_bekcisi, test_c6 | var |

## 2. Yerel gerçek-veri test tarifi (üretime dokunmaz)
Ön koşul: Docker, yerel test DB (`docker start pvq-test-db`; şema `alembic upgrade head`), `.venv`, `PYTHONPATH=src`, `PVQ_DB_URL=<yerel sahip URL>`.
1. **Santral + veri:** mevcut API ile santral oluştur ve SCADA CSV/XLSX yükle (`POST /v1/plants`, `POST /v1/plants/{id}/scada`; ya da `ingest_service.yukle_ve_kaydet`). Gerçek veri ≥ 60 gün, temiz gündüz saati ≥ 500 (C kapısı).
2. **Uygunluk (kuru):** `python scripts/kalibrasyon_kos.py --plant <id>` → tazelik, geçerli saat, panel teknolojisi eşlemesi, mevcut kalibrasyon/artefakt.
3. **Kalibrasyon + artefakt:** `python scripts/kalibrasyon_kos.py --plant <id> --yaz` (bayat veri için `--bayat-yoksay`) → `calibrations` (mode C ise kapı sonuçları) + `ml_models` (sha16, holdout, kıyas, `onay_durumu`).
4. **Durum:** `python scripts/mod_c_aktivasyon.py --tenant <t> --plant <id> durum` → bayraklar, aktif artefakt, bekçi ön hükmü (beklenen: `mod_c_kapali`), gölge hazırlık listesi.
5. **Gölge (yerel):** `.env`/ortam: `GOLGE_ETKIN=acik GOLGE_SANTRALLER=<id> GOLGE_MODLAR=A,B,C MOD_C_GOLGE=acik MOD_C_ONAYLI_ARTEFAKT=<sha16>` → worker sabah işi (`apps.worker.main` ilgili iş) → `forecast_runs` etiket `golge`; `scripts/golge_kanit_topla.py --santral … --bas … --bit …` kıyas raporu; haftalık özet `haftalik_golge_raporu`.
6. **Onay + aktivasyon:** `python scripts/mod_c_aktivasyon.py … ac --ml-model <uuid> --onaylayan "…" --gerekce "…" --kuru` (önizleme) → `--kuru` olmadan yaz; ortam `MOD_C_MUSTERI=acik`, `MOD_C_ONAYLI_ARTEFAKT=<sha16>`; `durum` → `bekci_on_hukmu.mode == C`; sabah koşusu → künye `mode=C`, `geri_dusus=None`, `artefakt_sha16` dolu.
7. **Geri dönüş / otomatik B:** `kapat` (ya da `MOD_C_MUSTERI=kapali`) → ertesi koşu B (`mod_c_santral_onaysiz` / `mod_c_kapali`); sha uyuşmazlığı → `hibrit_artefakt_onaysiz`; artefakt bozuk → `hibrit_basarisiz`; `geri-al --ml-model <eski>` → eski şampiyon.
8. **İzleme:** `mod_c_izleme_service.calistir()` → uyarılar; `scripts/uyari_kanali_test.py` (kuru) / `--gonder` (yerel SMTP ile).

## 3. Üretim iş akışı (her adım ayrı yetki; sunucu bayrağı değişikliği = api/worker yeniden başlatma, worker penceresi 04:00–08:30 TSİ dışı)
A. `scripts/uyari_kanali_test.py --gonder` (tek test e-postası) → kanal kanıtı.
B. `scripts/kalibrasyon_kos.py --plant <Karapınar> --yaz` (DB sahibi URL ile api konteynerinde) → yönetişimli C artefaktı (`onay_durumu=beklemede`).
C. Gölge A/B(/C): env bayrakları + `MOD_C_ONAYLI_ARTEFAKT=<sha16>` → `up -d api worker` → `durum` → `golge_hazirlik.hazir=true` → ertesi 02:00 UTC gölge koşuları; haftalık raporlar.
C2. **Konformal katman eşdeğerliği (G2-04, 16.12.2026):** aktivasyondan önce gölge C ile canlı C aynı konformal katmanı kullanmalıdır — `forecast_runs.veri_kalitesi_json.konformal_kaynak.katman` gölge C'de ve D4-C künyesinde aynı (`model` = artefakt K3 ofseti; `gece` yalnız ofsetsiz artefakt). Not: `golge_girdi` canlı girdiyi kopyaladığından gece q̂ gölgede yüklenmez; ofseti 0 olan artefaktta gölge «nominal», canlı «gece» üretir → bu durumda aktivasyon DURUR (G2_04_GOLGE_C_KONFORMAL_BULGU §3).
D. Ticari doğrulama (§6) sağlanınca: `mod_c_aktivasyon.py ac` + `MOD_C_MUSTERI=acik` → `up -d` → D4-C (künye C, `geri_dusus=None`) → 7 g izleme.
E. Geri dönüş: `kapat` ya da `MOD_C_MUSTERI=kapali` → anında B (yeniden başlatma; göç yok).

## 4. Doğrulama (bu dal)
Saf: `tests/test_modc_isletme_araclari.py` (6: on_karar zinciri, `--kuru` yazmaz, `durum` çıktısı, kalibrasyon aracı kuru/yaz/bayat, uyarı aracı maske/kuru) + `test_mod_c_aktivasyon_bekcisi` (7) + `test_c3c4_golge_izleme` (8). DB (yerel pvq-test-db v2681): `test_c6_modc_yasam_dongusu` (tam döngü: kalibrasyon → artefakt → onay → C koşusu → kapatma → B), `test_c2_artefakt_yonetisimi`, `test_golge_motoru_db`, `test_golge_etiket_dislama`.

## 5. Kalan teknik boşluklar (bu dal dışı; karar ister)
- 07.12 canlı dersi: `kalibre_et` Mod B kabul kapısında «atlandi» dönerse hiçbir kayıt yazılmaz ve C artefaktı da üretilmez (artefakt kapıdan sonra yazılır); CLI artık `mod_b_kapisi`/`mod_b_kapi_kaydi` gösterir — bu sürüm canlıya alınmadan kapı sebebi canlıda görünmez.
- Aktivasyon API ucu / panel (işletme betiği CLI'da; güvenlik matrisi değişmeden).
- C5 mevsim-bloklu seçim doğrulaması (`secim_dogrulama`) varsayılan `son20`; retrospektif kanıt yok (hesap işi).
- Golden 33 / Format Lab kalibrasyon kayıtları 01.10'dan (`monofacial` ValidationError; eşleme 24.11'de kodda) — veri bayat olduğundan yeniden kalibre edilmedi; veri gelince kendiliğinden düzelir.
- Kıvanç 2 C kapısı: temiz gündüz saati 403–477 < 500 (veri birikimi).

## 6. Ticari doğrulama ve üretim aktivasyonu gereği (yazılım tamamlamadan AYRI)
Gölge ≥ 30 g (hedef 60) aynı NWP yayınıyla; GOLGE_ESIKLER (WMAPE ≤ 25 %, |sapma| ≤ 5 pt, PICP80 75–85) + C ≤ B (±3 pt) + hedef beceri ≥ %20 + |nMBE| ≤ 5; provenans %100; devre kesici 0; artefakt onaylı ve < 90 g; D4-C + 7 g izleme. Gerçek müşteri santrali yok (K9) — «pilot» dili. Üretim bayrak/aktivasyon değişiklikleri Aralık protokolü istisnası ve ürün sahibi yetkisi ister.

## 7. Mod B / Mod C kalibrasyon akışı ayrışması (07.12.2026, dal `modc-kalibrasyon-ayrisma`)
Canlı ders (Karapınar 19:38): Mod B challenger kapısı düşünce (`%25,3 > %20,7 + 3`) hiçbir şey yazılmıyor, C adayı da üretilmiyordu; üstelik hibrit
ADAY η/BG ile eğitiliyordu (reddedilen fizik). Yeni sıra (`calib_service.kalibre_et`):
1. Fizik uydurması + kronolojik holdout → **Mod B kapısı ÖNCE** (eşikler aynı). Geçti → kalibrasyon TEK işlemde yazılır (mode `B`), hibritten bağımsız
   ve önce. Düştü → kalibrasyon yazılmaz; servis kalibrasyonu = aktif şampiyon. Şampiyon yoksa → **fail-closed**, hibrit eğitilmez.
2. Hibrit, **servis edilen kalibrasyona sabitlenerek** eğitilir (`run_hybrid_training(sabit_fizik=…)` → `HybridResidualModel.calibrate(sabit_fizik)`:
   η_BoS/BG yeniden uydurulmaz, `fit_*=False`; artefakt `kalibrasyon_baglami` taşır). Denklem/LightGBM/eşik değişmez.
3. C kapısı (tavan + asgari iyileşme, ayardan) + champion/challenger (eşdeğer holdout dilimi, aktif şampiyona karşı) → artefakt `active=false`:
   `aday` (geçti) ya da `reddedildi`; bağ `training_report_json.kalibrasyon_baglami` (değişmez), dosya `hyb_<plant>_<kal>_<sha16>.pkl`, idempotent
   (aynı sha256 + aynı bağ → yeni kayıt yok). Servis kalibrasyonu bu koşuda yazılan yeni kayıtsa mode `C` damgası aynı işlemde.
4. Terfi yalnız `onay_yaz(durum='acik')`: bağ = aktif kalibrasyon ∧ dosya sha256 = kayıt ∧ durum terfi edilebilir → eski aktif `emekli`, bu `sampiyon`
   + `active`, onay satırı — tek işlem. Uyumsuz (Mod B şampiyonu değişti) → ValueError = **otomatik ret**.
5. Servis (`girdileri_topla` → bekçi): C adaylığı = kalibrasyon mode C ∨ aktif artefakt ∨ aday var; bekçi zinciri bağı koşu anında yeniden doğrular
   (`hibrit_kalibrasyon_uyumsuz`), gölge C de aynı bağı ister. Küresel kesici/santral onayı/sha/kod uyumu aynen.
6. Mod B kaydı hibrit eğitim/kayıt hatasından etkilenmez (hata görünür: `hibrit_hata`, `artefakt.durum=error`).
Testler: `tests/test_c7_kalibrasyon_ayrisma.py` (saf bekçi/terfi/mesaj, gerçek LightGBM sabit fizik, DB tam döngü), `test_c2` (yeniden yazıldı:
aday → terfi → challenger reddi → otomatik uyumsuzluk), `test_c6`, `test_b6`, gölge DB testleri. Göç yok (`aday` mevcut CHECK listesinde).
