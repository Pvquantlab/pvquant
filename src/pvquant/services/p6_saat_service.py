"""P6 V2 — tarihli bildirim saatleri kaydı (6.2 ve 6.6 ortak). Kayıtlar YALNIZ EKLENİR; geçmiş bir günün geçerli değeri sonradan değişmez (yeni kayıt yeni
`gecerli_bas` ile eklenir). Aday şema kurulu değilse ya da kayıt yoksa varsayılanlar geçerlidir (kural sicili ve ürün varsayılanı)."""
from __future__ import annotations

from datetime import date

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_saatler as ps


class SaatHatasi(ValueError):
    pass


def kayitlar(tenant_id, portfoy_id: str | None = None) -> list[dict]:
    """Kuruluşun ayar kayıtları (portföye özel olanlar dâhil). Şema yoksa boş liste: varsayılanlar kullanılır."""
    try:
        with tenant_baglami(tenant_id) as s:
            rows = s.execute(text("SELECT id, portfoy_id, ad, deger, gecerli_bas, kaynak, olusturma_zamani FROM p6_bildirim_ayar "
                                  "WHERE portfoy_id IS NULL OR CAST(:p AS uuid) IS NULL OR portfoy_id = CAST(:p AS uuid) ORDER BY olusturma_zamani"),
                             {"p": str(portfoy_id) if portfoy_id else None}).mappings().all()
    except DBAPIError:
        return []
    return [{"id": str(r["id"]), "portfoy_id": str(r["portfoy_id"]) if r["portfoy_id"] else None, "ad": r["ad"], "deger": r["deger"], "gecerli_bas": r["gecerli_bas"].isoformat(),
             "kaynak": r["kaynak"], "olusturma_zamani": r["olusturma_zamani"].isoformat()} for r in rows]


def yaz(tenant_id, aktor: dict, ad: str, deger, gecerli_bas: date, kaynak: str, portfoy_id: str | None = None) -> dict:
    """Yeni tarihli ayar kaydı (yalnız yönetici). Kaynak (duyuru, karar, sözleşme adı) zorunludur."""
    if (aktor or {}).get("role") != "admin":
        raise PermissionError("Bildirim saatlerini yalnız yönetici değiştirir.")
    try:
        d = ps.ayar_dogrula(ad, deger, gecerli_bas)
    except ps.AyarHatasi as e:
        raise SaatHatasi(str(e)) from None
    k = (kaynak or "").strip()
    if len(k) < 5 or len(k) > 200:
        raise SaatHatasi("Kaynak (duyuru ya da karar adı) 5–200 karakter olmalı.")
    if "http://" in k or "https://" in k:
        raise SaatHatasi("Kaynak alanına bağlantı yazılmaz; duyurunun adını ve tarihini yazın.")
    with tenant_baglami(tenant_id, aktor.get("sub")) as s:
        r = s.execute(text("INSERT INTO p6_bildirim_ayar(tenant_id, portfoy_id, ad, deger, gecerli_bas, kaynak, olusturan_id) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), :ad, :d, :g, :k, "
                           "CAST(:a AS uuid)) RETURNING id"),
                      {"t": str(tenant_id), "p": str(portfoy_id) if portfoy_id else None, "ad": ad, "d": d, "g": gecerli_bas, "k": k, "a": str(aktor["sub"])}).scalar()
    return {"id": str(r), "ad": ad, "deger": d, "gecerli_bas": gecerli_bas.isoformat(), "kaynak": k, "portfoy_id": str(portfoy_id) if portfoy_id else None}


def gorunum(tenant_id, portfoy_id: str, teslim_gunu: date) -> dict:
    """Teslim günü için geçerli saatler (iki profil), gün içi örneği ve GÖP ötelemesi."""
    from datetime import datetime
    ks = kayitlar(tenant_id, portfoy_id)
    secili = ps.son_saat(teslim_gunu, None, ks, portfoy_id)
    return {"teslim_gunu": teslim_gunu.isoformat(), "secili": secili,
            "profiller": {p: ps.son_saat(teslim_gunu, p, ks, portfoy_id) for p in ps.PROFILLER},
            "gun_ici_ornek": ps.gun_ici_son_an(datetime.combine(teslim_gunu, datetime.min.time(), ps.IST).replace(hour=12), ks, portfoy_id),
            "gop_oteleme": ps.gop_oteleme(teslim_gunu, ks, portfoy_id),
            "ayarlar": {ad: ps.ayar(ad, teslim_gunu, ks, portfoy_id) for ad in ps.ADLAR}, "kayit_sayisi": len(ks),
            "not": "Saatler geçerlilik tarihli ayardan okunur; ayar kaydı yoksa kural sicili ve ürün varsayılanı geçerlidir."}
