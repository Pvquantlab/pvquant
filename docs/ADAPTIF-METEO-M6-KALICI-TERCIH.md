# M6 — Adaptif Meteoroloji: kalıcı müşteri tercihi ve şeffaflık (16.12.2026)

**Boşluk kontrolü (M0–M5 yeniden yapılmadı):** bölge tespiti (`kanit_service.bolge_bul`, koordinat kutuları, «yaklaşık»), 7 bölge × 3 bileşen
literatür önerisi ve güven sınıfı (`atlas_service`, Atlas v1.0.1), bileşen bağımsız otomatik/elle plan (M2), kaynak kıyası (M3), kanıt tabanı +
bölgesel öneri (M4, ≥3 santral eşiği), literatür katmanı ve fail-closed (M5), istenen→kullanılan künyesi, dönem seçimi (otomatik/işletme/geçmiş)
**mevcuttu**. Eksik olan tek yetenek: seçim **kalıcı değildi** — sayfa yenilenince otomatiğe dönüyor, aylık otomatik kalibrasyon (`aylik_kalibrasyon`)
müşterinin elle seçimini bilmiyordu.

**Eklenen:** `plants.params_json.meteo_tercih` ({plan|null, pencere, guncelleme, guncelleyen}); `calib_service.meteo_tercihi_oku/yaz`,
`tercihli_kalibre_et` (aylık işin tek giriş noktası; tercih yoksa birebir eski davranış); `GET/PUT /v1/plants/{id}/meteo/tercih` (editor/admin,
açık onay, denetim izi; plan null + pencere otomatik = kayıt silinir); Santralim: ekran kayıtlı tercihle açılır, «Tercih olarak kaydet», «Kayıtlı
tercihi sil (otomatik)», şeffaflık satırı **Önerilen · Kayıtlı tercih · Son kalibrasyonda kullanılan**. Çekirdek, eşikler, kaynak sırası, işletme
NWP seçimi değişmez; tercih yalnız kalibrasyon meteosuna ve pencere sınıfına gider.

**Kanıt sınırı (bölgesel öneri):** Atlas v1.0.1 — 21 hücrede güven MEDIUM yalnız Ege t2m/ws10 (ERA5), 8 LOW, 11 INSUFFICIENT → diğer bölgelerde
«otomatik» (üstünlük iddiası yok). Bağımsız anında değerlendirme: DB'deki gerçek ölçümlü santraller (Karapınar, Kıvanç 2, Edikli) hepsi İç Anadolu/
Akdeniz sınırı; öteki beş bölge için ölçümlü santral yok → bölgesel performans ölçümü ancak kanıt tabanına (M4) yeni santral deneyleri girince;
G2-D dondurulmuş seti kullanılmaz.
