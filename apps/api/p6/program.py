"""P6 6.2 — portföy KGÜP/EAK uçları. Ekran, kayıt ve dosyalar AYNI çalışma kaydından gelir. Kırpma ya da sınırlama ucu YOKTUR (K-3 beklemede):
KGÜP, EAK'yi aşıyorsa çıktı yalnız engellenir. Piyasa sistemine iletim yoktur; dosya durumu en çok «indirildi» olur."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel

from apps.api.deps import gecerli_kullanici, modul_gerekli, yazma_yetkisi, yonetici_yetkisi
from apps.api.p6.ortak import aktor, gun_ol, portfoy_ol, uuid_ol
from pvquant.ext.platform import p6_program as pp
from pvquant.ext.platform import p6_saatler as ps
from pvquant.services import p6_program_service as svc
from pvquant.services import p6_saat_service as ss

router = APIRouter()
_HATALAR = (svc.ProgramYetki, svc.ProgramYok, pp.ProgramHatasi, pp.ProgramEngeli, ss.SaatHatasi)


def _hata(e: Exception) -> HTTPException:
    if isinstance(e, svc.ProgramYetki):
        return HTTPException(403, str(e))
    if isinstance(e, svc.ProgramYok):
        return HTTPException(404, str(e))
    if isinstance(e, pp.ProgramEngeli):
        return HTTPException(409, str(e))
    return HTTPException(422, str(e))


class ToplulukGovde(BaseModel):
    kod: str
    alt: list[str]


class KayitGovde(BaseModel):
    gun: str | None = None
    topluluk: ToplulukGovde | None = None


class SaatGovde(BaseModel):
    ad: str
    deger: str
    gecerli_bas: str
    kaynak: str
    portfoye_ozel: bool = True


def _oku(dosya: UploadFile) -> bytes:
    icerik = dosya.file.read(pp.AZAMI_BAYT + 1)
    if len(icerik) > pp.AZAMI_BAYT:
        raise HTTPException(413, f"Dosya en çok {pp.AZAMI_BAYT // (1024 * 1024)} MB olabilir.")
    return icerik


def _esleme(v: str | None) -> dict | None:
    if v in (None, ""):
        return None
    try:
        d = json.loads(v)
    except ValueError:
        raise HTTPException(422, "esleme geçerli JSON değil") from None
    if not isinstance(d, dict) or not all(isinstance(k, str) and isinstance(x, str) for k, x in d.items()):
        raise HTTPException(422, "esleme biçimi yanlış")
    return d


@router.get("/v1/portfoyler/{portfoy_id}/kgup-eak")
def kgup_eak(portfoy_id: str, gun: str | None = None, claims=Depends(gecerli_kullanici)):
    """Teslim günü (varsayılan: yarın, Türkiye saati) için güncel hesap, günün kayıtları, bildirilen sürümler ve fark. Hiçbir şey yazmaz."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return svc.ekran(claims["tenant_id"], aktor(claims), p["id"], gun_ol(gun, "gun"))
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/kgup-eak")
def kgup_eak_kaydet(portfoy_id: str, govde: KayitGovde, claims=Depends(yazma_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    """Çalışma sonucunu yeni sürüm olarak kaydeder (yalnız ekleme). Aynı içerik yinelenirse yeni satır açılmaz."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        r = svc.kaydet(claims["tenant_id"], aktor(claims), p["id"], gun_ol(govde.gun, "gun"), govde.topluluk.model_dump() if govde.topluluk else None)
    except _HATALAR as e:
        raise _hata(e) from None
    if not r.get("tekrar"):
        _sonuc_olayi(claims["tenant_id"], p["id"], r["kayit_id"])
    return r


def _sonuc_olayi(tenant_id, portfoy_id, kayit_id) -> None:
    """6.7 bağlıysa «portfoy.sonuc» olayını açık aboneliklerin kuyruğuna koyar (asgari gövde; teslimde yetki yeniden denetlenir). Webhook yoksa ya da
    kesintideyse kayıt etkilenmez."""
    from pvquant.services import p6_ayar
    if "webhook" not in p6_ayar.moduller():
        return
    try:
        from pvquant.services import p6_webhook_service as wh
    except ModuleNotFoundError:
        return
    wh.sonuc_olayi(tenant_id, portfoy_id, kayit_id)


@router.get("/v1/portfoyler/{portfoy_id}/kgup-eak/kayitlar")
def kgup_eak_kayitlar(portfoy_id: str, gun: str | None = None, n: int = 30, claims=Depends(gecerli_kullanici)):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    return {"portfoy_id": p["id"], "kayitlar": svc.kayitlar(claims["tenant_id"], p["id"], gun_ol(gun, "gun"), n),
            "durumlar": {"taslak": "kaydedildi, dosya indirilmedi", pp.DURUM_INDIRILDI: "dosya indirildi; bildirimin kabulü kullanıcının kendi sistemindedir"}}


@router.get("/v1/portfoyler/{portfoy_id}/kgup-eak/kayitlar/{kayit_id}")
def kgup_eak_kayit(portfoy_id: str, kayit_id: str, claims=Depends(gecerli_kullanici)):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return svc.kayit(claims["tenant_id"], p["id"], uuid_ol(kayit_id, "kayit_id"))
    except _HATALAR as e:
        raise _hata(e) from None


@router.get("/v1/portfoyler/{portfoy_id}/kgup-eak/kayitlar/{kayit_id}/dosya")
def kgup_eak_dosya(portfoy_id: str, kayit_id: str, tur: str = "zip", uevcb: str | None = None, kismi: int = 0, claims=Depends(gecerli_kullanici)):
    """Dosya KAYITTAN üretilir. `tur`: zip (birim başına ayrı dizinde KGUP.csv ve EAK.csv + kontrol listesi) | kgup | eak (tek birim; `uevcb` gerekir) |
    calisma_csv | calisma_xlsx | ceyrek_csv (15 dakikalık iç hazırlık) | kontrol. Portföy tamam değilse zip 409; `kismi=1` yalnız tamamlanan birimleri verir."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        d = svc.dosya(claims["tenant_id"], aktor(claims), p["id"], uuid_ol(kayit_id, "kayit_id"), tur, uevcb, bool(kismi))
    except _HATALAR as e:
        raise _hata(e) from None
    return Response(d["icerik"], media_type=d["tur_mime"],
                    headers={"Content-Disposition": f'attachment; filename="{d["ad"]}"', "Cache-Control": "no-store", "X-PVQ-SHA256": d["sha256"], "X-PVQ-Dosya-Durumu": d["durum"]})


@router.post("/v1/portfoyler/{portfoy_id}/kgup-eak/bildirilen/onizle")
def bildirilen_onizle(portfoy_id: str, dosya: UploadFile = File(...), gun: str = Form(...), esleme: str | None = Form(None), uevcb: str | None = Form(None),
                      birim: str | None = Form(None), versiyon: str | None = Form(None), claims=Depends(yazma_yetkisi())):
    """Bildirilen programı içeri alma önizlemesi: biçim, sütun eşleme önerisi, birim ve saat doğrulaması. Hiçbir şey yazmaz."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return svc.bildirilen_onizle(claims["tenant_id"], p["id"], gun_ol(gun, "gun"), _oku(dosya), dosya.filename, _esleme(esleme), uevcb, birim, versiyon)
    except _HATALAR as e:
        raise _hata(e) from None


@router.post("/v1/portfoyler/{portfoy_id}/kgup-eak/bildirilen/onayla")
def bildirilen_onayla(portfoy_id: str, dosya: UploadFile = File(...), gun: str = Form(...), kapsam_ozeti: str = Form(...), esleme: str | None = Form(None),
                      uevcb: str | None = Form(None), birim: str | None = Form(None), versiyon: str | None = Form(None), claims=Depends(yazma_yetkisi()),
                      _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    """Onay: bildirilen program yeni sürüm olarak eklenir; eski sürüm ezilmez. Önizlemedeki `kapsam_ozeti` zorunlu."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return svc.bildirilen_onayla(claims["tenant_id"], aktor(claims), p["id"], gun_ol(gun, "gun"), _oku(dosya), kapsam_ozeti, dosya.filename, _esleme(esleme), uevcb, birim,
                                     versiyon)
    except _HATALAR as e:
        raise _hata(e) from None


@router.get("/v1/portfoyler/{portfoy_id}/kgup-eak/bildirilen")
def bildirilenler(portfoy_id: str, gun: str | None = None, n: int = 30, claims=Depends(gecerli_kullanici)):
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    g = gun_ol(gun, "gun")
    return {"portfoy_id": p["id"], "surumler": svc.bildirilenler(claims["tenant_id"], p["id"], g, n),
            "karsilastirma": svc.karsilastirma(claims["tenant_id"], p["id"], g) if g else None}


@router.get("/v1/portfoyler/{portfoy_id}/bildirim-saatleri")
def bildirim_saatleri(portfoy_id: str, gun: str | None = None, claims=Depends(gecerli_kullanici)):
    """Teslim günü için geçerli son saatler (iki profil), gün içi son an örneği, GÖP ötelemesi ve ayar kayıtları."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    g = gun_ol(gun, "gun") or svc.varsayilan_gun()
    return {**ss.gorunum(claims["tenant_id"], p["id"], g), "kayitlar": ss.kayitlar(claims["tenant_id"], p["id"]), "adlar": list(ps.ADLAR), "profil_adlari": dict(ps.PROFIL_AD)}


@router.post("/v1/portfoyler/{portfoy_id}/bildirim-saatleri")
def bildirim_saati_yaz(portfoy_id: str, govde: SaatGovde, claims=Depends(yonetici_yetkisi())):
    """Yeni tarihli ayar kaydı (yalnız ekleme; yönetici). Eski kayıt değişmez; geçmiş günün geçerli değeri korunur."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return ss.yaz(claims["tenant_id"], aktor(claims), govde.ad, govde.deger, gun_ol(govde.gecerli_bas, "gecerli_bas"), govde.kaynak,
                      p["id"] if govde.portfoye_ozel else None)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from None
    except _HATALAR as e:
        raise _hata(e) from None
