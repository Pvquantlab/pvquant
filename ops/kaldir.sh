#!/usr/bin/env bash
# PVQuant Operasyon Ajanı F1 — GERİ DÖNÜŞ (root; idempotent). kur.sh'ın tersi: timer'ları durdurur/kaldırır, kodu siler,
# isteğe bağlı rolü ve kullanıcıyı kaldırır. Çalışma verisi (/var/lib/pvquant-ops) VARSAYILAN KORUNUR (--veri ile silinir).
#   bash ops/kaldir.sh [--kuru] [--rol] [--kullanici] [--veri]
set -euo pipefail
KAYNAK="$(cd "$(dirname "$0")" && pwd)"
OPS_KOD="${OPS_KOD:-/opt/pvquant-ops}"; OPS_KOK="${OPS_KOK:-/var/lib/pvquant-ops}"
OPS_CONF_DIZIN="${OPS_CONF_DIZIN:-/etc/pvquant-ops}"; SYSTEMD_DIZIN="${SYSTEMD_DIZIN:-/etc/systemd/system}"
PVQ_DIZIN="${PVQ_DIZIN:-/opt/pvquant}"; KULLANICI="${OPS_KULLANICI:-pvqops}"
KURU=0; ROL=0; KUL=0; VERI=0
for a in "$@"; do case "$a" in --kuru) KURU=1;; --rol) ROL=1;; --kullanici) KUL=1;; --veri) VERI=1;; *) echo "bilinmeyen: $a"; exit 2;; esac; done
c() { if [ "$KURU" = 1 ]; then echo "[kuru] $*"; else "$@"; fi; }
[ "${KUR_ROOT_KONTROL:-1}" = 1 ] && [ "$(id -u)" != 0 ] && { echo "root gerekir"; exit 1; }
echo "== timer/servisler"
for u in pvq-d5.timer pvq-saglik.timer pvq-golge.timer pvq-ci.timer pvq-kimlik.timer pvq-rapor.timer pvq-dagit.timer; do c systemctl disable --now "$u" 2>/dev/null || true; done
for f in "$SYSTEMD_DIZIN"/pvq-*.service "$SYSTEMD_DIZIN"/pvq-*.timer; do [ -e "$f" ] && c rm -f "$f" || true; done
c systemctl daemon-reload
echo "== kod ($OPS_KOD) ve ayar ($OPS_CONF_DIZIN)"; [ -d "$OPS_KOD" ] && c rm -rf "$OPS_KOD" || true; [ -d "$OPS_CONF_DIZIN" ] && c rm -rf "$OPS_CONF_DIZIN" || true
if [ "$VERI" = 1 ]; then echo "== çalışma verisi siliniyor ($OPS_KOK)"; [ -d "$OPS_KOK" ] && c rm -rf "$OPS_KOK" || true; else echo "== çalışma verisi korunuyor ($OPS_KOK)"; fi
if [ "$ROL" = 1 ]; then echo "== DB rolü pvq_ops kaldırılıyor"
  if [ "$KURU" = 1 ]; then echo "[kuru] psql < sql/pvq_ops_rol_kaldir.sql"; else timeout 60 docker compose -f "$PVQ_DIZIN/docker-compose.yml" exec -T db psql -U pvquant -d pvquant -X -q -v ON_ERROR_STOP=1 < "$KAYNAK/sql/pvq_ops_rol_kaldir.sql"; fi
else echo "== DB rolü korunuyor (--rol verilmedi)"; fi
if [ "$KUL" = 1 ] && getent passwd "$KULLANICI" >/dev/null; then echo "== kullanıcı $KULLANICI"; c userdel "$KULLANICI"; else echo "== kullanıcı korunuyor"; fi
echo "== bitti (canlı servisler, worker işleri, .env, şema DOKUNULMADI)"
