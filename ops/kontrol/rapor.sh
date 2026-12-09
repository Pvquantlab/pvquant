#!/usr/bin/env bash
# PVQuant OPS — günlük Türkçe operasyon raporu (09:00 TSİ, pvq-rapor.timer). Deterministik bölüm her zaman gider;
# yapay zekâ özeti (pvqops, bütçeli) yalnız ek metindir; üretilemezse rapor yine gönderilir.
. "$(dirname "$0")/ortak.sh"
trap 'hata_yakala rapor $LINENO $?' ERR
kilit rapor
GUN="$OPS_KOK/bulgu/$BUGUN_TSI"; mkdir -p "$GUN"
"$OPS_KOD/kontrol/kimlik.sh" >/dev/null 2>&1 || true   # günlük: kimlik/API kullanım bulgusu rapora girsin (idempotent, salt-okunur)
python3 "$OPS_KOD/kontrol/degerlendir.py" gunluk --bulgu-dizin "$OPS_KOK/bulgu" --gun "$BUGUN_TSI" --durum "$OPS_KOK/durum" --bulgu "$GUN/ozet.json" --rapor "$OPS_KOK/rapor/$BUGUN_TSI-gunluk.md" > "$GUN/gunluk.karar.json"
HUKUM="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["hukum"])' "$GUN/gunluk.karar.json")"
AI="yok"; if ai_kopru rapor "$GUN/ozet.json" "$GUN/ozet-ai.md"; then AI="var"; fi
{ printf '\n'; cat "$GUN/ozet-ai.md"; } >> "$OPS_KOK/rapor/$BUGUN_TSI-gunluk.md"
posta_gonder "[PVQuant OPS] Günlük rapor $BUGUN_TSI: $HUKUM (AI özeti $AI)" < "$OPS_KOK/rapor/$BUGUN_TSI-gunluk.md" || true
echo "rapor $BUGUN_TSI $HUKUM ai=$AI"
