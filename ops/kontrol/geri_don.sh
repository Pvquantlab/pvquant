#!/usr/bin/env bash
# PVQuant OPS — imajla geri dönüş (root; dagit.sh D4 DUR'da, geri_donus_izni=true ise TEK kez çağırır; elle de çalıştırılabilir).
# Kullanım: geri_don.sh <onceki_sha7> [--kuru]. Yalnız :canli-<onceki> etiketleri varsa: :latest'e geri etiketler, compose up -d
# --no-build (api worker web), künye doğrular. Şema/.env/git ağacına dokunmaz (kod ağacı yeni SHA'da kalır → raporlanır).
set -euo pipefail
. "$(dirname "$0")/ortak.sh"
ONCEKI="${1:?onceki sha7}"; KURU="${2:-}"
for s in api worker web; do docker image inspect "pvquant-$s:canli-$ONCEKI" >/dev/null 2>&1 || { echo "geri dönüş DUR: pvquant-$s:canli-$ONCEKI yok"; exit 1; }; done
if [ "$KURU" = "--kuru" ]; then echo "[kuru] docker tag pvquant-{api,worker,web}:canli-$ONCEKI → :latest; compose up -d --no-build api worker web"; exit 0; fi
for s in api worker web; do docker tag "pvquant-$s:canli-$ONCEKI" "pvquant-$s:latest"; done
compose up -d --no-build api worker web
sleep "${D4_BEKLEME_SN:-15}"; OLCUM="$OPS_KOK/durum/geri_don.olcum"; : > "$OLCUM"; https_olc 2>/dev/null || true
echo "geri dönüş: imajlar :canli-$ONCEKI → :latest, konteynerler yeniden başlatıldı; künye $(timeout 20 curl -sI "$SITE/v1/healthz" | tr -d '\r' | awk -F': ' 'tolower($1)=="x-pvq-yazilim"{print $2}') (beklenen …g$ONCEKI); git HEAD $(git -C "$PVQ_DIZIN" rev-parse --short HEAD) — kod ağacı ile çalışan imaj FARKLI: insan incelemesi gerekir"
