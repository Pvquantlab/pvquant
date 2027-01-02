"""P6 uçlarının ortak yardımcıları (ana dosyadan içe aktarım yok: döngüsel bağımlılık oluşmaz)."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import HTTPException


def uuid_ol(v: str, ad: str = "kimlik") -> str:
    try:
        return str(uuid.UUID(str(v)))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(422, f"{ad} UUID olmalı") from None


def gun_ol(v: str | None, ad: str = "tarih") -> date | None:
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        raise HTTPException(422, f"{ad} YYYY-AA-GG olmalı") from None


def aktor(claims) -> dict:
    return {"sub": claims.get("sub"), "role": claims.get("role"), "tenant_id": claims.get("tenant_id")}


def portfoy_ol(tenant_id, portfoy_id: str) -> dict:
    """Portföy bu kuruluşta yoksa 404 (başka kuruluşun portföyü de «yok» görünür: RLS)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    uuid_ol(portfoy_id, "portfoy_id")
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT id, ad, tur, gecerli_bas, gecerli_bit FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
    if r is None:
        raise HTTPException(404, "portföy bulunamadı")
    return {"id": str(r.id), "ad": r.ad, "tur": r.tur, "gecerli_bas": r.gecerli_bas, "gecerli_bit": r.gecerli_bit}
