"""26.10 Faz 6 — KURULUŞ AYARLARI (kiracı yöneticisi): şimdilik tek politika, «yöneticiler için 2FA zorunlu». Kiracı kimliği jetondan gelir;
yazım sistem bağlamında ama WHERE id = kiracı. Politika açılınca auth_service oturum önbelleği düşer: 2FA'sız yönetici bir sonraki istekte
kurulum ekranına iner (deps.MUSTERI_KURULUM_YOLLARI)."""
from __future__ import annotations

from sqlalchemy import text

from pvquant.db import sistem_baglami
from pvquant.services import auth_service


def ayarlar(tenant_id) -> dict:
    with sistem_baglami() as s:
        r = s.execute(text("SELECT yonetici_2fa_zorunlu, fem_sorumlu_kaynagi, "
                           "(SELECT count(*) FROM users u WHERE u.tenant_id = t.id AND u.role = 'admin' AND u.aktif AND NOT u.totp_aktif) AS iki_adimsiz_yonetici "
                           "FROM tenants t WHERE t.id = CAST(:t AS uuid)"), {"t": str(tenant_id)}).first()
    return ({"yonetici_2fa_zorunlu": bool(r.yonetici_2fa_zorunlu), "iki_adimsiz_yonetici": int(r.iki_adimsiz_yonetici), "fem_sorumlu_kaynagi": r.fem_sorumlu_kaynagi or "beyan"}
            if r else {"yonetici_2fa_zorunlu": False, "iki_adimsiz_yonetici": 0, "fem_sorumlu_kaynagi": "beyan"})


def ayar_guncelle(tenant_id, *, yonetici_2fa_zorunlu: bool | None = None, fem_sorumlu_kaynagi: str | None = None) -> dict:
    """Faz 3 tur 2 (F-07, DK-1): `fem_sorumlu_kaynagi` beyan | uyelik — FEM dengesizlik sorumlusunun kaynağı; «uyelik» yalnız gölge rapor onayından sonra (ayrı karar)."""
    if fem_sorumlu_kaynagi is not None and fem_sorumlu_kaynagi not in ("beyan", "uyelik"):
        raise ValueError("fem_sorumlu_kaynagi beyan | uyelik")
    with sistem_baglami() as s:
        if yonetici_2fa_zorunlu is not None:
            s.execute(text("UPDATE tenants SET yonetici_2fa_zorunlu = :v, updated_at = now() WHERE id = CAST(:t AS uuid)"),
                      {"v": bool(yonetici_2fa_zorunlu), "t": str(tenant_id)})
        if fem_sorumlu_kaynagi is not None:
            s.execute(text("UPDATE tenants SET fem_sorumlu_kaynagi = :v, updated_at = now() WHERE id = CAST(:t AS uuid)"), {"v": fem_sorumlu_kaynagi, "t": str(tenant_id)})
    auth_service.oturum_onbellegi_dusur()
    return ayarlar(tenant_id)
