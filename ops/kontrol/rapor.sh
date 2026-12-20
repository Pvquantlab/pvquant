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
# D13-B: OPS_EPOSTA_SABLON=1 ise Türkçe düz metin + HTML (multipart/alternative). Yetkili kayıt (rapor/*.md, bulgu/*.json) yukarıda aynen yazıldı.
# Şablon ÜRETİLEMEZSE (ya da hiçbir gönderim denenmeden yük bozulursa, kod 4) eski biçimle TEK gönderim; teslim hatasında ikinci gönderim YOK.
YENI_BICIM=0
if [ "${OPS_EPOSTA_SABLON:-0}" = 1 ]; then
  if python3 "$OPS_KOD/kontrol/eposta_sablon.py" --ozet "$GUN/ozet.json" --ai "$GUN/ozet-ai.md" --cikti "$GUN/eposta" > "$GUN/eposta.karar.json" 2>>"$OPS_KOK/durum/eposta_sablon.log"; then
    KOD=0; posta_gonder_html "$(cat "$GUN/eposta/konu.txt")" "$GUN/eposta/govde.txt" "$GUN/eposta/govde.html" || KOD=$?
    [ "$KOD" = 4 ] || YENI_BICIM=1
  else
    echo "$(date -u +%FT%TZ) e-posta şablonu üretilemedi; eski biçim gönderiliyor" >> "$OPS_KOK/durum/eposta_sablon.log"
  fi
fi
if [ "$YENI_BICIM" != 1 ]; then
  posta_gonder "[PVQuant OPS] Günlük rapor $BUGUN_TSI: $HUKUM (AI özeti $AI)" < "$OPS_KOK/rapor/$BUGUN_TSI-gunluk.md" || true
fi
# D13.1-10: iş sağlığı (rapor üretildi) ile TESLİM durumu ayrı görünür; bayrak kapalıyken satır eskisiyle aynıdır.
TESLIM_EK=""; if [ "${OPS_EPOSTA_TESLIM:-0}" = 1 ]; then TESLIM_EK=" teslim=${OPS_SON_TESLIM:-gonderilmedi}"; fi
echo "rapor $BUGUN_TSI $HUKUM ai=$AI$TESLIM_EK"
