/** UI03 (24.12.2026) — Santralim 4 sekmeli kokpitin SUNUM bileşenleri. Durum ve ağ yok: veri ve olaylar Santralim.tsx'ten gelir; hesap
 *  kokpitHesap.ts'te. Renk, boşluk ve yazı yalnız index.css jetonlarından (santralim.css); gölge, cam ve gradyan yok.
 *  Bu dosya stil içe aktarmaz (Node'da sunucu tarafı çizimle sınanır: test/panel/ui03-santralim-4-sekme.test.ts). */
import { useRef, type CSSProperties, type ReactNode } from "react";
import type { SaatAyMatrisi } from "../../api/types";
import { zamanTr } from "../../lib/bicim";
import { Bilgi, sayiTr } from "../sayfalar/parcalar";
import { ISI_KIPLERI, SEKMELER, gecikmeMetni, isiDegeri, isiGunDegeri, sekmeTus, type DefterSatiri, type IsiKipi, type ProfilDenetimi, type SantralSekme } from "./kokpitHesap";

/** Sekme şeridi (emsal: Finansal etki ve Portföy üst bölgesi): role=tablist, gezici tabindex, sol/sağ ok + Home/End. */
export function SekmeCubugu({ sekme, onSekme, panelId }: { sekme: SantralSekme; onSekme: (s: SantralSekme) => void; panelId: string }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  return (
    <div className="snt-sekmeler" role="tablist" aria-label="Santralim bölümleri">
      {SEKMELER.map((t, idx) => (
        <button key={t.kod} ref={(el) => { refs.current[idx] = el; }} type="button" role="tab" id={`${panelId}-sekme-${t.kod}`}
          aria-selected={sekme === t.kod} aria-controls={panelId} tabIndex={sekme === t.kod ? 0 : -1} onClick={() => onSekme(t.kod)}
          onKeyDown={(e) => { const h = sekmeTus(e.key, idx); if (h === null) return; e.preventDefault(); onSekme(SEKMELER[h].kod); refs.current[h]?.focus(); }}>
          {t.ad}
        </button>))}
    </div>);
}

/** Kalıcı santral başlığı: ad + tek satır künye (DC · AC · konum · durum · son güncelleme). Sekme değişse de yerinde kalır. */
export function SantralBasligi({ ad, dc, ac, konum, durum, sonGuncelleme, sag, yukleniyor = false }:
  { ad: string; dc: string | null; ac: string | null; konum: string | null; durum: ReactNode; sonGuncelleme: string | null; sag?: ReactNode; /** iskelet: değer yerine yer tutucu, sayı gösterilmez */ yukleniyor?: boolean }) {
  const bekle = <span className="iskelet-cubuk snt-bas-iskelet" />;
  return (
    <header className="snt-bas">
      <div className="snt-bas-ust"><h1>{ad}</h1>{sag && <div className="snt-bas-sag">{sag}</div>}</div>
      <dl className="snt-bas-kunye">
        <div><dt>DC</dt><dd>{yukleniyor ? bekle : dc ?? "—"}</dd></div>
        <div><dt>AC</dt><dd>{yukleniyor ? bekle : ac ?? <span className="snt-eksik" title="Santral ayarlarından girilir">tanımlı değil</span>}</dd></div>
        <div><dt>Konum</dt><dd>{yukleniyor ? bekle : konum ?? "—"}</dd></div>
        <div><dt>Durum</dt><dd>{yukleniyor ? bekle : durum}</dd></div>
        <div><dt>Son güncelleme</dt><dd title="Son geçerli ölçümün zamanı">{yukleniyor ? bekle : sonGuncelleme ?? "—"}</dd></div>
      </dl>
    </header>);
}

export type KpiHucresi = { etiket: string; deger: string | null; birim?: string; alt?: ReactNode; bilgi?: string; ton?: "olcum" | "tahmin" };
/** Dört hücreli gösterge şeridi. Değer yoksa tire basılır ve birim yazılmaz («— kWh» olmaz); yüklenirken yer tutucu, sayı gösterilmez. */
export function KpiSeridi({ hucreler, yukleniyor = false }: { hucreler: KpiHucresi[]; yukleniyor?: boolean }) {
  return (
    <div className="snt-kpi" role="group" aria-label="Özet göstergeler" aria-busy={yukleniyor || undefined}>
      {hucreler.map((h) => (
        <div key={h.etiket} className={`snt-kpi-h${h.ton ? ` snt-kpi-${h.ton}` : ""}`}>
          <div className="snt-kpi-et">{h.etiket}{h.bilgi && <Bilgi metin={h.bilgi} />}</div>
          {yukleniyor
            ? <span className="iskelet-alan snt-kpi-iskelet" />
            : <div className="snt-kpi-dg">{h.deger === null ? <span className="snt-eksik">—</span> : <>{h.deger}{h.birim && <> <small>{h.birim}</small></>}</>}</div>}
          <div className="snt-kpi-alt">{yukleniyor ? null : h.alt}</div>
        </div>))}
    </div>);
}

/** İki seçenekli parça düğmesi (Bugün / Yarın, ısı matrisi kipi): role=group + aria-pressed; mat yüzey, etkin seçenekte kontrol sınırı. */
export function Parcali<T extends string>({ secenekler, deger, onDeger, etiket }:
  { secenekler: { kod: T; ad: string; kapali?: string | null }[]; deger: T; onDeger: (v: T) => void; etiket: string }) {
  return (
    <div className="snt-parcali" role="group" aria-label={etiket}>
      {secenekler.map((s) => (
        <button key={s.kod} type="button" aria-pressed={deger === s.kod} disabled={!!s.kapali} title={s.kapali ?? undefined} onClick={() => onDeger(s.kod)}>{s.ad}</button>))}
    </div>);
}

const AYLAR_K = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
const ISI_BILGI: Record<IsiKipi, string> = {
  guc: "Her hücre o ay ve saatteki çok yıllı ortalama güçtür (geçerli ölçümlerden). Alt satır o ayın tipik günlük üretimidir: hücrelerin toplamı.",
  kf: "Kapasite faktörü: o ay ve saatteki ortalama gücün AC sınırına oranı (sınır tanımlı değilse DC güce). Alt satır 24 saatlik günlük orandır.",
  isinim: "Eşdeğer düzlem ışınımı ölçüm değildir: ortalama güç, DC güç ve 30 günlük performans oranından türetilir. AC sınırında kırpılan saatte gerçek ışınım daha yüksektir (≥). Alt satır günlük ışınım toplamıdır.",
};

/** Saat × ay ısı matrisi. Üç kip aynı ölçülmüş güç matrisinden türetilir (kW · kapasite faktörü % · eşdeğer ışınım W/m²); hücreler AC
 *  sınırına göre denetlenmiş gelir (kokpitHesap.profilDenetle). Kırpılan hücre kesik sınır çizgisiyle işaretlenir ve ham değeri ipucunda kalır. */
export function IsiMatrisi({ sam, denetim, kip, onKip, kwp, pr, saatDilimi }:
  { sam: SaatAyMatrisi | null; denetim: ProfilDenetimi; kip: IsiKipi; onKip: (k: IsiKipi) => void; kwp: number | null; pr: number | null; saatDilimi: string }) {
  if (sam === null) return <div className="iskelet-alan snt-isi-iskelet" role="status" aria-live="polite" aria-label="Yükleniyor"><span className="gorsel-gizli">Yükleniyor…</span></div>;
  if (sam.saatler.length === 0) return <p className="snt-bos" role="status">Saat × ay profili için geçerli ölçüm birikmedi.</p>;
  const g = { acKw: denetim.acKw, kwp, pr };
  const tanim = ISI_KIPLERI.find((k) => k.kod === kip) ?? ISI_KIPLERI[0];
  const degerler = denetim.hucreler.map((satir) => satir.map((v) => isiDegeri(kip, v, g)));
  const dolu = degerler.flat().filter((v): v is number => v !== null);
  const enYuksek = dolu.length ? Math.max(...dolu) : 0;
  const buyuk = kip === "guc" && enYuksek >= 100_000;   // 100 MW üstü santralde hücre MW konuşur (7 haneli kW sütunu taşırır)
  const birim = buyuk ? "MW" : tanim.birim;
  const yaz = (v: number, ipucu = false) => kip === "guc" ? (buyuk ? sayiTr(v / 1000, 1) : sayiTr(v)) : kip === "kf" ? sayiTr(v, ipucu ? 1 : 0) : sayiTr(v);
  const gunDegerleri = denetim.toplam.map((v) => isiGunDegeri(kip, v, g));
  const gunKucuk = kip === "guc" && Math.max(0, ...gunDegerleri.filter((v): v is number => v !== null)) < 10;   // 10 MWh altı tipik gün kWh konuşur
  const gunBirim = kip === "guc" ? (gunKucuk ? "kWh/gün" : "MWh/gün") : tanim.gunBirim;
  const gunYaz = (v: number) => kip === "guc" ? (gunKucuk ? sayiTr(v * 1000) : sayiTr(v, 1)) : kip === "kf" ? sayiTr(v, 1) : sayiTr(v, 2);
  const acMetni = denetim.acKw === null ? null : `${sayiTr(denetim.acKw)} kW`;
  const isinimKapali = !(kwp !== null && kwp > 0 && pr !== null && pr > 0) ? "Eşdeğer ışınım için performans oranı gerekir (düzlem ışınımı ölçümü yok ya da yetersiz)" : null;
  return (
    <div className="snt-isi-kap" data-kip={kip}>
      <div className="snt-isi-arac">
        <Parcali etiket="Matris değeri" deger={kip} onDeger={onKip}
          secenekler={ISI_KIPLERI.map((k) => ({ kod: k.kod, ad: `${k.ad} (${k.kod === "guc" ? birim : k.birim})`, kapali: k.kod === "isinim" ? isinimKapali : null }))} />
        <span className="snt-isi-olcek" aria-hidden="true">
          <span>0</span>{[0.1, 0.3, 0.5, 0.7, 0.9].map((t) => <i key={t} style={{ "--t": t } as CSSProperties} />)}<span>{yaz(enYuksek)} {birim}</span>
        </span>
      </div>
      <div className="snt-isi-tasma">
        <table className="snt-isi">
          <caption className="gorsel-gizli">Saat × ay matrisi, {tanim.ad.toLocaleLowerCase("tr-TR")} ({birim}); son satır tipik gün ({gunBirim})</caption>
          <thead><tr><th scope="col" className="snt-isi-kose">{saatDilimi}</th>{AYLAR_K.map((a) => <th key={a} scope="col">{a}</th>)}</tr></thead>
          <tbody>
            {sam.saatler.map((st, si) => (degerler[si] ?? []).every((v) => v === null) ? null : (   /* tümü boş saat (gece) satır kaplamaz; sunucu da yalnız gündüz iskeletini verir */
              <tr key={st}>
                <th scope="row">{st}</th>
                {AYLAR_K.map((ay, mi) => {
                  const v = degerler[si]?.[mi] ?? null;
                  if (v === null) return <td key={ay} className="bos">–</td>;
                  const ham = denetim.ham[si]?.[mi] ?? null;
                  const kw = denetim.hucreler[si]?.[mi] ?? null;
                  const ipucu = `${ay} ${st} · ${yaz(v, true)} ${birim}${kip !== "guc" && kw !== null ? ` · ${sayiTr(kw)} kW` : ""}${ham !== null ? ` · AC sınırında kırpıldı (ham ${sayiTr(ham)} kW)` : ""}`;
                  return <td key={ay} className={ham !== null ? "kirpik" : undefined} style={{ "--t": enYuksek > 0 ? Math.max(0, Math.min(1, v / enYuksek)).toFixed(3) : "0" } as CSSProperties} title={ipucu}>{kip === "isinim" && ham !== null ? "≥" : ""}{yaz(v)}</td>;
                })}
              </tr>))}
          </tbody>
          <tfoot><tr>
            <th scope="row">Tipik gün</th>
            {AYLAR_K.map((ay, mi) => { const v = gunDegerleri[mi] ?? null; return <td key={ay} title={v === null ? undefined : `${ay} · ${gunYaz(v)} ${gunBirim}${denetim.yenidenHesaplanan.includes(mi) ? " · hücrelerden hesaplandı" : ""}`}>{v === null ? "–" : gunYaz(v)}</td>; })}
          </tr></tfoot>
        </table>
      </div>
      <p className="snt-dip">
        <span>Hücre {birim} · tipik gün {gunBirim}</span><Bilgi metin={ISI_BILGI[kip]} />
        {acMetni === null
          ? <span className="snt-denetim">AC sınırı tanımlı değil; sınır denetimi yapılamadı</span>
          : denetim.tutarli
            ? <span className="snt-denetim ok">AC sınırı {acMetni}: tüm hücreler sınırın içinde, tipik gün satırı hücrelerle tutarlı</span>
            : <span className="snt-denetim uyari" role="status">
                {denetim.kirpilan > 0 && <>{sayiTr(denetim.kirpilan)} hücre AC sınırında ({acMetni}) kırpıldı; ham en yüksek {sayiTr(denetim.enYuksekHam ?? 0)} kW</>}
                {denetim.kirpilan > 0 && denetim.uyumsuzAy.length > 0 && " · "}
                {denetim.uyumsuzAy.length > 0 && <>tipik gün satırı {sayiTr(denetim.uyumsuzAy.length)} ayda hücrelerle uyuşmuyordu, hücrelerden hesaplandı</>}
              </span>}
      </p>
    </div>);
}

const SAGLIK_ROZET: Record<DefterSatiri["saglik"], string> = { ok: "rozet-ok", uyari: "rozet-uyari", notr: "rozet-notr" };
/** Veri kaynağı defteri: grup · kaynak · son paket · son ölçüm · gecikme · sağlık. Yüklenirken yer tutucu; kaynak yoksa grup satırı «tanımlı değil». */
export function VeriDefteri({ satirlar, tz, yukleniyor = false, hata = false }: { satirlar: DefterSatiri[]; tz: string; yukleniyor?: boolean; hata?: boolean }) {
  if (yukleniyor) return <div className="iskelet-alan snt-defter-iskelet" role="status" aria-live="polite" aria-label="Yükleniyor"><span className="gorsel-gizli">Yükleniyor…</span></div>;
  return (
    <div className="snt-isi-tasma">
      {hata && <p className="snt-bos" role="status">Veri kaynağı bilgisi şu anda alınamadı; satırlar son bilinen durumu göstermez.</p>}
      <table className="veri takvim snt-defter">
        <thead><tr><th>Kaynak</th><th>Bağlantı</th><th>Son paket</th><th>Son ölçüm</th><th>Gecikme</th><th>Sağlık</th></tr></thead>
        <tbody>
          {satirlar.map((s, i) => (
            <tr key={`${s.grup}-${i}`} className={s.tanimli ? undefined : "snt-defter-bos"}>
              <th scope="row">{s.grupAd}</th>
              <td>{s.kaynak ?? "—"}{(s.tur || s.baglantiNotu.length > 0) && <span className="snt-defter-alt">{[s.tur, ...s.baglantiNotu].filter(Boolean).join(" · ")}</span>}</td>
              <td>{s.sonPaket ? zamanTr(s.sonPaket, tz) : "—"}</td>
              <td>{s.sonOlcum ? zamanTr(s.sonOlcum, tz) : "—"}</td>
              <td>{gecikmeMetni(s.yasSaat)}</td>
              <td><span className={`rozet rozet-kucuk ${SAGLIK_ROZET[s.saglik]}`} title={s.ayrinti ?? undefined}>{s.saglikEtiketi}</span>{s.saglikNotu.map((n) => <span key={n} className="snt-defter-alt">{n}</span>)}</td>
            </tr>))}
        </tbody>
      </table>
    </div>);
}
