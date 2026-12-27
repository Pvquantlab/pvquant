"""YH-012 (kapsamlı ürün denetimi G8-B35, G3-B09) — API dil bekçisi: kullanıcıya dönen hata iletilerinde ASCII'ye indirgenmiş Türkçe sözcük yok.

web/test/panel/dil.test.ts ve tests/test_dil_f09.py ile aynı kalıp: KAYNAK taraması (çalışan uygulama ve veritabanı gerekmez).
Kapsam: apps/api altındaki her `HTTPException(...)` iletisi (düz metin ya da f-string) ve kalibrasyon uyarı kurucuları.
Kapsam dışı (bilerek): parametre kodları. İleti bir istek parametresinin ADIYLA başlıyorsa («gun 1-365 aralığında olmalı»,
«uretim scada|sayac») o ilk sözcük bir sözleşmedir, düz yazı değildir; bekçi iletinin KALANINA bakar.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
API = KOK / "apps" / "api"

# ASCII'ye indirgenmiş Türkçe sözcükler (doğru yazımı Türkçe karakter ister). Sözcük sınırıyla aranır; ek alabilir.
ASCII_TURKCE = re.compile(
    r"\b(?:araliginda|olmali|olmalidir|gecersiz|gecerli|gecmis|suresi|dolmus|siniri|sinira|dakikalik|hakki|henuz|hesaplanmadi|hesaplanamadi|"
    r"bulunamadi|alinamadi|okunamadi|yapilamadi|olusturulamadi|kullanildi|kullanici|sifre|zayif|dusuk|yuksek|yanlis|asildi|dayandi|calisiyor|"
    r"olagandisi|ariza|sifirlanamadi|onerilir|gun|gunu|gunluk|gunden|donem|donemi|olcum|uretim|icin|degil|tanimli|tanimsiz|guncel|basarisiz|"
    r"yuklendi|yuklenmedi|secilmedi|kayit|kaydi|dogrulama|dogrulanamadi|gonderildi|karsilastirma|esik|esigi)\b")
# Büyük / küçük harf: re.IGNORECASE KULLANILMAZ — Unicode katlamasında «i» ile «ı» eşleşir («olmalı» yanlışlıkla «olmali» sayılır).
# Yalnız ASCII büyük harfler küçültülür («Gecersiz» → «gecersiz»); Türkçe harflere dokunulmaz.
_ASCII_KUCUK = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def _ascii_turkce(metin: str):
    return ASCII_TURKCE.search(metin.translate(_ASCII_KUCUK))
# İletinin başındaki istek parametresi adı (sözleşme): yalnız ilk sözcük olarak serbest
PARAMETRE_BASI = re.compile(r"^(?:gun|uretim|donem|kayit|olcum|esik)\b")   # iletinin ilk sözcüğü; büyük harfle başlayan düz yazıdır
# Seçenek kodlarını sayan iletiler (kodlar sözleşmedir, düz yazı değildir): birebir metinle serbest
KOD_LISTESI = {"pozisyon_kaynagi program, uretim ya da sabit olmalı"}
# Yasaklı iç terim: rol KODLARIYLA kurulmuş eski iletiler (müşteri «Editör», «Yönetici» adlarını görür)
ROL_KODU = re.compile(r"^(?:editor/admin|admin) gerekli$")


def _metin(dugum: ast.AST) -> str | None:
    if isinstance(dugum, ast.Constant) and isinstance(dugum.value, str):
        return dugum.value
    if isinstance(dugum, ast.JoinedStr):   # f-string: yalnız sabit parçalar (araya giren değerler bekçinin konusu değil)
        return "".join(p.value if isinstance(p, ast.Constant) and isinstance(p.value, str) else " {} " for p in dugum.values)
    return None


def _http_iletileri():
    for dosya in sorted(API.glob("*.py")):
        for dugum in ast.walk(ast.parse(dosya.read_text(encoding="utf-8"))):
            if (isinstance(dugum, ast.Raise) and isinstance(dugum.exc, ast.Call) and getattr(dugum.exc.func, "id", "") == "HTTPException"
                    and len(dugum.exc.args) >= 2):
                metin = _metin(dugum.exc.args[1])
                if metin:
                    yield f"{dosya.relative_to(KOK)}:{dugum.lineno}", metin


def test_tarama_gercekten_ileti_buluyor():
    """Bekçi boş kümede yeşil kalmasın: API'de yüzlerce ileti var."""
    assert sum(1 for _ in _http_iletileri()) > 200


def test_http_iletilerinde_ascii_ye_indirgenmis_turkce_yok():
    ihlal = []
    for yer, metin in _http_iletileri():
        if metin in KOD_LISTESI:
            continue
        govde = PARAMETRE_BASI.sub("", metin, count=1)
        e = _ascii_turkce(govde)
        if e:
            ihlal.append(f"{yer}: «{metin}» → «{e.group(0)}»")
    assert ihlal == [], "ASCII'ye indirgenmiş Türkçe:\n" + "\n".join(ihlal)


def test_rol_kodlariyla_kurulmus_ileti_yok():
    ihlal = [f"{yer}: «{metin}»" for yer, metin in _http_iletileri() if ROL_KODU.match(metin)]
    assert ihlal == [], "rol kodu müşteri iletisinde:\n" + "\n".join(ihlal)


def test_bekci_bilinen_ornekleri_yakalar():
    """Denetimde ve taramada görülen eski iletiler: bekçi her birini yakalamalı; düzeltilmiş hâlleri ve parametre kodları serbest."""
    for eski in ("hours 1-384 araliginda olmali", "en fazla 400 gun", "iklim beklentisi henuz hesaplanmadi", "Gecersiz/suresi dolmus token",
                 "oran siniri: dakikalik istek hakki doldu"):
        assert _ascii_turkce(PARAMETRE_BASI.sub("", eski, count=1)), eski
    for serbest in ("gun 1-365 aralığında olmalı", "gun 1-15", "uretim scada|sayac", "en fazla 400 gün", "santral yok", "alarm yok",
                    "iklim beklentisi henüz hesaplanmadı", "Geçersiz ya da süresi dolmuş token", "oran sınırı: dakikalık istek hakkı doldu"):
        assert not _ascii_turkce(PARAMETRE_BASI.sub("", serbest, count=1)), serbest
    assert ROL_KODU.match("editor/admin gerekli") and ROL_KODU.match("admin gerekli")
    assert not ROL_KODU.match("bu işlem için Yönetici rolü gerekir") and not ROL_KODU.match("bu işlem için Editör ya da Yönetici rolü gerekir")
    assert not ROL_KODU.match("onay ve ret için admin gerekli"), "web'in kendi diline çevirdiği ileti (lib/portfoyMetin kararHataMetni) kapsam dışı"


def test_kalibrasyon_uyarilarinda_ascii_ye_indirgenmis_turkce_yok():
    from pvquant.pipeline import kalibrasyon_uyari as ku

    for metin in (ku.mape_zayif(57.6), ku.verim_ust_sinir(0.991), ku.verim_alt_sinir(0.652), ku.sapma_sifirlanamadi(-6.2), ku.az_ornek(84),
                  ku.poa_kullanilmadi(12.3, 480.0)):
        assert not _ascii_turkce(metin), metin
