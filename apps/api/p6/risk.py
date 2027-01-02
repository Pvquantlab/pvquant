"""P6 6.1 — çoklu santral dönem riski uçları. Sonuç; API, ekran ve CSV için aynı hesap kaydından gelir."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from apps.api.deps import gecerli_kullanici
from apps.api.p6.ortak import aktor, gun_ol, portfoy_ol
from pvquant.ext.platform import p6_donem_riski as dr
from pvquant.services import p6_risk_service as rs

router = APIRouter()


@router.get("/v1/portfoyler/{portfoy_id}/donem-riski")
def donem_riski(portfoy_id: str, tur: str = "hafta", hedef: str | None = None, bugun: str | None = None, tohum: int = 0, fmt: str = "json", claims=Depends(gecerli_kullanici)):
    """Gelecek hafta ya da gelecek takvim ayı (ya da `hedef` gününü içeren dönem) için üç bağımlılık sonucu ve geçmişten ileri dönem sınavı.
    `bugun` yalnız yeniden üretim içindir. `fmt=csv` aynı sonucu dışa aktarır."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    if tur not in dr.DONEMLER:
        raise HTTPException(422, "tur hafta ya da ay olmalı")
    if fmt not in ("json", "csv"):
        raise HTTPException(422, "fmt json ya da csv olmalı")
    if not (0 <= int(tohum) <= 10_000):
        raise HTTPException(422, "tohum 0–10000 arasında olmalı")
    o = rs.donem_riski(claims["tenant_id"], aktor(claims), p["id"], tur, gun_ol(hedef, "hedef"), gun_ol(bugun, "bugun"), tohum=int(tohum),
                       kaydet=claims.get("role") in ("editor", "admin"))
    if fmt == "csv":
        return Response(rs.csv_yaz(o), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="donem_riski_{tur}_{(o.get("donem") or {}).get("kod", "")}.csv"', "Cache-Control": "no-store"})
    return o


@router.get("/v1/portfoyler/{portfoy_id}/donem-riski/kayitlar")
def donem_riski_kayitlari(portfoy_id: str, n: int = 20, claims=Depends(gecerli_kullanici)):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    return {"portfoy_id": p["id"], "kayitlar": rs.kayitlar(claims["tenant_id"], p["id"], n)}
