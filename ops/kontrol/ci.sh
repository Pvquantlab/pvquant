#!/usr/bin/env bash
# PVQuant OPS — GitHub CI/Dağıtım izleme (08:40 TSİ, pvq-ci.timer). Repo PUBLIC: anonim REST (günde 2 istek); isteğe bağlı
# salt-okunur ince-taneli PAT GITHUB_TOKEN_DOSYA'dan (değer yazılmaz). Salt-okunur; yapay zekâ YOK.
. "$(dirname "$0")/ortak.sh"
trap 'hata_yakala ci $LINENO $?' ERR
kilit ci
GUN="$OPS_KOK/bulgu/$BUGUN_TSI"; mkdir -p "$GUN"; OLCUM="$GUN/ci.olcum"; : > "$OLCUM"
REPO="${GITHUB_REPO:-Pvquantlab/pvquant}"; DAL="${YAYIN_DALI:-faz2-bagimsiz-yayin}"
# B01: kısaltma uzunluğu kaynağa göre değişir (git --short 7, 8 ya da daha uzun verebilir; API yanıtı elle kesiliyordu). İki taraf da TAM kimlikle yazılır;
# karşılaştırma ve gösterim kısaltması degerlendir.py içinde tek yerde yapılır.
olc sunucu_sha "$(git -C "$PVQ_DIZIN" rev-parse HEAD)"
HDR=(-H "Accept: application/vnd.github+json" -H "User-Agent: pvquant-ops")
TOK_DOSYA="${GITHUB_TOKEN_DOSYA:-/etc/pvquant-ops/github.token}"
[ -r "$TOK_DOSYA" ] && HDR+=(-H "Authorization: Bearer $(tr -d '\n' < "$TOK_DOSYA")")
gh_al() { timeout 30 curl -sS --fail-with-body "${HDR[@]}" "https://api.github.com/repos/$REPO/$1"; }
if runs="$(gh_al "actions/runs?per_page=15")"; then
  printf '%s' "$runs" | python3 -c '
import json,sys
for r in json.load(sys.stdin).get("workflow_runs", []):
    print("kosu=%s|%s|%s|%s|%s|%s|%s" % (r["name"], r["status"], r.get("conclusion") or "", r["head_sha"][:7], r["head_branch"], r["created_at"], r["event"]))' >> "$OLCUM"
else olc api_hata "actions/runs alınamadı"; fi
if prs="$(gh_al "pulls?state=open&per_page=50")"; then olc acik_pr "$(printf '%s' "$prs" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d)); print("|".join("#%s %s" % (p["number"], p["head"]["ref"]) for p in d))' | paste -sd' ' -)"; fi
if dal="$(gh_al "branches/$DAL")"; then olc yayin_dali_sha "$(printf '%s' "$dal" | python3 -c 'import json,sys; print(json.load(sys.stdin)["commit"]["sha"])')"; fi
python3 "$OPS_KOD/kontrol/degerlendir.py" ci --olcum "$OLCUM" --bulgu "$GUN/ci.json" --rapor "$OPS_KOK/rapor/$BUGUN_TSI-ci.md" --durum "$OPS_KOK/durum" > "$GUN/ci.karar.json" || true
HUKUM="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["hukum"])' "$GUN/ci.karar.json")"
echo "ci $BUGUN_TSI $HUKUM"; [ "$HUKUM" = "FAIL" ] && exit 1 || exit 0
