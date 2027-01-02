#!/usr/bin/env bash
# PVQuant OPS — kimlik süresi + API kullanım izleme (Pazartesi 08:45, pvq-kimlik.timer; rapor.sh de çağırır). Salt-okunur.
# Kimlik kaydı KIMLIK_DOSYA (operatör yazar: ad, bitis YYYY-MM-DD, uyari_gun). Anahtar dosyaları: yalnız varlık/izin/uzunluk.
. "$(dirname "$0")/ortak.sh"
trap 'hata_yakala kimlik $LINENO $?' ERR
kilit kimlik
GUN="$OPS_KOK/bulgu/$BUGUN_TSI"; mkdir -p "$GUN"; OLCUM="$GUN/kimlik.olcum"; : > "$OLCUM"
olc kimlik_dosya "${KIMLIK_DOSYA:-/etc/pvquant-ops/kimlik.json}"
for d in "${ANTHROPIC_KEY_DOSYA:-/etc/pvquant-ops/anthropic.key}" "${GITHUB_TOKEN_DOSYA:-/etc/pvquant-ops/github.token}"; do
  if [ -f "$d" ]; then olc dosya "$(basename "$d")|1|$(stat -c %a "$d" 2>/dev/null || stat -f %Lp "$d")|$(tr -d '\n' < "$d" | wc -c | tr -d ' ')"; else olc dosya "$(basename "$d")|0||0"; fi
done
olc defter "$OPS_KOK/ai/defter.json"
bitis="$(timeout 20 openssl s_client -servername "${SITE#https://}" -connect "${SITE#https://}:443" </dev/null 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2 || true)"
if [ -n "$bitis" ]; then olc sert_gun "$(( ( $(date -u -d "$bitis" +%s 2>/dev/null || date -u -j -f '%b %d %T %Y %Z' "$bitis" +%s) - $(date -u +%s) ) / 86400 ))"; else olc sert_gun ""; fi
python3 "$OPS_KOD/kontrol/degerlendir.py" kimlik --olcum "$OLCUM" --bulgu "$GUN/kimlik.json" --rapor "$OPS_KOK/rapor/$BUGUN_TSI-kimlik.md" --durum "$OPS_KOK/durum" > "$GUN/kimlik.karar.json" || true
HUKUM="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["hukum"])' "$GUN/kimlik.karar.json")"
echo "kimlik $BUGUN_TSI $HUKUM"; [ "$HUKUM" = "FAIL" ] && exit 1 || exit 0
