"""07.12.2026 İ-6 — istek kapsamlı tekilleme: kapsam dışında önbellek yok; kapsamda aynı anahtar bir kez okunur ve KOPYA döner;
farklı kiracı/santral/pencere ayrı anahtar; kapsam çıkışında silinir; iç içe kapsam dıştakine aittir; tahmin_oku/girdiler sarmalı korunur."""
from __future__ import annotations

import pandas as pd

from pvquant.services import istek_onbellegi as io


def _sayacli():
    say = {"n": 0}
    @io.tekille("t", lambda tenant, plant, a, b: (str(tenant), str(plant), str(a), str(b)))
    def oku(tenant, plant, a, b):
        say["n"] += 1
        return pd.DataFrame({"x": [say["n"]]}), {"k": say["n"]}
    return oku, say


def test_kapsam_disinda_onbellek_yok():
    oku, say = _sayacli()
    assert not io.etkin()
    oku("t1", "p1", 1, 2); oku("t1", "p1", 1, 2)
    assert say["n"] == 2


def test_kapsamda_tekil_okuma_ve_kopya():
    oku, say = _sayacli()
    with io.kapsam():
        assert io.etkin()
        a = oku("t1", "p1", 1, 2); b = oku("t1", "p1", 1, 2)
        assert say["n"] == 1 and a[0].equals(b[0]) and a[0] is not b[0] and a[1] == b[1] and a[1] is not b[1]
        b[0].loc[0, "x"] = 999; b[1]["k"] = 999   # çağıran değiştirse de önbellek bozulmaz
        c = oku("t1", "p1", 1, 2)
        assert say["n"] == 1 and int(c[0].loc[0, "x"]) == 1 and c[1]["k"] == 1
        # farklı kiracı / santral / pencere → ayrı okuma (kiracılar arası paylaşım yok)
        oku("t2", "p1", 1, 2); oku("t1", "p2", 1, 2); oku("t1", "p1", 1, 3)
        assert say["n"] == 4
    assert not io.etkin()
    oku("t1", "p1", 1, 2)
    assert say["n"] == 5   # kapsam bitti → yeniden okundu (istekler arası taşıma yok)


def test_ic_ice_kapsam_ve_kapsamli_dekorator():
    oku, say = _sayacli()
    @io.kapsamli
    def giris():
        oku("t", "p", 0, 1)
        with io.kapsam():   # iç kapsam dıştakini kullanır, çıkışta silmez
            oku("t", "p", 0, 1)
        oku("t", "p", 0, 1)
        return io.etkin()
    assert giris() is True and say["n"] == 1 and not io.etkin()


def test_sarmalanan_fonksiyonlar():
    from pvquant.services import bagimsiz_dogrulama_service as bd, dengesizlik_service as ds, finansal_etki_service as fe
    for f in (bd.tahmin_oku, fe.girdiler, ds._girdiler):
        assert hasattr(f, "__wrapped__")
