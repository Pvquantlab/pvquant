"""P6 6.6 — portföy bildirimi uçları: panel listesi, istek üzerine tarama ve dâhilî bilgi kararı. Yalnız sentetik test profilinde etkindir."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from apps.api.deps import gecerli_kullanici, modul_gerekli, yazma_yetkisi, yonetici_yetkisi
from apps.api.p6.ortak import aktor, portfoy_ol, uuid_ol
from pvquant.ext.platform import p6_bildirim as pb
from pvquant.services import p6_bildirim_service as bs

router = APIRouter()
_HATALAR = (bs.BildirimYok, bs.BildirimYetki, bs.BildirimCakisma, pb.BildirimHatasi)


def _hata(e: Exception) -> HTTPException:
    if isinstance(e, bs.BildirimYetki):
        return HTTPException(403, str(e))
    if isinstance(e, bs.BildirimYok):
        return HTTPException(404, str(e))
    if isinstance(e, bs.BildirimCakisma):
        return HTTPException(409, str(e))
    return HTTPException(422, str(e))


class KararGirdi(BaseModel):
    karar: str
    aciklama_zamani: str | None = None
    dbp_bildirim_id: str | None = None
    not_: str | None = None


@router.get("/v1/portfoyler/{portfoy_id}/bildirimler")
def bildirimler(portfoy_id: str, durum: str | None = None, claims=Depends(gecerli_kullanici)):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return bs.liste(claims["tenant_id"], aktor(claims), p["id"], durum)
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/bildirimler/tara")
def tara(portfoy_id: str, claims=Depends(yazma_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    """Aday kuralları bir kez değerlendirir. Zamanlanmış iş yoktur; e-posta taşıyıcısı bağlı değildir."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return bs.tara(claims["tenant_id"], p["id"])
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/bildirimler/{bildirim_id}/karar")
def karar(portfoy_id: str, bildirim_id: str, g: KararGirdi, claims=Depends(yonetici_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return bs.karar_yaz(claims["tenant_id"], aktor(claims), p["id"], uuid_ol(bildirim_id, "bildirim_id"), g.karar, g.aciklama_zamani, g.dbp_bildirim_id, g.not_)
    except _HATALAR as e:
        raise _hata(e) from None
