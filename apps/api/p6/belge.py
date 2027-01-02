"""P6 6.9 — DSG uzlaştırma belgesi uçları: önizleme (yazmaz), onay (sürüm), liste, belge ve kıyas. Belge hesabın üzerine yazmaz."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from apps.api.deps import gecerli_kullanici, modul_gerekli, yazma_yetkisi
from apps.api.p6.ortak import aktor, portfoy_ol, uuid_ol
from pvquant.ext.platform import p6_belge as pb
from pvquant.services import p6_belge_service as bs

router = APIRouter()
_HATALAR = (bs.BelgeYetki, bs.BelgeYok, bs.BelgeCakisma, pb.BelgeHatasi)


def _hata(e: Exception) -> HTTPException:
    if isinstance(e, bs.BelgeYetki):
        return HTTPException(403, str(e))
    if isinstance(e, bs.BelgeYok):
        return HTTPException(404, str(e))
    if isinstance(e, bs.BelgeCakisma):
        return HTTPException(409, str(e))
    return HTTPException(422, str(e))


def _json(ad: str, v: str | None) -> dict | None:
    if v in (None, ""):
        return None
    try:
        d = json.loads(v)
    except ValueError:
        raise HTTPException(422, f"{ad} geçerli JSON değil") from None
    if not isinstance(d, dict) or not all(isinstance(k, str) and isinstance(x, str) for k, x in d.items()):
        raise HTTPException(422, f"{ad} biçimi yanlış")
    return d


def _oku(dosya: UploadFile) -> bytes:
    icerik = dosya.file.read(pb.AZAMI_BAYT + 1)
    if len(icerik) > pb.AZAMI_BAYT:
        raise HTTPException(413, f"Dosya en çok {pb.AZAMI_BAYT // (1024 * 1024)} MB olabilir.")
    return icerik


@router.get("/v1/portfoyler/{portfoy_id}/uzlastirma-belgeleri")
def belgeler(portfoy_id: str, donem: str | None = None, claims=Depends(gecerli_kullanici)):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        d = pb.donem_dogrula(donem) if donem else None
        dsg = bs.dsg_portfoyu(claims["tenant_id"], p["id"])
    except _HATALAR as e:
        raise _hata(e) from None
    return {"portfoy": dsg, "belgeler": bs.liste(claims["tenant_id"], p["id"], d), "takvim": pb.bildirim_takvimi(d) if d else None,
            "kalemler": [{"kod": k, "ad": v} for k, v in pb.KALEMLER.items()], "kaynak_turleri": [{"kod": k, "ad": v} for k, v in pb.KAYNAK_AD.items()],
            "roller": list(pb.ROLLER), "isaret": "borç −, alacak +",
            "not": "Belge, hesabın ve sözleşme dağılımının üzerine yazmaz. Kaynak türü beyandır. Sütun eşleme adaydır; resmî biçimle uyumu gerçek örnekle sınanmadı."}


@router.post("/v1/portfoyler/{portfoy_id}/uzlastirma-belgeleri/onizle")
def belge_onizle(portfoy_id: str, dosya: UploadFile = File(...), fatura_donemi: str = Form(...), kaynak_turu: str = Form("diger"), versiyon_donemi: str | None = Form(None),
                 revizyon: str | None = Form(None), esleme: str | None = Form(None), kalem_esleme: str | None = Form(None), ondalik: str | None = Form(None),
                 claims=Depends(yazma_yetkisi())):
    """Önizleme: satır ve belge toplamı doğrulaması, bilinmeyen kalemler, inceleme listesi. Hiçbir şey yazmaz."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return bs.onizle(claims["tenant_id"], p["id"], fatura_donemi, _oku(dosya), dosya_adi=dosya.filename, kaynak_turu=kaynak_turu, versiyon_donemi=versiyon_donemi,
                         revizyon=revizyon, esleme=_json("esleme", esleme), kalem_esleme=_json("kalem_esleme", kalem_esleme), ondalik=ondalik)
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/uzlastirma-belgeleri/onayla")
def belge_onayla(portfoy_id: str, dosya: UploadFile = File(...), fatura_donemi: str = Form(...), kapsam_ozeti: str = Form(...), bilinmeyen_onay: int = Form(0),
                 kaynak_turu: str = Form("diger"), versiyon_donemi: str | None = Form(None), revizyon: str | None = Form(None), esleme: str | None = Form(None),
                 kalem_esleme: str | None = Form(None), ondalik: str | None = Form(None), claims=Depends(yazma_yetkisi()),
                 _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    """Onay: belge yeni sürüm olarak eklenir; eski sürüm ezilmez; aynı dosya ikinci kez yazılmaz."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return bs.onayla(claims["tenant_id"], aktor(claims), p["id"], fatura_donemi, _oku(dosya), kapsam_ozeti, bool(bilinmeyen_onay), dosya_adi=dosya.filename,
                         kaynak_turu=kaynak_turu, versiyon_donemi=versiyon_donemi, revizyon=revizyon, esleme=_json("esleme", esleme),
                         kalem_esleme=_json("kalem_esleme", kalem_esleme), ondalik=ondalik)
    except _HATALAR as e:
        raise _hata(e) from None


@router.get("/v1/portfoyler/{portfoy_id}/uzlastirma-belgeleri/{belge_id}")
def belge(portfoy_id: str, belge_id: str, claims=Depends(gecerli_kullanici)):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        o = bs.getir(claims["tenant_id"], aktor(claims), p["id"], uuid_ol(belge_id, "belge_id"))
    except _HATALAR as e:
        raise _hata(e) from None
    o.pop("_icerik", None)
    return o


@router.get("/v1/portfoyler/{portfoy_id}/uzlastirma-belgeleri/{belge_id}/kiyas")
def belge_kiyas(portfoy_id: str, belge_id: str, claims=Depends(gecerli_kullanici)):
    """Belgedeki, sistemde hesaplanan ve sözleşmeyle dağıtılan tutarlar ayrı; fark = belge − hesap. Aynı dönem, kapsam, birim ve kural yoksa kıyaslanamaz."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return bs.kiyasla(claims["tenant_id"], aktor(claims), p["id"], uuid_ol(belge_id, "belge_id"))
    except _HATALAR as e:
        raise _hata(e) from None
