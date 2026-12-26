"""P6 6.3 — portföy aylık raporu uçları. Önizleme ve üç biçim (JSON, XLSX, PDF) aynı süzülmüş rapor sözlüğünden gelir; hiçbir uç yazmaz.
Para, netleşme, masraf ve sözleşme alanları yalnız düzenleyici ve yöneticiye üretilir (süzgeç sunucuda, üretimden önce)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from apps.api.deps import gecerli_kullanici
from apps.api.p6.ortak import aktor, gun_ol, portfoy_ol
from pvquant.ext.platform import p6_rapor as pr
from pvquant.services import p6_rapor_service as rs

router = APIRouter()


def _hata(e: Exception) -> HTTPException:
    if isinstance(e, rs.RaporYok):
        return HTTPException(404, str(e))
    if isinstance(e, rs.RaporDegisti):
        return HTTPException(409, str(e))
    return HTTPException(422, str(e))


@router.get("/v1/portfoyler/{portfoy_id}/aylik-rapor")
def aylik_rapor(portfoy_id: str, donem: str, son_donem: str | None = None, bugun: str | None = None, claims=Depends(gecerli_kullanici)):
    """Önizleme: `portfolio` bloğu (şema 1.5.0). `son_donem` verilirse aralık (en çok 12 ay). `bugun` yalnız yeniden üretim içindir."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return rs.rapor(claims["tenant_id"], aktor(claims), p["id"], donem, son_donem, gun_ol(bugun, "bugun"))
    except (pr.RaporHatasi, rs.RaporYok) as e:
        raise _hata(e) from None


@router.get("/v1/portfoyler/{portfoy_id}/aylik-rapor/dosya")
def aylik_rapor_dosya(portfoy_id: str, donem: str, fmt: str = "pdf", son_donem: str | None = None, bugun: str | None = None, icerik_sha256: str | None = None,
                      claims=Depends(gecerli_kullanici)):
    """Aynı rapordan dosya. `icerik_sha256` önizlemedeki özetle verilirse ve içerik değiştiyse 409 döner; eski içerik indirilmez."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        d = rs.dosya(claims["tenant_id"], aktor(claims), p["id"], donem, fmt, son_donem, gun_ol(bugun, "bugun"), icerik_sha256)
    except (pr.RaporHatasi, rs.RaporYok, rs.RaporDegisti) as e:
        raise _hata(e) from None
    return Response(d["icerik"], media_type=d["tur_mime"],
                    headers={"Content-Disposition": f'attachment; filename="{d["ad"]}"', "Cache-Control": "no-store", "X-PVQ-Icerik-SHA256": d["icerik_sha256"]})
