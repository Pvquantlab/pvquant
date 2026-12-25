"""P6 6.8 — toplayıcı ↔ santral sahibi erişim izni uçları. Yetki her uçta sunucu tarafında ve her çağrıda yeniden denetlenir (bkz. p6_erisim_service.kapi)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from apps.api.deps import gecerli_kullanici, modul_gerekli, yazma_yetkisi, yonetici_yetkisi
from apps.api.p6.ortak import aktor, gun_ol, portfoy_ol, uuid_ol
from pvquant.ext.platform import p6_erisim as pe
from pvquant.services import p6_ayar
from pvquant.services import p6_erisim_service as es

router = APIRouter()


class ErisimTalebi(BaseModel):
    kaynak_eposta: str
    santral_tanimi: str
    amac: str
    alanlar: list[str]
    gecerli_bas: str
    gecerli_bit: str
    hedef_plant_id: str


class ErisimKarari(BaseModel):
    karar: str
    kaynak_plant_id: str | None = None
    veri_bas: str | None = None
    karar_notu: str | None = None


class ErisimDaraltma(BaseModel):
    alanlar: list[str] | None = None
    gecerli_bit: str | None = None


class KurumKaydi(BaseModel):
    kurum_kaydi: str
    aciklama: str | None = None


def hata(e: Exception) -> HTTPException:
    if isinstance(e, es.ErisimReddi):
        return HTTPException(403, {"kod": e.neden, "mesaj": str(e)})
    if isinstance(e, es.ErisimYok):
        return HTTPException(404, str(e))
    if isinstance(e, es.ErisimDurumHatasi):
        return HTTPException(409, str(e))
    return HTTPException(422, str(e))


_HATALAR = (es.ErisimReddi, es.ErisimYok, es.ErisimDurumHatasi, es.ErisimHatasi)


@router.get("/v1/portfoyler/{portfoy_id}/erisim")
def erisim_giden(portfoy_id: str, claims=Depends(gecerli_kullanici)):
    """Bu portföy için açılan erişim talepleri ve izinler (talep eden kuruluşun görünümü)."""
    p = portfoy_ol(claims["tenant_id"], portfoy_id)
    return {"portfoy_id": p["id"], "kuruluslar_arasi": p6_ayar.kuruluslar_arasi_acik(), "alanlar": [{"kod": a, "ad": pe.ALAN_AD[a]} for a in pe.ALANLAR],
            "azami_gun": pe.AZAMI_GUN, "izinler": es.giden(claims["tenant_id"], p["id"]),
            "not": "Üyelik tek başına okuma hakkı vermez; santral sahibinin onayı, geçerli ve onaylı üyelik, alan kapsamı ve süre birlikte aranır."}


@router.post("/v1/portfoyler/{portfoy_id}/erisim/talepler")
def erisim_talep(portfoy_id: str, p: ErisimTalebi, claims=Depends(yazma_yetkisi()), _kapi=Depends(modul_gerekli("portfoy_dsg", yazma=True))):
    pf = portfoy_ol(claims["tenant_id"], portfoy_id)
    try:
        return es.talep_ac(claims["tenant_id"], aktor(claims), pf["id"], kaynak_eposta=p.kaynak_eposta, santral_tanimi=p.santral_tanimi, amac=p.amac, alanlar=p.alanlar,
                           gecerli_bas=p.gecerli_bas, gecerli_bit=p.gecerli_bit, hedef_plant_id=uuid_ol(p.hedef_plant_id, "hedef_plant_id"))
    except _HATALAR as e:
        raise hata(e) from None


@router.get("/v1/erisim/gelen")
def erisim_gelen(claims=Depends(gecerli_kullanici)):
    """Kuruluşunuza gelen erişim talepleri ve verdiğiniz izinler (santral sahibinin görünümü). Portföy modülü gerekmez."""
    return {"kuruluslar_arasi": p6_ayar.kuruluslar_arasi_acik(), "izinler": es.gelen(claims["tenant_id"]), "yonetici": claims.get("role") == "admin",
            "not": "Onay yalnız PVQuant içindeki veri okumayı açar; kurum sistemlerindeki (EPYS, TPYS) yetki kaydı ayrıdır ve burada görülmez."}


@router.post("/v1/erisim/{izin_id}/karar")
def erisim_karar(izin_id: str, p: ErisimKarari, claims=Depends(yonetici_yetkisi())):
    uuid_ol(izin_id, "izin_id")
    try:
        return es.karar_ver(claims["tenant_id"], aktor(claims), izin_id, p.karar, kaynak_plant_id=(uuid_ol(p.kaynak_plant_id, "kaynak_plant_id") if p.kaynak_plant_id else None),
                            veri_bas=p.veri_bas, not_=p.karar_notu)
    except _HATALAR as e:
        raise hata(e) from None


@router.post("/v1/erisim/{izin_id}/geri-cek")
def erisim_geri_cek(izin_id: str, claims=Depends(yazma_yetkisi())):
    uuid_ol(izin_id, "izin_id")
    try:
        return es.geri_cek(claims["tenant_id"], aktor(claims), izin_id)
    except _HATALAR as e:
        raise hata(e) from None


@router.post("/v1/erisim/{izin_id}/iptal")
def erisim_iptal(izin_id: str, claims=Depends(yonetici_yetkisi())):
    uuid_ol(izin_id, "izin_id")
    try:
        return es.iptal_et(claims["tenant_id"], aktor(claims), izin_id)
    except _HATALAR as e:
        raise hata(e) from None


@router.post("/v1/erisim/{izin_id}/daralt")
def erisim_daralt(izin_id: str, p: ErisimDaraltma, claims=Depends(yonetici_yetkisi())):
    uuid_ol(izin_id, "izin_id")
    try:
        return es.daralt(claims["tenant_id"], aktor(claims), izin_id, alanlar=p.alanlar, gecerli_bit=p.gecerli_bit)
    except _HATALAR as e:
        raise hata(e) from None


@router.post("/v1/erisim/{izin_id}/kurum-kaydi")
def erisim_kurum_kaydi(izin_id: str, p: KurumKaydi, claims=Depends(yazma_yetkisi())):
    uuid_ol(izin_id, "izin_id")
    try:
        return es.kurum_kaydi_yaz(claims["tenant_id"], aktor(claims), izin_id, p.kurum_kaydi, p.aciklama)
    except _HATALAR as e:
        raise hata(e) from None


@router.get("/v1/erisim/{izin_id}/gecmis")
def erisim_gecmis(izin_id: str, n: int = 100, claims=Depends(gecerli_kullanici)):
    uuid_ol(izin_id, "izin_id")
    try:
        return {"izin_id": izin_id, "kayitlar": es.gecmis(claims["tenant_id"], izin_id, n)}
    except _HATALAR as e:
        raise hata(e) from None


@router.get("/v1/erisim/{izin_id}/veri")
def erisim_veri(izin_id: str, alan: str, bas: str | None = None, bit: str | None = None, fmt: str = "json", claims=Depends(gecerli_kullanici)):
    """Onaylı izinle santral sahibinin verisi (tek santral, tek alan). `fmt=csv` indirmedir; aynı adres iptal ya da süre bitiminden sonra 403 döner."""
    uuid_ol(izin_id, "izin_id")
    if fmt not in ("json", "csv"):
        raise HTTPException(422, "fmt json ya da csv olmalı")
    gun_ol(bas, "bas"); gun_ol(bit, "bit")
    try:
        v = es.oku(claims["tenant_id"], aktor(claims), izin_id, alan, bas, bit, eylem=("indirme" if fmt == "csv" else "okuma"))
    except _HATALAR as e:
        raise hata(e) from None
    if fmt == "csv":
        return Response(es.csv_yaz(v), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="erisim_{alan}_{izin_id[:8]}.csv"', "Cache-Control": "no-store"})
    return v
