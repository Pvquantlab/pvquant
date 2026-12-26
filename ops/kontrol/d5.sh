#!/usr/bin/env bash
# PVQuant OPS — D5: gece koşusu sonrası salt-okunur doğrulama (05:23 TSİ, systemd pvq-d5.timer). Yapay zekâ YOK.
# Mevcut yerel D5 görevinin (SKILL.md) kontrolleri; d4_kontrol.sh'ın SQL mantığı d5.sql'e taşındı (tek kaynak).
. "$(dirname "$0")/ortak.sh"
trap 'hata_yakala d5 $LINENO $?' ERR
kilit d5
GUN="$OPS_KOK/bulgu/$BUGUN_TSI"; mkdir -p "$GUN"; OLCUM="$GUN/d5.olcum"; : > "$OLCUM"
SHA="$(git -C "$PVQ_DIZIN" rev-parse --short HEAD)"; olc sha "$SHA"
olc dal "$(git -C "$PVQ_DIZIN" branch --show-current)"
olc son_dagitim_sha "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("sha","")[:7])' "$OPS_KOK/durum/dagitim.son.json" 2>/dev/null || true)"   # F4 kaydı varsa HEAD ile karşılaştırılır
olc baslangic "${D5_BASLANGIC:-$(date -u +%F) 01:50:00+00}"
konteynerler; https_olc
for s in api worker; do   # bayrak DEĞERLERİ (sır değil) + sır UZUNLUKLARI (değer asla)
  env_dump="$(compose exec -T "$s" env 2>/dev/null || true)"
  for k in PVQUANT_MOD_C_MUSTERI PVQUANT_GOLGE_ETKIN PVQUANT_MOD_C_GOLGE PVQUANT_GOLGE_MODLAR PVQUANT_MOD_C_ONAYLI_ARTEFAKT; do
    olc "env_${s}_${k}" "$(printf '%s\n' "$env_dump" | awk -F= -v k="$k" '$1==k{print substr($0, length(k)+2)}')"; done
  for k in PVQUANT_CAMS_EMAIL PVQ_SENTRY_DSN PVQUANT_CDS_KEY; do
    olc "sir_${s}_${k}" "$(printf '%s\n' "$env_dump" | awk -F= -v k="$k" '$1==k{print length(substr($0, length(k)+2))}')"; done
  gunluk_hata "$s" 4h
done
sql_salt_okunur "$OPS_KOD/kontrol/d5.sql" -v sha="$SHA" -v golge_santral="${GOLGE_SANTRAL:-5405d559-cafa-467c-9309-ddedda485319}" -v baslangic="$(awk -F= '$1=="baslangic"{print substr($0,11)}' "$OLCUM")" >> "$OLCUM" || olc sql_hata "psql başarısız"
python3 "$OPS_KOD/kontrol/degerlendir.py" d5 --olcum "$OLCUM" --bulgu "$GUN/d5.json" --rapor "$OPS_KOK/rapor/$BUGUN_TSI-d5.md" --durum "$OPS_KOK/durum" > "$GUN/d5.karar.json" || true   # çıkış kodu hükmü yansıtır; karar JSON okunur
HUKUM="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["hukum"])' "$GUN/d5.karar.json")"
[ "$HUKUM" = "FAIL" ] && olay_acikla d5 "$GUN/d5.karar.json" "$OPS_KOK/rapor/$BUGUN_TSI-d5.md"   # F3
posta_gonder "[PVQuant OPS] D5 $BUGUN_TSI: $HUKUM ($SHA)" < "$OPS_KOK/rapor/$BUGUN_TSI-d5.md" || true
echo "D5 $BUGUN_TSI $HUKUM"; [ "$HUKUM" = "FAIL" ] && exit 1 || exit 0
