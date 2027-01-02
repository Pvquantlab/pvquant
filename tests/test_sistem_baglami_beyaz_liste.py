"""Sıra 06 (01.01.2027) — `sistem_baglami()` beyaz listesi (bekçi; DB'siz).

`sistem_baglami()` kiracı bağlamı KURMAZ: oturum pvq_api rolüyle (BYPASSRLS) açılır, satır düzeyi güvenlik devre dışıdır ve kiracı süzgeci
yalnız sorgunun kendi WHERE koşuluna kalır. `pvquant/db.py` bu yüzden «başka yerde çağırmak yasak» der; o cümle bugüne dek yalnız yorumdu.
Bu test yasağı zorlar: bağlamı AÇABİLEN dosyalar aşağıdaki listeyle sabittir.

- Listede OLMAYAN bir dosya `sistem_baglami` adını kullanırsa test kırmızıdır. Önce kiracı bağlamı (`tenant_baglami`) denenir; gerçekten
  kiracısız bir iş ise dosya `GEREKCELI` sözlüğüne GEREKÇESİYLE eklenir (gözden geçirenin göreceği tek satır).
- Listedeki bir dosya artık kullanmıyorsa da kırmızıdır: liste yalnız daralır, kendiliğinden genişlemez.
- RLS'i aşan öteki giriş noktaları (`SessionLocal`, `bakim_baglami`, `platform_baglami`) aynı biçimde kilitlidir.

Ad, kaynak KODUNDA aranır (tokenize: NAME); yorum ve belge dizgisindeki anılar sayılmaz. Kapsam: src/, apps/, scripts/, ops/, alembic/.
"""
from __future__ import annotations

import tokenize
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
DIZINLER = ("src", "apps", "scripts", "ops", "alembic")
TANIM = "src/pvquant/db.py"   # bağlamların tanımlandığı dosya

# 01.01.2027 anlık görüntüsü: bu tarihte bağlamı ZATEN kullanan dosyalar. Liste o kullanımları tek tek onaylamaz (gerekçeleri kendi
# dosyalarındadır); yalnız kümenin sessizce büyümesini engeller. Bir dosya kullanmayı bırakınca buradan da çıkarılır.
DEVRALINAN = frozenset({
    "apps/api/main.py", "apps/worker/main.py",
    "src/pvquant/io/acik_nwp.py",
    "src/pvquant/services/api_anahtar_service.py", "src/pvquant/services/auth_service.py", "src/pvquant/services/basvuru_service.py",
    "src/pvquant/services/bulut_cekis_service.py", "src/pvquant/services/bulut_kimlik_service.py", "src/pvquant/services/bulut_oauth_service.py",
    "src/pvquant/services/damga_service.py", "src/pvquant/services/denetim_service.py", "src/pvquant/services/dogrulama_service.py",
    "src/pvquant/services/edge_service.py", "src/pvquant/services/finansal_etki_service.py", "src/pvquant/services/golge_service.py",
    "src/pvquant/services/hizmet_uyari_service.py", "src/pvquant/services/iki_adim_service.py", "src/pvquant/services/isler_service.py",
    "src/pvquant/services/kanit_service.py", "src/pvquant/services/kaynak_service.py", "src/pvquant/services/kgup_arsiv_service.py",
    "src/pvquant/services/kirlenme_service.py", "src/pvquant/services/kullanim_service.py", "src/pvquant/services/kur_service.py",
    "src/pvquant/services/kural_sicili_service.py", "src/pvquant/services/kurulus_service.py", "src/pvquant/services/mod_c_izleme_service.py",
    "src/pvquant/services/paylasim_service.py", "src/pvquant/services/piyasa_service.py", "src/pvquant/services/platform_service.py",
    "src/pvquant/services/portfoy_alan_service.py", "src/pvquant/services/sistem_service.py", "src/pvquant/services/sureklilik_service.py",
    "src/pvquant/services/veri_yolu_service.py", "src/pvquant/services/yanit_isitici.py", "src/pvquant/services/yekdem_service.py",
    "src/pvquant/services/yeniden_kurma_service.py",
    # elle koşulan bakım / deney betikleri
    "scripts/dev_skill_backtest.py", "scripts/faz1_solentegre_simulasyon.py", "scripts/g3_sapma_deneyi.py", "scripts/g5_yeniden_kurulabilirlik.py",
    "scripts/golge_kanit_topla.py", "scripts/kalibrasyon_kos.py", "scripts/karne_yeniden_hesapla.py", "scripts/mod_c_aktivasyon.py",
    "scripts/onboarding_prova.py", "scripts/p6_olcek_olc.py", "scripts/sifre_sifirla.py", "scripts/sirlari_kasaya_tasi.py", "scripts/smoke.py",
})

# 01.01.2027'den SONRA eklenen her dosya: dosya → neden kiracı bağlamı yetmiyor (gözden geçirenin okuyacağı tek satır)
GEREKCELI = {
    "src/pvquant/services/kvkk_service.py": (
        "Sıra 06 anonimleştirme: grup üyeliği silme (pvq_app'te DELETE yok) ve kvkk_kisi_maskele işlevi (EXECUTE yalnız pvq_api) kiracı "
        "bağlamından çağrılamaz; tek işlemde koşması gerekir. Kullanıcı önce kiracı süzgeciyle doğrulanır; müşteri yolu kiracının dışına "
        "yazmaz, kiracı dışı maskeleme yalnız platform ucundadır (O1, 02.01.2027). Dışa aktarma ve onay kiracı bağlamındadır."),
}
SISTEM_BAGLAMI_IZINLI = {**dict.fromkeys(DEVRALINAN, "01.01.2027 öncesinden devralındı"), **GEREKCELI}

# RLS'i aşan öteki giriş noktaları (tanım dosyası hariç)
OTEKI_IZINLI = {
    "SessionLocal": {"src/pvquant/services/nabiz_bekcisi_service.py"},
    "bakim_baglami": set(),                                              # üretim kodu çağırmaz (db.py: göç, bakım betiği ve test temizliği içindir)
    "platform_baglami": {"src/pvquant/services/hizmet_sagligi_service.py", "src/pvquant/services/kullanim_service.py",
                         "src/pvquant/services/platform_service.py", "src/pvquant/services/sistem_service.py", "apps/api/yonetim.py",
                         "apps/worker/main.py"},
}


def _adlar(yol: Path) -> set[str]:
    with open(yol, "rb") as f:
        return {t.string for t in tokenize.tokenize(f.readline) if t.type == tokenize.NAME}


def _kullananlar() -> dict[str, set[str]]:
    aranan = ("sistem_baglami", *OTEKI_IZINLI)
    out: dict[str, set[str]] = {a: set() for a in aranan}
    for d in DIZINLER:
        kok = KOK / d
        if not kok.is_dir():
            continue
        for yol in sorted(kok.rglob("*.py")):
            goreli = yol.relative_to(KOK).as_posix()
            if goreli == TANIM:
                continue
            adlar = _adlar(yol)
            for a in aranan:
                if a in adlar:
                    out[a].add(goreli)
    return out


def test_sistem_baglami_yalniz_izinli_dosyalarda():
    kullanan = _kullananlar()["sistem_baglami"]
    izinsiz = sorted(kullanan - set(SISTEM_BAGLAMI_IZINLI))
    assert not izinsiz, (
        f"sistem_baglami() izinli olmayan dosyada kullanılıyor: {izinsiz}. Kiracı verisi için tenant_baglami() kullanın; iş gerçekten kiracısızsa "
        "dosyayı tests/test_sistem_baglami_beyaz_liste.py içindeki GEREKCELI sözlüğüne gerekçesiyle ekleyin.")
    bayat = sorted(set(SISTEM_BAGLAMI_IZINLI) - kullanan)
    assert not bayat, f"listede olup sistem_baglami() kullanmayan dosya(lar) listeden çıkarılmalı: {bayat}"
    assert all(len(g.strip()) >= 40 for g in GEREKCELI.values()), "sonradan eklenen her dosyanın açık bir gerekçesi olmalı"
    assert not (set(GEREKCELI) & DEVRALINAN)


def test_rls_asan_oteki_giris_noktalari_kilitli():
    kullanan = _kullananlar()
    for ad, izinli in OTEKI_IZINLI.items():
        assert kullanan[ad] == izinli, f"{ad}: beklenen {sorted(izinli)}, bulunan {sorted(kullanan[ad])}"


def test_tarama_gercekten_buluyor_ve_yorumlari_saymiyor(tmp_path):
    """Bekçinin kendisi: ad kodda geçiyorsa bulunur; yalnız yorumda / dizgide geçiyorsa sayılmaz (yanlış alarm yok, kör nokta yok)."""
    kod = tmp_path / "kod.py"
    kod.write_text("from pvquant.db import sistem_baglami as sb\nwith sb() as s:\n    pass\n", encoding="utf-8")
    yorum = tmp_path / "yorum.py"
    yorum.write_text('"""sistem_baglami burada yalnız anılır."""\nx = 1  # sistem_baglami\ny = "sistem_baglami"\n', encoding="utf-8")
    nitelikli = tmp_path / "nitelikli.py"
    nitelikli.write_text("import pvquant.db as db\nwith db.sistem_baglami() as s:\n    pass\n", encoding="utf-8")
    assert "sistem_baglami" in _adlar(kod) and "sistem_baglami" in _adlar(nitelikli) and "sistem_baglami" not in _adlar(yorum)
    # yıldızlı içe aktarma adı gizler: db modülünden yıldızlı içe aktarma hiçbir dosyada yok
    yildiz = []
    for d in DIZINLER:
        if (KOK / d).is_dir():
            for yol in (KOK / d).rglob("*.py"):
                metin = yol.read_text(encoding="utf-8", errors="replace")
                if "from pvquant.db import *" in metin or "from pvquant import *" in metin:
                    yildiz.append(yol.relative_to(KOK).as_posix())
    assert not yildiz, yildiz
    assert (KOK / TANIM).is_file() and "def sistem_baglami" in (KOK / TANIM).read_text(encoding="utf-8")
