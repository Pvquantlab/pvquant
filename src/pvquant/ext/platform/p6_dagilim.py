"""P6 V2 — 6.4 üye bazlı finansal dağılım belgeleri (SAF çekirdek). Ham hesap yöntemi DEĞİŞMEZ: pay anahtarı mevcut `dagitim.agirliklar` çekirdeğinden gelir;
bu modül yalnız (1) grup payını KURUŞ düzeyinde, deterministik ve izlenebilir biçimde kapatır, (2) üyeye ayrılmış belgeyi kurar.

Kuruş kapatma: her üyenin ham payı kuruşa SIFIRA DOĞRU kesilir; artan kuruşlar SABİT üye sırasına göre (ad, sonra kimlik) baştan birer birer verilir.
100,00 / 3 → 33,34 / 33,33 / 33,33; −100,00 / 3 → −33,34 / −33,33 / −33,33. Σ grup payları = grup EDT (kuruşu kuruşuna).
Kalemler AYRI tutulur: grup payı, bireysel EDT, KÜPST, hizmet/yönetim ücreti. KÜPST üyeler arasında netlenmez. İşaret: artı üye lehine, eksi aleyhine.
Üye belgesi YALNIZ o üyenin payını taşır: diğer üyelerin adı, gücü, tutarı, pay oranı, üye sayısı ve grup toplamı YOKTUR (toplamdan türetilebilir veri sızmaz).
Belgeli ve doğrulanmış sözleşme yoksa etiket zorunlu olarak «Varsayımsal maliyet dağılımı»dır. Belge fatura DEĞİLDİR."""
from __future__ import annotations

import hashlib
import json
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from pvquant.ext.platform import dagitim as dg
from pvquant.ext.platform import p6_cikti, p6_k1

SURUM = "p6-dagilim-1"
KURUS = Decimal("0.01")
FATURA_NOTU = "Bu belge fatura değildir; PVQuant'ın yeniden hesabıdır. Kurum ya da grup yöneticisinin resmî belgesinin yerine geçmez."
PERSPEKTIF_AD = {"bagimsiz": "Bağımsız (grup olmasaydı)", "dsg_ici": "Grup içinde netleşen", "sozlesmeye_gore": "Sözleşmeye göre paylaştırılan"}


class DagilimHatasi(ValueError):
    pass


def D(v) -> Decimal:
    return v if isinstance(v, Decimal) else Decimal(str(v))


def tl(d) -> str | None:
    return None if d is None else str(D(d).quantize(KURUS, rounding=ROUND_HALF_UP))


def tr_tl(d) -> str:
    if d is None:
        return "—"
    q = D(d).quantize(KURUS, rounding=ROUND_HALF_UP)
    tam, kesir = f"{abs(q):.2f}".split(".")
    grup = ""
    while len(tam) > 3:
        grup = "." + tam[-3:] + grup; tam = tam[:-3]
    return ("−" if q < 0 else "") + tam + grup + "," + kesir


def sabit_sira(uyeler: list[dict]) -> list[dict]:
    """Sabit üye sırası: ad (büyük/küçük harf duyarsız), sonra santral kimliği. Aynı girdi her zaman aynı sırayı verir."""
    return sorted(uyeler, key=lambda u: (str(u["ad"]).casefold(), str(u["plant_id"])))


def kurus_kapat(toplam, ham: list[tuple[str, Decimal]]) -> tuple[dict[str, Decimal], dict]:
    """ham: [(anahtar, ham pay tutarı)] SABİT sırada. Döner ({anahtar: kuruşa kapatılmış tutar}, iz). Σ çıktı = toplam (kuruşa yuvarlanmış)."""
    hedef = D(toplam).quantize(KURUS, rounding=ROUND_HALF_UP)
    kesik = {a: D(v).quantize(KURUS, rounding=ROUND_DOWN) for a, v in ham}
    artik = int(((hedef - sum(kesik.values(), Decimal(0))) / KURUS).to_integral_value())
    adim = KURUS if artik > 0 else -KURUS
    verilen: list[str] = []
    if ham:
        for i in range(abs(artik)):
            a = ham[i % len(ham)][0]
            kesik[a] += adim; verilen.append(a)
    return kesik, {"hedef_tl": tl(hedef), "artik_kurus": artik, "verilen": verilen,
                   "kural": "ham pay kuruşa sıfıra doğru kesilir; artan kuruşlar sabit üye sırasına göre baştan birer birer verilir"}


def dagilim_kur(grup_edt_tl, uyeler: list[dict], yontem: str = "esit", parametreler: dict | None = None, sozlesme: dict | None = None, tur: str = "dsg",
                uyelikler_onayli: bool | None = None, donem: str | None = None, grup: str | None = None, k1_etiketi: str | None = None, kaynak: dict | None = None) -> dict:
    """Yetkili toplu görünüm (grup toplamı YALNIZ burada). uyeler[i]: {plant_id, ad, edt_bireysel_tl, kupst_tl, ucret_tl (işaretli net etki), edt_tek_tl?,
    grup_payi_mwh?, uretim_mwh?, sapma_mwh?, uye_tenant_id?}. Pay anahtarı mevcut çekirdekten (`dagitim.agirliklar`); payda sıfırsa ya da paylar geçersizse
    «hesaplanamadı» — eşit paya DÜŞÜLMEZ. Ücret alanı zaten işaretli net etkidir; ikinci kez düşülmez."""
    sirali = sabit_sira(uyeler)
    if len({str(u["plant_id"]) for u in sirali}) != len(sirali):
        raise DagilimHatasi("Aynı santral dağılımda iki kez yer alamaz.")
    etiket, nitelik, etiket_notu = dg.sozlesme_etiketi(sozlesme, uyelikler_onayli)
    if k1_etiketi:
        # Bağımsız denetim (P22, K-1): teyitsiz 2027 döneminde pay kesin üye payı DEĞİLDİR. Etiket zorunlu olarak ön hesaptır ve nitelik senaryodur; sözleşme doğrulanmış
        # olsa bile «Sözleşmeye dayalı dağılım» yazılmaz. Sözleşmenin kendi notu korunur, önüne kullanım notu gelir.
        etiket, nitelik, etiket_notu = p6_k1.ETIKET, dg.fn.Nitelik.SENARYO, f"{p6_k1.KULLANIM_NOTU} {etiket_notu}"
    ust = {"surum": SURUM, "donem": donem, "grup": grup, "yontem": yontem, "yontem_adi": dg.YONTEM_AD.get(yontem, yontem), "etiket": etiket, "etiket_notu": etiket_notu,
           "nitelik": nitelik.value, "birim": "TL", "isaret": "artı üye lehine, eksi aleyhine", "k1": k1_etiketi, "kaynak": kaynak or {}, "fatura_notu": FATURA_NOTU,
           "sozlesme": ({k: sozlesme.get(k) for k in ("id", "dogrulama", "belge_adi", "gecerli_bas", "gecerli_bit")} if sozlesme else None)}
    if grup_edt_tl is None or not sirali:
        return {**ust, "durum": "hesaplanamadi", "neden": "Grup tutarı ya da üye yok.", "uyeler": [], "toplamlar": None}
    g = D(grup_edt_tl).quantize(KURUS, rounding=ROUND_HALF_UP)
    cekirdek = {str(u["plant_id"]): {"plant_id": str(u["plant_id"]), "grup_payi_mwh": u.get("grup_payi_mwh"), "uretim_mwh": u.get("uretim_mwh"), "sapma_mwh": u.get("sapma_mwh")} for u in sirali}
    try:
        pay, notlar = dg.agirliklar(cekirdek, yontem, parametreler or {}, tur)
    except ValueError as e:
        if g == 0 and yontem in ("sapma", "uretim"):
            pay, notlar = {k: 0.0 for k in cekirdek}, ["anahtar paydası sıfır ve grup tutarı 0: dağıtılacak tutar yok"]
        else:
            return {**ust, "durum": "hesaplanamadi", "neden": f"Dağılım hesaplanamadı: {e}. Eşit paya geçilmedi.", "uyeler": [], "toplamlar": {"grup_edt_tl": tl(g)},
                    "dagitilamayan_tl": tl(g)}
    kapali, iz = kurus_kapat(g, [(str(u["plant_id"]), g * D(repr(float(pay[str(u["plant_id"])])))) for u in sirali])
    satirlar = []
    for i, u in enumerate(sirali):
        pid = str(u["plant_id"])
        bireysel = D(u.get("edt_bireysel_tl") or 0).quantize(KURUS, rounding=ROUND_HALF_UP)
        kupst = -abs(D(u.get("kupst_tl") or 0)).quantize(KURUS, rounding=ROUND_HALF_UP) if u.get("kupst_tl") is not None else None
        ucret = D(u.get("ucret_tl") or 0).quantize(KURUS, rounding=ROUND_HALF_UP)
        net = kapali[pid] + bireysel + (kupst or Decimal(0)) + ucret
        satirlar.append({"sira": i + 1, "plant_id": pid, "ad": u["ad"], "uye_tenant_id": u.get("uye_tenant_id"), "pay": round(float(pay[pid]), 6),
                         "grup_payi_tl": tl(kapali[pid]), "bireysel_edt_tl": tl(bireysel), "kupst_tl": tl(kupst), "ucret_tl": tl(ucret), "net_tl": tl(net),
                         "kurus_artigi_aldi": iz["verilen"].count(pid), "bagimsiz_edt_tl": tl(u.get("edt_tek_tl")) if u.get("edt_tek_tl") is not None else None,
                         "dsg_ici_tl": tl(kapali[pid] + bireysel), "temel": {k: u.get(k) for k in ("grup_payi_mwh", "uretim_mwh", "sapma_mwh") if u.get(k) is not None}})

    def top(alan):
        return sum((D(s[alan]) for s in satirlar if s[alan] is not None), Decimal(0))
    toplamlar = {"grup_edt_tl": tl(g), "grup_paylari_toplami_tl": tl(top("grup_payi_tl")), "bireysel_edt_tl": tl(top("bireysel_edt_tl")), "kupst_tl": tl(top("kupst_tl")),
                 "ucret_tl": tl(top("ucret_tl")), "uyeler_net_tl": tl(top("net_tl"))}
    return {**ust, "durum": "ok", "uyeler": satirlar, "toplamlar": toplamlar, "kontrol": {"grup_paylari_esit": top("grup_payi_tl") == g, "kurus_kapatma": iz},
            "notlar": [etiket_notu, dg.NOT_KUPST, "Bireysel EDT, KÜPST ve ücretler pay dışındadır; grup tutarı ile bireysel tutar iki kez sayılmaz.", *notlar]}


def uye_belgesi(d: dict, plant_id: str, revizyon: int = 1) -> dict:
    """Üyeye ayrılmış belge içeriği: YALNIZ bu üyenin kalemleri. Grup toplamı, pay oranı, üye sayısı, diğer üyelerin hiçbir alanı ve kuruş kapatma izi YOKTUR."""
    if d.get("durum") != "ok":
        raise DagilimHatasi("Dağılım hesaplanamadı; üye belgesi üretilmez.")
    s = next((x for x in d["uyeler"] if x["plant_id"] == str(plant_id)), None)
    if s is None:
        raise DagilimHatasi("Santral bu dağılımın üyesi değil.")
    kalemler = [{"kod": "grup_payi", "ad": "Grup dengesizlik tutarından payınız", "tutar_tl": s["grup_payi_tl"]},
                {"kod": "bireysel_edt", "ad": "Bireysel dengesizlik tutarınız", "tutar_tl": s["bireysel_edt_tl"]},
                {"kod": "kupst", "ad": "KÜPST (santral bazında; grup içinde netleşmez)", "tutar_tl": s["kupst_tl"]},
                {"kod": "ucret", "ad": "Hizmet ve yönetim ücreti", "tutar_tl": s["ucret_tl"]}]
    return {"surum": SURUM, "belge_turu": "uye_dagilim_belgesi", "etiket": d["etiket"], "etiket_notu": d["etiket_notu"], "nitelik": d["nitelik"], "donem": d["donem"],
            "grup": d["grup"], "revizyon": int(revizyon), "uye": {"plant_id": s["plant_id"], "ad": s["ad"]}, "anahtar": {"yontem": d["yontem"], "ad": d["yontem_adi"], "temel": s["temel"]},
            "kalemler": kalemler, "net_tl": s["net_tl"], "birim": "TL", "isaret": d["isaret"], "k1": d["k1"],
            "perspektifler": {"bagimsiz": {"ad": PERSPEKTIF_AD["bagimsiz"], "tutar_tl": s["bagimsiz_edt_tl"]}, "dsg_ici": {"ad": PERSPEKTIF_AD["dsg_ici"], "tutar_tl": s["dsg_ici_tl"]},
                              "sozlesmeye_gore": {"ad": PERSPEKTIF_AD["sozlesmeye_gore"], "tutar_tl": s["grup_payi_tl"]}},
            "gerekce": "Grup tutarından payınız seçili anahtarla hesaplandı ve kuruş düzeyinde kapatıldı. Bireysel tutar, KÜPST ve ücret ayrı kalemlerdir.",
            "sozlesme": d["sozlesme"], "kaynak": d["kaynak"], "fatura_notu": FATURA_NOTU}


def icerik_ozeti(belge: dict) -> str:
    return hashlib.sha256(json.dumps(belge, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _ust(b: dict, durum: str | None) -> list[str]:
    u = [b["etiket"], f"Üye: {b['uye']['ad']}", f"Dönem: {b['donem']}", f"Grup: {b['grup'] or '—'}", f"Dağılım anahtarı: {b['anahtar']['ad']}", f"Revizyon: {b['revizyon']}",
         "Birim: TL (artı lehinize, eksi aleyhinize)"]
    if durum:
        u.append(f"Belge durumu: {durum}")
    if b.get("k1"):
        u.append(b["k1"])
    return u


def belge_json(b: dict, durum: str | None = None) -> bytes:
    return json.dumps({**b, "belge_durumu": durum}, ensure_ascii=False, indent=1).encode("utf-8")


def belge_xlsx(b: dict, durum: str | None = None) -> bytes:
    """Tek görünür sayfa; gizli sayfa ve başka üyeye ait hücre yok."""
    satirlar = [[k["ad"], (float(k["tutar_tl"]) if k["tutar_tl"] is not None else None)] for k in b["kalemler"]] + [["Net", float(b["net_tl"])]]
    return p6_cikti.xlsx([{"ad": "Üye belgesi", "ust": _ust(b, durum) + [b["etiket_notu"], b["fatura_notu"]], "basliklar": ["Kalem", "Tutar (TL)"], "satirlar": satirlar}],
                         "Üye dağılım belgesi")


def belge_pdf(b: dict, durum: str | None = None) -> bytes:
    return p6_cikti.pdf("Üye dağılım belgesi", _ust(b, durum),
                        [{"baslik": "Kalemler", "basliklar": ["Kalem", "Tutar (TL)"], "satirlar": [[k["ad"], tr_tl(k["tutar_tl"])] for k in b["kalemler"]] + [["Net", tr_tl(b["net_tl"])]]},
                         {"baslik": "Üç bakış", "basliklar": ["Bakış", "Tutar (TL)"], "satirlar": [[v["ad"], tr_tl(v["tutar_tl"])] for v in b["perspektifler"].values()]},
                         {"baslik": "Gerekçe", "paragraflar": [b["gerekce"], b["etiket_notu"]]}], [b["fatura_notu"]])
