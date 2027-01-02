"""D13 paket A/C (20.12.2026) — günlük izleme özeti: kritik olmayan model/kalite uyarılarını (bozulma, kapsama, artefakt yaşı) her alıcı
kapsamı ve başarılı her YENİ `mod_c_izleme` hesabı için en çok BİR Türkçe özette toplar. SAF karar + şablon; DB/SMTP yok
(`hizmet_uyari_service` çağırır). Bayrak: PVQ_IZLEME_GUNLUK_OZET (varsayılan KAPALI; kapalıyken bu modül hiç çağrılmaz).

Sözleşme:
- Özet sınıfı = kaynak `mod_c_izleme` VE seviye 'dikkat' VE kod ∈ OZET_KODLARI (kapalı liste). Kritik uyarılar, bilinmeyen kod ya da seviye,
  iş hataları (hata_*), devre kesici ve jobs_log 'error' satırları bu sınıfa GİRMEZ: mevcut anlık yol (hizmet_uyari.karar, 6 saat) aynen sürer.
  Sınıf her hesapta YENİDEN belirlenir: daha önce özette izlenen bir imza kritik seviyeye yükselirse özet onu susturmaz («Önem düzeyi değişti»).
- Bir hesap (hesap_zamani) kapsam başına en çok bir özet üretir; aynı hesabın yeniden taranması özet üretmez. Aynı TSİ gününde ikinci bir
  hesap yapılırsa onun özeti AYRICA gider ve «günün 2. hesabı» diye işaretlenir.
- Düzelme YALNIZ olumlu yeni kanıtla verilir: santral bu hesapta değerlendirilmiş, ölçüt ölçülebilir ve sınırın içinde. Hesap yok / boş /
  eksik / eski → karar yok. Santral hesapta yer almadıysa ya da ölçüt «ölçülemedi» ise satır «Değerlendirilemedi» olur, uyarı AÇIK kalır.
  Art arda TASIMA_SINIR_HESAP hesapta değerlendirilemeyen uyarı bir kez «takipten çıkarıldı (düzelme değildir)» diye yazılır ve bırakılır.
- İlk ölçülebilir gün bozulmanın BAŞLANGICI sayılmaz: karşılaştırma ilk kez yapılabildiyse metin bunu söyler.
- Eşik, formül, veri, zamanlama, model seçimi DEĞİŞMEZ: yalnız `mod_c_izleme` sonucunun yapılı alanları okunur. Eksik alan uydurulmaz.
- Message-ID belirleyicidir (kapsam + hesap); yalnız İZ sürmek içindir, tek başına tekrar önleme garantisi vermez.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html as _html

OZET_KAYNAK = "mod_c_izleme"
OZET_KODLARI = ("bozulma", "kapsama", "artefakt_yasi")
TASIMA_SINIR_HESAP = 7   # art arda bu kadar hesapta değerlendirilemeyen uyarı takipten çıkarılır (düzelme sayılmadan, bir kez bildirilerek)
TSI = dt.timezone(dt.timedelta(hours=3), "TSİ")   # Türkiye UTC+3 sabit (worker ile aynı varsayım)
AYLAR = ("", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
DURUM_SIRA = ("yukseldi", "yeni", "devam", "duzeldi", "degerlendirilemedi")
DURUM_AD = {"yukseldi": "Önem düzeyi değişti", "yeni": "Yeni", "devam": "Devam ediyor", "duzeldi": "Düzeldi", "degerlendirilemedi": "Değerlendirilemedi"}
_BASLIK = {"bozulma": "Tahmin hatası", "kapsama": "Tahmin aralığı kapsaması", "artefakt_yasi": "Model dosyası yaşı"}
VARSAYILAN_KAPSAM = "isletme"


# ------------------------------------------------------------------ yardımcılar
def _parca(imza) -> list[str]:
    return str(imza).split("|")


def _kod(imza) -> str:
    return _parca(imza)[-1]


def _p8(imza) -> str:
    p = _parca(imza)
    return p[1] if len(p) == 3 else "-"


def ozet_kodu_mu(imza) -> bool:
    p = _parca(imza)
    return len(p) == 3 and p[0] == OZET_KAYNAK and p[1] != "-" and p[2] in OZET_KODLARI


def ozet_sinifi_mi(u) -> bool:
    """Yalnız mod_c_izleme kaynağında, 'dikkat' seviyesinde, kapalı listedeki kodlar. Başka her şey anlık yolda kalır."""
    return (isinstance(u, dict) and u.get("seviye") == "dikkat" and str(u.get("job") or OZET_KAYNAK) == OZET_KAYNAK
            and ozet_kodu_mu(u.get("imza", "")))


def _zaman(iso) -> dt.datetime | None:
    try:
        z = dt.datetime.fromisoformat(str(iso))
        return z if z.tzinfo else z.replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def _tr(x, n: int = 1) -> str:
    return f"{float(x):.{n}f}".replace(".", ",")


def _gun(z: dt.datetime, yil: bool = False) -> str:
    z = z.astimezone(TSI)
    return f"{z.day} {AYLAR[z.month]}" + (f" {z.year}" if yil else "")


def _aralik_tr(a) -> str | None:
    """'12.12–18.12' → '12–18 Aralık' / '28.11–04.12' → '28 Kasım–4 Aralık'. Biçim tanınmazsa olduğu gibi."""
    try:
        b, s = str(a).split("–")
        (g1, a1), (g2, a2) = [int(x) for x in b.split(".")], [int(x) for x in s.split(".")]
        return f"{g1}–{g2} {AYLAR[a2]}" if a1 == a2 else f"{g1} {AYLAR[a1]}–{g2} {AYLAR[a2]}"
    except (ValueError, IndexError, AttributeError):
        return a if a is None else str(a)


# ------------------------------------------------------------------ hesap geçerliliği ve kapsam
def hesap_gecerli(ham, onceki_izleme_var: bool) -> tuple[bool, str]:
    """(geçerli mi, neden). Geçerli = başarılı, zaman damgalı, santral ve uyarı listeleri yapılı. Önceden açık izleme uyarısı varken HİÇ santral
    değerlendirmeyen hesap «boş hesap»tır: iyileşme kanıtı sayılmaz (D13-04b)."""
    if not isinstance(ham, dict):
        return False, "izleme_bilinmiyor"
    if _zaman(ham.get("hesap_zamani")) is None:
        return False, "hesap_zamani_yok"
    if not isinstance(ham.get("santraller"), list) or not isinstance(ham.get("uyarilar"), list):
        return False, "eksik_hesap"
    if not ham["santraller"] and onceki_izleme_var:
        return False, "bos_hesap"
    return True, "gecerli"


def belirsiz_kodlar(ham) -> set[str]:
    """D13.1-09: hesapta ilk 8 hanesi AYNI ama tam kimliği FARKLI birden çok santral varsa o kısa kodlar. Üreticinin imzası
    (mod_c_izleme|santral8|kod) yalnız kısa kodu taşır; böyle bir kodun uyarısının hangi santrale ait olduğu imzadan ÇIKARILAMAZ."""
    g: dict[str, set] = {}
    for s in (ham.get("santraller") or []) if isinstance(ham, dict) else []:
        if isinstance(s, dict) and s.get("id"):
            g.setdefault(str(s["id"])[:8], set()).add(str(s["id"]).strip().lower())
    return {k for k, v in g.items() if len(v) > 1}


def kapsam_suz(ham: dict, secici=None, belirsiz=frozenset()) -> dict:
    """Bir alıcı kapsamının göreceği hesap: YALNIZ kendi santralleri ve onların uyarıları (izinsiz birleştirme yok). secici(santral) → bool;
    None = hepsi. Santrali hesapta bulunmayan uyarı hiçbir kapsama girmez (özetle bastırılmaz; anlık yoldan gider).
    D13.1-09: `belirsiz` (bkz. `belirsiz_kodlar`, BÜTÜN hesap üzerinden) kümesindeki kısa kodların uyarıları da hiçbir kapsama girmez: kesin
    eşleme yapılamayan uyarı yanlış alıcı grubuna gönderilmez; anlık yoldan (işletme alıcısı) gider."""
    santraller = [s for s in (ham.get("santraller") or []) if isinstance(s, dict) and (secici is None or secici(s))]
    p8 = {str(s.get("id", ""))[:8] for s in santraller} - set(belirsiz)
    return {**{a: b for a, b in ham.items() if a not in ("santraller", "uyarilar")}, "santraller": santraller,
            "uyarilar": [u for u in (ham.get("uyarilar") or []) if isinstance(u, dict) and _p8(u.get("imza", "")) in p8]}


def kapsama_gore_ayir(ham: dict, kapsam_fn) -> dict[str, dict]:
    """kapsam_fn(santral) → kapsam adı ya da None (bu santral hiçbir özete girmez). Döner {kapsam: o kapsamın hesabı}."""
    adlar = []
    for s in ham.get("santraller") or []:
        k = kapsam_fn(s) if isinstance(s, dict) else None
        if k is not None and str(k) not in adlar:
            adlar.append(str(k))
    bel = belirsiz_kodlar(ham)   # D13.1-09: kesin eşlenemeyen uyarı hiçbir kapsama dağıtılmaz
    return {ad: kapsam_suz(ham, lambda s, _ad=ad: (lambda v: v is not None and str(v) == _ad)(kapsam_fn(s)), bel) for ad in adlar}


# ------------------------------------------------------------------ karar (SAF)
def _kanit(kod: str, s: dict | None) -> tuple[bool, str | None]:
    """(olumlu düzelme kanıtı var mı, yoksa neden değerlendirilemedi). Düzelme yalnız ölçütün bu hesapta ÖLÇÜLDÜĞÜ ve sınır içinde olduğu
    açıkça okunuyorsa verilir; uyarının listede olmaması tek başına kanıt değildir."""
    if s is None:
        return False, "Santral bu hesapta yer almadı."
    if kod == "bozulma":
        d = s.get("bozulma_durum")
        if d == "normal":
            return True, None
        return False, "Karşılaştırma için yeterli geçerli gün yok." if d == "olculemedi" else "Ölçütün durumu bu hesapta okunamadı."
    if kod == "kapsama":
        d = (s.get("kapsama") or {}).get("picp80_durum")
        if d == "hedefte":
            return True, None
        return False, "Kapsama oranı bu hesapta ölçülemedi." if d in (None, "olculemedi") else "Ölçütün durumu bu hesapta okunamadı."
    if kod == "artefakt_yasi":
        from pvquant.services.mod_c_izleme_service import ARTEFAKT_YAS_UYARI_GUN
        yas = (s.get("artefakt") or {}).get("yas_gun")
        if isinstance(yas, (int, float)) and yas <= ARTEFAKT_YAS_UYARI_GUN:
            return True, None
        return False, "Model dosyası yaşı okunamadı."
    return False, "Bu ölçüt için düzelme kuralı tanımlı değil."


def _satir(imza, durum, s, ilk, *, neden=None, ad=None, **ek) -> dict:
    kod = _kod(imza)
    s = s or {}
    out = {"imza": imza, "kod": kod, "durum": durum, "ad": str(s.get("ad") or ad or "Adı okunamayan santral"), "ilk": ilk, "neden": neden,
           "baslik": _BASLIK.get(kod, kod), **ek}
    o = s.get("bozulma_orneklem") or {}
    if kod == "bozulma":
        out.update(w7=s.get("wmape_7g"), w30=s.get("wmape_30g"), fark=s.get("bozulma_pt"), mod=o.get("mod"), n7=o.get("n7"), n30=o.get("n30"),
                   kisa=_aralik_tr(o.get("kisa_aralik")), uzun=_aralik_tr(o.get("uzun_aralik")))
    elif kod == "kapsama":
        po, k = s.get("picp80_orneklem") or {}, s.get("kapsama") or {}
        p = s.get("picp80_7g")
        out.update(picp=None if p is None else p * 100.0, yon=k.get("picp80_durum"), hedef=k.get("picp80_hedef") or [75, 85],
                   n_saat=po.get("n_saat"), n_gun=po.get("n_gun"), belirsizlik=po.get("belirsizlik_pt"))
    elif kod == "artefakt_yasi":
        out.update(yas=(s.get("artefakt") or {}).get("yas_gun"))
    return out


def ozet_karar(ham: dict | None, onceki: dict | None, *, gecis_imzalari=(), diger_aktif: bool = False, belirsiz=frozenset()) -> dict:
    """ham = bir kapsamın gördüğü son mod_c_izleme sonucu (None = bilinmiyor). onceki = o kapsamın önceki özet durumu.
    gecis_imzalari = özet durumu henüz yokken (bayrak ilk açıldığında) eski `izleme_aktif` içindeki özet kodlu imzalar → «devam»
    ({imza: ilk bildirim zamanı} sözlüğü ya da liste). diger_aktif = bu turda özet dışı başka aktif sinyal var mı.
    Döner: gonder, neden, satirlar, durum (teslim kesinleşince yazılacak yeni özet durumu), acik (şimdi açık imzalar), tasinan (değerlendirilemediği
    için açık TUTULAN imzalar), bilinen, hesap."""
    onc = dict(onceki or {})
    once_imza = dict(onc.get("imzalar") or {})
    if not onc.get("hesap"):   # henüz karara bağlanmış hesap yok (bayrak yeni açıldı ya da ilk özet teslim edilemedi)
        _g = gecis_imzalari if isinstance(gecis_imzalari, dict) else {i: None for i in gecis_imzalari}
        once_imza = {i: {"ilk": ilk} for i, ilk in _g.items() if ozet_kodu_mu(i)}   # ilk bildirim zamanı eski kayıtta yoksa None kalır (uydurulmaz)
    once_tasinan = dict(onc.get("tasinan") or {})
    onceki_hepsi = {**once_tasinan, **once_imza}

    def _ayni(neden, bilinen=True):
        return {"gonder": False, "neden": neden, "satirlar": [], "durum": onc, "acik": list(once_imza), "tasinan": list(once_tasinan),
                "bilinen": bilinen, "hesap": onc.get("hesap"), "ilerle": False}

    gecerli, neden = hesap_gecerli(ham, bool(onceki_hepsi))
    if not gecerli:
        return _ayni(neden, False)
    hesap = ham["hesap_zamani"]
    hz, oz = _zaman(hesap), _zaman(onc.get("hesap"))
    if oz is not None and hz <= oz:   # aynı hesap: karar yok. DAHA ESKİ damgalı hesap yeni kanıt değildir → «bilinmiyor» gibi ele alınır
        return _ayni("ayni_hesap", True) if hz == oz else _ayni("eski_hesap", False)

    santraller = [s for s in ham["santraller"] if isinstance(s, dict)]
    s8 = {str(s.get("id", ""))[:8]: s for s in santraller if str(s.get("id", ""))[:8] not in belirsiz}   # D13.1-09: belirsiz kısa kod bir santrale BAĞLANMAZ
    tum = {str(u.get("imza")): u for u in ham["uyarilar"] if isinstance(u, dict) and u.get("imza")}
    simdi_u = {i: u for i, u in tum.items() if ozet_sinifi_mi(u) and _p8(i) not in belirsiz}
    olcum_once = dict(onc.get("olcum") or {})
    satirlar, imzalar, tasinan = [], {}, {}
    for imza in simdi_u:
        eski = onceki_hepsi.get(imza)
        s = s8.get(_p8(imza))
        imzalar[imza] = {"ilk": hesap if eski is None else eski.get("ilk")}
        ek = {}
        if eski is None and _kod(imza) == "bozulma":
            # ilk ölçülebilir gün bozulmanın başlangıcı DEĞİLDİR: önceki hesapta bu santralin kıyası ölçülemiyorduysa bunu açıkça söyle
            ek["ilk_olcum"] = {"olculemedi": True, "normal": False, "bozulma": False}.get(olcum_once.get(_p8(imza)))
        satirlar.append(_satir(imza, "devam" if eski is not None else "yeni", s, imzalar[imza]["ilk"], **ek))
    for imza, eski in onceki_hepsi.items():
        if imza in simdi_u:
            continue
        eski = eski or {}
        s = s8.get(_p8(imza))
        if _p8(imza) in belirsiz:   # D13.1-09: kısa kod artık birden çok santrale uyuyor → ne «düzeldi» ne «önem düzeyi değişti»; uyarı kapatılmaz
            n = int(eski.get("n") or 0) + 1
            birakildi = n >= TASIMA_SINIR_HESAP
            if not birakildi:
                tasinan[imza] = {"ilk": eski.get("ilk"), "ad": eski.get("ad"), "n": n}
            satirlar.append(_satir(imza, "degerlendirilemedi", None, eski.get("ilk"), ad=eski.get("ad"), n=n, birakildi=birakildi,
                                   neden="Aynı kısa kodu paylaşan birden çok santral var; uyarının hangi santrale ait olduğu kesinleşmeden özetlenmez."))
            continue
        if imza in tum:   # aynı imza bu hesapta özet sınıfı DIŞINDA (ör. kritik seviyeye yükseldi): özet susturmaz, düzeldi de demez
            satirlar.append(_satir(imza, "yukseldi", s, eski.get("ilk"), ad=eski.get("ad"), seviye=str(tum[imza].get("seviye") or "bilinmiyor")))
            continue
        duzeldi, neden_d = _kanit(_kod(imza), s)
        if duzeldi:
            satirlar.append(_satir(imza, "duzeldi", s, eski.get("ilk"), ad=eski.get("ad")))
            continue
        n = int(eski.get("n") or 0) + 1
        birakildi = n >= TASIMA_SINIR_HESAP
        if not birakildi:
            tasinan[imza] = {"ilk": eski.get("ilk"), "ad": eski.get("ad"), "n": n}
        satirlar.append(_satir(imza, "degerlendirilemedi", s, eski.get("ilk"), neden=neden_d, ad=eski.get("ad"), n=n, birakildi=birakildi))
    for st in satirlar:   # santral adı durumda taşınır: santral listeden çıkarsa ana metne iç kimlik yazılmasın
        hedef = imzalar.get(st["imza"]) or tasinan.get(st["imza"])
        if hedef is not None and not hedef.get("ad"):
            hedef["ad"] = st["ad"]
    olcum = {**olcum_once, **{p: s.get("bozulma_durum") for p, s in s8.items() if s.get("bozulma_durum")}}
    tsi_gun = hz.astimezone(TSI).date().isoformat()
    sira = int(onc.get("gun_sira") or 0) + 1 if onc.get("gun") == tsi_gun else 1
    durum = {"hesap": hesap, "imzalar": imzalar, "tasinan": tasinan, "olcum": olcum, "gun": tsi_gun, "gun_sira": sira}
    ortak = {"satirlar": satirlar, "durum": durum, "acik": list(imzalar), "tasinan": list(tasinan), "bilinen": True, "hesap": hesap, "ilerle": True,
             "gun_sira": sira, "diger_aktif": bool(diger_aktif)}   # D13.3-12: özet DIŞINDA açık sinyal var mı (metin genel iddiada bulunmasın)
    if not satirlar:
        return {**ortak, "gonder": False, "neden": "uyari_yok"}
    # yalnız daha önce bildirilmiş «değerlendirilemedi» satırları varsa ve başka değişiklik yoksa: sessiz gün, yeni mesaj yok
    haber = [s for s in satirlar if not (s["durum"] == "degerlendirilemedi" and s.get("n", 1) > 1 and not s.get("birakildi"))]
    if not haber:
        return {**ortak, "gonder": False, "neden": "degisiklik_yok"}
    if all(s["durum"] == "duzeldi" for s in satirlar) and not diger_aktif:   # tümü düzeldi → mevcut tek «düzeldi» mektubu (çift mesaj yok)
        return {**ortak, "gonder": False, "neden": "tumu_duzeldi_mevcut_mektup"}
    return {**ortak, "gonder": True, "neden": "yeni_hesap"}


# ------------------------------------------------------------------ metin (deterministik)
def _cumle(st: dict) -> tuple[str, str]:
    """(ana cümle, ayrıntı) — değerler yapılı alanlardan; alan yoksa uydurulmaz."""
    d, k = st["durum"], st["kod"]
    if d == "yukseldi":
        ana = f"Önem düzeyi değişti (şimdi: {st.get('seviye') or 'bilinmiyor'})."
        atif = st.get("anlik")   # D13.1-08: yalnız bu alıcıya bu turda GERÇEKTEN giden anlık mektuba yönlendirilir (bilgi verilmediyse eski metin)
        if atif in (None, "bu_tur"):
            return ana, "Bu uyarı artık özetin dışında izleniyor; kritik uyarılar bu özeti beklemeden ayrıca bildirilir. Uyarı kapanmadı."
        if atif == "baska_alici":
            return ana, "Bu uyarı artık özetin dışında izleniyor. Bu alıcıya ayrı bir anlık bildirim gönderilmedi; düzeyin değiştiği bu özetle bildiriliyor. Uyarı kapanmadı."
        son = _zaman(atif[1]) if isinstance(atif, (tuple, list)) and len(atif) == 2 else None
        if son is not None:
            return ana, ("Bu uyarı artık özetin dışında izleniyor. Bu uyarı için ayrı bir anlık bildirim gönderilmedi; son anlık bildirim "
                         f"{_gun(son)} {son.astimezone(TSI).strftime('%H.%M')} TSİ'de, önem düzeyi değişmeden önce gönderilmişti. "
                         "Düzeyin değiştiği ilk kez bu özetle bildiriliyor. Uyarı kapanmadı.")
        return ana, "Bu uyarı artık özetin dışında izleniyor. Bu uyarı için ayrı bir anlık bildirim gönderilmedi; düzeyin değiştiği bu özetle bildiriliyor. Uyarı kapanmadı."
    if d == "degerlendirilemedi":
        if st.get("birakildi"):
            return (f"Art arda {st.get('n')} hesapta değerlendirilemedi; uyarı takipten çıkarıldı.",
                    (st.get("neden") or "") + " Bu bir düzelme değildir; ölçüt yeniden ölçülebildiğinde sınırı aşıyorsa yeni uyarı olarak bildirilir.")
        return "Bu hesapta değerlendirilemedi.", (st.get("neden") or "") + " Önceki uyarı kapatılmadı."
    if k == "bozulma":
        w7, w30, f = st.get("w7"), st.get("w30"), st.get("fark")
        if d == "duzeldi":
            ana = "Uyarı sınırının altına döndü." + (f" Son 7 gün %{_tr(w7)}, karşılaştırma dönemi %{_tr(w30)}." if w7 is not None and w30 is not None else "")
        elif w7 is None or w30 is None:
            ana = "Arttı; sayısal değer bu kayıtta yok."
        else:
            ana = f"Son 7 günde %{_tr(w7)}. Karşılaştırma döneminde %{_tr(w30)}" + (f", fark +{_tr(f)} puan." if f is not None else ".")
        ay = (f"Ölçüt Mod {st.get('mod') or '?'} WMAPE, günlük değerlerin ortalaması. Son dönem {st.get('kisa') or '?'}, {st.get('n7') if st.get('n7') is not None else '?'} geçerli gün. "
              f"Karşılaştırma dönemi {st.get('uzun') or '?'}, {st.get('n30') if st.get('n30') is not None else '?'} geçerli gün.")
        if d == "yeni":
            ilk = st.get("ilk_olcum")
            if ilk is True:
                ay += " Karşılaştırma bu hesapta ilk kez yapılabildi; önceki hesapta yeterli geçerli gün yoktu. Bu tarih hatanın başladığı gün değildir."
            elif ilk is False:
                ay += " Önceki hesapta ölçüt sınırın altındaydı."
            else:
                ay += " Bu ilk bildirimdir; hatanın bu tarihte başladığını göstermez."
        return ana, ay
    if k == "kapsama":
        p, h = st.get("picp"), st.get("hedef") or [75, 85]
        hedef = f"%{float(h[0]):.0f}–{float(h[1]):.0f}"
        if d == "duzeldi":
            ana = "Hedef aralığa döndü" + (f": %{p:.0f} (hedef {hedef})." if p is not None else ".")
        else:
            yon = {"genis": "Aralık gereğinden geniş.", "dar": "Aralık gereğinden dar."}.get(st.get("yon"), "")
            ana = (f"Oran %{p:.0f}, hedef {hedef}. {yon}" if p is not None else f"Oran hedef {hedef} dışında. {yon}").strip()
        ay = "Ölçüt PICP80: ölçümlerin P10–P90 tahmin aralığı içinde kalan payı, günlük oranların ortalaması. Doğruluk ölçüsü değildir."
        if st.get("n_saat"):
            ay += f" Örneklem {st['n_saat']} saat, {st.get('n_gun')} gün"
            ay += f"; örneklem belirsizliği yaklaşık ±{_tr(st['belirsizlik'])} puan." if st.get("belirsizlik") is not None else "."
            ay += " Saat sayısı iç bant (P25–P75) kaydından alınır; P10–P90 aralığının kendi saat sayısı farklı olabilir."
        elif st.get("n_gun") is not None:
            ay += f" Örneklem {st['n_gun']} gün; saat sayısı kayıtlı değil."
        return ana, ay
    if k == "artefakt_yasi":
        yas = st.get("yas")
        if d == "duzeldi":
            return "Model dosyası yenilendi.", f"Yaş {yas} gün." if yas is not None else ""
        return (f"Etkin model dosyası {yas} günlük; yenileme sınırı aşıldı." if yas is not None else "Etkin model dosyası yenileme sınırını aştı."), ""
    return "Ayrıntı iş günlüğünde.", ""


_YALNIZ_KAPANAN = ("Bu özet yalnız aşağıdaki satırın kapandığını bildirir; başka uyarıların durumu hakkında bilgi vermez.",
                   "Bu özet yalnız aşağıdaki satırların kapandığını bildirir; başka uyarıların durumu hakkında bilgi vermez.")


def _kontrol(satirlar: list[dict], diger_aktif: bool = False) -> str:
    """En üstteki «ne kontrol edilmeli» cümlesi: önce önem düzeyi değişen, sonra yeni hata artışı (en büyük fark), devam eden, kapsama.
    D13.3-12 (D13-15): özetin satırları kapanmışken özet DIŞINDA açık bir sinyal varsa (`diger_aktif`: anlık yoldaki kritik uyarı, iş hatası,
    başka kapsamın uyarısı) genel «İşlem gerekmiyor» iddiası YAZILMAZ; yalnız bu satırların kapandığı söylenir. Öteki sinyalin ne olduğu,
    sayısı ve santrali metne girmez (başka alıcı kapsamına ait olabilir)."""
    yuk = [s for s in satirlar if s["durum"] == "yukseldi"]
    if yuk:
        if any(s.get("anlik") in (None, "bu_tur") for s in yuk):
            return "Önem düzeyi değişen uyarı için ayrıca gönderilen anlık bildirimi inceleyin."
        return "Önem düzeyi değişen uyarıyı aşağıdaki satırdan inceleyin; bu uyarı için ayrı bir anlık bildirim gönderilmedi."   # D13.1-08
    acik = [s for s in satirlar if s["durum"] in ("yeni", "devam")]
    boz = sorted([s for s in acik if s["kod"] == "bozulma"], key=lambda s: (s["durum"] != "yeni", -(s.get("fark") or 0)))
    if boz:
        b = boz[0]
        m = f"Önce {b['ad']} santralinde {b.get('kisa') or 'son 7 gün'} ölçüm eksiklerini ve saatlik tahmin farklarını inceleyin."
        digerleri = []
        for s in boz[1:]:
            if s["ad"] not in digerleri and s["ad"] != b["ad"]:
                digerleri.append(s["ad"])
        if digerleri:
            m += " Ardından " + ", ".join(digerleri[:3]) + (" santralini" if len(digerleri) == 1 else " santrallerini") + " kontrol edin."
        return m
    if any(s["kod"] == "kapsama" for s in acik):
        return "Acil işlem gerekmiyor. Tahmin aralığı ayarını bir sonraki kalibrasyon gözden geçirmesinde değerlendirin."
    if any(s["kod"] == "artefakt_yasi" for s in acik):
        return "Model dosyasının yenilenmesini planlayın."
    if any(s["durum"] == "degerlendirilemedi" for s in satirlar):
        return "Değerlendirilemeyen ölçütler için veri akışını ve geçerli gün sayısını kontrol edin."
    if diger_aktif:
        return _YALNIZ_KAPANAN[len(satirlar) > 1]
    return "İşlem gerekmiyor."


_TESLIM_NOT = {"belirsiz": "Önceki özetin teslimi doğrulanamadı; bu özet güncel durumu tam olarak içerir.",
               "kismi": "Önceki özet alıcıların bir kısmına ulaşmadı; bu özet güncel durumu tam olarak içerir."}


def model(karar: dict, *, onceki_teslim: str | None = None) -> dict:
    """Şablon modeli. Santral adına göre gruplanır; grup içinde önem düzeyi değişen → yeni → devam → düzeldi → değerlendirilemedi."""
    atif = karar.get("anlik") if isinstance(karar.get("anlik"), dict) else {}
    st = sorted(({**s, "anlik": atif[s["imza"]]} if s["imza"] in atif else s for s in karar["satirlar"]),
                key=lambda s: (s["ad"].casefold(), DURUM_SIRA.index(s["durum"]), s["kod"]))
    say = {d: sum(1 for s in st if s["durum"] == d) for d in DURUM_SIRA}
    acik = say["yeni"] + say["devam"]
    santral_n = len({s["ad"] for s in st if s["durum"] in ("yeni", "devam")}) or len({s["ad"] for s in st})
    hz = _zaman(karar["hesap"])
    parca = [f"{say[d]} {DURUM_AD[d].lower()}" for d in DURUM_SIRA if say[d]]
    # D13.3-12 (D13-15): «Açık izleme uyarısı yok» GENEL bir iddiadır; yalnız özetin izlediği her satır kapanmışken ve özet dışında açık sinyal
    # yokken yazılır. Önem düzeyi değişen (kritiğe yükselen), değerlendirilemeyen (kapatılmamış) satır ya da özet dışı açık sinyal varken
    # başlık yalnız bu özetin satırlarını anlatır.
    diger = bool(karar.get("diger_aktif"))
    if acik:
        baslik = f"{santral_n} santralde {acik} izleme uyarısı"
    elif say["yukseldi"]:
        baslik = f"{say['yukseldi']} uyarının önem düzeyi değişti"
    elif say["degerlendirilemedi"]:
        baslik = f"{say['degerlendirilemedi']} izleme uyarısı değerlendirilemedi"
    elif diger and say["duzeldi"]:
        baslik = f"{say['duzeldi']} izleme uyarısı kapandı"
    else:
        baslik = "Açık izleme uyarısı yok"
    gruplar: dict[str, list] = {}
    for s in st:
        ana, ay = _cumle(s)
        gruplar.setdefault(s["ad"], []).append({**s, "ana": ana, "ayrinti": ay.strip(), "etiket": DURUM_AD[s["durum"]],
                                               "ilk_gun": _gun(_zaman(s["ilk"])) if _zaman(s.get("ilk")) else None})
    sira = int(karar.get("gun_sira") or 1)
    tsi = hz.astimezone(TSI).strftime("%H.%M")
    return {"baslik": baslik, "degisim": "Durum: " + ", ".join(parca) + ".", "kontrol": _kontrol(st, diger), "gruplar": gruplar, "say": say, "acik": acik,
            "diger_aktif": diger,
            "santral_n": santral_n, "gun": _gun(hz, yil=True), "gun_kisa": _gun(hz), "tsi": tsi, "utc_tam": hz.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "gun_sira": sira, "ikinci_hesap": (f"Bu, {_gun(hz)} günü için {sira}. izleme hesabıdır ({tsi} TSİ). Aynı günün önceki hesabı ayrıca değerlendirilmişti."
                                               if sira > 1 else None),
            "teslim_notu": _TESLIM_NOT.get(onceki_teslim),
            "rozet": "İnceleme gerekiyor" if (acik or say["yukseldi"]) else ("Değerlendirme eksik" if say["degerlendirilemedi"] else "Bilgi")}


def konu(m: dict) -> str:
    ek = f" · {m['gun_kisa']}" + (f", günün {m['gun_sira']}. hesabı {m['tsi']}" if m["gun_sira"] > 1 else "")
    if m["acik"]:
        return f"[PVQuant] {m['santral_n']} santralde {m['acik']} izleme uyarısı" + (f" ({m['say']['yeni']} yeni)" if m["say"]["yeni"] else " (yeni yok)") + ek
    if m["say"]["yukseldi"]:
        return f"[PVQuant] İzleme özeti: {m['say']['yukseldi']} uyarının önem düzeyi değişti" + ek
    if m["say"]["degerlendirilemedi"]:   # D13.3-12: değerlendirilemeyen uyarı KAPATILMAMIŞTIR → «açık uyarı yok» denmez
        return f"[PVQuant] İzleme özeti: {m['say']['degerlendirilemedi']} uyarı değerlendirilemedi" + ek
    if m.get("diger_aktif") and m["say"]["duzeldi"]:   # D13.3-12 (D13-15): özet dışında açık sinyal var → yalnız kapanan satır bildirilir
        return f"[PVQuant] İzleme özeti: {m['say']['duzeldi']} uyarı kapandı" + ek
    return "[PVQuant] İzleme özeti: açık uyarı yok" + ek


_ALT = ("Bu özet, başarıyla tamamlanan her yeni izleme hesabı için bir kez gönderilir; olağan düzende bu günde bir hesaptır. Aynı gün ikinci bir hesap "
        "yapılırsa onun özeti ayrıca gönderilir. Aynı hesap yeniden tarandığında özet yinelenmez. Kritik uyarılar ve iş hataları bu özeti beklemeden ayrıca bildirilir.")


def _ek_satir(st: dict) -> str:
    return st["ayrinti"] + (f" İlk bildirim {st['ilk_gun']}." if st["durum"] in ("devam", "duzeldi", "degerlendirilemedi", "yukseldi") and st.get("ilk_gun") else "")


def duz_metin(m: dict) -> str:
    s = [m["baslik"], "", m["degisim"]]
    if m["ikinci_hesap"]:
        s += ["", m["ikinci_hesap"]]
    s += ["", "Ne kontrol edilmeli", m["kontrol"]]
    for ad, satirlar in m["gruplar"].items():
        s += ["", ad]
        for st in satirlar:
            s.append(f"[{st['etiket']}] {st['baslik']}: {st['ana']}")
            ek = _ek_satir(st).strip()
            if ek:
                s.append("  " + ek)
    s += ["", f"İzleme hesabı {m['gun']}, {m['tsi']} TSİ.", _ALT]
    if m.get("teslim_notu"):
        s.append(m["teslim_notu"])
    s += ["", f"Teknik not: hesap zamanı {m['utc_tam']} UTC. Ayrıntı: Hizmet sağlığı sayfası ve iş günlüğü."]
    return "\n".join(s) + "\n"


# Renkler panelin açık yüz rol jetonlarından (.claude/skills/pvquant-tasarim/referans/jetonlar.md «Renk rolleri»): uyarı (dikkat) / başarı /
# kritik (dolu) / nötr. Grafik amberi ve etkileşim mavisi KULLANILMAZ (bağlantı, düğme ve grafik yok). Ağırlık merdiveni 400/600.
_ROZET = {"yukseldi": ("#B3452B", "#FFFFFF"), "yeni": ("#FBF0DC", "#8A5206"), "devam": ("#F3F5FA", "#3B4458"), "duzeldi": ("#E8F3EC", "#166534"),
          "degerlendirilemedi": ("#F3F5FA", "#3B4458")}
_METIN, _IKINCIL, _SOLUK, _ZEMIN, _KART, _KENAR, _YUZEY = "#111827", "#3B4458", "#5F6982", "#EAEEF5", "#FFFFFF", "#D2D9E6", "#F3F5FA"
_FONT = "Inter,Arial,Helvetica,sans-serif"
_SAR = "word-break:break-word;overflow-wrap:anywhere"
_P = f"margin:0 0 10px;color:{_IKINCIL};font-size:15px;line-height:1.55;{_SAR}"


def _rozet_html(metin: str, zemin: str, yazi: str, e) -> str:
    return (f'<span style="display:inline-block;padding:3px 9px;border-radius:4px;border:1px solid {_KENAR if zemin == _YUZEY else zemin};'
            f'font-size:13px;line-height:1.4;background:{zemin};color:{yazi};font-weight:600">{e(metin)}</span>')


def html_govde(m: dict, baslik_konu: str) -> str:
    e = _html.escape
    g = []
    for ad, satirlar in m["gruplar"].items():
        g.append(f'<h2 style="font-size:17px;line-height:1.35;color:{_METIN};margin:24px 0 10px;font-weight:600;{_SAR}">{e(ad)}</h2>')
        for st in satirlar:
            g.append(f'<p style="margin:0 0 6px">{_rozet_html(st["etiket"], *_ROZET[st["durum"]], e)} '
                     f'<span style="font-size:15px;font-weight:600;color:{_METIN}">{e(st["baslik"])}</span></p>')
            g.append(f'<p style="margin:0 0 6px;color:{_METIN};font-size:16px;line-height:1.5;{_SAR}">{e(st["ana"])}</p>')
            ek = _ek_satir(st).strip()
            g.append(f'<p style="margin:0 0 14px;color:{_SOLUK};font-size:13px;line-height:1.55;{_SAR}">{e(ek)}</p>' if ek else '<div style="height:8px;line-height:8px">&nbsp;</div>')
    ikinci = f'<p style="{_P}">{e(m["ikinci_hesap"])}</p>' if m["ikinci_hesap"] else ""
    teslim = f'<p style="{_P}">{e(m["teslim_notu"])}</p>' if m.get("teslim_notu") else ""
    zemin, yazi = _ROZET["yukseldi"] if m["say"]["yukseldi"] else (_ROZET["yeni"] if m["acik"] else _ROZET["degerlendirilemedi"])
    return (
        '<!doctype html><html lang="tr"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{e(baslik_konu)}</title></head><body style="margin:0;background:{_ZEMIN};padding:20px 10px;font-family:{_FONT}">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="width:100%;max-width:620px;margin:0 auto;background:{_KART};border:1px solid {_KENAR};border-radius:8px;font-family:{_FONT};color:{_METIN};table-layout:fixed">'
        f'<tr><td style="padding:18px 22px;border-bottom:1px solid {_KENAR}"><span style="font-size:18px;font-weight:600;color:{_METIN}">PVQuant</span>'
        f'<div style="color:{_SOLUK};font-size:13px;line-height:1.55;margin-top:4px">İzleme özeti · {e(m["gun"])}</div></td></tr>'
        '<tr><td style="padding:22px 22px 14px">'
        + _rozet_html(m["rozet"], zemin, yazi, e) +
        f'<h1 style="font-size:22px;line-height:1.3;margin:12px 0 8px;font-weight:600;color:{_METIN};{_SAR}">{e(m["baslik"])}</h1>'
        f'<p style="{_P}">{e(m["degisim"])}</p>' + ikinci +
        f'<table width="100%" role="presentation" cellspacing="0" cellpadding="0" style="background:{_YUZEY};border:1px solid {_KENAR};border-radius:6px;table-layout:fixed"><tr><td style="padding:14px 16px 6px">'
        f'<p style="margin:0 0 4px;color:{_SOLUK};font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase">Ne kontrol edilmeli</p>'
        f'<p style="margin:0 0 10px;color:{_METIN};font-size:15px;line-height:1.55;{_SAR}">{e(m["kontrol"])}</p></td></tr></table>'
        + "".join(g) + teslim + '</td></tr>'
        f'<tr><td style="border-top:1px solid {_KENAR};padding:16px 22px;font-size:13px;line-height:1.6;color:{_SOLUK};{_SAR}">'
        f'İzleme hesabı {e(m["gun"])}, {e(m["tsi"])} TSİ. {e(_ALT)}<br><br>'
        f'Teknik not: hesap zamanı {e(m["utc_tam"])} UTC. Ayrıntı: Hizmet sağlığı sayfası ve iş günlüğü.</td></tr></table></body></html>')


def mesaj_kimligi(kapsam: str, hesap: str, alan: str = "pvquant.invalid") -> str:
    """Belirleyici Message-ID: aynı kapsam + aynı hesap → aynı kimlik. Yalnız İZ sürmek içindir (çift teslim sonradan kanıtlanabilir);
    tek başına tekrar önleme garantisi VERMEZ. Kapsam adı ve santral kimliği kimliğe açık yazılmaz (özet değeri)."""
    h = hashlib.sha256(f"izleme-ozet|{kapsam}|{hesap}".encode()).hexdigest()[:24]
    return f"<izleme-ozet.{h}@{alan}>"


def eposta(karar: dict, *, kapsam: str = VARSAYILAN_KAPSAM, onceki_teslim: str | None = None, alan: str = "pvquant.invalid") -> dict:
    m = model(karar, onceki_teslim=onceki_teslim)
    k = konu(m)
    return {"konu": k, "metin": duz_metin(m), "html": html_govde(m, k), "mesaj_kimligi": mesaj_kimligi(kapsam, str(karar["hesap"]), alan), "model": m}


def yedek_eposta(karar: dict, *, kapsam: str = VARSAYILAN_KAPSAM, alan: str = "pvquant.invalid") -> dict:
    """Şablon üretilemezse kullanılan YALIN düz metin (HTML yok): yalnız durum, santral adı, ölçüt adı. Hiçbir sayısal alan okunmaz; bu yüzden
    bozuk bir alan bu yolu düşüremez. Aynı Message-ID."""
    satir = []
    for s in karar.get("satirlar") or []:
        satir.append(f"- [{DURUM_AD.get(s.get('durum'), str(s.get('durum')))}] {s.get('ad') or 'Adı okunamayan santral'} · {_BASLIK.get(s.get('kod'), str(s.get('kod')))}")
    metin = ("PVQuant izleme özeti (yalın biçim)\n\nAyrıntılı özet metni üretilemedi; uyarıların güncel durumu aşağıdadır. Değerler için Hizmet sağlığı sayfasına "
             "ve iş günlüğüne bakın.\n\n" + "\n".join(satir) + f"\n\nTeknik not: hesap zamanı {karar.get('hesap')}.\n")
    return {"konu": f"[PVQuant] İzleme özeti (yalın biçim): {len(satir)} satır", "metin": metin, "html": None,
            "mesaj_kimligi": mesaj_kimligi(kapsam, str(karar.get("hesap")), alan), "model": None}
