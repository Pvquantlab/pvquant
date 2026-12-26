"""P6 6.10 — ölçek ve önbellek durumu. Yalnız yöneticiye; kiracı verisi, anahtar içeriği ya da saklanan sonuç DÖNMEZ (yalnız sayaçlar ve sınırlar)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from apps.api.deps import yonetici_yetkisi
from pvquant.services import p6_onbellek

router = APIRouter()


@router.get("/v1/p6/olcek")
def p6_olcek(claims=Depends(yonetici_yetkisi())):
    """Süreç içi portföy sonuç önbelleğinin sayaçları (isabet, ıska, atlanan, yazılan), kayıt sayısı ve sınırları. Sayaçlar süreç genelidir; kuruluşa özgü değildir."""
    return {"onbellek": {"sayac": dict(p6_onbellek.SAYAC), "kayit": p6_onbellek.boyut(), "azami_kayit": p6_onbellek.AZAMI_KAYIT, "varsayilan_omur_sn": p6_onbellek.VARSAYILAN_TTL_SN,
                         "anahtar_parcalari": list(p6_onbellek.ZORUNLU)},
            "not": "Anahtar; kuruluş, yetki kapsamı, üyelik, zaman, tam kural kimliği, sicil özeti, ön hesap durumu ve veri sürümüne bağlıdır. Parçalardan biri eksikse "
                   "sonuç saklanmaz ve okunmaz. Önbellek yetki denetiminin yerine geçmez."}
