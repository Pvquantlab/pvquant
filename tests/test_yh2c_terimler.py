"""Dalga 2-C (YH-046, YH-023; 27.12.2026) — sunucunun GÖRÜNEN metinlerinde mevzuat terimleri: kodlar ve alan adları değişmez. SAF.

«TPYS kabulü» → «TEİAŞ teyidi» (program bildiriminin sonucu); saha bileşeni «saha veri toplayıcısı» («toplayıcı» tek başına piyasa aktörüdür).
«KGÜP sapma tutarı» adı kalır; kısaltma «(KÜPST)» kalem adında zaten yazar. Dosya biçimi kabulü (P6 etiketi) ayrı kavramdır, değişmedi."""
from __future__ import annotations

import ast
import inspect

from pvquant.services import durum_sozlugu as ds


def test_program_adiminda_teias_teyidi_kod_ayni():
    k = ds.kgup_durumu(True, "2026-12-27T12:00:00Z", 2, None, None)
    kabul = k["adimlar"]["kabul"]
    assert k["dogrulanmayan"] == ["kabul"], "adım anahtarı sözleşmedir"
    assert kabul["durum"] == "dogrulanamadi" and kabul["neden"] == "TEİAŞ teyidi PVQuant'tan doğrulanamaz"
    assert "TPYS kabulü" not in kabul["neden"]


def _gorunen_dizgiler(mod) -> list[str]:
    """Modüldeki dizgi sabitleri; belge dizgileri (modül, sınıf, işlev) hariç — onlar ekranda görünmez."""
    agac = ast.parse(inspect.getsource(mod))
    belge = set()
    for d in ast.walk(agac):
        if isinstance(d, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and d.body and isinstance(d.body[0], ast.Expr) \
                and isinstance(d.body[0].value, ast.Constant) and isinstance(d.body[0].value.value, str):
            belge.add(id(d.body[0].value))
    return [d.value for d in ast.walk(agac) if isinstance(d, ast.Constant) and isinstance(d.value, str) and id(d) not in belge]


def test_gorunen_metinlerde_tpys_kabulu_kalmadi_alan_adlari_ayni():
    from pvquant.services import (
        dengesizlik_service,
        genel_bakis_service,
        hizmet_sagligi_service,
        kgup_arsiv_service,
        portfoy_service,
    )
    for mod, yeni in ((hizmet_sagligi_service, "TEİAŞ teyidi ve EPİAŞ uzlaştırma durumu doğrulanamaz."), (kgup_arsiv_service, "müşteri beyanı; TEİAŞ teyidi doğrulanmadı"),
                      (dengesizlik_service, "(TEİAŞ teyidi doğrulanmaz); oneri =")):
        assert any(yeni in d for d in _gorunen_dizgiler(mod)), mod.__name__
    for mod in (ds, hizmet_sagligi_service, kgup_arsiv_service, dengesizlik_service, genel_bakis_service, portfoy_service):
        assert not [d for d in _gorunen_dizgiler(mod) if "TPYS kabulü" in d], f"{mod.__name__}: görünen dizgide «TPYS kabulü» kaldı"
    # sözleşme: adım anahtarı `kabul` ve durum kodu aynı
    assert '"kabul": _sonuc(Durum.DOGRULANAMADI' in inspect.getsource(ds.kgup_durumu)


def test_saha_bileseni_saha_veri_toplayicisi():
    from pvquant.services import edge_service, veri_yolu_service, yetki_service
    assert '"Özel entegrasyon ve saha veri toplayıcısı"' in inspect.getsource(yetki_service)
    assert 'or "saha veri toplayıcısı"' in inspect.getsource(edge_service)
    assert "veri, saha veri toplayıcısından alınıyor (sunucu çekişi değil)" in inspect.getsource(veri_yolu_service)


def test_kapsam_disi_olanlar_degismedi():
    """Dosya biçimi kabulü (P6, kapalı özellik) ayrı kavram; «Dengesizlik kaybı» kalem adı ve KÜPST kısaltması pilot sonrası."""
    from pvquant.ext.platform import p6_program
    from pvquant.services import finansal_etki_service
    assert p6_program.ETIKET_KURUM == "Resmî şablona uygun, TPYS kabulü denenmedi"
    fe = inspect.getsource(finansal_etki_service)
    assert '"KGÜP sapma tutarı (KÜPST)"' in fe and '"Dengesizlik kaybı (referansa göre)"' in fe
