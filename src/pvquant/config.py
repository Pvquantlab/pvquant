"""Uygulama yapılandırması.

Tüm yapılandırma çevre değişkenlerinden (.env) okunur. Bu sayede kod
test/staging/production ortamlarında değişmeden çalışır.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """PVQuant ana yapılandırma sınıfı.

    Çevre değişkenleri `PVQUANT_` ön ekiyle başlar.
    Örn: `PVQUANT_API_PORT=8000`.
    """

    model_config = SettingsConfigDict(
        env_prefix="PVQUANT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ----- Uygulama -----
    env: Literal["development", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # ----- API -----
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    # ----- Meteoroloji kaynağı (v2.268, Dalga 0) -----
    # 'acik' (varsayılan): ECMWF Open Data IFS + DWD ICON-EU (CC BY 4.0) — koşu arşivi meteo_arsiv tablosunda.
    # 'open_meteo': eski ücretsiz katman — ticari kullanımda uyumluluk borcu; yalnız geliştirme/geriye dönük kıyas.
    meteo_kaynak: Literal["acik", "open_meteo"] = "acik"
    nwp_dizin: str = "var/nwp"              # GRIB önbelleği (worker ./var bağlı hacmi); arşiv DB'de
    nwp_kosu_tut: int = 2                   # kaynak başına diskte tutulan koşu sayısı
    cams_email: str | None = None           # v2.269: CAMS Radiation (SoDa) kayıtlı e-posta — kalibrasyon geçmişi için
    # 08.12.2026 (tarihsel kalibrasyon): CAMS ışınımına sıcaklık/rüzgar tamamlama yedeği — kendi NWP arşivi (kesim sonrası) ve PVGIS (≤2023)
    # kapsamıyorsa: 'otomatik' = ERA5 (Copernicus CDS; cds_key tanımlıysa) → NASA POWER (hesap istemez; MERRA-2 0,5°); 'era5' | 'nasa_power' tek
    # kaynak; 'kapali' = eski davranış (NaN kalır). Her ikisi ücretsiz ve ticari kullanıma açık (atif.py); Open-Meteo ücretsiz katmanı KULLANILMAZ.
    tarihsel_sicaklik_yedegi: Literal["otomatik", "era5", "era5_land", "nasa_power", "kapali"] = "otomatik"   # 08.12 M0: era5_land yalnız elle (otomatikte yok)
    cds_url: str = "https://cds.climate.copernicus.eu/api"   # Copernicus CDS API (ücretsiz hesap)
    cds_key: str | None = None                               # CDS API anahtarı (sır; yanıta/günlüğe yazılmaz) — yoksa ERA5 yolu atlanır
    # v2.273 (Dalga 2, ★): P10–P90 bandının kaynağı — 'otomatik': taze GEFS üyeleri (≥ensemble_min_uye) varsa üye başına
    # fizik koşusundan ampirik kantil, yoksa model bandı; 'model': eski yol; 'ensemble': üye yoksa bant yok (None).
    bant_kaynagi: Literal["otomatik", "model", "ensemble"] = "otomatik"
    ensemble_min_uye: int = 20
    # G5-P3 (26.11.2026): GEFS üye arşivi (meteo_uye) saklama süresi (gün); 45 = eski sabit. Bant yeniden kurma yalnız bu süre içinde
    # mümkündür (run_id → aynı değer); >45 gün kararı kodsuz uygulanır (canlı 26.11: 44 g ≈ 346 MB, 5 nokta).
    meteo_uye_saklama_gun: int = 45
    # v2.274 (Dalga 2, ★): trend/sapma düzeltme katmanı — 'otomatik' (taze SCADA + anlamlı sapma varsa) | 'kapali'
    sapma_katmani: Literal["otomatik", "kapali"] = "otomatik"
    # Faz 1 Mod C aktivasyon bekçisi (27.11.2026; fail-closed): aylık kalibrasyon C artefaktı üretip ml_models'a yazsa bile MÜŞTERİ tahmini
    # yalnız (1) `mod_c_musteri="acik"` VE (2) artefaktın SHA-256 ilk 16 hex'i `mod_c_onayli_artefakt` listesinde (virgülle) ise C kullanır;
    # aksi hâlde Mod B (künyede geri_dusus). Varsayılan kapalı; ayar okunamazsa kapalı. Onaysız dosya için pickle HİÇ yüklenmez.
    mod_c_musteri: Literal["kapali", "acik"] = "kapali"
    mod_c_onayli_artefakt: str = ""         # örn. "a1b2c3d4e5f60718,..." — açık onayla eklenen artefakt sha16'ları
    # Faz 1 gölge motoru (28.11.2026; fail-closed, varsayılan KAPALI): sabah yayın koşusundan sonra aynı NWP yayınıyla A/B/C gölge
    # koşuları `etiket='golge'` olarak arşivlenir (müşteri yüzeyleri karne_kurali ile dışlar). Üç kapı birden gerekir:
    # golge_etkin=acik ∧ santral id `golge_santraller` listesinde ∧ (C için) mod_c_golge=acik ∧ artefakt sha16 `mod_c_onayli_artefakt`'ta.
    golge_etkin: Literal["kapali", "acik"] = "kapali"
    golge_santraller: str = ""              # virgülle plants.id listesi (boş = hiçbiri) — kaynak sınırı + açık santral onayı
    golge_modlar: str = "A,B,C"             # istenen gölge modları
    mod_c_golge: Literal["kapali", "acik"] = "kapali"   # gölge C artefaktı yüklenebilir mi (müşteri bayrağından bağımsız; aynı sha listesi)
    golge_ardisik_hata_sinir: int = 3       # devre kesici: santralın son N gölge turu art arda 'error' ise motor o santral için durur (elle inceleme)
    # G5-P1 / F1-14 (25.11.2026): tahmin yayın sürekliliği — son yayın koşusu bundan eskiyse /v1/sureklilik 503 (harici izleyici için)
    sureklilik_esik_saat: int = 30
    # v2.276 (Dalga 5): gün içi güncelleme — ICON-EU taze koşusuyla öğle/ikindi koşuları (GİP revizyonu için); UTC saatleri
    gun_ici_guncelleme: bool = True
    # v2.609 (Faz 6 F6-A): abonelik kapıları — "uyari": iz + rozet, kısıt yok (varsayılan); "zorla": modül kapalı 403, kota aşımı 409 (AÇIK ONAYLA)
    abonelik_zorlama: Literal["uyari", "zorla"] = "uyari"
    gun_ici_saatler: str = "9,15"
    # v2.279 (Tablo 3.2 satır 3, ★): ufukla büyüyen belirsizlik tabanı — geçmiş hatadan σ(h); yalnız genişletir
    ufuk_sigma_katmani: Literal["otomatik", "kapali"] = "otomatik"
    # ----- Open-Meteo (yalnız meteo_kaynak='open_meteo') -----
    meteo_base_url: str = "https://api.open-meteo.com/v1"
    meteo_timeout: int = 30

    # ----- Cache -----
    cache_ttl_seconds: int = 3600

    # ----- Rapor künyesi (v2.195) -----
    # s16 "İletişim" satırı — OPERATÖR (rapor üreticisi) adresidir, kiracıya
    # göre değişmez (kullanıcı kararı). Boşsa rapor dürüst "—" basar (kural 3).
    rapor_iletisim: str = ""

    # ----- Kapi ve bekci esikleri (v2.53 — Sozlesme 9) -----
    gate_wmape_ceiling: float = 25.0        # hibrit mutlak taban (birincil, WMAPE)
    gate_mape_ceiling: float = 35.0         # eski MAPE tavani — yedek yol
    gate_min_improvement_pct: float = 3.0   # goreli kapi esigi
    # 26.11.2026 (MODEL_BC_KIYAS): Mod C kapısının holdout kümesi — "son20" = eğitim penceresinin son %20'si (eski, mevsim yanlı),
    # "mevsim_bloklu" = zaman sıralı 4 mevsim bloğu, havuzlanmış (secim_dogrulama). Eşikler aynı; yalnız holdout kümesi değişir.
    secim_dogrulama: Literal["son20", "mevsim_bloklu"] = "son20"
    guard_capacity_tolerance: float = 0.20  # v2.41 kapasite-celiski bekcisi
    min_valid_hours_calibration: int = 1500 # Mod B icin asgari saglam saat
    skill_naive_ratio_clip: float = 4.0     # v2.55: berrak-gok orani kelepcesi
    # v2.255 (Dalga 3.10, ★): rezidüel modelin gök açıklığı endeksi referansı — 'toa' (atmosfer üstü,
    # eski/varsayılan) ya da 'ineichen' (açık gök modeli: kt bulutluluğu daha temiz ölçer). DİKKAT:
    # eğitim ve servis AYNI ayarla çalışmalı; değiştirmek YENİDEN KALİBRASYON gerektirir (ml_models eski kt ile eğitildi).
    kt_referans: str = "toa"
    # v2.258 (Dalga 4.14): EPİAŞ Şeffaflık kimliği (PVQUANT_EPIAS_KULLANICI / PVQUANT_EPIAS_SIFRE). Yoksa
    # fiyatlar 'senaryo' (EPDK 2025 yıllık ortalamaları) — UI bunu açıkça söyler. Şifre asla loglanmaz.
    epias_kullanici: str | None = None
    epias_sifre: str | None = None
    epias_onbellek_dizin: str = "var/epias"   # v2.604 (F4-J): Şeffaflık gün önbelleği (CSV; yalnız kesinleşmiş günler, ./var bağlı hacmi); "" → kapalı
    # C-3b (v2.152): s08 butunluk kurallarinin makine esikleri — worker ve
    # servis TEK kaynaktan okur. reporting/html/veri.py KARNE_ESIK aynasidir
    # (rapor katmani bagimsizdir; sapma D19/D20 verisinde yakalanir).
    karne_kapsama_esik_pct: int = 60        # gun ici gecerli saat orani tabani
    karne_kucuk_orneklem_gun: int = 14      # pencerede asgari gecerli gun
    karne_gunduz_bas: int = 6               # gun ici tanimi: yerel 06–19
    karne_gunduz_son: int = 19              # (B5 mae penceresiyle ayni, 14 saat)
    worker_hour_skill: int = 0              # v2.56: gece skill (UTC, dakika 30)
    worker_hour_forecast: int = 2           # v2.56: sabah tahmin (UTC)
    worker_hour_alarm: int = 4              # v2.56: alarm taramasi (UTC)
    worker_day_calibration: int = 1         # v2.56: aylik kalibrasyon gunu
    worker_hour_calibration: int = 3        # v2.56: aylik kalibrasyon saati (UTC)
    yedek_saat: int = 1                     # v2.337: gece veritabani yedegi (UTC)
    yedek_sayisi: int = 14                  # v2.337: saklanan yedek adedi (host betigiyle ayni)
    yedek_dizin: str = "/app/yedekler"      # v2.337: worker'a bagli ana makine klasoru
    denetim_saklama_ay: int = 24            # 26.10 denetim D6: 0 = silme YOK; >0 → giris/giris_basarisiz/kiraci_goruntule N aydan eskisi aylık silinir. Sıra 06 (01.01.2027): varsayılan 0 → 24 (süresiz saklama kalktı)
    basvuru_saklama_ay: int = 12            # Sıra 06 (01.01.2027): vitrin başvuruları N aydan eskiyse aylık silinir; 0 = silme YOK
    kgup_saklama_ay: int = 24               # 29.10 F-06: KGÜP sürüm arşivi saklama (ay); 0 = silme YOK; 1–14 → 15'e çekilir (itiraz 12 ay + fatura itirazı + pay, m.133(5))
    forecast_horizon_days: int = 15         # v2.156 (kullanıcı kararı 18 Ağu):
                                            # open-meteo RADYASYON ufku ~15 gündür;
                                            # 16. gün NaN dönüyor ve eski fillna(0)
                                            # onu 'üretim 0' yalanına çeviriyordu.
                                            # Vaat gerçeğe çekildi (eski: v2.69
                                            # KUTU-2 16g/384s); Kitap KUTU-2
                                            # kaydı 15g/360s (18 Ağu 2026).
    meteo_retry_attempts: int = 3           # B-19: gecici hatada deneme sayisi
    meteo_retry_base_seconds: float = 2.0   # B-19: bekleme tabani (2,6,18 sn)
    quantile_coverage_target_pct: float = 80.0  # v2.57: P10-P90 gunduz kapsama hedefi
    guard_stale_data_years: float = 3.0     # v2.59: tum damgalar bundan eskiyse uyar
    guard_future_days: float = 2.0          # v2.59: damgalar gelecekteyse uyar

    @property
    def cors_origins_list(self) -> list[str]:
        """CORS origins virgülle ayrılmış stringi listeye çevirir."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Yapılandırmayı tek seferlik yükler ve önbelleğe alır.

    FastAPI bağımlılık enjeksiyonunda kullanılır:
        ```python
        @app.get("/")
        def root(settings: Settings = Depends(get_settings)):
            ...
        ```
    """
    return Settings()
