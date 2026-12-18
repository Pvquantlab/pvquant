# G2-04 (C2-3) konformal kalibrasyon — mühendislik kapanışı (16.12.2026)

**Karar (ürün sahibi, 16.12):** Mod A/B'de konformal düzeltme **açılmaz**; gece CQR q̂ yalnız **tanı metriği**dir. Mod C'de tek konformal katman kuralı
(C1, 01.12.2026) sürer: artefakt K3 ofseti varsa gece q̂ atlanır. Bilimsel dayanak ve karar matrisi: `PVQuant_Faz1_Degerlendirme_2026-11-22/g2/G2_04_KONFORMAL_TASARIM.md`
(q̂ ≈ 0: Karapınar −0,7…−1,8, Kıvanç +0,3…+0,8 %kWp; üretimde q̂ hiç uygulanmamış: A/B okumaz, C=0).

## Bu paketle değişenler (çekirdek, eşik, aktivasyon, gölge hesabı DEĞİŞMEZ)
- `forecast_service.bant_kunyesi` → `veri_kalitesi_json`'a `konformal_durumu` (`uygulanmadi | artefakt_k3 | gece_qhat`), `konformal_ofset_kw` (yalnız K3), `bant_yontemi`
  (müşteri yüzeyine uygun, yöntem/kaynak adı içermeyen açıklama; konformal yoksa açıkça «ampirik kapsama düzeltmesi yok»). Saf yardımcı `konformal_yontem_metni`.
- `/v1/plants/{id}/runs` → `bant_yontemi`, `konformal_durumu`; Hazırla sayfası koşu geçmişine «Bant yöntemi» sütunu (eski koşularda «—»).
- D5 `konformal_qhat` **BİLGİ** satırı (kapı değil): aktif `konformal_ayar` kova-saat q̂ ortalaması %kWp, santral başına; beklenen |ort| ≤ 2 %kWp.
- `docs/MODC-AKTIVASYON-IS-AKISI.md` §3 C2: gölge C = canlı C konformal katmanı eşdeğerliği aktivasyon ön koşulu.

## Mühendislik kapanışı ≠ bilimsel kabul
Kapanış yalnız «konformal yolu dürüst ve tek katman» içindir. Bilimsel kabul kapıları **açık kalır**: (1) 30 gece |ort q̂| ≤ 2 %kWp serisi (`konformal_ayar_gecmis`),
(2) G2-D ön kayıt (`g2/G2D_ON_KAYIT.md`, 23.12 ölçümü) — B2 sapma A/B ve C3 düzey-koşullu bant kararı; ölçütleri bu paket değiştirmez.
**Yeniden açma koşulu:** herhangi bir santralda 14 ardışık gece |ort q̂| > 3 %kWp **ya da** G2-D NO-GO + canlı PICP80 < 0,72 → σ-tabanlı artık-CQR tasarım turu.
