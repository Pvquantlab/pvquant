"""P6 web testlerinin örnek yanıtlarını GERÇEK yerel servisten yeniden üretir (test dosyası değildir). Sentetik kuruluşlar kurar, uçları çağırır, yanıtları yazar, siler.
Kullanım (izole test veritabanı açıkken, deponun kökünden):
  PVQ_P6=1 PVQ_P6_KURULUSLAR_ARASI=1 PVQ_P6_SENTETIK_PROFIL=1 PYTHONPATH=src:. python tests/p6_web_ornek_uret.py web/test/panel/veri/p6
Bütün veriler SENTETİKTİR; ağa istek çıkmaz."""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

BUGUN = date(2026, 12, 14); GUN = "2026-12-15"
BASLIK = "kurulus,portfoy,katilimci,santral,uevcb,ac_mw,baslangic,bitis_haric\n"
HATALI = (BASLIK + "K01,P-WEB,KA,S01,001,1.00,2026-12-01,2027-03-01\nK01,P-WEB,KB,S02,002,-0.80,2026-12-01,2027-03-01\nK99,P-WEB,KC,S03,003,0.50,2026-12-01,2027-03-01\n").encode()
DUZ = (BASLIK + "K01,P-WEB,KA,S01,001,1.00,2026-12-01,2027-03-01\nK01,P-WEB,KB,S02,002,0.80,2026-12-01,2027-03-01\n").encode()
BELGE = "grup;donem;revizyon;kalem;yon;tutar_tl\nD-WEB;2026-11;1;GRUP_EDT;borc;1.005,01\nD-WEB;2026-11;1;EK_BILINMEYEN;alacak;7,50\n".encode()


def main(cikti: str) -> int:
    os.environ.update({"PVQ_P6": "1", "PVQ_P6_KURULUSLAR_ARASI": "1", "PVQ_P6_SENTETIK_PROFIL": "1"})
    from pvquant.db import sistem_baglami
    from pvquant.services import p6_erisim_service as es
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    es.bugun = lambda gun=None: gun or BUGUN
    hedef = Path(cikti); hedef.mkdir(parents=True, exist_ok=True)
    o.sema_kur()
    with sistem_baglami() as s:
        top = o.kurulus_kur(s, "Örnek Toplayıcı", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        sah = [o.kurulus_kur(s, f"Santral Sahibi {h}", {"admin": "admin"}) for h in "AB"]
        for i, (x, kap) in enumerate(zip(sah, (1000.0, 800.0), strict=True)):
            x["plant"] = o.santral_kur(s, x["tid"], f"Sahip {'AB'[i]} GES", kap, ac_kw=kap)
            o.veri_yaz(s, x["tid"], x["plant"], kap, date(2026, 10, 1), date(2026, 12, 22), olcum_son_haric=BUGUN, tohum=80 + i, carpan=1.0 + 0.03 * i)
        top["uye"] = {kod: o.santral_kur(s, top["tid"], ad, kwp, {"segment": "lisansli_serbest", "uevcb": uev, "piyasa_katilimcisi": kat}, ac_kw=kwp)
                      for kod, ad, kwp, uev, kat in (("S01", "Üye kaydı A", 1000.0, "001", "KA"), ("S02", "Üye kaydı B", 800.0, "002", "KB"))}
        top["dsg_uye"] = {ad: o.santral_kur(s, top["tid"], ad, 900.0) for ad in ("DSG Üye Bir", "DSG Üye İki", "DSG Üye Üç")}
    tidler = [top["tid"]] + [x["tid"] for x in sah]
    try:
        a1 = {"sub": top["kullanici"]["admin1"], "role": "admin"}; a2 = {"sub": top["kullanici"]["admin2"], "role": "admin"}
        pv.kurulus_ekle(top["tid"], "Örnek Katılımcı", "sahip", epias_kodu="K01", aktor=a1)
        pf = pv.portfoy_ekle(top["tid"], "P-WEB", "toplayici", "2026-01-01", aktor=a1)
        bos = pv.portfoy_ekle(top["tid"], "Boş portföy", "ozel", "2026-01-01", aktor=a1)
        dsg = pv.portfoy_ekle(top["tid"], "Örnek DSG", "dsg", "2026-01-01", dsg={"dsg_kodu": "D-WEB"}, aktor=a1)
        satir = [{"santral": ad, "edt_bireysel_tl": b, "kupst_tl": kp, "ucret_tl": -5.0, "edt_tek_tl": None, "uretim_mwh": 10.0, "grup_payi_mwh": 1.0}
                 for ad, b, kp in (("DSG Üye Bir", -20.0, -2.0), ("DSG Üye İki", 10.0, -3.0), ("DSG Üye Üç", 0.0, -1.0))]
        anlik = [{"plant_id": pid, "santral": ad, "onay_durumu": "onaylandi"} for ad, pid in top["dsg_uye"].items()]
        for donem, bas, bit in (("2026-11", date(2026, 11, 1), date(2026, 12, 1)),):
            pv.sonuc_kaydet(top["tid"], dsg, "dsg", {"kod": donem, "bas": bas, "bit": bit},
                            {"dsg": {"edt_grup_tl": -1000.01, "edt_bireysel_tl": -10.0, "netlesme_farki_tl": 120.0, "kupst_uye_tl": -6.0}, "yontem": "esit", "yontem_ad": "eşit pay",
                             "portfoy": {"dsg_kodu": "D-WEB"}, "perspektifler": {"sozlesmesel": {"satirlar": satir}, "bagimsiz": {"satirlar": []}}},
                            {"uyelik_anlik": anlik, "kural_sicili_sha": "sentetik", "hesap_durumu": "tam"})
        # 6.9 kıyasının «ok» hâli için: geçerli kural kimliğiyle ayrı bir dönem kaydı (2026-10). Kasım kaydı bilerek sentetik kimliklidir → kıyaslanamaz.
        from pvquant.ext.platform import p6_k1
        pv.sonuc_kaydet(top["tid"], dsg, "dsg", {"kod": "2026-10", "bas": date(2026, 10, 1), "bit": date(2026, 11, 1)},
                        {"dsg": {"edt_grup_tl": -1000.01, "edt_bireysel_tl": -10.0, "netlesme_farki_tl": 120.0, "kupst_uye_tl": -6.0}, "yontem": "esit", "yontem_ad": "eşit pay",
                         "portfoy": {"dsg_kodu": "D-WEB"}, "perspektifler": {"sozlesmesel": {"satirlar": satir}, "bagimsiz": {"satirlar": []}}},
                        {"uyelik_anlik": anlik, "kural_sicili_sha": p6_k1.kural_kimligi(date(2026, 10, 1))["sicil_sha16"], "hesap_durumu": "tam"})
        app = o.uygulama()
        c = {k: o.Istemci(app, top["tid"], r, top["kullanici"][k]) for k, r in (("admin1", "admin"), ("admin2", "admin"), ("editor", "editor"), ("viewer", "viewer"))}
        sa = [o.Istemci(app, x["tid"], "admin", x["kullanici"]["admin"]) for x in sah]
        kok = f"/v1/portfoyler/{pf}"; dkok = f"/v1/portfoyler/{dsg}"
        cikti_say = {"n": 0}

        def yaz(ad: str, r, beklenen=(200,)) -> dict | None:
            assert r.status_code in beklenen, (ad, r.status_code, r.text[:300])
            try:
                govde = r.json()
            except ValueError:
                govde = {"_ham_bayt": len(r.content), "_tur": r.headers.get("content-type")}
            (hedef / f"{ad}.json").write_text(json.dumps({"_http": r.status_code, "govde": govde}, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
            cikti_say["n"] += 1
            return govde if isinstance(govde, dict) else None

        yaz("durum_admin", c["admin1"].get("/v1/p6/durum")); yaz("olcek_admin", c["admin1"].get("/v1/p6/olcek")); yaz("olcek_viewer_403", c["viewer"].get("/v1/p6/olcek"), (403,))
        yaz("toplu_sablon", c["viewer"].get(f"{kok}/toplu-yukleme/sablon"))
        yaz("toplu_onizle_hatali", c["editor"].post(f"{kok}/toplu-yukleme/onizle", files={"dosya": ("hatali.csv", HATALI, "text/csv")}))
        on = yaz("toplu_onizle_hazir", c["editor"].post(f"{kok}/toplu-yukleme/onizle", files={"dosya": ("duzeltilmis.csv", DUZ, "text/csv")}))
        yaz("toplu_onayla", c["editor"].post(f"{kok}/toplu-yukleme/onayla", files={"dosya": ("duzeltilmis.csv", DUZ, "text/csv")}, data={"kapsam_ozeti": on["kapsam_ozeti"]}))
        yaz("toplu_gecmis", c["viewer"].get(f"{kok}/toplu-yukleme")); yaz("toplu_onizle_viewer_403", c["viewer"].post(f"{kok}/toplu-yukleme/onizle", files={"dosya": ("d.csv", DUZ, "text/csv")}), (403,))
        for u in pv.uyeler(top["tid"], pf, None):
            pv.uyelik_karar(top["tid"], u["id"], "onaylandi", a2, bugun=BUGUN)
        yaz("risk_izin_yok", c["admin1"].get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": BUGUN.isoformat()}))
        yaz("erisim_giden_bos", c["viewer"].get(f"{kok}/erisim"))
        izin = []
        for kod, x, ist in (("S01", sah[0], sa[0]), ("S02", sah[1], sa[1])):
            t = c["editor"].post(f"{kok}/erisim/talepler", json={"kaynak_eposta": x["eposta"]["admin"], "santral_tanimi": f"{kod} santrali", "amac": "Portföy programı, risk ve aylık rapor",
                                                                "alanlar": ["olcum", "tahmin", "kunye"], "gecerli_bas": "2026-12-01", "gecerli_bit": "2027-03-01", "hedef_plant_id": top["uye"][kod]})
            assert t.status_code == 200, t.text
            izin.append(t.json()["id"])
            if kod == "S01":
                yaz("erisim_talep", t); yaz("erisim_gelen_bekleyen", ist.get("/v1/erisim/gelen")); yaz("erisim_veri_onay_oncesi_403", c["admin1"].get(f"/v1/erisim/{t.json()['id']}/veri?alan=olcum"), (403,))
            k = ist.post(f"/v1/erisim/{t.json()['id']}/karar", json={"karar": "onaylandi", "kaynak_plant_id": x["plant"], "veri_bas": "2026-10-01"})
            assert k.status_code == 200, k.text
            if kod == "S01":
                yaz("erisim_karar", k)
        yaz("erisim_kurum_kaydi", c["editor"].post(f"/v1/erisim/{izin[1]}/kurum-kaydi", json={"kurum_kaydi": "beyan_edildi", "aciklama": "sentetik beyan"}))
        yaz("erisim_daralt", sa[1].post(f"/v1/erisim/{izin[1]}/daralt", json={"alanlar": ["olcum", "tahmin"], "gecerli_bit": "2027-02-01"}))
        yaz("erisim_daralt_genisletme_reddi", sa[1].post(f"/v1/erisim/{izin[1]}/daralt", json={"gecerli_bit": "2027-06-01"}), (400, 403, 409, 422))
        yaz("erisim_giden", c["viewer"].get(f"{kok}/erisim")); yaz("erisim_gelen_onayli", sa[0].get("/v1/erisim/gelen")); yaz("erisim_gecmis", c["admin1"].get(f"/v1/erisim/{izin[0]}/gecmis"))
        yaz("risk_hafta", c["admin1"].get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": BUGUN.isoformat()}))
        yaz("risk_ay", c["admin1"].get(f"{kok}/donem-riski", params={"tur": "ay", "bugun": BUGUN.isoformat()}))
        yaz("risk_kayitlar", c["viewer"].get(f"{kok}/donem-riski/kayitlar")); yaz("risk_bos_portfoy", c["viewer"].get(f"/v1/portfoyler/{bos}/donem-riski", params={"tur": "hafta", "bugun": BUGUN.isoformat()}))
        yaz("kgup_hazirla", c["viewer"].get(f"{kok}/kgup-eak", params={"gun": GUN})); yaz("kgup_bos_portfoy", c["viewer"].get(f"/v1/portfoyler/{bos}/kgup-eak", params={"gun": GUN}), (200, 404, 409, 422))
        kay = yaz("kgup_kaydet", c["editor"].post(f"{kok}/kgup-eak", json={"gun": GUN}))
        tk = yaz("kgup_kaydet_topluluk", c["editor"].post(f"{kok}/kgup-eak", json={"gun": GUN, "topluluk": {"kod": "TOP-9", "alt": ["001", "002"]}}), (200, 422))
        if tk and tk.get("kayit_id"):
            yaz("kgup_kayit_topluluk", c["viewer"].get(f"{kok}/kgup-eak/kayitlar/{tk['kayit_id']}"))
        yaz("kgup_kaydet_topluluk_gecersiz", c["editor"].post(f"{kok}/kgup-eak", json={"gun": GUN, "topluluk": {"kod": "001", "alt": ["001"]}}), (422,))
        yaz("kgup_kayitlar", c["viewer"].get(f"{kok}/kgup-eak/kayitlar", params={"gun": GUN})); yaz("kgup_kayit", c["viewer"].get(f"{kok}/kgup-eak/kayitlar/{kay['kayit_id']}"))
        yaz("kgup_bildirilen_bos", c["viewer"].get(f"{kok}/kgup-eak/bildirilen", params={"gun": GUN}))
        hz = c["viewer"].get(f"{kok}/kgup-eak", params={"gun": GUN}).json()
        bsat = ["portfoy,santral,uevcb,baslangic_tsi,sure_dk,kgup_mw,eak_mw"]
        for b in hz["birimler"]:
            for h in b["saatler"]:
                bsat.append(f"P-WEB,S{b['uevcb'][-2:]},{b['uevcb']},{GUN}T{h['saat']:02d}:00:00+03:00,60,{(h['kgup_mw'] or 0) * 1.10:.3f},{h['eak_mw']:.3f}")
        bdos = ("\n".join(bsat) + "\n").encode()
        bon = yaz("kgup_bildirilen_onizle", c["editor"].post(f"{kok}/kgup-eak/bildirilen/onizle", files={"dosya": ("bildirilen.csv", bdos, "text/csv")}, data={"gun": GUN}))
        yaz("kgup_bildirilen_onizle_hatali", c["editor"].post(f"{kok}/kgup-eak/bildirilen/onizle", files={"dosya": ("eksik.csv", ("\n".join(bsat[:20]) + "\n").encode(), "text/csv")}, data={"gun": GUN}), (200, 422))
        yaz("kgup_bildirilen_onayla", c["editor"].post(f"{kok}/kgup-eak/bildirilen/onayla", files={"dosya": ("bildirilen.csv", bdos, "text/csv")}, data={"gun": GUN, "kapsam_ozeti": bon["kapsam_ozeti"]}))
        yaz("kgup_bildirilen", c["viewer"].get(f"{kok}/kgup-eak/bildirilen", params={"gun": GUN})); yaz("kgup_hazirla_bildirilenli", c["viewer"].get(f"{kok}/kgup-eak", params={"gun": GUN}))
        yaz("bildirim_saatleri", c["viewer"].get(f"{kok}/bildirim-saatleri", params={"gun": GUN}))
        rp = yaz("rapor_aralik_2026_12", c["admin1"].get(f"{kok}/aylik-rapor", params={"donem": "2026-12", "bugun": BUGUN.isoformat()}))
        yaz("rapor_2026_11_viewer", c["viewer"].get(f"{kok}/aylik-rapor", params={"donem": "2026-11", "bugun": BUGUN.isoformat()}))
        yaz("rapor_dsg_2026_11", c["admin1"].get(f"{dkok}/aylik-rapor", params={"donem": "2026-11", "bugun": date(2026, 12, 12).isoformat()}))
        yaz("rapor_dosya_degisti_409", c["admin1"].get(f"{kok}/aylik-rapor/dosya", params={"donem": "2026-12", "bugun": BUGUN.isoformat(), "fmt": "pdf", "icerik_sha256": "0" * 64}), (409,))
        assert rp["schema_version"] == "1.5.0"
        yaz("belge_liste_bos", c["viewer"].get(f"{dkok}/uzlastirma-belgeleri", params={"donem": "2026-11"}))
        bo = yaz("belge_onizle", c["editor"].post(f"{dkok}/uzlastirma-belgeleri/onizle", files={"dosya": ("belge.csv", BELGE, "text/csv")}, data={"fatura_donemi": "2026-11", "kaynak_turu": "elle_hazirlanan"}))
        if bo and bo.get("kapsam_ozeti"):
            onay = c["editor"].post(f"{dkok}/uzlastirma-belgeleri/onayla", files={"dosya": ("belge.csv", BELGE, "text/csv")},
                                    data={"fatura_donemi": "2026-11", "kapsam_ozeti": bo["kapsam_ozeti"], "bilinmeyen_onay": "1", "kaynak_turu": "elle_hazirlanan"})
            g = yaz("belge_onayla", onay, (200, 403, 409, 422))
            if onay.status_code == 200 and g and g.get("belge_id"):
                yaz("belge_liste", c["viewer"].get(f"{dkok}/uzlastirma-belgeleri", params={"donem": "2026-11"})); yaz("belge_kiyas", c["editor"].get(f"{dkok}/uzlastirma-belgeleri/{g['belge_id']}/kiyas"), (200, 403))
                yaz("belge_ayrinti", c["editor"].get(f"{dkok}/uzlastirma-belgeleri/{g['belge_id']}"), (200, 403))
        ekim = BELGE.replace(b"2026-11", b"2026-10")
        eo = c["editor"].post(f"{dkok}/uzlastirma-belgeleri/onizle", files={"dosya": ("belge_ekim.csv", ekim, "text/csv")}, data={"fatura_donemi": "2026-10", "kaynak_turu": "elle_hazirlanan"}).json()
        ek = c["editor"].post(f"{dkok}/uzlastirma-belgeleri/onayla", files={"dosya": ("belge_ekim.csv", ekim, "text/csv")},
                              data={"fatura_donemi": "2026-10", "kapsam_ozeti": eo["kapsam_ozeti"], "bilinmeyen_onay": "1", "kaynak_turu": "elle_hazirlanan"})
        assert ek.status_code == 200, ek.text[:300]
        kg = yaz("belge_kiyas_ok", c["editor"].get(f"{dkok}/uzlastirma-belgeleri/{ek.json()['belge_id']}/kiyas"))
        assert kg["durum"] == "ok" and kg["belge_eksi_hesap_tl"] == "-5.00", kg
        ukb = ("grup;donem;revizyon;kalem;yon;tutar_tl;uye_kodu;uye_adi\nD-WEB;2026-10;2;GRUP_EDT;borc;1.005,01;;\n"
               "D-WEB;2026-10;2;BIREYSEL_EDT;borc;20,00;U-1;DSG Üye Bir\nD-WEB;2026-10;2;BIREYSEL_EDT;alacak;10,00;U-2;DSG Üye İki\n").encode()
        uo = yaz("belge_onizle_uye_kirilimli", c["editor"].post(f"{dkok}/uzlastirma-belgeleri/onizle", files={"dosya": ("uye_kirilimli.csv", ukb, "text/csv")}, data={"fatura_donemi": "2026-10", "kaynak_turu": "elle_hazirlanan"}), (200, 422))
        if uo and uo.get("kapsam_ozeti") and uo.get("durum") == "gecerli":
            un = c["editor"].post(f"{dkok}/uzlastirma-belgeleri/onayla", files={"dosya": ("uye_kirilimli.csv", ukb, "text/csv")},
                                  data={"fatura_donemi": "2026-10", "kapsam_ozeti": uo["kapsam_ozeti"], "bilinmeyen_onay": "1", "kaynak_turu": "elle_hazirlanan"})
            if un.status_code == 200:
                yaz("belge_ayrinti_uye_kirilimli", c["editor"].get(f"{dkok}/uzlastirma-belgeleri/{un.json()['belge_id']}")); yaz("belge_kiyas_uye_kirilimli", c["editor"].get(f"{dkok}/uzlastirma-belgeleri/{un.json()['belge_id']}/kiyas"))
        yaz("belge_toplayici_portfoyde", c["viewer"].get(f"{kok}/uzlastirma-belgeleri"), (200, 404, 409, 422))
        yaz("dagilim", c["editor"].get(f"{dkok}/uye-dagilimi", params={"donem": "2026-11"})); yaz("dagilim_viewer_403", c["viewer"].get(f"{dkok}/uye-dagilimi", params={"donem": "2026-11"}), (403,))
        ur = yaz("uye_belgesi_uret", c["admin1"].post(f"{dkok}/uye-belgeleri", json={"donem": "2026-11"}))
        yaz("dagilim_belgeli", c["editor"].get(f"{dkok}/uye-dagilimi", params={"donem": "2026-11"}))
        if ur and ur.get("uretilen"):
            yaz("uye_belgesi_yayimla_ayni_yonetici", c["admin1"].post(f"{dkok}/uye-belgeleri/{ur['uretilen'][0]}/yayimla"), (200, 403, 409))
            yaz("uye_belgesi_yayimla", c["admin2"].post(f"{dkok}/uye-belgeleri/{ur['uretilen'][0]}/yayimla"), (200, 403, 409))
            yaz("dagilim_yayimli", c["editor"].get(f"{dkok}/uye-dagilimi", params={"donem": "2026-11"}))
        yaz("uye_belgelerim_bos", sa[0].get("/v1/uye-belgelerim"))
        yaz("bildirimler_bos", c["viewer"].get(f"{kok}/bildirimler")); yaz("bildirim_tara", c["editor"].post(f"{kok}/bildirimler/tara")); yaz("bildirimler", c["viewer"].get(f"{kok}/bildirimler"))
        # 6.6 dolu liste: uç «şimdi»yi saatten alır; teslim günü GUN olsun diye tarama SERVİS düzeyinde sabit anla çağrılır (uç yanıtıyla aynı gövde: bs.tara / bs.liste).
        from datetime import datetime as _dt
        from pvquant.services import p6_bildirim_service as bs
        from pvquant.zaman import PIYASA_TZ
        from zoneinfo import ZoneInfo
        an = _dt(2026, 12, 14, 14, 0, tzinfo=ZoneInfo(PIYASA_TZ))   # bildirim aralığı içinde (son saatten iki saat önce başlar)

        def yaz_govde(ad: str, govde: dict) -> dict:
            (hedef / f"{ad}.json").write_text(json.dumps({"_http": 200, "govde": govde}, ensure_ascii=False, indent=1, sort_keys=True, default=str), encoding="utf-8"); cikti_say["n"] += 1
            return govde

        yaz_govde("bildirim_tara_dolu", bs.tara(top["tid"], pf, an))
        dolu = yaz_govde("bildirimler_dolu", bs.liste(top["tid"], c["editor"].aktor, pf, None, an))
        assert any(x["kural"] == "program_farki" for x in dolu["bildirimler"]), [x["kural"] for x in dolu["bildirimler"]]
        izl = yaz_govde("bildirimler_dolu_izleyici", bs.liste(top["tid"], c["viewer"].aktor, pf, None, an))      # program farkı düzenleyici ve yöneticiye; izleyici görmez
        assert izl["bildirimler"] == []
        pfk = next(x for x in dolu["bildirimler"] if x["kural"] == "program_farki")
        yaz("bildirim_karar_yanlis_kural", c["admin1"].post(f"{kok}/bildirimler/{pfk['id']}/karar", json={"karar": "degerlendiriliyor", "not_": "sentetik not"}), (400, 403, 409, 422))
        yaz("bildirim_karar_editor_403", c["editor"].post(f"{kok}/bildirimler/{pfk['id']}/karar", json={"karar": "degerlendiriliyor"}), (403,))
        yaz("bildirim_saati_yaz", c["admin1"].post(f"{kok}/bildirim-saatleri", json={"ad": "fark_esigi_pct", "deger": "7", "gecerli_bas": "2026-12-20", "kaynak": "sentetik deneme", "portfoye_ozel": True}), (200, 201))
        yaz("bildirim_saati_yaz_editor_403", c["editor"].post(f"{kok}/bildirim-saatleri", json={"ad": "fark_esigi_pct", "deger": "9", "gecerli_bas": "2026-12-21", "kaynak": "x", "portfoye_ozel": True}), (403,))
        yaz("bildirim_saatleri_kayitli", c["viewer"].get(f"{kok}/bildirim-saatleri", params={"gun": GUN}))
        yaz("webhook_gorunum", c["admin1"].get(f"{kok}/webhook")); yaz("webhook_viewer_403", c["viewer"].get(f"{kok}/webhook"), (403,))
        from pvquant.services import webhook_service as ws
        hedefw = ws.ekle(top["tid"], "https://ornek-sentetik.invalid/kanca", None, ["tahmin.yeni"])
        yaz("webhook_abone", c["admin1"].post(f"{kok}/webhook/abonelikler", json={"webhook_id": str(hedefw["id"]), "olaylar": ["portfoy.uyari"]}), (200, 201, 400, 409, 422))
        yaz("webhook_abone_gecersiz_olay", c["admin1"].post(f"{kok}/webhook/abonelikler", json={"webhook_id": str(hedefw["id"]), "olaylar": ["tahmin.yeni"]}), (400, 422))
        yaz("webhook_gorunum_abonelikli", c["admin1"].get(f"{kok}/webhook")); yaz("webhook_teslim", c["admin1"].post(f"{kok}/webhook/teslim"))
        yaz("uye_belgesi_gecersiz_kisa_neden", c["admin1"].post(f"{dkok}/uye-belgeleri/gecersiz", json={"donem": "2026-11", "neden": "x"}), (400, 422))
        yaz("uye_belgesi_gecersiz", c["admin1"].post(f"{dkok}/uye-belgeleri/gecersiz", json={"donem": "2026-11", "neden": "sentetik: grubun geçmişe dönük dağılması"}))
        yaz("dagilim_gecersiz_sonrasi", c["editor"].get(f"{dkok}/uye-dagilimi", params={"donem": "2026-11"}))
        yaz("erisim_iptal", sa[0].post(f"/v1/erisim/{izin[0]}/iptal"))
        yaz("risk_iptal_sonrasi_kismi", c["admin1"].get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": BUGUN.isoformat()}))
        yaz("kgup_iptal_sonrasi_eksik", c["viewer"].get(f"{kok}/kgup-eak", params={"gun": GUN}))
        ek = yaz("kgup_kaydet_eksik", c["editor"].post(f"{kok}/kgup-eak", json={"gun": GUN}), (200, 409, 422))
        if ek and ek.get("kayit_id"):
            yaz("kgup_dosya_eksik_409", c["viewer"].get(f"{kok}/kgup-eak/kayitlar/{ek['kayit_id']}/dosya"), (409,))
            yaz("kgup_dosya_eksik_kismi", c["viewer"].get(f"{kok}/kgup-eak/kayitlar/{ek['kayit_id']}/dosya", params={"kismi": 1}), (200, 409))
            yaz("kgup_kayitlar_eksikli", c["viewer"].get(f"{kok}/kgup-eak/kayitlar", params={"gun": GUN}))
        yaz("rapor_iptal_sonrasi_eksik", c["admin1"].get(f"{kok}/aylik-rapor", params={"donem": "2026-12", "bugun": BUGUN.isoformat()}))
        print(f"{cikti_say['n']} örnek yanıt yazıldı: {hedef}")
    finally:
        o.temizle(tidler)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "web/test/panel/veri/p6"))
