"""P6 V2 6.7 — portföy webhook'ları: açık abonelik, sürümlü asgari gövde, olay kimliği, imza, teslim kaydı ve sınırlı yeniden deneme.

Mevcut `webhook_service` üzerine kurulur: hedef kaydı (`webhooks`), güvenli hedef denetimi (`url_gecerli`), imza (`istek_hazirla`) ve taşıyıcı (`_post`) oradandır.
  • Portföy olayı YALNIZ açık portföy aboneliğine (p6_webhook_abonelik) kuyruklanır. Eski santral/genel abonelikler portföy olayı almaz; `webhook_service.OLAYLAR` değişmedi.
  • Gövde (sürüm 1): olay kimliği, tür, zaman, portföy kimliği ve oturum gerektiren bağlantı. Güç (MW), santral adı, üye, sözleşme ve tutar YOKTUR; bağlantıda anahtar yoktur.
  • Teslimde abonelik, hedef ve olayın dayandığı erişim izinleri YENİDEN denetlenir. İzin geri çekildiyse içerik gönderilmez: «yetki_sona_erdi».
  • İmza sırrı kayda yazılmaz; yalnız teslim anında kasadan okunur.
  • Gerçek HTTP taşıyıcı yalnız `PVQ_P6_WEBHOOK_TESLIM=1` iken; kapalıyken kuyruk «tasiyici_kapali» diye işaretlenir ve ağa istek çıkmaz.
  • Kuyruklama ve teslim hataları ana hesabı düşürmez (`kuyrukla` asla yükseltmez)."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_erisim as pe
from pvquant.guvenlik import sir as _sir
from pvquant.services import p6_ayar
from pvquant.services import p6_erisim_service as es
from pvquant.services import portfoy_varlik_service as pv
from pvquant.services import webhook_service as ws
from pvquant.zaman import piyasa_gunu

log = logging.getLogger(__name__)
OLAYLAR = ("portfoy.uyari", "portfoy.sonuc")
OLAY_AD = {"portfoy.uyari": "Portföy uyarısı", "portfoy.sonuc": "Portföy sonucu"}
GOVDE_SURUMU = 1
AZAMI_DENEME = 4
BEKLEME_DK = (1, 5, 30)
GECICI_KODLAR = (0, 408, 425, 429)
DURUM_AD = {"kuyrukta": "kuyrukta", "teslim_edildi": "teslim edildi", "yeniden_denenecek": "yeniden denenecek", "kalici_hata": "kalıcı hata",
            "yetki_sona_erdi": "yetki sona erdi", "abonelik_kapali": "abonelik kapalı", "tasiyici_kapali": "taşıyıcı kapalı"}


class WebhookHatasi(ValueError):
    pass


class WebhookYetki(PermissionError):
    pass


class WebhookYok(LookupError):
    pass


def govde_kur(olay_turu: str, olay_kimligi: str, zaman: datetime, portfoy_id) -> dict:
    """Asgari gövde. Buraya alan eklemek ürün kararıdır: güç, santral adı, üye, sözleşme ve tutar bilgisi gövdeye girmez."""
    if olay_turu not in OLAYLAR:
        raise WebhookHatasi("olay türü portfoy.uyari ya da portfoy.sonuc olmalı")
    z = zaman.astimezone(timezone.utc) if zaman.tzinfo is not None else zaman.replace(tzinfo=timezone.utc)
    return {"surum": GOVDE_SURUMU, "olay_kimligi": str(olay_kimligi), "tur": olay_turu, "zaman": z.isoformat(timespec="seconds"), "portfoy_kimligi": str(portfoy_id),
            "baglanti": f"/portfoyler?portfoy={portfoy_id}"}


def sinifla(kod: int) -> str:
    """HTTP sonucu → teslim | gecici | kalici. Ulaşılamama (0), zaman aşımı ve 5xx geçicidir; diğer 3xx/4xx kalıcıdır (yönlendirme izlenmez)."""
    if 200 <= kod < 300:
        return "teslim"
    if kod in GECICI_KODLAR or 500 <= kod < 600:
        return "gecici"
    return "kalici"


def _admin(aktor: dict | None) -> str:
    if not aktor or aktor.get("role") != "admin" or not aktor.get("sub"):
        raise WebhookYetki("Portföy webhook aboneliğini yalnız yönetici açar ve kapatır.")
    return str(aktor["sub"])


def _abonelik(r) -> dict:
    return {"id": str(r.id), "webhook_id": str(r.webhook_id), "portfoy_id": str(r.portfoy_id), "olaylar": list(r.olaylar or []), "aktif": bool(r.aktif),
            "url": r.url, "hedef_aktif": bool(r.active), "olusturma_zamani": r.olusturma_zamani.isoformat(), "kapanma_zamani": r.kapanma_zamani.isoformat() if r.kapanma_zamani else None}


_ABONELIK_SQL = ("SELECT a.id, a.webhook_id, a.portfoy_id, a.olaylar, a.aktif, a.olusturma_zamani, a.kapanma_zamani, w.url, w.active FROM p6_webhook_abonelik a "
                 "JOIN webhooks w ON w.id = a.webhook_id ")


def abonelikler(tenant_id, portfoy_id) -> list[dict]:
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(_ABONELIK_SQL + "WHERE a.portfoy_id = CAST(:p AS uuid) ORDER BY a.olusturma_zamani"), {"p": str(portfoy_id)}).fetchall()
    return [_abonelik(r) for r in rows]


def abone_ol(tenant_id, aktor: dict, portfoy_id, webhook_id, olaylar) -> dict:
    """Var olan bir webhook hedefini bu portföyün olaylarına AÇIKÇA abone eder (yalnız yönetici). Aynı hedef + portföy yeniden açılırsa kayıt güncellenir."""
    aid = _admin(aktor)
    ol = sorted({str(o) for o in (olaylar or [])})
    if not ol or not set(ol) <= set(OLAYLAR):
        raise WebhookHatasi("olaylar portfoy.uyari ve portfoy.sonuc içinden en az biri olmalı")
    with tenant_baglami(tenant_id, aid) as s:
        w = s.execute(text("SELECT id, url, active FROM webhooks WHERE id = CAST(:w AS uuid)"), {"w": str(webhook_id)}).first()
        if w is None:
            raise WebhookYok("Webhook hedefi bulunamadı.")
        if not w.active or not ws.url_gecerli(w.url):
            raise WebhookHatasi("Webhook hedefi etkin değil ya da adresi güvenli hedef denetiminden geçmiyor.")
        r = s.execute(text("INSERT INTO p6_webhook_abonelik(tenant_id, webhook_id, portfoy_id, olaylar, olusturan_id) VALUES(CAST(:t AS uuid), CAST(:w AS uuid), CAST(:p AS uuid), "
                           ":o, CAST(:a AS uuid)) ON CONFLICT (tenant_id, webhook_id, portfoy_id) DO UPDATE SET olaylar = EXCLUDED.olaylar, aktif = true, kapanma_zamani = NULL RETURNING id"),
                      {"t": str(tenant_id), "w": str(webhook_id), "p": str(portfoy_id), "o": ol, "a": aid}).scalar()
    pv._iz("p6.webhook.abonelik", tenant_id, aktor, "p6_webhook_abonelik", str(r), {"portfoy_id": str(portfoy_id), "olaylar": ol})
    return next(a for a in abonelikler(tenant_id, portfoy_id) if a["id"] == str(r))


def kapat(tenant_id, aktor: dict, portfoy_id, abonelik_id) -> dict:
    aid = _admin(aktor)
    with tenant_baglami(tenant_id, aid) as s:
        n = s.execute(text("UPDATE p6_webhook_abonelik SET aktif = false, kapanma_zamani = now() WHERE id = CAST(:i AS uuid) AND portfoy_id = CAST(:p AS uuid)"),
                      {"i": str(abonelik_id), "p": str(portfoy_id)}).rowcount
    if not n:
        raise WebhookYok("Abonelik bulunamadı.")
    pv._iz("p6.webhook.abonelik_kapat", tenant_id, aktor, "p6_webhook_abonelik", str(abonelik_id), {"portfoy_id": str(portfoy_id)})
    return next(a for a in abonelikler(tenant_id, portfoy_id) if a["id"] == str(abonelik_id))


def _kuyrukla(tenant_id, portfoy_id, olay_turu: str, olay_kimligi: str, zaman: datetime | None, dayanak_izinler) -> int:
    govde = govde_kur(olay_turu, olay_kimligi, zaman or datetime.now(timezone.utc), portfoy_id)
    import json
    izinler = sorted({str(uuid.UUID(str(i))) for i in (dayanak_izinler or [])})
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id FROM p6_webhook_abonelik WHERE portfoy_id = CAST(:p AS uuid) AND aktif AND :o = ANY(olaylar)"), {"p": str(portfoy_id), "o": olay_turu}).fetchall()
        n = 0
        for r in rows:
            n += s.execute(text("INSERT INTO p6_webhook_teslim(tenant_id, abonelik_id, portfoy_id, olay_kimligi, olay_turu, govde_surumu, govde_json, dayanak_izinler) "
                                "VALUES(CAST(:t AS uuid), :a, CAST(:p AS uuid), :k, :o, :v, CAST(:g AS jsonb), CAST(:i AS uuid[])) "
                                "ON CONFLICT (tenant_id, abonelik_id, olay_kimligi) DO NOTHING"),
                           {"t": str(tenant_id), "a": r.id, "p": str(portfoy_id), "k": str(olay_kimligi), "o": olay_turu, "v": GOVDE_SURUMU,
                            "g": json.dumps(govde, ensure_ascii=False), "i": izinler}).rowcount
    return n


def kuyrukla(tenant_id, portfoy_id, olay_turu: str, olay_kimligi: str, zaman: datetime | None = None, dayanak_izinler=()) -> int:
    """Olayı açık aboneliklerin kuyruğuna koyar; aynı olay kimliği ikinci kez kuyruklanmaz. ASLA yükseltmez: webhook kesintisi ana hesabı durdurmaz.
    Aday şema kurulu değilse ya da abonelik yoksa 0 döner."""
    try:
        return _kuyrukla(tenant_id, portfoy_id, olay_turu, olay_kimligi, zaman, dayanak_izinler)
    except Exception:   # noqa: BLE001 — bilinçli: kuyruk hatası çağıran hesabı etkilemez
        log.warning("p6 webhook kuyruklama başarısız (olay türü %s)", olay_turu)
        return 0


def sonuc_olayi(tenant_id, portfoy_id, kayit_id, zaman: datetime | None = None) -> int:
    """Yeni portföy sonucu kaydı için «portfoy.sonuc» olayı. Olay, portföyün o an onaylı erişim izinlerine dayanır: teslimde hepsi yeniden denetlenir.
    Aynı kayıt için ikinci çağrı yeni olay üretmez. ASLA yükseltmez."""
    try:
        izinler = [i["id"] for i in es.onayli_izinler(tenant_id, str(portfoy_id)).values()]
    except Exception:   # noqa: BLE001 — bilinçli: izin tablosu yoksa ya da okunamıyorsa olay izne dayanmadan kuyruklanmaz
        log.warning("p6 webhook: dayanak izinler okunamadı; sonuç olayı kuyruklanmadı")
        return 0
    return kuyrukla(tenant_id, portfoy_id, "portfoy.sonuc", str(uuid.uuid5(uuid.NAMESPACE_URL, f"p6:sonuc:{kayit_id}")), zaman, izinler)


def _izinler_gecerli(s, tenant_id, izinler: list, gun) -> bool:
    if not izinler:
        return True
    if not p6_ayar.kuruluslar_arasi_acik():
        return False
    for i in izinler:
        izin = es._izin_oku(s, str(i))
        if izin is None or str(izin["tenant_id"]) != str(tenant_id) or pe.etkin_durum(izin, gun) != "onaylandi" or not es._uyelik_gecerli(s, izin, gun):
            return False
    return True


def teslim_et(tenant_id, simdi: datetime | None = None, post=None, sinir: int = 50) -> dict:
    """Kuyruktaki teslimleri işler. `post(url, gövde_baytı, başlıklar) -> durum kodu` taşıyıcıdır; verilmezse ve `PVQ_P6_WEBHOOK_TESLIM` kapalıysa hiçbir istek
    çıkmaz, satırlar «tasiyici_kapali» olur. Her satır kendi işleminde ele alınır; bir satırın hatası diğerlerini ve çağıranı etkilemez."""
    now = simdi or datetime.now(timezone.utc)
    tasiyici = post or (ws._post if p6_ayar.webhook_teslim_acik() else None)
    with tenant_baglami(tenant_id) as s:
        idler = [r.id for r in s.execute(text("SELECT id FROM p6_webhook_teslim WHERE durum IN ('kuyrukta','yeniden_denenecek') AND (sonraki_deneme IS NULL OR sonraki_deneme <= :n) "
                                              "ORDER BY olusturma_zamani, id LIMIT :l"), {"n": now, "l": max(1, min(int(sinir), 500))}).fetchall()]
    ozet = {d: 0 for d in DURUM_AD}
    for tid_ in idler:
        try:
            d = _tek_teslim(tenant_id, tid_, now, tasiyici)
        except Exception:   # noqa: BLE001 — bilinçli: tek teslimin hatası kuyruğu ve ana akışı durdurmaz
            log.warning("p6 webhook teslim satırı işlenemedi")
            continue
        if d:
            ozet[d] += 1
    return {"islenen": len(idler), "sonuc": {k: v for k, v in ozet.items() if v}, "tasiyici": "verildi" if post else ("gerçek" if tasiyici else "kapalı")}


def _tek_teslim(tenant_id, teslim_id, now: datetime, tasiyici) -> str | None:
    import json
    gun = piyasa_gunu(now)      # bağımsız denetim (P22): izin geçerliliği teslim anının piyasa gününe göre denetlenir; süreç saatine ya da ayrı bir «bugün» okumasına göre değil
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT t.id, t.olay_turu, t.govde_json, t.dayanak_izinler, t.deneme, t.durum, a.aktif, a.olaylar, w.id AS wid, w.url, w.active, w.secret, w.secret_zarf "
                           "FROM p6_webhook_teslim t JOIN p6_webhook_abonelik a ON a.id = t.abonelik_id JOIN webhooks w ON w.id = a.webhook_id "
                           "WHERE t.id = :i FOR UPDATE OF t SKIP LOCKED"), {"i": teslim_id}).first()
        if r is None or r.durum not in ("kuyrukta", "yeniden_denenecek"):
            return None

        def yaz(durum: str, kod: int | None = None, deneme: int | None = None, sonraki: datetime | None = None) -> str:
            s.execute(text("UPDATE p6_webhook_teslim SET durum = :d, son_durum_kodu = :k, deneme = :n, sonraki_deneme = :s, son_deneme_zamani = :z WHERE id = :i"),
                      {"d": durum, "k": kod, "n": r.deneme if deneme is None else deneme, "s": sonraki, "z": now, "i": r.id})
            return durum
        if not r.aktif or not r.active or r.olay_turu not in (r.olaylar or []) or not ws.url_gecerli(r.url):
            return yaz("abonelik_kapali")
        if not _izinler_gecerli(s, tenant_id, list(r.dayanak_izinler or []), gun):
            return yaz("yetki_sona_erdi")
        if tasiyici is None:
            return yaz("tasiyici_kapali")
        gizli = _sir.oku(r.secret_zarf, r.secret, f"webhooks:{tenant_id}:{r.wid}")
        govde = r.govde_json if isinstance(r.govde_json, dict) else json.loads(r.govde_json)
        b, h = ws.istek_hazirla(gizli, r.olay_turu, govde, int(now.timestamp()))
        try:
            kod = int(tasiyici(r.url, b, h))
        except Exception:   # noqa: BLE001 — taşıyıcı hatası (zaman aşımı, bağlantı) geçici sayılır
            kod = 0
        sinif = sinifla(kod); deneme = int(r.deneme) + 1
        s.execute(text("UPDATE webhooks SET last_sent_at = :z, last_status = :d, fail_count = CASE WHEN :ok THEN 0 ELSE fail_count + 1 END WHERE id = :i"),
                  {"z": now, "d": kod, "ok": sinif == "teslim", "i": r.wid})
        if sinif == "teslim":
            return yaz("teslim_edildi", kod, deneme)
        if sinif == "kalici" or deneme >= AZAMI_DENEME:
            return yaz("kalici_hata", kod, deneme)
        return yaz("yeniden_denenecek", kod, deneme, now + timedelta(minutes=BEKLEME_DK[min(deneme, len(BEKLEME_DK)) - 1]))


def teslimler(tenant_id, portfoy_id, n: int = 50) -> list[dict]:
    """Teslim kaydı (yeniden eskiye). Gövde asgari olduğu için kayıtta güç, santral, üye ya da sır yoktur."""
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, abonelik_id, olay_kimligi, olay_turu, govde_surumu, durum, deneme, son_durum_kodu, sonraki_deneme, olusturma_zamani, son_deneme_zamani "
                              "FROM p6_webhook_teslim WHERE portfoy_id = CAST(:p AS uuid) ORDER BY olusturma_zamani DESC, id LIMIT :n"),
                         {"p": str(portfoy_id), "n": max(1, min(int(n), 200))}).fetchall()
    return [{"id": str(r.id), "abonelik_id": str(r.abonelik_id), "olay_kimligi": r.olay_kimligi, "olay_turu": r.olay_turu, "govde_surumu": int(r.govde_surumu), "durum": r.durum,
             "durum_adi": DURUM_AD[r.durum], "deneme": int(r.deneme), "son_durum_kodu": r.son_durum_kodu,
             "sonraki_deneme": r.sonraki_deneme.isoformat() if r.sonraki_deneme else None, "olusturma_zamani": r.olusturma_zamani.isoformat(),
             "son_deneme_zamani": r.son_deneme_zamani.isoformat() if r.son_deneme_zamani else None} for r in rows]


def gorunum(tenant_id, portfoy_id) -> dict:
    return {"abonelikler": abonelikler(tenant_id, portfoy_id), "teslimler": teslimler(tenant_id, portfoy_id, 30),
            "olaylar": [{"kod": k, "ad": v} for k, v in OLAY_AD.items()], "govde_surumu": GOVDE_SURUMU, "azami_deneme": AZAMI_DENEME, "bekleme_dk": list(BEKLEME_DK),
            "tasiyici_acik": p6_ayar.webhook_teslim_acik(),
            "govde_ornegi": govde_kur("portfoy.uyari", "00000000-0000-0000-0000-000000000000", datetime(2027, 1, 1, tzinfo=timezone.utc), portfoy_id),
            "not": "Gövdede güç (MW), santral adı, üye, sözleşme ve tutar yoktur; bağlantı oturum açmayı gerektirir ve anahtar taşımaz. "
                   "Teslimde abonelik ve erişim izni yeniden denetlenir. Eski santral ve genel abonelikler portföy olayı almaz."}
