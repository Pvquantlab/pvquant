#!/usr/bin/env bash
# PVQuant Operasyon Ajanı F1 — sunucu kurucusu (root; yeniden çalıştırılabilir). Kullanım:
#   bash ops/kur.sh [--kuru] [--rol] [--prova]     (kaynak = bu dosyanın dizini)
#   --kuru  : yalnız yapılacakları yaz  ·  --rol : pvq_ops DB rolünü kur (DB sahibi onayı)  ·  --prova : saglik.sh'ı bir kez çalıştır
# Değiştirmez: kod/konteyner/.env/worker işleri/DB şeması (yalnız rol+politika, --rol ile). Hiçbir sır yazılmaz.
set -euo pipefail
KAYNAK="$(cd "$(dirname "$0")" && pwd)"
OPS_KOD="${OPS_KOD:-/opt/pvquant-ops}"; OPS_KOK="${OPS_KOK:-/var/lib/pvquant-ops}"
OPS_CONF_DIZIN="${OPS_CONF_DIZIN:-/etc/pvquant-ops}"; SYSTEMD_DIZIN="${SYSTEMD_DIZIN:-/etc/systemd/system}"
PVQ_DIZIN="${PVQ_DIZIN:-/opt/pvquant}"; KULLANICI="${OPS_KULLANICI:-pvqops}"
KURU=0; ROL=0; PROVA=0
for a in "$@"; do case "$a" in --kuru) KURU=1;; --rol) ROL=1;; --prova) PROVA=1;; *) echo "bilinmeyen: $a"; exit 2;; esac; done
c() { if [ "$KURU" = 1 ]; then echo "[kuru] $*"; else "$@"; fi; }
[ "${KUR_ROOT_KONTROL:-1}" = 1 ] && [ "$(id -u)" != 0 ] && { echo "root gerekir"; exit 1; }
echo "== önkoşullar"; for b in docker flock timeout python3 openssl curl git systemctl runuser; do command -v "$b" >/dev/null || { echo "eksik: $b"; exit 1; }; done
[ -f "$PVQ_DIZIN/docker-compose.yml" ] || { echo "compose yok: $PVQ_DIZIN"; exit 1; }
echo "== korunan saat kontrolü (04:00–08:30 TSİ kurulum yok)"; s="$(TZ=Europe/Istanbul date +%H%M)"
if [ "${KUR_SAAT_KONTROL:-1}" = 1 ] && [ "$s" -ge 0400 ] && [ "$s" -le 0830 ]; then echo "korunan pencere ($s TSİ) — kurulum durdu"; exit 1; fi
echo "== servis kullanıcısı $KULLANICI (shell yok, docker grubu YOK)"
if getent passwd "$KULLANICI" >/dev/null; then echo "var"; else c useradd --system --no-create-home --shell /usr/sbin/nologin "$KULLANICI"; fi
echo "== dizinler"
c install -d -m 755 "$OPS_KOD/kontrol" "$OPS_KOD/ai"; c install -d -m 750 -o root -g "$KULLANICI" "$OPS_KOK" "$OPS_KOK/bulgu" "$OPS_KOK/rapor"
c install -d -m 700 -o "$KULLANICI" -g "$KULLANICI" "$OPS_KOK/ai"   # F2/F3: yapay zekâ köprüsü çalışma dizini (defter, girdi/çıktı) — yalnız pvqops yazar
c install -d -m 700 "$OPS_KOK/durum" "$OPS_KOK/kilit"; c install -d -m 750 -o root -g "$KULLANICI" "$OPS_CONF_DIZIN"
c install -d -m 700 "$OPS_CONF_DIZIN/onay" "$OPS_CONF_DIZIN/onay/kullanildi" "$OPS_CONF_DIZIN/onay/suresi-gecti"   # F4: insan yazımı onaylar (root 700; pvqops okuyamaz)
echo "== betikler"
for f in "$KAYNAK"/kontrol/*.sh; do c install -m 755 "$f" "$OPS_KOD/kontrol/"; done
for f in "$KAYNAK"/kontrol/*.py "$KAYNAK"/kontrol/*.sql; do c install -m 644 "$f" "$OPS_KOD/kontrol/"; done
for f in "$KAYNAK"/ai/*.py; do c install -m 644 "$f" "$OPS_KOD/ai/"; done   # pvqops okur, yazamaz
echo "== yapılandırma"; if [ -f "$OPS_CONF_DIZIN/ops.env" ]; then echo "var, korunuyor"; else c install -m 640 -o root -g "$KULLANICI" "$KAYNAK/ops.env.ornek" "$OPS_CONF_DIZIN/ops.env"; fi
if [ -f "$OPS_CONF_DIZIN/kimlik.json" ]; then echo "kimlik kaydı var, korunuyor"; else c install -m 640 -o root -g "$KULLANICI" "$KAYNAK/kimlik.json.ornek" "$OPS_CONF_DIZIN/kimlik.json"; fi
echo "== sırlar (değer yazılmaz)"; for d in anthropic.key github.token github-dispatch.token; do if [ -f "$OPS_CONF_DIZIN/$d" ]; then echo "$d var ($(stat -c %a "$OPS_CONF_DIZIN/$d" 2>/dev/null || stat -f %Lp "$OPS_CONF_DIZIN/$d"), $(tr -d '\n' < "$OPS_CONF_DIZIN/$d" | wc -c | tr -d " ") karakter)"; else echo "$d YOK — $( [ "$d" = anthropic.key ] && echo "yapay zekâ özeti kapalı kalır; girmek için: umask 077 && read -rs \"j?Anahtar: \" && printf %s \"\$j\" > $OPS_CONF_DIZIN/$d && chown root:$KULLANICI $OPS_CONF_DIZIN/$d && chmod 640 $OPS_CONF_DIZIN/$d && unset j" || echo "isteğe bağlı (repo public; github-dispatch.token yalnız F4 gerçek kipte, root 600, actions:write)")"; fi; done
if [ "$ROL" = 1 ]; then echo "== DB rolü pvq_ops (salt-okunur, BYPASSRLS yok)"
  if [ "$KURU" = 1 ]; then echo "[kuru] psql < sql/pvq_ops_rol.sql"; else timeout 60 docker compose -f "$PVQ_DIZIN/docker-compose.yml" exec -T db psql -U pvquant -d pvquant -X -q -v ON_ERROR_STOP=1 < "$KAYNAK/sql/pvq_ops_rol.sql"
    timeout 30 docker compose -f "$PVQ_DIZIN/docker-compose.yml" exec -T db psql -U pvquant -d pvquant -X -q -tAc "SELECT 'pvq_ops bypassrls=' || rolbypassrls || ' super=' || rolsuper FROM pg_roles WHERE rolname='pvq_ops'"; fi
else echo "== DB rolü atlandı (--rol verilmedi)"; fi
echo "== systemd birimleri"
for f in "$KAYNAK"/systemd/*.service "$KAYNAK"/systemd/*.timer; do c install -m 644 "$f" "$SYSTEMD_DIZIN/"; done
c systemctl daemon-reload
command -v systemd-analyze >/dev/null && c systemd-analyze verify "$SYSTEMD_DIZIN"/pvq-*.service || true
c systemctl enable --now pvq-d5.timer pvq-saglik.timer pvq-golge.timer pvq-ci.timer pvq-kimlik.timer pvq-rapor.timer pvq-dagit.timer
[ "$KURU" = 1 ] || systemctl list-timers 'pvq-*' --no-pager || true
if [ "$PROVA" = 1 ]; then echo "== prova: saglik.sh"; c env OPS_KOD="$OPS_KOD" OPS_KOK="$OPS_KOK" OPS_CONF="$OPS_CONF_DIZIN/ops.env" PVQ_DIZIN="$PVQ_DIZIN" "$OPS_KOD/kontrol/saglik.sh"; fi
echo "== bitti"
