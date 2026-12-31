import { useEffect, useRef, useState } from "react";
import { useGecildi } from "./useGecildi";
import { UFUK_TAHMIN, UFUK_BANT } from "./ufuk";
import { GunesLogo } from "./GunesLogo";
import { Ikon, Ok, type IkonAdi } from "./Ikon";
import { CAGRI, CAGRI_KISA } from "./eylem";

declare global {
  interface Window {
    /** Kabuk «Menü»sünün React gelmeden önceki son durumu (vite.config «pvq-vitrin-kabugu» satır içi betiği). */
    __pvqMenu?: boolean;
  }
}

type Yaprak = { ad: string; aciklama: string; hedef: string; ikon: IkonAdi };
type Grup = { ad: string; ogeler: readonly Yaprak[] };
type Panel = { ad: string; alt: readonly [string, string]; gruplar: readonly Grup[] };

/** Açılır menü içeriği (dürüst bağlantı kuralı): her yaprak bugün var olan bir yüzeye bağlanır; var olmayan sayfaya bağ
 *  verilmez. Yalnız canlıda açık olan tek santral akışı anılır. */
const PANELLER: readonly Panel[] = [
  {
    ad: "Ürün", alt: ["Ürün modüllerinin tamamı", "#urun"], gruplar: [
      { ad: "Modüller", ogeler: [
        { ad: "Saatlik tahmin ve aralık", aciklama: `Her saat için tahmin ${UFUK_TAHMIN}; kötümser–iyimser aralık ${UFUK_BANT}`, hedef: "#urun", ikon: "tahmin" },
        { ad: "Üretim programı (KGÜP)", aciklama: "Program ve en yüksek güç (EAK) için saatlik dosya", hedef: "#urun", ikon: "program" },
        { ad: "Sapma ve dengesizlik", aciklama: "Programdan sapma (KÜPST) ve dengesizlik (EDT), ayrı ayrı", hedef: "/yontem#para", ikon: "uzlastirma" },
        { ad: "Aylık rapor ve veri dosyaları", aciklama: "Aylık rapor; saatlik veriler Excel ya da JSON dosyası", hedef: "#urun", ikon: "rapor" },
      ] },
      { ad: "Güven katmanı", ogeler: [
        { ad: "Doğruluk nasıl ölçülür", aciklama: "Her gece aynı kural; yayımlanan tahmin değiştirilmez", hedef: "#dogruluk", ikon: "kayit" },
        { ad: "Santrale özel ayar", aciklama: "Üretim veriniz güncel kaldıkça her ay yeni ayar denenir", hedef: "#neden", ikon: "kalibrasyon" },
        { ad: "Alarm kuralları", aciklama: "Verinizi ve tahminin hatasını her gün denetler", hedef: "#neden", ikon: "alarm" },
        { ad: "Veri güvenliği ve KVKK", aciklama: "Yalıtım, denetim izi, dışa aktarım ve saklama çerçevesi", hedef: "/yontem#kvkk", ikon: "veri" },
      ] },
    ],
  },
  {
    ad: "Kullanım alanları", alt: ["Kullanım alanlarının tamamı", "#kullanim"], gruplar: [
      { ad: "İşe göre", ogeler: [
        { ad: "Program bildirimi", aciklama: "KGÜP ve EAK dosyaları son bildirim saatinden önce hazır", hedef: "#kullanim", ikon: "teslim" },
        { ad: "Program seviyesi", aciklama: "Seviyeyi kötümser–iyimser aralıktan siz seçersiniz", hedef: "#kullanim", ikon: "seviye" },
        { ad: "Günlük izleme", aciklama: "Sabah, açık alarmlar ve son ölçülen günün sonucu hazır", hedef: "#kullanim", ikon: "nobet" },
        { ad: "Finansman ön değerlendirmesi", aciklama: "Uzun dönem P50 / P90 üretim, belirsizlik kalemleriyle", hedef: "#kullanim", ikon: "finans" },
      ] },
      { ad: "Santral türüne göre", ogeler: [
        { ad: "Lisanslı GES", aciklama: "Program, sapma ve dengesizlik tutarları tek panelde", hedef: "#kullanim", ikon: "lisansli" },
        { ad: "Lisanssız GES", aciklama: "Yarının saatlik tahmini, gerçekleşenle karşılaştırma", hedef: "#kullanim", ikon: "lisanssiz" },
      ] },
    ],
  },
  {
    ad: "Fiyatlandırma", alt: ["Paketlerin tamamı", "/fiyatlandirma"], gruplar: [
      { ad: "Abonelik paketleri", ogeler: [
        { ad: "İzleme ve Tahmin", aciklama: `Saatlik tahmin ${UFUK_TAHMIN}, gece doğruluk kaydı, alarm kuralları`, hedef: "/fiyatlandirma#paketler", ikon: "tahmin" },
        { ad: "Program ve Uzlaştırma", aciklama: "KGÜP ve EAK dosyası; sapma ve dengesizlik tutarları", hedef: "/fiyatlandirma#paketler", ikon: "program" },
        { ad: "Çoklu Santral ve Kurumsal", aciklama: "Santraller tek görünümde; roller ve denetim izi", hedef: "/fiyatlandirma#paketler", ikon: "kayit" },
      ] },
      { ad: "Eklenti ve hizmetler", ogeler: [
        { ad: "Pilot", aciklama: "Sizinle belirlenen santralde, canlıdaki santral akışıyla", hedef: "/fiyatlandirma#pilot", ikon: "teslim" },
        { ad: "API erişimi", aciklama: "Tahmin, program ve gerçekleşen üretim anahtarla sisteminize", hedef: "/fiyatlandirma#ek", ikon: "disaAktar" },
        { ad: "Finansman ön değerlendirmesi", aciklama: "Uzun dönem P50 / P90 üretim; tek seferlik hizmet", hedef: "/fiyatlandirma#ek", ikon: "finans" },
      ] },
    ],
  },
] as const;

/** Sayfa kipi: çapaların ve «şimdiki sayfa» işaretinin hangi sayfaya göre kurulacağını söyler. */
export type Kip = "ana" | "yontem" | "fiyatlandirma";
const KIP_YOLU: Record<Kip, string> = { ana: "/", yontem: "/yontem", fiyatlandirma: "/fiyatlandirma" };

/** Üst çubuk sırası: üç açılır + üç düz bağlantı. */
const SIRA: readonly (Panel | readonly [string, string])[] = [
  PANELLER[0], PANELLER[1], PANELLER[2], ["Türkiye piyasası", "/yontem#para"], ["Yöntem", "/yontem"], ["SSS", "#sss"],
];

const CEKMECE = [
  ["Genel bakış", "#nedir"],
  ["Ürün modülleri", "#urun"],
  ["Neden PVQuant", "#neden"],
  ["Kullanım alanları", "#kullanim"],
  ["Doğruluk", "#dogruluk"],
  ["Fiyatlandırma", "/fiyatlandirma"],
  ["Türkiye piyasası", "/yontem#para"],
  ["Yöntem", "/yontem"],
  ["SSS", "#sss"],
] as const;

/** Üst çubuk (29.12.2026 Solargis katmanı): bej, 66 px, altında 1 px çizgi; solda logo, ortada menü, sağda giriş bağlantısı
 *  ve birincil çağrı. ≥ 1024 px: açılır menü tam genişlik beyaz panel olarak çubuğun altına iner (Esc, dış tık ve ikinci tık
 *  kapatır; tek panel açık kalır; sayfa hafif kararır). < 1024 px: çubuk üstte yapışık kalır, «Menü» tam ekran çekmeceyi açar.
 *  kip="yontem" | "fiyatlandirma": çapalar ana sayfaya (/#…) gider (kipe bakılır, onPanel'e değil). /yontem'de onPanel yoktur
 *  («Ana sayfa» bağlantısı); /fiyatlandirma'da App.tsx onPanel verir («Panele giriş», 30.12.2026). */
export function UstCubuk({ onPanel, kip }: { onPanel?: () => void; kip: Kip }) {
  // mobil çekmece; kabukta React gelmeden «Menü»ye basıldıysa açık başlar. Kabuk derlemede Node'da çizilir: window yok
  const [acik, setAcik] = useState(() => typeof window !== "undefined" && window.__pvqMenu === true);
  const [panel, setPanel] = useState<string | null>(null); // açık panel adı
  const dugme = useRef<HTMLButtonElement>(null);
  const cekmece = useRef<HTMLDivElement>(null);
  const navKutu = useRef<HTMLElement>(null);
  const panelDugmeleri = useRef(new Map<string, HTMLButtonElement>());
  const adres = (hedef: string) => (kip !== "ana" && hedef.startsWith("#") ? `/${hedef}` : hedef);
  const simdiki = (hedef: string) => (kip !== "ana" && hedef === KIP_YOLU[kip] ? "page" : undefined);

  // kabuk durumu sayfa başına bir kez: vitrin sonradan yeniden takılırsa (giriş → çıkış) çekmece kapalı başlar
  useEffect(() => { delete window.__pvqMenu; }, []);

  useEffect(() => {                                      // açılır panel: Esc, menü dışı tık/odak, çapa, kırılım
    if (panel === null) return;
    const disinda = (hedef: EventTarget | null) =>
      navKutu.current !== null && !navKutu.current.contains(hedef as Node);
    const tus = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      panelDugmeleri.current.get(panel)?.focus();
      setPanel(null);
    };
    // örtüye inen basış paneli burada kapatmaz: örtü tıklama anına kadar yerinde kalıp tıkı kendisi yutar ve kapatır
    // (dokunmatikte basışta kalkarsa tık alttaki sayfaya düşüyordu — v2.458, iPad ölçümü)
    const tik = (e: PointerEvent) => {
      if (e.target instanceof Element && e.target.closest(".vt-mega-ortu")) return;
      if (disinda(e.target)) setPanel(null);
    };
    const odak = (e: FocusEvent) => { if (disinda(e.target)) setPanel(null); };
    const kapat = () => setPanel(null);
    const genislik = () => { if (window.innerWidth < 1024) setPanel(null); };
    document.addEventListener("keydown", tus);
    document.addEventListener("pointerdown", tik);
    document.addEventListener("focusin", odak);
    window.addEventListener("hashchange", kapat);
    window.addEventListener("resize", genislik);
    return () => {
      document.removeEventListener("keydown", tus);
      document.removeEventListener("pointerdown", tik);
      document.removeEventListener("focusin", odak);
      window.removeEventListener("hashchange", kapat);
      window.removeEventListener("resize", genislik);
    };
  }, [panel]);

  useEffect(() => {
    // mobil çekmece: kaydırma kilidi + odak döngüsü
    if (!acik) return;
    const kok = document.documentElement;
    const oncekiTasma = kok.style.overflow;
    const oncekiDolgu = kok.style.paddingRight;
    // klasik kaydırma çubuğunda (Windows, fareli macOS; dar pencere) kilit çubuğu kaldırınca içerik ~15 px genişliyordu.
    // Çubuğun yeri html dolgusuyla tutulur. Dokunmatikte çubuk kaplama: fark 0, hiçbir şey eklenmez.
    const cubuk = window.innerWidth - kok.clientWidth;
    kok.style.overflow = "hidden";
    if (cubuk > 0) kok.style.paddingRight = `${cubuk}px`;
    const arkaPlan = Array.from(document.querySelectorAll<HTMLElement>("main, footer, .vt-atla"));
    arkaPlan.forEach((e) => { e.inert = true; });              // çekmece açıkken Tab arkaya geçmez
    const odaklar = () => [dugme.current, ...Array.from(cekmece.current?.querySelectorAll<HTMLElement>("a, button") ?? [])]
      .filter((e): e is HTMLElement => e !== null);
    odaklar()[1]?.focus();
    const tus = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); setAcik(false); dugme.current?.focus(); return; }
      if (e.key !== "Tab") return;
      const liste = odaklar();
      const ilk = liste[0];
      const son = liste[liste.length - 1];
      if (e.shiftKey && document.activeElement === ilk) { e.preventDefault(); son.focus(); }
      else if (!e.shiftKey && document.activeElement === son) { e.preventDefault(); ilk.focus(); }
    };
    const genislik = () => { if (window.innerWidth >= 1024) setAcik(false); };
    const kapat = () => setAcik(false);                        // çekmece çapası tıklanınca çekmece kapanır
    document.addEventListener("keydown", tus);
    window.addEventListener("resize", genislik);
    window.addEventListener("hashchange", kapat);
    return () => {
      document.removeEventListener("keydown", tus);
      window.removeEventListener("resize", genislik);
      window.removeEventListener("hashchange", kapat);
      kok.style.overflow = oncekiTasma;
      kok.style.paddingRight = oncekiDolgu;
      arkaPlan.forEach((e) => { e.inert = false; });
    };
  }, [acik]);

  // ilk bölüm geçilince çubuk yukarı çekilir, yerini bölüm şeridi alır (BolumCubugu); açık panel o anda kapanır
  const cekik = useGecildi() && !acik;
  useEffect(() => { if (cekik) setPanel(null); }, [cekik]);

  return (
    <header className="vt-ust" inert={cekik}>
      {panel !== null && <div className="vt-mega-ortu" aria-hidden="true" onClick={() => setPanel(null)} />}
      <div className="vt-kap vt-ust__ic">
        <a className="vt-logo" href="/"><GunesLogo />PVQuant</a>
        <nav className="vt-nav" aria-label="Ana menü" ref={navKutu}>
          {SIRA.map((oge) =>
            Array.isArray(oge) ? (
              <a key={oge[0]} className="vt-nav__bag" href={adres(oge[1])} aria-current={simdiki(oge[1])}>{oge[0]}</a>
            ) : (
              <div key={(oge as Panel).ad} className="vt-nav__oge">
                <button type="button" className="vt-nav__bag vt-nav__acilir" aria-expanded={panel === (oge as Panel).ad}
                  aria-controls={`vt-mega-${(oge as Panel).ad.replace(/\s+/g, "-")}`}
                  ref={(el) => { if (el) panelDugmeleri.current.set((oge as Panel).ad, el); }}
                  onClick={() => setPanel((p) => (p === (oge as Panel).ad ? null : (oge as Panel).ad))}>
                  {(oge as Panel).ad}<Ikon ad="asagi" sinif="vt-nav__ok" />
                </button>
                {panel === (oge as Panel).ad && (
                  <MegaPanel panel={oge as Panel} adres={adres} kapat={() => setPanel(null)} />
                )}
              </div>
            ),
          )}
        </nav>
        <div className="vt-ust__eylem">
          {onPanel
            ? <button type="button" className="vt-nav__bag vt-ust__giris" onClick={onPanel}>Panele giriş</button>
            : <a className="vt-nav__bag vt-ust__giris" href="/">Ana sayfa</a>}
          {/* çekmeceyi kendisi kapatır: adres zaten #basla ise hashchange gelmez */}
          <a className="vt-dugme vt-dugme--ana vt-cagri" href={adres("#basla")} onClick={() => setAcik(false)}><span className="vt-cagri__uzun">{CAGRI}</span><span className="vt-cagri__kisa">{CAGRI_KISA}</span></a>
          <button type="button" ref={dugme} className="vt-dugme vt-dugme--cizgi vt-menu-dugme"
            aria-expanded={acik} aria-controls="vt-cekmece" onClick={() => setAcik((a) => !a)}>
            {acik ? "Kapat" : "Menü"}
          </button>
        </div>
      </div>
      <div className="vt-cekmece" id="vt-cekmece" ref={cekmece} hidden={!acik}>
        <nav aria-label="Ana menü (mobil)">
          {CEKMECE.map(([ad, hedef]) => (
            <a key={hedef} className="vt-cekmece__bag" href={adres(hedef)} aria-current={simdiki(hedef)}
              onClick={() => setAcik(false)}>{ad}</a>
          ))}
        </nav>
        <div className="vt-cekmece__alt">
          {onPanel
            ? <button type="button" className="vt-dugme vt-dugme--cizgi vt-dugme--buyuk" onClick={() => { setAcik(false); onPanel(); }}>Panele giriş</button>
            : <a className="vt-dugme vt-dugme--cizgi vt-dugme--buyuk" href="/">Ana sayfa</a>}
        </div>
      </div>
    </header>
  );
}

function MegaPanel({ panel, adres, kapat }: { panel: Panel; adres: (hedef: string) => string; kapat: () => void }) {
  return (
    <div className="vt-mega" id={`vt-mega-${panel.ad.replace(/\s+/g, "-")}`} role="region" aria-label={`${panel.ad} menüsü`}>
      <div className="vt-kap vt-mega__ic">
        {panel.gruplar.map((grup) => (
          <div key={grup.ad} className="vt-mega__grup">
            <p className="vt-mega__grup-ad">{grup.ad}</p>
            {grup.ogeler.map((oge) => (
              <a key={oge.ad} className="vt-mega__oge" href={adres(oge.hedef)} onClick={kapat}>
                <Ikon ad={oge.ikon} sinif="vt-mega__ikon" />
                <span className="vt-mega__metin"><b>{oge.ad}</b><span>{oge.aciklama}</span></span>
              </a>
            ))}
          </div>
        ))}
        <a className="vt-ok-bag vt-mega__alt" href={adres(panel.alt[1])} onClick={kapat}>{panel.alt[0]}<Ok /></a>
      </div>
    </div>
  );
}
