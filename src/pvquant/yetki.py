"""Rapor Faz 0, karar R4 (29.12.2026) — finansal tutarı (TL) kimin gördüğü TEK yerde.

Yönetici ve Editör görür; İzleyici ne ekranda ne indirilen dosyada ne e-postada görür. API kapısı (`apps/api/deps.tl_gorur`, `tl_yetkisi`)
ve servisler (zamanlanmış gönderimin alıcı ayrımı) bu modülü okur; rol listesi başka yerde yinelenmez."""
TL_ROLLERI = ("editor", "admin")


def tl_rolu(rol: str | None) -> bool:
    return rol in TL_ROLLERI
