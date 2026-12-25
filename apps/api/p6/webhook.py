"""P6 6.7 — portföy webhook uçları: abonelik (yalnız yönetici), teslim kaydı ve kuyruğu işletme. Gerçek taşıyıcı varsayılan kapalıdır."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from apps.api.deps import modul_gerekli, yonetici_yetkisi
from apps.api.p6.ortak import aktor, portfoy_ol, uuid_ol
from pvquant.services import p6_webhook_service as wh

router = APIRouter()


def _hata(e: Exception) -> HTTPException:
    if isinstance(e, wh.WebhookYetki):
        return HTTPException(403, str(e))
    if isinstance(e, wh.WebhookYok):
        return HTTPException(404, str(e))
    return HTTPException(422, str(e))


class AbonelikGirdi(BaseModel):
    webhook_id: str
    olaylar: list[str]


@router.get("/v1/portfoyler/{portfoy_id}/webhook")
def gorunum(portfoy_id: str, claims=Depends(yonetici_yetkisi())):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    return wh.gorunum(claims["tenant_id"], p["id"])


@router.post("/v1/portfoyler/{portfoy_id}/webhook/abonelikler")
def abone_ol(portfoy_id: str, g: AbonelikGirdi, claims=Depends(yonetici_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return wh.abone_ol(claims["tenant_id"], aktor(claims), p["id"], uuid_ol(g.webhook_id, "webhook_id"), g.olaylar)
    except (wh.WebhookHatasi, wh.WebhookYetki, wh.WebhookYok) as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/webhook/abonelikler/{abonelik_id}/kapat")
def kapat(portfoy_id: str, abonelik_id: str, claims=Depends(yonetici_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return wh.kapat(claims["tenant_id"], aktor(claims), p["id"], uuid_ol(abonelik_id, "abonelik_id"))
    except (wh.WebhookHatasi, wh.WebhookYetki, wh.WebhookYok) as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/webhook/teslim")
def teslim(portfoy_id: str, claims=Depends(yonetici_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    """Kuyruğu bir kez işletir. Taşıyıcı ayarı kapalıyken ağa istek çıkmaz; satırlar «taşıyıcı kapalı» diye işaretlenir."""
    portfoy_ol(claims["tenant_id"], portfoy_id)
    return wh.teslim_et(claims["tenant_id"])
