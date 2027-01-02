import { useEffect, useRef, type ReactNode } from "react";
import type { KotaDurum } from "../../api/types";   // v2.609 (F6-D)
import { HESAP_DURUMU, hizmetDurumu, VERI_DURUMU_ROZET, veriDurumuMetni } from "../../lib/durum";
import { sinifIsareti, type SinifBilgi } from "../../lib/santralSinifi";   // YH-013
import { sayiBicimi } from "../../lib/bicim";

/** v2.85: Intl, sayinin kisa ondalik yazimindan yuvarlar (212.95 -> "213,0");
 *  Python/Streamlit ikili degerden yuvarlar (-> 212,9). Iki panel ayni sayiyi
 *  soylesin diye once toFixed ile ikili degerde yuvarlanir, sonra bicimlenir.
 *  (Serh: tam ikili dugumde — orn. 2.5 — JS yarim-yukari, Python cift-e; olculmus
 *  toplamlarda dogmaz.) */
export const sayiTr = (x: number, ondalik = 0): string =>
  sayiBicimi("tr-TR", { minimumFractionDigits: ondalik, maximumFractionDigits: ondalik })   // 24.10: biçimleyici önbellekten
    .format(Number(x.toFixed(ondalik))).replace(/^-/, "\u2212");   // 15.11 (K-009): görüntüde tipografik eksi; CSV/API'ye dokunmaz

/** v2.310 — null-bilen kardeş: veri yoksa tire, sıfır UYDURULMAZ (anayasa).
 *  Kural: tire yanına birim basılmaz — "— kWh" yanlış, birim yalnız sayı varken çıkar. */
export const sayiTrN = (x: number | null | undefined, ondalik = 0): string =>
  x == null ? "—" : sayiTr(x, ondalik);

/** v2.360 — kurulu güç: 2.4 kWp'lik santral "2 kWp" diye YALAN okunuyordu
 *  (24 Eyl canlı bulgusu). Küçük güçte ondalık korunur, tam sayıda basılmaz. */
export const gucTr = (kwp: number): string =>
  sayiTr(kwp, Number.isInteger(kwp) || kwp >= 100 ? 0 : 1);

/** v2.360 — enerji, santralın ölçeğine göre konuşur: MWh'de "0,0" okunacak
 *  küçük toplamlar kWh'ye düşer (2,4 kWp santralda her şey "0,0 MWh" görünüyordu).
 *  Kural: |kwh| < 10 MWh → kWh (ondalıksız), üstü → MWh (1 ondalık). */
export const enerjiTr = (kwh: number | null | undefined): string => {
  if (kwh == null) return "—";
  return Math.abs(kwh) < 10_000 ? `${sayiTr(kwh, 0)} kWh` : `${sayiTr(kwh / 1000, 1)} MWh`;
};

/** 29.10 dil turu — bilgi simgesi: kısa açıklama fareyle/odakla (title), ekran okuyucuya aria-label; tasarım dili
 *  değişmez (soluk mürekkep, kenar çizgisi). Metin ana görünümde yer kaplamaz. */
export function Bilgi({ metin }: { metin: string }) {
  return <span className="bilgi" role="img" tabIndex={0} aria-label={metin} title={metin}>i</span>;
}

/** 29.10 dil turu — etiket + bilgi simgesi: simge son sözcüğe bağlı kalır (dar KPI'da tek başına alt satıra düşmez). */
export function BilgiliEtiket({ metin, bilgi }: { metin: string; bilgi: string }) {
  const i = metin.lastIndexOf(" ");
  const bas = i > 0 ? metin.slice(0, i + 1) : "", son = i > 0 ? metin.slice(i + 1) : metin;
  return <>{bas}<span style={{ whiteSpace: "nowrap" }}>{son}<Bilgi metin={bilgi} /></span></>;
}

export function Kpi({ etiket, deger, birim, alt, ton, ikinci, bilgi, birincil }:
  { etiket: string; deger: string; birim?: string; alt?: ReactNode;
    /** F2/F1 kabul (02.12.2026): sayfanın karar KPI'sı — ızgarada iki sütun, değer --t-kpi-birincil */
    birincil?: boolean;
    /** 29.10: etiketin yanında bilgi simgesi (kısa açıklama) */
    bilgi?: string;
    ton?: "amber" | "uyari";
    /** 23.10 yedinci tur: aynı karttaki İKİNCİ değer (yarın, standart sapma, veri gecikmiş) kendi etiketiyle ayrı
     *  satırda — «1.914,2 · 1.827,6» gibi iki sayı tek noktalama ile birleştirilmez. */
    ikinci?: { etiket: string; deger: string; birim?: string } }) {
  // v2.124: opsiyonel uyari tonu — negatif iyilesme gibi "dikkat" KPI'lari
  // icin; verilmezse davranis birebir eski hali (geriye uyumlu).
  // v2.264: "uyari" tonu — amber gerçekleşen mürekkebi olduğundan, açık alarm/gecikme gibi
  // dikkat KPI'ları kırmızı --uyari ailesini kullanır.
  // Solargis PDF standardı (26.12.2026): ton, müşteri panelinde 3 px üst durum çizgisidir (dolgu geçişi yok). Değerler jetondan: platform yüzü
  // --kpi-ton-* jetonlarının önceki değerini (yumuşak geçişli dolgu, 1 px çizgi) sabit bloktan okur ve değişmez.
  const st = ton === "amber"
    ? { borderColor: "var(--amber)", borderTopWidth: "var(--kpi-ton-cizgi)", background: "var(--kpi-ton-amber)" }
    : ton === "uyari"
    ? { borderColor: "var(--uyari)", borderTopWidth: "var(--kpi-ton-cizgi)", background: "var(--kpi-ton-uyari)" }
    : undefined;
  return (
    <div className={birincil ? "kpi birincil" : "kpi"} style={st}>
      <div className="kpi-et">{bilgi ? <BilgiliEtiket metin={etiket} bilgi={bilgi} /> : etiket}</div>
      {/* 22.10 tek tasarım sistemi: KPI değeri .kpi-dg (Inter Tight 500, tabular) — mono sınıfı kalktı */}
      <div className="kpi-dg"
           style={ton === "amber" ? { color: "var(--amber-metin)" } : ton === "uyari" ? { color: "var(--uyari-metin)" } : undefined}>
        {/* v2.310: değer kendi içinde BÖLÜNMESİN. Dar ızgarada (1180px pencerede
            KPI kutusu 209px) "27,3 · 26,9" ikiye ayrılıp birinci satırda yalnız
            "27,3 ·" kalıyordu. Kırılma artık yalnız birimden önce olabilir.
            v2.331 (rapor m.10): span'lar arasında BOŞLUK yoktu — tarayıcı
            boşluksuz bitişik inline'ları kıramaz, "0,54MWh" taşıyordu
            (karne ekranında "MWh" kırpılması). Araya gerçek boşluk kondu. */}
        <span style={{ whiteSpace: "nowrap" }}>{deger}</span>{birim && <>{" "}
        <span className="kpi-birim">{birim}</span></>}</div>
      {ikinci && <div className="kpi-ikinci"><span>{ikinci.etiket}</span><b>{ikinci.deger}</b>{ikinci.birim && <small>{ikinci.birim}</small>}</div>}
      {alt && <div className="kpi-br">{alt}</div>}
    </div>
  );
}

/** 23.10 sekizinci tur — tek başlık sistemi (kart seviyesi): ana başlık h3 (Inter Tight 16/600) + ayrı satırda
 *  ikincil alt başlık p.kart-alt (13,5 px, --ikincil). `alt` açıkça verilebilir; verilmezse «Başlık — açıklama»
 *  dizgisi tek yerden bölünür (uzun çizgi yalnız bu ayırıcı anlamında kullanılır; aralıklar kısa çizgi). Alt başlığın
 *  ilk harfi Türkçe kurala göre büyütülür (yalnız sunum). Numara (.kart-no) gerçek sıralamayı taşıyan sayfalarda
 *  (Santralim 1–7) kalır; ayraç CSS ile çizilir, ekran okuyucuya metin olarak gitmez. */
const buyukHarf = (s: string) => s.length ? s[0].toLocaleUpperCase("tr-TR") + s.slice(1) : s;
/** v2.608 (Faz 5 F5-E) — aşamalı açılım: yerleşik details. Alanlar DOM'da kalır (form durumu ve Kaydet etkilenmez), yalnız görünürlük
 *  katlanır; klavyeyle Tab + Enter/Boşluk. `acik` yalnız dışarıdan gelen bir sinyalle (vadesi geçen sensör, hava verisinde kayma) AÇAR, hiç
 *  kapatmaz; kullanıcı kapatabilir. Boş/yükleniyor durumu katlanmaz (çağıran, yalnız içerik varken sarar). Kart düzeyinde `className="ayar-gelismis"`, satır içinde `form-tam`. */
/** G3-C (UAT video U-12, 21.11): kart başlığı sağında 3+ bilgi — tek hap içinde Meta 2–3 satıra kırılıp «yastık» oluyordu. Her bilgi ayrı
 *  .cip; şerit .kart-arac (G1-B: daralır, sarar, en çok %60). Boş/yanlış öğeler atlanır (Meta ile aynı sözleşme). */
export function Cipler({ items, title }: { items: (string | false | null | undefined)[]; title?: string }) {
  const liste = items.filter((x): x is string => typeof x === "string" && x.length > 0);
  if (liste.length === 0) return null;
  return <span className="dugme-sira kart-arac" title={title}>{liste.map((x, i) => <span key={i} className="cip">{x}</span>)}</span>;
}

export function Katla({ ozet, not, acik, className, children }: { ozet: string; not?: string; acik?: boolean; className?: string; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => { if (acik && ref.current) ref.current.open = true; }, [acik]);   // öz inceleme: sinyal yalnız AÇAR; sinyal sönünce (tazeleme) kullanıcının açık bıraktığını kapatmaz
  return (
    <details ref={ref} className={`katla${className ? " " + className : ""}`}>
      <summary><span className="katla-ad">{ozet}</span>{not && <span className="soluk">· {not}</span>}</summary>
      <div className="katla-govde">{children}</div>
    </details>);
}
export function Kart({ baslik, alt, bilgi, no, sag, children, className, ...rest }:
  { baslik?: string; alt?: string; /** UI03 (24.12): uzun açıklama başlığın yanındaki bilgi simgesinde (ipucu + ekran okuyucu etiketi); kart gövdesinde paragraf yer kaplamaz */ bilgi?: string; no?: string; sag?: ReactNode; children: ReactNode; /** T2: ek sınıf (yol-kart gibi); «kart» korunur */ className?: string } & { style?: React.CSSProperties; id?: string }) {
  const [bas, ...kuyruk] = (baslik ?? "").split(" — ");
  const altMetin = alt ?? (kuyruk.length > 0 ? buyukHarf(kuyruk.join(" — ")) : undefined);
  return (
    <section className={className ? `kart ${className}` : "kart"} {...rest}>
      {(baslik || sag) && <div className="kart-bas">
        <div className="kart-baslik">
          <h3>{no && <span className="kart-no" aria-hidden="true">{no}</span>}{bas}{bilgi && <Bilgi metin={bilgi} />}</h3>
          {altMetin && <p className="kart-alt">{altMetin}</p>}
        </div>{sag}</div>}
      {children}
    </section>
  );
}

/** 24.10 — kart gövdesi için boyutlu, hareketsiz yer tutucu (iskelet dili): içerik gelince yükseklik korunur, kayma olmaz.
 *  Portföy geçiş turunda doğdu; açık tema geçiş turunda Doğruluk/Kalibrasyon/Aylık/Tahminler/Hakkında da kullanır (ortak). */
export function YerTutucu({ yukseklik }: { yukseklik: number }) {
  return <div className="iskelet-alan" style={{ minHeight: yukseklik }} role="status" aria-live="polite" aria-label="Yükleniyor"><span className="gorsel-gizli">Yükleniyor…</span></div>;
}

/** 18.11 Finansal etki yükleme düzeltmesi — YAPILI iskelet parçaları: tek gri blok yerine gerçek kalıbın çizgileri (gerçek sütun başlıkları ve
 *  künye etiketleri metin; değerler gri çubuk). Veri, sayı ya da durum söylemez; hareket yok; ekran okuyucuya kapalı (çağıran tek durum satırı taşır). */
export type IskeletSutun = { ad: string; sol?: boolean; tur?: "metin" | "sayi" | "rozet" };
const SOL = { textAlign: "left" as const };
export function IskeletHucre({ tur = "sayi", notlu }: { tur?: IskeletSutun["tur"]; notlu?: boolean }) {
  if (tur === "rozet") return <span className="iskelet-alan iskelet-cubuk rozet-bicimi" />;
  if (tur === "metin") return <>
    <span className="iskelet-alan iskelet-cubuk" style={{ width: "72%" }} />
    {notlu && <div className="hucre-alt"><span className="iskelet-alan iskelet-cubuk" style={{ width: "60%" }} /><span className="iskelet-alan iskelet-cubuk" style={{ width: "34%" }} /></div>}</>;
  return <span className="iskelet-alan iskelet-cubuk" style={{ width: 56 }} />;
}
export function IskeletSatir({ sutunlar, notlu }: { sutunlar: readonly IskeletSutun[]; notlu?: boolean }) {
  return <tr>{sutunlar.map((k, i) => <td key={k.ad} style={k.sol ? SOL : undefined}><IskeletHucre tur={k.tur} notlu={notlu && i === 0} /></td>)}</tr>;
}
/** Gerçek başlık satırı + n gövde satırı (tablo gövdesi satır kalıbı sayfaya özelse çağıran IskeletSatir'ı kendi tbody'sinde dizer). */
export function TabloIskeleti({ sutunlar, satir, notlu, dar }: { sutunlar: readonly IskeletSutun[]; satir: number; notlu?: boolean; dar?: boolean }) {
  return (
    <div className="grafik-kaydir"><table className={`veri sayisal iskelet-tablo${dar ? " dar" : ""}`} aria-hidden="true">
      <thead><tr>{sutunlar.map((k) => <th key={k.ad} style={k.sol ? SOL : undefined}>{k.ad}</th>)}</tr></thead>
      <tbody>{Array.from({ length: satir }, (_, i) => <IskeletSatir key={i} sutunlar={sutunlar} notlu={notlu} />)}</tbody>
    </table></div>);
}
/** Künye iskeleti: gerçek etiketler (yalnız her sonuçta bulunan satırlar; veriye bağlı etiket null → çubuk), değer + not çubuğu (notSatir 2: iki satırlık not). */
export function KunyeIskeleti({ etiketler, notSatir = 1 }: { etiketler: readonly (string | null)[]; notSatir?: 1 | 2 }) {
  return <dl className="kunye iskelet-kunye" aria-hidden="true">{etiketler.map((e, i) => <div key={e ?? i}><dt>{e ?? <span className="iskelet-alan iskelet-cubuk" style={{ width: "60%" }} />}</dt><dd><span className="iskelet-alan iskelet-cubuk" style={{ width: "46%" }} /><span className="iskelet-alan iskelet-cubuk" style={{ width: "70%", height: notSatir === 2 ? 26 : undefined }} /></dd></div>)}</dl>;
}
/** KPI iskeleti: gerçek etiket (+ bilgi simgesi) ve gerçek oranlar (ÖLÇÜLDÜ: değer 35, ikinci değer satırı 37, alt satır 20 px) — değer, isteğe bağlı
 *  ikinci değer ve alt satır(lar) çubuk. Etiket veriye bağlıysa verilmez → çubuk. */
export function KpiIskeleti({ etiket, bilgi, ton, ikinci, alt = 2 }: { etiket?: string; bilgi?: string; ton?: "amber"; ikinci?: boolean; alt?: 0 | 1 | 2 }) {
  return (
    <div className="kpi" style={ton === "amber" ? { borderColor: "var(--amber)", borderTopWidth: "var(--kpi-ton-cizgi)", background: "var(--kpi-ton-amber)" } : undefined}>
      <div className="kpi-et">{etiket ? (bilgi ? <BilgiliEtiket metin={etiket} bilgi={bilgi} /> : etiket) : <span className="iskelet-alan iskelet-cubuk" style={{ width: "62%" }} aria-hidden="true" />}</div>
      <div className="kpi-dg" aria-hidden="true"><span className="iskelet-alan iskelet-cubuk" style={{ width: "58%", height: 30 }} /></div>
      {ikinci && <div className="kpi-ikinci" aria-hidden="true"><span className="iskelet-alan iskelet-cubuk" style={{ width: "44%", height: 18 }} /></div>}
      {alt > 0 && <div className="kpi-br" aria-hidden="true"><span className="iskelet-alan iskelet-cubuk" style={{ width: "86%" }} />{alt > 1 && <span className="iskelet-alan iskelet-cubuk" style={{ width: "54%" }} />}</div>}
    </div>
  );
}
/** Grafik alanı iskeleti: gerçek grafik yüksekliğinde boş alan (çizim gelince yer değişmez); ekran okuyucuya kapalı. */
export function GrafikIskeleti({ yukseklik }: { yukseklik: number }) {
  return <div className="iskelet-alan" style={{ height: yukseklik }} aria-hidden="true" />;
}
/** Not listesi iskeleti: satır başına (rozet +) iki metin çubuğu. */
export function ListeIskeleti({ satir, rozetli }: { satir: number; rozetli?: boolean }) {
  return <ul className="not-listesi iskelet-liste" aria-hidden="true">{Array.from({ length: satir }, (_, i) => <li key={i}>{rozetli && <span className="iskelet-alan iskelet-cubuk rozet-bicimi" />}<div className="iskelet-govde"><span className="iskelet-alan iskelet-cubuk" style={{ width: i % 2 ? "64%" : "88%" }} /><span className="iskelet-alan iskelet-cubuk" style={{ width: i % 2 ? "40%" : "52%" }} /></div></li>)}</ul>;
}
/** Düz metin satırları (boş durum / kısa açıklama kalıbı). */
export function MetinIskeleti({ satir }: { satir: number }) {
  return <div className="iskelet-govde" aria-hidden="true">{Array.from({ length: satir }, (_, i) => <span key={i} className="iskelet-alan iskelet-cubuk" style={{ width: ["58%", "92%", "76%", "84%"][i % 4] }} />)}</div>;
}
/** 28 px satırlar (KGÜP ile aynı kalıp; .iskelet-satirlar) — tablo/veri satırı gelecek yer. */
export function SatirlarIskeleti({ satir }: { satir: number }) {
  return <div className="iskelet-satirlar" aria-hidden="true">{Array.from({ length: satir }, (_, i) => <span key={i} className="iskelet-alan" />)}</div>;
}

/** 24.10 performans turu — sayfa iskeleti: veri gelene dek «Yükleniyor…» tek satırı yerine sayfanın kaba kalıbı
 *  (başlık, KPI sırası, kart). Boyut korunur → içerik gelince sıçrama küçülür; hareket yok (reduced-motion dostu).
 *  Sayı/veri göstermez — yalnız yer tutucu. */
export function SayfaIskeleti({ kpi = 4, kart = 2, bas = true }: { kpi?: number; kart?: number; /** 18.11: gerçek <Sayfa baslik> içindeyse başlık çubuğu çizilmez */ bas?: boolean }) {
  return (
    <div className="iskelet" role="status" aria-live="polite" aria-label="Yükleniyor">
      {bas && <div className="iskelet-bas"><span className="iskelet-h1" /><span className="iskelet-alt" /></div>}
      {kpi > 0 && <div className="iskelet-kpi" style={{ gridTemplateColumns: `repeat(${kpi}, minmax(0, 1fr))` }}>
        {Array.from({ length: kpi }, (_, i) => <span key={i} />)}</div>}
      {Array.from({ length: kart }, (_, i) => <div key={i} className="iskelet-kart" />)}
      <span className="gorsel-gizli">Yükleniyor…</span>
    </div>
  );
}

export function Sayfa({ baslik, alt, sag, children }:
  { baslik: string; alt?: string; sag?: ReactNode; children: ReactNode }) {
  return (
    <>
      <div className="sayfa-bas">   {/* 26.10 denetim-2: ≤560'ta sarar; 07.12 Paket 3: yerleşim kuralları index.css .sayfa-bas (aynı değerler) */}
        <div>
          {/* 22.10: boyut CSS'ten (h1 = --t-baslik 26 px); açıklama 14 px gövde */}
          <h1>{baslik}</h1>
          {alt && <p className="sayfa-alt">{alt}</p>}   {/* 07.12 Paket 3: renk/boşluk/satır yüksekliği (1,45) index.css .sayfa-alt */}
        </div>
        {sag}
      </div>
      {children}
    </>
  );
}

/** v2.315: "cizgi" varyantı eklendi (beklenti imleci gibi düz çizgi örnekleri) ve
 *  bileşen ilk kez gerçekten kullanılıyor (Cubuklar) — bugüne dek ölü koddu. */
export function Lejant({ ogeler }: { ogeler: { renk: string; ad: string; kesik?: boolean; cizgi?: boolean }[] }) {
  return (
    <div className="lejant">
      {ogeler.map((o) => (
        <span key={o.ad}>
          {o.kesik
            ? <span style={{ width: 14, borderTop: `2px dashed ${o.renk}` }} />
            : o.cizgi
              ? <span style={{ width: 14, borderTop: `2.4px solid ${o.renk}` }} />
              : <span className="nokta" style={{ background: o.renk }} />}
          {o.ad}
        </span>
      ))}
    </div>
  );
}

/* v2.226 — ISI RAMPASI (F "Panel Cami", v2.215 duraklari): Santralim'in
 * parmak-izi matrisiyle Aylik'in yil×ay matrisi AYNI dili konussun diye
 * ortaklandi. Acikta gok→amber, koyuda gece laciverti→filiz→amber
 * (parlaklik degerle buyur). t: 0..1 normalize deger. */
export function isiTonu(t: number, koyu: boolean): string {
  // v2.365: NaN ZIRHI — tum hucreler esitken (hi===lo) oran NaN geliyordu;
  // Math.floor(NaN) -> durak[NaN] undefined -> .map cokusu TUM SAYFAYI
  // karartiyordu (25 Eyl canli, Format Lab tek hucreli matris). Renk
  // fonksiyonu hicbir girdiyle patlamaz: sonlu degilse orta ton.
  if (!Number.isFinite(t)) t = 0.5;
  // Solargis PDF standardı (26.12.2026): rampa PDF'in ısı tablosundan ölçüldü (Tablo 7.3 / 7.5): gri-yeşil → sarı → turuncu → mercan
  // (index.css --isi-1 … --isi-5 ile aynı değerler). İki temada aynı opak rampa; hücre metni her basamakta siyah (en düşük kontrast 6,6 : 1).
  void koyu;
  const durak: [number, number, number][] = [[188, 206, 193], [253, 225, 156], [255, 190, 140], [242, 144, 109], [231, 105, 93]];
  const k = Math.min(0.999, Math.max(0, t)) * (durak.length - 1);
  const i = Math.floor(k), f = k - i;
  return "rgb(" + durak[i].map((a, c) =>
    Math.round(a + (durak[i + 1][c] - a) * f)).join(",") + ")";
}

/** Hucre metni murekkebi — 0,001 adimli rampa taramasiyla OLCULDU (v2.313):
 *  koyu yuzde eski cift (#F4F8FD/#14100A, esik 0,55) en kotu hucrede 2,67:1
 *  veriyordu ve o ciftle HICBIR esik 4,5'i gecmiyor (en iyi 4,23 @ 0,705) —
 *  uc murekkep + esik 0,698 ile min 4,61. Acik yuzde koyu murekkep #000000'a
 *  cekilince min 4,47 -> 4,96 (esik 0,62 degismedi). */
export function isiMetni(t: number, koyu: boolean): string {
  void t; void koyu;   // Solargis PDF standardı: rampanın her basamağında siyah metin okunur (≥ 6,6 : 1); eşik gerekmez
  return "var(--isi-metin)";
}

/** v2.605 (F4-K): veri tazeliği rozeti — ortak kalite sözlüğü (API `tazelik_durumu`: {kod, nitelik, etiket, yas_saat}); sayı uydurulmaz,
 *  sözlük yoksa «—». Ton: taze → marka, gecikmiş → uyarı, eksik → nötr (amber yalnız gerçekleşen üretim). */
export type VeriDurumuBilgi = { kod: "taze" | "gecikmis" | "gelecek" | "eksik" | string; nitelik?: string; etiket: string; yas_saat?: number | null; bugun_olcum?: boolean | null };
/** YH-011: `kaynak` (özetin `saglik.olcum_kaynagi`) verilirse «bugün ölçüm yok» rozetinin açıklamasına kaynağın ritim notu eklenir. */
export function VeriDurumu({ d, kucuk = true, sonIso, kaynak }: { d?: VeriDurumuBilgi | null; kucuk?: boolean; sonIso?: string | null; kaynak?: { kaynak_ritim?: string | null } | null }) {
  if (!d) return <span className="bos">—</span>;
  const m = veriDurumuMetni(d, sonIso, undefined, kaynak);   // Paket 6 (F-14/F-15): sınıf, metin ve açıklama tek sözlükten (lib/durum); gelecek tarihli ölçüm olumlu görünmez
  return <span className={`rozet ${VERI_DURUMU_ROZET[m.tur]}${kucuk ? " rozet-kucuk" : ""}`} title={m.aciklama}>{m.etiket}</span>;
}

/** v2.605 (F4-K): hesap durumu rozeti — sözlük `lib/durum.ts` (tam | kismi | senaryo | hesaplanamadi). */
/** v2.608 (Faz 5): hizmet durumu rozeti — kod uçtan (durum_sozlugu), sözcük ve sınıf `lib/durum.ts` HIZMET_DURUMU; müşteri ve platform paneli aynı bileşen. */
export function HizmetDurumu({ durum, etiket, title, kucuk = false }: { durum: string; etiket?: string; title?: string; kucuk?: boolean }) {
  const d = hizmetDurumu(durum);
  return <span className={`rozet ${d.sinif}${kucuk ? " rozet-kucuk" : ""}`} title={title}>{etiket ?? d.etiket}</span>;
}

/** v2.609 (Faz 6 F6-B/D) — kota rozeti (müşteri + platform tek parça): hüküm ve sözcük UÇTAN (yetki_service.kota_durumu); arayüz oran hesaplamaz.
 *  sınırsız/ölçülmüyor soluk, dikkat ve dolu (tam sınır) uyarı ailesi (G3-B: amber yalnız gerçekleşen), aşıldı uyarı; kaynak «ezme» ise sözleşme işareti. Uyarı kipi: kısıt yok, yalnız rozet. */
export function KotaRozet({ k }: { k: KotaDurum }) {
  const ondalik = k.birim === "MW" ? 1 : 0;
  const deger = k.kullanim == null ? "—" : sayiTr(k.kullanim, ondalik);
  const baslik = [k.ad, k.not_, k.kaynak === "ezme" ? "sözleşmeyle ezilmiş limit" : null].filter(Boolean).join(" · ");
  if (k.durum === "sinirsiz" || k.durum === "olculmuyor") return <span className="soluk" title={`${baslik} · ${k.etiket}`}>{deger}{k.durum === "olculmuyor" ? "" : <span className="birim"> / ∞</span>}</span>;
  const sinif = k.durum === "asildi" ? "rozet-uyari" : k.durum === "dikkat" || k.durum === "dolu" ? "rozet-uyari plat-rozet-sari" : "rozet-notr";   // dolu = sınırda, aşılmadı
  return <span className={`rozet ${sinif}`} title={`${baslik} · ${k.etiket}${k.durum === "asildi" ? " (uyarı; kısıt yok)" : ""}`}>{deger} / {sayiTr(k.limit ?? 0, ondalik)}{k.kaynak === "ezme" ? "*" : ""}</span>;
}

export function HesapDurumu({ d, kucuk = true }: { d?: string | null; kucuk?: boolean }) {
  if (!d) return null;
  const h = HESAP_DURUMU[d] ?? { etiket: d, sinif: "rozet-notr", aciklama: "" };
  return <span className={`rozet ${h.sinif}${kucuk ? " rozet-kucuk" : ""}`} title={h.aciklama}>{h.etiket}</span>;
}

/** YH-013 (27.12.2026): santral sınıfı İŞARET SATIRI — Genel bakış ve Finansal etki'de, sınıfı operasyonel olmayan ya da girilmemiş santralde
 *  tek satır: rozet + sunucunun işaret cümlesi. İşaret yoksa hiçbir şey çizilmez. Sözcükler ve tutarlar değişmez; bu yalnız bir nottur. */
export function SinifIsaretSatiri({ sinif }: { sinif?: SinifBilgi | null }) {
  const i = sinifIsareti(sinif);
  if (!i) return null;
  return <p className="form-not sinif-isaret" role="note" style={{ margin: "0 0 12px" }}><span className="rozet rozet-kucuk rozet-notr">{i.rozet}</span>{" "}{i.aciklama}.</p>;
}
