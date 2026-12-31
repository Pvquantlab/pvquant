import { useEffect, useState, type ReactNode } from "react";
import "./fontlar";
import "./vitrin.css";
import { UstCubuk } from "./UstCubuk";
import { BolumCubugu } from "./BolumCubugu";
import { Altbilgi } from "./Altbilgi";
import { useCapaKaydir } from "./useCapaKaydir";
import { CAGRI, CAGRI_KISA } from "./eylem";
import { Ikon, Ok, Onay, type IkonAdi } from "./Ikon";
import { TAHMIN_UFKU_GUN, BANT_UFKU_GUN, UFUK_TAHMIN, UFUK_BANT } from "./ufuk";
import { ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "./rakamlar";
import { basvuruHedefi, paketAdi, paketOner, type Kapsam, type PaketKodu } from "./paket";

/** /fiyatlandirma — paketler ve teklif. Sıra: sayfa başı → paket kartları → eklenti ve tek seferlik hizmet → paket seçici →
 *  karşılaştırma → pilot ve devreye alma → sorular → kapanış çağrısı. Fiyat rakamı YOK (teklifle belirlenir); pilot için
 *  süre ya da ücret sözü yok; her satır canlıda açık bir işi anlatır, koşulu varsa satırda yazılıdır. Sayılar ufuk.ts ve
 *  rakamlar.ts'ten. Sayfa ağ isteği yapmaz: her çağrı, seçimi başvuru bölümünün adresine yazar (paket.ts › basvuruHedefi). */

type PaketKarti = {
  kod: PaketKodu; etiket: string; kim: string; fiyat: string; one?: true;
  maddeler: readonly string[]; kapsam: readonly (readonly [string, string])[];
};

const ALARM_TAM = `${ALARM_VARSAYILAN} varsayılan + ${ALARM_SECILEBILIR} seçilebilir`;
const FIYAT_ESASI = "Pakete, santral sayısına ve kurulu güce göre";

const KARTLAR: readonly PaketKarti[] = [
  { kod: "izleme", etiket: "Lisanssız ve tekil santral", fiyat: "Teklifle",
    kim: "Program bildirmeyen, üretim tahmini ve doğruluk izlemek isteyen santraller için.",
    maddeler: [
      `Saatlik tahmin, ${UFUK_TAHMIN}`,
      `Kötümser–iyimser aralık, ${UFUK_BANT}`,
      "Her gece doğruluk kaydı; yayımlanan tahmin değiştirilmez",
      "Yüklü üretim verisiyle aylık periyodik kalibrasyon",
      "Varsayılan ve seçilebilir alarm kuralları",
      "Aylık rapor; Excel / JSON dosyası",
      "Roller, iki adımlı doğrulama ve denetim izi",
    ],
    kapsam: [["Tahmin ufku", `${TAHMIN_UFKU_GUN} gün, saatlik`], ["Aralık", `ilk ${BANT_UFKU_GUN} gün`], ["Güncelleme", "sabah ve gün içi"], ["Rapor", "web sayfası, Excel, JSON"]] },
  { kod: "program", etiket: "Önerilen · lisanslı santral", fiyat: "Teklifle", one: true,
    kim: "Üretim programını kendisi bildiren santral sahipleri için: lisanslı ya da iletime bağlı lisanssız.",
    maddeler: [
      `${paketAdi("izleme")} paketinin tamamı`,
      "Seviye seçimi; KGÜP ve EAK dosyası, TPYS'nin saatlik CSV düzenine göre",
      "Dosya sürüm arşivi ve bildirdiğiniz dosyayla kıyas",
      "KGÜP sapma tutarı (KÜPST) ve dengesizlik tutarı (EDT), ayrı ayrı",
      "Mevzuat kuralı kaydı ve piyasa takvimi",
      "Sayaç verisi yükleme; zamanlanmış rapor e-postası",
    ],
    kapsam: [["Program", "bir gün önce, saatlik"], ["Dosya", "KGÜP ve EAK, TPYS CSV"], ["Alarm", ALARM_TAM], ["Kural kaydı", `${KURAL_SICILI_KAYDI} mevzuat kuralı`]] },
  { kod: "kurumsal", etiket: "Birden çok santral", fiyat: "Görüşelim",
    kim: "Birden çok santrali tek kuruluşta izleyen işletme, bakım ve yatırım ekipleri için.",
    maddeler: [
      `${paketAdi("program")} paketinin tamamı`,
      "Santraller tek görünümde: tahmin, sapma ve dengesizlik tutarları",
      "Kuruluşlar arası günlük özet paylaşımı",
      "API erişimi pakete dâhil",
      "Santral ve kullanıcı sayısı kuruluşunuza göre",
    ],
    kapsam: [["Santral", "teklifte yazılır"], ["Kullanıcı", "teklifte yazılır"], ["Roller", "izleyici, editör, yönetici"], ["API", "dâhil"]] },
];

type EkKarti = { ikon: IkonAdi; tur: string; ad: string; metin: readonly string[]; kapsam: readonly (readonly [string, string])[]; hedef: Kapsam };

const EKLER: readonly EkKarti[] = [
  { ikon: "disaAktar", tur: "Eklenti", ad: "API erişimi", hedef: { api: true },
    metin: [
      "Tahmini, üretim programını, gerçekleşen üretimi, alarmları ve aylık raporu API anahtarıyla kendi sisteminize alırsınız. Anahtarı panelden üretir ve iptal edersiniz; her anahtarın kapsamını siz seçersiniz.",
      "Yeni tahmin ve yeni alarm için imzalı olay bildirimi adresinize gönderilir. Bildirim bir kez gönderilir; yeniden deneme yapılmaz.",
    ],
    kapsam: [["Erişim", "anahtar, kapsam seçimli"], ["Hız", "anahtar başına dakikalık sınır"], ["Veri", "tahmin ve hesap çıktısı; ham hava verisi verilmez"], ["Paket", `${paketAdi("kurumsal")} paketinde dâhil`]] },
  { ikon: "finans", tur: "Tek seferlik hizmet", ad: paketAdi("finansman"), hedef: { paket: "finansman" },
    metin: [
      "Uzun dönem yıllık üretim iki değerle hesaplanır: beklenen (P50) ve daha temkinli olan (P90). Belirsizlik kalemleri ayrı ayrı gösterilir.",
      "Sonuç panelde hesaplanır ve panelde okunur; indirilebilir standart belge yoktur. Ön değerlendirme içindir; bağımsız teknik danışman raporunun yerine geçmez.",
    ],
    kapsam: [["Dayanak", "çok yıllı ışınım arşivi"], ["Çıktı", "P50, P90 ve belirsizlik kalemleri"], ["Teslim", "panelde; iş başına teklifle"], ["Abonelik", "gerekmez"]] },
];

/** Karşılaştırma hücresi: true = dâhil, false = dâhil değil, metin = açık değer. */
type Hucre = boolean | string;
type MatrisSatiri = readonly [ad: string, not: string | null, izleme: Hucre, program: Hucre, kurumsal: Hucre];

const ISINIM = "Işınım ölçümüyle";
const TEKLIFTE = "Teklifte yazılır";
const KOSULLU: readonly string[] = ["Eklenti", ISINIM, TEKLIFTE];

const MATRIS: readonly (readonly [grup: string, satirlar: readonly MatrisSatiri[]])[] = [
  ["Tahmin", [
    [`Saatlik tahmin, ${UFUK_TAHMIN}`, null, true, true, true],
    [`Kötümser–iyimser aralık, ${UFUK_BANT}`, null, true, true, true],
    ["Gün içi güncelleme", null, true, true, true],
    ["Aylık periyodik kalibrasyon", "Üretim veriniz yüklüyken denenir; koşullar sağlanmazsa mevcut ayar korunur.", true, true, true],
  ]],
  ["Doğruluk ve izleme", [
    ["Her gece doğruluk kaydı", "Gerçekleşen üretim geldikçe birikir.", true, true, true],
    ["Alarm kuralları", "Piyasa kuralları üretim programı bildiren santralde açılır.", `${ALARM_VARSAYILAN} varsayılan + seçilebilir`, ALARM_TAM, ALARM_TAM],
    ["Performans oranı ve kirlenme göstergesi", "Ölçüm dosyanızda düzlem içi ışınım ölçümü olan santralde hesaplanır.", ISINIM, ISINIM, ISINIM],
    ["Olay kaydı", null, true, true, true],
  ]],
  ["Program", [
    ["Seviye seçimi", null, false, true, true],
    ["KGÜP ve EAK dosyası", "TPYS'nin saatlik CSV düzenine göre; dosyayı piyasa sistemine siz yüklersiniz.", false, true, true],
    ["Sürüm arşivi ve bildirilen dosya kıyası", null, false, true, true],
    ["Gün içi revizyon penceresi", "Panelde gösterilir; revize dosya üretilmez.", false, true, true],
  ]],
  ["Uzlaştırma", [
    ["KÜPST ve EDT hesabı", "Bizim hesabımızdır; resmî uzlaştırma sonucunun yerine geçmez.", false, true, true],
    [`Mevzuat kuralı kaydı, ${KURAL_SICILI_KAYDI} kayıt`, null, false, true, true],
    ["Piyasa takvimi", null, false, true, true],
    ["Sayaç verisi yükleme", null, false, true, true],
  ]],
  ["Rapor ve veri", [
    ["Aylık rapor", "Web sayfası olarak iner.", true, true, true],
    ["Excel / JSON dosyası", null, true, true, true],
    ["Zamanlanmış rapor e-postası", null, false, true, true],
    ["API erişimi", null, "Eklenti", "Eklenti", "Dâhil"],
  ]],
  ["Kuruluş", [
    ["Santral ve kullanıcı sayısı", null, TEKLIFTE, TEKLIFTE, TEKLIFTE],
    ["İzleyici, editör ve yönetici rolleri", null, true, true, true],
    ["İki adımlı doğrulama", null, true, true, true],
    ["Değiştirilemeyen denetim izi", null, true, true, true],
    ["Santraller tek görünümde", "Tahmin, sapma ve dengesizlik tutarları birlikte.", false, false, true],
    ["Kuruluşlar arası günlük özet paylaşımı", null, false, false, true],
  ]],
];

const ADIMLAR: readonly (readonly [string, string])[] = [
  ["Başvuru", "Santralinizi ve ölçeğinizi yazarsınız; kurumsal e-posta adresinize biz döneriz."],
  ["Hesap", "Hesabınızı biz açarız; santral bilgileri sizinle birlikte girilir."],
  ["Veri", "Geçmiş üretim dosyanızı yüklersiniz. Lisanslı santralde gerçekleşen üretim, bir kez eşlenince her gece kayıttan alınır."],
  ["İlk gece", "Tahmin üretilir; gerçekleşen üretim geldikçe doğruluk sonuçlarınız birikir."],
];

const SORULAR: readonly (readonly [string, ReactNode])[] = [
  ["Fiyat neye göre belirlenir?",
   "Abonelik aylıktır; teklif seçtiğiniz pakete, santral sayınıza ve toplam kurulu gücünüze (MW) göre hazırlanır. API erişimi eklenti olarak, finansman ön değerlendirmesi ise iş başına ayrı tekliflendirilir; teklifimiz başvurunuzun ardından kurumsal e-posta adresinize iletilir."],
  ["Panelden satın alabilir miyim?",
   "Hayır. Çevrim içi kayıt ve panel içi ödeme yoktur; abonelik teklif ve sözleşmeyle başlar, hesabınız ekibimizce açılır. Ödeme ve faturalama panel dışında yürütülür."],
  ["Pilotun süresi ve koşulları nedir?",
   "Pilot, sizinle belirlenen santralle başlar; sahada donanım kurulmaz, süre ve koşullar başvurunuzun ardından birlikte belirlenir. Pilot kapsamı saatlik tahmin ve aralık, üretim programı dosyaları, gerçekleşen üretim geldikçe oluşan doğruluk sonuçları ve temel alarm kurallarıdır; sapma ve dengesizlik tutarları, aylık rapor ve API erişimi abonelik paketlerindedir."],
  ["Lisanssız santralim var; hangi paket uygun?",
   <>{paketAdi("izleme")}. Dağıtıma bağlı lisanssız santralde programı görevli tedarik şirketi ya da toplayıcı bildirir; program sapmasının tutarı sizden istenebilir. Bu paket yarının saatlik tahminini, yüklediğiniz üretim verisiyle doğruluk takibini ve düzlem içi ışınım ölçümü olan santralde performans oranı hesabını sağlar. Mahsuplaşma, öz tüketim ve fatura hesabı yapılmaz. İletime bağlıysanız ve programı kendiniz bildiriyorsanız {paketAdi("program")} paketine bakın.</>],
  ["Işınım sensörüm yok; neyi kullanamam?",
   "Performans oranı ve kirlenme göstergesi düzlem içi ışınım ölçümü ister; istek üzerine alınan kapasite testi raporu ise ayrıca hava sıcaklığı ve rüzgâr ölçümü gerektirir. Saatlik tahmin, doğruluk kaydı, program dosyaları, sapma ve dengesizlik tutarları sensörsüz çalışır."],
  ["Birden çok santral için tek program dosyası üretilir mi?",
   <>Hayır. {paketAdi("kurumsal")} paketi santrallerin tahminini, sapmasını ve dengesizlik tutarlarını tek görünümde toplar, ancak program dosyası her santral için ayrı üretilir. Santralleri tek program dosyasında birleştirme ve santral bazlı kullanıcı yetkisi bu pakette yoktur; kuruluşlar arası paylaşım ise yalnız günlük özetlerle sınırlıdır. Ayrıntı <a className="vt-metin-bag" href="/#sss">ana sayfadaki sık sorulan sorularda</a>.</>],
  ["Paketi sonradan değiştirebilir miyim?",
   "Evet. Paket değişikliği, yeni santral ekleme ya da API erişimi eklentisi talebinizi panelde Ayarlar › Aboneliğiniz bölümünden iletirsiniz; yeni kapsam teklifle belirlenir ve ekibimizce tanımlanır."],
  ["Programı piyasa sistemine PVQuant mı iletir?",
   "Hayır. PVQuant saatlik program (KGÜP ve EAK) dosyalarını hazırlar; piyasa sistemine (TPYS) siz yüklersiniz. Gün içi düzeltme önerileri panelde gösterilir, revize dosya üretilmez. Panelde gördüğünüz tutar bizim hesabımızdır; resmî uzlaştırma sonucunun yerine geçmez."],
];

const SECICI_SORULARI = [
  ["program", "Santraliniz üretim programı (KGÜP) bildiriyor mu?", [[true, "Evet"], [false, "Hayır"]]],
  ["cok", "Kaç santral izleyeceksiniz?", [[false, "Bir"], [true, "Birden çok"]]],
  ["api", "Veriyi kendi sisteminize almak istiyor musunuz?", [[true, "Evet"], [false, "Hayır"]]],
] as const;
type SoruKodu = (typeof SECICI_SORULARI)[number][0];

function Hucre({ deger }: { deger: Hucre }) {
  if (deger === true) return <><Onay /><span className="vt-gizli">Dâhil</span></>;
  if (deger === false) return <><span aria-hidden="true">—</span><span className="vt-gizli">Dâhil değil</span></>;
  // yalın tipografik ayrım (renkli hap yok): pakete dâhil olan koyu, koşula ya da ayrı teklife bağlı olan ikincil tonda
  if (deger === "Dâhil") return <span className="vt-matris__dahil">{deger}</span>;
  if (KOSULLU.includes(deger)) return <span className="vt-matris__kosul">{deger}</span>;
  return <>{deger}</>;
}

function KapsamOzeti({ satirlar }: { satirlar: readonly (readonly [string, string])[] }) {
  return (
    <dl className="vt-kapsam">
      {satirlar.map(([ad, deger]) => (
        <div key={ad} className="vt-kapsam__satir"><dt>{ad}</dt><dd>{deger}</dd></div>
      ))}
    </dl>
  );
}

function PaketSecici() {
  const [yanit, setYanit] = useState<Partial<Record<SoruKodu, boolean>>>({});
  const tamam = yanit.program !== undefined && yanit.cok !== undefined && yanit.api !== undefined;
  const oneri = tamam ? paketOner(yanit.program === true, yanit.cok === true, yanit.api === true) : null;
  return (
    <div className="vt-secici">
      <div className="vt-secici__sorular">
        {SECICI_SORULARI.map(([kod, soru, secenekler]) => (
          <fieldset key={kod} className="vt-secici__soru">
            <legend>{soru}</legend>
            <div className="vt-secici__secenekler">
              {secenekler.map(([deger, ad]) => (
                <label key={ad} className="vt-secim">
                  <input className="vt-secim__girdi" type="radio" name={`vt-secici-${kod}`} checked={yanit[kod] === deger}
                    onChange={() => setYanit((y) => ({ ...y, [kod]: deger }))} />
                  <span className="vt-secim__ad">{ad}</span>
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      <div className="vt-secici__sonuc" role="status">
        {oneri === null ? (
          <p className="vt-secici__bos">Üç soruyu yanıtlayın; size uygun paket burada görünür.</p>
        ) : (
          <>
            <p className="vt-secici__ust">Size uygun paket</p>
            <p className="vt-secici__ad">{paketAdi(oneri.paket)}</p>
            <p className="vt-secici__not">
              {oneri.api ? (oneri.apiDahil ? "API erişimi bu pakete dâhildir." : "API erişimi eklentisiyle birlikte.") : "API erişimi sonradan eklenebilir."}
              {" "}Seçiminiz başvuru formuna taşınır; kapsamı teklifte birlikte netleştiririz.
            </p>
            <a className="vt-dugme vt-dugme--ana vt-secici__dugme"
              href={basvuruHedefi({ paket: oneri.paket, api: oneri.api ? true : undefined, tur: yanit.program ? "lisansli" : undefined })}>{CAGRI}<Ok /></a>
          </>
        )}
      </div>
    </div>
  );
}

/** onPanel: üst çubuktaki «Panele giriş» (App.tsx verir). Altbilgiye geçirilmez: oradaki çapalar ana sayfaya gitmeyi sürdürür. */
export function Fiyatlandirma({ onPanel }: { onPanel?: () => void }) {
  useCapaKaydir();
  useEffect(() => {
    const eski = document.title;
    document.title = "PVQuant — Fiyatlandırma";
    return () => { document.title = eski; };
  }, []);
  return (
    <div className="vt">
      <a className="vt-atla" href="#icerik">İçeriğe geç</a>
      <UstCubuk onPanel={onPanel} kip="fiyatlandirma" />
      <BolumCubugu kip="fiyatlandirma" />
      <main id="icerik">
        <section className="vt-sayfa-bas">
          <div className="vt-kap">
            <nav className="vt-kirinti" aria-label="Kırıntı"><a href="/">Ana sayfa</a><span aria-hidden="true">/</span><span aria-current="page">Fiyatlandırma</span></nav>
            <h1 className="vt-h1 vt-h1--sayfa">Paketler ve teklif</h1>
            <p className="vt-giris vt-sayfa-bas__giris">Üç abonelik paketi, bir eklenti ve bir tek seferlik hizmet. Her satır canlıda açık olan bir işi anlatır; koşulu olan satırda koşul yazılıdır. Fiyat pakete, santral sayısına ve kurulu güce göre teklifle belirlenir.</p>
            <div className="vt-eylemler">
              <a className="vt-dugme vt-dugme--ana vt-dugme--buyuk" href={basvuruHedefi()}>{CAGRI}<Ok /></a>
              <a className="vt-dugme vt-dugme--cizgi vt-dugme--buyuk" href="#secici">Hangi paket size uygun?</a>
            </div>
          </div>
        </section>

        <section className="vt-bolum vt-bolum--bej" id="paketler" aria-labelledby="vt-paketler-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2" id="vt-paketler-baslik">Abonelik paketleri</h2>
            <p className="vt-orta vt-bolum__giris">Paketler iç içedir: her paket bir öncekinin tamamını içerir. Abonelik aylıktır.</p>
            <div className="vt-izgara">
              {KARTLAR.map((k) => (
                <article key={k.kod} className={k.one ? "vt-kart vt-kart--beyaz vt-paket vt-paket--one" : "vt-kart vt-kart--beyaz vt-paket"}>
                  <p className="vt-paket__etiket">{k.etiket}</p>
                  <h3 className="vt-paket__ad">{paketAdi(k.kod)}</h3>
                  <p className="vt-paket__kim">{k.kim}</p>
                  <p className="vt-paket__fiyat"><b>{k.fiyat}</b><span>{FIYAT_ESASI}</span></p>
                  <ul className="vt-onay" role="list">{k.maddeler.map((m) => <li key={m}><Onay />{m}</li>)}</ul>
                  <KapsamOzeti satirlar={k.kapsam} />
                  <div className="vt-paket__son">
                    <a className={k.one ? "vt-dugme vt-dugme--ana" : "vt-dugme vt-dugme--cizgi"} href={basvuruHedefi({ paket: k.kod })}
                      aria-label={`${CAGRI}: ${paketAdi(k.kod)}`}>{CAGRI}<Ok /></a>
                  </div>
                </article>
              ))}
            </div>
            <p className="vt-dipnot">Panelde gördüğünüz tutar bizim hesabımızdır; resmî uzlaştırma sonucunun yerine geçmez. Program dosyasını piyasa sistemine siz yüklersiniz. Performans oranı ve kirlenme göstergesi yalnız düzlem içi ışınım ölçümü olan santralde hesaplanır.</p>
          </div>
        </section>

        <section className="vt-bolum" id="ek" aria-labelledby="vt-ek-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2 vt-bolum__baslik" id="vt-ek-baslik">Eklenti ve tek seferlik hizmet</h2>
            <div className="vt-izgara vt-izgara--2">
              {EKLER.map((e) => (
                <article key={e.ad} className="vt-kart vt-ek">
                  <div className="vt-kart__ust">
                    <Ikon ad={e.ikon} sinif="vt-kart__ikon" />
                    <div>
                      <p className="vt-paket__etiket">{e.tur}</p>
                      <h3 className="vt-kart__ad">{e.ad}</h3>
                    </div>
                  </div>
                  {e.metin.map((m) => <p key={m} className="vt-kart__metin">{m}</p>)}
                  <KapsamOzeti satirlar={e.kapsam} />
                  <a className="vt-ok-bag" href={basvuruHedefi(e.hedef)} aria-label={`${CAGRI}: ${e.ad}`}>{CAGRI}<Ok /></a>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="vt-bolum vt-bolum--bej" id="secici" aria-labelledby="vt-secici-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2" id="vt-secici-baslik">Hangi paket size uygun?</h2>
            <p className="vt-orta vt-bolum__giris">Üç soru, tek öneri. Yanıtlarınız yalnız bu sayfada kalır; başvuru formuna siz taşırsınız.</p>
            <PaketSecici />
          </div>
        </section>

        <section className="vt-bolum" id="karsilastirma" aria-labelledby="vt-karsilastirma-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2 vt-bolum__baslik" id="vt-karsilastirma-baslik">Paket karşılaştırması</h2>
            <p className="vt-matris-ipucu">Tablo yana kayar.</p>
            <div className="vt-matris-kap" role="region" aria-labelledby="vt-karsilastirma-baslik" tabIndex={0}>
              <table className="vt-matris">
                <thead>
                  <tr>
                    <th scope="col">Özellik</th>
                    {KARTLAR.map((k) => <th key={k.kod} scope="col" className={k.one ? "vt-matris__one" : undefined}>{paketAdi(k.kod)}</th>)}
                  </tr>
                </thead>
                {MATRIS.map(([grup, satirlar]) => (
                  <tbody key={grup}>
                    <tr className="vt-matris__grup"><th scope="colgroup" colSpan={4}><span className="vt-matris__grup-ad">{grup}</span></th></tr>
                    {satirlar.map(([ad, not, ...hucreler]) => (
                      <tr key={ad}>
                        <th scope="row">{ad}{not && <span className="vt-matris__not">{not}</span>}</th>
                        {hucreler.map((h, i) => <td key={KARTLAR[i].kod} className={KARTLAR[i].one ? "vt-matris__one" : undefined}><Hucre deger={h} /></td>)}
                      </tr>
                    ))}
                  </tbody>
                ))}
                <tfoot>
                  <tr>
                    <th scope="row"><a className="vt-ok-bag" href="#secici">Paket seçiciye dönün</a></th>
                    {KARTLAR.map((k) => (
                      <td key={k.kod} className={k.one ? "vt-matris__one" : undefined}>
                        <span className="vt-matris__esas">{k.fiyat}</span>
                        <a className={k.one ? "vt-dugme vt-dugme--ana" : "vt-dugme vt-dugme--cizgi"} href={basvuruHedefi({ paket: k.kod })}
                          aria-label={`${CAGRI}: ${paketAdi(k.kod)}`}>{CAGRI_KISA}<Ok /></a>
                      </td>
                    ))}
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </section>

        <section className="vt-bolum vt-bolum--bej" id="pilot" aria-labelledby="vt-pilot-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2" id="vt-pilot-baslik">Pilot ve devreye alma</h2>
            <p className="vt-orta vt-bolum__giris">Süreç pilotla başlar: sizinle belirlenen santralde, canlıdaki santral akışıyla. Sahada donanım kurulmaz; mevcut sistemlerinize müdahale edilmez.</p>
            <ol className="vt-izgara vt-izgara--4 vt-adimlar" role="list">
              {ADIMLAR.map(([ad, metin], i) => (
                <li key={ad} className="vt-kart vt-kart--beyaz">
                  <span className="vt-kart__no">{String(i + 1).padStart(2, "0")}</span>
                  <h3 className="vt-kart__ad">{ad}</h3>
                  <p className="vt-kart__metin">{metin}</p>
                </li>
              ))}
            </ol>
            <p className="vt-dipnot">Pilotun kapsamı: saatlik tahmin ve aralık, üretim programı dosyaları, doğruluk sonuçları ve temel alarm kuralları. Sapma ve dengesizlik tutarları, aylık rapor ve API erişimi abonelik paketlerindedir. Pilotun süresi ve koşulları başvurunuzun ardından sizinle belirlenir ve teklifte yazılır.</p>
            <div className="vt-eylemler">
              <a className="vt-dugme vt-dugme--ana vt-dugme--buyuk" href={basvuruHedefi({ paket: "pilot" })} aria-label={`${CAGRI}: ${paketAdi("pilot")}`}>{CAGRI}<Ok /></a>
            </div>
          </div>
        </section>

        <section className="vt-bolum" id="fiyat-sss" aria-labelledby="vt-fiyat-sss-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2 vt-bolum__baslik" id="vt-fiyat-sss-baslik">Fiyatlandırma soruları</h2>
            <div className="vt-sss">
              {SORULAR.map(([soru, cevap]) => (
                <details key={soru} className="vt-sss__oge">
                  <summary>{soru}<Ikon ad="asagi" sinif="vt-sss__ok" /></summary>
                  <p>{cevap}</p>
                </details>
              ))}
            </div>
            <div className="vt-kapanis">
              <h2 className="vt-h3 vt-h3--buyuk">Santralinizi ve ölçeğinizi yazın</h2>
              <p className="vt-orta">Paket önerimizle birlikte teklifimizi kurumsal e-posta adresinize iletelim.</p>
              <div className="vt-eylemler">
                <a className="vt-dugme vt-dugme--ana vt-dugme--buyuk" href={basvuruHedefi()}>{CAGRI}<Ok /></a>
                <a className="vt-dugme vt-dugme--cizgi vt-dugme--buyuk" href="/yontem">Yöntemi okuyun<Ok /></a>
              </div>
            </div>
          </div>
        </section>
      </main>
      <Altbilgi />
    </div>
  );
}
