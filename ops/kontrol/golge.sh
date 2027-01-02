#!/usr/bin/env bash
# PVQuant OPS — gölge A/B/C ve 30 g kanıt penceresi takibi (05:40 TSİ, pvq-golge.timer). Salt-okunur; yapay zekâ YOK.
. "$(dirname "$0")/ortak.sh"
trap 'hata_yakala golge $LINENO $?' ERR
kilit golge
GUN="$OPS_KOK/bulgu/$BUGUN_TSI"; mkdir -p "$GUN"; OLCUM="$GUN/golge.olcum"; : > "$OLCUM"
olc baslangic "${D5_BASLANGIC:-$(date -u +%F) 01:50:00+00}"
sql_salt_okunur "$OPS_KOD/kontrol/golge.sql" -v golge_santral="${GOLGE_SANTRAL:-5405d559-cafa-467c-9309-ddedda485319}" -v baslangic="$(awk -F= '$1=="baslangic"{print substr($0,11)}' "$OLCUM")" >> "$OLCUM" || olc sql_hata "psql başarısız"
python3 "$OPS_KOD/kontrol/degerlendir.py" golge --olcum "$OLCUM" --bulgu "$GUN/golge.json" --rapor "$OPS_KOK/rapor/$BUGUN_TSI-golge.md" --durum "$OPS_KOK/durum" > "$GUN/golge.karar.json" || true
HUKUM="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["hukum"])' "$GUN/golge.karar.json")"
echo "golge $BUGUN_TSI $HUKUM"; [ "$HUKUM" = "FAIL" ] && exit 1 || exit 0
