/** İnce React sargısı (grafik-p0-tahmin, 29.11.2026): tek şerit (şimdi hapı · lejant · yayın künyesi · desen/tablo/dışa aktarma) + ECharts
 *  kabı + yükleme/boş/hata durumları + tablo görünümü (klavye/ekran okuyucu alternatifi). Option saf kurucudan (kurucu/tahminOption);
 *  renkler temadan; sayfa sözleşmesi ProductionForecastChart prop'larıyla birebir (ek prop'lar isteğe bağlı). */
import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import type * as echarts from "../../lib/echarts";
import { echartsHazir, echartsYukle } from "../../lib/echartsYukle";
import { useTema } from "../../lib/useTema";
import { GrafikIskeleti } from "../../features/sayfalar/parcalar";
import { temaKur, type GrafikTema } from "../tema";
import { ariaCumlesi, tahminOption, type TahminGirdi } from "../kurucu/tahminOption";
import { gucYaz, enerjiYaz } from "../olcek/birim";
import { aralikBasligi, tamZamanYaz, toMs } from "../olcek/zaman";
import type { GercekNoktasi, GrafikKipi, GunesCifti, Santral, TahminNoktasi } from "../tipler";

export type TahminGrafigiProps = {
  forecast: TahminNoktasi[]; plant: Santral; nowMs: number; nowValue: number | null; mode: GrafikKipi;
  actual?: GercekNoktasi[]; gunes?: GunesCifti[]; dark?: boolean;
  features?: { rangeSelector?: boolean; dataZoom?: boolean; exportButtons?: boolean };
  height?: number;
  /** yayın künyesi: tahminin üretildiği an (UTC ISO) ve nominal ufuk — grafik üstünde «yayın 28 Kas 20:00 · ufuk 168 sa» */
  kunye?: { kosuZamani?: string | null; ufukSaat?: number | null; mod?: string | null };
  /** sayfa veri beklerken iskelet; hata metni verilirse dürüst hata durumu */
  yukleniyor?: boolean; hata?: string | null;
};

const DESEN_ANAHTARI = "pvq_grafik_desen";
function desenOku(): boolean { try { return localStorage.getItem(DESEN_ANAHTARI) === "1"; } catch { return false; } }

function useKoyu(override?: boolean): boolean {
  const oku = () => typeof document !== "undefined" && document.documentElement.dataset.tema === "koyu";
  const [koyu, setKoyu] = useState(oku);
  useEffect(() => {
    if (typeof document === "undefined") return;
    const g = new MutationObserver(() => setKoyu(oku()));
    g.observe(document.documentElement, { attributes: true, attributeFilter: ["data-tema"] });
    return () => g.disconnect();
  }, []);
  return override ?? koyu;
}

function CizgiOrnek({ renk, kesik, kalinlik }: { renk: string; kesik?: boolean; kalinlik: number }) {
  return <span aria-hidden="true" style={{ display: "inline-block", width: 20, borderTop: `${kalinlik}px ${kesik ? "dashed" : "solid"} ${renk}`, verticalAlign: "middle", borderRadius: 2 }} />;
}
function BantOrnek({ gecmis, gelecek, kenarGecmis, kenarGelecek }: { gecmis: string; gelecek: string; kenarGecmis?: string; kenarGelecek?: string }) {
  return <span aria-hidden="true" style={{ display: "inline-block", width: 18, height: 10, verticalAlign: "middle",
    background: `linear-gradient(90deg, ${gecmis} 0 50%, ${gelecek} 50% 100%)`,
    borderTop: `1px solid ${kenarGelecek ?? "transparent"}`, borderBottom: `1px solid ${kenarGecmis ?? "transparent"}`, borderRadius: 2 }} />;
}
function SeritOrnek({ renk }: { renk: string }) {
  return <span aria-hidden="true" style={{ display: "inline-block", width: 18, height: 10, verticalAlign: "middle", background: renk, borderRadius: 2 }} />;
}

export function TahminGrafigi({ forecast, plant, nowMs, nowValue, mode, actual, gunes, dark, features = {}, height = 360, kunye, yukleniyor, hata }: TahminGrafigiProps) {
  const kapRef = useRef<HTMLDivElement>(null);
  const grafikRef = useRef<echarts.ECharts | null>(null);
  const [kut, setKut] = useState(() => echartsHazir());
  const [dar, setDar] = useState(false);
  const [tablo, setTablo] = useState(false);
  const [desen, setDesen] = useState(desenOku);
  const koyu = useKoyu(dark);
  const { n: temaN, oku } = useTema();
  // tema nesnesi: jetonlar yalnız tema sayacı ya da koyu/açık değişince yeniden okunur
  const tema: GrafikTema = useMemo(() => temaKur(oku, koyu), [koyu, temaN]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (kut) return;
    let acik = true;
    echartsYukle().then((m) => { if (acik) setKut(m); }, () => { /* ağ yoksa grafik boş kalır; sayfa çalışır */ });
    return () => { acik = false; };
  }, [kut]);

  const ustSerit = 34, altSerit = features.dataZoom && !dar ? 58 : dar ? 32 : 48;
  const cizimYuksekligiPx = height - ustSerit - altSerit;
  const girdi: TahminGirdi = useMemo(() => ({ forecast, plant, nowMs, nowValue, mode, actual, gunes, dar, cizimYuksekligiPx, dataZoom: !!features.dataZoom, desen }),
    [forecast, plant, nowMs, nowValue, mode, actual, gunes, dar, cizimYuksekligiPx, features.dataZoom, desen]);
  const { option, ozet } = useMemo(() => tahminOption(girdi, tema), [girdi, tema]);
  const aria = useMemo(() => ariaCumlesi(ozet, plant.timezone, mode), [ozet, plant.timezone, mode]);
  const bos = forecast.length === 0;

  useEffect(() => {
    if (!kapRef.current || !kut || bos || yukleniyor || hata) return;
    const g = kut.init(kapRef.current, undefined, { devicePixelRatio: Math.max(2, window.devicePixelRatio || 1) });
    grafikRef.current = g;
    const kap = kapRef.current;
    const olc = () => { g.resize(); setDar(kap.clientWidth < 480); };
    olc();
    const ro = new ResizeObserver(olc);
    ro.observe(kap);
    // çift tıkla yakınlaştırmayı sıfırla (etkileşim sözleşmesi)
    g.on("dblclick", () => g.dispatchAction({ type: "dataZoom", start: 0, end: 100 }));
    return () => { ro.disconnect(); g.dispose(); grafikRef.current = null; };
  }, [kut, bos, yukleniyor, hata, tablo]);   // tablo: kap yeniden bağlanınca grafik yeniden kurulur

  useEffect(() => {
    // seriler yer değiştirir (replaceMerge), diğer bileşenler birleşir; tam yeniden kurulum (notMerge) yok
    grafikRef.current?.setOption(option, { replaceMerge: ["series", "graphic"], lazyUpdate: true });
  }, [option, kut, tablo]);   // tablo: yeni kurulan örnek option'ı yeniden alır

  const desenDegistir = useCallback(() => { setDesen((d) => { try { localStorage.setItem(DESEN_ANAHTARI, d ? "0" : "1"); } catch { /* özel pencere */ } return !d; }); }, []);

  const exportCsv = () => {
    const head = ["ts_utc", "p10_kw", "p25_kw", "p50_kw", "p75_kw", "p90_kw", "gerceklesen_kw"];
    const aBy = new Map((actual ?? []).map((a) => [a.ts, a.kw]));
    const satirlar = forecast.map((p) => [p.ts, p.p10 ?? "", p.p25 ?? "", p.p50, p.p75 ?? "", p.p90 ?? "", aBy.get(p.ts) ?? ""].join(","));
    const blob = new Blob([[head.join(","), ...satirlar].join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = "pvquant_tahmin.csv"; a.click(); URL.revokeObjectURL(url);
  };
  const exportPng = () => {
    const g = grafikRef.current; if (!g) return;
    const a = document.createElement("a"); a.href = g.getDataURL({ pixelRatio: 2, backgroundColor: tema.renk.yuzey }); a.download = "pvquant_tahmin.png"; a.click();
  };

  const dugme: CSSProperties = { font: `500 13px ${tema.font}`, padding: "5px 12px", minHeight: 32, border: `1px solid ${tema.renk.kenarKontrol}`, borderRadius: 999, background: "transparent", color: "inherit", cursor: "pointer" };
  const hap: CSSProperties = { font: `500 12.5px ${tema.font}`, background: tema.renk.yuzey, border: `1px solid ${tema.renk.kenar}`, borderRadius: 999, padding: "4px 10px", whiteSpace: "nowrap", color: tema.renk.metin };
  const gunluk = mode === "daily";
  const tz = plant.timezone;
  const b = ozet.birim;

  return (
    <div className="tahmin-grafigi">
      <div className="grafik-serit">
        <span style={hap} aria-label="şu anki beklenen üretim"><span style={{ color: tema.renk.soluk, marginRight: 6 }}>şimdi</span>{nowValue !== null ? gucYaz(nowValue, b) : "—"}</span>
        {kunye && (kunye.kosuZamani || kunye.ufukSaat) && (
          <span style={{ ...hap, background: "transparent", color: tema.renk.soluk }} title="Tahminin üretildiği an (santral yerel saati) ve nominal ufuk">
            {kunye.kosuZamani ? `yayın ${tamZamanYaz(toMs(kunye.kosuZamani), tz)}` : ""}{kunye.kosuZamani && kunye.ufukSaat ? " · " : ""}{kunye.ufukSaat ? `ufuk ${kunye.ufukSaat} sa` : ""}{kunye.mod ? ` · Mod ${kunye.mod}` : ""}
          </span>)}
        <div className="lejant" role="list" aria-label="grafik açıklaması" style={{ gap: dar ? "6px 12px" : "6px 16px" }}>
          <span role="listitem"><CizgiOrnek renk={tema.renk.p50Gecmis} kalinlik={tema.kalinlik.p50Gecmis} />{gunluk ? "Geçmiş tepe" : "Geçmiş P50"}</span>
          <span role="listitem"><CizgiOrnek renk={tema.renk.p50Gelecek} kalinlik={gunluk ? tema.kalinlik.p50Gecmis : tema.kalinlik.p50Gelecek} />{gunluk ? "Tahmin tepe" : "Tahmin P50"}</span>
          {ozet.icBant && <span role="listitem"><BantOrnek gecmis={tema.renk.bant2Gecmis} gelecek={tema.renk.bant2Gelecek} />P25–P75</span>}
          {ozet.disBant && <span role="listitem"><BantOrnek gecmis={tema.renk.bantGecmis} gelecek={tema.renk.bantGelecek} kenarGecmis={tema.renk.bantGecmisKenar} kenarGelecek={tema.renk.bantGelecekKenar} />{gunluk ? "Tepe P10–P90" : "P10–P90"}</span>}
          {plant.acCapacityKw !== null && <span role="listitem"><CizgiOrnek renk={tema.renk.sinir} kesik kalinlik={tema.kalinlik.sinir} />AC sınırı</span>}
          {ozet.gercekSaat > 0 && <span role="listitem"><CizgiOrnek renk={tema.renk.gerceklesen} kalinlik={tema.kalinlik.gerceklesen} />Gerçekleşen</span>}
          {ozet.boslukSaat > 0 && <span role="listitem"><SeritOrnek renk={tema.renk.eksik} />ölçüm yok</span>}
          {ozet.geceSerit > 0 && <span role="listitem"><SeritOrnek renk={tema.renk.gece} />gece</span>}
        </div>
        {(dar || gunluk) && <span style={{ font: `12.5px ${tema.font}`, color: tema.renk.soluk, whiteSpace: "nowrap" }}>{gunluk ? "günlük tepe ve aralık, " : ""}{b.ad}</span>}
        <span style={{ display: "inline-flex", gap: 6, marginLeft: "auto" }}>
          <button type="button" style={dugme} onClick={() => setTablo((t) => !t)} aria-pressed={tablo} title="Grafiği tablo olarak göster (ekran okuyucu ve klavye)">{tablo ? "Grafik" : "Tablo"}</button>
          <button type="button" style={dugme} onClick={desenDegistir} aria-pressed={desen} title="Renk körlüğü için seri desenleri">Desen</button>
          {features.exportButtons && <>
            <button type="button" style={dugme} onClick={exportPng} title="Grafiği PNG olarak indir" disabled={bos || tablo}>PNG</button>
            <button type="button" style={dugme} onClick={exportCsv} title="Seriyi CSV olarak indir" disabled={bos}>CSV</button>
          </>}
        </span>
      </div>
      {yukleniyor ? <GrafikIskeleti yukseklik={height} />
        : hata ? <div className="bos-durum" style={{ minHeight: height }} role="status"><div className="bos-bas">Tahmin gösterilemiyor</div><p>{hata}</p></div>
        : bos ? <div className="bos-durum" style={{ minHeight: Math.min(height, 140) }} role="status"><div className="bos-bas">Bu aralıkta tahmin verisi yok</div><p>Seçili ufukta kayıtlı tahmin saati bulunmadı; başka bir ufuk seçin ya da yeni tahmini bekleyin.</p></div>
        : tablo ? (
          <div key="tablo" className="grafik-kaydir" style={{ maxHeight: height, overflow: "auto" }}>   {/* key: aynı konumdaki tuval div'i ile KARIŞMASIN (ECharts tuvali React dışıdır) */}
            <table className="veri sayisal">
              <caption className="gorsel-gizli">{aria}</caption>
              <thead><tr><th scope="col">{gunluk ? "Gün" : "Saat (yerel, aralık başı)"}</th><th scope="col">Tahmin P50</th>{ozet.disBant && <th scope="col">P10–P90</th>}{ozet.gercekSaat > 0 && <th scope="col">Gerçekleşen</th>}</tr></thead>
              <tbody>
                {(gunluk ? [] : forecast).map((p) => { const g = actual?.find((a) => a.ts === p.ts); return (
                  <tr key={p.ts}><td>{aralikBasligi(toMs(p.ts), 3_600_000, tz)}</td><td>{gucYaz(p.p50, b)}</td>
                    {ozet.disBant && <td>{p.p10 == null || p.p90 == null ? "—" : `${gucYaz(p.p10, b, false)} – ${gucYaz(p.p90, b)}`}</td>}
                    {ozet.gercekSaat > 0 && <td>{g ? gucYaz(g.kw, b) : "—"}</td>}</tr>); })}
                {gunluk && <tr><td colSpan={3}>Günlük görünümde tablo «Günlük toplamlar» kartındadır.</td></tr>}
              </tbody>
            </table>
          </div>)
        : <div key="grafik" ref={kapRef} role="img" aria-label={aria} tabIndex={0} style={{ width: "100%", height, outline: "none" }} />}
      {!bos && !yukleniyor && !hata && (ozet.tutarsizSaat > 0 || ozet.bantsizSaat > 0 || !ozet.duzenli) && (
        <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>
          {ozet.tutarsizSaat > 0 ? `${ozet.tutarsizSaat} saatte aralık değerleri tutarsız (P10 ≤ P50 ≤ P90 sağlanmıyor); o saatlerde bant çizilmedi. ` : ""}
          {ozet.bantsizSaat > 0 ? `${ozet.bantsizSaat} saatin tahmininde aralık yok; o saatlerde yalnız P50 çizildi. ` : ""}
          {!ozet.duzenli ? "Zaman damgaları düzenli saatlik ızgaraya oturmuyor; eksen ham sırayla çizildi." : ""}
        </p>)}
      <span className="gorsel-gizli" aria-live="polite">{!bos && ozet.gercekSaat > 0 ? `Gerçekleşen toplam ${enerjiYaz(ozet.gercekToplamKwh)}.` : ""}</span>
    </div>
  );
}
