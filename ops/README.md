# PVQuant Operasyon Ajanı — F1 (sunucu tarafı D5 + sağlık)

Mimari: `~/Desktop/PVQuant-Faz3-Toplayici-DSG/14_OPERASYON_AJANI_MIMARISI.md`. F1 **deterministiktir**: yapay zekâ çağrısı yok.

| Parça | Yer (sunucu) | Not |
|---|---|---|
| Betikler | `/opt/pvquant-ops/kontrol/` (`ortak.sh`, `d5.sh`, `saglik.sh`, `degerlendir.py`, `d5.sql`, `saglik.sql`) | git ağacından ayrı; `kur.sh` kopyalar |
| Çalışma verisi | `/var/lib/pvquant-ops/{bulgu,rapor,durum,kilit}` | bulgu/rapor `root:pvqops 750` (F2'de pvqops okur) |
| Yapılandırma | `/etc/pvquant-ops/ops.env` (`ops.env.ornek`) | eşikler/beklentiler; sır yok |
| Zamanlayıcı | `pvq-d5.timer` 05:23 Europe/Istanbul · `pvq-saglik.timer` her 15 dk | systemd; `Persistent=true` yalnız D5 |
| DB | `pvq_ops` rolü (`sql/pvq_ops_rol.sql`): yalnız SELECT, 6 tablo, BYPASSRLS yok, `default_transaction_read_only` | `--rol` ile, DB sahibi onayı |
| E-posta | api konteynerindeki `posta_service` + `PVQ_ALARM_TO` (mevcut SMTP) | sır konteyner dışına çıkmaz |

Kurulum (root, korunan saat 04:00–08:30 TSİ dışında, ayrı yetkiyle): dizini sunucuya kopyala → `bash ops/kur.sh --kuru` → `bash ops/kur.sh --rol --prova`.
Yerel D5 görevi iki ardışık PASS/PASS eşleşmesine kadar KALIR.

Geri dönüş: `bash ops/kaldir.sh --kuru` → `bash ops/kaldir.sh [--rol] [--kullanici] [--veri]` (timer'lar/kod/ayar kalkar; çalışma verisi varsayılan korunur; canlı servisler/şema dokunulmaz).

Testler: `pytest tests/test_ops_f1.py` (sahte docker/curl/git/openssl ile uçtan uca; değerlendirme çekirdeği; tekilleme; kurucu kuru koşu).
