"""P6 6.4 — üye bazlı dağılım belgeleri uçları. Toplu görünüm ve grup toplamı yalnız yetkiliye; üye kuruluş yalnız kendi yayımlanmış belgesini indirir."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from apps.api.deps import gecerli_kullanici, modul_gerekli, yazma_yetkisi, yonetici_yetkisi
from apps.api.p6.ortak import aktor, portfoy_ol, uuid_ol
from pvquant.ext.platform import p6_dagilim as pd_
from pvquant.services import p6_dagilim_service as ds

router = APIRouter()
_HATALAR = (ds.DagilimYetki, ds.DagilimYok, ds.DagilimCakisma, pd_.DagilimHatasi)


def _hata(e: Exception) -> HTTPException:
    if isinstance(e, ds.DagilimYetki):
        return HTTPException(403, str(e))
    if isinstance(e, ds.DagilimYok):
        return HTTPException(404, str(e))
    if isinstance(e, ds.DagilimCakisma):
        return HTTPException(409, str(e))
    return HTTPException(422, str(e))


class DonemGovde(BaseModel):
    donem: str


class GecersizGovde(BaseModel):
    donem: str
    neden: str


def _yanit(d: dict) -> Response:
    return Response(d["icerik"], media_type=d["tur_mime"], headers={"Content-Disposition": f'attachment; filename="{d["ad"]}"', "Cache-Control": "no-store"})


@router.get("/v1/portfoyler/{portfoy_id}/uye-dagilimi")
def uye_dagilimi(portfoy_id: str, donem: str, claims=Depends(yazma_yetkisi())):
    """Yetkili toplu görünüm: grup toplamı, bütün üyelerin kalemleri, kuruş kapatma izi ve dönemin belge sürümleri. Hiçbir şey yazmaz."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return {"dagilim": ds.hesapla(claims["tenant_id"], aktor(claims), p["id"], donem), "belgeler": ds.belgeler(claims["tenant_id"], aktor(claims), p["id"], donem)}
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/uye-belgeleri")
def uye_belgesi_uret(portfoy_id: str, govde: DonemGovde, claims=Depends(yonetici_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return ds.uret(claims["tenant_id"], aktor(claims), p["id"], govde.donem)
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/uye-belgeleri/gecersiz")
def uye_belgesi_gecersiz(portfoy_id: str, govde: GecersizGovde, claims=Depends(yonetici_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return ds.gecersiz_kil(claims["tenant_id"], aktor(claims), p["id"], govde.donem, govde.neden)
    except _HATALAR as e:
        raise _hata(e) from None


@router.get("/v1/portfoyler/{portfoy_id}/uye-belgeleri/toplu")
def uye_belgesi_toplu(portfoy_id: str, donem: str, claims=Depends(yazma_yetkisi())):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return _yanit(ds.toplu_indir(claims["tenant_id"], aktor(claims), p["id"], donem))
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/uye-belgeleri/{belge_id}/yayimla")
def uye_belgesi_yayimla(portfoy_id: str, belge_id: str, claims=Depends(yonetici_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return ds.yayimla(claims["tenant_id"], aktor(claims), p["id"], uuid_ol(belge_id, "belge_id"))
    except _HATALAR as e:
        raise _hata(e) from None


@router.get("/v1/portfoyler/{portfoy_id}/uye-belgeleri/{belge_id}/dosya")
def uye_belgesi_dosya(portfoy_id: str, belge_id: str, fmt: str = "pdf", claims=Depends(yazma_yetkisi())):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return _yanit(ds.indir(claims["tenant_id"], aktor(claims), p["id"], uuid_ol(belge_id, "belge_id"), fmt))
    except _HATALAR as e:
        raise _hata(e) from None


@router.get("/v1/uye-belgelerim")
def uye_belgelerim(donem: str | None = None, claims=Depends(gecerli_kullanici)):
    """Üye kuruluş: yalnız kendisine ayrılmış ve yayımlanmış belgeler."""
    return {"belgeler": ds.uye_belgelerim(claims["tenant_id"], donem), "not": "Yalnız kuruluşunuza ayrılmış ve yayımlanmış belgeler listelenir. Belge fatura değildir."}


@router.get("/v1/uye-belgelerim/{belge_id}/dosya")
def uye_belgem_dosya(belge_id: str, fmt: str = "pdf", claims=Depends(gecerli_kullanici)):
    try:
        return _yanit(ds.uye_indir(claims["tenant_id"], uuid_ol(belge_id, "belge_id"), fmt))
    except _HATALAR as e:
        raise _hata(e) from None
