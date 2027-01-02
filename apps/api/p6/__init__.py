"""P6 V2 (22.12.2026) — portföy/toplayıcı paketi 6.1–6.10 uçları. VARSAYILAN KAPALI: `PVQ_P6=1` değilse `bagla` hiçbir uç eklemez; uç envanteri,
tek santral akışı ve portföysüz kuruluş tabandaki gibidir. Modül dosyası yoksa (yaması uygulanmamışsa) ya da `PVQ_P6_MODULLER` dışındaysa o modül bağlanmaz."""
from __future__ import annotations

import importlib

from fastapi import APIRouter, Depends

from apps.api.deps import gecerli_kullanici
from pvquant.services import p6_ayar

SURUM = "p6-v2-1"


def modul_routerlari() -> list[tuple[str, APIRouter]]:
    out = []
    for m in p6_ayar.moduller():
        ad = f"apps.api.p6.{m}"
        try:
            mod = importlib.import_module(ad)
        except ModuleNotFoundError as e:
            if e.name != ad:      # modülün kendi eksik bağımlılığı gizlenmez
                raise
            continue
        out.append((m, mod.router))
    return out


def router_kur() -> APIRouter:
    r = APIRouter()
    bagli = modul_routerlari()

    @r.get("/v1/p6/durum")
    def p6_durum(claims=Depends(gecerli_kullanici)):
        """P6 kurulum durumu: etkin modüller ve varsayılan-kapalı ayarlar. Kiracı verisi içermez."""
        d = p6_ayar.durum()
        kodlar = {m for m, _ in bagli}
        return {**d, "surum": SURUM, "moduller": [x for x in d["moduller"] if x["kod"] in kodlar], "rol": claims.get("role")}

    for _, alt in bagli:
        r.include_router(alt)
    return r


def bagla(app) -> bool:
    """P6 uçlarını uygulamaya bağlar; ayar kapalıysa hiçbir şey yapmaz. Döner: bağlandı mı."""
    if not p6_ayar.p6_acik():
        return False
    app.include_router(router_kur())
    return True
