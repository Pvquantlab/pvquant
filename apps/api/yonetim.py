"""24.10 Faz 1 — PLATFORM YÖNETİMİ yönlendiricisi: /v1/yonetim/* (PVQuant personeli).

Kapsam ayrımı: her uç `platform_yetkisi()` ister (kapsam: platform jetonu); müşteri jetonu 403. Sahip-only uçlar
`platform_yetkisi("sahip")`. Her yazan uç denetim izine düşer (sır yazılmaz). Kiracı verisine erişim
platform_service üzerinden `platform_baglami(aktör)` ile — RLS dışı ama adlı ve izli.
Mevcut müşteri uçları ve sözleşmeleri DEĞİŞMEZ; bu dosya yalnız EKLER."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from apps.api.deps import platform_yetkisi
from apps.api.hiz import hesap_basarili, hesap_siniri, limiter, paylasimli_sinir
import uuid as _uuid_mod
from pvquant.services import platform_service as ps, denetim_service as dz, basvuru_service, sistem_service as ss, kullanim_service as ks

HESAP_SINIR_AD = "ygiris-hesap"   # R2 (21.11): hesap penceresi adı; CLI --kilit-ac aynı anahtarı kullanır (platform_service.HESAP_SINIR_AD ile eş)

yonetim = APIRouter(prefix="/v1/yonetim", tags=["Platform yönetimi"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _hata(e: Exception) -> HTTPException:
    return HTTPException(422, str(e))


def _uuid(v: str | None, ad: str = "kimlik") -> str | None:
    """26.10 denetim-3: biçimsiz UUID DB'de CAST hatasına (500) dönüyordu → 422. Boş/None olduğu gibi geçer."""
    if v is None or v == "":
        return None
    try:
        return str(_uuid_mod.UUID(str(v)))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(422, f"{ad} geçersiz")


# ---------------- kimlik ----------------
class YGiris(BaseModel):
    email: str
    sifre: str
    kod: str | None = None


@yonetim.post("/giris")
@limiter.limit("5/minute")
def giris(request: Request, g: YGiris):
    paylasimli_sinir(request, "ygiris", 5, 60)   # 26.10 denetim-3: işçiler arası 5/dk/IP
    hesap_siniri(HESAP_SINIR_AD, g.email, 10, 900)   # A3/R2: hesap başına 10 BAŞARISIZ/15 dk; deneme atomik rezerve edilir (QA itiraz 1)
    r = ps.giris(g.email, g.sifre, g.kod)
    if r is not None:
        hesap_basarili(HESAP_SINIR_AD, g.email, 900)   # R2: jeton ya da «kod bekleniyor» → rezerv geri alınır; yalnız başarısızlık kalır
    if r is None:
        # Sıra 06 (01.01.2027): adres bir personel hesabına ait değilse ize DÜZ yazılmaz — anahtarlı özeti yazılır (kayitsiz:…)
        try:
            kayitli = ps.eposta_kayitli(g.email)
        except Exception:   # iz, kapı değildir: sorgu arızası girişi düşürmez; adres özetlenir
            kayitli = False
        dz.kaydet("platform", "giris_basarisiz", aktor_eposta=dz.iz_epostasi(g.email, kayitli), ip=_ip(request),
                  ayrinti={"ikinci_adim_denendi": bool(g.kod)})   # kod/parola ASLA yazılmaz
        raise HTTPException(401, "hatali")
    if r.get("token"):
        ayrinti = {"ikinci_adim": r.get("ikinci_adim")}
        if r.get("ikinci_adim") == "kurtarma":
            ayrinti["kurtarma_kalan"] = r.get("kurtarma_kalan")
        dz.kaydet("platform", "giris", aktor_eposta=r["email"], ip=_ip(request), ayrinti=ayrinti)
    return r


@yonetim.post("/oturum/yenile")
def oturum_yenile(c=Depends(platform_yetkisi())):
    ek = {"yontem": c["yontem"]} if c.get("yontem") else {}   # A3: kurtarma oturumu iddiası yenilemede taşınır (eski imza korunur)
    y = ps.oturum_yenile(c["sub"], ilk=c.get("ilk"), **ek)   # 25.10 O8: ilk giriş zamanı yenilemede taşınır (mutlak üst sınır)
    if y is None:
        raise HTTPException(401, "hesap etkin değil")
    return y


@yonetim.get("/ben")
def ben(c=Depends(platform_yetkisi())):
    b = ps.ben(c["sub"])
    if b is None:
        raise HTTPException(404, "kullanıcı yok")
    return b


class Parola(BaseModel):
    eski: str
    yeni: str


@yonetim.post("/parola")
def parola(p: Parola, c=Depends(platform_yetkisi())):
    try:
        ps.parola_degistir(c["sub"], p.eski, p.yeni)
    except ValueError as e:
        raise _hata(e)
    dz.kaydet("platform", "parola_degistir", aktor_id=c["sub"], aktor_eposta=c.get("email"), nesne_tur="operator", nesne_id=c["sub"])   # v2.602 (F4-H); parola yazılmaz
    return {"tamam": True}


class Kod(BaseModel):
    kod: str


@yonetim.post("/iki-adim/baslat")
def iki_adim_baslat(response: Response, c=Depends(platform_yetkisi())):
    try:
        response.headers["Cache-Control"] = "no-store"   # kurulum sırrı döner (QA A3 İ-4)
        return ps.iki_adim_baslat(c["sub"])
    except ValueError as e:
        raise _hata(e)


@yonetim.post("/iki-adim/dogrula")
def iki_adim_dogrula(k: Kod, request: Request, response: Response, c=Depends(platform_yetkisi())):
    """A3: etkinleştirme 10 kurtarma kodu döner (yalnız bu yanıtta; günlüğe/ize yazılmaz)."""
    try:
        y = ps.iki_adim_dogrula(c["sub"], k.kod)
    except ValueError as e:
        raise _hata(e)
    kodlar = (y or {}).get("kurtarma_kodlari") or []
    dz.kaydet("platform", "iki_adim_ac", aktor_id=c["sub"], aktor_eposta=c["email"], ip=_ip(request), ayrinti={"kurtarma_kodu": len(kodlar)})
    response.headers["Cache-Control"] = "no-store"   # QA A3 İ-4: kod döndüren yanıt önbelleğe alınmaz
    return {"tamam": True, "kurtarma_kodlari": kodlar}


@yonetim.post("/iki-adim/kurtarma-yenile")
def iki_adim_kurtarma_yenile(k: Kod, request: Request, response: Response, c=Depends(platform_yetkisi())):
    """A3: kurtarma kodu rotasyonu — geçerli TOTP kodu şart; kurtarma oturumunda 403 (kod ele geçirilmişse yeni kod üretemesin)."""
    if c.get("yontem") == "kurtarma":
        raise HTTPException(403, "kurtarma koduyla açılan oturumda kod yenilenemez; TOTP ile giriş yapın")
    try:
        kodlar = ps.kurtarma_yenile(c["sub"], k.kod)
    except ValueError as e:
        raise _hata(e)
    dz.kaydet("platform", "iki_adim_kurtarma_yenile", aktor_id=c["sub"], aktor_eposta=c["email"], ip=_ip(request), ayrinti={"kurtarma_kodu": len(kodlar)})
    response.headers["Cache-Control"] = "no-store"
    return {"kurtarma_kodlari": kodlar}


class YenidenKur(BaseModel):
    sifre: str | None = None   # kurtarma oturumu DIŞINDA: aktörün parolası + TOTP kodu (yeniden doğrulama)
    kod: str | None = None


@yonetim.post("/iki-adim/yeniden-kur")
def iki_adim_yeniden_kur(p: YenidenKur, request: Request, response: Response, c=Depends(platform_yetkisi())):
    """A3 kilitlenme çıkışı: kurtarma koduyla girmiş sahip doğrulayıcıyı yeniden kurar (eski sır + kodlar silinir, oturumlar düşer, yeni kurulum
    başlar). TOTP oturumunda ise parola + güncel TOTP ile yeniden doğrulama şart."""
    if c.get("yontem") != "kurtarma":
        _yeniden_dogrula(c, p.sifre, p.kod)
    try:
        y = ps.iki_adim_yeniden_kur(c["sub"])
    except ValueError as e:
        raise _hata(e)
    dz.kaydet("platform", "iki_adim_yeniden_kur", aktor_id=c["sub"], aktor_eposta=c["email"], ip=_ip(request), ayrinti={"oturum": c.get("yontem") or "totp"})
    response.headers["Cache-Control"] = "no-store"   # yeni sır döner
    return y


# ---------------- operatörler (sahip) ----------------
class OperatorIstek(BaseModel):
    email: str
    rol: str = "operator"
    sifre: str | None = None   # 26.10 denetim-3: rol=sahip için aktörün parolası + kodu (yeniden doğrulama)
    kod: str | None = None


class OperatorGuncelle(BaseModel):
    rol: str | None = None
    aktif: bool | None = None
    iki_adim_sifirla: bool = False
    sifre: str | None = None   # 26.10 denetim-3: rol=sahip ya da iki_adim_sifirla için yeniden doğrulama
    kod: str | None = None


YENIDEN_DOGRULAMA_MESAJI = "yeniden doğrulama gerekli: parolanız ve iki adımlı doğrulama kodunuz"


def _yeniden_dogrula(c: dict, sifre: str | None, kod: str | None) -> None:
    """Hassas sahip işlemleri çalınmış jetonla yapılamasın (bağımsız kontrol 1.1: ikinci sahip açıp kurbanın 2FA'sını sıfırlama).
    A3: kurtarma koduyla açılan oturumda hassas işlem YOK (kod ele geçirilmişse ikinci sahip yaratılamasın); yalnız TOTP kabul edilir."""
    if c.get("yontem") == "kurtarma":
        raise HTTPException(403, "kurtarma koduyla açılan oturumda bu işlem yapılamaz; doğrulayıcıyı yeniden kurup TOTP ile giriş yapın")
    if not ps.yeniden_dogrula(c["sub"], sifre, kod):
        raise HTTPException(403, YENIDEN_DOGRULAMA_MESAJI)


@yonetim.get("/operatorler")
def operatorler(c=Depends(platform_yetkisi("sahip"))):
    return {"operatorler": ps.operator_listesi(), "roller": list(ps.ROLLER)}


@yonetim.post("/operatorler", status_code=201)
def operator_ekle(p: OperatorIstek, request: Request, c=Depends(platform_yetkisi("sahip"))):
    """Geçici parola YALNIZ bu yanıtta. rol=sahip: aktörün parolası + kodu şart."""
    if p.rol == "sahip":
        _yeniden_dogrula(c, p.sifre, p.kod)
    try:
        y = ps.operator_ekle(p.email, p.rol)
    except ValueError as e:
        raise _hata(e)
    dz.kaydet("platform", "operator_ekle", aktor_id=c["sub"], aktor_eposta=c["email"], nesne_tur="platform_user", nesne_id=y["id"],
              ayrinti={"email": y["email"], "rol": y["rol"]}, ip=_ip(request))
    return y


@yonetim.put("/operatorler/{pid}")
def operator_guncelle(pid: str, p: OperatorGuncelle, request: Request, c=Depends(platform_yetkisi("sahip"))):
    pid = _uuid(pid, "operatör kimliği")
    if p.iki_adim_sifirla and pid == c["sub"]:
        # 26.10 denetim-3: kendi 2FA'sını sıfırlamak yeniden kimlik doğrulaması olmadan yasak — ele geçirilmiş oturum TOTP'yi
        # kendi cihazına taşıyamasın; başka bir sahip sıfırlar (platform_service belge notuyla tutarlı)
        raise HTTPException(403, "kendi iki adımlı doğrulamanızı sıfırlayamazsınız; başka bir sahip sıfırlar")
    if p.iki_adim_sifirla or p.rol == "sahip":
        _yeniden_dogrula(c, p.sifre, p.kod)
    try:
        if not ps.operator_guncelle(pid, rol=p.rol, aktif=p.aktif, iki_adim_sifirla=p.iki_adim_sifirla):
            raise HTTPException(404, "operatör yok")
    except ValueError as e:
        raise _hata(e)
    dz.kaydet("platform", "operator_guncelle", aktor_id=c["sub"], aktor_eposta=c["email"], nesne_tur="platform_user", nesne_id=pid,
              ayrinti=p.model_dump(exclude={"sifre", "kod"}), ip=_ip(request))   # parola/kod denetim izine ASLA
    return {"tamam": True}


# ---------------- kiracılar ----------------
class KiraciIstek(BaseModel):
    firma: str
    yonetici_eposta: str
    plan: str = "pilot"


class KiraciGuncelle(BaseModel):
    ad: str | None = None
    plan: str | None = None
    durum: str | None = None     # active | suspended
    notlar: str | None = None


@yonetim.get("/kiracilar")
def kiracilar(c=Depends(platform_yetkisi())):
    return {"kiracilar": ps.kiraci_listesi(c["sub"])}


@yonetim.post("/kiracilar", status_code=201)
def kiraci_olustur(p: KiraciIstek, request: Request, c=Depends(platform_yetkisi())):
    """Kiracı + ilk yönetici; parola rastgele, kimseye gösterilmez; 72 saatlik davet bağlantısı e-postalanır
    (posta yoksa bağlantı bir kez yanıtta — denetim izine yazılmaz)."""
    try:
        y = ps.kiraci_olustur(c["sub"], p.firma, p.yonetici_eposta, p.plan, rol=c.get("rol"))
    except ValueError as e:
        raise _hata(e)
    dz.kaydet("platform", "kiraci_olustur", aktor_id=c["sub"], aktor_eposta=c["email"], tenant_id=y["tenant_id"],
              nesne_tur="tenant", nesne_id=y["tenant_id"],
              ayrinti={"firma": p.firma, "yonetici_eposta": p.yonetici_eposta.lower(), "plan": p.plan, "davet_gonderildi": y["davet_gonderildi"],
                       "baglanti_gosterildi": "davet_baglantisi" in y},   # 26.10 denetim-3: bağlantı elden verildiyse iz
              ip=_ip(request))
    return y


@yonetim.get("/kiracilar/{tid}")
def kiraci(tid: str, request: Request, c=Depends(platform_yetkisi())):
    tid = _uuid(tid, "kiracı kimliği")
    d = ps.kiraci_detay(c["sub"], tid)
    if d is None:
        raise HTTPException(404, "müşteri yok")
    dz.goruntule_kaydet(c["sub"], c["email"], tid, ip=_ip(request))   # 25.10 O6: okuma izi, günde tek
    return d


@yonetim.get("/kiracilar/{tid}/abonelik")
def kiraci_abonelik(tid: str, request: Request, c=Depends(platform_yetkisi())):
    """v2.609 (Faz 6 F6-A): kiracının abonelik hakları (platform görünümü: sözleşme notu, kota ezme, modül istisnaları) + yalnız-ekleme geçmiş.
    Salt okunur; okuma izi kiracı detayı gibi günde tek. Yazma eylemleri F6-C."""
    from pvquant.db import tenant_baglami
    from pvquant.services import abonelik_service, yetki_service
    tid = _uuid(tid, "kiracı kimliği")
    try:
        h = yetki_service.haklar(tid, taze=True)
    except LookupError:
        raise HTTPException(404, "müşteri yok") from None
    with tenant_baglami(tid) as s:
        gecmis = abonelik_service.gecmis(s, tid)
    dz.goruntule_kaydet(c["sub"], c["email"], tid, ip=_ip(request))
    return {**h, "gecmis": gecmis}


class AbonelikGuncelle(BaseModel):
    """v2.609 (F6-C): verilmeyen alan dokunulmaz (model_fields_set), None = temizle; gerekçe zorunlu."""
    plan: str | None = None
    bitis: str | None = None
    pilot_bitis: str | None = None
    modul_ek: list[str] | None = None
    modul_cikar: list[str] | None = None
    kota_ezme: dict[str, float | None] | None = None
    sozlesme_notu: str | None = None
    teklif_ref: str | None = None
    durum: str | None = None                 # aktif | askida | feshedildi (yalnız sahip)
    gerekce: str


@yonetim.put("/kiracilar/{tid}/abonelik")
def kiraci_abonelik_guncelle(tid: str, p: AbonelikGuncelle, request: Request, c=Depends(platform_yetkisi())):
    """v2.609 (F6-C): abonelik yaşam döngüsü eylemi — plan / tarihler / modül istisnası / kota ezme / sözleşme notu / durum; her biri geçmişe ve
    denetim izine. Fesih yalnız sahip. Uyarı kipinde müşteri davranışı değişmez (askı hariç — o Faz 1'den beri jeton düşürür)."""
    from pvquant.db import platform_baglami
    from pvquant.services import abonelik_service as ab
    from pvquant.services import yetki_service
    tid = _uuid(tid, "kiracı kimliği")
    alanlar = {k: getattr(p, k) for k in ("plan", "bitis", "pilot_bitis", "modul_ek", "modul_cikar", "kota_ezme", "sozlesme_notu", "teklif_ref") if k in p.model_fields_set}
    try:
        with platform_baglami(c["sub"]) as s:
            y = ab.guncelle(s, tid, c["sub"], durum=p.durum, gerekce=p.gerekce, sahip=(c["rol"] == "sahip"), **alanlar)
    except LookupError:
        raise HTTPException(404, "müşteri yok") from None
    except ValueError as e:
        raise _hata(e) from None
    if y["degisen"]:
        dz.kaydet("platform", "abonelik_guncelle", aktor_id=c["sub"], aktor_eposta=c["email"], tenant_id=tid, nesne_tur="tenant", nesne_id=tid,
                  ayrinti={"degisen": {k: {"eski": str(v["eski"]), "yeni": str(v["yeni"])} for k, v in y["degisen"].items()}, "gerekce": p.gerekce}, ip=_ip(request))
    return {"tamam": True, "degisen": {k: {"eski": str(v["eski"]), "yeni": str(v["yeni"])} for k, v in y["degisen"].items()}, "abonelik": yetki_service.haklar(tid, taze=True)}


@yonetim.put("/kiracilar/{tid}")
def kiraci_guncelle(tid: str, p: KiraciGuncelle, request: Request, c=Depends(platform_yetkisi())):
    """Askıya alma (durum=suspended): kiracının tüm oturumları ≤60 sn içinde düşer, giriş 403 «hesap askıda»."""
    tid = _uuid(tid, "kiracı kimliği")
    try:
        y = ps.kiraci_guncelle(c["sub"], tid, status=p.durum, plan=p.plan, ad=p.ad, notlar=p.notlar)
    except ValueError as e:
        raise _hata(e)
    if y is None:
        raise HTTPException(404, "müşteri yok")
    dz.kaydet("platform", "kiraci_guncelle", aktor_id=c["sub"], aktor_eposta=c["email"], tenant_id=tid, nesne_tur="tenant", nesne_id=tid,
              ayrinti={"eski": y["eski"], "yeni": y["yeni"], "notlar_degisti": p.notlar is not None}, ip=_ip(request))
    return {"tamam": True, **y}


# ---------------- kiracı kullanıcıları ----------------
class KullaniciGuncelle(BaseModel):
    aktif: bool | None = None
    rol: str | None = None


@yonetim.get("/kullanicilar")
def kullanicilar(q: str = "", limit: int = 100, c=Depends(platform_yetkisi())):
    return {"kullanicilar": ps.kullanici_ara(c["sub"], q, limit)}


@yonetim.put("/kullanicilar/{uid}")
def kullanici_guncelle(uid: str, p: KullaniciGuncelle, request: Request, c=Depends(platform_yetkisi())):
    """Mevcut kiracı kuralıyla (son etkin yönetici düşürülemez) — auth_service.kullanici_guncelle."""
    from pvquant.services import auth_service
    uid = _uuid(uid, "kullanıcı kimliği")
    k = ps.kullanici_getir(c["sub"], uid)
    if k is None:
        raise HTTPException(404, "kullanıcı yok")
    try:
        auth_service.kullanici_guncelle(k["tenant_id"], uid, p.rol, p.aktif)
    except ValueError as e:
        raise _hata(e)
    dz.kaydet("platform", "kullanici_guncelle", aktor_id=c["sub"], aktor_eposta=c["email"], tenant_id=k["tenant_id"],
              nesne_tur="user", nesne_id=uid, ayrinti={"email": k["email"], "rol": p.rol, "aktif": p.aktif}, ip=_ip(request))
    return {"tamam": True}


@yonetim.post("/kullanicilar/{uid}/parola-sifirlama")
def kullanici_parola_sifirlama(uid: str, request: Request, c=Depends(platform_yetkisi())):
    """Destek: 24 saatlik parola belirleme bağlantısı e-postalanır. Posta gitmezse bağlantı YALNIZ sahibe bir kez yanıtta
    (26.10 denetim-3: operatör bu yoldan tam yetkili müşteri hesabına giremesin); gösterildiyse denetim ayrıntısında iz."""
    uid = _uuid(uid, "kullanıcı kimliği")
    k = ps.kullanici_getir(c["sub"], uid)
    y = ps.davet_gonder(c["sub"], uid, saat=24, rol=c.get("rol")) if k else None
    if y is None:
        raise HTTPException(404, "kullanıcı yok ya da pasif")
    dz.kaydet("platform", "parola_sifirlama_gonder", aktor_id=c["sub"], aktor_eposta=c["email"], tenant_id=k["tenant_id"],
              nesne_tur="user", nesne_id=uid, ayrinti={"gonderildi": y["gonderildi"], "baglanti_gosterildi": "baglanti" in y},
              ip=_ip(request))
    return y


@yonetim.post("/kullanicilar/{uid}/iki-adim-sifirla")
def kullanici_iki_adim_sifirla(uid: str, request: Request, c=Depends(platform_yetkisi())):
    from pvquant.services import iki_adim_service
    uid = _uuid(uid, "kullanıcı kimliği")
    k = ps.kullanici_getir(c["sub"], uid)
    if k is None or not iki_adim_service.yonetici_sifirla(k["tenant_id"], uid):
        raise HTTPException(404, "kullanıcı yok")
    dz.kaydet("platform", "iki_adim_sifirla", aktor_id=c["sub"], aktor_eposta=c["email"], tenant_id=k["tenant_id"],
              nesne_tur="user", nesne_id=uid, ip=_ip(request))
    return {"tamam": True}


class AnonimlestirIstek(BaseModel):
    sifre: str | None = None   # aktörün parolası + TOTP kodu (hassas işlem yeniden doğrulaması)
    kod: str | None = None


@yonetim.post("/kullanicilar/{uid}/anonimlestir")
def kullanici_anonimlestir(uid: str, p: AnonimlestirIstek, request: Request, c=Depends(platform_yetkisi("sahip"))):
    """Sıra 06 (01.01.2027) — ilgili kişi başvurusu: müşteri kullanıcısını ANONİMLEŞTİRİR (geri alınamaz; yalnız sahip ve yalnız parola +
    TOTP yeniden doğrulamasıyla: çalınmış jeton kimlik silemesin). Kural müşteri ucuyla aynıdır (`kvkk_service.anonimlestir`): kimlik ve
    operasyonel kayıtlar korunur, son etkin yönetici anonimleştirilemez. İzde anonimleştirilen kişinin e-postası YOKTUR (yalnız kimlik ve
    sayılar). Personel hesapları bu ucun dışındadır.
    Müşteri ucundan TEK fark kapsamdır (02.01.2027, O1): `platform=True` — başvuru kaydındaki adres de maskelenir ve adres başka
    kiracıların denetim izinde geçiyorsa orada da maskelenir. Müşteri ucu (kiracı yöneticisi) kendi kiracısının dışına yazdırmaz."""
    from pvquant.services import kvkk_service
    uid = _uuid(uid, "kullanıcı kimliği")
    _yeniden_dogrula(c, p.sifre, p.kod)
    k = ps.kullanici_getir(c["sub"], uid)
    if k is None:
        raise HTTPException(404, "kullanıcı yok")
    try:
        y = kvkk_service.anonimlestir(k["tenant_id"], uid, platform=True)
    except ValueError as e:
        raise _hata(e)
    if y is None:
        raise HTTPException(404, "kullanıcı yok")
    dz.kaydet("platform", "kullanici_anonimlestir", aktor_id=c["sub"], aktor_eposta=c["email"], tenant_id=k["tenant_id"],
              nesne_tur="user", nesne_id=uid, ayrinti={"maskelenen": y["maskelenen"]}, ip=_ip(request))
    return y


# ---------------- vitrin başvuruları (platform) ----------------
@yonetim.get("/basvurular")
def basvurular(c=Depends(platform_yetkisi())):
    return {"basvurular": basvuru_service.listele()}


@yonetim.post("/basvurular/{bid}/okundu")
def basvuru_okundu(bid: str, request: Request, c=Depends(platform_yetkisi())):
    bid = _uuid(bid, "başvuru kimliği")   # 26.10 denetim-3 (bağımsız kontrol 1.2)
    if not basvuru_service.okundu_isaretle(bid):
        raise HTTPException(404, "başvuru yok")
    dz.kaydet("platform", "basvuru_okundu", aktor_id=c["sub"], aktor_eposta=c["email"], nesne_tur="basvuru", nesne_id=bid, ip=_ip(request))
    return {"tamam": True}


@yonetim.delete("/basvurular/{bid}")
def basvuru_sil(bid: str, request: Request, c=Depends(platform_yetkisi())):
    """Sıra 06 (01.01.2027): başvuruyu KALICI siler (ilgili kişi talebi ya da gereksiz kayıt). İzde başvuranın e-postası yazılmaz."""
    bid = _uuid(bid, "başvuru kimliği")
    if not basvuru_service.sil(bid):
        raise HTTPException(404, "başvuru yok")
    dz.kaydet("platform", "basvuru_sil", aktor_id=c["sub"], aktor_eposta=c["email"], nesne_tur="basvuru", nesne_id=bid, ip=_ip(request))
    return {"tamam": True}


# ---------------- denetim izi ----------------
@yonetim.get("/denetim")
def denetim(tenant_id: str | None = None, eylem: str | None = None, kapsam: str | None = None, limit: int = 100,
            once_id: int | None = None, eylem_haric: str | None = None, c=Depends(platform_yetkisi())):
    return {"kayitlar": dz.listele(tenant_id=_uuid(tenant_id, "kiracı kimliği"), eylem=eylem, kapsam=kapsam, limit=limit, once_id=once_id, eylem_haric=eylem_haric or None)}


# ---------------- sistem izleme (25.10 Faz 3) ----------------
# Salt okunur uçlar: denetim izine yazılmaz (diğer GET'ler gibi). Hata ayrıntısı (jobs_log.detail) burada GÖRÜNÜR —
# müşteri /v1/isler'de bilerek yoktur; platform personeli zaten günlüğe bakacak kişidir.
@yonetim.get("/sistem")
def sistem(c=Depends(platform_yetkisi())):
    return ss.ozet(c["sub"])


@yonetim.get("/alarmlar")
def alarmlar(c=Depends(platform_yetkisi())):
    """v2.516 (#5): müşteriler arası açık alarm özeti — okunmamış ve 7 günden yeni (müşteri panelindeki tanım); kural etiketi arka uçtan."""
    return ss.alarmlar(c["sub"])


@yonetim.get("/isler")
def isler(saat: int = 48, yalniz_hata: bool = False, job: str | None = None, tenant_id: str | None = None, limit: int = 200,
          plant_id: str | None = None, c=Depends(platform_yetkisi())):
    return ss.isler(c["sub"], saat=saat, yalniz_hata=yalniz_hata, job=job or None, tenant_id=_uuid(tenant_id, "kiracı kimliği"), limit=limit,
                    plant_id=_uuid(plant_id, "santral kimliği"))


@yonetim.get("/santraller")
def santraller(sorunlu: bool = False, c=Depends(platform_yetkisi())):
    return ss.santraller(c["sub"], sorunlu=sorunlu)


@yonetim.get("/sistem-sagligi")
def sistem_sagligi(c=Depends(platform_yetkisi())):
    """v2.608 (Faz 5 F5-D): TEKNİK SİSTEM SAĞLIĞI — /sistem'in ham sinyalleri durum sözlüğüyle sınıflanmış (zamanlayıcı, gece işleri, hava verisi,
    EPİAŞ, veritabanı/yedek, sunucu) + iş süreleri; sinyali olmayan bileşen «doğrulanamadı». Salt okunur."""
    return ss.sistem_sagligi(c["sub"])


@yonetim.get("/hizmet-sagligi")
def hizmet_sagligi(tenant_id: str | None = None, yalniz_sorunlu: bool = False, c=Depends(platform_yetkisi())):
    """v2.608 (Faz 5 F5-C): MÜŞTERİ HİZMET SAĞLIĞI — tüm kiracılar (ya da biri): santral × beş boyut, kuruluş/portföy/platform toplamları.
    /sistem'in teknik hükmünden bağımsızdır; salt okunur, hata ayrıntısı taşımaz (o /isler'de)."""
    from pvquant.services import hizmet_sagligi_service as hs
    return hs.platform_ozet(c["sub"], tenant_id=_uuid(tenant_id, "kiracı kimliği"), yalniz_sorunlu=yalniz_sorunlu)


# ---------------- kullanım (25.10 Faz 4) ----------------
@yonetim.get("/kullanim")
def kullanim(request: Request, ay: str | None = None, tenant_id: str | None = None, c=Depends(platform_yetkisi())):
    """Salt okunur: ay 'YYYY-MM' (boşsa bu ay). tenant_id verilirse o kiracının günlük kırılımı, yoksa tüm kiracıların ay özeti."""
    tenant_id = _uuid(tenant_id, "kiracı kimliği")
    try:
        if tenant_id:
            dz.goruntule_kaydet(c["sub"], c["email"], tenant_id, ip=_ip(request))   # 25.10 O6
        return ks.gunler(c["sub"], tenant_id, ay) if tenant_id else ks.ozet(c["sub"], ay)
    except ValueError as e:
        raise _hata(e)


# ---------------- planlar + kimliğe bürünme (26.10 Faz 5) ----------------
class PlanGuncelle(BaseModel):
    baslik: str | None = None
    notlar: str | None = None
    santral_limit: int | None = None
    kullanici_limit: int | None = None
    api_rpm_limit: int | None = None
    aylik_rapor_limit: int | None = None
    aylik_dis_api_limit: int | None = None
    ac_mw_limit: float | None = None          # v2.609 (F6-B): yönetilen güç (MW, ondalıklı)
    portfoy_limit: int | None = None
    aylik_isleme_saat_limit: int | None = None
    sinirsiz: list[str] = []   # None «değiştirme» demek olduğundan sınırsız yapılacak alanlar adla gelir


@yonetim.get("/planlar")
def planlar(c=Depends(platform_yetkisi())):
    """Herkes okur (rozetler için); yazma sahipte. Limitler yalnız UYARI: hiçbir müşteri ucu kısıtlanmaz."""
    return {"planlar": ps.plan_listesi(), "limit_alanlari": list(ps.PLAN_LIMITLER)}


@yonetim.put("/planlar/{ad}")
def plan_guncelle(ad: str, p: PlanGuncelle, request: Request, c=Depends(platform_yetkisi("sahip"))):
    limitler = {k: getattr(p, k) for k in ps.PLAN_LIMITLER if getattr(p, k) is not None}
    for k in p.sinirsiz:
        if k in ps.PLAN_LIMITLER:
            limitler[k] = None
    try:
        y = ps.plan_guncelle(ad, baslik=p.baslik, notlar=p.notlar, **limitler)
    except ValueError as e:
        raise _hata(e)
    if y is None:
        raise HTTPException(404, "plan yok")
    dz.kaydet("platform", "plan_guncelle", aktor_id=c["sub"], aktor_eposta=c["email"], nesne_tur="plan", nesne_id=ad,
              ayrinti={"limitler": limitler, **({"baslik": p.baslik} if p.baslik is not None else {})}, ip=_ip(request))
    return y


class PlanModulGuncelle(BaseModel):
    moduller: dict[str, dict]


@yonetim.put("/planlar/{ad}/moduller")
def plan_modul_guncelle(ad: str, p: PlanModulGuncelle, request: Request, c=Depends(platform_yetkisi("sahip"))):
    """v2.609 (F6-C, sahip): plan → modül varsayılanları. Kiracı istisnaları (ek/çıkar) etkilenmez; önbellek düşer."""
    try:
        y = ps.plan_modul_guncelle(ad, p.moduller)
    except ValueError as e:
        raise _hata(e) from None
    if y is None:
        raise HTTPException(404, "plan yok")
    dz.kaydet("platform", "plan_modul_guncelle", aktor_id=c["sub"], aktor_eposta=c["email"], nesne_tur="plan", nesne_id=ad,
              ayrinti={"moduller": {k: bool(v.get("dahil")) for k, v in p.moduller.items()}}, ip=_ip(request))
    return y


# ---------------- v2.520 (P5a): YEKDEM aylık fiyat ilanı ve TCMB kur arşivi ----------------
class YekdemFiyatIstek(BaseModel):
    ay: str                                  # YYYY-MM
    tesis_tipi: str = "gunes"                # gunes | gunes_depolamali
    fiyat_kr_kwh: float
    yerli_katki_kr_kwh: float | None = None
    kaynak: str | None = None                # ör. «EPİAŞ duyurusu 02.11.2026»


class KurDoldurIstek(BaseModel):
    bas: str                                 # YYYY-MM-DD
    bit: str


@yonetim.get("/yekdem")
def yekdem_fiyatlar(c=Depends(platform_yetkisi())):
    """7189 sayılı CK aylık ilanları (band konumuyla) + TCMB kur arşivi durumu; operatör de okur."""
    from pvquant.services import yekdem_service
    return yekdem_service.yonetim_ozeti()


@yonetim.put("/yekdem-fiyat")
def yekdem_fiyat_kaydet(p: YekdemFiyatIstek, request: Request, c=Depends(platform_yetkisi())):
    """EPİAŞ'ın aylık YEKDEM fiyat ilanını girer/düzeltir (ay + tesis tipi başına tek satır). Denetim izine değerler yazılır."""
    from pvquant.services import yekdem_service
    try:
        y = yekdem_service.fiyat_kaydet(p.ay, p.tesis_tipi, p.fiyat_kr_kwh, p.yerli_katki_kr_kwh, p.kaynak)
    except ValueError as e:
        raise _hata(e)
    dz.kaydet("platform", "yekdem_fiyat", aktor_id=c["sub"], aktor_eposta=c["email"], nesne_tur="yekdem_fiyat", nesne_id=f"{y['ay']}/{y['tesis_tipi']}",
              ayrinti={"ay": y["ay"], "tesis_tipi": y["tesis_tipi"], "fiyat_kr_kwh": y["fiyat_kr_kwh"], "yerli_katki_kr_kwh": y["yerli_katki_kr_kwh"], "kaynak": y["kaynak"]}, ip=_ip(request))
    return y


@yonetim.post("/kur-doldur")
def kur_doldur(p: KurDoldurIstek, request: Request, c=Depends(platform_yetkisi())):
    """TCMB arşivinden eksik iş günlerini doldurur (tek seferde en çok 400 gün); TCMB'ye ulaşılamazsa 502."""
    from datetime import date as _date
    from pvquant.services import kur_service
    try:
        r = kur_service.geri_doldur(_date.fromisoformat(p.bas), _date.fromisoformat(p.bit))
    except ValueError as e:
        raise _hata(e)
    except RuntimeError as e:
        raise HTTPException(502, f"TCMB'ye ulaşılamadı: {e}")
    dz.kaydet("platform", "kur_doldur", aktor_id=c["sub"], aktor_eposta=c["email"], nesne_tur="doviz_kuru", nesne_id=f"{p.bas}/{p.bit}",
              ayrinti={"yazilan": r["yazilan"], "bulunamayan": r["bulunamayan"]}, ip=_ip(request))
    return r


@yonetim.post("/kiracilar/{tid}/temsil")
def kiraci_temsil(tid: str, request: Request, c=Depends(platform_yetkisi("sahip"))):
    """Sahip: kiracıyı müşteri gözüyle (viewer, salt okunur, 15 dk). Jeton yanıtta bir kez; denetim izine jeton YAZILMAZ."""
    tid = _uuid(tid, "kiracı kimliği")
    try:
        y = ps.temsil_jetonu(c["sub"], tid)
    except ValueError as e:
        raise _hata(e)
    if y is None:
        raise HTTPException(404, "müşteri yok")
    dz.kaydet("platform", "kiraci_temsil", aktor_id=c["sub"], aktor_eposta=c["email"], tenant_id=tid, nesne_tur="tenant", nesne_id=tid,
              ayrinti={"sure_dk": y["sure_dk"], "rol": "viewer"}, ip=_ip(request))
    return y
