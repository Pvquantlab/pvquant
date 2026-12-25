"""P6 6.5 — toplu santral ve üyelik yükleme uçları: şablon, önizleme (yazmaz), düzeltme dosyası, onay (atomik) ve geçmiş."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from apps.api.deps import gecerli_kullanici, modul_gerekli, yazma_yetkisi
from apps.api.p6.ortak import aktor, portfoy_ol
from pvquant.ext.platform import p6_toplu as pt
from pvquant.services import p6_toplu_service as ts

router = APIRouter()


def _json(ad: str, v: str | None, tur):
    if v in (None, ""):
        return None
    try:
        d = json.loads(v)
    except ValueError:
        raise HTTPException(422, f"{ad} geçerli JSON değil") from None
    if not isinstance(d, tur):
        raise HTTPException(422, f"{ad} biçimi yanlış")
    return d


def _oku(dosya: UploadFile) -> bytes:
    icerik = dosya.file.read(pt.AZAMI_BAYT + 1)
    if len(icerik) > pt.AZAMI_BAYT:
        raise HTTPException(413, f"Dosya en çok {pt.AZAMI_BAYT // (1024 * 1024)} MB olabilir.")
    return icerik


def _hata(e: Exception) -> HTTPException:
    if isinstance(e, ts.TopluYetki):
        return HTTPException(403, str(e))
    if isinstance(e, ts.TopluCakisma):
        return HTTPException(409, str(e))
    if isinstance(e, LookupError):
        return HTTPException(404, str(e))
    return HTTPException(422, str(e))


_HATALAR = (ts.TopluYetki, ts.TopluCakisma, ts.TopluHata, LookupError)


@router.get("/v1/portfoyler/{portfoy_id}/toplu-yukleme/sablon")
def toplu_sablon(portfoy_id: str, claims=Depends(gecerli_kullanici)):
    portfoy_ol(claims["tenant_id"], portfoy_id)
    return Response(pt.sablon_csv(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="pvquant_toplu_uyelik_sablonu.csv"'})


@router.get("/v1/portfoyler/{portfoy_id}/toplu-yukleme")
def toplu_gecmis(portfoy_id: str, claims=Depends(gecerli_kullanici)):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    return {"portfoy_id": p["id"], "alanlar": [{"kod": a, "ad": pt.ALAN_AD[a], "zorunlu": a in pt.ZORUNLU} for a in pt.ALANLAR],
            "sinirlar": {"dosya_mb": pt.AZAMI_BAYT // (1024 * 1024), "satir": pt.AZAMI_SATIR, "sutun": pt.AZAMI_SUTUN}, "gecmis": ts.gecmis(claims["tenant_id"], p["id"]),
            "not": "Kodlar metindir; baştaki sıfırlar korunur. Santral ad ile eşlenmez: açık eşleme, PVQuant kimliği ya da birebir UEVÇB kodu gerekir."}


@router.post("/v1/portfoyler/{portfoy_id}/toplu-yukleme/onizle")
def toplu_onizle(portfoy_id: str, dosya: UploadFile = File(...), esleme: str | None = Form(None), santral_esleme: str | None = Form(None),
                 yeni_kayit: str | None = Form(None), duzeltme: int = Form(0), claims=Depends(yazma_yetkisi())):
    """Önizleme: hiçbir kayıt yazmaz. `duzeltme=1` → satır bazlı hata iletili düzeltme CSV'si."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    prm = dict(dosya_adi=dosya.filename, esleme=_json("esleme", esleme, dict), santral_esleme=_json("santral_esleme", santral_esleme, dict),
               yeni_kayit=_json("yeni_kayit", yeni_kayit, list))
    icerik = _oku(dosya)
    try:
        if duzeltme:
            return Response(ts.duzeltme_dosyasi(claims["tenant_id"], aktor(claims), p["id"], icerik, **prm), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": 'attachment; filename="pvquant_toplu_uyelik_duzeltme.csv"', "Cache-Control": "no-store"})
        return ts.onizle(claims["tenant_id"], aktor(claims), p["id"], icerik, **prm)
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/toplu-yukleme/onayla")
def toplu_onayla(portfoy_id: str, dosya: UploadFile = File(...), kapsam_ozeti: str = Form(...), esleme: str | None = Form(None), santral_esleme: str | None = Form(None),
                 yeni_kayit: str | None = Form(None), claims=Depends(yazma_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    """Onay: bütün satırlar tek işlemde. Önizlemedeki `kapsam_ozeti` zorunlu; önizleme eskimişse 409."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return ts.onayla(claims["tenant_id"], aktor(claims), p["id"], _oku(dosya), kapsam_ozeti, dosya_adi=dosya.filename, esleme=_json("esleme", esleme, dict),
                         santral_esleme=_json("santral_esleme", santral_esleme, dict), yeni_kayit=_json("yeni_kayit", yeni_kayit, list))
    except _HATALAR as e:
        raise _hata(e) from None
