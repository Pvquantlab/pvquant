"""D13 test aracı (20.12.2026) — sentetik saat, bellek içi jobs_log, sahte posta kutusu ve yerel SAHTE SMTP sunucusu.
Gerçek SMTP, gerçek veri, dış ağ YOK: sahte sunucu yalnız 127.0.0.1 üzerinde, rastgele boş portta, test süresince yaşar.
Ürün kodu değiştirilmeden çağrılır: hizmet_uyari_service.calistir(simdi, gonder=…, baglam=…) ve mod_c_izleme_service.hesapla(…)."""
from __future__ import annotations

import datetime as dt
import json
import socket
import socketserver
import threading
from contextlib import contextmanager

from pvquant.services import hizmet_uyari_service as h
from pvquant.services import mod_c_izleme_service as izl

UTC = dt.timezone.utc
A_ID, B_ID = "aaaaaaaa-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002"
KIME = "ops@ornek.invalid"
A_BOZ, A_KAP = "mod_c_izleme|aaaaaaaa|bozulma", "mod_c_izleme|aaaaaaaa|kapsama"
B_BOZ, B_KAP = "mod_c_izleme|bbbbbbbb|bozulma", "mod_c_izleme|bbbbbbbb|kapsama"


def z(gun: int, saat: int, dk: int = 0, sn: float = 0.0, ay: int = 12, yil: int = 2026) -> dt.datetime:
    return dt.datetime(yil, ay, gun, saat, dk, tzinfo=UTC) + dt.timedelta(seconds=sn)


# ------------------------------------------------------------------ bellek içi jobs_log
class Defter:
    """Bellek içi jobs_log. Sahte oturum, hizmet_uyari_service'in sorgularını SQL metninden tanır."""

    def __init__(self):
        self.satirlar: list[dict] = []

    def ekle(self, job, started, status="ok", sonuc=None, detail="", plant_id=None):
        self.satirlar.append({"job": job, "started": started, "status": status, "detail": detail, "plant_id": plant_id,
                              "sonuc_json": None if sonuc is None else json.dumps(sonuc, default=str)})

    @contextmanager
    def baglam(self):
        yield _Oturum(self)


class _Oturum:
    def __init__(self, d: Defter):
        self.d = d

    def execute(self, sql, params=None):
        metin, p, d = str(sql), dict(params or {}), self.d

        class R:
            def mappings(self):
                class M:
                    def all(self_m):
                        if "d131_kisa_kod" in metin:   # D13.1-09: aynı kısa kodu taşıyan TAM santral kimlikleri (eski kısa kayıt çözümü)
                            return [{"plant_id": pid} for pid in sorted({str(r["plant_id"]) for r in d.satirlar
                                                                         if r["plant_id"] and str(r["plant_id"])[:8] in p["k"] and p["a"] <= r["started"] <= p["s"]})]
                        if "d132_izleme_gecmisi" in metin:   # D13.2-11: imzanın kaynak hesabı — en yeni izleme sonuçları (yeniden eskiye)
                            uy = sorted([r for r in d.satirlar if r["job"] == "mod_c_izleme" and r["sonuc_json"] is not None and p["a"] <= r["started"] <= p["s"]],
                                        key=lambda r: r["started"], reverse=True)
                            return [{"sonuc_json": r["sonuc_json"]} for r in uy[:p["n"]]]
                        if "status = 'error'" in metin:
                            alt = p["s"] - dt.timedelta(hours=p["h"])
                            return sorted([r for r in d.satirlar if r["status"] == "error" and r["job"] != p["kendi"] and r["started"] >= alt],
                                          key=lambda r: r["started"], reverse=True)
                        if "status = 'ok'" in metin:   # D13-C adayı: işin hatadan sonraki en son BAŞARILI koşusu ('atlandi' sayılmaz)
                            en = {}
                            for r in d.satirlar:
                                if r["status"] == "ok" and r["job"] in p["j"] and p["a"] <= r["started"] <= p["s"]:
                                    k = (r["job"], str(r["plant_id"]) if r["plant_id"] else None)
                                    en[k] = max(en.get(k, r["started"]), r["started"])
                            return [{"job": k[0], "plant_id": k[1], "son": v} for k, v in en.items()]
                        raise AssertionError("tanınmayan sorgu: " + metin)
                return M()

            def scalar(self):
                if "d131_basari_arasi" in metin:   # D13.1-08: iki hata koşusu ARASINDA aynı işin aynı (tam kimlikli) santralde başarılı koşusu var mı
                    return 1 if any(r["status"] == "ok" and r["job"] == p["j"] and p["a"] < r["started"] < p["b"]
                                    and (str(r["plant_id"]) if r["plant_id"] else None) == (str(p["p"]) if p["p"] else None) for r in d.satirlar) else None
                if "job = 'mod_c_izleme'" in metin:
                    alt = p["s"] - dt.timedelta(hours=p["h"])
                    uy = [r for r in d.satirlar if r["job"] == "mod_c_izleme" and r["started"] >= alt]
                    return max(uy, key=lambda r: r["started"])["sonuc_json"] if uy else None
                uy = [r for r in d.satirlar if r["job"] == p["j"] and r["sonuc_json"] is not None]
                return max(uy, key=lambda r: r["started"])["sonuc_json"] if uy else None
        return R()


# ------------------------------------------------------------------ sahte posta kutusu (SMTP'siz; calistir'a enjekte edilir)
class Kutu:
    """mod: 'kabul' | 'kismi' | 'red' | 'belirsiz' (özet yolunda dört durum; eski yol yalnız bool görür)."""

    def __init__(self):
        self.mektup: list[dict] = []
        self.mod = "kabul"
        self.simdi = None

    def gonder(self, kime, konu, govde, html=None):
        if self.mod != "kabul":
            return False
        self.mektup.append({"zaman": self.simdi, "kime": kime, "konu": konu, "metin": govde, "html": html, "tur": "anlik", "kimlik": None})
        return True

    def gonder_ozet(self, kime, konu, govde, html=None, mesaj_kimligi=None):
        if self.mod == "red":
            return "red"
        self.mektup.append({"zaman": self.simdi, "kime": kime, "konu": konu, "metin": govde, "html": html, "tur": "ozet", "kimlik": mesaj_kimligi,
                            "teslim": self.mod})
        return self.mod


def ozetler(k: Kutu) -> list[dict]:
    return [m for m in k.mektup if m["tur"] == "ozet"]


def anlik(k: Kutu) -> list[dict]:
    return [m for m in k.mektup if m["tur"] == "anlik"]


def tur(defter: Defter, kutu: Kutu, simdi: dt.datetime, **ek):
    """Worker'daki `_logla_tek("hizmet_uyari", …)` sarmalının birebir modeli: istisna → status='error', sonuc_json NULL."""
    kutu.simdi = simdi
    try:
        kw = {"gonder_ozet": kutu.gonder_ozet} if "gonder_ozet" in (h.calistir.__kwdefaults__ or {}) else {}
        r = h.calistir(simdi, gonder=kutu.gonder, kime=KIME, baglam=defter.baglam, **kw, **ek)
        defter.ekle("hizmet_uyari", simdi, "atlandi" if r.get("durum") == "atlandi" else "ok", r)
        return r
    except Exception as e:   # noqa: BLE001
        defter.ekle("hizmet_uyari", simdi, "error", None, f"{type(e).__name__}: {e}")
        return {"durum": "error", "hata": str(e)}


# ------------------------------------------------------------------ sentetik izleme girdisi (gerçek hesapla() ile)
def skill_satirlari(pid, mape_fn, picp_fn, icn_fn, bas=dt.date(2026, 12, 2), bit=dt.date(2026, 12, 31), mod="B"):
    out, g = [], bas
    while g <= bit:
        m = mape_fn(g)
        if m is not None:
            out.append({"plant_id": pid, "date": g, "mode": mod, "mape": m, "picp80": picp_fn(g), "picp50": None, "ic_bant_n": icn_fn(g)})
        g += dt.timedelta(days=1)
    return out


def gozlem_verisi():
    """19 Aralık 2026 gözlemindeki DÖRT uyarıyı üreten sentetik günlük seri (takma adlar GES A / GES B). Değerler ileti metnini yeniden
    üretmek için seçildi; gerçek ölçüm DEĞİLDİR. Mod B verisi 2 Aralık'ta başlar (ileti: n30=10, 02.12–11.12)."""
    d = dt.date
    a_picp = lambda g: 0.80 if g <= d(2026, 12, 8) else (0.84 if g <= d(2026, 12, 14) else (0.93 if g == d(2026, 12, 15) else 0.88))   # noqa: E731
    a = skill_satirlari(A_ID, lambda g: 48.06 if g <= d(2026, 12, 11) else 77.24, a_picp, lambda g: 7 if g.day in (15, 16, 17) else 6)
    b = skill_satirlari(B_ID, lambda g: 47.06 if g <= d(2026, 12, 11) else 58.04, lambda g: 0.86, lambda g: 9 if g.day in (15, 16) else 8)
    return a + b


def a_duzelir():
    sk = gozlem_verisi()
    for r in sk:
        if r["plant_id"] == A_ID and r["date"] >= dt.date(2026, 12, 13):
            r["mape"], r["picp80"] = 40.0, 0.80
        if r["plant_id"] == A_ID and r["date"] == dt.date(2026, 12, 12):
            r["mape"], r["picp80"] = 48.0, 0.80
    return sk


def hepsi_duzelir():
    sk = gozlem_verisi()
    for r in sk:
        if r["date"] >= dt.date(2026, 12, 12):
            r["mape"], r["picp80"] = 45.0, 0.80
    return sk


SANTRALLER = [{"id": A_ID, "name": "GES A", "kalib_mode": "B"}, {"id": B_ID, "name": "GES B", "kalib_mode": "B"}]


def izleme_hesapla(simdi: dt.datetime, skill=None, santraller=None, hatalar=(), ardisik=None, onaylar=None, kosu_modu="B") -> dict:
    """mod_c_izleme_service.hesapla'yı worker'ın 06:45 UTC koşusu gibi çağırır. skill satırları «simdi»den önceki günlerle sınırlanır
    (karne ertesi gün yazılır: 19 Aralık 06:45 koşusu en son 18 Aralık satırını görür)."""
    santraller = santraller if santraller is not None else SANTRALLER
    skill = [r for r in (skill if skill is not None else gozlem_verisi()) if r["date"] < simdi.date()
             and r["date"] >= (simdi - dt.timedelta(days=37)).date()]
    kosular = [{"plant_id": s["id"], "mode": kosu_modu, "geri_dusus": None, "run_at": simdi - dt.timedelta(days=1)} for s in santraller]
    return izl.hesapla(simdi, santraller, kosular, {}, onaylar or {}, skill, list(hatalar), ardisik or {})


def izleme_kos(defter: Defter, simdi: dt.datetime, **k) -> dict:
    r = izleme_hesapla(simdi, **k)
    defter.ekle("mod_c_izleme", simdi, "ok", r)
    return r


def gun_kos(defter, kutu, gun, saatler=range(24), kayma=lambda s: 0.0, ay=12, **ek):
    for s in saatler:
        tur(defter, kutu, z(gun, s, 55, kayma(s), ay=ay), **ek)


# ------------------------------------------------------------------ yerel sahte SMTP sunucusu (yalnız stdlib)
class SahteSMTP:
    """127.0.0.1 üzerinde tek iş parçacıklı küçük SMTP sunucusu. Senaryo alanları (hepsi isteğe bağlı):
    selam        : bağlantı yanıtı (varsayılan «220 hazir»)
    gonderici_red: True → MAIL komutuna 550
    alici_red    : reddedilecek adres kümesi (550)
    alici_gecici_red: GEÇİCİ reddedilecek adres kümesi (450) — D13.1-10
    data_komut   : DATA komutuna yanıt (varsayılan «354 devam»)
    govde        : gövde sonrası yanıt (varsayılan «250 kabul»); «KOP» = yanıt vermeden bağlantıyı kapat (belirsiz teslim)
    quit         : QUIT yanıtı (varsayılan «221 hosca kal»); «KOP» = yanıtsız kapat
    Kabul edilen mektuplar `kabul` listesinde: {"gonderici", "alicilar", "ham"}; bütün komutlar `komutlar` listesinde."""

    def __init__(self, **senaryo):
        self.senaryo, self.kabul, self.komutlar, self.baglanti = dict(senaryo), [], [], 0
        sahte = self

        class H(socketserver.StreamRequestHandler):
            def _yaz(self, satir: str):
                self.wfile.write((satir + "\r\n").encode())
                self.wfile.flush()

            def handle(self):
                sahte.baglanti += 1
                s = sahte.senaryo
                self._yaz(s.get("selam", "220 sahte.ornek.invalid hazir"))
                gonderici, alicilar = None, []
                while True:
                    ham = self.rfile.readline()
                    if not ham:
                        return
                    satir = ham.decode("utf-8", "replace").strip()
                    komut = satir.split(" ", 1)[0].upper()
                    sahte.komutlar.append(komut)
                    if komut in ("EHLO", "HELO"):
                        self._yaz("250 sahte.ornek.invalid")
                    elif komut == "MAIL":
                        if s.get("gonderici_red"):
                            self._yaz("550 gonderici reddedildi")
                        else:
                            gonderici, alicilar = satir.split(":", 1)[1].split()[0].strip("<>"), []
                            self._yaz("250 tamam")
                    elif komut == "RCPT":
                        adres = satir.split(":", 1)[1].split()[0].strip("<>")
                        if adres in s.get("alici_red", ()):
                            self._yaz("550 alici reddedildi")
                        elif adres in s.get("alici_gecici_red", ()):   # D13.1-10: geçici ret (posta kutusu meşgul / gri liste)
                            self._yaz("450 alici gecici olarak reddedildi")
                        else:
                            alicilar.append(adres)
                            self._yaz("250 tamam")
                    elif komut == "DATA":
                        yanit = s.get("data_komut", "354 devam")
                        self._yaz(yanit)
                        if not yanit.startswith("354"):
                            continue
                        govde = b""
                        while True:
                            parca = self.rfile.readline()
                            if not parca or parca in (b".\r\n", b".\n"):
                                break
                            govde += parca[1:] if parca.startswith(b"..") else parca
                        g = s.get("govde", "250 kabul")
                        if g == "KOP":
                            sahte.belirsiz = govde   # sunucu aldı ama yanıt veremeden koptu: gönderici bunu BİLEMEZ
                            self.connection.shutdown(socket.SHUT_RDWR)
                            return
                        if g.startswith("250"):
                            sahte.kabul.append({"gonderici": gonderici, "alicilar": list(alicilar), "ham": govde})
                        self._yaz(g)
                    elif komut == "RSET":
                        self._yaz("250 tamam")
                    elif komut == "QUIT":
                        q = s.get("quit", "221 hosca kal")
                        if q != "KOP":
                            self._yaz(q)
                        return
                    else:
                        self._yaz("502 bilinmeyen komut")

        socketserver.TCPServer.allow_reuse_address = True
        self.srv = socketserver.TCPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        self.belirsiz = None
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def kapat(self):
        self.srv.shutdown()
        self.srv.server_close()

    def ortam(self, monkeypatch, gonderen="pvquant@gonderen.ornek.invalid"):
        """posta_service'i bu sunucuya yönlendirir (TLS ve giriş kapalı; yalnız yerel döngü adresi)."""
        monkeypatch.setenv("PVQ_SMTP_HOST", "127.0.0.1")
        monkeypatch.setenv("PVQ_SMTP_PORT", str(self.port))
        monkeypatch.setenv("PVQ_SMTP_TLS", "0")
        monkeypatch.delenv("PVQ_SMTP_USER", raising=False)
        monkeypatch.setenv("PVQ_SMTP_FROM", gonderen)
