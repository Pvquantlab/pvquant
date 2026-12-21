"""T5 — DENEY YOLU SINIRI: değerlendirme kodu (services/degerlendirme) ürünün tahmin / istek zincirine sızmaz ve hiçbir şey yazmaz.

1. Depoda `pvquant.services.degerlendirme` paketini içe aktarabilen yalnız üç yer vardır: paketin kendisi, Mod C yönetim servisi (salt okunur
   yönetici ekranı; istek anında yükler) ve tek komut betiği. Tahmin zinciri, işçi, API ana modülü ve öbür servisler içe AKTARAMAZ.
2. API ana modülü ve işçi, yönetim servisini modül düzeyinde yüklemez (pahalı hesap normal istek / tahmin zincirine girmez).
3. Deney yolunda ve yönetim katmanında yazan SQL, ağ istemcisi, ortam / ayar değişikliği yoktur.
4. Yönetim yönlendiricisinde yalnız GET vardır."""
from __future__ import annotations

import ast
import re
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
PAKET = KOK / "src" / "pvquant" / "services" / "degerlendirme"
IZINLI = {"src/pvquant/services/mod_c_yonetim_service.py", "scripts/t5_degerlendir.py"}
HEDEF = "pvquant.services.degerlendirme"


def _kaynaklar():
    for kok in ("src", "apps", "scripts"):
        for p in sorted((KOK / kok).rglob("*.py")):
            yield p


def _ice_aktarimlar(yol: Path, modul_duzeyi: bool = False) -> set[str]:
    agac = ast.parse(yol.read_text(encoding="utf-8"), filename=str(yol))
    dugumler = agac.body if modul_duzeyi else list(ast.walk(agac))
    out: set[str] = set()
    for d in dugumler:
        if isinstance(d, ast.Import):
            out.update(a.name for a in d.names)
        elif isinstance(d, ast.ImportFrom) and d.module:
            out.add(d.module)
            out.update(f"{d.module}.{a.name}" for a in d.names)
    return out


def test_deney_yolunu_yalniz_izinli_uc_yer_ice_aktarir():
    ihlal = []
    for p in _kaynaklar():
        goreli = p.relative_to(KOK).as_posix()
        if PAKET in p.parents or goreli in IZINLI:
            continue
        if any(x == HEDEF or x.startswith(HEDEF + ".") for x in _ice_aktarimlar(p)):
            ihlal.append(goreli)
    assert ihlal == [], f"deney yolu ürün zincirine sızdı: {ihlal}"


def test_tahmin_zinciri_ve_api_ana_modulu_yonetim_servisini_modul_duzeyinde_yuklemez():
    yonetim = "pvquant.services.mod_c_yonetim_service"
    for goreli in ("apps/api/main.py", "apps/api/mod_c_yonetim.py", "apps/worker/main.py", "src/pvquant/services/forecast_service.py"):
        ust = _ice_aktarimlar(KOK / goreli, modul_duzeyi=True)
        assert not any(x == yonetim or x.endswith(".mod_c_yonetim_service") or x.startswith(HEDEF) for x in ust), goreli
    for goreli in ("apps/worker/main.py", "src/pvquant/services/forecast_service.py", "src/pvquant/services/golge_service.py", "src/pvquant/services/calib_service.py"):
        hepsi = _ice_aktarimlar(KOK / goreli)
        assert not any("mod_c_yonetim" in x or x.startswith(HEDEF) for x in hepsi), f"{goreli}: tahmin / kalibrasyon zinciri yönetim ya da deney kodunu çağırmamalı"
    # yönetim servisi deney paketini yalnız işlev içinde (istek anında) yükler
    assert not any(x.startswith(HEDEF) for x in _ice_aktarimlar(KOK / "src/pvquant/services/mod_c_yonetim_service.py", modul_duzeyi=True))


def test_deney_yolu_ve_yonetim_katmani_yazmaz_aga_cikmaz_ayar_degistirmez():
    yazan_sql = re.compile(r"\b(INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|ALTER\s+TABLE|DROP\s+TABLE|TRUNCATE|CREATE\s+TABLE)\b", re.IGNORECASE)
    yasak_modul = {"requests", "httpx", "urllib.request", "aiohttp", "socket", "smtplib", "subprocess"}
    dosyalar = [*sorted(PAKET.glob("*.py")), KOK / "src/pvquant/services/mod_c_yonetim_service.py", KOK / "apps/api/mod_c_yonetim.py", KOK / "scripts/t5_degerlendir.py"]
    assert len(dosyalar) >= 14
    for p in dosyalar:
        metin = p.read_text(encoding="utf-8")
        assert not yazan_sql.search(metin), f"{p.name}: yazan SQL"
        assert not (_ice_aktarimlar(p) & yasak_modul), f"{p.name}: ağ / süreç modülü"
        for desen in ("os.environ[", "os.putenv", "setattr(get_settings", "bakim_baglami", ".commit(", "onay_yaz(", "sampiyonu_geri_al(", "kalibre_et("):
            assert desen not in metin, f"{p.name}: «{desen}»"


def test_yonetim_yonlendiricisinde_yalniz_get_var():
    agac = ast.parse((KOK / "apps/api/mod_c_yonetim.py").read_text(encoding="utf-8"))
    yontemler = [d.func.attr for d in ast.walk(agac) if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                 and isinstance(d.func.value, ast.Name) and d.func.value.id == "mod_c_yonetim"]
    assert yontemler == ["get", "get", "get"], yontemler
    ana = (KOK / "apps/api/main.py").read_text(encoding="utf-8")
    assert ana.count("app.include_router(_mod_c_yonetim)") == 1
