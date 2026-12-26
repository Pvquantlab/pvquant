"""P6 V2 T — iki karar ayarının (T2 engelleme, T3 AC esası) kapsayıcıya geçişi: varsayılan BOŞ (= kapalı), yalnız "1" açar.
docker-compose.yml değeri ana makinenin ortamından alır; ortamda tanımlı değilse boş kalır ve kod kapalı sayar."""
import os
from pathlib import Path

import yaml

from pvquant.services import santral_kunye_service as sk

KOK = Path(__file__).resolve().parents[1]


def test_compose_iki_ayari_varsayilan_bos_gecirir():
    d = yaml.safe_load((KOK / "docker-compose.yml").read_text(encoding="utf-8"))
    api = d["services"]["api"]["environment"]; worker = d["services"]["worker"]["environment"]
    assert api[sk.EAK_KAYNAK_ENGELI_AYARI] == "${PVQ_KGUP_EAK_KAYNAK_ENGELI:-}" and api[sk.AC_ESASI_AYARI] == "${PVQ_KGUP_AC_ESASI:-}"
    assert worker[sk.AC_ESASI_AYARI] == "${PVQ_KGUP_AC_ESASI:-}"          # güç tanımları iki süreçte aynı okunur
    assert sk.EAK_KAYNAK_ENGELI_AYARI not in worker                       # dosya üretimi yalnız api'de


def test_bos_deger_kapali_sayilir(monkeypatch):
    for ad, oku in ((sk.EAK_KAYNAK_ENGELI_AYARI, sk.eak_kaynak_engeli_acik), (sk.AC_ESASI_AYARI, sk.ac_esasi_acik)):
        monkeypatch.setenv(ad, ""); assert oku() is False            # compose'un varsayılanı
        monkeypatch.delenv(ad, raising=False); assert oku() is False
        monkeypatch.setenv(ad, "1"); assert oku() is True
        monkeypatch.delenv(ad, raising=False)
    assert os.environ.get(sk.EAK_KAYNAK_ENGELI_AYARI) is None and os.environ.get(sk.AC_ESASI_AYARI) is None
