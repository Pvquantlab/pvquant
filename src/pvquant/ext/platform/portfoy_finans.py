"""v2.594 (Faz 3 F3-G) → Faz 3 tur 2 P1 (04.12.2026) — PORTFÖY FİNANSAL BİRLEŞTİRME (saf; DB yok; formül yok): Faz 2 FEM santral özetlerini
(anında ya da kayıtlı) ve DSG bakışlarını aynı dönem ve aynı sözlükle portföy satırlarına derler.

Kurallar (02 §7 FD-01…FD-09, NS-01…NS-09):
- FD-01/FD-02: santral tutarları YALNIZ nakit merceğinin bileşenlerinden (`mercekler.nakit.bilesenler`, F0 sonrası `cikti_surumu` ≥ 1.2) toplanır;
  F0 öncesi biçimli kayıt (gelir UEVM×PTF + brüt EDT aynı listede) TOPLANMAZ, «eski biçim» notuyla dışarıda kalır (F-01 çift sayımı).
- FD-03: portföy bileşenleri `taban` taşır; `finans.toplam` taban bekçisi portföyde de çalışır (uevm_ptf + edt_brut aynı toplamda → ValueError).
- FD-04/NS-04: DSG ya da toplayıcı düzeyindeki dengesizlik tutarı üyelerin tek başına dengesizliğinin YERİNE geçer: `net` = satış + portföy dengesizliği
  (kural tutarı(H) + Σ tek başına(H dışı)) + KÜPST (+ yönetim ücreti, yalnız «santraller toplamı» görünümünde maliyet); bağımsız `toplam` ayrıca durur.
- FD-05/NS-03: netleşme farkı yalnız ortak saat kümesi H'de (portfoy_dsg_service `bakislar`); bilgi satırıdır, toplanmaz, oran verilmez.
- FD-09: rejim alt toplamları ve santral-saat kapsamı `finansal_etki_service.portfoy_kapsama_saf` ile aynı kuralla.
- NS-07: üyelerden birinin sonucu eksikse başlık «kısmi» ve eksik santraller adlı; eksik 0 sayılmaz.
- Netleşme farkı «kazanç/tasarruf» olarak sunulmaz; «Varsayımsal maliyet dağılımı» etiketi sözleşme doğrulanmadıkça kalır."""
from __future__ import annotations

from pvquant.ext.platform import finans as fn
from pvquant.ext.turkiye import on_hesap as _oh  # K-1 (M4b): ön hesap sunum ve kullanım kuralı

SURUM = "2026-12-04"
CIKTI_ASGARI = 1.2
KOD_GELIR, KOD_EDT, KOD_KUPST, KOD_DSG_ICI, KOD_NETLESME, KOD_DAGILIM, KOD_UCRET = "satis_geliri", "dengesizlik", "kupst", "dengesizlik_dsg", "netlesme_farki", "sozlesmesel_dagilim", "yonetim_ucreti"
TOPLANAN = ((KOD_GELIR, "Enerji satışı"), (KOD_EDT, "Enerji dengesizlik tutarı (bağımsız santral toplamı)"), (KOD_KUPST, "KGÜP sapma tutarı (santral bazında)"))
BILGI = (("uretim_dusuklugu", "Üretim düşüklüğü (gelir kaybı tahmini)"), ("sozlesme_acigi", "Kullanılabilirlik sözleşme açığı"), ("dengesizlik_resmi", "Enerji dengesizlik tutarı (resmî bildirim)"),
         ("kupst_resmi", "KGÜP sapma tutarı (resmî bildirim)"), ("teminat", "Teminat göstergesi"), ("ileri_maruziyet", "İleriye dönük maruziyet (senaryo)"))
SINIF_AD = {"gerceklesen_resmi": "Gerçekleşen (resmî bildirim)", "hesaplanan": "Hesaplanan (yeniden hesap)", "varsayimsal": "Varsayımsal (sözleşme tahmini / senaryo)", "eksik": "Hesaplanamadı"}
NOT_DSG = ("DSG içi dengesizlik tutarı bağımsız santral toplamının yerine geçer; iki tutar toplanmaz. Netleşme farkı yalnız ortak saat kümesinde ve fiziksel karşıt sapmaların "
           "grup içinde netleşmesinden gelir; üyeye düşen kısım sözleşmeyle belirlenir, EPİAŞ faturasıyla karşılaştırılmadan kesinleşmiş tutar değildir.")
NOT_TOPLAM = ("Portföy toplamı = enerji satışı + dengesizlik (bağımsız) + KGÜP sapma tutarı; resmî satırlar, DSG, göstergeler, düşüklük ve maruziyet toplama girmez. "
              "Santralin uzlaştırmada taşımadığı kalemler (ör. dağıtıma bağlı lisanssız santral) da girmez, bilgi satırında gösterilir.")
NOT_ESKI_BICIM = "F0 öncesi biçimli kayıtlı sonuç (cikti_surumu < 1.2): nakit merceği yok, çift sayım riski — toplanmadı; yeniden hesap gerekir."


def _sinif(nitelik: str) -> str:
    return {"resmi": "gerceklesen_resmi", "hesaplanan": "hesaplanan", "sozlesme_tahmini": "varsayimsal", "senaryo": "varsayimsal"}.get(nitelik, "eksik")


def _santral_toplanmaz(b: dict) -> bool:
    """v2.610 (Faz 9 F9-D01): santral FEM'inde `toplanir=False` işaretli bileşen portföy ana toplamına GİRMEZ; ayrı bilgi satırında görünür."""
    return b.get("toplanir") is False


def _cikti_surumu(o: dict | None) -> float:
    try:
        return float(((o or {}).get("meta") or {}).get("cikti_surumu") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def eski_bicim(o: dict | None) -> bool:
    """FD-02: KAYITLI santral sonucu nakit merceği taşımıyorsa (F0 öncesi kayıt; cikti < 1.2) toplanmaz. Kayıtlı olmayan ve mercek taşımayan girdi
    (saf testler, eski çağıranlar) eski biçim sayılmaz: üst düzey `bilesenler` listesi nakit kalemleri olarak okunur (Faz 9 F9-D01 sözleşmesi korunur)."""
    if not o or o.get("hata"):
        return False
    mercek = (o.get("mercekler") or {}).get("nakit")
    if mercek is not None:   # mercek var (bileşen listesi boş olsa da) → sürüm kararı
        return _cikti_surumu(o) < CIKTI_ASGARI
    return bool(o.get("kayitli")) or "cikti_surumu" in (o.get("meta") or {})


def nakit_bilesenler(o: dict | None) -> list[dict]:
    """Santralın toplama giren bileşenleri: YALNIZ nakit merceği (FD-01); eski biçimde boş liste; mercek yoksa (kayıtsız girdi) üst düzey liste."""
    if eski_bicim(o):
        return []
    nakit = ((o.get("mercekler") or {}).get("nakit") or {}).get("bilesenler")
    return list(nakit or (o or {}).get("bilesenler") or [])


def _bilgi_bilesenler(o: dict | None) -> list[dict]:
    return [] if not o or o.get("hata") else list(o.get("bilesenler") or [])


def _topla(ozetler: dict[str, dict | None], kod: str, ad: str, toplanir: bool) -> fn.Bilesen:
    """Aynı kodlu santral bileşenlerinin toplamı. Toplanır satırlar nakit merceğinden (taban taşır), bilgi satırları üst düzey listeden.
    Eksik santral 0 sayılmaz; varsa toplam en iyi hâlde senaryo ve not düşülür; toplanmaz işaretli santral bileşeni atlanır (F9-D01)."""
    var, eksik, nit, al, bo, kap, bek, kur, notlar, haric, tabanlar = [], [], [], 0.0, 0.0, 0, 0, set(), [], [], set()
    kismi_s: list[str] = []   # F-24: kalemi kısmi kapsamlı santraller
    for ad_s, o in ozetler.items():
        if toplanir and eski_bicim(o):
            eksik.append(ad_s); continue
        kaynak = nakit_bilesenler(o) if toplanir else _bilgi_bilesenler(o)
        b = next((x for x in kaynak if x.get("kod") == kod), None)
        if toplanir and b is not None and _santral_toplanmaz(b):
            haric.append(ad_s); continue
        if b is None or b.get("tutar_tl") is None or b.get("nitelik") == "eksik":
            eksik.append(ad_s); continue
        var.append(ad_s); nit.append(fn.Nitelik(b["nitelik"])); al += float(b.get("alacak_tl") or 0.0); bo += float(b.get("borc_tl") or 0.0)
        kap += int(b.get("kapsam_saat") or 0); bek += int(b.get("beklenen_saat") or 0)
        if b.get("kismi"):
            kismi_s.append(ad_s)
        if b.get("kural_surumu"):
            kur.add(str(b["kural_surumu"]))
        if b.get("taban"):
            tabanlar.add(str(b["taban"]))
    if haric:
        notlar.append(f"{len(haric)} santralda bu kalem santral tarafından taşınmaz (ör. dağıtıma bağlı lisanssız santral) — portföy toplamına girmedi, bilgi satırında gösterilir ({', '.join(haric[:5])}).")
    taban = None
    if tabanlar:
        if len(tabanlar) > 1:   # farklı tabanlı santral kalemleri (ör. PTF ve tarife geliri) aynı satırda: bekçi için en kısıtlayıcı tabanı taşı, notta açıkla
            notlar.append("Santrallerde farklı gelir tabanları (" + ", ".join(sorted(tabanlar)) + "); rejim alt toplamları ayrıca verilir.")
        taban = sorted(tabanlar)[0]
    if not var:
        if haric and not eksik:
            return fn.Bilesen(kod, ad, tutar_tl=0.0, alacak_tl=0.0, borc_tl=0.0, nitelik=fn.Nitelik.HESAPLANAN, kaynak="toplama giren santral yok", toplanir=toplanir, notlar=notlar, taban=taban)
        return fn.Bilesen.eksik(kod, ad, "Hiçbir santralda bu kalem hesaplanamadı." if ozetler else "Santral yok.", kaynak="santral toplamı", toplanir=toplanir)
    n = fn.en_zayif(*nit)
    if eksik:
        n = fn.en_zayif(n, fn.Nitelik.SENARYO); notlar.append(f"{len(eksik)} santralda hesaplanamadı ({', '.join(eksik[:5])}); toplam o santraller olmadan, eksik 0 sayılmadı.")
    if kismi_s:   # F-24: santral kalemi kısmi kapsamlıysa portföy kalemi de kısmidir; toplam kesin sunulmaz (finans.toplam)
        notlar.append(f"{len(kismi_s)} santralda bu kalem ölçümü ve programı olan saatlerin yalnız bir bölümünde hesaplandı ({', '.join(kismi_s[:5])}); portföy tutarı kısmidir.")
    return fn.Bilesen(kod, ad, tutar_tl=al - bo, alacak_tl=al, borc_tl=bo, nitelik=n, kaynak=f"{len(var)} santral toplamı", kapsam_saat=kap or None, beklenen_saat=bek or None,
                      kural_surumu=" | ".join(sorted(kur)) or None, toplanir=toplanir, notlar=notlar, taban=taban, kismi=bool(kismi_s))


def _toplanmayan(ozetler: dict[str, dict | None], kod: str, ad: str) -> fn.Bilesen | None:
    """v2.610 (F9-D01): santralde toplanmaz işaretli aynı kodlu bileşenlerin toplamı — yalnız bilgi satırı (toplanir=False); yoksa None."""
    al = bo = 0.0; nit, adlar = [], []
    for ad_s, o in ozetler.items():
        b = next((x for x in nakit_bilesenler(o) if x.get("kod") == kod), None)
        if b is None or not _santral_toplanmaz(b) or b.get("tutar_tl") is None or b.get("nitelik") == "eksik":
            continue
        adlar.append(ad_s); nit.append(fn.Nitelik(b["nitelik"])); al += float(b.get("alacak_tl") or 0.0); bo += float(b.get("borc_tl") or 0.0)
    if not adlar:
        return None
    return fn.Bilesen(f"{kod}_toplanmayan", f"{ad} — santral taşımaz, bilgi amaçlı (toplama girmez)", tutar_tl=al - bo, alacak_tl=al, borc_tl=bo,
                      nitelik=fn.en_zayif(*nit), kaynak=f"{len(adlar)} santral", toplanir=False, notlar=["Santral bu kalemi uzlaştırmada taşımaz; tutar portföy toplamına eklenmez."])


def satirlar(ozetler: dict[str, dict | None], kapasiteler: dict[str, float] | None = None) -> list[dict]:
    """Santral satırları (fe.portfoy satırıyla aynı alanlar; kayıtlı/anında/eski biçim bilgisi; rejim ve kapsam FD-09 için)."""
    out = []
    for ad, o in ozetler.items():
        if not o:
            out.append({"ad": ad, "hata": "özet yok"}); continue
        if o.get("hata"):
            out.append({"ad": ad, "hata": o["hata"]}); continue
        if eski_bicim(o):
            out.append({"ad": ad, "plant_id": o.get("plant_id"), "hata": NOT_ESKI_BICIM, "eski_bicim": True, "kayitli": bool(o.get("kayitli"))}); continue
        nak = {b["kod"]: b for b in nakit_bilesenler(o)}
        u = o.get("uretim") or {}
        gelir_b = nak.get(KOD_GELIR) or {}
        out.append({"ad": ad, "plant_id": o.get("plant_id"), "kapasite_kwp": (kapasiteler or {}).get(ad), "segment": (o.get("meta") or {}).get("segment"),
                    "santral_tasir": (o.get("uzlastirma") or {}).get("santral_tasir"), "kayitli": bool(o.get("kayitli")), "hesap_zamani": (o.get("meta") or {}).get("hesap_zamani"),
                    "rejim": (o.get("mercekler") or {}).get("rejim") or (o.get("meta") or {}).get("rejim") or "ptf",
                    "dengesizlik_sorumlusu": ((o.get("mercekler") or {}).get("dengesizlik_sorumlusu") or {}).get("sorumlu"),
                    "planlanan_mwh": (u.get("planlanan") or {}).get("mwh"), "gerceklesen_mwh": (u.get("gerceklesen") or {}).get("mwh"), "sapma_mwh": (u.get("sapma") or {}).get("mwh"),
                    "sapma_pct": (u.get("sapma") or {}).get("pct"), "kapsama_pct": ((u.get("gerceklesen") or {}).get("kapsama") or {}).get("kapsama_pct"),
                    "kapsam_saat": gelir_b.get("kapsam_saat"), "beklenen_saat": gelir_b.get("beklenen_saat"),
                    "gelir": {k: gelir_b.get(k) for k in ("tutar_tl", "nitelik", "taban")} if KOD_GELIR in nak else None,
                    "dengesizlik": {k: nak[KOD_EDT].get(k) for k in ("tutar_tl", "nitelik", "toplanir", "taban")} if KOD_EDT in nak else None,
                    "kupst": {k: nak[KOD_KUPST].get(k) for k in ("tutar_tl", "nitelik", "toplanir")} if KOD_KUPST in nak else None,
                    "toplam": {k: (((o.get("mercekler") or {}).get("nakit") or {}).get("toplam") or o.get("toplam") or {}).get(k) for k in ("tutar_tl", "nitelik", "giren", "eksik")},
                    "uyarilar": o.get("uyarilar") or [], "donem": o.get("donem"), "fiyat": ((o.get("meta") or {}).get("fiyat"))})
    return out


def _rejim_ve_kapsam(sat: list[dict]) -> dict:
    """FD-09: rejim alt toplamları ve santral-saat kapsamı — Faz 2 `portfoy_kapsama_saf` ile aynı kural (içe aktarım döngüsünden kaçınmak için burada yinelenir;
    test_portfoy_finans_rejim iki yolu eşitler)."""
    kap = sum(int(s["kapsam_saat"]) for s in sat if not s.get("hata") and s.get("kapsam_saat") is not None)
    bek = sum(int(s["beklenen_saat"]) for s in sat if not s.get("hata") and s.get("beklenen_saat") is not None)
    tam = sum(1 for s in sat if not s.get("hata") and s.get("kapsam_saat") is not None and s.get("beklenen_saat") and int(s["kapsam_saat"]) >= int(s["beklenen_saat"]))
    kismi = [s["ad"] for s in sat if not s.get("hata") and s.get("kapsam_saat") is not None and s.get("beklenen_saat") and int(s["kapsam_saat"]) < int(s["beklenen_saat"])]
    rej: dict[str, dict] = {}
    for s in sat:
        if s.get("hata") or (s.get("toplam") or {}).get("tutar_tl") is None:
            continue
        r = s.get("rejim") or "ptf"
        e = rej.setdefault(r, {"tutar_tl": 0.0, "santral": 0, "nitelik": None})
        e["tutar_tl"] = round(e["tutar_tl"] + float(s["toplam"]["tutar_tl"]), 2); e["santral"] += 1
        e["nitelik"] = fn.en_zayif(e["nitelik"], s["toplam"].get("nitelik")).value if e["nitelik"] else s["toplam"].get("nitelik")
    return {"santral_saat_kapsam": kap, "santral_saat_beklenen": bek, "santral_saat_kapsama_pct": (round(100.0 * kap / bek, 2) if bek else None),
            "saat_tamlik": {"tam_santral": tam, "kismi_santral": kismi, "etiket": ("tam" if bek and kap >= bek else ("kismi" if kap else "yok"))},
            "rejim_alt_toplam": rej}


def birlestir(ozetler: dict[str, dict | None], dsg: dict | None = None, kapasiteler: dict[str, float] | None = None, donem_kodu: str | None = None,
              gorunum: str = "santraller") -> dict:
    """ozetler: santral adı → FEM özeti (ozet() ya da son() çıktısı; None/hata = eksik). dsg: `portfoy_dsg_service.donem` çıktısı (durum ok, `bakislar` ile) ya da None.
    gorunum: «santraller» (yönetim ücreti üyelerde maliyet) | «dst» (ücret DST geliri; portföy içi transfer). Toplayıcı portföyü aynı yolu kullanır (portfoy_dsg_service tür bilgisiyle)."""
    sat = satirlar(ozetler, kapasiteler)
    ana = [_topla(ozetler, k, a, True) for k, a in TOPLANAN]
    bilgi = [x for x in (_toplanmayan(ozetler, k, a) for k, a in TOPLANAN) if x is not None] + [_topla(ozetler, k, a, False) for k, a in BILGI]
    on_santral = [ad for ad, o in ozetler.items() if any(b.get("kod") == _oh.KOD_BILESEN for b in _bilgi_bilesenler(o))]
    if on_santral:   # K-1 (M4b): santrallerin 2027 saatleri EDT ön hesabı — yalnız bilgi satırı (toplanmaz); ön hesap yoksa satır hiç eklenmez
        b_on = _topla(ozetler, _oh.KOD_BILESEN, _oh.AD_BILESEN + " — santral toplamı", False)
        if b_on.nitelik != fn.Nitelik.EKSIK:
            b_on.nitelik = fn.en_zayif(b_on.nitelik, fn.Nitelik.SENARYO)
        b_on.notlar.append(_oh.NOT_KULLANIM)
        bilgi.append(b_on)
    fark_var, fark = [], 0.0
    for ad, o in ozetler.items():
        kod = {b["kod"]: b for b in _bilgi_bilesenler(o)}
        for h, r in ((KOD_EDT, "dengesizlik_resmi"), (KOD_KUPST, "kupst_resmi")):
            if h in kod and r in kod and kod[h].get("tutar_tl") is not None and kod[r].get("tutar_tl") is not None:
                fark += float(kod[h]["tutar_tl"]) - float(kod[r]["tutar_tl"]); fark_var.append(ad)
    bilgi.append(fn.Bilesen("resmi_fark", "Hesaplanan − resmî bildirim (fark)", tutar_tl=round(fark, 2), nitelik=fn.Nitelik.RESMI, kaynak=f"{len(set(fark_var))} santral", toplanir=False,
                            notlar=["Yalnız resmî bildirimi yüklenmiş santrallarda; fark = hesaplanan − resmî, artı = PVQuant hesabı bildirimden lehte (santral FEM ile aynı işaret)."]) if fark_var
                 else fn.Bilesen.eksik("resmi_fark", "Hesaplanan − resmî bildirim (fark)", "Resmî bildirim yüklü santral yok.", toplanir=False))
    toplam = fn.toplam(ana)   # taban bekçisi burada çalışır (FD-03)
    if on_santral:
        toplam["on_hesap_haric"] = True   # K-1: santrallerin 2027 saatleri EDT'si bu toplamda yok (santral kalemi kısmi/eksik) — toplam kesin değildir
    eski = [s["ad"] for s in sat if s.get("eski_bicim")]
    net = None; toplam_dsg = None; dsg_satirlar = []; dsg_ozet = None; bakislar = None
    if dsg and dsg.get("durum") == "ok":
        per = dsg["perspektifler"]; ici = per["dsg_ici"]; dag = per["sozlesmesel"]; bk = dsg.get("bakislar") or {}
        n_ici = fn.Nitelik(ici["nitelik"])
        edt_dsg = (fn.Bilesen(KOD_DSG_ICI, "Enerji dengesizlik tutarı (DSG içi, ortak saatler)", tutar_tl=ici["edt_dsg_tl"], nitelik=n_ici, kaynak="DSG netleşmesi (ortak saat kümesi H)", toplanir=False,
                              dayanak=(dsg.get("kural") or {}).get("dsg_dayanak"), notlar=[NOT_DSG]) if ici.get("edt_dsg_tl") is not None
                   else fn.Bilesen.eksik(KOD_DSG_ICI, "Enerji dengesizlik tutarı (DSG içi)", "DSG hesabı yok.", toplanir=False))
        netl = (fn.Bilesen(KOD_NETLESME, "Netleşme farkı (ortak saatlerde: DSG içi − tek başına)", tutar_tl=bk.get("netlesme_farki_H_tl", ici.get("netlesme_farki_tl")), nitelik=n_ici, kaynak="bilgi satırı", toplanir=False,
                           notlar=["Yalnız ortak saat kümesinde; fiziksel ofsetin grup fiyatıyla karşılığı; üyeye yansıması sözleşmeye bağlıdır; EPİAŞ faturasıyla karşılaştırılmadan kesinleşmiş tutar değildir."])
                if (bk.get("netlesme_farki_H_tl") if bk else ici.get("netlesme_farki_tl")) is not None
                else fn.Bilesen.eksik(KOD_NETLESME, "Netleşme farkı", "DSG hesabı yok.", toplanir=False))
        dt = (dag.get("toplam") or {})
        dagil = (fn.Bilesen(KOD_DAGILIM, f"Sözleşmesel dağılım — {dag.get('etiket')}", tutar_tl=dt.get("toplam_tl"), nitelik=fn.Nitelik(dag["nitelik"]), kaynak=dag.get("yontem_ad") or "", toplanir=False,
                            notlar=list(dag.get("notlar") or [])[:2]) if dt.get("toplam_tl") is not None
                 else fn.Bilesen.eksik(KOD_DAGILIM, "Sözleşmesel dağılım", (dag.get("notlar") or ["hesaplanamadı"])[-1], toplanir=False))
        bilgi = [edt_dsg, netl, dagil] + bilgi
        # NS-04 / FD-04: portföy dengesizliği = kural tutarı(H) + Σ tek başına(H dışı); üyelerin tek başına tutarı bu toplamda YOK
        pd_tl = bk.get("portfoy_dengesizlik_tl") if bk else ici.get("edt_dsg_tl")
        if pd_tl is not None:
            dengesizlik_portfoy = fn.Bilesen(KOD_DSG_ICI, "Enerji dengesizlik tutarı (DSG uzlaştırması: ortak saatlerde grup, kalan saatlerde tek başına)", tutar_tl=round(float(pd_tl), 2),
                                             nitelik=n_ici, kaynak="kural tutarı(H) + Σ tek başına(H dışı) — NS-04", toplanir=True, taban="edt_brut",
                                             notlar=[f"Ortak saat {bk.get('saat_kumesi', {}).get('h_saat')} / H dışı santral-saat {bk.get('saat_kumesi', {}).get('h_disi_saat')}" if bk else NOT_DSG])
            if dsg.get("on_hesap"):   # K-1 (M4b): 2027 saati içeren dönemde DSG uzlaştırma tutarı ÖN HESAPTIR → toplanmaz; toplamda kesin tutar EKSİK görünür (0 değil)
                dengesizlik_portfoy.toplanir = False; dengesizlik_portfoy.kod = _oh.KOD_BILESEN + "_dsg"
                dengesizlik_portfoy.ad = f"{dengesizlik_portfoy.ad} ({_oh.ETIKET})"
                dengesizlik_portfoy.nitelik = fn.en_zayif(dengesizlik_portfoy.nitelik, fn.Nitelik.SENARYO); dengesizlik_portfoy.notlar.append(_oh.NOT_KULLANIM)
                bilgi = [dengesizlik_portfoy] + bilgi
                dengesizlik_portfoy = fn.Bilesen.eksik(KOD_DSG_ICI, "Enerji dengesizlik tutarı (DSG uzlaştırması)",
                                                       f"Kesin tutar yok: dönem 2027 teslim saati içeriyor; DSG uzlaştırma tutarı ön hesap olarak ayrı satırda ({_oh.ETIKET}).",
                                                       kaynak="K-1")
            kalemler = [b for b in ana if b.kod != KOD_EDT] + [dengesizlik_portfoy]
            ucret_tl = dt.get("ucret_tl")
            if ucret_tl is not None and abs(float(ucret_tl)) > 0:
                if gorunum == "dst":
                    kalemler.append(fn.Bilesen(KOD_UCRET, "Yönetim / hizmet ücreti (DST geliri)", tutar_tl=round(-float(ucret_tl), 2), nitelik=fn.Nitelik(dag["nitelik"]), kaynak="sözleşme (NS-06b transfer)", toplanir=True,
                                               notlar=["DST görünümü: üyelerden alınan ücret gelir; santraller toplamı görünümünde maliyettir; ikisi aynı toplamda yer almaz."]))
                else:
                    kalemler.append(fn.Bilesen(KOD_UCRET, "Yönetim / hizmet ücreti (üyelerde maliyet)", tutar_tl=round(float(ucret_tl), 2), nitelik=fn.Nitelik(dag["nitelik"]), kaynak="sözleşme (NS-06b transfer)", toplanir=True,
                                               notlar=["Santraller toplamı görünümü: ücret DST'ye ödenir; DST görünümünde gelir olur; ikisi aynı toplamda yer almaz."]))
            net = {**fn.toplam(kalemler), "gorunum": gorunum, "etiket": "enerji satışı + DSG uzlaştırması (ortak saatlerde grup, kalan saatlerde tek başına) + KGÜP sapma tutarı"
                   + (" + yönetim ücreti" if ucret_tl else "") + " (bağımsız dengesizlik tutarının yerine)"}
            if dsg.get("on_hesap"):
                net["on_hesap_haric"] = True
            toplam_dsg = net   # geriye uyum: eski ad
        dsg_satirlar = [{"santral": s["santral"], "edt_tek_tl": s["edt_tek_tl"], "kupst_tl": s["kupst_tl"], "uyelik_dogrulama": s["uyelik_dogrulama"],
                         "sozlesmesel": next((x for x in dag.get("satirlar", []) if x["santral"] == s["santral"]), None)} for s in per["bagimsiz"]["satirlar"]]
        dsg_ozet = {"etiket": dag.get("etiket"), "nitelik": per["ozet"]["nitelik"], "netlesme_farki_tl": bk.get("netlesme_farki_H_tl") if bk else ici.get("netlesme_farki_tl"), "esik": ici.get("esik"),
                    "uyelik_hepsi_dogrulandi": ici.get("uyelik_hepsi_dogrulandi"), "sozlesme": dsg.get("sozlesme"), "kural": dsg.get("kural"), "aciklama": ici.get("aciklama")}
        bakislar = bk or None
    hepsi = ana + bilgi
    siniflar: dict[str, list[str]] = {k: [] for k in SINIF_AD}
    for b in hepsi:
        siniflar[_sinif(b.nitelik.value)].append(b.kod)
    toplanan = [s for s in sat if not s.get("hata") and (s.get("toplam") or {}).get("tutar_tl") is not None]
    eksik_santraller = [s["ad"] for s in sat if s.get("hata") or (s.get("toplam") or {}).get("tutar_tl") is None]

    def _mwh(rows, k):
        v = [float(r[k]) for r in rows if r.get(k) is not None]
        return round(sum(v), 3) if v else None
    notlar = [NOT_TOPLAM] + ([NOT_DSG] if dsg_ozet else []) + ([NOT_ESKI_BICIM + " Santraller: " + ", ".join(eski[:5]) + "." ] if eski else [])
    return {"donem_kodu": donem_kodu, "santraller": sat, "bilesenler": [b.sozluk() for b in hepsi], "toplam": toplam, "net": net, "toplam_dsg": toplam_dsg,
            "kismi": {"etiket": "kismi" if eksik_santraller else "tam", "santraller": eksik_santraller},   # NS-07
            "kapsam": _rejim_ve_kapsam(sat), "rejimler": _rejim_ve_kapsam(sat)["rejim_alt_toplam"],
            "dsg": dsg_ozet, "dsg_santraller": dsg_satirlar, "bakislar": bakislar,
            "siniflar": {k: {"ad": SINIF_AD[k], "kodlar": v} for k, v in siniflar.items()},
            "mwh": {"toplanan": {"planlanan": _mwh(toplanan, "planlanan_mwh"), "gerceklesen": _mwh(toplanan, "gerceklesen_mwh"), "santral": len(toplanan)},
                    "tum": {"planlanan": _mwh([s for s in sat if not s.get("hata")], "planlanan_mwh"), "gerceklesen": _mwh([s for s in sat if not s.get("hata")], "gerceklesen_mwh"),
                            "santral": len([s for s in sat if not s.get("hata")])}},
            "toplama_girmeyen": eksik_santraller, "eski_bicim": eski,
            "kayitli_santral": len([s for s in sat if s.get("kayitli")]), "notlar": notlar, "isaret": fn.ISARET_KURALI,
            "surum": SURUM, "sozluk_surumu": fn.SOZLUK_SURUMU}
