# Denetim izi (v2.602, Faz 4 F4-H)

## İlke

İz, kapı değildir: yazım kendi kısa işleminde (sistem bağlamı) yapılır, ana işi düşürmez. Sır yazılmaz (parola, jeton, anahtar, kurtarma kodu,
webhook sırrı, dosya içeriği). Üç kapsam: `platform` (personel), `musteri` (kiracı kullanıcısı), `dis_api` (API anahtarıyla yazma; aktör = anahtar
kimliği). Bilinmeyen kapsam `kaydet` tarafından açıkça reddedilir (`False` + günlük) — M1 dersi: CHECK'e takılan iz sessizce kaybolmuştu.

## Şema (göç v2602)

- `kapsam` CHECK: platform | musteri | dis_api (**M1** kapandı: dış API itme izi artık yazılır).
- Downgrade eski CHECK'i NOT VALID ekler (dis_api izleri silinmez).
- `pvq_app` ve `pvq_api` UPDATE/DELETE yapamaz. Saklama temizliği (`denetim_service.temizle`; yalnız `giris`, `giris_basarisiz`, `kiraci_goruntule`,
  `PVQUANT_DENETIM_SAKLAMA_AY` > 0) DB sahibi bağlamında worker'da koşar ve **kendi izini** bırakır (`denetim_temizlik`: silinen, saklama ayı, eylemler).
- `ix_denetim_nesne (nesne_tur, nesne_id, zaman)`: bir santralın değişiklik geçmişi.
- Kiracı okuması için RLS politikası AYRI KARAR; okuma API'de `tenant_id` ile süzülür (`/v1/kurulus/denetim`).

## Ayrıntı standardı (ayar değişiklikleri)

`denetim_service.ayar_degisikligi_kaydet` → `{"degisen": {alan: {"eski", "yeni"}}, "ayar_sha": {"eski", "yeni"}, …ek}`. Damga
`services/ayar_damgasi.ayar_sha16(params_json)`: hesabı etkileyen santral ayarlarının (tarife, EAK/kısıt, KÜPST geçersiz kılma, pozisyon,
segment/UEVÇB/DSG/toplayıcı, LÜY, uzlaştırma girdisi/sayaç türü, EPİAŞ santral kimliği, lisans yıllık üretimi, depolama) kanonik sha'sı.
Fizik terimleri ve alarm kuralları damga dışıdır (tahmin/alarm katmanı); izleri `degisen` taşır.

Standarda geçen uçlar: tarife, EAK/pozisyon (`eak_ayar`), segment (`santral_segment`), EPİAŞ santral kimliği, sayaç ayarı (dış API: kapsam
`dis_api`). Yeni izler: `santral_ekle`, `alarm_kural_ayar` (alıcı adresleri yazılmaz, yalnız sayı), `fizik_terim_ayar`, `paylasim_ekle/iptal`,
`elle_kosu`, `scada_yukle` (dosya adı, damga tipi, parti kimliği, satır sayısı), `iki_adim_ac/kapat/kurtarma_yenile`, `webhook_dene` (HTTP durumu),
platform `parola_degistir`. `webhook_ekle` URL'si maskelenir (`maskele_url`: sorgu dizgisi ve kullanıcı bilgisi düşer).

## Etkilenen hesaplar

FEM sonucu `meta.ayar_sha` taşır (çıktı sürümü 1.1). `GET /v1/kurulus/denetim/{iz_id}/etkilenen` → izin `ayar_sha.yeni` damgasından farklı
damgayla, izden ÖNCE hesaplanmış `finansal_etki_sonuc` satırları (dönem, hesap zamanı, eski damga, hesap durumu). Yeniden hesaplamaz; gece işi
girdi damgası değiştiği için yeni sonucu yazar (F4-G `ayni_girdili_kayit`), ya da `taze=1` ile anında hesap istenir. Damgasız iz (v2.602 öncesi
ya da damga dışı alan) `durum: damgasiz` döner. v2.601 öncesi sonuç kayıtlarının damgası yoktur; listede kalır ve `damgasiz_kayit` sayısıyla ayrılır.

## Yapılmayan

- Portföy sonuçları için etkilenen sorgusu (santral damgası üye bazında; portföy meta `girdi.santraller` zaten üye sha'larını taşır).
- Kiracı RLS politikası; izlerin dışa aktarımı; eski izlerin geriye dönük damgalanması.

**Saklama temizliği (v2.606 düzeltmesi):** uygulama rolleri `denetim_izi`'nde UPDATE/DELETE yapamaz; `denetim_service.temizle` yalnız `SECURITY DEFINER denetim_izi_temizle(eylemler, ay)` işlevini çağırır (platform kapsamı, `TEMIZLENEN_EYLEMLER`, `ay` aydan eski). Bu, pvq_api için tek izinli silme yoludur.

## Sıra 06 (01.01.2027) — KVKK: saklama varsayılanı, maskeleme, kayıtsız adres

- **Saklama varsayılanı 24 ay.** `PVQUANT_DENETIM_SAKLAMA_AY` varsayılanı `0` (süresiz) yerine `24`; `0` yine «silme yok» demektir ve değer
  `docker-compose.yml` üzerinden worker'a geçer. Kapsam DEĞİŞMEDİ: işlev yalnız `platform` kapsamındaki `giris`, `giris_basarisiz`,
  `kiraci_goruntule` satırlarını siler; `musteri` kapsamındaki giriş izleri (e-posta + IP) bu işle silinmez — ayrı karar.
- **Anonimleştirmede maskeleme (göç v2696).** `kvkk_kisi_maskele(kullanıcı, eski e-posta, kiracı)` SECURITY DEFINER işlevi `denetim_izi` için
  ikinci ve son izinli yazma yoludur: satır SİLİNMEZ (zaman, kapsam, eylem, nesne, `aktor_id` durur); kullanıcının aktör olduğu satırlarda ve
  adresiyle yapılmış aktörsüz müşteri giriş denemelerinde `aktor_eposta` ve `ip` boşalır; `ayrinti` alanında adres `<anonim>` olur.
  Kapsam (02.01.2027, denetim bulgusu O1): müşteri ucu işlevi kiracı kimliğiyle çağırır ve üç güncelleme de yalnız o kiracının satırlarında
  kalır; adres başka kiracının izinde geçiyorsa orada da maskelenmesi **yalnız platform ucunda** olur (kiracı NULL; sahip + yeniden
  doğrulama). Kiracısız platform satırları (personel işlemleri) iki yolda da işlevin dışındadır. İşlev yalnız `users` satırı zaten
  `silindi-<id>@anonim.invalid` taşıyan kullanıcı için çalışır; kiracı verildiyse kullanıcının o kiracıda olması da şarttır; yürütme
  yetkisi yalnız `pvq_api`.
- **Kayıtsız adres düz yazılmaz.** Başarısız girişte (müşteri ve platform) adres sistemde kayıtlı değilse `aktor_eposta` alanına adres değil
  `kayitsiz:<16 onaltılık>` yazılır (`denetim_service.eposta_ozeti`: oturum sırrından türetilen anahtarla HMAC-SHA-256). Aynı adresin denemeleri
  izde birbirine bağlanır; adres özetten geri çıkarılamaz. Kayıtlı hesabın başarısız giriş izi değişmedi (adres yazılır: hesap sahibinin izi).
- **Yeni eylemler.** Müşteri: `kullanici_anonimlestir` (yalnız sayılar; e-posta ve IP yok), `kvkk_disa_aktar` (`kendi`: evet / hayır),
  `kvkk_onay` (tür, sürüm, özet; IP yalnız `kvkk_onay` tablosunda). Platform: `kullanici_anonimlestir` (personelin adresi durur, anonimleştirilen
  kişininki yazılmaz), `basvuru_sil`, `basvuru_temizlik` (silinen sayı, saklama ayı).
- **Kişinin kendi izleri.** `denetim_service.kisi_izleri` KVKK dışa aktarımı içindir: aktörü olduğu satırlar `ayrinti` olmadan (başka kişilerin
  adresini taşıyabilir), adresiyle yapılmış giriş denemeleri yalnız zaman ve eylemle.

