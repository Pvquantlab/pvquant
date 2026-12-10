#!/usr/bin/env bash
# PVQuant OPS — sağlık (her 15 dk, systemd pvq-saglik.timer): HTTPS+künye, konteynerler, worker nabzı, disk, sertifika.
# Mektup yalnız ARDISIK ardışık FAIL'de, TEKILLEME_SAAT'te bir; düzelmede tek «düzeldi» mektubu. Yapay zekâ YOK.
. "$(dirname "$0")/ortak.sh"
trap 'hata_yakala saglik $LINENO $?' ERR
kilit saglik
GUN="$OPS_KOK/bulgu/$BUGUN_TSI"; mkdir -p "$GUN"; OLCUM="$GUN/saglik.olcum"; : > "$OLCUM"
SHA="$(git -C "$PVQ_DIZIN" rev-parse --short HEAD)"; olc sha "$SHA"
konteynerler; https_olc
olc disk_yuzde "$(df -P / | awk 'NR==2{gsub("%","",$5); print $5}')"
bitis="$(timeout 20 openssl s_client -servername "${SITE#https://}" -connect "${SITE#https://}:443" </dev/null 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2 || true)"
if [ -n "$bitis" ]; then olc sert_gun "$(( ( $(date -u -d "$bitis" +%s 2>/dev/null || date -u -j -f '%b %d %T %Y %Z' "$bitis" +%s) - $(date -u +%s) ) / 86400 ))"; else olc sert_gun ""; fi
sql_salt_okunur "$OPS_KOD/kontrol/saglik.sql" >> "$OLCUM" || olc sql_hata "psql başarısız"
for s in api worker; do gunluk_hata "$s" 15m; done
python3 "$OPS_KOD/kontrol/degerlendir.py" saglik --olcum "$OLCUM" --bulgu "$GUN/saglik.jsonl" --rapor "$OPS_KOK/rapor/$BUGUN_TSI-saglik-son.md" --durum "$OPS_KOK/durum" > "$OPS_KOK/durum/saglik.karar.json" || true
GONDER="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["gonder"], d["hukum"], d["konu"], sep="\n")' "$OPS_KOK/durum/saglik.karar.json")"
G="$(printf '%s\n' "$GONDER" | sed -n 1p)"; HUKUM="$(printf '%s\n' "$GONDER" | sed -n 2p)"; KONU="$(printf '%s\n' "$GONDER" | sed -n 3p)"
if [ "$G" = "True" ]; then
  [ "$HUKUM" = "FAIL" ] && olay_acikla saglik "$OPS_KOK/durum/saglik.karar.json" "$OPS_KOK/rapor/$BUGUN_TSI-saglik-son.md"   # F3: yalnız FAIL mektubunda
  posta_gonder "$KONU" < "$OPS_KOK/rapor/$BUGUN_TSI-saglik-son.md" || true
fi
echo "saglik $SIMDI_TSI $HUKUM gonder=$G"; [ "$HUKUM" = "FAIL" ] && exit 1 || exit 0
