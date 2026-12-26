"""T5-I (21.12.2026) — Mod C yönetim ekranının SALT OKUNUR uçları.

Yalnız GET. Yazma ucu, bayrak değiştiren uç, onay yazan uç YOKTUR (aktivasyon sahibin ayrı kararıdır; mevcut komut satırı yolu değişmedi).
Yetki: uygulamanın MEVCUT yönetici kuralı (`yonetici_yetkisi`: admin ∧ görüntüleme oturumu değil). Santral erişimi: mevcut kiracı kuralı
(`plant_service.getir` kiracı bağlamında; başka kuruluşun santrali «yok» gibidir → 404, var/yok bilgisi sızmaz).
Hesap servisi yalnız istek anında yüklenir; tahmin zinciri bu modülü çağırmaz."""
from __future__ import annotations

import uuid as _uuid_mod

from fastapi import APIRouter, Depends, HTTPException, Response

from apps.api.deps import yonetici_yetkisi
from pvquant.services import plant_service

mod_c_yonetim = APIRouter(prefix="/v1/plants", tags=["Mod C yönetimi (salt okunur)"])


def _santral(claims: dict, plant_id: str) -> dict:
    try:
        pid = str(_uuid_mod.UUID(str(plant_id)))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(422, "santral kimliği geçersiz")
    row = plant_service.getir(claims["tenant_id"], pid)
    if row is None:
        raise HTTPException(404, "santral bulunamadı")
    return row


def _durum(claims: dict, plant_id: str) -> dict:
    from pvquant.services import mod_c_yonetim_service as svc   # istek anında; içe aktarma zinciri tahmin yoluna taşınmaz
    return svc.yonetim_durumu(claims["tenant_id"], _santral(claims, plant_id))


def _onbelleksiz(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"   # yönetici görünümü ara belleklerde kalmaz (hesap değişiminde eski yanıt gösterilmez)


@mod_c_yonetim.get("/{plant_id}/mod-c/yonetim")
def yonetim_durumu(plant_id: str, response: Response, claims=Depends(yonetici_yetkisi())):
    """Ekranın tek yanıtı: sunulan mod, gölge, kanıt, metrikler, finansal fark, model, kalibrasyon bağı, engeller, ön kontrol, dönüş provası."""
    _onbelleksiz(response)
    return _durum(claims, plant_id)


@mod_c_yonetim.get("/{plant_id}/mod-c/on-kontrol")
def on_kontrol(plant_id: str, response: Response, claims=Depends(yonetici_yetkisi())):
    """Aktivasyon ön kontrolü (salt okunur). `izin` her zaman false: ön kontrol, çalışma zamanı kararı ve sahip onayı ayrı şeylerdir."""
    _onbelleksiz(response)
    d = _durum(claims, plant_id)
    return {"surum": d["surum"], "salt_okunur": True, "zaman": d["zaman"], "santral": d["santral"], "on_kontrol": d["on_kontrol"],
            "engeller": d["engeller"], "bekci_on_hukmu": d["bekci_on_hukmu"], "aktivasyon": d["aktivasyon"]}


@mod_c_yonetim.get("/{plant_id}/mod-c/donus-provasi")
def donus_provasi(plant_id: str, response: Response, claims=Depends(yonetici_yetkisi())):
    """B'ye dönüş provası (salt okunur): hiçbir ayar değişmeden «şu olsaydı müşteriye hangi mod giderdi» sorusunun mevcut karar işleviyle yanıtı."""
    _onbelleksiz(response)
    d = _durum(claims, plant_id)
    return {"surum": d["surum"], "salt_okunur": True, "zaman": d["zaman"], "santral": d["santral"], "donus_provasi": d["donus_provasi"],
            "sunulan": d["sunulan"], "bekci_on_hukmu": d["bekci_on_hukmu"]}
