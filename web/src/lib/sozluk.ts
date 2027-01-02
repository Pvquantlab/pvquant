/** 26.10 — ORTAK SÖZLÜK: platform (/yonetim) ve müşteri paneli aynı teknik kavramı aynı sözcükle söyler.
 *  Kaynak dil müşteri panelinin «piyasa dili» (v2.462); platform paneli buna uyar. API alan adları (bayat, taze, tamam, kosu…)
 *  SÖZLEŞMEDİR, değişmez — burada yalnız kullanıcıya görünen karşılıkları durur. İş adlarının tek kaynağı sunucudaki
 *  isler_service.ISIM_TR'dir (iki panel de API'den «ad» alır); burada tekrar edilmez. */
export const SOZLUK = {
  /** jobs_log.status == 'ok' → tamam; aksi → başarısız (iki panelde de «düştü» yok) */
  isDurumu: { tamam: "tamam", basarisiz: "başarısız", atlandi: "atlandı (veri yazılmadı)" },   // G1 (Ü-1): atlanan iş hata değil
  /** veri/iş tazeliği: uçtan gelen bayat/taze hükmünün sözcüğü (hesap arayüzde yapılmaz) */
  tazelik: { guncel: "güncel", eski: "eski" },
  /** son ölçüm (scada_hourly max ts) ve son tahmin koşusu (forecast_runs max run_at) — iki panelde aynı etiket */
  sonVeri: "son veri", sonTahmin: "son tahmin", sonKontrol: "son kontrol",
  /** veri kaynakları ve sistem bileşenleri */
  kaynak: { hava: "Hava verisi", piyasa: "Piyasa fiyatları (PTF/SMF)", piyasaKisa: "Piyasa fiyatları", yedek: "Yedek",
            zamanlayici: "Zamanlayıcı", geceIsleri: "Gece işlemleri", isKayitlari: "İş kayıtları" },
  /** santral envanteri sorun kodları (sistem_service.santraller) */
  sorun: { sanal_test: "sanal test santralı", veri_tarihsel_arsiv: "tarihsel arşiv verisi", veri_sentetik: "sentetik veri", veri_yok: "ölçüm verisi yok",   // Faz 0 (21.11): bilgi bayrakları
           scada_yok: "veri yok", scada_bayat: "veri eski", kosu_yok: "tahmin yok", kosu_bayat: "tahmin eski", kiraci_askida: "müşteri askıda",
           segment_yok: "segment seçilmedi" } as Record<string, string>,   // v2.515: segment yoksa KÜPST/DSG hesaplanamaz
  /** v2.515: platform tablolarında kısa segment adı (müşteri paneli SEGMENTLER'in uzun etiketini kullanır) */
  segmentKisa: { lisansli_serbest: "Lisanslı serbest", lisansli_yekdem: "Lisanslı YEKDEM", yeka: "YEKA", lisanssiz_iletim: "Lisanssız iletim",
                 lisanssiz_dagitim: "Lisanssız dağıtım", oz_tuketim_saatlik: "Öz tüketim" } as Record<string, string>,
  /** hesap ve kullanıcı durumları */
  hesapDurumu: { active: "etkin", suspended: "askıda" } as Record<string, string>,
  /** P0 (26.12.2026): platform tablolarında kısa santral türü / veri türü (durum_sozlugu.SANTRAL_TURLERI / VERI_TURLERI'nin kısa biçimi) */
  santralTuru: { operasyonel: "operasyonel", sanal_test: "sanal test", kamu_referans: "kamu referans" } as Record<string, string>,
  veriTuru: { canli: "canlı ölçüm", tarihsel_arsiv: "tarihsel arşiv", sentetik: "sentetik", yok: "ölçüm yok" } as Record<string, string>,
  /** P0 (26.12.2026): abonelik durumu rozet sınıfı (yetki_service.DURUMLAR; etiket uçtan gelir) */
  abonelikRozet: { pilot: "rozet-notr", aktif: "rozet-ok", sona_eriyor: "rozet-uyari", yenileme_bekliyor: "rozet-uyari", askida: "rozet-uyari",
                   sona_erdi: "rozet-kritik", feshedildi: "rozet-kritik" } as Record<string, string>,
  kullaniciDurumu: { aktif: "etkin", pasif: "pasif" },
  /** 27.10 — denetim izi eylem kodları (denetim_izi.eylem; kaynak denetim_service.EYLEMLER_* + kaydet çağrıları + sunucu CLI betikleri).
   *  Kod API/DB sözleşmesidir, değişmez; burada yalnız görünen Türkçe karşılığı. Sözlükte olmayan kod olduğu gibi gösterilir. */
  eylem: {
    // platform (PVQuant personeli)
    giris: "Giriş", giris_basarisiz: "Başarısız giriş",
    kiraci_olustur: "Müşteri hesabı açıldı", kiraci_guncelle: "Müşteri güncellendi", kiraci_goruntule: "Müşteri görüntülendi",
    kiraci_temsil: "Müşteri gözüyle görüntüleme", kullanici_guncelle: "Kullanıcı güncellendi",
    parola_sifirlama_gonder: "Parola bağlantısı gönderildi", parola_sifirla_cli: "Parola sıfırlandı (sunucu)", eposta_degistir_cli: "E-posta değiştirildi (sunucu)",
    iki_adim_sifirla_cli: "İki adımlı doğrulama sıfırlandı (sunucu)", kilit_ac_cli: "Giriş kilidi açıldı (sunucu)", cli_hata: "Sunucu komutu başarısız",
    iki_adim_ac: "İki adımlı doğrulama açıldı", iki_adim_sifirla: "İki adımlı doğrulama sıfırlandı",
    basvuru_okundu: "Başvuru okundu", operator_ekle: "Operatör eklendi", operator_guncelle: "Operatör güncellendi", plan_guncelle: "Plan güncellendi",
    abonelik_guncelle: "Abonelik güncellendi", plan_modul_guncelle: "Plan modülleri güncellendi",   // v2.609 (Faz 6 F6-C)
    abonelik_talep: "Teklif / yükseltme talebi gönderildi",   // v2.609 (Faz 6 F6-D): müşteri talebi (kaynak yukseltme ya da sanayi_ges)
    yekdem_fiyat: "YEKDEM aylık fiyatı girildi", kur_doldur: "Döviz kuru arşivi dolduruldu",
    // müşteri (kuruluş ekibi)
    takim_ekle: "Ekip üyesi eklendi", takim_guncelle: "Ekip üyesi güncellendi", takim_iki_adim_sifirla: "Ekip üyesi 2FA sıfırlandı",
    anahtar_uret: "API anahtarı üretildi", anahtar_iptal: "API anahtarı iptal edildi", webhook_ekle: "Webhook eklendi", webhook_sil: "Webhook silindi",
    santral_arsivle: "Santral arşivlendi", santral_geri_al: "Santral arşivden alındı", scada_sil: "SCADA verisi silindi",
    parola_degistir: "Parola değiştirildi", kurulus_ayar: "Kuruluş ayarı değiştirildi",
    // v2.516 (#7) — uzlaştırma katmanı
    kgup_indir: "KGÜP dosyası indirildi", eak_indir: "EAK dosyası indirildi", kgup_bildirilen_yukle: "Bildirilen KGÜP yüklendi",
    kgup_sablon_ogren: "KGÜP şablonu öğrenildi", kgup_sablon_sifirla: "KGÜP şablonu sıfırlandı",
    /* Faz 0 (20–21.11): santral_sinifi, abonelik_kota_asimi eklendi — QA A-2: satır içi // yorumu satırın kalanını yutmuştu, blok yorum kullanılır */
    santral_segment: "Segment / UEVÇB ayarlandı", santral_sinifi: "Santral / veri türü ayarlandı", abonelik_kota_asimi: "Abonelik kotası aşımı (günlük iz)",
    /* A3 (21.11): platform kurtarma kodları (iki_adim_kurtarma_yenile müşteri sözlüğünde zaten var) */
    iki_adim_yeniden_kur: "Doğrulayıcı yeniden kuruldu (kurtarma)", eak_ayar: "EAK ayarı değiştirildi", sensor_ayar: "Sensör envanteri değiştirildi", veri_yolu_ayar: "Veri kaynağı beyanı değiştirildi", veri_yolu_nokta_tablosu: "IEC 104 nokta tablosu yüklendi", uretim_dosyasi_itme: "Üretim dosyası itildi (dış API)", bulut_kimlik_kaydet: "Bulut kimliği şifreli kaydedildi", bulut_kimlik_ayar: "Bulut çekiş ayarı değiştirildi", bulut_kimlik_sil: "Bulut kimliği silindi", bulut_oauth_baslat: "Bulut sahip onayı başlatıldı", bulut_oauth_donus: "Bulut sahip onayı dönüşü işlendi", bulut_birim_kiyas: "Bulut birim kıyası yapıldı", pilot_kapi: "Pilot kapısı beyanı değiştirildi", pilot_referans: "Pilot referans kıyası yapıldı", edge_toplayici_olustur: "Saha toplayıcısı anahtarı üretildi", edge_toplayici_iptal: "Saha toplayıcısı anahtarı iptal edildi", veri_yolu_sinama: "Veri kaynağı bağlantısı sınandı",
    santral_tarihler: "Santral tarihleri ayarlandı",   // v2.518 (P3a)
    olay_ekle: "Olay kaydı açıldı", olay_guncelle: "Olay kaydı güncellendi",   // v2.521 (P1a)
    // v2.602 (Faz 4 F4-H) — izsiz uçlar iz bırakır; v2.603 platform temizliği
    santral_ekle: "Santral eklendi", tarife_ayar: "Satış tarifesi değiştirildi", meteo_tercih: "Hava verisi kaynak tercihi kaydedildi", alarm_kural_ayar: "Alarm kuralları değiştirildi", alarm_deneme: "Deneme alarmı e-postası gönderildi", fizik_terim_ayar: "Fizik terimleri değiştirildi",
    epias_uretim_ayar: "EPİAŞ santral kimliği değiştirildi", paylasim_ekle: "Veri paylaşımı açıldı", paylasim_iptal: "Veri paylaşımı iptal edildi",
    elle_kosu: "Tahmin elle istendi", scada_yukle: "SCADA dosyası yüklendi", iki_adim_kapat: "İki adımlı doğrulama kapatıldı", iki_adim_kurtarma_yenile: "Kurtarma kodları yenilendi",
    webhook_dene: "Webhook denemesi gönderildi", denetim_temizlik: "Denetim izi saklama temizliği",   // uretim_dosyasi_itme ve sayac_ayar zaten yukarıda/aşağıda
    mutabakat_yukle: "Uzlaştırma bildirimi yüklendi", dsg_belge_indir: "DSG üye dağılımı belgesi indirildi",   // v2.522 (P2b)
    sayac_yukle: "Sayaç dosyası yüklendi", sayac_ayar: "Sayaç ve SCADA ayarı değişti",   // v2.523 (P4a)
    mutabakat_saatlik_yukle: "EPYS saatlik detayı yüklendi", mutabakat_saatlik_indir: "Saatlik kıyas indirildi",   // v2.527 (P2b-2)
    rapor_donem_indir: "Dönem raporu indirildi", rapor_gonderim_ayar: "Rapor gönderim ayarı değişti", rapor_gonderim: "Dönem raporu e-postayla gönderildi",   // v2.525
    // 16.11 — müşteri denetim izi de bu sözlüğü kullanır (önce ham kod gösteriyordu); canlı izde ve kaydet çağrılarında görülen eksik kodlar
    abonelik_uyari: "Plan sınırı uyarısı", basvuru: "Başvuru alındı", doviz_kuru: "Döviz kuru", santral_guncelle: "Santral güncellendi",
    santral_kunye: "Santral bilgileri güncellendi", paylasim: "Veri paylaşımı",
    /* Sıra 06 (01.01.2027) — kişisel veri işlemleri ve başvuru saklama (arka uç izleri; ekranları ayrı iş) */
    kullanici_anonimlestir: "Kullanıcı anonimleştirildi", kvkk_disa_aktar: "Kişisel veri dışa aktarıldı", kvkk_onay: "Aydınlatma metni onaylandı",
    basvuru_sil: "Başvuru silindi", basvuru_temizlik: "Başvuru saklama temizliği",
  } as Record<string, string>,
} as const;

export const isDurumu = (tamam: boolean, durum?: string) => (durum === "atlandi" ? SOZLUK.isDurumu.atlandi : tamam ? SOZLUK.isDurumu.tamam : SOZLUK.isDurumu.basarisiz);   // G1 (Ü-1)
export const tazelik = (bayat: boolean) => (bayat ? SOZLUK.tazelik.eski : SOZLUK.tazelik.guncel);
export const sorunAdi = (kod: string) => SOZLUK.sorun[kod] ?? kod;
export const segmentKisa = (kod: string) => SOZLUK.segmentKisa[kod] ?? kod;
export const hesapDurumu = (durum: string) => SOZLUK.hesapDurumu[durum] ?? durum;
export const santralTuruKisa = (kod: string) => SOZLUK.santralTuru[kod] ?? kod;   // P0 26.12
export const veriTuruKisa = (kod: string) => SOZLUK.veriTuru[kod] ?? kod;
export const abonelikRozet = (durum: string) => SOZLUK.abonelikRozet[durum] ?? "rozet-notr";
export const eylemAdi = (kod: string) => SOZLUK.eylem[kod] ?? kod;
