#!/usr/bin/env bash
# PVQuant OPS — sağlık (her 15 dk, systemd pvq-saglik.timer): HTTPS+künye, konteynerler, worker nabzı, disk, sertifika.
# Mektup yalnız ARDISIK ardışık FAIL'de, TEKILLEME_SAAT'te bir; düzelmede tek «düzeldi» mektubu. Yapay zekâ YOK.
. "$(dirname "$0")/ortak.sh"
trap 'hata_yakala saglik $LINENO $?' ERR
kilit saglik
GUN="$OPS_KOK/bulgu/$BUGUN_TSI"; mkdir -p "$GUN"; OLCUM="$GUN/saglik.olcum"; : > "$OLCUM"
# F2_03 (24.12.2026): sunucu kimliği TAM okunur; künyeyle karşılaştırma uzunluktan bağımsızdır (saglik_kimlik.py: tam eşitlik ya da ortak uzunlukta
# önek). Kimlik okunamazsa betik durmaz: boş değer «geçersiz kimlik» olarak ayrı bildirilir. Yardımcı çalışmazsa eski ölçüm (7 hane) yazılır.
HEAD_HAM="$(git -C "$PVQ_DIZIN" rev-parse HEAD 2>/dev/null || true)"
konteynerler; https_olc
python3 "$OPS_KOD/kontrol/saglik_kimlik.py" olc --head "$HEAD_HAM" --olcum "$OLCUM" >> "$OLCUM" 2>/dev/null || olc sha "$(printf '%s' "$HEAD_HAM" | cut -c1-7)"
olc disk_yuzde "$(df -P / | awk 'NR==2{gsub("%","",$5); print $5}')"
bitis="$(timeout 20 openssl s_client -servername "${SITE#https://}" -connect "${SITE#https://}:443" </dev/null 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2 || true)"
if [ -n "$bitis" ]; then olc sert_gun "$(( ( $(date -u -d "$bitis" +%s 2>/dev/null || date -u -j -f '%b %d %T %Y %Z' "$bitis" +%s) - $(date -u +%s) ) / 86400 ))"; else olc sert_gun ""; fi
sql_salt_okunur "$OPS_KOD/kontrol/saglik.sql" >> "$OLCUM" || olc sql_hata "psql başarısız"
for s in api worker; do gunluk_hata "$s" 15m; done
ISARET_ARG=""; TESLIM_EK=""; isaret_teslim_etkin && ISARET_ARG="--isaret-teslim"   # D13.3-13 (R8-A; varsayılan KAPALI): «bildirildi» teslim sonucuna bağlanır
python3 "$OPS_KOD/kontrol/degerlendir.py" saglik --olcum "$OLCUM" --bulgu "$GUN/saglik.jsonl" --rapor "$OPS_KOK/rapor/$BUGUN_TSI-saglik-son.md" --durum "$OPS_KOK/durum" ${ISARET_ARG:+"$ISARET_ARG"} > "$OPS_KOK/durum/saglik.karar.json" || true
# F2_03: raporun sonuna kimlik satırı — tam (40 hane) sunucu kimliği ve karşılaştırmanın sonucu; geçersiz kimlik «farklı» bulgusunun içinde kaybolmaz
{ echo; python3 "$OPS_KOD/kontrol/saglik_kimlik.py" not --olcum "$OLCUM"; } >> "$OPS_KOK/rapor/$BUGUN_TSI-saglik-son.md" 2>/dev/null || true
GONDER="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["gonder"], d["hukum"], d["konu"], sep="\n")' "$OPS_KOK/durum/saglik.karar.json")"
G="$(printf '%s\n' "$GONDER" | sed -n 1p)"; HUKUM="$(printf '%s\n' "$GONDER" | sed -n 2p)"; KONU="$(printf '%s\n' "$GONDER" | sed -n 3p)"
if [ "$G" = "True" ]; then
  [ "$HUKUM" = "FAIL" ] && olay_acikla saglik "$OPS_KOK/durum/saglik.karar.json" "$OPS_KOK/rapor/$BUGUN_TSI-saglik-son.md"   # F3: yalnız FAIL mektubunda
  if [ -n "$ISARET_ARG" ]; then   # işin hükmü ve çıkış kodu teslim sonucundan ETKİLENMEZ; yalnız posta işareti sonuca göre yazılır
    PKOD=0; OPS_SON_TESLIM=""; posta_gonder "$KONU" < "$OPS_KOK/rapor/$BUGUN_TSI-saglik-son.md" || PKOD=$?
    python3 "$OPS_KOD/kontrol/degerlendir.py" saglik-teslim --durum "$OPS_KOK/durum" --sonuc "${OPS_SON_TESLIM:-bilinmiyor}" --cikis "$PKOD" > "$OPS_KOK/durum/saglik.teslim.json" 2>/dev/null \
      || echo "$(date -u +%FT%TZ) sağlık posta işareti yazılamadı (yeniden gönderilmeyecek): $(printf '%s' "$KONU" | sanitize)" >> "$OPS_KOK/durum/posta_hata.log"
    TESLIM_EK=" teslim=${OPS_SON_TESLIM:-bilinmiyor}"
  else
    posta_gonder "$KONU" < "$OPS_KOK/rapor/$BUGUN_TSI-saglik-son.md" || true
  fi
fi
echo "saglik $SIMDI_TSI $HUKUM gonder=$G$TESLIM_EK"; [ "$HUKUM" = "FAIL" ] && exit 1 || exit 0
