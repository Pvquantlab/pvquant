import { Rozet, type RozetGrubu, type RozetIkonu } from "./Rozet";
import { CAGRI } from "./eylem";

/** Toplayıcı ve DSG (MKT01, 24.12.2026): portföy katmanının değer önerisi — «panel kesiti» yüzeyinde (TL bölümü emsali):
 *  tek yüzeyin 1 px çizgiyle bölünmüş üç hücresi, her hücre tek yeti. Kartlar eylemsizdir (R21).
 *  MKT01 v2 (ürün sahibi kararı): hücreler GÖRSELSİZDİR — çizim ya da illüstrasyon yok. Hiyerarşi «Hangi iş için?»
 *  ızgarasının diliyle kurulur: rozet + üst etiket → h3 → gövde → tabanda çipler. Rozet ikonları Rozet.tsx'teki mevcut
 *  kümeden seçilir (yeni simge çizilmez).
 *  MKT01 v3: bölüm başı iki sütun — solda başlık ve giriş, sağda aynı tahminden üretilen dört çıktının onay imli listesi.
 *  Liste yeni iddia taşımaz: dört kalem de bu sayfada zaten yazılıdır (giriş paragrafı, üst menü, «Üye dağılımı» hücresi).
 *  Hücreler eylemsiz kalır (R21): hücre içinde bağlantı yok.
 *  Dürüstlük sınırları (görev kısıtı, bekçi: test/vitrin/mkt01.test.ts):
 *   - piyasa sistemine (TPYS, EPYS) otomatik dosya gönderimi YOK; resmî fatura ve uzlaştırmanın yerine geçmez;
 *   - portföy düzeyindeki otomatik bildirim ve sistemden sisteme bildirim (webhook) «canlıda açık» diye sunulmaz:
 *     tek santraldeki alarm ve API akışından ayrıdır, kurumsal talep üzerine devreye alınır;
 *   - sayı yok (santral adedi, tutar, süre vaadi); ölçek ifadesi SSS'te pilot kapsamı olarak anlatılır. */
const YETILER: readonly { ad: string; etiket: string; metin: string; kunye: readonly string[]; grup: RozetGrubu; ikon: RozetIkonu }[] = [
  { ad: "İzinli veri paylaşımı", etiket: "Kurum şifresi paylaşılmadan", grup: "operasyon", ikon: "baglanti",
    metin: "Üye santralin verisi portföye, santral sahibinin verdiği izinle gelir: izin süreli ve kapsamı sınırlıdır, tek adımda iptal edilir ve her erişim denetim izine yazılır. Piyasa sistemlerindeki (TPYS, EPYS) kurum şifreniz istenmez.",
    kunye: ["süreli izin", "kapsam sınırı", "tek adımda iptal", "denetim izi"] },
  { ad: "Üye dağılımı", etiket: "İki ayrı kişinin onayıyla", grup: "operasyon", ikon: "portfoy",
    metin: "Grup dengesizlik tutarı üyelere, yürürlükteki kuralla ve kuruşu kuruşuna dağıtılır: üye paylarının toplamı grup tutarına eşittir. Dağılım belgesi hazırlayan ve onaylayan iki ayrı kişinin onayıyla yayımlanır; kurum teyidi bekleyen 2027 tutarları yayımlanmaz, «Ön hesap» olarak ayrılır.",
    kunye: ["hazırlayan ve onaylayan ayrı", "toplam grup tutarına eşit", "ön hesap yayımlanmaz"] },
  { ad: "Uzlaştırma belgesi kıyası", etiket: "Yüklediğiniz belgeyle", grup: "kanit", ikon: "rapor",
    metin: "Yüklediğiniz DSG uzlaştırma belgesi, PVQuant'ın aynı dönem için hesapladığı tutarlarla satır satır kıyaslanır; fark varsa kalemiyle gösterilir. Kıyas bir denetim aracıdır: resmî fatura ve uzlaştırma sonucunun yerine geçmez.",
    kunye: ["satır satır kıyas", "fark kalemiyle", "resmî sonucun yerine geçmez"] },
];

/** Bölüm başının sağ sütunu: portföyde aynı tahminden üretilen çıktılar. Biçim adları sayfanın başka yerinde yazanlarla aynı. */
const CIKTILAR: readonly string[] = [
  "UEVÇB bazlı KGÜP ve EAK dosyaları (CSV)",
  "Birleşik çalışma dosyası (XLSX)",
  "Aylık portföy raporu (PDF, XLSX, JSON)",
  "Üye dağılım belgesi (iki ayrı kişinin onayıyla)",
];

export function ToplayiciDsg() {
  return (
    <section className="vt-bolum vt-bolum--bant" id="portfoy" aria-labelledby="vt-portfoy-baslik" data-canlan="">
      <div className="vt-kap">
        <div className="vt-portfoy-ust">
          <div className="vt-bolum-bas">
            <p className="vt-eyebrow">Toplayıcı ve DSG</p>
            <h2 className="vt-h2" id="vt-portfoy-baslik">Tek santraldeki tahmin, portföyde programa ve üye dağılımına dönüşür.</h2>
            <p className="vt-giris">DSG, toplayıcı ve analitik portföylerde santraller tek programda toplanır: UEVÇB bazlı KGÜP ve EAK dosyaları, birleşik çalışma dosyası ve aylık portföy raporu aynı tahminden üretilir. Dosyaları piyasa sistemine siz yüklersiniz; PVQuant TPYS ya da EPYS'ye otomatik gönderim yapmaz.</p>
          </div>
          <div className="vt-portfoy-cikti">
            <p className="vt-portfoy-cikti__bas" id="vt-portfoy-cikti-bas">Aynı tahminden üretilen çıktılar</p>
            <ul className="vt-portfoy-cikti__liste" aria-labelledby="vt-portfoy-cikti-bas">{CIKTILAR.map((c) => <li key={c}>{c}</li>)}</ul>
          </div>
        </div>
        <div className="vt-kesit">
          {YETILER.map(({ ad, etiket, metin, kunye, grup, ikon }) => (
            <article key={ad} className="vt-kesit__hucre vt-portfoy__hucre">
              <div className="vt-portfoy__ust">
                <Rozet grup={grup} ikon={ikon} />
                <span className="vt-portfoy__etiket">{etiket}</span>
              </div>
              <h3 className="vt-h3">{ad}</h3>
              <p className="vt-kart__metin">{metin}</p>
              <ul className="vt-kesit__kunye">{kunye.map((d) => <li key={d}>{d}</li>)}</ul>
            </article>
          ))}
        </div>
        <p className="vt-not">Portföy düzeyindeki otomatik bildirimler ve sistemden sisteme bildirim (webhook), tek santraldeki alarm ve API akışından ayrıdır; kurumsal talep üzerine devreye alınır.</p>
        <div className="vt-eylemler vt-portfoy__son">
          <a className="vt-dugme vt-dugme--cizgi vt-dugme--ok" href="#basla">{CAGRI}</a>
          <a className="vt-bag" href="/yontem#para">Uzlaştırma kalemlerinin hesabı</a>
        </div>
      </div>
    </section>
  );
}
