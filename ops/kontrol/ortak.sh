#!/usr/bin/env bash
# PVQuant Operasyon Ajanı — ortak kitaplık (F1, 09.12.2026). Deterministik; yapay zekâ çağrısı YOK.
# Sözleşme: her dış komut `timeout` ile; tek örnek `flock`; sır değeri hiçbir çıktıya yazılmaz (yalnız uzunluk);
# e-posta mevcut SMTP kapısından (api konteynerindeki posta_service), alıcı konteyner ortamındaki PVQ_ALARM_TO.
set -euo pipefail
OPS_KOD="${OPS_KOD:-/opt/pvquant-ops}"            # betikler (kur.sh kopyalar)
OPS_KOK="${OPS_KOK:-/var/lib/pvquant-ops}"        # bulgu/ rapor/ durum/ kilit/ (çalışma verisi; git ağacı dışında)
OPS_CONF="${OPS_CONF:-/etc/pvquant-ops/ops.env}"  # eşikler ve beklentiler
PVQ_DIZIN="${PVQ_DIZIN:-/opt/pvquant}"            # canlı compose kökü (salt-okunur kullanılır)
SITE="${SITE:-https://pvquant.com}"
[ -f "$OPS_CONF" ] && { set -a; . "$OPS_CONF"; set +a; }
for d in bulgu rapor durum kilit; do mkdir -p "$OPS_KOK/$d"; done
export TZ_RAPOR="Europe/Istanbul"
BUGUN_TSI="$(TZ=$TZ_RAPOR date +%F)"
SIMDI_TSI="$(TZ=$TZ_RAPOR date '+%F %H:%M TSİ')"

kilit() {  # kilit <ad> — ikinci örnek sessizce çıkar (0)
  exec 9>"$OPS_KOK/kilit/$1.lock"
  flock -n 9 || { echo "[$1] zaten çalışıyor, çıkılıyor"; exit 0; }
}
compose() { timeout "${ZAMAN_ASIMI_DOCKER:-60}" docker compose -f "$PVQ_DIZIN/docker-compose.yml" "$@"; }
sanitize() { sed -E 's/sk-ant-[A-Za-z0-9_-]+/<anahtar>/g; s#(https?|postgres(ql)?(\+psycopg)?)://[^[:space:]"]+#<url>#g; s/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<eposta>/g; s/^(PVQ_SENTRY_DSN|PVQUANT_CDS_KEY|PVQUANT_CAMS_EMAIL|PVQ_SMTP_PASS|PVQ_[A-Z_]*KEY)=.*/\1=<redakte>/'; }
olc() { printf '%s=%s\n' "$1" "$2" >> "$OLCUM"; }   # olc <anahtar> <deger>

sql_salt_okunur() {  # sql_salt_okunur <dosya.sql> [psql -v değişkenleri...] — pvq_ops rolü, READ ONLY işlem SQL içinde
  local f="$1"; shift
  compose exec -T db psql -U "${DB_ROL:-pvq_ops}" -d pvquant -X -q -tA -v ON_ERROR_STOP=1 "$@" < "$f"
}
konteynerler() { compose ps --format '{{.Service}} {{.State}} {{.Health}}' | while read -r s st h; do olc konteyner "$s $st ${h:-}"; done; }
https_olc() {
  local kod kunye
  kod="$(timeout 20 curl -s -o /dev/null -w '%{http_code}' "$SITE/v1/healthz" || echo 0)"; olc http_kod "$kod"
  kunye="$(timeout 20 curl -sI "$SITE/v1/healthz" | tr -d '\r' | awk -F': ' 'tolower($1)=="x-pvq-yazilim"{print $2}')"; olc kunye "${kunye:-}"
}
gunluk_hata() {  # gunluk_hata <servis> <since> — yalnız SAYI yazılır (günlük metni dışarı sızmaz)
  local n; n="$(compose logs --since "$2" --no-color "$1" 2>&1 | grep -ciE 'error|traceback|exception' || true)"; olc "hata_$1" "${n:-0}"
}
posta_gonder() {  # posta_gonder <konu> ; gövde stdin — başarısızlık durum/posta_hata.log'a düşer, betik çökmez
  local konu="$1" govde; govde="$(cat | sanitize)"
  if printf '%s' "$govde" | compose exec -T -e KONU="$konu" api python -c 'import os,sys
from pvquant.services import posta_service
kime=(os.environ.get("PVQ_ALARM_TO") or "").strip()
ok=bool(kime) and posta_service.gonder(kime, os.environ["KONU"], sys.stdin.read())
print("posta", "ok" if ok else "gonderilemedi"); sys.exit(0 if ok else 3)'; then return 0; fi
  echo "$(date -u +%FT%TZ) posta gönderilemedi: $konu" >> "$OPS_KOK/durum/posta_hata.log"; return 3
}
hata_yakala() {  # ERR tuzağı: betik hatası bulgu olur ve tek mektupla bildirilir
  local ad="$1" satir="$2" kod="$3"
  printf '{"kontrol":"betik_hata","hukum":"FAIL","deger":"%s satır %s kod %s","zaman":"%s"}\n' "$ad" "$satir" "$kod" "$(date -u +%FT%TZ)" >> "$OPS_KOK/bulgu/$BUGUN_TSI/$ad.hata.jsonl" 2>/dev/null || true
  printf 'Operasyon Ajanı betik hatası: %s satır %s çıkış kodu %s (%s). Ayrıntı: journalctl -u pvq-%s\n' "$ad" "$satir" "$kod" "$SIMDI_TSI" "$ad" | posta_gonder "[PVQuant OPS] $ad betik hatası" || true
}

# ---- F2/F3: yapay zekâ köprüsü (root → pvqops). Model çıktısı yalnız METİN olarak eklenir; hiçbir şey yürütülmez. ----
ai_kopru() {  # ai_kopru <rapor|olay> <ozet.json> <cikti.md> ; 0 = özet yazıldı, 2 = atlandı (kapalı/bütçe/anahtar yok), 3/4 = hata/ret
  local kip="$1" ozet="$2" cikti="$3" rc=0 ai="$OPS_KOK/ai"
  [ "${AI_ETKIN:-1}" = 1 ] || { echo "$(date -u +%FT%TZ) $kip atlandı: AI_ETKIN=0" >> "$OPS_KOK/durum/ai.log"; printf '## Yapay zekâ özeti (%s)\n\n_Kapalı (AI_ETKIN=0); deterministik rapor geçerlidir._\n' "$kip" > "$cikti"; return 2; }
  mkdir -p "$ai"; install -m 640 -o root -g "${OPS_KULLANICI:-pvqops}" "$ozet" "$ai/girdi-$kip.json"
  rm -f "$ai/cikti-$kip.md"
  timeout "${AI_ZAMAN_ASIMI_SN_DIS:-170}" runuser -u "${OPS_KULLANICI:-pvqops}" -- python3 "$OPS_KOD/ai/rapor_yaz.py" --kip "$kip" --ozet "$ai/girdi-$kip.json" --cikti "$ai/cikti-$kip.md" --defter "$ai/defter.json" --conf "$OPS_CONF" > "$ai/son-$kip.json" 2>>"$OPS_KOK/durum/ai.log" || rc=$?
  if [ "$rc" = 0 ] && [ -s "$ai/cikti-$kip.md" ]; then sanitize < "$ai/cikti-$kip.md" > "$cikti"; return 0; fi
  echo "$(date -u +%FT%TZ) $kip rc=$rc $(head -c 200 "$ai/son-$kip.json" 2>/dev/null | sanitize)" >> "$OPS_KOK/durum/ai.log"
  printf '## Yapay zekâ özeti (%s)\n\n_Üretilemedi (kod %s; deterministik rapor geçerlidir). Ayrıntı: durum/ai.log_\n' "$kip" "$rc" > "$cikti"
  return "${rc:-3}"
}
olay_acikla() {  # olay_acikla <saglik|d5> <karar.json> <rapor.md> — F3: FAIL mektubuna sanitize bağlamlı açıklama ekler (yalnız metin)
  local kaynak="$1" karar="$2" rapor="$3" gun="$OPS_KOK/bulgu/$BUGUN_TSI"
  [ "${AI_OLAY_ETKIN:-1}" = 1 ] || return 0
  python3 "$OPS_KOD/kontrol/degerlendir.py" olay --bulgu-dizin "$OPS_KOK/bulgu" --gun "$BUGUN_TSI" --karar "$karar" --kaynak "$kaynak" --bulgu "$gun/olay-$kaynak.json" --durum "$OPS_KOK/durum" >/dev/null || return 0
  ai_kopru olay "$gun/olay-$kaynak.json" "$gun/olay-$kaynak.md" || true
  { printf '\n'; cat "$gun/olay-$kaynak.md"; } >> "$rapor"
}
