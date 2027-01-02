"""v2.334 — ortak e-posta katmanı (dışa mektup atan TEK kapı).

Bugüne dek sistemden dışarı e-posta yalnız alarm servisinin kendi SMTP
bloğundan çıkabiliyordu ve PVQ_SMTP_HOST tanımsızsa o da atlanıyordu.
Başvuru teyidi (v2.334) ve parola sıfırlama (sıradaki dalga) aynı kapıyı
kullanacağından blok buraya taşındı; alarm_service artık buradan geçer.

Sözleşme:
- PVQ_SMTP_HOST tanımsızsa posta YAPILANDIRILMAMIŞTIR: gonder() False döner,
  hiçbir akış bu yüzden PATLAMAZ (başvuru yine tabloya düşer, alarm yine
  alerts satırı yazar). Sessiz başarı yanılsaması da yaratılmaz — çağıran,
  dönüş değerinden gönderilip gönderilmediğini bilir.
- PVQ_SMTP_TLS=0 STARTTLS'i kapatır (yalnız yerel sınama sunucusu için);
  PVQ_SMTP_USER boşsa login atlanır. Gönderim hatası yutulur ve False döner:
  posta, ana işin (kayıt) yan ürünüdür, ana işi düşüremez.
"""
from __future__ import annotations

import os
import re
import smtplib
from email.mime.text import MIMEText


def yapilandirildi() -> bool:
    return bool(os.environ.get("PVQ_SMTP_HOST"))


def gonder(kime: str, konu: str, govde: str, html: str | None = None) -> bool:
    """True = SMTP sunucusu mektubu kabul etti; False = yapılandırma yok ya da
    gönderim hatası (ayrıntı log'da, çağırana sızdırılmaz). v2.525: `html` verilirse
    düz metin + HTML (multipart/alternative) — dönem raporu gövdesi."""
    host = os.environ.get("PVQ_SMTP_HOST")
    if not host or not kime:
        return False
    try:
        if html:
            from email.mime.multipart import MIMEMultipart
            m = MIMEMultipart("alternative"); m.attach(MIMEText(govde, "plain", "utf-8")); m.attach(MIMEText(html, "html", "utf-8"))
        else:
            m = MIMEText(govde, "plain", "utf-8")
        m["Subject"] = konu
        m["From"] = os.environ.get("PVQ_SMTP_FROM") or os.environ.get("PVQ_SMTP_USER", "")
        m["To"] = kime
        with smtplib.SMTP(host, int(os.environ.get("PVQ_SMTP_PORT") or 587),
                          timeout=15) as srv:
            if os.environ.get("PVQ_SMTP_TLS", "1") != "0":
                srv.starttls()
            kullanici = os.environ.get("PVQ_SMTP_USER")
            if kullanici:
                srv.login(kullanici, os.environ.get("PVQ_SMTP_PASS", ""))
            srv.send_message(m)
        return True
    except Exception as e:   # noqa: BLE001 — posta ana işi düşüremez
        print("[posta][hata]", konu, "->", type(e).__name__, e)
        return False


# ---------------------------------------------------------------- D13 (20.12.2026): teslim durumu ayrıntılı gönderim
# `gonder` DEĞİŞMEDİ (dönüşü bool; mevcut çağrılar aynen). Aşağıdaki iki işlev yeni yollar içindir (günlük izleme özeti; bayrak
# arkasında kritik yol adayı). Aynı kapı, aynı ortam değişkenleri, aynı sunucu.
TESLIM_DURUMLARI = ("kabul", "kismi", "red", "belirsiz")


class _IzliSMTP(smtplib.SMTP):
    """smtplib.SMTP + gönderimin hangi AŞAMADA olduğunun izi (yalnız açık yöntemler sarılır; protokol davranışı değişmez).
    asama: baglanti → data_komutu → govde (gövde aktarımı başladı, yanıt bekleniyor) → govde_yanit (sunucu gövdeye yanıt verdi)."""
    asama = "baglanti"

    def putcmd(self, cmd, args=""):
        if str(cmd).lower() == "data":
            self.asama = "data_komutu"
        super().putcmd(cmd, args)

    def send(self, s):
        if self.asama == "data_onay":
            self.asama = "govde"
        super().send(s)

    def getreply(self):
        r = super().getreply()
        if self.asama == "data_komutu":
            self.asama = "data_onay" if r[0] == 354 else "data_red"
        elif self.asama == "govde":
            self.asama = "govde_yanit"
        return r


def kimlik_alani() -> str:
    """Message-ID'nin sağ yanı: gönderici adresinin alan adı (PVQ_SMTP_FROM / PVQ_SMTP_USER). Okunamıyorsa `pvquant.invalid`
    (ayrılmış, çözülmeyen ad: uydurma gerçek alan adı yazılmaz)."""
    from email.utils import parseaddr
    adres = parseaddr(os.environ.get("PVQ_SMTP_FROM") or os.environ.get("PVQ_SMTP_USER", ""))[1]
    alan = adres.rsplit("@", 1)[1].strip().lower() if "@" in adres else ""
    return alan if re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", alan) else "pvquant.invalid"


def gonder_ayrintili(kime: str, konu: str, govde: str, html: str | None = None, mesaj_kimligi: str | None = None) -> dict:
    """Yama 02 sözleşmesi AYNEN: {"durum", "asama", "neden", "alici", "reddedilen"}. Gönderim `gonder_teslim` ile yapılır (D13.1-10); buradan
    yalnız bu beş alan döner."""
    r = gonder_teslim(kime, konu, govde, html, mesaj_kimligi)
    return {k: r[k] for k in ("durum", "asama", "neden", "alici", "reddedilen")}


def _ret_sinifi(kodlar) -> tuple[int, int, str | None]:
    """SMTP yanıt kodlarından (geçici 4xx sayısı, kalıcı 5xx sayısı, sınıf). Sınıf: 'gecici' | 'kalici' | 'karisik' | None."""
    g = sum(1 for k in kodlar if isinstance(k, int) and 400 <= k < 500)
    k_ = sum(1 for k in kodlar if not (isinstance(k, int) and 400 <= k < 500))
    return g, k_, ("karisik" if g and k_ else "gecici" if g else "kalici" if k_ else None)


def gonder_teslim(kime: str, konu: str, govde: str, html: str | None = None, mesaj_kimligi: str | None = None) -> dict:
    """D13.1-10 — `gonder_ayrintili` + ret SINIFI. Döner {"durum", "asama", "neden", "alici", "reddedilen", "reddedilen_gecici",
    "reddedilen_kalici", "sinif"}. Alıcı reddinde geçici (4xx: kutu meşgul, gri liste) ve kalıcı (5xx: adres yok) retler AYRI sayılır; mektubun
    tamamı reddedildiyse `sinif` = 'gecici' | 'kalici' | 'karisik' | 'baglanti' (sunucuya ulaşılamadı / TLS / zaman aşımı) | 'yapilandirma'.
    Bu işlev yalnız SINIFLANDIRIR: yeniden gönderim YAPMAZ, politika çağırandadır. Adres hiçbir alana yazılmaz (yalnız sayılar).
    durum:
    'kabul'    = sunucu gövdeyi bütün alıcılar için kabul etti (DATA sonrası 250). Kapanıştaki (QUIT) hata kabulü DEĞİŞTİRMEZ.
    'kismi'    = sunucu gövdeyi kabul etti ama alıcıların bir kısmını reddetti (`reddedilen` = sayı; adres günlüğe yazılmaz).
    'red'      = kesin gönderilmedi (yapılandırma yok, bağlantı/TLS/giriş hatası, gönderici ya da BÜTÜN alıcılar reddi, gövdeye açık ret).
    'belirsiz' = gövde aktarımı başladıktan sonra yanıt alınamadı (kopma/zaman aşımı): teslim edilmiş de olabilir, edilmemiş de.
    «Kabul» yalnız bu sunucunun mektubu aldığını söyler; alıcı kutusuna ulaşmayı garanti etmez.
    `mesaj_kimligi` verilirse Message-ID başlığına yazılır: yalnız İZ sürmek içindir, tek başına tekrar önleme garantisi vermez."""
    host = os.environ.get("PVQ_SMTP_HOST")
    if not host or not kime:
        return {"durum": "red", "asama": "yapilandirma", "neden": "PVQ_SMTP_HOST ya da alıcı yok", "alici": 0, "reddedilen": 0,
                "reddedilen_gecici": 0, "reddedilen_kalici": 0, "sinif": "yapilandirma"}
    from email.mime.multipart import MIMEMultipart
    from email.utils import formatdate, getaddresses
    if html:
        m = MIMEMultipart("alternative"); m.attach(MIMEText(govde, "plain", "utf-8")); m.attach(MIMEText(html, "html", "utf-8"))
    else:
        m = MIMEText(govde, "plain", "utf-8")
    m["Subject"] = konu
    m["From"] = os.environ.get("PVQ_SMTP_FROM") or os.environ.get("PVQ_SMTP_USER", "")
    m["To"] = kime
    m["Date"] = formatdate(localtime=False)
    if mesaj_kimligi:
        m["Message-ID"] = mesaj_kimligi
    alici = len([a for _, a in getaddresses([kime]) if a])
    out = {"durum": "red", "asama": "baglanti", "neden": "", "alici": alici, "reddedilen": 0, "reddedilen_gecici": 0, "reddedilen_kalici": 0, "sinif": None}
    srv = None
    try:
        srv = _IzliSMTP(host, int(os.environ.get("PVQ_SMTP_PORT") or 587), timeout=15)
        if os.environ.get("PVQ_SMTP_TLS", "1") != "0":
            srv.starttls()
        kullanici = os.environ.get("PVQ_SMTP_USER")
        if kullanici:
            srv.login(kullanici, os.environ.get("PVQ_SMTP_PASS", ""))
        srv.asama = "zarf"
        reddedilen = srv.send_message(m)   # {} ya da kısmen reddedilen alıcılar; hepsi reddedilirse SMTPRecipientsRefused
        g, k_, sinif = _ret_sinifi([v[0] if isinstance(v, tuple) else None for v in (reddedilen or {}).values()])
        out.update(durum="kismi" if reddedilen else "kabul", asama="kabul", reddedilen=len(reddedilen or {}), reddedilen_gecici=g, reddedilen_kalici=k_, sinif=sinif)
    except Exception as e:   # noqa: BLE001 — posta ana işi düşüremez
        asama = getattr(srv, "asama", "baglanti")
        if isinstance(e, smtplib.SMTPRecipientsRefused):
            alicilar = getattr(e, "recipients", {}) or {}
            g, k_, sinif = _ret_sinifi([v[0] if isinstance(v, tuple) else None for v in alicilar.values()])
            out.update(reddedilen=len(alicilar), reddedilen_gecici=g, reddedilen_kalici=k_, sinif=sinif)
        elif asama != "govde":   # mektubun tamamı reddedildi: sunucunun açık yanıt kodu varsa ona göre, yoksa bağlantı sınıfı
            kod = getattr(e, "smtp_code", None)
            out["sinif"] = _ret_sinifi([kod])[2] if isinstance(kod, int) and kod >= 400 else "baglanti"
        # gövde gitti, yanıt gelmedi → belirsiz. Öteki her hata: gövde ya hiç gitmedi ya da sunucu açıkça reddetti → kesin red.
        out.update(durum="belirsiz" if asama == "govde" else "red", asama=asama, neden=type(e).__name__)
        print("[posta][%s]" % out["durum"], konu, "->", asama, type(e).__name__)
    finally:
        if srv is not None:
            try:
                srv.quit()
            except Exception:   # noqa: BLE001 — kapanış hatası kabul edilmiş mektubu «gönderilemedi» yapmaz (D13-06)
                try:
                    srv.close()
                except Exception:   # noqa: BLE001
                    pass
    if out["durum"] == "kismi":
        print("[posta][kismi]", konu, "->", f"{out['reddedilen']}/{alici} alıcı reddedildi")
    return out


def gonder_durumlu(kime: str, konu: str, govde: str, html: str | None = None, mesaj_kimligi: str | None = None) -> str:
    """`gonder_ayrintili`nin yalnız durum sözcüğünü döner: 'kabul' | 'kismi' | 'red' | 'belirsiz'."""
    return gonder_ayrintili(kime, konu, govde, html, mesaj_kimligi)["durum"]
