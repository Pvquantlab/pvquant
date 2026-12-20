"""Yanıt önbelleği — ağır GET uçları için damga anahtarlı, süreç içi, kiracı + santral yalıtımlı (16.11.2026 gezinme hızı partisi).

Neden: Santralim/Doğruluk/Kalibrasyon açılışında aynı santral için her gezinmede 0,3–1,5 s süren pandas hesapları
(özet, sağlık, dengesizlik, geri test, hata dağılımı…) yeniden koşuyordu; veri ise yalnız gece işleri, SCADA yüklemesi
ya da ayar değişince değişir. Anahtarın bir parçası santralın DEĞİŞİM DAMGASI (damga_service: son SCADA/koşu/alarm/skill/
kalibrasyon/piyasa/iş/meteo + santral satırı özü) olduğundan veri değişir değişmez eski kayıt kendiliğinden geçersizleşir;
TTL yalnız emniyettir. Kiracı ve santral kimliği anahtardadır: başka kiracı aynı santral kimliğiyle gelse de kayıt
paylaşılmaz (ayrıca yetki/404 denetimi üretici içinde yine koşar — önbellek yalnız YETKİLİ ve BAŞARILI yanıtı saklar).

Açma: PVQ_YANIT_ONBELLEK=1 (docker-compose api). Kapalıyken `getir` üreticiyi doğrudan çağırır (testler, yerel geliştirme).
Damga okunamazsa (DB yok) yine önbelleksiz üretilir — doğruluk hızdan önce gelir.

İki katman (16.11 canlı ölçüm dersi): uvicorn 4 işçi = 4 süreç; yalnız süreç içi bellekle ikinci ziyaret başka işçiye düşüp ıska
veriyordu (günlükte her ağır uç tam iki kez «YAVAS»). Bu yüzden ikinci katman konteynerin tmp dizininde PAYLAŞILAN dosya
önbelleğidir (`PVQ_YANIT_ONBELLEK_DIZIN`, varsayılan /tmp/pvq-yanit): anahtarın sha256'sı dosya adı, içerik FastAPI'nin
`jsonable_encoder` çıktısı (HTTP yanıtıyla birebir aynı JSON), yazma geçici dosya + atomik yeniden adlandırma, TTL dosya
mtime'ından. Yeni bağımlılık ve şema yok; dizin yazılamazsa yalnız süreç içi katman çalışır.
"""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import os
import tempfile
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

_KILIT = threading.Lock()
_KAYIT: OrderedDict[tuple[str, str, str, str], tuple[float, Any]] = OrderedDict()
_DAMGA: dict[tuple, tuple[float, str, float]] = {}   # (tekdüze saat, etag, duvar saati) — duvar saati geçersizlik işaretiyle kıyaslanır
EN_COK = 512            # işçi başına kayıt tavanı (LRU)
DAMGA_SN = 5.0          # damga etag'i bu kadar süre yeniden hesaplanmaz (bir sayfanın ~20 isteği tek damga sorgusu paylaşır)
VARSAYILAN_TTL_SN = 900
DOSYA_EN_COK = 4000       # paylaşılan dizindeki dosya tavanı; aşınca en eskiler silinir (her 50 yazmada bir bakılır)
SAYAC = {"isabet": 0, "dosya_isabet": 0, "iska": 0, "atlandi": 0, "bayat": 0}
_YAZMA_SAYACI = [0]
# 18.11 canli teshis — BAYAT-ONCE (stale-while-revalidate): damga etag'i degisince ya da TTL dolunca istek ARTIK beklemez; ayni
# (kiraci, santral, uc) icin son bilinen yanit («SON» dosyasi, etag'siz anahtar) aninda doner, taze yanit arka planda tek ucusla uretilir
# ve iki dosyaya yazilir. Soguk bedel yalniz hic uretilmemis uca ve BAYAT_EN_COK_SN'den eski son bilinene kalir. Durustluk: istek bayragi
# (contextvar; middleware X-Bayat: 1 ve X-Bayat-Yas-sn basligiyla soyler; istemci «guncelleniyor» yazar ve yeniden ister). Isitici
# bayat_olur=False ile cagirir: tur senkron uretir, arka plan kuyrugunu doldurmaz. Olculdu (canli): :50 is kosusu sonrasi acik sekme
# 2,7-5,8 s bekliyordu; bu katmanla bekleme = dosya okuma.
BAYAT_EN_COK_SN = 6 * 3600
_BAYRAK: contextvars.ContextVar[dict | None] = contextvars.ContextVar("pvq_yanit_bayrak", default=None)
_UCUSTA: set[tuple[str, str, str, str]] = set()
_UCUS_KILIT = threading.Lock()
_HAVUZ: ThreadPoolExecutor | None = None


# Paket 5 (D06-02) — kuruluş bazlı GEÇERSİZLİK İŞARETİ. Ölçüm yazan/silen işlem bittiğinde `gecersiz_kil(kiracı)` çağrılır:
#   * o kuruluşun damga hatırlaması (5 s) işaretten eskiyse yok sayılır → damga hemen yeniden okunur (yeni etag),
#   * o kuruluşun «son bilinen» (bayat-önce) dosyası işaretten eskiyse servis edilmez → bir sonraki okuma TAZE üretilir.
# İşaret paylaşılan dizinde dosyadır (bütün işçiler görür) + süreç içi kopya (dizin yoksa). Etag'li kayıtlara dokunulmaz: verisi
# değişmeyen santralların kayıtları geçerli kalır; başka kuruluşun hiçbir şeyi etkilenmez (toplu temizlik yok).
_ISARET: dict[str, float] = {}


def _isaret_yolu(d: str, tenant_id) -> str:
    return os.path.join(d, "isaret-" + hashlib.sha256(str(tenant_id).encode()).hexdigest()[:32] + ".nesil")


def _isaret_zamani(tenant_id) -> float:
    t = _ISARET.get(str(tenant_id), 0.0)
    d = _dizin()
    if d is not None:
        with contextlib.suppress(OSError):
            t = max(t, os.stat(_isaret_yolu(d, tenant_id)).st_mtime)
    return t


def gecersiz_kil(tenant_id) -> None:
    """Bu kuruluşun önbelleğini «veri değişti» diye işaretler (yukarıdaki açıklama). Yalnız başarılı yazmadan SONRA çağrılır."""
    simdi = time.time()
    _ISARET[str(tenant_id)] = simdi
    d = _dizin()
    if d is not None:
        with contextlib.suppress(OSError):
            y = _isaret_yolu(d, tenant_id)
            with open(y, "a", encoding="utf-8"):
                pass
            os.utime(y, (simdi, simdi))


def _hatirlanan_etag(k: tuple, tenant_id) -> str | None:
    """5 s'lik damga hatırlaması — kuruluşun geçersizlik işaretinden ÖNCE hesaplandıysa kullanılmaz."""
    with _KILIT:
        v = _DAMGA.get(k)
    if v and time.monotonic() - v[0] < DAMGA_SN and v[2] > _isaret_zamani(tenant_id):
        return v[1]
    return None


def _dizin() -> str | None:
    d = os.environ.get("PVQ_YANIT_ONBELLEK_DIZIN", "/tmp/pvq-yanit")
    try:
        os.makedirs(d, exist_ok=True)
        return d if os.access(d, os.W_OK) else None
    except OSError:
        return None


def _dosya_yolu(d: str, k: tuple[str, str, str, str]) -> str:
    return os.path.join(d, hashlib.sha256("\x1f".join(k).encode()).hexdigest() + ".json")


def _son_yolu(d: str, k: tuple[str, str, str, str]) -> str:
    """Etag'siz «son bilinen» dosyasi: (kiraci, santral, uc) — her yazmada etag'li dosyanin yaninda guncellenir."""
    return os.path.join(d, hashlib.sha256("\x1f".join((k[0], k[1], k[2], "SON")).encode()).hexdigest() + ".json")


def istek_bayragi_kur() -> dict:
    """Middleware her istekte cagirir; isleyici is parcaciginda (kopya baglam) AYNI sozluk nesnesi gorulur ve bayat servis isaretlenir."""
    b = {"bayat": False, "yas_sn": 0.0}
    _BAYRAK.set(b)
    return b


def _son_dosyadan(k, en_cok_sn: int):
    d = _dizin()
    if d is None:
        return None
    y = _son_yolu(d, k)
    try:
        degisim = os.stat(y).st_mtime
        yas = time.time() - degisim
        if yas >= en_cok_sn or degisim <= _isaret_zamani(k[0]):   # Paket 5 (D06-02): ölçüm yazıldıktan önceki «son bilinen» servis edilmez
            return None
        with open(y, encoding="utf-8") as f:
            return json.load(f), yas
    except (OSError, ValueError):
        return None


def _dosyadan(k, ttl_sn: int):
    d = _dizin()
    if d is None:
        return None
    y = _dosya_yolu(d, k)
    try:
        if time.time() - os.stat(y).st_mtime >= ttl_sn:
            return None
        with open(y, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _dosyaya(k, deger, son_da: bool = True) -> None:
    d = _dizin()
    if d is None:
        return
    try:
        metin = json.dumps(deger, ensure_ascii=False)
        for yol in ((_dosya_yolu(d, k), _son_yolu(d, k)) if son_da else (_dosya_yolu(d, k),)):   # 18.11: etag'li dosya + «son bilinen» dosyasi (bayat-once)
            fd, gecici = tempfile.mkstemp(dir=d, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(metin)
            os.replace(gecici, yol)
        _YAZMA_SAYACI[0] += 1
        if _YAZMA_SAYACI[0] % 50 == 0:
            _budama(d)
    except (OSError, TypeError, ValueError):
        return


def _budama(d: str) -> None:
    try:
        dosyalar = [(os.stat(os.path.join(d, a)).st_mtime, a) for a in os.listdir(d) if a.endswith(".json")]
    except OSError:
        return
    if len(dosyalar) <= DOSYA_EN_COK:
        return
    dosyalar.sort()
    for _, a in dosyalar[: len(dosyalar) - DOSYA_EN_COK]:
        with contextlib.suppress(OSError):
            os.remove(os.path.join(d, a))


def etkin() -> bool:
    return os.environ.get("PVQ_YANIT_ONBELLEK", "0") == "1"


def _damga_etag(tenant_id, plant_id) -> str:
    k = (str(tenant_id), str(plant_id))
    hatirlanan = _hatirlanan_etag(k, tenant_id)
    if hatirlanan is not None:
        return hatirlanan
    from pvquant.services import damga_service
    simdi, duvar = time.monotonic(), time.time()   # zamanlar okumadan ÖNCE alınır: okuma sırasında gelen işaret hatırlamayı geçersiz kılar
    et = damga_service.etag_uret(damga_service.hesapla(tenant_id, plant_id))
    with _KILIT:
        _DAMGA[k] = (simdi, et, duvar)
    return et


def _portfoy_etag(tenant_id, portfoy_id) -> str:
    """18.11 DSG/portfoy hiz turu: portfoy damgasi (damga_service.portfoy_hesapla) — uyelerin olcum/kosu/yuklemeleri, uyelik/sozlesme/portfoy
    kayitlari, gece sonucu, piyasa ve is. Santral damgasiyla ayni 5 s hatirlama (ayni _DAMGA sozlugu, «pf» on ekli anahtar)."""
    k = ("pf", str(tenant_id), str(portfoy_id))
    hatirlanan = _hatirlanan_etag(k, tenant_id)
    if hatirlanan is not None:
        return hatirlanan
    from pvquant.services import damga_service
    simdi, duvar = time.monotonic(), time.time()   # zamanlar okumadan ÖNCE alınır: okuma sırasında gelen işaret hatırlamayı geçersiz kılar
    et = damga_service.etag_uret(damga_service.portfoy_hesapla(tenant_id, portfoy_id))
    with _KILIT:
        _DAMGA[k] = (simdi, et, duvar)
    return et


def _kiraci_etag(tenant_id) -> str:
    """18.11 gezinme (Parti B #3): kiraci damgasi (damga_service.kiraci_hesapla) — kiracinin tum santralleri + alarm + piyasa/is.
    Ayni 5 s hatirlama (_DAMGA, «k» on ekli anahtar)."""
    k = ("k", str(tenant_id))
    hatirlanan = _hatirlanan_etag(k, tenant_id)
    if hatirlanan is not None:
        return hatirlanan
    from pvquant.services import damga_service
    simdi, duvar = time.monotonic(), time.time()   # zamanlar okumadan ÖNCE alınır: okuma sırasında gelen işaret hatırlamayı geçersiz kılar
    et = damga_service.etag_uret(damga_service.kiraci_hesapla(tenant_id))
    with _KILIT:
        _DAMGA[k] = (simdi, et, duvar)
    return et


def getir(tenant_id, plant_id, anahtar: str, uret: Callable[[], Any], ttl_sn: int = VARSAYILAN_TTL_SN, bayat_olur: bool = True) -> Any:
    """Anahtar = (kiracı, santral, uç+parametre, damga etag). İsabet → saklanan yanıt; ıska → son bilinen varsa o (bayat, arka planda
    taze üretim; bayat_olur=False ise senkron üretim), yoksa `uret()` koşar ve saklanır. Üretici istisna atarsa hiçbir şey saklanmaz."""
    if not etkin():
        SAYAC["atlandi"] += 1
        return uret()
    try:
        et = _damga_etag(tenant_id, plant_id)
    except Exception:
        SAYAC["atlandi"] += 1
        return uret()
    return _anahtarla((str(tenant_id), str(plant_id), anahtar, et), uret, ttl_sn, bayat_olur)


def getir_portfoy(tenant_id, portfoy_id, anahtar: str, uret: Callable[[], Any], ttl_sn: int = VARSAYILAN_TTL_SN, bayat_olur: bool = True, sinif: str = "") -> Any:
    """18.11 DSG/portfoy hiz turu: portfoy uclari icin (kiraci, «pf:»+portfoy, uc+parametre, portfoy damgasi etag). Depolama `getir` ile
    ayni (surec LRU + paylasilan dosya katmani); yetki kapisi (_pf_kapi) cagiranda, onbellegin DISINDA kalir.
    Faz 3 tur 2 (03 §4.6 önbellek kuralı): `sinif` = görünürlük sınıfı (sözleşme/finans görür-görmez; dış API'de santral kapsamı özeti) anahtara girer —
    bir sınıfın yanıtı başka sınıfa hiçbir zaman servis edilmez; hassas alanlar `uret` içinde sınıfa göre çıkarılmış olmalıdır."""
    if not etkin():
        SAYAC["atlandi"] += 1
        return uret()
    try:
        et = _portfoy_etag(tenant_id, portfoy_id)
    except Exception:
        SAYAC["atlandi"] += 1
        return uret()
    return _anahtarla((str(tenant_id), "pf:" + str(portfoy_id), (anahtar + "|" + sinif) if sinif else anahtar, et), uret, ttl_sn, bayat_olur)


def getir_kiraci(tenant_id, anahtar: str, uret: Callable[[], Any], ttl_sn: int = VARSAYILAN_TTL_SN, bayat_olur: bool = True) -> Any:
    """18.11 gezinme (Parti B #3): kiracinin tum santrallerini kapsayan uclar (/v1/portfoy ailesi) icin (kiraci, «k:», uc+parametre,
    kiraci damgasi etag). Depolama `getir` ile ayni; yetki/modul kapisi cagiranda, onbellegin DISINDA."""
    if not etkin():
        SAYAC["atlandi"] += 1
        return uret()
    try:
        et = _kiraci_etag(tenant_id)
    except Exception:
        SAYAC["atlandi"] += 1
        return uret()
    return _anahtarla((str(tenant_id), "k:", anahtar, et), uret, ttl_sn, bayat_olur)


def _anahtarla(k: tuple[str, str, str, str], uret: Callable[[], Any], ttl_sn: int, bayat_olur: bool = True) -> Any:
    simdi = time.monotonic()
    with _KILIT:
        v = _KAYIT.get(k)
        if v and simdi - v[0] < ttl_sn:
            _KAYIT.move_to_end(k)
            SAYAC["isabet"] += 1
            return v[1]
    dosyadan = _dosyadan(k, ttl_sn)
    if dosyadan is not None:
        with _KILIT:
            _KAYIT[k] = (simdi, dosyadan)
            _KAYIT.move_to_end(k)
            SAYAC["dosya_isabet"] += 1
            while len(_KAYIT) > EN_COK:
                _KAYIT.popitem(last=False)
        return dosyadan
    if bayat_olur:
        son = _son_dosyadan(k, BAYAT_EN_COK_SN)
        if son is not None:   # 18.11 bayat-once: son bilinen yanit aninda, taze uretim arka planda (tek ucus, 2 is parcacigi)
            deger, yas = son
            b = _BAYRAK.get()
            if b is not None:
                b["bayat"] = True
                b["yas_sn"] = max(b.get("yas_sn", 0.0), yas)
            SAYAC["bayat"] += 1
            _arka_planda_uret(k, uret, ttl_sn)
            return deger
    return _uret_ve_sakla(k, uret)


def _uret_ve_sakla(k: tuple[str, str, str, str], uret: Callable[[], Any]) -> Any:
    from fastapi.encoders import jsonable_encoder
    basladi = time.time()
    deger = jsonable_encoder(uret())   # HTTP yanıtıyla birebir aynı JSON biçimi: bellek, dosya ve ağ aynı şeyi söyler
    simdi = time.monotonic()
    with _KILIT:
        _KAYIT[k] = (simdi, deger)
        _KAYIT.move_to_end(k)
        SAYAC["iska"] += 1
        while len(_KAYIT) > EN_COK:
            _KAYIT.popitem(last=False)
    # Paket 5 (D06-02): üretim sürerken bu kuruluşta ölçüm yazıldıysa sonuç eski veriyle hesaplanmış olabilir — etag'li kayda yazılır
    # (anahtarı eski damgadır, yeni okumalar ona düşmez) ama «son bilinen» dosyasına YAZILMAZ; yoksa bayat-önce onu yeni diye sunardı.
    _dosyaya(k, deger, son_da=not (k[0] != "*" and _isaret_zamani(k[0]) >= basladi))
    return deger


def _arka_planda_uret(k: tuple[str, str, str, str], uret: Callable[[], Any], ttl_sn: int) -> None:
    """Ayni anahtar icin tek ucus; kucuk havuz (2) — damga degisiminde bir sayfanin ~20 ucu siraya girer, CPU firtinasi olmaz."""
    global _HAVUZ
    with _UCUS_KILIT:
        if k in _UCUSTA:
            return
        _UCUSTA.add(k)
        if _HAVUZ is None:
            _HAVUZ = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pvq-bayat")
        havuz = _HAVUZ

    def _is() -> None:
        try:
            _uret_ve_sakla(k, uret)
        except Exception:
            pass   # uretici hatasi (404/DB): bir sonraki istek yeniden dener; son bilinen durur
        finally:
            with _UCUS_KILIT:
                _UCUSTA.discard(k)

    try:
        havuz.submit(_is)
    except RuntimeError:   # kapanista havuz kapali
        with _UCUS_KILIT:
            _UCUSTA.discard(k)


def ucustakileri_bekle(sn: float = 5.0) -> None:
    """Test ve kapanis icin: arka plan uretimleri bitene dek (en cok sn) bekler."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < sn:
        with _UCUS_KILIT:
            if not _UCUSTA:
                return
        time.sleep(0.02)


def getir_genel(anahtar: str, uret: Callable[[], Any], ttl_sn: int = 600, taze: bool = False) -> Any:
    """Kiracıdan ve santraldan BAĞIMSIZ sistem bilgisi için (16.11 yönetim grubu: /hakkinda meteo arşivinde DISTINCT tarama,
    /kurallar sürüm tablosu). Anahtar damga taşımaz; yalnız TTL ile tazelenir. Kiracı verisi taşıyan yanıtlar için ASLA
    kullanılmaz — çağıran, üreticinin claims/tenant okumadığını garanti eder.
    taze=True (18.11 gezinme Parti 1, isitici): bellek/dosya bakilmaz, uretilip saklanir — TTL dolmadan yenileme (ziyaretci soguk bedel odemesin)."""
    if not etkin():
        SAYAC["atlandi"] += 1
        return uret()
    k = ("*", "*", anahtar, "genel")
    simdi = time.monotonic()
    if not taze:
        with _KILIT:
            v = _KAYIT.get(k)
            if v and simdi - v[0] < ttl_sn:
                _KAYIT.move_to_end(k)
                SAYAC["isabet"] += 1
                return v[1]
    dosyadan = None if taze else _dosyadan(k, ttl_sn)
    if dosyadan is not None:
        with _KILIT:
            _KAYIT[k] = (simdi, dosyadan)
            SAYAC["dosya_isabet"] += 1
        return dosyadan
    from fastapi.encoders import jsonable_encoder
    deger = jsonable_encoder(uret())
    with _KILIT:
        _KAYIT[k] = (simdi, deger)
        SAYAC["iska"] += 1
    _dosyaya(k, deger)
    return deger


def temizle(dosyalar: bool = True) -> None:
    ucustakileri_bekle()
    with _KILIT:
        _KAYIT.clear()
        _DAMGA.clear()
        _ISARET.clear()
    with _UCUS_KILIT:
        _UCUSTA.clear()
    for k in SAYAC:
        SAYAC[k] = 0
    d = _dizin() if dosyalar else None
    if d:
        for a in os.listdir(d):
            if a.endswith(".json") or (a.startswith("isaret-") and a.endswith(".nesil")):
                with contextlib.suppress(OSError):
                    os.remove(os.path.join(d, a))
