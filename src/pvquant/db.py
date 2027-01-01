"""pvquant.db — baglanti + kiraci baglami. RLS'in Python ayagı."""
from __future__ import annotations
import os
from contextlib import contextmanager
from contextvars import ContextVar
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

DB_URL = os.environ.get(
    "PVQ_DB_URL",
    "postgresql+psycopg://pvquant:pvquant_dev@localhost:5432/pvquant",
)
engine = create_engine(DB_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


# Paket 8 (D10): açık okuma kapsamı — {"tenant": kiracı kimliği, "s": Session}. ContextVar: istek / iş parçacığı başına ayrı.
_OKUMA_KAPSAMI: ContextVar[dict | None] = ContextVar("pvq_okuma_kapsami", default=None)


@contextmanager
def okuma_kapsami(tenant_id):
    """Paket 8 (D10) — SALT OKUMA hesabı boyunca kiracı oturumunu paylaştırır.

    Ölçüm (KANIT/D06_12/10_Performans): tek finansal etki isteği 34 ayrı kiracı oturumu açıyor; her oturum iki kurulum sorgusu
    (`SET LOCAL ROLE` + `set_config`) çalıştırıyor — 112 sorgunun 68'i. Bu kapsam açıkken AYNI kiracı için `tenant_baglami(tenant_id)`
    (kullanıcı kimliği verilmeden) yeni oturum açmaz, kapsamın oturumunu verir.

    Kiracı yalıtımı DEĞİŞMEZ ve kapsamdan bağımsız korunur:
      - Paylaşım yalnız aynı kiracı kimliğiyle olur; başka kiracı ya da `kullanici_id` isteyen çağrı her zaman kendi ayrı oturumunu açar.
      - Rol ve kiracı değişkeni işlem (transaction) yereldir. Kapsam oturumunda HER işlem başlangıcında (`after_begin`) yeniden kurulur:
        içerideki bir blok hata verip işlemi geri alsa ya da onaylasa bile sonraki sorgu RLS bağlamı olmadan çalışamaz.
      - Kapsam ContextVar'dadır; iş parçacıkları arasında oturum paylaşılmaz.
    Yalnız okuma akışları için açılır (finansal etki özeti ve portföy satırları). İç blokların yazdıkları kapsam kapanırken onaylanır.
    İç içe açılırsa dıştaki kapsam sahiptir. Kapatma anahtarı: PVQ_OKUMA_KAPSAMI=0 (davranış eski: her blok kendi oturumu)."""
    if _OKUMA_KAPSAMI.get() is not None or os.environ.get("PVQ_OKUMA_KAPSAMI", "1") == "0":
        yield
        return
    tid = str(tenant_id)
    s = SessionLocal()

    @event.listens_for(s, "after_begin")
    def _rls_kur(_oturum, _islem, baglanti):   # her işlem başında: rol + kiracı (işlem yerel)
        baglanti.execute(text("SET LOCAL ROLE pvq_app"))
        baglanti.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tid})

    tok = _OKUMA_KAPSAMI.set({"tenant": tid, "s": s})
    try:
        yield
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        _OKUMA_KAPSAMI.reset(tok)
        s.close()


def _islem_hatali(s) -> bool:
    """Oturumun açık işlemi veritabanında «hatalı» durumda mı (bir ifade hata verdi, işlem henüz geri alınmadı). Yeni işlem BAŞLATMAZ."""
    try:
        if not s.in_transaction():
            return False
        from psycopg.pq import TransactionStatus
        return s.connection().connection.dbapi_connection.info.transaction_status == TransactionStatus.INERROR
    except Exception:   # noqa: BLE001 — durum okunamazsa dokunulmaz
        return False


@contextmanager
def tenant_baglami(tenant_id: str, kullanici_id=None):
    """Her is birimi bu blok icinde kosar; RLS bu degiskeni okur.
    KURAL: services/ icindeki her fonksiyon session'i BURADAN alir.
    Faz 3 tur 2 (04.12.2026, D-8): `kullanici_id` verilirse `app.user_id` de kurulur — onay/oluşturan tetikleyicileri (portfoy_uyelik, ticari_sozlesme)
    aktörü istek gövdesinden değil oturumdan okur.
    Paket 8 (D10): açık bir `okuma_kapsami` aynı kiracı içinse (ve `kullanici_id` yoksa) o kapsamın oturumu verilir; aksi hâlde eskisi gibi yeni oturum."""
    kapsam = _OKUMA_KAPSAMI.get()
    if kapsam is not None and not kullanici_id and kapsam["tenant"] == str(tenant_id):
        s = kapsam["s"]
        try:
            yield s
        except Exception:
            s.rollback()   # işlem biter; sonraki kullanımda after_begin kiracı bağlamını YENİDEN kurar
            raise
        if _islem_hatali(s):   # blok SQL hatasını kendi içinde yuttuysa: eski davranışta blok sonu oturumu kapatırdı; burada işlem geri alınır
            s.rollback()
        return
    s = SessionLocal()
    try:
        s.execute(text("SET LOCAL ROLE pvq_app"))
        s.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)})
        if kullanici_id:
            s.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": str(kullanici_id)})
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


@contextmanager
def sistem_baglami():
    """Tenant'siz isler (login, tenant olusturma). DIKKAT: yalniz auth_service, migration ve kimliksiz
    ucların ÖZETLE (SHA-256) tek satır araması kullanır (edge_service toplayıcı anahtarı, bulut_oauth_service
    durum değeri): arama sonucu hemen kiracı bağlamına geçilir, başka sorgu bu bağlamda yapılmaz.
    Bunun dışında çağırmak YASAK (10.11.2026 güncellemesi).
    Sıra 06 (01.01.2027): yasak testle zorlanır — bu bağlamı açabilen dosyalar `tests/test_sistem_baglami_beyaz_liste.py` içindeki
    listeyle sabittir; yeni bir dosya ancak o listeye gerekçesiyle eklenerek kullanabilir."""
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


@contextmanager
def platform_baglami(aktor_id: str):
    """24.10 Faz 1 — PLATFORM (PVQuant personeli) işleri: kiracılar arası, RLS dışı (uygulama kullanıcısı), ADLI ve İZLİ.
    sistem_baglami'nden farkı: çağıran bir platform aktörü bildirmek ZORUNDADIR (app.platform_aktor oturum değişkeni) ve
    her platform ucu denetim_izi'ne yazar (denetim_service.kaydet). Kiracı verisini OKURKEN mümkünse tenant_baglami(id)
    tercih edilir — RLS devrede kalır, yalnız kiracı kimliği platformdan gelir. Yalnız apps/api/yonetim.py ve
    platform_service kullanır."""
    if not aktor_id:
        raise ValueError("platform_baglami: aktör zorunlu")
    s = SessionLocal()
    try:
        s.execute(text("SELECT set_config('app.platform_aktor', :a, true)"), {"a": str(aktor_id)})
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


_bakim_sessionmaker = None


def _bakim_oturumu():
    global _bakim_sessionmaker
    url = os.environ.get("PVQ_BAKIM_DB_URL")
    if not url:
        return SessionLocal()
    if _bakim_sessionmaker is None:
        _bakim_sessionmaker = sessionmaker(bind=create_engine(url, pool_pre_ping=True), expire_on_commit=False)
    return _bakim_sessionmaker()


@contextmanager
def bakim_baglami():
    """v2.597 (Faz 4 F4-B): tahmin arşivi BAKIM bağlamı — forecast_runs/forecast_values üzerindeki değişmezlik tetikleyicisi
    yalnız bu bağlamda (app.arsiv_bakim='1') UPDATE/DELETE'e izin verir. Üretim kodu çağırmaz; göç, bakım betikleri
    (scripts/seed_sentetik.py) ve test fixture temizlikleri kullanır. Kiracı bağlamı yok (sahip rolü), RLS devre dışı.
    v2.606: PVQ_BAKIM_DB_URL tanımlıysa (CI: tam takım pvq_api rolüyle koşar, bakım ise DB sahibiyle) o bağlantı kullanılır;
    yoksa PVQ_DB_URL (yerelde zaten sahip). pvq_api/pvq_app'ten UPDATE/DELETE yetkisi şemada kaldırıldığı için bakım sahip ister."""
    s = _bakim_oturumu()
    try:
        s.execute(text("SELECT set_config('app.arsiv_bakim', '1', true)"))
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
