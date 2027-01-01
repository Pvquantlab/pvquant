# Sıra 06 — KVKK arka ucu: teknik not (01.01.2027)

**Bu belge hukuki görüş değildir.** Yeni uçları, göçü ve bilinen sınırları anlatır. Kapsam yalnız arka uçtur; ekranlar ayrı PR'dır.
Kapsam dışı: PVQuant personeli (`platform_kullanicilar`).

## 1. Göç `v2696_kvkk_sira06` (tek göç; `v2695_p6_portfoy_aday` üstüne)

Mevcut hiçbir tablonun sütunu, kısıtı ya da politikası değişmez.

| Nesne | İçerik |
|---|---|
| Tablo `kvkk_onay` | `id`, `tenant_id`, `user_id`, `metin_turu` (yalnız `aydinlatma`), `metin_surumu`, `metin_sha256` (64 onaltılık hane), `zaman`, `ip`. Kullanıcı × tür × sürüm başına tek satır. RLS + FORCE (kiracı = `app.tenant_id`). **Yalnız ekleme:** `pvq_app` ve `pvq_api` için UPDATE / DELETE / TRUNCATE yok. |
| İşlev `kvkk_kisi_maskele(uuid, text)` | SECURITY DEFINER; EXECUTE yalnız `pvq_api`. `denetim_izi` satırlarını silmeden `aktor_eposta`, `ip` ve `ayrinti` içindeki adresi maskeler; `kvkk_onay.ip` alanını boşaltır. Yalnız zaten anonimleştirilmiş kullanıcı için çalışır (iç kapı). |

`downgrade`: işlev ve tablo düşer (onay kayıtları silinir). Maskelenmiş izler geri gelmez; bu tasarım gereğidir.

## 2. Uçlar

| Uç | Kapı | Ne yapar |
|---|---|---|
| `GET /v1/kvkk/disa-aktar` | Oturum sahibi; `?kullanici_id=` yalnız Yönetici ve yalnız kendi kiracısı (başka kiracı 404) | Kişisel veri paketi (JSON, `Cache-Control: no-store`). İz: `kvkk_disa_aktar`. Görüntüleme (temsil) oturumuna kapalı. |
| `GET /v1/kvkk/onay-durumu` | Oturum sahibi | Güncel sürüm, metnin yayımlanıp yayımlanmadığı, özet, kullanıcının onayı, zorunluluk. `?metin=1` metni de döndürür. |
| `POST /v1/kvkk/onay` | Oturum sahibi (her rol, yalnız kendisi için) | Gövde: `metin_surumu`, `metin_sha256`. Sunucudaki güncel metinle uyuşmazsa ya da metin yayımlanmadıysa 409. İlk kayıt 201, yinelenen 200 (yeni satır açılmaz). İz: `kvkk_onay`. |
| `POST /v1/takim/{uye_id}/anonimlestir` | Yönetici | Üyeyi anonimleştirir. Son etkin yönetici 422; başka kiracının kullanıcısı 404. İz: `kullanici_anonimlestir`. |
| `POST /v1/yonetim/kullanicilar/{uid}/anonimlestir` | Platform, yalnız sahip; gövdede parola + TOTP (`sifre`, `kod`) ile yeniden doğrulama | Aynı kural, platform karşılığı (ilgili kişi başvurusu). |
| `DELETE /v1/yonetim/basvurular/{bid}` | Platform | Vitrin başvurusunu kalıcı siler. İz: `basvuru_sil` (başvuranın adresi yazılmaz). |

### Dışa aktarma paketinin içeriği

`hesap` (kimlik, e-posta, rol, etkinlik, oluşturma, son giriş, iki adım açık mı, kuruluş adı) · `denetim_izleri` (aktörü olduğu satırlar:
zaman, kapsam, eylem, nesne, IP) · `giris_denemeleri` (adresiyle yapılmış başarısız girişler: zaman, eylem) · `alici_listeleri` (adresinin
bulunduğu alarm / rapor listeleri: santral, liste) · `paylasimlar` ve `paylasim_islemleri` (oluşturduğu paylaşımlar ve işlemleri) ·
`onay_kayitlari` (aydınlatma onayları; bulut kimlik onayı verdiği santral / sağlayıcı / zaman).

**Pakete girmez** (`meta.haric` alanında da sayılır): parola özeti, iki adım sırrı, kurtarma kodları, sıfırlama jetonları, API anahtarları,
webhook sırları, bulut kimlik bilgileri, başka kullanıcıların ve personelin verisi, santral üretim verisi. Denetim izinin `ayrinti` alanı da
verilmez: başka kullanıcıların adresini taşıyabilir.

### Anonimleştirme (tek işlem; geri alınamaz; kalıcı silme değildir)

`users.id` ve ona bağlı operasyonel kayıtlar (paylaşımlar, olaylar, onaylar, izler) durur.

1. `users`: e-posta `silindi-<id>@anonim.invalid`, parola rastgele, iki adım alanları boş, `aktif=false`, `oturum_surumu+1`, son giriş boş.
2. Kurtarma kodları, parola sıfırlama jetonları ve grup üyelikleri silinir.
3. Kiracının santrallerinde `params_json.alarm_alicilar` ve `params_json.rapor_gonderim.alicilar` listelerinden adres çıkar (öteki alıcılar
   ve ayarlar aynen kalır).
4. Adres başvuru kayıtlarında (`vitrin_basvurulari.eposta`) geçiyorsa maskelenir.
5. `kvkk_kisi_maskele`: denetim izi ve onay kaydı IP'si (bkz. `docs/DENETIM-IZI.md`).
6. Anonim hesap yeniden etkinleştirilemez, rolü değiştirilemez, ikinci kez anonimleştirilemez (422).

### Aydınlatma onayı ve zorunluluk bayrağı

- Kayıt «bilgilendirildim» kaydıdır; **açık rıza değildir**.
- Metin ve sürüm `src/pvquant/services/kvkk_metin.py` sicilindedir; güncel sürüm kodu `v1.0-2027-01`. **Sicil şu an boştur:** aydınlatma
  metni hukuki bir dış girdidir ve bu PR'da yazılmamıştır. Metin sicile eklenene dek `POST /v1/kvkk/onay` 409 döner ve zorunluluk uygulanmaz.
- `PVQ_KVKK_ONAY_ZORUNLU` (varsayılan kapalı) açık VE metin yayımlanmışsa, güncel sürümü onaylamamış kullanıcı yalnız şu uçları açar: onay
  uçları, kendi veri paketi, parola, iki adım kurulumu, oturum tazeleme, `hakkinda`. Öteki uçlar 403 `{"kod": "kvkk_onay_gerekli"}` döner.
  Bayrak kapalıyken kapı hiçbir sorgu koşturmaz. Dış API anahtarları ve görüntüleme oturumu bu kapıya tabi değildir.
- Metin değişince yeni sürüm kodu eklenir ve `GUNCEL_SURUM` ilerletilir; eski sürümün kayıtları durur, kullanıcılar yeni sürümü onaylar.

## 3. Saklama ve güvenlik düzeltmeleri

| Konu | Değişiklik |
|---|---|
| Denetim izi saklama | `PVQUANT_DENETIM_SAKLAMA_AY` varsayılanı 0 → 24. Kapsam aynı: yalnız platform kapsamındaki giriş izleri. |
| Başvuru saklama | `PVQUANT_BASVURU_SAKLAMA_AY` (varsayılan 12; 0 = silme yok). Aylık `denetim_temizlik` işi koşturur; iz `basvuru_temizlik`. |
| Başarısız giriş | Kayıtlı olmayan adres ize düz yazılmaz; anahtarlı özeti yazılır (`kayitsiz:…`). |
| Paylaşım | `POST /v1/paylasimlar` artık karşı kuruluşun adını döndürmez; `hedef_kurulus` ve paylaşanın listesindeki `karsi_kurulus` sabit «alıcı kuruluş» etiketidir. Eşleşmeyen adres ve kendi kuruluşu tek jenerik 422 döner. Paylaşımı alan taraf, kendisine paylaşan kuruluşun adını görmeye devam eder. |
| `sistem_baglami()` | Kullanabilen dosyalar `tests/test_sistem_baglami_beyaz_liste.py` ile kilitli. |

## 4. Bilinen sınırlar (bu PR'ın dışında; karar bekler)

1. **Aydınlatma metni yok.** Metin yayımlanana dek onay alınamaz; bayrak açılsa da zorunluluk uygulanmaz.
2. **Müşteri kapsamındaki giriş izleri saklama işinin dışında.** `denetim_izi_temizle` yalnız `platform` kapsamını siler (26.10 kararı);
   müşteri `giris` / `giris_basarisiz` satırları 24 ay sonra da durur. Kapsamı genişletmek ayrı göç ve karar ister.
3. **Başka kiracının alıcı listeleri.** Anonimleştirme yalnız kullanıcının kendi kiracısındaki santrallerin alıcı listelerini temizler;
   adres başka bir kuruluşun listesine elle yazılmışsa orada kalır.
4. **Varlık sızıntısı (kalan).** Paylaşım kurma sonucu (başarılı / jenerik ret) adresin başka bir kuruluşta kayıtlı olup olmadığını dolaylı
   gösterir; `POST /v1/takim` «bu e-posta zaten kayıtlı» der. İkisi de yalnız Yönetici rolüne açıktır; firma adı hiçbirinde dönmez.
5. **Yedekler ve sunucu günlükleri.** Anonimleştirme yalnız canlı veritabanını kapsar; veritabanı yedekleri ve ters vekil erişim günlükleri
   bu PR'ın dışındadır (saklama süreleri bu notta doğrulanmadı).
6. **Eski paylaşım notları.** v2696 öncesi `paylasim_denetim.not_` satırları karşı kuruluşun adını taşır (tablo yalnız ekleme); okuma
   işlevi adı düşürür, satır düzeltilmez.
