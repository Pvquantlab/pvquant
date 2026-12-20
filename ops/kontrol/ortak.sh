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
  if [ "${OPS_EPOSTA_TESLIM:-0}" = 1 ]; then posta_gonder_teslim duz "$1"; return $?; fi   # D13.1-10 (varsayılan KAPALI): teslim sonucu ayrıntılı
  local konu="$1" govde; govde="$(cat | sanitize)"
  if printf '%s' "$govde" | compose exec -T -e KONU="$konu" api python -c 'import os,sys
from pvquant.services import posta_service
kime=(os.environ.get("PVQ_ALARM_TO") or "").strip()
ok=bool(kime) and posta_service.gonder(kime, os.environ["KONU"], sys.stdin.read())
print("posta", "ok" if ok else "gonderilemedi"); sys.exit(0 if ok else 3)'; then return 0; fi
  echo "$(date -u +%FT%TZ) posta gönderilemedi: $konu" >> "$OPS_KOK/durum/posta_hata.log"; return 3
}
posta_gonder_html() {  # posta_gonder_html <konu> <govde.txt> <govde.html> — D13-B: düz metin + HTML tek mektup (aynı kapı: posta_service.gonder, aynı alıcı)
  # Çıkış: 0 = sunucu kabul etti · 4 = HİÇBİR gönderim denenmedi (yük okunamadı) → çağıran eski biçimle TEK gönderim yapabilir ·
  # öteki kodlar = gönderim denendi ya da denenmiş olabilir → İKİNCİ GÖNDERİM YOK (teslim hatası çoğaltılmaz); durum/posta_hata.log'a düşer.
  if [ "${OPS_EPOSTA_TESLIM:-0}" = 1 ]; then posta_gonder_teslim html "$1" "$2" "$3"; return $?; fi   # D13.1-10 (varsayılan KAPALI)
  local konu="$1" metin="$2" html="$3" kod=0
  python3 -c 'import json,sys
print(json.dumps({"metin": open(sys.argv[1], encoding="utf-8").read(), "html": open(sys.argv[2], encoding="utf-8").read()}))' <(sanitize < "$metin") "$html" \
    | compose exec -T -e KONU="$konu" api python -c 'import json,os,sys
try:
    d=json.load(sys.stdin); metin,html=d["metin"],d["html"]
    assert isinstance(metin,str) and metin.strip() and isinstance(html,str) and html.strip()
except Exception as e:
    print("posta yuk okunamadi:", type(e).__name__); sys.exit(4)
from pvquant.services import posta_service
kime=(os.environ.get("PVQ_ALARM_TO") or "").strip()
ok=bool(kime) and posta_service.gonder(kime, os.environ["KONU"], metin, html=html)
print("posta", "ok" if ok else "gonderilemedi"); sys.exit(0 if ok else 3)' || kod=$?
  [ "$kod" = 0 ] && return 0
  echo "$(date -u +%FT%TZ) posta gönderilemedi (kod $kod): $konu" >> "$OPS_KOK/durum/posta_hata.log"; return "$kod"
}
# ---- D13.1-10 (D13-13): teslim durumu — YALNIZ OPS_EPOSTA_TESLIM=1 iken; kapalıyken yukarıdaki iki işlev eskisiyle bayt bayt aynıdır ----
# Çıkış kodu: 0 = sunucu bütün alıcılar için kabul etti · 5 = KISMİ (bazı alıcılar reddedildi; kabul edenlere yeniden gönderilmez) ·
# 3 = kesin ret (hiçbir alıcıya gitmedi) · 6 = BELİRSİZ (gövde aktarıldı, yanıt alınamadı; körlemesine yeniden gönderilmez) ·
# 4 = yük okunamadı, gönderim HİÇ denenmedi (yalnız bu kodda çağıran eski biçimle tek gönderim yapabilir).
# Bu işlev yalnız KAYDEDER: hiçbir sonuçta kendiliğinden yeniden gönderim yapmaz. Kayıt kişisel veri taşımaz (adres yok; yalnız sayı ve sınıf):
#   durum/posta_teslim.jsonl (her deneme bir satır) · durum/posta_hata.log (kabul dışı her sonuç; günlük raporun notuna girer) · OPS_SON_TESLIM.
OPS_SON_TESLIM=""
_teslim_py() { cat <<'PY'
import json, os, sys
try:
    d = json.load(sys.stdin); metin, html = d["metin"], d.get("html")
    assert isinstance(metin, str) and (html is None or (isinstance(html, str) and html.strip() and metin.strip()))
except Exception as e:
    print("posta yuk okunamadi:", type(e).__name__); sys.exit(4)
from pvquant.services import posta_service
kime = (os.environ.get("PVQ_ALARM_TO") or "").strip()
konu = os.environ["KONU"]
f = getattr(posta_service, "gonder_teslim", None) or getattr(posta_service, "gonder_ayrintili", None)
if not kime:
    r = {"durum": "red", "asama": "yapilandirma", "neden": "alici_yok", "sinif": "yapilandirma", "alici": 0, "reddedilen": 0}
elif f is None:   # api imajı eski (ayrıntılı kapı yok): eski bool kapı; kısmi ret bu durumda GÖRÜNMEZ ve kayıt bunu «ayrintisiz» diye söyler
    ok = posta_service.gonder(kime, konu, metin, html=html) if html else posta_service.gonder(kime, konu, metin)
    r = {"durum": "kabul" if ok else "red", "asama": "ayrintisiz"}
else:
    r = f(kime, konu, metin, html)
alan = {k: r.get(k) for k in ("durum", "asama", "neden", "sinif", "alici", "reddedilen", "reddedilen_gecici", "reddedilen_kalici") if r.get(k) not in (None, "")}
print("posta_teslim " + json.dumps(alan))
sys.exit({"kabul": 0, "kismi": 5, "belirsiz": 6}.get(r.get("durum"), 3))
PY
}
posta_gonder_teslim() {  # posta_gonder_teslim <duz|html> <konu> [govde.txt govde.html] ; duz biçimde gövde stdin
  local bicim="$1" konu="$2" kod=0 cikti="" ozet="" zaman konu_t
  if [ "$bicim" = html ]; then
    cikti="$(python3 -c 'import json,sys
print(json.dumps({"metin": open(sys.argv[1], encoding="utf-8").read(), "html": open(sys.argv[2], encoding="utf-8").read()}))' <(sanitize < "$3") "$4" \
      | compose exec -T -e KONU="$konu" api python -c "$(_teslim_py)")" || kod=$?
  else
    cikti="$(sanitize | python3 -c 'import json,sys
print(json.dumps({"metin": sys.stdin.read()}))' | compose exec -T -e KONU="$konu" api python -c "$(_teslim_py)")" || kod=$?
  fi
  printf '%s\n' "$cikti" | sanitize
  zaman="$(date -u +%FT%TZ)"; konu_t="$(printf '%s' "$konu" | sanitize)"
  ozet="$(printf '%s\n' "$cikti" | python3 -c 'import json,sys
zaman, konu, bicim, kod, dosya = sys.argv[1:6]
d = {}
for s in sys.stdin.read().splitlines():
    if s.startswith("posta_teslim "):
        try: d = json.loads(s.split(" ", 1)[1])
        except ValueError: d = {}
k = {"zaman": zaman, "konu": konu[:160], "bicim": bicim, "cikis": int(kod)}
for a in ("durum", "asama", "neden", "sinif", "alici", "reddedilen", "reddedilen_gecici", "reddedilen_kalici"):
    if isinstance(d.get(a), (str, int)) and not isinstance(d.get(a), bool): k[a] = d[a]
if k.get("durum") not in ("kabul", "kismi", "red", "belirsiz"):
    k["durum"] = {4: "denenmedi"}.get(int(kod), "bilinmiyor")
open(dosya, "a", encoding="utf-8").write(json.dumps(k, ensure_ascii=False) + "\n")
r, n, kal, gec = k.get("reddedilen", 0), k.get("alici", 0), k.get("reddedilen_kalici", 0), k.get("reddedilen_gecici", 0)
print({"kabul": "kabul" + (" (ayrıntısız: eski posta kapısı)" if k.get("asama") == "ayrintisiz" else ""),
       "kismi": f"kismi ({r}/{n} alıcı reddedildi)", "belirsiz": "belirsiz", "red": "red (%s)" % (k.get("sinif") or "sinif yok"),
       "denenmedi": "denenmedi"}.get(k["durum"], "bilinmiyor"))
print({"kismi": f"posta KISMİ teslim ({r}/{n} alıcı reddedildi; {kal} kalıcı, {gec} geçici; kabul eden alıcılara yeniden gönderilmedi)",
       "belirsiz": "posta teslimi BELİRSİZ (gövde aktarıldı, sunucu yanıtı alınamadı; yeniden gönderilmedi)",
       "red": "posta gönderilemedi (kod %s; ret sınıfı: %s)" % (kod, k.get("sinif") or "yok"),
       "denenmedi": "posta yükü okunamadı (kod %s); gönderim DENENMEDİ" % kod,
       "bilinmiyor": "posta teslim durumu okunamadı (kod %s); yeniden gönderilmedi" % kod}.get(k["durum"], ""))' \
    "$zaman" "$konu_t" "$bicim" "$kod" "$OPS_KOK/durum/posta_teslim.jsonl" 2>/dev/null)" || ozet=""
  OPS_SON_TESLIM="$(printf '%s\n' "$ozet" | sed -n 1p)"; [ -n "$OPS_SON_TESLIM" ] || OPS_SON_TESLIM="bilinmiyor"
  local satir; satir="$(printf '%s\n' "$ozet" | sed -n 2p)"
  [ -n "$satir" ] && echo "$zaman $satir: $konu_t" >> "$OPS_KOK/durum/posta_hata.log"
  [ -z "$ozet" ] && [ "$kod" != 0 ] && echo "$zaman posta teslim durumu kaydedilemedi (kod $kod): $konu_t" >> "$OPS_KOK/durum/posta_hata.log"
  return "$kod"
}
# ---- D13.3-13 (R8-A/B): sağlık ve dağıtım DUR / KURU PROVA posta İŞARETLERİ teslim sonucuna bağlanır ----
# YALNIZ OPS_EPOSTA_ISARET_TESLIM=1 VE OPS_EPOSTA_TESLIM=1 iken (ikisi de varsayılan KAPALI). Bağımlılık: teslim sonucu yalnız D13.1-10 kapısından
# (posta_gonder_teslim → OPS_SON_TESLIM) okunabilir; OPS_EPOSTA_TESLIM kapalıyken bu koruma DEVRE DIŞIDIR ve betikler eski davranıştadır.
# Eski api imajı (ayrıntılı kapı yok): sonuç «kabul (ayrıntısız…)» ya da sınıfsız «red» gelir → kabulde işaret yazılır, rette ek deneme YAPILMAZ.
isaret_teslim_etkin() { [ "${OPS_EPOSTA_ISARET_TESLIM:-0}" = 1 ] && [ "${OPS_EPOSTA_TESLIM:-0}" = 1 ]; }
ISARET_SON=""
isaretli_posta() {  # isaretli_posta <işaret adı> <imza> <konu> <gövde dosyası> — 0 = karar verildi (gönderildi ya da atlandı) · 1 = karar verilemedi (çağıran eski yola döner)
  local ad="$1" imza="$2" konu="$3" govde="$4" karar kod=0
  karar="$(python3 "$OPS_KOD/kontrol/degerlendir.py" isaret-karar --durum "$OPS_KOK/durum" --isaret "$ad" --imza "$imza" --konu "$konu" 2>/dev/null)" || return 1
  case "$karar" in
    gonder|ek_deneme)
      OPS_SON_TESLIM=""
      posta_gonder "$konu" < "$govde" || kod=$?
      python3 "$OPS_KOD/kontrol/degerlendir.py" isaret-sonuc --durum "$OPS_KOK/durum" --isaret "$ad" --imza "$imza" --sonuc "${OPS_SON_TESLIM:-bilinmiyor}" --cikis "$kod" >/dev/null 2>&1 \
        || echo "$(date -u +%FT%TZ) posta işareti yazılamadı ($ad; yeniden gönderilmeyecek): $(printf '%s' "$konu" | sanitize)" >> "$OPS_KOK/durum/posta_hata.log"
      ISARET_SON="$karar teslim=${OPS_SON_TESLIM:-bilinmiyor}";;
    atla) ISARET_SON="atla";;
    *) return 1;;
  esac
  return 0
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
