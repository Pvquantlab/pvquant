"""v2.588 (Faz 3 paketi F3-A) — PORTFÖY VARLIKLARI: kuruluş, portföy, zamanlı üyelik, DSG grubu, toplayıcı kapsamı, ticari sözleşme, portföy sonucu.

İlke: sahip, işletmeci, toplayıcı ve DSG yöneticisi farklı kuruluşlardır; ilişkiler ayrı ve TARİHLİDİR. Kayıt silinmez, `gecerli_bit`
ile kapatılır; bir tarihteki üyelik `uyeler(…, tarih)` ile okunur, geçmiş dönem hesabı o tarihteki üyelikle kurulur. Doğrulama:
- aynı santral aynı tarihte iki DSG portföyünde olamaz; toplayıcı portföyündeki santral aynı tarihte DSG'de olamaz (DUY m.20(4));
- dengesizlik taşımayan segment (dağıtıma/iletime bağlı lisanssız, öz tüketim) DSG üyesi olamaz;
- aynı portföyde aynı santralın çakışan iki üyeliği olamaz; gecerli_bit ≥ gecerli_bas; portföy geçerlilik aralığı dışına üyelik açılamaz.
Üyelik ve sözleşme «beyan › belgeli › doğrulandı» doğrulama durumu taşır; sözleşmeye dayalı dağılım yalnız `dogrulandi` ile etiketlenir
(F3-D). Her yazma denetim izine düşer (iz, kapı değildir). Geriye uyumluluk: `plants.params_json.dsg_kodu` beyanı korunur;
`dsg_uyelik_kodlari` boşsa DSG gruplaması beyana düşer (`dengesizlik_service.dsg_gruplari`).

Faz 3 tur 2 P2 (04.12.2026; 03 §3.2 D-1…D-9, §3.3; 02 §6 M-03…M-06) — DSG/toplayıcı («uzlaştırma türlü») üyelikte mevzuat uyumu, onay ve tarihsel geçerlilik:
- D-2 ay başı: başlangıç ve bitiş ayın 1'i, bitiş hariç sınır ve başlangıçtan sonra (kaynak `devir` = m.34(5) santral devri hariç); DB CHECK ile çift kapı.
- M-03 katılımcı tutarlılığı: `pg_advisory_xact_lock(hashtext(tenant|katılımcı))` altında aynı katılımcının diğer santralleri çakışan tarihte farklı DSG
  statüsünde olamaz (başka DSG / toplayıcı → 422, santral adıyla; DSG dışında kalan kardeş → uyarı). Katılımcı kodu yoksa denetim atlanır (uyarı).
- M-06 toplayıcı giriş koşulları (TFY m.8–10): lisanslı > 100 MW → 422; işletmede değil → 422 (tarih yoksa uyarı); lisanssız 10 yıl dolmadı → 422
  (tarih yoksa uyarı) + Ç-09 mevzuat çelişkisi uyarısı; toplam 2000 MW / lisanssız 500 MW aşımı uyarı.
- §3.3 madde 5 kapatma: yalnız `gecerli_bit` ay başına çekilir; en erken içinde bulunulan ayı izleyen ayın 1'i; daha erken bitiş geçmiş düzeltmedir.
  DSG üyeliği katılımcı bazındadır: aynı katılımcının bütün DSG santralleri aynı bitişle birlikte kapanır (`birlikte=True` / `katilimci_kapat`), yalnız biri → 422.
- D-8 onay: kayıt `bekliyor` açılır; `uyelik_karar` / `sozlesme_karar` (onay/ret admin + dört göz; geri çekme yalnız açan; son durum değişmez → 409).
  Onaylanmamış kaydın etkin doğrulaması «beyan»dır (`dogrulama_etkin`; `DOGRULAMA_ONAYA_BAGLI` ile `dogrulama` alanının kendisi de düşürülür);
  reddedilen / geri çekilen kayıt etkin listelerden düşer ve DB dışlamasını serbest bırakır.
- D-9 geçmiş düzeltme: kapanmış aya (kapanış kaydı olan döneme) dokunan üyelik/sözleşme kaydı ya da kapatması için `neden` + belge zorunlu; onaylanınca
  `gecmis_duzeltme_uygula` etkilenen dönemlere yeni kapanış REVİZYONU yazar (eski revizyon okunur kalır). Kapanış kaydı yoksa yeniden hesaplanacak dönem
  yoktur; tarihsel beyan serbesttir (neden verilmişse izde tutulur).
- D-3 sözleşme payları `plant_id` anahtarlı (ad anahtarı yalnız portföy üyesi santral adına çözülürse geçiş olarak kabul edilir; okumada ad yedeği başka kolda).
Analitik portföyde (isletme/ozel) ay başı, katılımcı, onay ve revizyon kuralları uygulanmaz."""
from __future__ import annotations

import json
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from pvquant.db import tenant_baglami
from pvquant.services import denetim_service
from pvquant.services.dengesizlik_service import _pj, segment_bilgisi

KURULUS_TURLERI = ("sahip", "isletmeci", "toplayici", "dsg_yoneticisi", "gts", "diger")
PORTFOY_TURLERI = ("toplayici", "dsg", "isletme", "ozel")
UZLASTIRMA_TURLERI = ("dsg", "toplayici")   # Faz 3 tur 2 (D-1): mevzuat kuralları yalnız bu iki türe bağlanır; isletme/ozel analitiktir
UYELIK_KAYNAKLARI = ("beyan", "belge", "paylasim", "devir")   # Faz 3 tur 2: devir = m.34(5) santral devri (gün serbest)
DOGRULAMA_DURUMLARI = ("beyan", "belgeli", "dogrulandi")
SOZLESME_TURLERI = ("satis", "dsg_uyelik", "toplayici", "isletme")
DENGESIZLIK_SORUMLULARI = ("santral", "toplayici", "dsg", "gts")
DAGITIM_YONTEMLERI = ("sapma", "esit", "uretim", "sabit_pay", "ozel")
SONUC_TURLERI = ("tahmin", "sapma", "dsg", "finans", "revizyon", "kapanis", "risk")   # Faz 3 tur 2: önceki ay kapanışı, ileri risk arşivi
ONAY_DURUMLARI = ("bekliyor", "onaylandi", "reddedildi", "geri_cekildi")
KARARLAR = ("onaylandi", "reddedildi", "geri_cekildi")
ETKIN_OLMAYAN = ("reddedildi", "geri_cekildi")   # etkin listelerden düşer; DB dışlaması da bu kayıtları saymaz
SISTEM_KULLANICISI = "00000000-0000-4000-8000-00000000a680"   # aktörsüz yazma (gece işi, göç, test) — denetim izinde «sistem»
DSG_DISI_SEGMENTLER = ("lisanssiz_iletim", "lisanssiz_dagitim", "oz_tuketim_saatlik")
LISANSLI_SEGMENTLER = ("lisansli_serbest", "lisansli_yekdem", "yeka")
LISANSSIZ_SEGMENTLER = ("lisanssiz_iletim", "lisanssiz_dagitim", "oz_tuketim_saatlik")
TOPLAYICI_TEK_TESIS_MW = 100.0     # TFY m.8(2): lisanslı tesis ≤ 100 MW (02 §2 tablo «Giriş koşulu»)
TOPLAYICI_TOPLAM_MW = 2000.0       # TFY m.10(1): portföy toplamı (uyarı; aşımda çıkarma M+2)
TOPLAYICI_LISANSSIZ_MW = 500.0     # TFY m.10(1): lisanssız toplamı (uyarı)
LISANSSIZ_ALIM_YILI = 10           # TFY m.2(2), m.9(1): lisanssız yalnız 10 yıllık alım süresi dolmuşsa
DOGRULAMA_ONAYA_BAGLI = False
"""D-8 «onay bekleyen kayıt hesapta beyan»: True → okuma uçlarında `dogrulama` alanı onaylanmamış kayıtta «beyan»a düşer (ham değer `dogrulama_kayit`).
False (geçiş) → `dogrulama` kayıt değeri kalır, etkin değer `dogrulama_etkin`te verilir. v2588/v2591/v2593/v2594 testleri onaysız «dogrulandi»
bekler; onlar onay adımı alınca True yapılır (P3)."""
SONSUZ = date(9999, 12, 31)
DOGRULAMA_AD = {"beyan": "Beyan", "belgeli": "Belgeli", "dogrulandi": "Doğrulandı"}
AY_BASI_MESAJI = "üyelik ay başında başlar/biter (DUY m.34); örn. 2027-01-01"


class PortfoyHatasi(ValueError):
    """Doğrulama hatası (API 422'ye çevirir); ileti müşteri dilinde."""


class YetkiHatasi(PortfoyHatasi):
    """Yetki hatası (API 403): dört göz — kaydı açan onaylayamaz/reddedemez; onay ve ret admin ister; geri çekme yalnız açana."""


class DurumHatasi(PortfoyHatasi):
    """Durum hatası (API 409): bekliyor dışındaki kayıt karara bağlanamaz; reddedilen/geri çekilen kayıt değiştirilemez."""


class CakismaHatasi(PortfoyHatasi):
    """Eşzamanlı çakışan kayıt (DB dışlama kısıtı; API 409)."""


def _tarih(v, ad: str = "tarih", zorunlu: bool = True) -> date | None:
    if v is None or v == "":
        if zorunlu:
            raise PortfoyHatasi(f"{ad} zorunlu")
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v))
    except ValueError as e:
        raise PortfoyHatasi(f"{ad} YYYY-AA-GG biçiminde olmalı") from e


def _aralik(bas, bit) -> tuple[date, date | None]:
    b = _tarih(bas, "gecerli_bas"); e = _tarih(bit, "gecerli_bit", zorunlu=False)
    if e is not None and e < b:
        raise PortfoyHatasi("bitiş tarihi başlangıçtan önce olamaz")
    return b, e


def _secenek(v, secenekler: tuple, ad: str, zorunlu: bool = True):
    if v is None or v == "":
        if zorunlu:
            raise PortfoyHatasi(f"{ad} zorunlu")
        return None
    if v not in secenekler:
        raise PortfoyHatasi(f"{ad} şu değerlerden biri olmalı: {', '.join(secenekler)}")
    return v


def _aktor_id(aktor: dict | None) -> str:
    """D-8: oluşturan/karar veren kimliği oturumdan; aktörsüz yazmalar (gece işi, göç, test) sistem kullanıcısına yazılır ve onay veremez."""
    a = (aktor or {}).get("sub")
    return str(a) if a else SISTEM_KULLANICISI


def _iz(eylem: str, tenant_id, aktor: dict | None, nesne_tur: str, nesne_id, ayrinti: dict | None = None) -> None:
    a = aktor or {}
    denetim_service.kaydet("musteri", eylem, aktor_id=a.get("sub"), aktor_eposta=a.get("email"), tenant_id=tenant_id,
                           nesne_tur=nesne_tur, nesne_id=nesne_id, ayrinti=ayrinti)


def _satir(r) -> dict:
    d = dict(r._mapping)
    for k, v in list(d.items()):
        if isinstance(v, uuid.UUID):   # uuid → str (Faz 3 tur 2 P3: eski `hasattr(v, "hex")` float'ı da dizeye çeviriyordu — kapasite «"1000.0"»)
            d[k] = str(v)
        elif isinstance(v, (datetime, date)):
            d[k] = v.isoformat()
    return d


# ---------------------------------------------------------------- Faz 3 tur 2 yardımcıları (tarih, DB hatası, onay alanları)
def _ay_basi(d: date) -> date:
    return date(d.year, d.month, 1)


def _sonraki_ay_basi(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def _yil_ekle(d: date, n: int) -> date:
    try:
        return date(d.year + n, d.month, d.day)
    except ValueError:   # 29 Şubat
        return date(d.year + n, d.month, 28)


def _bugun(bugun=None) -> date:
    """Kural tarihleri için «bugün» (test ve yeniden üretim için verilebilir)."""
    return _tarih(bugun, "bugun") if bugun else date.today()


def _uuid_mu(v) -> bool:
    try:
        uuid.UUID(str(v))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


def _tarih_ops(v) -> date | None:
    try:
        return _tarih(v, zorunlu=False)
    except PortfoyHatasi:
        return None


def _db_hatasi(e: IntegrityError) -> PortfoyHatasi:
    """DB kısıt/tetikleyici ihlalini müşteri diline çevirir: dışlama → CakismaHatasi (409); CHECK/tetikleyici → PortfoyHatasi (422)."""
    orig = getattr(e, "orig", None)
    ad = type(orig).__name__
    diag = getattr(orig, "diag", None)
    kisit = (getattr(diag, "constraint_name", None) or "") if diag is not None else ""
    mesaj = (getattr(diag, "message_primary", None) or str(orig or e)) if diag is not None else str(orig or e)
    if ad == "ExclusionViolation":
        if "katilimci" in kisit:
            return CakismaHatasi("eşzamanlı çakışan kayıt: aynı katılımcı aynı tarihlerde başka bir DSG portföyüne yazıldı (D-7)")
        return CakismaHatasi("eşzamanlı çakışan kayıt: santralın aynı tarihlerde başka bir DSG/toplayıcı üyeliği yazıldı (D-1)")
    if ad == "CheckViolation":
        if kisit == "portfoy_uyelik_ay_basi":
            return PortfoyHatasi(AY_BASI_MESAJI)
        if kisit.endswith("_karar_tutarli"):
            return PortfoyHatasi("karar tutarsız: onay ve ret için karar veren kaydı açandan farklı olmalı, geri çekme yalnız açan (DB kuralı D-8)")
        return PortfoyHatasi(mesaj)   # tetikleyici iletileri Türkçe (oluşturan değişmez, son durum değişmez, ana veri silinmez)
    raise e


@contextmanager
def _yazma_baglami(tenant_id, aktor: dict | None):
    """tenant_baglami(tenant, app.user_id) + DB kısıt ihlali çevirisi (INSERT/UPDATE anında ya da COMMIT'te)."""
    try:
        with tenant_baglami(tenant_id, _aktor_id(aktor)) as s:
            yield s
    except IntegrityError as e:
        raise _db_hatasi(e) from e


def _onay_alanlari(d: dict) -> dict:
    """D-8 okuma: `dogrulama_kayit` ham değer; `dogrulama_etkin` onaylanmamış kayıtta «beyan»; DOGRULAMA_ONAYA_BAGLI ise `dogrulama` da düşer."""
    ham = d.get("dogrulama") or "beyan"
    d["dogrulama_kayit"] = ham
    d["dogrulama_etkin"] = ham if d.get("onay_durumu") == "onaylandi" else "beyan"
    if DOGRULAMA_ONAYA_BAGLI:
        d["dogrulama"] = d["dogrulama_etkin"]
    d["dogrulama_ad"] = DOGRULAMA_AD[d["dogrulama"]]
    d["dogrulama_etkin_ad"] = DOGRULAMA_AD[d["dogrulama_etkin"]]
    return d


# ---------------------------------------------------------------- kuruluş
def kurulus_ekle(tenant_id, ad: str, tur: str, epias_kodu: str | None = None, notlar: str | None = None, aktor: dict | None = None) -> str:
    ad = (ad or "").strip()
    if not ad:
        raise PortfoyHatasi("kuruluş adı zorunlu")
    tur = _secenek(tur, KURULUS_TURLERI, "kuruluş türü")
    with tenant_baglami(tenant_id) as s:
        if s.execute(text("SELECT 1 FROM kurulus WHERE ad = :ad"), {"ad": ad}).first():
            raise PortfoyHatasi("bu adda bir kuruluş zaten var")
        kid = s.execute(text("INSERT INTO kurulus(tenant_id, ad, tur, epias_kodu, notlar) VALUES(CAST(:t AS uuid), :ad, :tur, :e, :n) RETURNING id"),
                        {"t": str(tenant_id), "ad": ad, "tur": tur, "e": (epias_kodu or None), "n": notlar}).scalar()
    _iz("kurulus_ekle", tenant_id, aktor, "kurulus", kid, {"ad": ad, "tur": tur})
    return str(kid)


def kurulus_guncelle(tenant_id, kurulus_id, aktor: dict | None = None, **alanlar) -> dict:
    izinli = {"ad", "tur", "epias_kodu", "notlar", "aktif"}
    degisen = {k: v for k, v in alanlar.items() if k in izinli}
    if "tur" in degisen:
        degisen["tur"] = _secenek(degisen["tur"], KURULUS_TURLERI, "kuruluş türü")
    if "ad" in degisen and not (degisen["ad"] or "").strip():
        raise PortfoyHatasi("kuruluş adı boş olamaz")
    if not degisen:
        raise PortfoyHatasi("değiştirilecek alan yok")
    with tenant_baglami(tenant_id) as s:
        eski = s.execute(text("SELECT * FROM kurulus WHERE id = CAST(:k AS uuid)"), {"k": str(kurulus_id)}).first()
        if eski is None:
            raise PortfoyHatasi("kuruluş bulunamadı")
        kume = ", ".join(f"{k} = :{k}" for k in degisen)
        s.execute(text(f"UPDATE kurulus SET {kume}, updated_at = now() WHERE id = CAST(:k AS uuid)"), {**degisen, "k": str(kurulus_id)})
        yeni = _satir(s.execute(text("SELECT * FROM kurulus WHERE id = CAST(:k AS uuid)"), {"k": str(kurulus_id)}).first())
    _iz("kurulus_guncelle", tenant_id, aktor, "kurulus", kurulus_id, {k: {"eski": _satir(eski).get(k), "yeni": degisen[k]} for k in degisen})
    return yeni


def kuruluslar(tenant_id, aktif: bool | None = True) -> list[dict]:
    with tenant_baglami(tenant_id) as s:
        q = "SELECT * FROM kurulus" + (" WHERE aktif = :a" if aktif is not None else "") + " ORDER BY ad"
        return [_satir(r) for r in s.execute(text(q), {"a": aktif} if aktif is not None else {})]


# ---------------------------------------------------------------- portföy
def portfoy_ekle(tenant_id, ad: str, tur: str, gecerli_bas, gecerli_bit=None, kurulus_id=None, notlar: str | None = None,
                 dsg: dict | None = None, toplayici: dict | None = None, aktor: dict | None = None) -> str:
    """dsg = {"dsg_kodu", "yonetici_kurulus_id"?, "netlesme"?} (tur 'dsg' için zorunlu); toplayici = {"kurulus_id"?, "sorumluluk"?} (tur 'toplayici')."""
    ad = (ad or "").strip()
    if not ad:
        raise PortfoyHatasi("portföy adı zorunlu")
    tur = _secenek(tur, PORTFOY_TURLERI, "portföy türü")
    b, e = _aralik(gecerli_bas, gecerli_bit)
    if tur == "dsg" and not (dsg and str(dsg.get("dsg_kodu") or "").strip()):
        raise PortfoyHatasi("DSG portföyü için DSG kodu zorunlu")
    with tenant_baglami(tenant_id) as s:
        if s.execute(text("SELECT 1 FROM portfoy WHERE ad = :ad"), {"ad": ad}).first():
            raise PortfoyHatasi("bu adda bir portföy zaten var")
        if kurulus_id and not s.execute(text("SELECT 1 FROM kurulus WHERE id = CAST(:k AS uuid)"), {"k": str(kurulus_id)}).first():
            raise PortfoyHatasi("kuruluş bulunamadı")
        pid = s.execute(text("INSERT INTO portfoy(tenant_id, ad, tur, kurulus_id, gecerli_bas, gecerli_bit, notlar, olusturan) "
                             "VALUES(CAST(:t AS uuid), :ad, :tur, CAST(:k AS uuid), :b, :e, :n, CAST(:o AS uuid)) RETURNING id"),
                        {"t": str(tenant_id), "ad": ad, "tur": tur, "k": str(kurulus_id) if kurulus_id else None, "b": b, "e": e, "n": notlar,
                         "o": (aktor or {}).get("sub")}).scalar()
        if tur == "dsg":
            s.execute(text("INSERT INTO dsg_grubu(portfoy_id, tenant_id, dsg_kodu, yonetici_kurulus_id, netlesme_json) "
                           "VALUES(:p, CAST(:t AS uuid), :kod, CAST(:y AS uuid), CAST(:n AS jsonb))"),
                      {"p": pid, "t": str(tenant_id), "kod": str(dsg["dsg_kodu"]).strip(), "y": str(dsg["yonetici_kurulus_id"]) if dsg.get("yonetici_kurulus_id") else None,
                       "n": json.dumps(dsg.get("netlesme") or {}, ensure_ascii=False)})
        if tur == "toplayici":
            tp = toplayici or {}
            s.execute(text("INSERT INTO toplayici_kapsami(portfoy_id, tenant_id, kurulus_id, sorumluluk_json) VALUES(:p, CAST(:t AS uuid), CAST(:k AS uuid), CAST(:j AS jsonb))"),
                      {"p": pid, "t": str(tenant_id), "k": str(tp["kurulus_id"]) if tp.get("kurulus_id") else (str(kurulus_id) if kurulus_id else None),
                       "j": json.dumps(tp.get("sorumluluk") or {}, ensure_ascii=False)})
    _iz("portfoy_ekle", tenant_id, aktor, "portfoy", pid, {"ad": ad, "tur": tur, "gecerli_bas": b.isoformat(), "gecerli_bit": e.isoformat() if e else None,
                                                           "dsg_kodu": (dsg or {}).get("dsg_kodu")})
    return str(pid)


def portfoy_guncelle(tenant_id, portfoy_id, aktor: dict | None = None, **alanlar) -> dict:
    """ad, gecerli_bit, notlar, kurulus_id; DSG için dsg_kodu / yonetici_kurulus_id / netlesme; toplayıcı için sorumluluk. Tür değişmez."""
    with tenant_baglami(tenant_id) as s:
        eski = s.execute(text("SELECT * FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
        if eski is None:
            raise PortfoyHatasi("portföy bulunamadı")
        ana = {k: v for k, v in alanlar.items() if k in ("ad", "gecerli_bit", "notlar", "kurulus_id")}
        degisiklik: dict = {}
        if ana:
            if "ad" in ana and not (ana["ad"] or "").strip():
                raise PortfoyHatasi("portföy adı boş olamaz")
            if "gecerli_bit" in ana:
                ana["gecerli_bit"] = _tarih(ana["gecerli_bit"], "gecerli_bit", zorunlu=False)
                if ana["gecerli_bit"] is not None and ana["gecerli_bit"] < eski._mapping["gecerli_bas"]:
                    raise PortfoyHatasi("bitiş tarihi başlangıçtan önce olamaz")
            if "kurulus_id" in ana:
                ana["kurulus_id"] = str(ana["kurulus_id"]) if ana["kurulus_id"] else None
            kume = ", ".join(f"{k} = CAST(:{k} AS uuid)" if k == "kurulus_id" else f"{k} = :{k}" for k in ana)
            s.execute(text(f"UPDATE portfoy SET {kume}, updated_at = now() WHERE id = CAST(:p AS uuid)"), {**ana, "p": str(portfoy_id)})
            degisiklik.update({k: {"eski": _satir(eski).get(k), "yeni": (v.isoformat() if isinstance(v, date) else v)} for k, v in ana.items()})
        if eski._mapping["tur"] == "dsg" and any(k in alanlar for k in ("dsg_kodu", "yonetici_kurulus_id", "netlesme")):
            if "dsg_kodu" in alanlar and not str(alanlar["dsg_kodu"] or "").strip():
                raise PortfoyHatasi("DSG kodu boş olamaz")
            parcalar = []; prm: dict = {"p": str(portfoy_id)}
            if "dsg_kodu" in alanlar:
                parcalar.append("dsg_kodu = :kod"); prm["kod"] = str(alanlar["dsg_kodu"]).strip()
            if "yonetici_kurulus_id" in alanlar:
                parcalar.append("yonetici_kurulus_id = CAST(:y AS uuid)"); prm["y"] = str(alanlar["yonetici_kurulus_id"]) if alanlar["yonetici_kurulus_id"] else None
            if "netlesme" in alanlar:
                parcalar.append("netlesme_json = CAST(:n AS jsonb)"); prm["n"] = json.dumps(alanlar["netlesme"] or {}, ensure_ascii=False)
            s.execute(text(f"UPDATE dsg_grubu SET {', '.join(parcalar)}, updated_at = now() WHERE portfoy_id = CAST(:p AS uuid)"), prm)
            degisiklik.update({k: alanlar[k] for k in ("dsg_kodu", "yonetici_kurulus_id", "netlesme") if k in alanlar})
        if eski._mapping["tur"] == "toplayici" and "sorumluluk" in alanlar:
            s.execute(text("UPDATE toplayici_kapsami SET sorumluluk_json = CAST(:j AS jsonb), updated_at = now() WHERE portfoy_id = CAST(:p AS uuid)"),
                      {"j": json.dumps(alanlar["sorumluluk"] or {}, ensure_ascii=False), "p": str(portfoy_id)})
            degisiklik["sorumluluk"] = alanlar["sorumluluk"]
        if not degisiklik:
            raise PortfoyHatasi("değiştirilecek alan yok")
    _iz("portfoy_guncelle", tenant_id, aktor, "portfoy", portfoy_id, degisiklik)
    return portfoy(tenant_id, portfoy_id)


def _portfoy_satiri(s, pid: str) -> dict | None:
    r = s.execute(text(
        "SELECT p.*, k.ad AS kurulus_ad, k.tur AS kurulus_tur, d.dsg_kodu, d.yonetici_kurulus_id, d.netlesme_json, "
        "t.kurulus_id AS toplayici_kurulus_id, t.sorumluluk_json FROM portfoy p LEFT JOIN kurulus k ON k.id = p.kurulus_id "
        "LEFT JOIN dsg_grubu d ON d.portfoy_id = p.id LEFT JOIN toplayici_kapsami t ON t.portfoy_id = p.id WHERE p.id = CAST(:p AS uuid)"), {"p": pid}).first()
    return _satir(r) if r is not None else None


def portfoy(tenant_id, portfoy_id, tarih: date | None = None) -> dict:
    """Portföy + o tarihteki üyeler (varsayılan bugün) + geçerli sözleşmeler."""
    with tenant_baglami(tenant_id) as s:
        p = _portfoy_satiri(s, str(portfoy_id))
    if p is None:
        raise PortfoyHatasi("portföy bulunamadı")
    t = tarih or date.today()
    p["uyeler"] = uyeler(tenant_id, portfoy_id, t)
    p["sozlesmeler"] = sozlesmeler(tenant_id, portfoy_id=portfoy_id, tarih=t)
    p["tarih"] = t.isoformat()
    return p


def portfoyler(tenant_id, tarih: date | None = None, tur: str | None = None) -> list[dict]:
    """Kiracının portföyleri; `tarih` verilirse o tarihte geçerli olanlar ve o tarihteki üye sayısı."""
    t = tarih or date.today()
    with tenant_baglami(tenant_id) as s:
        q = ("SELECT p.id, p.ad, p.tur, p.kurulus_id, k.ad AS kurulus_ad, p.gecerli_bas, p.gecerli_bit, p.notlar, d.dsg_kodu, "
             "(SELECT count(*) FROM portfoy_uyelik u WHERE u.portfoy_id = p.id AND u.gecerli_bas <= :t AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :t "
             "AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi')) AS uye_sayisi, "
             "(p.gecerli_bas <= :t AND COALESCE(p.gecerli_bit, DATE '9999-12-31') > :t) AS gecerli "
             "FROM portfoy p LEFT JOIN kurulus k ON k.id = p.kurulus_id LEFT JOIN dsg_grubu d ON d.portfoy_id = p.id")
        kosul = []
        prm: dict = {"t": t}
        if tarih is not None:
            kosul.append("p.gecerli_bas <= :t AND COALESCE(p.gecerli_bit, DATE '9999-12-31') > :t")
        if tur:
            kosul.append("p.tur = :tur"); prm["tur"] = _secenek(tur, PORTFOY_TURLERI, "portföy türü")
        if kosul:
            q += " WHERE " + " AND ".join(kosul)
        return [_satir(r) for r in s.execute(text(q + " ORDER BY p.ad"), prm)]




# ---------------------------------------------------------------- üyelik (zamanlı)
def _cakisma_sorgusu(s, plant_id: str, b: date, e: date | None, turler: tuple[str, ...] | None = None, portfoy_id: str | None = None, haric: str | None = None) -> list[dict]:
    """Çakışan üyelikler; reddedilen/geri çekilen kayıtlar sayılmaz (geri çekme dışlamayı serbest bırakır — D-1/D-8)."""
    q = ("SELECT u.id, u.portfoy_id, p.ad AS portfoy_ad, p.tur, u.gecerli_bas, u.gecerli_bit, u.onay_durumu FROM portfoy_uyelik u JOIN portfoy p ON p.id = u.portfoy_id "
         "WHERE u.plant_id = CAST(:pl AS uuid) AND u.gecerli_bas < :e AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :b "
         "AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi')")
    prm: dict = {"pl": plant_id, "b": b, "e": e or SONSUZ}
    if turler:
        q += " AND p.tur = ANY(:turler)"; prm["turler"] = list(turler)
    if portfoy_id:
        q += " AND u.portfoy_id = CAST(:p AS uuid)"; prm["p"] = portfoy_id
    if haric:
        q += " AND u.id <> CAST(:h AS uuid)"; prm["h"] = haric
    return [_satir(r) for r in s.execute(text(q), prm)]


def _ay_basi_denetimi(b: date, e: date | None, kaynak: str) -> None:
    """D-2 (K-4 = 422): DSG/toplayıcı üyeliği ayın 1'inde başlar ve biter (hariç sınır); m.34(5) santral devri (kaynak devir) gün serbest."""
    if kaynak == "devir":
        return
    if b.day != 1 or (e is not None and e.day != 1):
        raise PortfoyHatasi(AY_BASI_MESAJI)
    if e is not None and e <= b:
        raise PortfoyHatasi("bitiş başlangıçtan sonra olmalı (hariç sınır); en erken başlangıcı izleyen ayın 1'i")


def _katilimci_kilidi(s, tenant_id, katilimci_kodu: str) -> None:
    """M-03: katılımcı bazlı danışma kilidi — aynı katılımcının eşzamanlı yazmaları işlem sonuna kadar sıraya girer (03 §3.2 son paragraf)."""
    s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"{tenant_id}|{katilimci_kodu}"})


def _katilimci_kardesleri(s, katilimci_kodu: str, plant_id: str, b: date, e: date | None, haric: str | None = None) -> list[dict]:
    q = ("SELECT u.id, u.plant_id, pl.name AS santral, u.portfoy_id, p.ad AS portfoy_ad, p.tur, u.gecerli_bas, u.gecerli_bit, u.onay_durumu "
         "FROM portfoy_uyelik u JOIN portfoy p ON p.id = u.portfoy_id JOIN plants pl ON pl.id = u.plant_id "
         "WHERE u.katilimci_kodu = :kod AND u.plant_id <> CAST(:pl AS uuid) AND u.uzlastirma_turu IS NOT NULL "
         "AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi') AND u.gecerli_bas < :e AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :b")
    prm: dict = {"kod": katilimci_kodu, "pl": plant_id, "b": b, "e": e or SONSUZ}
    if haric:
        q += " AND u.id <> CAST(:h AS uuid)"; prm["h"] = haric
    return [_satir(r) for r in s.execute(text(q + " ORDER BY pl.name"), prm)]


def _katilimci_tutarlilik(s, katilimci_kodu: str, plant_id: str, portfoy_id: str, tur: str, b: date, e: date | None, haric: str | None = None) -> list[str]:
    """M-03 (02 §6, 03 §3.2): aynı katılımcının diğer santralleri çakışan tarihte farklı DSG statüsünde olamaz. Kilit alınmış olmalı.
    DSG'ye giriş: kardeş başka DSG'de → 422 (DB'de D-7 dışlaması da var); kardeş toplayıcıda → 422; kardeş hiçbir DSG'de değil → uyarı (sırayla ekleniyor olabilir).
    Toplayıcıya giriş: kardeş DSG'de → 422. Döner: uyarılar."""
    uyarilar: list[str] = []
    kardesler = _katilimci_kardesleri(s, katilimci_kodu, plant_id, b, e, haric)
    for k in kardesler:
        if tur == "dsg" and k["tur"] == "dsg" and k["portfoy_id"] != str(portfoy_id):
            raise PortfoyHatasi(f"katılımcı tutarsızlığı ({katilimci_kodu}): aynı katılımcının «{k['santral']}» santrali {k['gecerli_bas']} itibarıyla başka bir DSG "
                                f"portföyünde («{k['portfoy_ad']}»); DSG üyeliği katılımcı bazındadır (DUY m.20, m.34) — önce o üyeliği kapatın ya da aynı portföyü seçin")
        if tur == "dsg" and k["tur"] == "toplayici":
            raise PortfoyHatasi(f"katılımcı tutarsızlığı ({katilimci_kodu}): «{k['santral']}» aynı tarihlerde toplayıcı portföyünde («{k['portfoy_ad']}»); "
                                "aynı katılımcının bir santrali DSG'de diğeri toplayıcıda olamaz (DUY m.20(4)-(5))")
        if tur == "toplayici" and k["tur"] == "dsg":
            raise PortfoyHatasi(f"katılımcı tutarsızlığı ({katilimci_kodu}): «{k['santral']}» aynı tarihlerde DSG üyesi («{k['portfoy_ad']}»); "
                                "aynı katılımcının bir santrali toplayıcıda diğeri DSG'de olamaz (DUY m.20(4)-(5))")
    if tur == "dsg":
        dsgli = {k["plant_id"] for k in kardesler if k["tur"] == "dsg"}
        rows = s.execute(text("SELECT id, name FROM plants WHERE id <> CAST(:pl AS uuid) AND NOT archived AND NULLIF(btrim(params_json->>'piyasa_katilimcisi'), '') = :kod ORDER BY name"),
                         {"pl": plant_id, "kod": katilimci_kodu})
        for r in rows:
            if str(r.id) not in dsgli:
                uyarilar.append(f"aynı katılımcının ({katilimci_kodu}) «{r.name}» santrali bu tarihlerde DSG üyesi değil; DSG üyeliği katılımcı bazındadır — "
                                "o santralı da aynı portföye ekleyin (M-03)")
    return uyarilar


def _mw(pl_m) -> float:
    """Kurulu güç (MW): AC sınırı varsa o (MWe), yoksa DC kapasite (kWp) — 100 MW eşiği mekanik/kurulu güçle okunur (takvim BDB02 ile aynı yaklaşım)."""
    kw = pl_m.get("ac_limit_kw") or pl_m.get("capacity_kwp") or 0.0
    return float(kw) / 1000.0


def _toplayici_giris_denetimi(s, pl, sb: dict, portfoy_id: str, b: date, e: date | None) -> list[str]:
    """M-06 / TFY m.8–10 (02 §2 tablo «Giriş koşulu», §6 M-06): kesin kurallar 422, doğrulanamayan koşullar ve toplam aşımı uyarı.
    Lisanslı: ≤ 100 MW (aksi 422) ve işletmede (kabul/işletmeye giriş tarihi üyelik başlangıcından sonra → 422; tarih yoksa uyarı).
    Lisanssız: 10 yıllık alım süresi dolmuş (işletmeye giriş + 10 yıl > başlangıç → 422; tarih yoksa uyarı) + Ç-09 mevzuat çelişkisi uyarısı (kayıt engellenmez).
    Toplam: portföy ≤ 2000 MW, lisanssız ≤ 500 MW (TFY m.10(1)) → aşımda uyarı (aşımda çıkarma M+2; tek tesis 100 MW aşımında M+1)."""
    m = pl._mapping; pj = _pj(m["params_json"]); seg = sb["segment"]; ad = m["name"]; mw = _mw(m)
    uyarilar: list[str] = []
    kabul = _tarih_ops(pj.get("kabul_tarihi")); giris = _tarih_ops(pj.get("isletmeye_giris"))
    if seg in LISANSLI_SEGMENTLER:
        if mw > TOPLAYICI_TEK_TESIS_MW:
            raise PortfoyHatasi(f"«{ad}» lisanslı tesisin kurulu gücü {mw:g} MW, 100 MW sınırını aşıyor; toplayıcı portföyüne giremez (TFY m.8(2))")
        isletme = kabul or giris
        if isletme is not None and isletme > b:
            raise PortfoyHatasi(f"«{ad}» üyelik başlangıcında ({b.isoformat()}) işletmede değil (kabul/işletmeye giriş {isletme.isoformat()}); "
                                "toplayıcı portföyüne yalnız işletmedeki tesis girer (TFY m.8(2))")
        if isletme is None:
            uyarilar.append(f"«{ad}»: işletmede olduğu doğrulanamadı — kabul ya da işletmeye giriş tarihi girilmedi (TFY m.8(2); Santral tarihleri formu)")
    elif seg in LISANSSIZ_SEGMENTLER:
        ilk = giris or kabul
        if ilk is not None and _yil_ekle(ilk, LISANSSIZ_ALIM_YILI) > b:
            raise PortfoyHatasi(f"«{ad}» lisanssız tesis 10 yıllık alım süresi dolmadan ({_yil_ekle(ilk, LISANSSIZ_ALIM_YILI).isoformat()}) toplayıcıya giremez (TFY m.2(2), m.9(1))")
        if ilk is None:
            uyarilar.append(f"«{ad}»: 10 yıllık alım süresinin dolduğu doğrulanamadı — işletmeye giriş tarihi girilmedi (TFY m.2(2), m.9(1))")
        uyarilar.append(f"«{ad}»: lisanssız tesisin toplayıcı yolu mevzuat çelişkisi taşır (CB 11415 Md.2(3) ↔ LÜY Ek m.2, YEKY m.8(3)(b)); kayıt engellenmez (Ç-09)")
    else:
        uyarilar.append(f"«{ad}»: segment girilmedi; toplayıcı giriş koşulları (TFY m.8–10) denetlenemedi")
    rows = s.execute(text(
        "SELECT pl.capacity_kwp, pl.ac_limit_kw, pl.params_json FROM portfoy_uyelik u JOIN plants pl ON pl.id = u.plant_id WHERE u.portfoy_id = CAST(:p AS uuid) "
        "AND u.plant_id <> CAST(:pl AS uuid) AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi') AND u.gecerli_bas < :e AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :b"),
        {"p": portfoy_id, "pl": str(m["id"]), "b": b, "e": e or SONSUZ}).fetchall()
    toplam = mw + sum(_mw(r._mapping) for r in rows)
    lisanssiz = (mw if seg in LISANSSIZ_SEGMENTLER else 0.0) + sum(_mw(r._mapping) for r in rows if segment_bilgisi(r._mapping["params_json"])["segment"] in LISANSSIZ_SEGMENTLER)
    if toplam > TOPLAYICI_TOPLAM_MW:
        uyarilar.append(f"toplayıcı portföyünün toplam kurulu gücü {toplam:g} MW, 2000 MW sınırını aşıyor (TFY m.10(1)); aşımda çıkarma izleyen ikinci dönemden (M+2)")
    if lisanssiz > TOPLAYICI_LISANSSIZ_MW:
        uyarilar.append(f"toplayıcı portföyündeki lisanssız kurulu güç {lisanssiz:g} MW, 500 MW sınırını aşıyor (TFY m.10(1))")
    return uyarilar


def _gecmis_mi(t: date | None, bugun: date) -> bool:
    """03 §3.3 madde 2: içinde bulunulan ayın başına eşit ya da önceki tarih (izleyen fatura döneminden önce etkili)."""
    return t is not None and t <= _ay_basi(bugun)


def _kapanis_donemleri(s, portfoy_id: str, b: date, e: date | None, bugun: date) -> list[dict]:
    """[b, e) aralığına dokunan, kapanmış (bitişi içinde bulunulan ayın başını geçmeyen) ve kapanış kaydı olan dönemler."""
    rows = s.execute(text(
        "SELECT DISTINCT donem_kodu, donem_bas, donem_bit FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'kapanis' "
        "AND donem_bas < :e AND donem_bit > :b AND donem_bit <= :ab ORDER BY donem_kodu"), {"p": portfoy_id, "b": b, "e": e or SONSUZ, "ab": _ay_basi(bugun)})
    return [_satir(r) for r in rows]


def _gecmis_duzeltme_denetimi(s, portfoy_id: str, b: date, e: date | None, bugun: date, neden: str | None, dogrulama: str, belge_adi: str | None,
                              nesne: str = "üyelik") -> dict | None:
    """D-9 / 03 §3.3 madde 2: dokunulan aralık içinde bulunulan ayın başına eşit/önceki bir tarihe uzanıyorsa «geçmiş düzeltme». Kapanış kaydı olan dönemler
    etkilenir: `neden` + belge zorunlu; onaylanınca `gecmis_duzeltme_uygula` yeni revizyon yazar. Kapanış kaydı yoksa yeniden hesaplanacak dönem yoktur →
    tarihsel beyan serbest (neden verilmişse yine izde tutulur). Döner: {"neden", "donemler"} ya da None."""
    if not (_gecmis_mi(b, bugun) or _gecmis_mi(e, bugun)):
        return None
    donemler = [d["donem_kodu"] for d in _kapanis_donemleri(s, portfoy_id, b, e, bugun)]
    if not donemler and not (neden or "").strip():
        return None
    if not (neden or "").strip():
        raise PortfoyHatasi(f"geçmiş düzeltme: {nesne} kapanmış dönemlere dokunuyor ({', '.join(donemler)}); neden zorunlu (03 §3.3 madde 2)")
    if dogrulama == "beyan" or not belge_adi:
        raise PortfoyHatasi("geçmiş düzeltme için belge zorunlu: dogrulama belgeli/dogrulandi ve belge_adi (03 §3.3 madde 2)")
    return {"neden": neden.strip(), "donemler": donemler}


def _uyelik_satiri(s, uyelik_id) -> dict | None:
    r = s.execute(text("SELECT * FROM portfoy_uyelik WHERE id = CAST(:u AS uuid)"), {"u": str(uyelik_id)}).first()
    return _satir(r) if r is not None else None


def _uyelik_ekle_s(s, tenant_id, portfoy_id, plant_id, b: date, e: date | None, kaynak: str, dogrulama: str, belge_adi: str | None, belge_sha256: str | None,
                   notlar: str | None, aktor: dict | None, neden: str | None, g: date) -> tuple:
    """`uyelik_ekle`nin AÇIK OTURUMDA çalışan gövdesi (P6 6.5): toplu aktarım bütün satırları TEK işlemde yazabilsin diye ayrıldı; denetimler ve SQL aynıdır.
    Döner (uid, uyarilar, gecmis, uzlastirma_turu, katilimci_kodu). Denetim izi çağırana aittir (işlem tamamlandıktan sonra `_iz`)."""
    uyarilar: list[str] = []; gecmis = None
    p = s.execute(text("SELECT id, ad, tur, gecerli_bas, gecerli_bit FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
    if p is None:
        raise PortfoyHatasi("portföy bulunamadı")
    pb, pe = p._mapping["gecerli_bas"], p._mapping["gecerli_bit"]
    if b < pb or (pe is not None and (e is None or e > pe)):
        raise PortfoyHatasi("üyelik, portföyün geçerlilik aralığı dışına taşamaz")
    pl = s.execute(text("SELECT id, name, params_json, archived, capacity_kwp, ac_limit_kw FROM plants WHERE id = CAST(:pl AS uuid)"), {"pl": str(plant_id)}).first()
    if pl is None:
        raise PortfoyHatasi("santral bulunamadı")
    tur = p._mapping["tur"]; ut = tur if tur in UZLASTIRMA_TURLERI else None
    sb = segment_bilgisi(pl._mapping["params_json"]); kk = sb.get("piyasa_katilimcisi") or None
    if ut:
        _ay_basi_denetimi(b, e, kaynak)
        if kk:
            _katilimci_kilidi(s, tenant_id, kk)   # M-03: eşzamanlı yazmalar bu noktadan sonra sıralı
        else:
            uyarilar.append("piyasa katılımcısı kodu girilmedi; katılımcı tutarlılığı (M-03) denetlenemedi — Segment ayarından piyasa katılımcısını girin")
    if _cakisma_sorgusu(s, str(plant_id), b, e, portfoy_id=str(portfoy_id)):
        raise PortfoyHatasi("santralın bu portföyde çakışan bir üyeliği zaten var")
    if tur == "dsg":
        if sb["segment"] in DSG_DISI_SEGMENTLER:
            raise PortfoyHatasi("bu segmentteki santral dengesizlik sorumluluğu taşımadığından DSG üyesi olamaz")
        if sb["toplayici_portfoyu"]:
            raise PortfoyHatasi("toplayıcı portföyünde beyan edilen santral DSG üyesi olamaz; önce beyanı kaldırın")
        if _cakisma_sorgusu(s, str(plant_id), b, e, ("dsg",)):
            raise PortfoyHatasi("santral aynı tarihlerde başka bir DSG portföyünde; önce o üyeliği kapatın")
        if _cakisma_sorgusu(s, str(plant_id), b, e, ("toplayici",)):
            raise PortfoyHatasi("toplayıcı portföyündeki santral aynı tarihlerde DSG üyesi olamaz")
    if tur == "toplayici":
        if _cakisma_sorgusu(s, str(plant_id), b, e, ("dsg",)):
            raise PortfoyHatasi("DSG üyesi santral aynı tarihlerde toplayıcı portföyüne giremez")
        if _cakisma_sorgusu(s, str(plant_id), b, e, ("toplayici",)):   # D-1: tesis aynı tarihte tek toplayıcı portföyünde (DB dışlaması da reddeder)
            raise PortfoyHatasi("santral aynı tarihlerde başka bir toplayıcı portföyünde; önce o üyeliği kapatın")
        uyarilar += _toplayici_giris_denetimi(s, pl, sb, str(portfoy_id), b, e)
    if ut and kk:
        uyarilar += _katilimci_tutarlilik(s, kk, str(plant_id), str(portfoy_id), tur, b, e)
    if ut:
        gecmis = _gecmis_duzeltme_denetimi(s, str(portfoy_id), b, e, g, neden, dogrulama, belge_adi)
    uid = s.execute(text(
        "INSERT INTO portfoy_uyelik(tenant_id, portfoy_id, plant_id, gecerli_bas, gecerli_bit, kaynak, belge_adi, belge_sha256, dogrulama, notlar, olusturan, "
        "uzlastirma_turu, katilimci_kodu, olusturan_id) "
        "VALUES(CAST(:t AS uuid), CAST(:p AS uuid), CAST(:pl AS uuid), :b, :e, :k, :ba, :bs, :d, :n, CAST(:o AS uuid), :ut, :kk, CAST(:oi AS uuid)) RETURNING id"),
        {"t": str(tenant_id), "p": str(portfoy_id), "pl": str(plant_id), "b": b, "e": e, "k": kaynak, "ba": belge_adi, "bs": belge_sha256,
         "d": dogrulama, "n": notlar, "o": (aktor or {}).get("sub"), "ut": ut, "kk": kk, "oi": _aktor_id(aktor)}).scalar()
    return uid, uyarilar, gecmis, ut, kk


def uyelik_ekle(tenant_id, portfoy_id, plant_id, gecerli_bas, gecerli_bit=None, kaynak: str = "beyan", dogrulama: str = "beyan",
                belge_adi: str | None = None, belge_sha256: str | None = None, notlar: str | None = None, aktor: dict | None = None,
                neden: str | None = None, bugun=None, ayrinti: bool = False):
    """Üyelik açar (D-8: `bekliyor`). DSG/toplayıcı portföyünde: ay başı (D-2), katılımcı kilidi + tutarlılık (M-03), toplayıcı giriş koşulları (M-06),
    geçmiş düzeltme (D-9: `neden` + belge). `ayrinti=True` → {"id", "uyarilar", "gecmis_duzeltme", "onay_durumu"}; aksi hâlde id (geriye uyumlu)."""
    b, e = _aralik(gecerli_bas, gecerli_bit)
    kaynak = _secenek(kaynak, UYELIK_KAYNAKLARI, "üyelik kaynağı"); dogrulama = _secenek(dogrulama, DOGRULAMA_DURUMLARI, "doğrulama durumu")
    if dogrulama != "beyan" and not belge_adi:
        raise PortfoyHatasi("belgeli ya da doğrulanmış üyelik için belge adı zorunlu")
    g = _bugun(bugun)
    with _yazma_baglami(tenant_id, aktor) as s:
        uid, uyarilar, gecmis, ut, kk = _uyelik_ekle_s(s, tenant_id, portfoy_id, plant_id, b, e, kaynak, dogrulama, belge_adi, belge_sha256, notlar, aktor, neden, g)
    _iz("uyelik_ekle", tenant_id, aktor, "portfoy_uyelik", uid, {"portfoy_id": str(portfoy_id), "plant_id": str(plant_id), "gecerli_bas": b.isoformat(),
                                                                 "gecerli_bit": e.isoformat() if e else None, "kaynak": kaynak, "dogrulama": dogrulama,
                                                                 "uzlastirma_turu": ut, "katilimci_kodu": kk, "uyarilar": uyarilar, "gecmis_duzeltme": gecmis})
    if ayrinti:
        return {"id": str(uid), "uyarilar": uyarilar, "gecmis_duzeltme": gecmis, "onay_durumu": "bekliyor"}
    return str(uid)


def _katilimci_kapanis_kardesleri(s, em: dict, yeni_e: date) -> list[dict]:
    """§3.3 madde 5: aynı portföyde, aynı katılımcının, kapanış aralığına dokunan ve bitişi yeni bitişten farklı etkin DSG üyelikleri."""
    rows = s.execute(text(
        "SELECT u.*, pl.name AS santral FROM portfoy_uyelik u JOIN plants pl ON pl.id = u.plant_id WHERE u.portfoy_id = CAST(:p AS uuid) AND u.katilimci_kodu = :kod "
        "AND u.id <> CAST(:u AS uuid) AND u.uzlastirma_turu = 'dsg' AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi') "
        "AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :e AND u.gecerli_bit IS DISTINCT FROM :e ORDER BY pl.name"),
        {"p": em["portfoy_id"], "kod": em["katilimci_kodu"], "u": em["id"], "e": yeni_e})
    return [_satir(r) for r in rows]


def uyelik_guncelle(tenant_id, uyelik_id, aktor: dict | None = None, neden: str | None = None, bugun=None, birlikte: bool = False, **alanlar) -> dict:
    """gecerli_bit (kapatma/uzatma), dogrulama, belge_adi, belge_sha256, notlar; analitik portföyde ayrıca kaynak. Başlangıç ve santral değişmez (yeni üyelik açılır).
    DSG/toplayıcı kaydında (03 §3.3 madde 5): bitiş ay başı ve başlangıçtan sonra; kapanış en erken içinde bulunulan ayı izleyen ayın 1'i, daha erken bitiş
    geçmiş düzeltmedir (madde 2: `neden` + belge; kapanış kaydı olan dönemler yeni revizyonla yeniden hesaplanır — kayıt onaylıysa hemen, bekliyorsa onayda);
    DSG üyeliği katılımcı bazındadır: aynı katılımcının aynı portföydeki diğer DSG santralleri de aynı bitişle kapanmalı (`birlikte=True` hepsini tek işlemde
    kapatır; aksi 422). Uzatma: çakışma ve katılımcı tutarlılığı yeniden denetlenir. Reddedilen/geri çekilen kayıt değiştirilemez (409)."""
    izinli = ("gecerli_bit", "dogrulama", "belge_adi", "belge_sha256", "notlar", "kaynak")
    degisen = {k: v for k, v in alanlar.items() if k in izinli}
    if not degisen:
        raise PortfoyHatasi("değiştirilecek alan yok")
    if "dogrulama" in degisen:
        degisen["dogrulama"] = _secenek(degisen["dogrulama"], DOGRULAMA_DURUMLARI, "doğrulama durumu")
    if "kaynak" in degisen:
        degisen["kaynak"] = _secenek(degisen["kaynak"], UYELIK_KAYNAKLARI, "üyelik kaynağı")
    g = _bugun(bugun); uyarilar: list[str] = []; gecmis = None; kardesler: list[dict] = []
    with _yazma_baglami(tenant_id, aktor) as s:
        eski = _uyelik_satiri(s, uyelik_id)
        if eski is None:
            raise PortfoyHatasi("üyelik bulunamadı")
        em = dict(eski); bas = date.fromisoformat(em["gecerli_bas"]); eski_e = date.fromisoformat(em["gecerli_bit"]) if em["gecerli_bit"] else None
        ut = em["uzlastirma_turu"]; kk = em["katilimci_kodu"]
        if em["onay_durumu"] in ETKIN_OLMAYAN:
            raise DurumHatasi(f"«{em['onay_durumu']}» durumundaki üyelik değiştirilemez; yeni üyelik açın")
        if ut and "kaynak" in degisen:
            raise PortfoyHatasi("DSG/toplayıcı kaydında kaynak değiştirilemez; yalnız bitiş (kapatma), doğrulama, belge ve notlar değişir (03 §3.3)")
        dog = degisen.get("dogrulama", em["dogrulama"]); belge = degisen.get("belge_adi", em["belge_adi"])
        if dog != "beyan" and not belge:
            raise PortfoyHatasi("belgeli ya da doğrulanmış üyelik için belge adı zorunlu")
        if "gecerli_bit" in degisen:
            yeni_e = _tarih(degisen["gecerli_bit"], "gecerli_bit", zorunlu=False); degisen["gecerli_bit"] = yeni_e
            if yeni_e is not None and yeni_e < bas:
                raise PortfoyHatasi("bitiş tarihi başlangıçtan önce olamaz")
            kapatma = yeni_e is not None and (eski_e is None or yeni_e < eski_e)
            uzatma = yeni_e is None or (eski_e is not None and yeni_e > eski_e)
            if ut:
                if yeni_e is not None and em["kaynak"] != "devir":
                    if yeni_e.day != 1:
                        raise PortfoyHatasi(AY_BASI_MESAJI)
                    if yeni_e <= bas:
                        raise PortfoyHatasi("bitiş başlangıçtan sonra olmalı (hariç sınır); en erken başlangıcı izleyen ayın 1'i")
                if kk:
                    _katilimci_kilidi(s, tenant_id, kk)
                if kapatma:
                    if yeni_e < _sonraki_ay_basi(g):   # madde 5 → madde 2: izleyen fatura döneminden erken bitiş geçmiş düzeltmedir
                        gecmis = _gecmis_duzeltme_denetimi(s, em["portfoy_id"], yeni_e, eski_e, g, neden, dog, belge, nesne="üyelik kapatma")
                    if ut == "dsg" and kk:
                        kardesler = _katilimci_kapanis_kardesleri(s, em, yeni_e)
                        if kardesler and not birlikte:
                            raise PortfoyHatasi(f"DSG üyeliği katılımcı bazındadır ({kk}): {', '.join('«' + k['santral'] + '»' for k in kardesler)} de aynı bitişle "
                                                "kapanmalı; `birlikte=true` ya da katilimci_kapat ile hepsini birlikte kapatın (M-03, 03 §3.3 madde 5)")
                        for k in kardesler:
                            if date.fromisoformat(k["gecerli_bas"]) >= yeni_e:
                                raise PortfoyHatasi(f"«{k['santral']}» üyeliği {k['gecerli_bas']} tarihinde başlıyor; {yeni_e.isoformat()} bitişiyle kapatılamaz")
            if uzatma:   # çakışma yeniden denetlenir (karşı tür dâhil) + katılımcı tutarlılığı
                karsi = ("dsg", "toplayici") if ut else None
                if karsi and _cakisma_sorgusu(s, em["plant_id"], bas, yeni_e, karsi, haric=str(uyelik_id)):
                    raise PortfoyHatasi("uzatılan aralık santralın başka bir DSG/toplayıcı üyeliğiyle çakışıyor")
                if ut and kk:
                    uyarilar += _katilimci_tutarlilik(s, kk, em["plant_id"], em["portfoy_id"], ut, eski_e or bas, yeni_e, haric=str(uyelik_id))
        kume = ", ".join(f"{k} = :{k}" for k in degisen)
        s.execute(text(f"UPDATE portfoy_uyelik SET {kume}, updated_at = now() WHERE id = CAST(:u AS uuid)"), {**degisen, "u": str(uyelik_id)})
        for k in kardesler:
            s.execute(text("UPDATE portfoy_uyelik SET gecerli_bit = :e, updated_at = now() WHERE id = CAST(:u AS uuid)"), {"e": degisen["gecerli_bit"], "u": k["id"]})
        yeni = _uyelik_satiri(s, uyelik_id)
    ayr = {k: {"eski": eski.get(k), "yeni": (v.isoformat() if isinstance(v, date) else v)} for k, v in degisen.items()}
    if gecmis:
        ayr["gecmis_duzeltme"] = gecmis
    if kardesler:
        ayr["birlikte_kapanan"] = [{"uyelik_id": k["id"], "santral": k["santral"], "eski": k["gecerli_bit"]} for k in kardesler]
    _iz("uyelik_guncelle", tenant_id, aktor, "portfoy_uyelik", uyelik_id, ayr)
    for k in kardesler:
        _iz("uyelik_guncelle", tenant_id, aktor, "portfoy_uyelik", k["id"], {"gecerli_bit": {"eski": k["gecerli_bit"], "yeni": degisen["gecerli_bit"].isoformat()},
                                                                             "birlikte": str(uyelik_id), "katilimci_kodu": kk})
    yeni["uyarilar"] = uyarilar; yeni["birlikte_kapanan"] = [k["id"] for k in kardesler]; yeni["gecmis_duzeltme"] = gecmis
    if gecmis and gecmis["donemler"] and em["onay_durumu"] == "onaylandi":   # onaylı kaydın kapatması hemen etkili: revizyon şimdi; bekliyorsa onayda
        yeni["gecmis_duzeltme"] = {**gecmis, "revizyonlar": gecmis_duzeltme_uygula(tenant_id, em["portfoy_id"], gecmis["donemler"], gecmis["neden"], aktor)}
    return yeni


def uyelik_kapat(tenant_id, uyelik_id, gecerli_bit, aktor: dict | None = None, birlikte: bool = False, neden: str | None = None, bugun=None, **alanlar) -> dict:
    """Kapatma; geçmiş düzeltmede belge de aynı çağrıda verilebilir (`dogrulama`, `belge_adi`, `belge_sha256`, `notlar`)."""
    ek = {k: v for k, v in alanlar.items() if k in ("dogrulama", "belge_adi", "belge_sha256", "notlar") and v is not None}
    return uyelik_guncelle(tenant_id, uyelik_id, aktor=aktor, neden=neden, bugun=bugun, birlikte=birlikte, gecerli_bit=_tarih(gecerli_bit, "gecerli_bit"), **ek)


def katilimci_kapat(tenant_id, portfoy_id, katilimci_kodu: str, gecerli_bit, aktor: dict | None = None, neden: str | None = None, bugun=None) -> dict:
    """§3.3 madde 5: aynı katılımcının portföydeki bütün etkin DSG üyeliklerini aynı bitişle tek işlemde kapatır."""
    e = _tarih(gecerli_bit, "gecerli_bit")
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text(
            "SELECT id FROM portfoy_uyelik WHERE portfoy_id = CAST(:p AS uuid) AND katilimci_kodu = :kod AND uzlastirma_turu = 'dsg' "
            "AND onay_durumu NOT IN ('reddedildi','geri_cekildi') AND gecerli_bas < :e AND COALESCE(gecerli_bit, DATE '9999-12-31') > :e ORDER BY gecerli_bas LIMIT 1"),
            {"p": str(portfoy_id), "kod": katilimci_kodu, "e": e}).first()
    if r is None:
        raise PortfoyHatasi("katılımcının bu portföyde kapatılacak etkin DSG üyeliği bulunamadı")
    return uyelik_guncelle(tenant_id, str(r.id), aktor=aktor, neden=neden, bugun=bugun, birlikte=True, gecerli_bit=e)


def uyeler(tenant_id, portfoy_id, tarih: date | None = None) -> list[dict]:
    """O tarihte geçerli üyeler (santral adı, kapasite, segment bilgisi ile); reddedilen/geri çekilen kayıtlar etkin listede yok. tarih=None → bütün üyelik geçmişi."""
    with tenant_baglami(tenant_id) as s:
        q = ("SELECT u.*, p.name AS santral, p.capacity_kwp, p.ac_limit_kw, p.tz, p.lat, p.lon, p.params_json, p.archived FROM portfoy_uyelik u JOIN plants p ON p.id = u.plant_id "
             "WHERE u.portfoy_id = CAST(:p AS uuid)")
        prm: dict = {"p": str(portfoy_id)}
        if tarih is not None:
            q += " AND u.gecerli_bas <= :t AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :t AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi')"; prm["t"] = tarih
        out = []
        for r in s.execute(text(q + " ORDER BY p.name, u.gecerli_bas"), prm):
            d = _satir(r); pj = _pj(d.pop("params_json", None)); sb = segment_bilgisi(pj)
            d["segment"] = sb["segment"]; d["uevcb"] = sb["uevcb"]; d["params_json"] = pj
            out.append(_onay_alanlari(d))
        return out


def santralin_portfoyleri(tenant_id, plant_id, tarih: date | None = None) -> list[dict]:
    """Santralın üyelikleri (onay durumuyla); `tarih` verilirse o tarihte etkin olanlar (reddedilen/geri çekilen hariç)."""
    with tenant_baglami(tenant_id) as s:
        q = ("SELECT u.id AS uyelik_id, u.portfoy_id, p.ad, p.tur, u.gecerli_bas, u.gecerli_bit, u.kaynak, u.dogrulama, d.dsg_kodu, u.uzlastirma_turu, u.katilimci_kodu, "
             "u.onay_durumu, u.olusturan_id, u.karar_veren_id, u.karar_zamani "
             "FROM portfoy_uyelik u JOIN portfoy p ON p.id = u.portfoy_id LEFT JOIN dsg_grubu d ON d.portfoy_id = p.id WHERE u.plant_id = CAST(:pl AS uuid)")
        prm: dict = {"pl": str(plant_id)}
        if tarih is not None:
            q += " AND u.gecerli_bas <= :t AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :t AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi')"; prm["t"] = tarih
        return [_onay_alanlari(_satir(r)) for r in s.execute(text(q + " ORDER BY u.gecerli_bas"), prm)]


def _dsg_uyelik_anahtari(tenant_id, tarih: date | None = None) -> tuple:
    return (str(tenant_id), str(tarih or date.today()))


def dsg_uyelik_kodlari(tenant_id, tarih: date | None = None) -> dict[str, dict]:
    """{plant_id: {"dsg_kodu", "portfoy_id", "portfoy_ad", "dogrulama", "dogrulama_kayit", "dogrulama_etkin", "kaynak", "onay_durumu", …}} — o tarihte etkin
    DSG üyelikleri (reddedilen/geri çekilen hariç). Boş sözlük → beyana düşülür."""
    t = tarih or date.today()
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(
            "SELECT u.plant_id, u.portfoy_id, p.ad, d.dsg_kodu, u.dogrulama, u.kaynak, u.onay_durumu, u.olusturan_id, u.karar_veren_id, u.karar_zamani, u.katilimci_kodu "
            "FROM portfoy_uyelik u JOIN portfoy p ON p.id = u.portfoy_id JOIN dsg_grubu d ON d.portfoy_id = p.id "
            "WHERE p.tur = 'dsg' AND u.gecerli_bas <= :t AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :t AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi') "
            "AND p.gecerli_bas <= :t AND COALESCE(p.gecerli_bit, DATE '9999-12-31') > :t"), {"t": t})
        out: dict[str, dict] = {}
        for r in rows:
            d = _onay_alanlari(_satir(r))
            out[d["plant_id"]] = {"dsg_kodu": d["dsg_kodu"], "portfoy_id": d["portfoy_id"], "portfoy_ad": d["ad"], "dogrulama": d["dogrulama"], "dogrulama_kayit": d["dogrulama_kayit"],
                                  "dogrulama_etkin": d["dogrulama_etkin"], "kaynak": d["kaynak"], "onay_durumu": d["onay_durumu"], "olusturan_id": d["olusturan_id"],
                                  "karar_veren_id": d["karar_veren_id"], "karar_zamani": d["karar_zamani"], "katilimci_kodu": d["katilimci_kodu"]}
        return out


# Paket 8 (D10): kiracı geneli okuma (santral süzgeci yok) portföy finans isteğinde santral başına yineleniyordu → istek boyunca bir kez
# (ortak katman; anahtar kiracı + tarih; kapsam dışında davranış eski; sonuç kopya verilir).
from pvquant.services import istek_onbellegi as _io  # noqa: E402

dsg_uyelik_kodlari = _io.tekille("pv.dsg_uyelik_kodlari", _dsg_uyelik_anahtari, ortak=True)(dsg_uyelik_kodlari)


def uyelik_anlik(tenant_id, portfoy_id, tarih: date) -> list[dict]:
    """Hesap metasına yazılacak anlık görüntü: kim üye, hangi aralıkla, hangi doğrulama ve onay durumuyla (geçmiş sonuç yeniden üretilebilsin)."""
    return [{"plant_id": u["plant_id"], "santral": u["santral"], "gecerli_bas": u["gecerli_bas"], "gecerli_bit": u["gecerli_bit"],
             "kaynak": u["kaynak"], "dogrulama": u["dogrulama"], "dogrulama_etkin": u["dogrulama_etkin"], "onay_durumu": u["onay_durumu"],
             "olusturan_id": u["olusturan_id"], "karar_veren_id": u["karar_veren_id"], "karar_zamani": u["karar_zamani"]} for u in uyeler(tenant_id, portfoy_id, tarih)]


# ---------------------------------------------------------------- D-8 onay akışı (üyelik ve sözleşme)
_KARAR_EYLEMI = {"onaylandi": "onay", "reddedildi": "ret", "geri_cekildi": "geri_cekme"}


def _karar(tenant_id, tablo: str, nesne_tur: str, on_ek: str, kayit_id, karar: str, aktor: dict | None, not_: str | None) -> tuple[dict, dict]:
    """Servis denetimi (D-8): yalnız `bekliyor` karara bağlanır (aksi 409); onay/ret admin + aktör ≠ oluşturan (aksi 403); geri çekme yalnız oluşturan (403).
    Karar veren ve zamanı tetikleyici oturumdan yazar (gövdeden gelen değer yok sayılır); DB CHECK ihlali 422'ye çevrilir. Denetim izine iki aktörle düşer."""
    karar = _secenek(karar, KARARLAR, "karar")
    aid = _aktor_id(aktor)
    if aid == SISTEM_KULLANICISI:
        raise YetkiHatasi("karar için oturum kimliği gerekli; sistem kullanıcısı onay veremez (D-8)")
    with _yazma_baglami(tenant_id, aktor) as s:
        r = s.execute(text(f"SELECT * FROM {tablo} WHERE id = CAST(:i AS uuid)"), {"i": str(kayit_id)}).first()
        if r is None:
            raise PortfoyHatasi(("üyelik" if tablo == "portfoy_uyelik" else "sözleşme") + " bulunamadı")
        em = _satir(r)
        if em["onay_durumu"] != "bekliyor":
            raise DurumHatasi(f"kayıt zaten «{em['onay_durumu']}»; yalnız bekleyen kayıt karara bağlanır, son durum değişmez (D-8)")
        if karar in ("onaylandi", "reddedildi"):
            if (aktor or {}).get("role") != "admin":
                raise YetkiHatasi("onay ve ret için admin rolü gerekli (dört göz, D-8)")
            if aid == em["olusturan_id"]:
                raise YetkiHatasi("dört göz: kaydı açan kişi onaylayamaz ya da reddedemez; başka bir yönetici karar vermeli (D-8)")
        elif aid != em["olusturan_id"]:
            raise YetkiHatasi("bekleyen kaydı yalnız açan kişi geri çekebilir (D-8)")
        notlar = em["notlar"] if not not_ else "\n".join(x for x in (em["notlar"], f"[{karar}] {not_}") if x)
        s.execute(text(f"UPDATE {tablo} SET onay_durumu = :k, notlar = :n, updated_at = now() WHERE id = CAST(:i AS uuid)"), {"k": karar, "n": notlar, "i": str(kayit_id)})
        yeni = _onay_alanlari(_satir(s.execute(text(f"SELECT * FROM {tablo} WHERE id = CAST(:i AS uuid)"), {"i": str(kayit_id)}).first()))
    _iz(f"{on_ek}_{_KARAR_EYLEMI[karar]}", tenant_id, aktor, nesne_tur, kayit_id,
        {"karar": karar, "olusturan_id": em["olusturan_id"], "karar_veren_id": yeni["karar_veren_id"], "karar_zamani": yeni["karar_zamani"], "not": not_})
    return yeni, em


def _onay_sonrasi_revizyon(tenant_id, portfoy_id, b: date, e: date | None, bugun: date, neden: str, aktor, hesapla) -> list[dict] | None:
    """Onaylanan kayıt geçmiş düzeltmeyse (D-9): kapanış kaydı olan etkilenen dönemler yeni revizyonla yeniden hesaplanır."""
    if not portfoy_id or not (_gecmis_mi(b, bugun) or _gecmis_mi(e, bugun)):
        return None
    with tenant_baglami(tenant_id) as s:
        donemler = [d["donem_kodu"] for d in _kapanis_donemleri(s, str(portfoy_id), b, e, bugun)]
    if not donemler:
        return None
    return gecmis_duzeltme_uygula(tenant_id, portfoy_id, donemler, neden, aktor, hesapla=hesapla)


def uyelik_karar(tenant_id, uyelik_id, karar: str, aktor: dict | None, not_: str | None = None, bugun=None, hesapla=None) -> dict:
    """karar ∈ {onaylandi, reddedildi, geri_cekildi}. Onaylanan DSG/toplayıcı kaydı kapanmış aya dokunuyorsa etkilenen kapanışlar yeni revizyon alır (D-9)."""
    yeni, em = _karar(tenant_id, "portfoy_uyelik", "portfoy_uyelik", "uyelik", uyelik_id, karar, aktor, not_)
    yeni["gecmis_duzeltme"] = None
    if karar == "onaylandi" and em["uzlastirma_turu"]:
        b = date.fromisoformat(em["gecerli_bas"]); e = date.fromisoformat(em["gecerli_bit"]) if em["gecerli_bit"] else None
        neden = f"üyelik düzeltmesi onaylandı ({uyelik_id})" + (f": {not_}" if not_ else "")
        yeni["gecmis_duzeltme"] = _onay_sonrasi_revizyon(tenant_id, em["portfoy_id"], b, e, _bugun(bugun), neden, aktor, hesapla)
    return yeni


def sozlesme_karar(tenant_id, sozlesme_id, karar: str, aktor: dict | None, not_: str | None = None, bugun=None, hesapla=None) -> dict:
    yeni, em = _karar(tenant_id, "ticari_sozlesme", "ticari_sozlesme", "sozlesme", sozlesme_id, karar, aktor, not_)
    yeni["gecmis_duzeltme"] = None
    if karar == "onaylandi" and em.get("portfoy_id"):
        b = date.fromisoformat(em["gecerli_bas"]); e = date.fromisoformat(em["gecerli_bit"]) if em["gecerli_bit"] else None
        neden = f"sözleşme düzeltmesi onaylandı ({sozlesme_id})" + (f": {not_}" if not_ else "")
        yeni["gecmis_duzeltme"] = _onay_sonrasi_revizyon(tenant_id, em["portfoy_id"], b, e, _bugun(bugun), neden, aktor, hesapla)
    return yeni


# ---------------------------------------------------------------- ticari sözleşme
def _paylar_denetimi(s, portfoy_id: str | None, b: date, e: date | None, paylar: dict | None) -> None:
    """D-3: `parametreler.paylar` anahtarları portföy üyesi `plant_id`; Σ ≈ 1 (1e-6); başlangıç tarihindeki her üye payda olmalı. Ad anahtarı yalnız
    [b, e) aralığında üye olan bir santralın adına çözülürse geçiş olarak kabul edilir (okumada ad yedeği başka kolda); aksi 422 «paylar santral kimliğiyle»."""
    paylar = paylar or {}
    if not paylar:
        raise PortfoyHatasi("sabit pay yöntemi için parametreler.paylar {plant_id: oran} zorunlu")
    try:
        top = sum(float(v) for v in paylar.values())
    except (TypeError, ValueError) as ex:
        raise PortfoyHatasi("paylar sayısal oran olmalı") from ex
    if abs(top - 1.0) > 1e-6:
        raise PortfoyHatasi("sabit paylar toplamı 1 olmalı")
    if not portfoy_id:
        return
    rows = s.execute(text(
        "SELECT u.plant_id, pl.name, u.gecerli_bas, u.gecerli_bit FROM portfoy_uyelik u JOIN plants pl ON pl.id = u.plant_id WHERE u.portfoy_id = CAST(:p AS uuid) "
        "AND u.onay_durumu NOT IN ('reddedildi','geri_cekildi') AND u.gecerli_bas < :e AND COALESCE(u.gecerli_bit, DATE '9999-12-31') > :b"),
        {"p": str(portfoy_id), "b": b, "e": e or SONSUZ}).fetchall()
    kimlikler = {str(r.plant_id) for r in rows}; adlar = {r.name: str(r.plant_id) for r in rows}
    for k in paylar:
        ks = str(k)
        if _uuid_mu(ks):
            if ks not in kimlikler:
                raise PortfoyHatasi(f"paylar portföy üyesi olmayan santral içeriyor: {ks}")
        elif ks not in adlar:
            raise PortfoyHatasi(f"paylar santral kimliğiyle (plant_id) verilmeli; «{ks}» portföy üyesi bir santralın kimliği değil (D-3)")
    basta = {str(r.plant_id): r.name for r in rows if r.gecerli_bas <= b and (r.gecerli_bit is None or r.gecerli_bit > b)}
    eksik = [ad for pid, ad in sorted(basta.items(), key=lambda x: x[1]) if pid not in paylar and ad not in paylar]
    if eksik:
        raise PortfoyHatasi("paylar şu üyeleri kapsamıyor: " + ", ".join(eksik))


def sozlesme_ekle(tenant_id, tur: str, gecerli_bas, gecerli_bit=None, portfoy_id=None, plant_id=None, taraf_a_kurulus_id=None, taraf_b_kurulus_id=None,
                  satis_modeli: str | None = None, uzlastirma_modeli: str | None = None, dengesizlik_sorumlusu: str | None = None,
                  dagitim_yontemi: str | None = None, parametreler: dict | None = None, belge_adi: str | None = None, belge_sha256: str | None = None,
                  dogrulama: str = "beyan", notlar: str | None = None, aktor: dict | None = None, neden: str | None = None, bugun=None, ayrinti: bool = False):
    """Sözleşme açar (D-8: `bekliyor`). Portföye bağlı DSG/toplayıcı sözleşmesi kapanmış aya dokunuyorsa geçmiş düzeltme (D-9: `neden` + belge).
    `ayrinti=True` → {"id", "gecmis_duzeltme", "onay_durumu"}."""
    tur = _secenek(tur, SOZLESME_TURLERI, "sözleşme türü"); b, e = _aralik(gecerli_bas, gecerli_bit)
    dogrulama = _secenek(dogrulama, DOGRULAMA_DURUMLARI, "doğrulama durumu")
    ds = _secenek(dengesizlik_sorumlusu, DENGESIZLIK_SORUMLULARI, "dengesizlik sorumlusu", zorunlu=False)
    dy = _secenek(dagitim_yontemi, DAGITIM_YONTEMLERI, "dağıtım yöntemi", zorunlu=False)
    if not portfoy_id and not plant_id:
        raise PortfoyHatasi("sözleşme bir portföye ya da santrale bağlı olmalı")
    if dogrulama != "beyan" and not belge_adi:
        raise PortfoyHatasi("belgeli ya da doğrulanmış sözleşme için belge adı zorunlu")
    prm_ = parametreler or {}; g = _bugun(bugun); gecmis = None
    with _yazma_baglami(tenant_id, aktor) as s:
        p_tur = None
        if portfoy_id:
            p_tur = s.execute(text("SELECT tur FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).scalar()
            if p_tur is None:
                raise PortfoyHatasi("portföy bulunamadı")
        if plant_id and not s.execute(text("SELECT 1 FROM plants WHERE id = CAST(:pl AS uuid)"), {"pl": str(plant_id)}).first():
            raise PortfoyHatasi("santral bulunamadı")
        for k in (taraf_a_kurulus_id, taraf_b_kurulus_id):
            if k and not s.execute(text("SELECT 1 FROM kurulus WHERE id = CAST(:k AS uuid)"), {"k": str(k)}).first():
                raise PortfoyHatasi("taraf kuruluşu bulunamadı")
        if dy == "sabit_pay":
            _paylar_denetimi(s, str(portfoy_id) if portfoy_id else None, b, e, prm_.get("paylar"))
        if p_tur in UZLASTIRMA_TURLERI:
            gecmis = _gecmis_duzeltme_denetimi(s, str(portfoy_id), b, e, g, neden, dogrulama, belge_adi, nesne="sözleşme")
        sid = s.execute(text(
            "INSERT INTO ticari_sozlesme(tenant_id, portfoy_id, plant_id, taraf_a_kurulus_id, taraf_b_kurulus_id, tur, gecerli_bas, gecerli_bit, satis_modeli, "
            "uzlastirma_modeli, dengesizlik_sorumlusu, dagitim_yontemi, parametreler_json, belge_adi, belge_sha256, dogrulama, notlar, olusturan, olusturan_id) "
            "VALUES(CAST(:t AS uuid), CAST(:p AS uuid), CAST(:pl AS uuid), CAST(:a AS uuid), CAST(:bk AS uuid), :tur, :b, :e, :sm, :um, :ds, :dy, CAST(:pj AS jsonb), "
            ":ba, :bs, :d, :n, CAST(:o AS uuid), CAST(:oi AS uuid)) RETURNING id"),
            {"t": str(tenant_id), "p": str(portfoy_id) if portfoy_id else None, "pl": str(plant_id) if plant_id else None,
             "a": str(taraf_a_kurulus_id) if taraf_a_kurulus_id else None, "bk": str(taraf_b_kurulus_id) if taraf_b_kurulus_id else None, "tur": tur, "b": b, "e": e,
             "sm": satis_modeli, "um": uzlastirma_modeli, "ds": ds, "dy": dy, "pj": json.dumps(prm_, ensure_ascii=False), "ba": belge_adi, "bs": belge_sha256,
             "d": dogrulama, "n": notlar, "o": (aktor or {}).get("sub"), "oi": _aktor_id(aktor)}).scalar()
    _iz("sozlesme_ekle", tenant_id, aktor, "ticari_sozlesme", sid, {"tur": tur, "portfoy_id": str(portfoy_id) if portfoy_id else None,
                                                                   "plant_id": str(plant_id) if plant_id else None, "gecerli_bas": b.isoformat(),
                                                                   "gecerli_bit": e.isoformat() if e else None, "dagitim_yontemi": dy, "dogrulama": dogrulama,
                                                                   "paylar": (prm_.get("paylar") if dy == "sabit_pay" else None), "belge_sha256": belge_sha256,
                                                                   "gecmis_duzeltme": gecmis})
    if ayrinti:
        return {"id": str(sid), "gecmis_duzeltme": gecmis, "onay_durumu": "bekliyor"}
    return str(sid)


def sozlesme_guncelle(tenant_id, sozlesme_id, aktor: dict | None = None, neden: str | None = None, bugun=None, **alanlar) -> dict:
    izinli = {"gecerli_bit", "satis_modeli", "uzlastirma_modeli", "dengesizlik_sorumlusu", "dagitim_yontemi", "parametreler", "belge_adi", "belge_sha256", "dogrulama", "notlar"}
    degisen = {k: v for k, v in alanlar.items() if k in izinli}
    if not degisen:
        raise PortfoyHatasi("değiştirilecek alan yok")
    if "dogrulama" in degisen:
        degisen["dogrulama"] = _secenek(degisen["dogrulama"], DOGRULAMA_DURUMLARI, "doğrulama durumu")
    if "dengesizlik_sorumlusu" in degisen:
        degisen["dengesizlik_sorumlusu"] = _secenek(degisen["dengesizlik_sorumlusu"], DENGESIZLIK_SORUMLULARI, "dengesizlik sorumlusu", zorunlu=False)
    if "dagitim_yontemi" in degisen:
        degisen["dagitim_yontemi"] = _secenek(degisen["dagitim_yontemi"], DAGITIM_YONTEMLERI, "dağıtım yöntemi", zorunlu=False)
    g = _bugun(bugun); gecmis = None
    with _yazma_baglami(tenant_id, aktor) as s:
        eski = s.execute(text("SELECT * FROM ticari_sozlesme WHERE id = CAST(:i AS uuid)"), {"i": str(sozlesme_id)}).first()
        if eski is None:
            raise PortfoyHatasi("sözleşme bulunamadı")
        em = eski._mapping
        if em["onay_durumu"] in ETKIN_OLMAYAN:
            raise DurumHatasi(f"«{em['onay_durumu']}» durumundaki sözleşme değiştirilemez; yeni sözleşme açın")
        yeni_e = em["gecerli_bit"]
        if "gecerli_bit" in degisen:
            yeni_e = degisen["gecerli_bit"] = _tarih(degisen["gecerli_bit"], "gecerli_bit", zorunlu=False)
            if yeni_e is not None and yeni_e < em["gecerli_bas"]:
                raise PortfoyHatasi("bitiş tarihi başlangıçtan önce olamaz")
        dog = degisen.get("dogrulama", em["dogrulama"]); belge = degisen.get("belge_adi", em["belge_adi"])
        if dog != "beyan" and not belge:
            raise PortfoyHatasi("belgeli ya da doğrulanmış sözleşme için belge adı zorunlu")
        dy = degisen.get("dagitim_yontemi", em["dagitim_yontemi"])
        prm_ = degisen.get("parametreler", em["parametreler_json"]) or {}
        if dy == "sabit_pay" and ("dagitim_yontemi" in degisen or "parametreler" in degisen or "gecerli_bit" in degisen):
            _paylar_denetimi(s, str(em["portfoy_id"]) if em["portfoy_id"] else None, em["gecerli_bas"], yeni_e, prm_.get("paylar"))
        if em["portfoy_id"] and ("gecerli_bit" in degisen or "parametreler" in degisen or "dagitim_yontemi" in degisen):
            p_tur = s.execute(text("SELECT tur FROM portfoy WHERE id = :p"), {"p": em["portfoy_id"]}).scalar()
            if p_tur in UZLASTIRMA_TURLERI:   # dağılımı değiştiren alanlar kapanmış aya dokunuyorsa geçmiş düzeltme
                if "gecerli_bit" in degisen:   # bitiş değişimi: eski ve yeni bitiş arasındaki aylar etkilenir
                    e_eski = em["gecerli_bit"] or SONSUZ; e_yeni = yeni_e or SONSUZ
                    alt = max(min(e_eski, e_yeni), em["gecerli_bas"]); ust = None if max(e_eski, e_yeni) == SONSUZ else max(e_eski, e_yeni)
                else:   # pay/yöntem değişimi: bütün sözleşme aralığı
                    alt, ust = em["gecerli_bas"], yeni_e
                gecmis = _gecmis_duzeltme_denetimi(s, str(em["portfoy_id"]), alt, ust, g, neden, dog, belge, nesne="sözleşme değişikliği")
        kume = []; prm: dict = {"i": str(sozlesme_id)}
        for k, v in degisen.items():
            if k == "parametreler":
                kume.append("parametreler_json = CAST(:pj AS jsonb)"); prm["pj"] = json.dumps(v or {}, ensure_ascii=False)
            else:
                kume.append(f"{k} = :{k}"); prm[k] = v
        s.execute(text(f"UPDATE ticari_sozlesme SET {', '.join(kume)}, updated_at = now() WHERE id = CAST(:i AS uuid)"), prm)
        yeni = _onay_alanlari(_satir(s.execute(text("SELECT * FROM ticari_sozlesme WHERE id = CAST(:i AS uuid)"), {"i": str(sozlesme_id)}).first()))
    ayr = {k: {"eski": _satir(eski).get("parametreler_json" if k == "parametreler" else k), "yeni": (v.isoformat() if isinstance(v, date) else v)} for k, v in degisen.items()}
    if gecmis:
        ayr["gecmis_duzeltme"] = gecmis
    _iz("sozlesme_guncelle", tenant_id, aktor, "ticari_sozlesme", sozlesme_id, ayr)
    yeni["gecmis_duzeltme"] = gecmis
    if gecmis and gecmis["donemler"] and em["onay_durumu"] == "onaylandi":
        yeni["gecmis_duzeltme"] = {**gecmis, "revizyonlar": gecmis_duzeltme_uygula(tenant_id, str(em["portfoy_id"]), gecmis["donemler"], gecmis["neden"], aktor)}
    return yeni


def sozlesmeler(tenant_id, portfoy_id=None, plant_id=None, tarih: date | None = None) -> list[dict]:
    """Sözleşmeler (onay alanlarıyla). `tarih` verilirse o tarihte etkin olanlar: reddedilen/geri çekilen kayıtlar etkin listede yok."""
    with tenant_baglami(tenant_id) as s:
        q = ("SELECT z.*, ka.ad AS taraf_a_ad, kb.ad AS taraf_b_ad FROM ticari_sozlesme z LEFT JOIN kurulus ka ON ka.id = z.taraf_a_kurulus_id "
             "LEFT JOIN kurulus kb ON kb.id = z.taraf_b_kurulus_id WHERE 1=1")
        prm: dict = {}
        if portfoy_id:
            q += " AND z.portfoy_id = CAST(:p AS uuid)"; prm["p"] = str(portfoy_id)
        if plant_id:
            q += " AND z.plant_id = CAST(:pl AS uuid)"; prm["pl"] = str(plant_id)
        if tarih is not None:
            q += " AND z.gecerli_bas <= :t AND COALESCE(z.gecerli_bit, DATE '9999-12-31') > :t AND z.onay_durumu NOT IN ('reddedildi','geri_cekildi')"; prm["t"] = tarih
        out = []
        for r in s.execute(text(q + " ORDER BY z.gecerli_bas DESC"), prm):
            d = _onay_alanlari(_satir(r))
            d["dagilim_etiketi"] = "Sözleşmeye dayalı dağılım" if (d["dogrulama"] == "dogrulandi" and d.get("belge_adi")) else "Varsayımsal maliyet dağılımı"
            out.append(d)
        return out


def sozlesme_anlik(tenant_id, portfoy_id, tarih: date) -> list[dict]:
    return [{"id": z["id"], "tur": z["tur"], "gecerli_bas": z["gecerli_bas"], "gecerli_bit": z["gecerli_bit"], "dagitim_yontemi": z["dagitim_yontemi"],
             "dengesizlik_sorumlusu": z["dengesizlik_sorumlusu"], "dogrulama": z["dogrulama"], "dogrulama_etkin": z["dogrulama_etkin"], "belge_sha256": z["belge_sha256"],
             "onay_durumu": z["onay_durumu"], "olusturan_id": z["olusturan_id"], "karar_veren_id": z["karar_veren_id"], "karar_zamani": z["karar_zamani"]}
            for z in sozlesmeler(tenant_id, portfoy_id=portfoy_id, tarih=tarih)]


# ---------------------------------------------------------------- portföy sonucu (yalnız ekleme)
def sonuc_kaydet(tenant_id, portfoy_id, tur: str, donem: dict, sonuc: dict, meta: dict, neden: str | None = None) -> str:
    """donem = {"kod", "bas", "bit"}; meta üyelik/sözleşme anlık görüntüsünü içermeli (çağıran `uyelik_anlik` ile doldurur).
    Faz 3 tur 2 (D-9): `kapanis` kaydı aynı dönem için yeniden yazılırsa yeni REVİZYON açılır (revizyon_no + 1, onceki_id, neden zorunlu); eski kayıt okunur kalır."""
    tur = _secenek(tur, SONUC_TURLERI, "sonuç türü")
    if tur == "kapanis":   # K-1 (M4b, ON-03): ön hesap taşıyan sonuç KAPANIŞ (kesin) olarak yazılmaz — hangi yoldan gelirse gelsin (gece işi, geçmiş düzeltme, doğrudan çağrı)
        from pvquant.ext.turkiye import on_hesap as _oh
        engel = _oh.kesin_engeli(sonuc)
        if engel:
            raise PortfoyHatasi(f"kapanış kaydı yazılmaz — {engel}")
    with tenant_baglami(tenant_id) as s:
        rev, onceki = 1, None
        if tur == "kapanis":
            r = s.execute(text("SELECT id, revizyon_no FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'kapanis' AND donem_kodu = :k ORDER BY revizyon_no DESC, hesap_zamani DESC LIMIT 1"),
                          {"p": str(portfoy_id), "k": donem["kod"]}).first()
            if r is not None:
                if not neden:
                    raise PortfoyHatasi("kapanış kaydı zaten var; yeni revizyon için neden zorunlu")
                rev, onceki = int(r.revizyon_no) + 1, str(r.id)
        sid = s.execute(text(
            "INSERT INTO portfoy_sonuc(tenant_id, portfoy_id, tur, donem_kodu, donem_bas, donem_bit, sonuc_json, meta_json, revizyon_no, onceki_id, neden) "
            "VALUES(CAST(:t AS uuid), CAST(:p AS uuid), :tur, :kod, :b, :e, CAST(:s AS jsonb), CAST(:m AS jsonb), :rev, CAST(:o AS uuid), :n) RETURNING id"),
            {"t": str(tenant_id), "p": str(portfoy_id), "tur": tur, "kod": donem["kod"], "b": _tarih(donem["bas"], "donem_bas"), "e": _tarih(donem["bit"], "donem_bit"),
             "s": json.dumps(sonuc, ensure_ascii=False, default=str), "m": json.dumps(meta, ensure_ascii=False, default=str), "rev": rev, "o": onceki, "n": neden}).scalar()
    return str(sid)


def son_sonuc(tenant_id, portfoy_id, tur: str, donem_kodu: str, azami_yas_saat: float | None = 36.0) -> dict | None:
    with tenant_baglami(tenant_id) as s:
        q = ("SELECT id, hesap_zamani, donem_kodu, donem_bas, donem_bit, sonuc_json, meta_json, revizyon_no, onceki_id, neden FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid) "
             "AND tur = :tur AND donem_kodu = :kod")
        prm: dict = {"p": str(portfoy_id), "tur": tur, "kod": donem_kodu}
        if azami_yas_saat is not None:
            q += " AND hesap_zamani >= now() - (:yas * INTERVAL '1 hour')"; prm["yas"] = float(azami_yas_saat)
        r = s.execute(text(q + " ORDER BY revizyon_no DESC, hesap_zamani DESC LIMIT 1"), prm).first()
        return _satir(r) if r is not None else None


def sonuc_gecmisi(tenant_id, portfoy_id, tur: str | None = None, donem_kodu: str | None = None, n: int = 20) -> list[dict]:
    with tenant_baglami(tenant_id) as s:
        q = "SELECT id, hesap_zamani, tur, donem_kodu, donem_bas, donem_bit, meta_json FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid)"
        prm: dict = {"p": str(portfoy_id), "n": max(1, min(int(n), 200))}
        if tur:
            q += " AND tur = :tur"; prm["tur"] = tur
        if donem_kodu:
            q += " AND donem_kodu = :kod"; prm["kod"] = donem_kodu
        return [_satir(r) for r in s.execute(text(q + " ORDER BY hesap_zamani DESC LIMIT :n"), prm)]


# ---------------------------------------------------------------- D-9 geçmiş düzeltme: kapanış revizyonu
def gecmis_duzeltme_uygula(tenant_id, portfoy_id, donem_kodlari, neden: str, aktor: dict | None = None, hesapla=None) -> list[dict]:
    """Etkilenen kapanmış aylar için kapanış kaydını yerinde değiştirmez; `sonuc_kaydet(…, "kapanis", …, neden=…)` ile yeni REVİZYON yazar
    (revizyon_no + 1, onceki_id; eski revizyon `sonuc_gecmisi` ile okunur). `hesapla(tenant_id, portfoy_id, donem_kodu)` varsayılan
    `portfoy_finans_service.donem(…, kapanis_oku=False)` (geç import). Hesap hatası kaydı durdurmaz: sonuç {"durum": "hata"} ve `meta.hata` ile yazılır.
    Kapanış kaydı olmayan dönem için revizyon yazılmaz («kapanis_yok»)."""
    if not (neden or "").strip():
        raise PortfoyHatasi("geçmiş düzeltme için neden zorunlu")
    if hesapla is None:
        from pvquant.services import portfoy_finans_service as _pfs

        def hesapla(t, p, k):   # noqa: E306
            return _pfs.donem(t, p, k, kapanis_oku=False)
    out: list[dict] = []
    for kod in donem_kodlari:
        with tenant_baglami(tenant_id) as s:
            onceki = s.execute(text("SELECT id, revizyon_no, donem_bas, donem_bit FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'kapanis' "
                                    "AND donem_kodu = :k ORDER BY revizyon_no DESC, hesap_zamani DESC LIMIT 1"), {"p": str(portfoy_id), "k": kod}).first()
        if onceki is None:
            out.append({"donem_kodu": kod, "durum": "kapanis_yok"}); continue
        hata = None
        try:
            sonuc = hesapla(tenant_id, portfoy_id, kod)
            if not isinstance(sonuc, dict):
                raise TypeError("hesap sonucu sözlük olmalı")
        except Exception as ex:   # noqa: BLE001 — hesap hatası kaydı durdurmaz, raporlanır
            sonuc = {"durum": "hata", "donem_kodu": kod}; hata = f"{type(ex).__name__}: {ex}"
        from pvquant.ext.turkiye import on_hesap as _oh
        engel = _oh.kesin_engeli(sonuc)
        if engel:   # K-1 (M4b): ön hesaplı dönem için kapanış revizyonu yazılmaz; eski revizyon aynen kalır
            out.append({"donem_kodu": kod, "durum": "on_hesap", "not": engel, "onceki_id": str(onceki.id)}); continue
        son_gun = onceki.donem_bit - timedelta(days=1)
        meta = {"gecmis_duzeltme": True, "neden": neden.strip(), "aktor_id": _aktor_id(aktor), "onceki_id": str(onceki.id), "onceki_revizyon_no": int(onceki.revizyon_no),
                "uyelik_anlik": uyelik_anlik(tenant_id, portfoy_id, son_gun), "sozlesme_anlik": sozlesme_anlik(tenant_id, portfoy_id, son_gun), "hata": hata,
                "not": "üyelik/sözleşme düzeltmesiyle yeniden hesaplandı (D-9)"}
        sid = sonuc_kaydet(tenant_id, portfoy_id, "kapanis", {"kod": kod, "bas": onceki.donem_bas, "bit": onceki.donem_bit}, sonuc, meta, neden=neden.strip())
        out.append({"donem_kodu": kod, "durum": ("hata" if hata else "ok"), "sonuc_id": sid, "revizyon_no": int(onceki.revizyon_no) + 1, "onceki_id": str(onceki.id), "hata": hata})
    _iz("gecmis_duzeltme", tenant_id, aktor, "portfoy", portfoy_id, {"neden": neden.strip(), "donemler": out})
    return out
