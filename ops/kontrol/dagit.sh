#!/usr/bin/env bash
# PVQuant OPS — F4: ön-onaylı dağıtım yürütücüsü (root; pvq-dagit.timer her 15 dk). VARSAYILAN KURU (DAGITIM_KURU=1):
# yalnız kapıları değerlendirir, raporlar, hiçbir eylem yapmaz. Gerçek yürütme = DAGITIM_KURU=0 + insan yazımı tek kullanımlık
# onay dosyası (ONAY_DIZIN/*.onay.json, root 600) + tüm kapılar PASS. Akış: ön kapılar → yedek + geri dönüş etiketleri → yedek
# kapıları → dagitim.yml dispatch (mevcut GitHub Actions; sunucu tarafı pvquant-dagit HEAD=SHA kapısı korunur) → koşu beklenir →
# D4 kapıları → D4 FAIL ve geri_donus_izni=true ise tek geri dönüş → sicil + e-posta. Her onay tek kez tüketilir (yeniden
# oynatma yok). Yapay zekâ bu betiğe GİRDİ DEĞİLDİR: ai/ dizini okunmaz, ai_kopru/olay_acikla devre dışı.
. "$(dirname "$0")/ortak.sh"
unset -f ai_kopru olay_acikla   # F4 izolasyonu: model çıktısı ayrıcalıklı yolu besleyemez
trap 'hata_yakala dagit $LINENO $?' ERR
kilit dagit
ONAY_DIZIN="${ONAY_DIZIN:-/etc/pvquant-ops/onay}"; KURU="${DAGITIM_KURU:-1}"; REPO="${GITHUB_REPO:-Pvquantlab/pvquant}"
SICIL="$OPS_KOK/durum/dagitim.sicil.jsonl"; GUN="$OPS_KOK/bulgu/$BUGUN_TSI"; mkdir -p "$GUN" "$ONAY_DIZIN/kullanildi" "$ONAY_DIZIN/suresi-gecti"
SIMDI_ISO="$(date -u +%FT%TZ)"
shopt -s nullglob; ONAYLAR=("$ONAY_DIZIN"/*.onay.json); shopt -u nullglob
[ ${#ONAYLAR[@]} -gt 0 ] || { echo "dagit: onay yok (kip $( [ "$KURU" = 1 ] && echo KURU || echo GERÇEK))"; exit 0; }
[ ${#ONAYLAR[@]} -eq 1 ] || { echo "dagit: birden çok onay dosyası — belirsiz, DUR" ; printf 'Birden çok onay dosyası (%s). Belirsizlik: hiçbir eylem yapılmadı. Tek dosya bırakın.\n' "${ONAYLAR[*]}" | posta_gonder "[PVQuant OPS] dağıtım DUR: birden çok onay" || true; exit 1; }
ONAY="${ONAYLAR[0]}"; AD="$(basename "$ONAY" .onay.json)"
sicil_yaz() { printf '{"zaman":"%s","onay":"%s","onay_id":%s,"sha":%s,"durum":"%s","kuru":%s,"not":"%s"%s}\n' "$(date -u +%FT%TZ)" "$AD" "${ONAY_ID_JSON:-null}" "${SHA_JSON:-null}" "$1" "$([ "$KURU" = 1 ] && echo true || echo false)" "$(printf '%s' "$2" | sanitize | tr -d '"\n' | head -c 300)" "${3:-}" >> "$SICIL"; }
tuket() { mv -f "$ONAY" "$ONAY_DIZIN/kullanildi/$AD.$(date -u +%Y%m%dT%H%M%SZ).onay.json"; }

# ---- ölçümler (salt-okunur) ----
OLCUM="$GUN/dagit.olcum"; : > "$OLCUM"
olc sunucu_sha "$(git -C "$PVQ_DIZIN" rev-parse HEAD)"; olc sunucu_dal "$(git -C "$PVQ_DIZIN" branch --show-current)"
https_olc; konteynerler
olc disk_bos_gb "$(df -P -BG "$PVQ_DIZIN" 2>/dev/null | awk 'NR==2{gsub("G","",$4); print $4}' || df -Pg "$PVQ_DIZIN" | awk 'NR==2{print $4}')"
olc son_saglik "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("son_hukum","yok"))' "$OPS_KOK/durum/saglik.durum.json" 2>/dev/null || echo yok)"
printf 'START TRANSACTION READ ONLY;\nSELECT %s || count(*) FROM jobs_log WHERE started > now() - interval %s AND finished IS NULL;\nSELECT %s || coalesce(round(extract(epoch FROM now()-max(zaman))/60)::text, %s) FROM sistem_nabiz WHERE bilesen=%s;\nROLLBACK;\n' "'kosan_is='" "'3 hours'" "'nabiz_yas_dk='" "''" "'worker'" > "$GUN/dagit.sql"
sql_salt_okunur "$GUN/dagit.sql" >> "$OLCUM" || olc sql_hata "psql başarısız"
SHA="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("sha",""))' "$ONAY" 2>/dev/null || true)"
ONAY_ID_JSON="$(python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1])).get("onay_id")))' "$ONAY" 2>/dev/null || echo null)"; SHA_JSON="$(python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1])).get("sha")))' "$ONAY" 2>/dev/null || echo null)"
if [ -n "$SHA" ]; then
  timeout 60 git -C "$PVQ_DIZIN" fetch -q origin 2>/dev/null || true   # çalışma ağacına dokunmaz
  goc="$(git -C "$PVQ_DIZIN" diff --name-only HEAD "$SHA" -- alembic/versions 2>/dev/null | wc -l | tr -d ' ')"; git -C "$PVQ_DIZIN" cat-file -e "$SHA^{commit}" 2>/dev/null && olc goc_dosya "$goc" || olc goc_dosya ""
fi
JETON="${DAGITIM_DISPATCH_JETON:-/etc/pvquant-ops/github-dispatch.token}"
[ -f "$JETON" ] && olc dispatch_jeton "$(stat -c %a "$JETON" 2>/dev/null || stat -f %Lp "$JETON")|$(tr -d '\n' < "$JETON" | wc -c | tr -d ' ')"
GH="$GUN/dagit-github"; mkdir -p "$GH"
gh_al() { timeout 30 curl -sS --fail-with-body -H "Accept: application/vnd.github+json" -H "User-Agent: pvquant-ops" "https://api.github.com/repos/$REPO/$1"; }
gh_al "actions/runs?per_page=15" > "$GH/runs.json" || : > "$GH/runs.json"
[ -n "$SHA" ] && { gh_al "commits/$SHA/check-runs" > "$GH/checkruns.json" || : > "$GH/checkruns.json"; }
gh_al "branches/${YAYIN_DALI:-faz2-bagimsiz-yayin}" > "$GH/dal.json" || : > "$GH/dal.json"

# ---- ön kapılar ----
KARAR="$GUN/dagit.on.json"
python3 "$OPS_KOD/kontrol/dagitim_kapilari.py" on --onay "$ONAY" --olcum "$OLCUM" --github-dizin "$GH" --sicil "$SICIL" --conf "$OPS_CONF" --kuru "$KURU" --rapor "$OPS_KOK/rapor/$BUGUN_TSI-dagit-on.md" > "$KARAR" || true
K="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["karar"]); print(",".join(d["dur"])); print(d.get("ozet") or "")' "$KARAR")"
KARAR_ON="$(sed -n 1p <<<"$K")"; DUR="$(sed -n 2p <<<"$K")"; OZET="$(sed -n 3p <<<"$K")"
if grep -q "pencere_icinde" <<<"$DUR" && grep -q "SÜRESİ GEÇTİ" "$OPS_KOK/rapor/$BUGUN_TSI-dagit-on.md"; then
  sicil_yaz "suresi_gecti" "$DUR"; mv -f "$ONAY" "$ONAY_DIZIN/suresi-gecti/$AD.onay.json"
  posta_gonder "[PVQuant OPS] dağıtım onayı süresi geçti: $AD" < "$OPS_KOK/rapor/$BUGUN_TSI-dagit-on.md" || true; echo "dagit: süresi geçti"; exit 0
fi
# tekilleme: aynı onay + aynı sonuç için mektup bir kez
IMZA="$(printf '%s|%s|%s|%s' "$OZET" "$KARAR_ON" "$DUR" "$KURU" | sha256sum | cut -c1-16)"; SON_IMZA="$(cat "$OPS_KOK/durum/dagit.imza" 2>/dev/null || true)"
if [ "$KARAR_ON" = "DUR" ]; then
  sicil_yaz "durdu" "$DUR"
  # D13.3-13 (R8-B; varsayılan KAPALI): işaret teslim sonucuna bağlanır. Karar verilemezse (dönüş 1) AYNEN eski satır çalışır. Dağıtım kararı,
  # sicil, onay ve çıkış kodu posta sonucundan ETKİLENMEZ; hiçbir dağıtım adımı posta için yinelenmez.
  if isaret_teslim_etkin && isaretli_posta dagit "$IMZA" "[PVQuant OPS] dağıtım DUR ($( [ "$KURU" = 1 ] && echo KURU || echo GERÇEK)): $AD — ${DUR:0:80}" "$OPS_KOK/rapor/$BUGUN_TSI-dagit-on.md"; then echo "dagit posta: $ISARET_SON"; else
  [ "$IMZA" != "$SON_IMZA" ] && { echo "$IMZA" > "$OPS_KOK/durum/dagit.imza"; posta_gonder "[PVQuant OPS] dağıtım DUR ($( [ "$KURU" = 1 ] && echo KURU || echo GERÇEK)): $AD — ${DUR:0:80}" < "$OPS_KOK/rapor/$BUGUN_TSI-dagit-on.md" || true; }
  fi
  echo "dagit DUR: $DUR"; exit 1
fi
if [ "$KURU" = 1 ]; then
  sicil_yaz "kuru" "ön kapılar DEVAM; yedek/etiket/dispatch SİMÜLE (hiçbir eylem yok)"
  if isaret_teslim_etkin && { { cat "$OPS_KOK/rapor/$BUGUN_TSI-dagit-on.md"; printf '\n**KURU PROVA:** gerçek kipte sırayla yedek_al.sh + sha256 + pg_restore -l → :canli-%s etiketleri → dagitim.yml dispatch (%s) → D4 yürütülecekti. Hiçbir eylem yapılmadı; onay tüketilmedi.\n' "$(cut -c1-7 <<<"$(awk -F= '$1=="sunucu_sha"{print $2}' "$OLCUM")")" "$SHA" ; } > "$GUN/dagit.kuru.posta.md"; isaretli_posta dagit "$IMZA" "[PVQuant OPS] dağıtım KURU PROVA: DEVAM edilecekti — $AD" "$GUN/dagit.kuru.posta.md"; }; then echo "dagit posta: $ISARET_SON"; else   # D13.3-13 (R8-B)
  [ "$IMZA" != "$SON_IMZA" ] && { echo "$IMZA" > "$OPS_KOK/durum/dagit.imza"; { cat "$OPS_KOK/rapor/$BUGUN_TSI-dagit-on.md"; printf '\n**KURU PROVA:** gerçek kipte sırayla yedek_al.sh + sha256 + pg_restore -l → :canli-%s etiketleri → dagitim.yml dispatch (%s) → D4 yürütülecekti. Hiçbir eylem yapılmadı; onay tüketilmedi.\n' "$(cut -c1-7 <<<"$(awk -F= '$1=="sunucu_sha"{print $2}' "$OLCUM")")" "$SHA" ; } | posta_gonder "[PVQuant OPS] dağıtım KURU PROVA: DEVAM edilecekti — $AD" || true; }
  fi
  echo "dagit KURU: DEVAM edilecekti"; exit 0
fi

# ---- GERÇEK YÜRÜTME: onay bu noktadan sonra TÜKETİLİR (başarı/başarısızlık fark etmez) ----
sicil_yaz "tuketildi" "ön kapılar DEVAM; yürütme başlıyor"; tuket
posta_gonder "[PVQuant OPS] dağıtım BAŞLADI: $AD ($SHA)" < "$OPS_KOK/rapor/$BUGUN_TSI-dagit-on.md" || true
ONCEKI="$(awk -F= '$1=="sunucu_sha"{print substr($2,1,7)}' "$OLCUM")"; IMAJLAR="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["imajlar"])' "$ONAY_DIZIN/kullanildi/"$AD.*.onay.json 2>/dev/null | tail -1)"
# yedek (tek deneme) + geri dönüş etiketleri
: > "$GUN/dagit.yedek.olcum"; OLCUM="$GUN/dagit.yedek.olcum"
if cikti="$(cd "$PVQ_DIZIN" && timeout 900 bash scripts/yedek_al.sh 2>&1)"; then
  DAMGA="$(sed -n 's/^YEDEK TAMAM: //p' <<<"$cikti" | tail -1)"; DUMP="$PVQ_DIZIN/yedekler/pvquant_${DAMGA}.dump"
  olc yedek_bayt "$(stat -c %s "$DUMP" 2>/dev/null || stat -f %z "$DUMP")"
  (cd "$PVQ_DIZIN/yedekler" && sha256sum "pvquant_${DAMGA}.dump" > "pvquant_${DAMGA}.dump.sha256" && sha256sum -c "pvquant_${DAMGA}.dump.sha256" >/dev/null) && olc yedek_sha256_ok 1 || olc yedek_sha256_ok 0
  olc yedek_tablo "$(compose cp "$DUMP" db:/tmp/ops_yedek.dump >/dev/null 2>&1 && compose exec -T db sh -c 'pg_restore -l /tmp/ops_yedek.dump | grep -c "TABLE DATA"; rm -f /tmp/ops_yedek.dump' 2>/dev/null | head -1 || echo "")"
else olc yedek_bayt 0; olc yedek_sha256_ok 0; fi
for s in api worker web; do if docker tag "pvquant-$s:latest" "pvquant-$s:canli-$ONCEKI" 2>/dev/null && docker image inspect "pvquant-$s:canli-$ONCEKI" >/dev/null 2>&1; then olc etiket "$s|1"; else olc etiket "$s|0"; fi; done
python3 "$OPS_KOD/kontrol/dagitim_kapilari.py" yedek --onay "$ONAY_DIZIN/kullanildi/"$AD.*.onay.json --olcum "$OLCUM" --conf "$OPS_CONF" --kuru 0 --rapor "$OPS_KOK/rapor/$BUGUN_TSI-dagit-yedek.md" > "$GUN/dagit.yedek.json" || { sicil_yaz "basarisiz" "yedek/etiket kapıları DUR — dispatch yapılmadı"; posta_gonder "[PVQuant OPS] dağıtım DURDU (yedek kapısı): $AD" < "$OPS_KOK/rapor/$BUGUN_TSI-dagit-yedek.md" || true; exit 1; }
# dispatch (tek) — mevcut dagitim.yml; jeton yalnız root dosyasından, çıktıya yazılmaz
DISP="$(timeout 30 curl -sS -o /dev/null -w '%{http_code}' -X POST -H "Accept: application/vnd.github+json" -H "Authorization: Bearer $(tr -d '\n' < "$JETON")" -H "User-Agent: pvquant-ops" "https://api.github.com/repos/$REPO/actions/workflows/dagitim.yml/dispatches" -d "{\"ref\":\"${YAYIN_DALI:-faz2-bagimsiz-yayin}\",\"inputs\":{\"onayli_sha\":\"$SHA\",\"dal\":\"${YAYIN_DALI:-faz2-bagimsiz-yayin}\",\"imajlar\":\"$IMAJLAR\"}}" || echo 000)"
[ "$DISP" = 204 ] || { sicil_yaz "basarisiz" "dispatch HTTP $DISP"; printf 'dagitim.yml dispatch başarısız: HTTP %s. Sunucuya dokunulmadı; yedek alındı, etiketler vuruldu. Onay tüketildi; yeni onay gerekir.\n' "$DISP" | posta_gonder "[PVQuant OPS] dağıtım DURDU (dispatch): $AD" || true; exit 1; }
# koşuyu bul ve bekle (sınırlı)
BEKLE="${DAGITIM_BEKLEME_SN:-60}"; [ "$BEKLE" -ge 1 ] 2>/dev/null || BEKLE=1; AZAMI=$(( ${DAGITIM_AZAMI_BEKLEME_DK:-30} * 60 / BEKLE )); [ "$AZAMI" -ge 1 ] || AZAMI=1; RUN=""; SONUC=""
for i in $(seq 1 "$AZAMI"); do
  sleep "$BEKLE"
  j="$(gh_al "actions/runs?event=workflow_dispatch&per_page=5" 2>/dev/null || echo '{}')"
  r="$(python3 -c 'import json,sys; d=json.loads(sys.stdin.read() or "{}"); sha=sys.argv[1]; t=sys.argv[2]
for x in d.get("workflow_runs", []):
    if x.get("head_sha")==sha and x.get("created_at","")>=t and str(x.get("name","")).lower().startswith(("dağıtım","dagitim")):
        print(x["id"], x["status"], x.get("conclusion") or ""); break' "$SHA" "$SIMDI_ISO" <<<"$j")"
  [ -n "$r" ] && { RUN="${r%% *}"; st="$(cut -d' ' -f2 <<<"$r")"; SONUC="$(cut -d' ' -f3 <<<"$r")"; [ "$st" = completed ] && break; }
done
[ "$SONUC" = success ] || { sicil_yaz "basarisiz" "dağıtım koşusu $RUN sonuç '${SONUC:-zaman aşımı}'" ",\"run\":\"$RUN\""; printf 'Dağıtım koşusu %s sonucu: %s. Sunucu tarafı pvquant-dagit kapıları (HEAD=SHA) ve CI bu koşuda değerlendirildi; otomatik geri dönüş YAPILMADI (koşu başarısızsa sunucu değişmemiş olabilir; insan incelemesi gerekir).\n' "${RUN:-?}" "${SONUC:-zaman aşımı}" | posta_gonder "[PVQuant OPS] dağıtım BAŞARISIZ: $AD" || true; exit 1; }
# D4
OLCUM="$GUN/dagit.d4.olcum"; : > "$OLCUM"; sleep "${D4_BEKLEME_SN:-20}"
olc sunucu_sha "$(git -C "$PVQ_DIZIN" rev-parse HEAD)"; https_olc; konteynerler; for s in api worker; do gunluk_hata "$s" 10m; done
olc alembic "$(printf 'START TRANSACTION READ ONLY;\nSELECT version_num FROM alembic_version;\nROLLBACK;\n' > "$GUN/d4.sql"; sql_salt_okunur "$GUN/d4.sql" | tail -1)"
olc musteri "$(compose exec -T api env 2>/dev/null | awk -F= '$1=="PVQUANT_MOD_C_MUSTERI"{print $2}')"
if python3 "$OPS_KOD/kontrol/dagitim_kapilari.py" d4 --onay "$ONAY_DIZIN/kullanildi/"$AD.*.onay.json --olcum "$OLCUM" --conf "$OPS_CONF" --kuru 0 --rapor "$OPS_KOK/rapor/$BUGUN_TSI-dagit-d4.md" > "$GUN/dagit.d4.json"; then
  printf '{"sha":"%s","onceki":"%s","zaman":"%s","run":"%s","onay":"%s"}\n' "$SHA" "$ONCEKI" "$(date -u +%FT%TZ)" "$RUN" "$AD" > "$OPS_KOK/durum/dagitim.son.json"
  sicil_yaz "basarili" "D4 PASS" ",\"run\":\"$RUN\""; posta_gonder "[PVQuant OPS] dağıtım TAMAM + D4 PASS: $AD ($SHA)" < "$OPS_KOK/rapor/$BUGUN_TSI-dagit-d4.md" || true; echo "dagit: başarılı $SHA"; exit 0
fi
IZIN="$(python3 -c 'import json,sys,glob; print(json.load(open(glob.glob(sys.argv[1])[0])).get("geri_donus_izni"))' "$ONAY_DIZIN/kullanildi/$AD.*.onay.json")"
if [ "$IZIN" = True ] && "$OPS_KOD/kontrol/geri_don.sh" "$ONCEKI" >> "$OPS_KOK/rapor/$BUGUN_TSI-dagit-d4.md" 2>&1; then
  sicil_yaz "geri_donuldu" "D4 DUR → :canli-$ONCEKI imajlarına geri dönüldü (tek deneme)" ",\"run\":\"$RUN\""; posta_gonder "[PVQuant OPS] dağıtım D4 DUR → GERİ DÖNÜLDÜ: $AD" < "$OPS_KOK/rapor/$BUGUN_TSI-dagit-d4.md" || true
else
  sicil_yaz "basarisiz" "D4 DUR; geri dönüş izni=$IZIN ya da geri dönüş başarısız — İNSAN GEREKİR" ",\"run\":\"$RUN\""; posta_gonder "[PVQuant OPS] dağıtım D4 DUR — İNSAN GEREKİR: $AD" < "$OPS_KOK/rapor/$BUGUN_TSI-dagit-d4.md" || true
fi
exit 1
