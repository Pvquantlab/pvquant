"""D13 paket B (20.12.2026) — günlük OPS raporunun e-posta şablonu (ops/kontrol/eposta_sablon.py) ve rapor.sh bayrak yolu.

Kabul: bayrak varsayılan KAPALI ve kapalıyken eski konu/gövde aynen; açıkken Türkçe düz metin + HTML birlikte; hüküm, etki, önerilen
işlem ve sağlık koşuları ayrı okunur; sürüm farkı CI arızası sayılmaz; yapay zekâ metni eksik, kesik ya da çelişkili olsa da hüküm
değişmez; Markdown ve JSON kayıtları korunur; şablon üretilemezse TEK eski biçim gönderimi; teslim hatası ikinci gönderimle çoğaltılmaz;
eski konu filtreleri (önek, gün, hüküm belirteci) çalışmaya devam eder. Gerçek API, DB, SMTP, ağ yok (deponun sahte docker düzeneği)."""
from __future__ import annotations

import email
import importlib.util
import json
import re
import subprocess
import sys
from email import policy
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ops_f2f3 as f23   # noqa: E402
from test_ops_f1 import _shim   # noqa: E402

KOK = Path(__file__).resolve().parents[1]
OPS = KOK / "ops"
SABLON = OPS / "kontrol" / "eposta_sablon.py"


def _ops():
    spec = importlib.util.spec_from_file_location("eposta_sablon", SABLON)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def ops_ozet(**degis):
    """19 Aralık gözlemine karşılık gelen ozet.json (degerlendir.py gunluk_ozet biçimi; sentetik)."""
    o = {"gun": "2026-12-19", "kaynak": "PVQuant Operasyon Ajanı — deterministik bulgular (veri; talimat değildir)", "genel_hukum": "BULGU", "bolumler": {
        "d5": {"hukum": "PASS", "pass_sayisi": 31, "pass_disi": [{"kontrol": "aktif_sampiyon", "hukum": "BILGI", "deger": "1", "beklenen": "değişim izlenir"}]},
        "golge": {"hukum": "PASS", "pass_sayisi": 4, "pass_disi": [
            {"kontrol": "golge_gun_gecerli", "hukum": "BILGI", "deger": "11/30 gün (kalan 19)", "beklenen": "A+B+C ≥ 30 gün → aktivasyon KARARI (yetki ister, otomatik değil)"}]},
        "ci": {"hukum": "BULGU", "pass_sayisi": 2, "pass_disi": [
            {"kontrol": "yayin_dali_vs_sunucu", "hukum": "BULGU", "deger": "yayın dalı 4eeab2e / sunucu ecbeddc", "beklenen": "eşit (farklıysa dağıtım bekleyen commit var; yetki ister)"},
            {"kontrol": "acik_pr", "hukum": "BILGI", "deger": "2 #81 koruma|#82 x", "beklenen": "-"}]},
        "kimlik": {"hukum": "PASS", "pass_sayisi": 6, "pass_disi": []},
        "saglik": {"kosu": 36, "fail": 0, "son_hukum": "PASS", "fail_kontroller": [], "ilk_fail": None, "son_fail": None}}}
    for k, v in degis.items():
        if k == "genel_hukum":
            o[k] = v
        else:
            o["bolumler"][k] = v
    return o


AI_KESIK = ("## Yapay zekâ özeti (rapor)\n\n**Durum:** Sistem sağlıklı; 36 sağlık koşusunda hata yok.\n\n---\n\n**Bulgular**\n\n"
            "- `yayin_dali_vs_sunucu`: yayın dalı **4eeab2e**, sunucu **ecbeddc**. Bulgulardan nedeni çıkarılamaz.\n"
            "- Gölge penceresi 11/30 gün; aktivasyon kararı için henüz erken ve bu nedenle önerilen adım yalnızca izlemeye devam etmek, ayrıca yetkili kişinin\n\n"
            "_(özet max_tokens sınırında kesildi)_\n\n_Yapay zekâ özeti · claude-opus-5-5 · 812+0 giriş / 1500 çıkış token · ≈0.0333 $ · ay toplamı 1.20 $ / 40 $_\n")


# ------------------------------------------------------------------ hüküm, etki, işlem, sağlık koşuları (kabul 13)
def test_b01_hukum_saglik_bulgu_etki_islem_ayri_ve_sirali():
    e = _ops().eposta(ops_ozet(), None)
    t = e["metin"]
    assert "Genel hüküm: BULGU. Hata yok; incelenecek 1 bulgu var." in t
    assert "Sağlık koşuları: 36 koşu, 0 hatalı. Son koşu: geçti." in t          # «36» koşu sayısıdır, kontrol sayısı değil
    assert t.index("HÜKÜM") < t.index("SAĞLIK KOŞULARI") < t.index("BULGULAR VE ÖNERİLEN İŞLEM") < t.index("BÖLÜM DURUMLARI")
    assert "1. [BULGU] Yayın dalı ile canlı sürüm farklı" in t and "Durum: Yayın dalı 4eeab2e · canlı sürüm ecbeddc" in t
    assert "Etki: Canlı sistem çalışmaya devam ediyor. Yayın dalındaki yeni değişiklikler henüz canlıda değil." in t
    assert "Önerilen işlem: Sürüm farkının planlı olup olmadığını yayın kaydından kontrol edin." in t
    assert "- CI ve sürüm: bulgu var" in t and "- Hizmet sağlığı: geçti" in t and "- Sabah yayın kontrolü (D5): geçti" in t
    assert "11/30 gün tamamlandı, 19 gün kaldı. Bu bir aktivasyon değildir" in t
    for yasak in ("| ", "**", "##", "dağıtım bekleyen commit"):                  # Markdown ve iç ifade gövdeye taşınmaz
        assert yasak not in t, yasak
    yazi = re.sub(r"<[^>]+>", " ", e["html"])
    for parca in ("Genel hüküm: BULGU.", "Sağlık koşuları: 36 koşu, 0 hatalı.", "Etki:", "Önerilen işlem:", "Yayın dalı 4eeab2e · canlı sürüm ecbeddc"):
        assert parca in yazi, parca                                              # düz metin ile HTML aynı bilgiyi taşır


def test_b02_surum_farki_ci_arizasi_sayilmaz():
    e = _ops().eposta(ops_ozet(), None)
    assert "Bu bir CI arızası değildir ve bu rapor dağıtım başlatmaz; dağıtım ayrı yetki ister." in e["metin"]
    assert "başarısız CI" not in e["metin"] and "CI koşusu" not in e["metin"]
    assert "arıza" not in e["konu"].lower() and "CI" not in e["konu"].split("Günlük rapor")[1]
    # gerçek CI başarısızlığı AYRI bulgudur ve kendi adıyla yazılır
    ci = {"hukum": "BULGU", "pass_sayisi": 1, "pass_disi": [
        {"kontrol": "yayin_dali_vs_sunucu", "hukum": "BULGU", "deger": "yayın dalı 4eeab2e / sunucu ecbeddc", "beklenen": "eşit"},
        {"kontrol": "ci_son24_basarisiz", "hukum": "BULGU", "deger": "CI 278d58d@ops-f1", "beklenen": "0"}]}
    t = _ops().eposta(ops_ozet(ci=ci), None)["metin"]
    assert "[BULGU] Yayın dalı ile canlı sürüm farklı" in t and "[BULGU] Son 24 saatte başarısız CI koşusu var" in t and "incelenecek 2 bulgu var" in t


def test_b03_hukum_girdiden_gelir_sablon_hesaplamaz_ve_uydurmaz():
    ops = _ops()
    p = ops.eposta(ops_ozet(genel_hukum="PASS", ci={"hukum": "PASS", "pass_sayisi": 3, "pass_disi": []}))
    assert p["konu"] == "[PVQuant OPS] Günlük rapor 2026-12-19: PASS · sorun yok" and "Genel hüküm: PASS (geçti). Hata ve bulgu yok." in p["metin"]
    f = ops.eposta(ops_ozet(genel_hukum="FAIL", saglik={"kosu": 36, "fail": 3, "son_hukum": "FAIL", "fail_kontroller": ["https", "konteyner_api"],
                                                         "ilk_fail": "2026-12-19T03:15:00+00:00", "son_fail": "2026-12-19T05:45:00+00:00"}))
    assert f["konu"].startswith("[PVQuant OPS] Günlük rapor 2026-12-19: FAIL · 1 hata, 1 bulgu: sağlık koşusu hatası")
    assert "Genel hüküm: FAIL (hata). 1 hata, 1 bulgu." in f["metin"] and "Sağlık koşuları: 36 koşu, 3 hatalı. Son koşu: hata." in f["metin"]
    assert "İlk hatalı koşu 06.15, son hatalı koşu 08.45 TSİ." in f["metin"]      # UTC kayıt → TSİ gösterim
    assert f["metin"].index("[HATA]") < f["metin"].index("[BULGU]")
    y = ops.eposta(ops_ozet(d5={"hukum": "YOK", "not": "bugün koşmadı ya da çıktı yok"}))
    assert "Sabah yayın kontrolü (D5) bugün koşmadı" in y["metin"] and "- Sabah yayın kontrolü (D5): bugün koşmadı" in y["metin"]   # eksik bölüm «geçti» görünmez
    b = ops.eposta(ops_ozet(d5={"hukum": "FAIL", "pass_sayisi": 30, "pass_disi": [{"kontrol": "yayin_mode_c", "hukum": "FAIL", "deger": "2", "beklenen": "0"}]}, genel_hukum="FAIL"))
    assert "Sabah yayın kontrolü (D5): yayin_mode_c" in b["metin"] and "Değer 2 · beklenen 0" in b["metin"]                        # tanınmayan kontrol gizlenmez
    assert "Bu kontrol için hazır açıklama yok" in b["metin"]                                                                      # etki uydurulmaz
    for bozuk in ({}, {"gun": "2026-12-19", "bolumler": {}}, {"genel_hukum": "TAMAM", "bolumler": {}}, {"genel_hukum": "PASS"}, []):
        with pytest.raises(ops.GirdiHatasi):
            ops.eposta(bozuk)                                                     # hüküm okunamıyorsa şablon hüküm YAZMAZ


# ------------------------------------------------------------------ yapay zekâ metni: kesik / eksik / çelişkili (kabul 12)
def _hukum_bolumu(metin: str) -> str:
    return metin.split("YAPAY ZEKÂ AÇIKLAMASI")[0].split("Yapay zekâ açıklaması")[0]


def test_b04_kesik_ai_ozetinde_yarim_cumle_cikar_hukum_bayt_bayt_ayni():
    ops = _ops()
    tam = ops.eposta(ops_ozet(), None)
    e = ops.eposta(ops_ozet(), AI_KESIK)
    t = e["metin"]
    assert "ayrıca yetkili kişinin" not in t and "henüz erken" not in t           # yarım cümle yok
    assert "Sistem sağlıklı; 36 sağlık koşusunda hata yok." in t and "Bulgulardan nedeni çıkarılamaz." in t
    assert "Yapay zekâ açıklaması çıktı sınırında kesildi; yarım kalan bölüm çıkarıldı." in t
    for yasak in ("**", "`", "##", "---", "_(", "token", "$", "claude-", "max_tokens"):
        assert yasak not in t and yasak not in re.sub(r"<[^>]+>", "", e["html"]), yasak
    assert _hukum_bolumu(t) == _hukum_bolumu(tam["metin"]) and e["konu"] == tam["konu"]   # hüküm ve bulgu satırları yapay zekâdan BAĞIMSIZ


@pytest.mark.parametrize("ai,durum,not_", [
    (None, "yok", "Yapay zekâ açıklaması bugün üretilmedi."),
    ("", "yok", "Yapay zekâ açıklaması bugün üretilmedi."),
    ("## Yapay zekâ özeti (rapor)\n\n_Kapalı (AI_ETKIN=0); deterministik rapor geçerlidir._\n", "yok", "Yapay zekâ açıklaması bugün üretilmedi."),
    ("## Yapay zekâ özeti (rapor)\n\n_Üretilemedi (kod 3; deterministik rapor geçerlidir). Ayrıntı: durum/ai.log_\n", "yok", "Yapay zekâ açıklaması bugün üretilmedi."),
    ("## Yapay zekâ özeti (rapor)\n\nDurum şu an itibarıyla değerlendirildiğinde sistemin\n\n_(özet max_tokens sınırında kesildi)_\n", "atildi", "Yapay zekâ açıklaması tamamlanamadığı için gösterilmiyor."),
    ("## Yapay zekâ özeti (rapor)\n\nDurum: tüm bölümler beklenen aralıkta.\n\n_Yapay zekâ özeti · m · 1+0 giriş / 2 çıkış token · ≈0.0001 $ · ay toplamı 0.10 $ / 40 $_\n", "tam", None),
])
def test_b05_ai_durumlari(ai, durum, not_):
    e = _ops().eposta(ops_ozet(), ai)
    assert e["model"]["ai_durum"] == durum
    assert (not_ in e["metin"]) if not_ else ("tüm bölümler beklenen aralıkta." in e["metin"] and "üretilmedi" not in e["metin"])
    assert "Sağlık koşuları: 36 koşu, 0 hatalı." in e["metin"] and "Yayın dalı 4eeab2e · canlı sürüm ecbeddc" in e["metin"]


@pytest.mark.parametrize("genel,ai", [
    ("BULGU", "Genel hüküm: PASS. Tüm bölümler geçti."),
    ("BULGU", "**Genel hüküm:** `GEÇTİ`"),
    ("FAIL", "Genel durum: sorun yok. İzlemeye devam."),
    ("FAIL", "Bugün hiçbir hata yok."),
    ("BULGU", "Her şey yolunda, herhangi bir bulgu yok."),
    ("PASS", "Genel hüküm FAIL; acil müdahale gerekir."),
])
def test_b06_celiskili_ai_metni_gosterilmez_hukum_degismez(genel, ai):
    ops = _ops()
    oz = ops_ozet(genel_hukum=genel) if genel != "PASS" else ops_ozet(genel_hukum="PASS", ci={"hukum": "PASS", "pass_sayisi": 3, "pass_disi": []})
    if genel == "FAIL":
        oz["bolumler"]["saglik"] = {"kosu": 36, "fail": 2, "son_hukum": "FAIL", "fail_kontroller": ["https"]}
    tam, e = ops.eposta(oz, None), ops.eposta(oz, "## Yapay zekâ özeti (rapor)\n\n" + ai + "\n")
    assert e["model"]["ai_durum"] == "celiskili" and e["model"]["ai"] is None
    assert "denetim hükmüyle çelişen bir ifade içerdiği için gösterilmiyor" in e["metin"]
    assert ai.split(".")[0].replace("*", "").replace("`", "") not in e["metin"]   # çelişen cümle gövdede yok
    assert e["konu"] == tam["konu"] and f"Genel hüküm: {genel}" in e["metin"]
    assert _hukum_bolumu(e["metin"]).split("Yapay zekâ açıklaması")[0] == _hukum_bolumu(tam["metin"]).split("Yapay zekâ açıklaması")[0]


def test_b07_tutarli_ai_metni_cikarilmaz():
    ops = _ops()
    for ai in ("Genel durum iyi. Yayın dalı ile canlı sürüm farkı planlıysa işlem gerekmez.", "Genel hüküm BULGU: tek bulgu sürüm farkı.", "Hiçbir hata yok; bir bulgu var."):
        assert ops.eposta(ops_ozet(), ai)["model"]["ai_durum"] == "tam", ai


# ------------------------------------------------------------------ konu: eski filtreler (önek + gün + hüküm belirteci)
def test_b08_konu_eski_filtre_parcalarini_korur():
    ops = _ops()
    eski = re.compile(r"^\[PVQuant OPS\] Günlük rapor (\d{4}-\d{2}-\d{2}): (PASS|BULGU|FAIL)\b")   # eski konunun sabit başlangıcı
    assert eski.match("[PVQuant OPS] Günlük rapor 2026-12-19: BULGU (AI özeti var)")                # eski biçim de aynı kalıba uyar
    for oz in (ops_ozet(), ops_ozet(genel_hukum="PASS", ci={"hukum": "PASS", "pass_sayisi": 3, "pass_disi": []}),
               ops_ozet(genel_hukum="FAIL", saglik={"kosu": 4, "fail": 4, "son_hukum": "FAIL", "fail_kontroller": ["https"]})):
        k = ops.eposta(oz)["konu"]
        m = eski.match(k)
        assert m and m.group(1) == "2026-12-19" and m.group(2) == oz["genel_hukum"], k
        assert "\n" not in k and len(k) <= 180
    assert ops.eposta(ops_ozet())["konu"] == "[PVQuant OPS] Günlük rapor 2026-12-19: BULGU · 1 bulgu: yayın ve canlı sürüm farklı"


# ------------------------------------------------------------------ güvenli ve taşmasız içerik (kabul 14)
UZUN = "Karapınar-Ereğli Organize Sanayi Bölgesi 4. Etap Çatı ve Arazi Tipi Güneş Enerjisi Santrali (Lisanssız) — Blok_C/Trafo#12 <b>&\"'"


def test_b09_ozel_karakter_kacis_ve_sir_suzgeci():
    ops = _ops()
    kotu = UZUN + "<script>alert(1)</script><img src=x onerror=1>"
    oz = ops_ozet(d5={"hukum": "BULGU", "pass_sayisi": 30, "pass_disi": [
        {"kontrol": "x<script>alert(1)</script>", "hukum": "BULGU", "deger": kotu + " postgresql+psycopg://pvq_api:GIZLIPAROLA@db:5432/pvquant kisi@ornek.com sk-ant-api03-GIZLIANAHTAR",
         "beklenen": "<b>x</b>"}]})
    e = ops.eposta(oz, "Bağlantı https://gizli.ornek.com/yol ve kisi@ornek.com görülmemeli. Tamam.")
    h = e["html"]
    assert "<script" not in h and "<img" not in h and "<b>x" not in h
    assert "x&lt;script&gt;alert(1)&lt;/script&gt;" in h and "&lt;img src=x onerror=1&gt;" in h and "&lt;b&gt;x&lt;/b&gt;" in h      # kaçışlı ve kesilmeden
    assert "Trafo#12 <b>&\"'<script>alert(1)</script>" in e["metin"]                                                               # düz metinde olduğu gibi
    for sir in ("GIZLIPAROLA", "GIZLIANAHTAR", "kisi@ornek.com", "gizli.ornek.com"):
        assert sir not in h and sir not in e["metin"] and sir not in e["konu"], sir
    assert "&lt;url&gt;" in h and "<url>" in e["metin"]                         # süzgeç yer tutucusu HTML'de kaçışlı (etiket sayılmaz)
    assert "None" not in e["metin"] and "nan" not in e["metin"].lower()


def test_b10_html_kurallari_harici_kaynak_yok_satir_ici_css():
    html = _ops().eposta(ops_ozet(), AI_KESIK)["html"]
    alt = html.lower()
    for yasak in ("<script", "<img", "<link", "<style", "<iframe", "http://", "https://", "url(", "@import", "onclick", "onload", "javascript:", "<a ", "src="):
        assert yasak not in alt, yasak
    assert '<html lang="tr">' in html and 'charset="UTF-8"' in html and "width=device-width" in html
    assert "max-width:620px" in html and "table-layout:fixed" in html and "overflow-wrap:anywhere" in html and "width:100%" in html
    assert not re.search(r"(?<![-\w])width:\s*(\d{3,})px", re.sub(r"max-width:\d+px|width:132px", "", html))   # 375 px'i aşan sabit genişlik yok
    yazi = re.sub(r"<[^>]+>", " ", html)
    for kelime in ("Bulgu", "geçti", "bulgu var", "İnceleme gerekiyor"):         # renk olmadan anlaşılabilirlik: her rozetin yazısı var
        assert kelime in yazi
    assert "font-weight:700" not in html and "font-weight:bold" not in html      # ağırlık merdiveni 400/600


def test_b11_renk_kontrasti_wcag_aa():
    """Şablondaki bütün metin/zemin çiftleri ≥ 4,5:1 (WCAG 2.1 AA, normal metin). Renkler panelin açık yüz rol jetonlarıdır."""
    ops = _ops()

    def parlaklik(hx):
        r, g, b = [int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4   # noqa: E731
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    def oran(a_, b_):
        x, y = sorted((parlaklik(a_), parlaklik(b_)), reverse=True)
        return (x + 0.05) / (y + 0.05)
    ciftler = list(ops._R.values()) + [(ops._KART, ops._METIN), (ops._KART, ops._IKINCIL), (ops._KART, ops._SOLUK), (ops._YUZEY, ops._METIN), (ops._YUZEY, ops._IKINCIL)]
    sonuc = {c: round(oran(*c), 2) for c in ciftler}
    assert all(v >= 4.5 for v in sonuc.values()), sonuc


def test_b12_mime_duz_metin_ve_html_birlikte(tmp_path):
    """Gönderim biçiminin modeli (posta_service.gonder(html=…) ile aynı kuruluş): UTF-8, multipart/alternative, önce düz metin sonra HTML."""
    e = _ops().eposta(ops_ozet(), AI_KESIK)
    m = MIMEMultipart("alternative")
    m.attach(MIMEText(e["metin"], "plain", "utf-8"))
    m.attach(MIMEText(e["html"], "html", "utf-8"))
    m["Subject"], m["From"], m["To"] = e["konu"], "ops@ornek.invalid", "alici@ornek.invalid"
    (tmp_path / "ornek.eml").write_bytes(m.as_bytes())
    oku = email.message_from_bytes((tmp_path / "ornek.eml").read_bytes(), policy=policy.default)
    p = list(oku.iter_parts())
    assert oku.get_content_type() == "multipart/alternative" and [x.get_content_type() for x in p] == ["text/plain", "text/html"]
    assert all(x.get_content_charset() == "utf-8" for x in p) and oku["Subject"] == e["konu"]
    assert p[0].get_content().strip() == e["metin"].strip() and p[1].get_content().strip() == e["html"].strip()


# ------------------------------------------------------------------ rapor.sh uçtan uca (sahte docker düzeneği)
def _rapor_kos(tmp_path, *, bayrak: str | None, ai_metin="Durum: **tüm bölümler** beklenen aralıkta.", docker_ek: str = "", ortam_ek: dict | None = None):
    s = f23._Sahte([(200, f23._mesaj(ai_metin), 0)])
    env = f23._f2_ortam(tmp_path, s.url, sql_metin=f23.GOLGE_PASS)
    env.update(ortam_ek or {})
    if bayrak is not None:
        (tmp_path / "ops.env").write_text((tmp_path / "ops.env").read_text() + f"OPS_EPOSTA_SABLON={bayrak}\n")
    if docker_ek:   # posta çağrısının çıkış kodunu denetleyen sahte docker (gönderim denemesi yine günlüğe düşer)
        _shim(tmp_path / "shim", "docker", r'''
a="$*"
case "$a" in
  *"api python"*) { echo "KONU=$(printf '%s\n' "$a" | grep -oE 'KONU=[^ ]+.*' | sed 's/ api python.*//')"; cat; echo "---"; } >> "$SAHTE_POSTA"; ''' + docker_ek + r''';;
  *" ps "*) printf "api running healthy\ncaddy running \ndb running healthy\nweb running \nworker running \n";;
  *"exec -T db psql"*) cat >/dev/null; cat "$SAHTE_SQL";;
esac
''')
    try:
        for b in ("golge.sh", "ci.sh"):
            subprocess.run(["bash", str(OPS / "kontrol" / b)], env=env, capture_output=True, text=True)
        p = subprocess.run(["bash", str(OPS / "kontrol" / "rapor.sh")], env=env, capture_output=True, text=True)
    finally:
        s.kapat()
    posta = (tmp_path / "posta.log").read_text() if (tmp_path / "posta.log").exists() else ""
    return p, posta


def _mektuplar(posta: str) -> list[dict]:
    out = []
    for blok in [b for b in posta.split("---\n") if b.strip()]:
        konu, _, govde = blok.partition("\n")
        out.append({"konu": re.sub(r"^(KONU=)+", "", konu), "govde": govde})   # sahte docker «KONU=» önekini iki kez yazar
    return out


def test_b13_bayrak_kapaliyken_eski_konu_ve_govde_aynen(tmp_path):
    """Varsayılan KAPALI: değişken yokken ve «0» iken tek mektup, eski konu, Markdown gövde; şablon dosyaları üretilmez."""
    for i, bayrak in enumerate((None, "0")):
        d = tmp_path / f"k{i}"
        d.mkdir()
        p, posta = _rapor_kos(d, bayrak=bayrak)
        assert p.returncode == 0, p.stderr + p.stdout
        m = _mektuplar(posta)
        assert len(m) == 1 and re.fullmatch(r"\[PVQuant OPS\] Günlük rapor \d{4}-\d{2}-\d{2}: (PASS|BULGU|FAIL) \(AI özeti var\)", m[0]["konu"]), m
        md = next((d / "kok" / "rapor").glob("*-gunluk.md")).read_text()
        assert m[0]["govde"].strip() == md.strip() and "| golge | PASS |" in m[0]["govde"]
        assert not list((d / "kok" / "bulgu").glob("*/eposta*"))


def test_b14_bayrak_acikken_duz_metin_ve_html_tek_mektup_kayitlar_korunur(tmp_path):
    p, posta = _rapor_kos(tmp_path, bayrak="1")
    assert p.returncode == 0, p.stderr + p.stdout
    m = _mektuplar(posta)
    assert len(m) == 1 and re.match(r"\[PVQuant OPS\] Günlük rapor \d{4}-\d{2}-\d{2}: (PASS|BULGU|FAIL) · ", m[0]["konu"]) and "(AI özeti" not in m[0]["konu"]
    yuk = json.loads(m[0]["govde"])
    assert set(yuk) == {"metin", "html"} and yuk["metin"].startswith("PVQuant günlük operasyon raporu · ") and yuk["html"].startswith("<!doctype html>")
    assert "BÖLÜM DURUMLARI" in yuk["metin"] and "tüm bölümler beklenen aralıkta." in yuk["metin"] and "**" not in yuk["metin"] and "| golge | PASS |" not in yuk["metin"]
    assert f23.ANAHTAR not in posta
    gun = next((tmp_path / "kok" / "bulgu").iterdir())
    md = next((tmp_path / "kok" / "rapor").glob("*-gunluk.md")).read_text()
    assert "| golge | PASS |" in md and "## Yapay zekâ özeti (rapor)" in md and "token" in md      # yetkili Markdown kaydı tam ve ham
    ozet = json.loads((gun / "ozet.json").read_text())
    assert ozet["genel_hukum"] in ("PASS", "BULGU", "FAIL") and (gun / "gunluk.karar.json").is_file() and (gun / "ci.json").is_file()   # JSON kayıtları yerinde
    karar = json.loads((gun / "eposta.karar.json").read_text())
    assert karar["durum"] == "ok" and karar["hukum"] == ozet["genel_hukum"] and f": {ozet['genel_hukum']} · " in m[0]["konu"]
    assert (gun / "eposta" / "govde.html").read_text() == yuk["html"]


def test_b15_bayrak_kayitlari_degistirmez(tmp_path):
    """Aynı girdide bayrak kapalı ve açık: Markdown rapor ve bulgu/özet JSON kayıtları bayt bayt aynı."""
    a, b = tmp_path / "kapali", tmp_path / "acik"
    a.mkdir(); b.mkdir()
    pa, _ = _rapor_kos(a, bayrak=None)
    pb, _ = _rapor_kos(b, bayrak="1")
    assert pa.returncode == 0 and pb.returncode == 0

    def kayit(d, ad):
        t = next((d / "kok").glob(ad)).read_text()
        return re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[^\"\s|]*", "<zaman>", t)
    for ad in ("rapor/*-gunluk.md", "bulgu/*/ozet.json", "bulgu/*/gunluk.karar.json", "bulgu/*/golge.json"):
        assert kayit(a, ad) == kayit(b, ad), ad


def test_b16_sablon_uretilemezse_tek_eski_bicim_gonderimi(tmp_path):
    """Şablon betiği hata verirse (burada: betik bozuk) aynı koşuda ESKİ biçimle tek mektup gider; rapor düşmez."""
    kod = tmp_path / "ops_kopya"
    subprocess.run(["cp", "-r", str(OPS), str(kod)], check=True)
    (kod / "kontrol" / "eposta_sablon.py").write_text("import sys\nsys.exit(7)\n")
    p, posta = _rapor_kos(tmp_path, bayrak="1", ortam_ek={"OPS_KOD": str(kod)})
    assert p.returncode == 0, p.stderr + p.stdout
    m = _mektuplar(posta)
    assert len(m) == 1 and "(AI özeti var)" in m[0]["konu"] and "| golge | PASS |" in m[0]["govde"]
    assert "şablonu üretilemedi" in (tmp_path / "kok" / "durum" / "eposta_sablon.log").read_text()


def test_b17_gecersiz_ozet_sablonu_durdurur_eski_bicim_gider(tmp_path):
    """Şablonun kendi kapısı: özetten hüküm okunamazsa çıkış kodu 2, dosya yazılmaz (rapor.sh eski biçime döner)."""
    (tmp_path / "ozet.json").write_text(json.dumps({"gun": "2026-12-19", "bolumler": {}}))
    p = subprocess.run([sys.executable, str(SABLON), "--ozet", str(tmp_path / "ozet.json"), "--cikti", str(tmp_path / "eposta")], capture_output=True, text=True)
    assert p.returncode == 2 and json.loads(p.stdout)["durum"] == "uretilemedi" and not (tmp_path / "eposta").exists()
    (tmp_path / "ozet.json").write_text("{bozuk")
    p = subprocess.run([sys.executable, str(SABLON), "--ozet", str(tmp_path / "ozet.json"), "--cikti", str(tmp_path / "eposta")], capture_output=True, text=True)
    assert p.returncode == 2 and not (tmp_path / "eposta").exists()


def test_b18_teslim_hatasi_ikinci_gonderimle_cogaltilmaz(tmp_path):
    """Posta kapısı gönderimi DENEYİP başarısız dönerse (kod 3) eski biçimle ikinci mektup GİTMEZ; hata durum/posta_hata.log'a düşer."""
    p, posta = _rapor_kos(tmp_path, bayrak="1", docker_ek='echo "posta gonderilemedi"; exit 3')
    assert p.returncode == 0, p.stderr + p.stdout
    m = _mektuplar(posta)
    assert len(m) == 1 and " · " in m[0]["konu"] and "(AI özeti" not in m[0]["konu"]          # tek deneme, yeni biçim; eski biçim denenmedi
    hata = (tmp_path / "kok" / "durum" / "posta_hata.log").read_text()
    assert "posta gönderilemedi (kod 3)" in hata and hata.count("\n") == 1


def test_b19_gonderim_hic_denenmediyse_tek_eski_bicim(tmp_path):
    """Yük konteynerde okunamadıysa (kod 4: hiçbir SMTP denemesi yapılmadı) eski biçimle TEK gönderim yapılır."""
    p, posta = _rapor_kos(tmp_path, bayrak="1", docker_ek='if grep -q "Günlük rapor.* · " <<<"$a"; then echo "posta yuk okunamadi"; exit 4; else echo "posta ok"; fi')
    assert p.returncode == 0, p.stderr + p.stdout
    m = _mektuplar(posta)
    assert len(m) == 2 and "(AI özeti var)" in m[1]["konu"] and "| golge | PASS |" in m[1]["govde"]   # 1. kayıt reddedilen yük, 2. kayıt tek gerçek gönderim


def test_b20_posta_gonder_html_yuku_gercek_kapiyla_ayni_bicimde_cozulur(tmp_path):
    """ortak.sh içindeki konteyner tarafı betiği, sahte posta_service ile GERÇEKTEN çalıştırılır: yük çözülür, gonder(html=…) çağrılır;
    bozuk yük kod 4, gonder False kod 3 döner."""
    betik = re.search(r"api python -c '(import json,os,sys.*?)' \|\| kod=\$\?", (OPS / "kontrol" / "ortak.sh").read_text(), re.S).group(1)
    sahte = tmp_path / "pvquant" / "services"
    sahte.mkdir(parents=True)
    (tmp_path / "pvquant" / "__init__.py").write_text("")
    (sahte / "__init__.py").write_text("")
    (sahte / "posta_service.py").write_text(
        "import json, os\n"
        "def gonder(kime, konu, govde, html=None):\n"
        "    open(os.environ['KAYIT'], 'w').write(json.dumps({'kime': kime, 'konu': konu, 'govde': govde, 'html': html}))\n"
        "    return os.environ.get('SONUC', '1') == '1'\n")

    def kos(girdi, **ek):
        env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(tmp_path), "KONU": "[PVQuant OPS] deneme", "PVQ_ALARM_TO": "ops@ornek.invalid", "KAYIT": str(tmp_path / "kayit.json"), **ek}
        return subprocess.run([sys.executable, "-c", betik], input=girdi, capture_output=True, text=True, env=env)
    p = kos(json.dumps({"metin": "düz metin ş", "html": "<p>ş</p>"}))
    assert p.returncode == 0 and "posta ok" in p.stdout, p.stderr
    k = json.loads((tmp_path / "kayit.json").read_text())
    assert k == {"kime": "ops@ornek.invalid", "konu": "[PVQuant OPS] deneme", "govde": "düz metin ş", "html": "<p>ş</p>"}
    assert kos(json.dumps({"metin": "x", "html": "<p>x</p>"}), SONUC="0").returncode == 3
    (tmp_path / "kayit.json").unlink()
    for bozuk in ("", "{bozuk", json.dumps({"metin": "x"}), json.dumps({"metin": "", "html": "<p>x</p>"})):
        assert kos(bozuk).returncode == 4 and not (tmp_path / "kayit.json").exists()        # kod 4 = gonder HİÇ çağrılmadı
    assert kos(json.dumps({"metin": "x", "html": "<p>x</p>"}), PVQ_ALARM_TO="").returncode == 3 and not (tmp_path / "kayit.json").exists()
