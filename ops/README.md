# PVQuant Operasyon Ajanı — F1–F4 (sunucu tarafı D5, sağlık, gölge/CI/kimlik, günlük rapor, olay açıklaması, ön-onaylı dağıtım yürütücüsü)

Mimari: `~/Desktop/PVQuant-Faz3-Toplayici-DSG/14_OPERASYON_AJANI_MIMARISI.md`. F1 ve F2'nin kontrolleri **deterministiktir**. Yapay zekâ (F2 günlük özet, F3 olay açıklaması) yalnız `pvqops` kullanıcısında `ai/rapor_yaz.py` ile çalışır: sanitize bulgu özetini okur, METİN yazar; docker/DB/ssh/GitHub yetkisi yoktur; çıktısı hiçbir yerde yürütülmez.

| Parça | Yer (sunucu) | Not |
|---|---|---|
| Betikler | `/opt/pvquant-ops/kontrol/` (`ortak.sh`, `d5.sh`, `saglik.sh`, `degerlendir.py`, `d5.sql`, `saglik.sql`) | git ağacından ayrı; `kur.sh` kopyalar |
| Çalışma verisi | `/var/lib/pvquant-ops/{bulgu,rapor,durum,kilit}` | bulgu/rapor `root:pvqops 750` (F2'de pvqops okur) |
| Yapılandırma | `/etc/pvquant-ops/ops.env` (`ops.env.ornek`) | eşikler/beklentiler; sır yok |
| Zamanlayıcı | `pvq-d5` 05:23 · `pvq-saglik` 15 dk · `pvq-golge` 05:40 · `pvq-ci` 08:40 · `pvq-kimlik` Pzt 08:45 · `pvq-rapor` 09:00 (Europe/Istanbul) | systemd; `Persistent=false` yalnız sağlık |
| Yapay zekâ | `/opt/pvquant-ops/ai/rapor_yaz.py` (pvqops) · `/var/lib/pvquant-ops/ai/{defter.json,girdi-*,cikti-*}` (pvqops 700) · anahtar `/etc/pvquant-ops/anthropic.key` 640 root:pvqops | bütçe: AI_GUNLUK_CAGRI 12, AI_AYLIK_USD 40, max_tokens 1500/1200, zaman aşımı 120 s, 2 yineleme; defter aşımında yalnız AI kapanır, deterministik rapor gider |
| Kimlik kaydı | `/etc/pvquant-ops/kimlik.json` (`kimlik.json.ornek`) | operatör yazar: ad, bitiş, uyarı günü; değer yok |
| DB | `pvq_ops` rolü (`sql/pvq_ops_rol.sql`): yalnız SELECT, 6 tablo + `konformal_ayar` 4 sütun (16.12, D5 `konformal_qhat` BİLGİ), BYPASSRLS yok, `default_transaction_read_only`; RC3 dağıtımında `kur.sh --rol` yeniden koşar (idempotent) ve `kontrol/d5.sql` + `degerlendir.py` kopyalanır | `--rol` ile, DB sahibi onayı |
| E-posta | api konteynerindeki `posta_service` + `PVQ_ALARM_TO` (mevcut SMTP) | sır konteyner dışına çıkmaz |

Kurulum (root, korunan saat 04:00–08:30 TSİ dışında, ayrı yetkiyle): dizini sunucuya kopyala → `bash ops/kur.sh --kuru --rol` → `bash ops/kur.sh --rol --prova` → anahtarı `read -rs` ile `/etc/pvquant-ops/anthropic.key` (640 root:pvqops) olarak gir (kur.sh çıktısı komutu verir; değer hiçbir yere yazılmaz) → `systemctl start pvq-rapor.service` ile tek prova.
Yerel D5 görevi iki ardışık PASS/PASS eşleşmesine kadar KALIR.

Geri dönüş: `bash ops/kaldir.sh --kuru` → `bash ops/kaldir.sh [--rol] [--kullanici] [--veri]` (timer'lar/kod/ayar kalkar; çalışma verisi varsayılan korunur; canlı servisler/şema dokunulmaz).

Testler: `pytest tests/test_ops_f1.py tests/test_ops_f2f3.py` (sahte docker/curl/git/openssl ile uçtan uca; değerlendirme çekirdeği; tekilleme; kurucu kuru koşu).

## F4 — ön-onaylı dağıtım yürütücüsü (`kontrol/dagit.sh`, `pvq-dagit.timer` 15 dk) — VARSAYILAN KURU

- **Onay:** insan yazımı tek kullanımlık JSON (`onay.ornek.json`) → `/etc/pvquant-ops/onay/<ad>.onay.json` (root 600). Alanlar: `onay_id` (benzersiz), `pr`, `sha` (40 hex), `dal`, `imajlar`, `goc:false` (göçlü dağıtım kapsam DIŞI), `beklenen_canli_sha`, `pencere_bas/bit` (saat dilimli, ≤ 6 sa), `geri_donus_izni`, `yetki_metni`. Birden çok onay dosyası = belirsiz = DUR.
- **Kapılar** (`dagitim_kapilari.py`, deterministik): biçim/kapsam, tek kullanım + SHA yeniden oynatma yok, pencere, korunan saat 03:00–08:30 TSİ, sunucu HEAD = beklenen canlı, dal, künye, HTTPS, koşan iş yok, worker nabzı, son sağlık PASS, alembic değişikliği yok, disk, CI test+web yeşil, yayın dalı = SHA, koşan Dağıtım yok, dispatch jetonu (gerçek kipte). Sonra: yedek boyut + sha256 + `pg_restore -l` ≥ 90 TABLE DATA, `:canli-<önceki>` etiketleri. Dağıtım sonrası D4 kapıları; DUR → `geri_donus_izni` ile `geri_don.sh` tek deneme (imajla; şema/.env dokunulmaz).
- **Yürütme:** mevcut `dagitim.yml` dispatch (REST, `github-dispatch.token` root 600, actions:write); sunucu tarafı `pvquant-dagit` HEAD=SHA kapısı korunur. Koşu ≤ 30 dk beklenir (sınırlı). Her onay gerçek kipte TEK kez tüketilir (`onay/kullanildi/`); süresi geçen `onay/suresi-gecti/`. Sicil: `durum/dagitim.sicil.jsonl`; son başarı `durum/dagitim.son.json` (D5 bununla HEAD'i karşılaştırır).
- **Kuru kip (DAGITIM_KURU=1):** yalnız kapılar + «DEVAM edilecekti / DUR» raporu (onay başına sonuç değişiminde bir mektup); onay tüketilmez. Gözlem dönemi: gerçek kipe geçiş ayrı yetki.
- **Yapay zekâ izolasyonu:** `dagit.sh` `ai_kopru`/`olay_acikla` işlevlerini kaldırır, `ai/` dizinini okumaz; onay dizini ve dispatch jetonu root 600/700 (pvqops erişemez). Model çıktısı hiçbir kapıya girdi değildir.
