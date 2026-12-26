/** İnce React sargısı (grafik-p0-tahmin; 30.11 görsel parti): KPI şeridi (şimdi · dönem toplamı · tepe · gerçekleşen · yayın) + araç
 *  çubuğu (Grafik|Tablo segmenti, Desen, PNG, CSV) + sade lejant (≤6 öğe; şerit açıklaması not satırında) + ECharts kabı + durumlar
 *  (iskelet/boş/hata) + tablo görünümü. Option saf kurucudan; renk/punto jetonlardan (CSS sınıfları index.css «tahmin-grafigi»). */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type * as echarts from "../../lib/echarts";
import { echartsHazir, echartsYukle } from "../../lib/echartsYukle";
import { useTema } from "../../lib/useTema";
import { GrafikIskeleti } from "../../features/sayfalar/parcalar";
import { temaKur, type GrafikTema, type Yon } from "../tema";
import { ariaCumlesi, tahminOption, type TahminGirdi } from "../kurucu/tahminOption";
import { enerjiYaz, gucYaz } from "../olcek/birim";
import { aralikBasligi, tamZamanYaz, toMs } from "../olcek/zaman";
import { yasTr } from "../../lib/bicim";
import type { GercekNoktasi, GrafikKipi, GunesCifti, Santral, TahminNoktasi } from "../tipler";

export type TahminGrafigiProps = {
  forecast: TahminNoktasi[]; plant: Santral; nowMs: number; nowValue: number | null; mode: GrafikKipi;
  actual?: GercekNoktasi[]; gunes?: GunesCifti[]; dark?: boolean;
  features?: { rangeSelector?: boolean; dataZoom?: boolean; exportButtons?: boolean };
  height?: number;
  /** yayın künyesi: tahminin üretildiği an (UTC ISO) ve nominal ufuk */
  kunye?: { kosuZamani?: string | null; ufukSaat?: number | null; mod?: string | null };
  yukleniyor?: boolean; hata?: string | null;
};

const DESEN_ANAHTARI = "pvq_grafik_desen";
/** 30.11 yeniden tasarım: görsel yön — URL ?yon=B ya da localStorage.pvq_grafik_yon (karşılaştırma önizlemesi); varsayılan A */
function yonOku(): Yon {
  try {
    const m = typeof location !== "undefined" ? /[?&]yon=([ABC])\b/i.exec(location.search) : null;
    if (m) return m[1].toUpperCase() as Yon;
    const k = localStorage.getItem("pvq_grafik_yon");
    return k === "A" || k === "B" ? k : "C";
  } catch { return "C"; }
}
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
  return <span aria-hidden="true" style={{ display: "inline-block", width: 20, borderTop: `${kalinlik}px ${kesik ? "dashed" : "solid"} ${renk}`, verticalAlign: "middle" }} />;
}
function BantOrnek({ gecmis, gelecek, kenarGecmis, kenarGelecek }: { gecmis: string; gelecek: string; kenarGecmis?: string; kenarGelecek?: string }) {
  // Solargis PDF standardı: örnek kutu köşesiz; iki ton (geçmiş | gelecek) geçişsiz iki yarım kutu
  return <span aria-hidden="true" style={{ display: "inline-flex", width: 18, height: 10, verticalAlign: "middle",
    borderTop: `1px solid ${kenarGelecek ?? "transparent"}`, borderBottom: `1px solid ${kenarGecmis ?? "transparent"}` }}>
    <i style={{ flex: 1, background: gecmis }} /><i style={{ flex: 1, background: gelecek }} /></span>;
}
function CubukOrnek({ renk }: { renk: string }) {
  return <span aria-hidden="true" style={{ display: "inline-block", width: 10, height: 12, verticalAlign: "middle", background: renk }} />;
}
function BiyikOrnek({ renk }: { renk: string }) {
  return <span aria-hidden="true" style={{ display: "inline-block", width: 10, height: 12, verticalAlign: "middle", borderLeft: `1.5px solid ${renk}`, borderTop: `1.5px solid ${renk}`, borderBottom: `1.5px solid ${renk}`, marginLeft: 4, marginRight: 4 }} />;
}

export function TahminGrafigi({ forecast, plant, nowMs, nowValue, mode, actual, gunes, dark, features = {}, height = 360, kunye, yukleniyor, hata }: TahminGrafigiProps) {
  const kapRef = useRef<HTMLDivElement>(null);
  const grafikRef = useRef<echarts.ECharts | null>(null);
  const [kut, setKut] = useState(() => echartsHazir());
  const [dar, setDar] = useState(false);
  const [tablo, setTablo] = useState(false);
  const [desen, setDesen] = useState(desenOku);
  const [yon] = useState<Yon>(yonOku);
  const koyu = useKoyu(dark);
  const { n: temaN, oku } = useTema();
  const tema: GrafikTema = useMemo(() => temaKur(oku, koyu), [koyu, temaN]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (kut) return;
    let acik = true;
    echartsYukle().then((m) => { if (acik) setKut(m); }, () => { /* ağ yoksa grafik boş kalır; sayfa çalışır */ });
    return () => { acik = false; };
  }, [kut]);

  const yukseklik = yon === "C" ? height + 80 : height;   // C: çizim kahraman (+80 px; güneş günü şeridi payı dahil)
  const ustSerit = 34, altSerit = (features.dataZoom && !dar ? 58 : dar ? 32 : 40) + (dar ? 14 : 18) + (yon === "C" ? (dar ? 10 : 26) : 0);
  const cizimYuksekligiPx = yukseklik - ustSerit - altSerit;
  const girdi: TahminGirdi = useMemo(() => ({ forecast, plant, nowMs, nowValue, mode, actual, gunes, dar, cizimYuksekligiPx, dataZoom: !!features.dataZoom, desen, yon }),
    [forecast, plant, nowMs, nowValue, mode, actual, gunes, dar, cizimYuksekligiPx, features.dataZoom, desen, yon]);
  const { option, ozet } = useMemo(() => tahminOption(girdi, tema), [girdi, tema]);
  const aria = useMemo(() => ariaCumlesi(ozet, plant.timezone, mode), [ozet, plant.timezone, mode]);
  const bos = forecast.length === 0;

  useEffect(() => {
    if (!kapRef.current || !kut || bos || yukleniyor || hata || tablo) return;
    const g = kut.init(kapRef.current, undefined, { devicePixelRatio: Math.max(2, window.devicePixelRatio || 1) });
    grafikRef.current = g;
    const kap = kapRef.current;
    const olc = () => { g.resize(); setDar(kap.clientWidth < 480); };
    olc();
    const ro = new ResizeObserver(olc);
    ro.observe(kap);
    g.on("dblclick", () => g.dispatchAction({ type: "dataZoom", start: 0, end: 100 }));
    return () => { ro.disconnect(); g.dispose(); grafikRef.current = null; };
  }, [kut, bos, yukleniyor, hata, tablo]);

  useEffect(() => {
    grafikRef.current?.setOption(option, { replaceMerge: ["series", "graphic"], lazyUpdate: true });
  }, [option, kut, tablo]);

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

  const gunluk = mode === "daily";
  const tz = plant.timezone;
  const b = ozet.birim;
  const pencereSaat = ozet.gecmisSaat + ozet.gelecekSaat;
  // veri tazeliği: pencere içindeki son ölçüm damgası (aralık sonu = ts + 1 sa) ile «şimdi» farkı; ölçüm yoksa dürüst çip
  const sonOlcumMs = useMemo(() => (actual ?? []).reduce<number | null>((en, a) => { const ms = toMs(a.ts); return Number.isFinite(ms) && (en === null || ms > en) ? ms : en; }, null), [actual]);
  const olcumYasSaat = sonOlcumMs === null ? null : Math.max(0, (nowMs - (sonOlcumMs + 3_600_000)) / 3_600_000);
  const bayat = olcumYasSaat !== null && olcumYasSaat > 48;

  return (
    <div className={"tahmin-grafigi" + (yon === "C" ? " tg-yalin" : "")}>
      <div className="tg-ust">
        <div className="tg-cipler" aria-label="tahmin künyesi">
          {kunye?.mod && <span className="cip">Mod {kunye.mod}</span>}
          {kunye?.kosuZamani && <span className="cip" title="Tahminin üretildiği an (santral yerel saati)">yayın {tamZamanYaz(toMs(kunye.kosuZamani), tz)}</span>}
          {kunye?.ufukSaat ? <span className="cip">ufuk {kunye.ufukSaat} sa</span> : null}
          {!bos && (olcumYasSaat === null
            ? <span className="cip">ölçüm yok</span>
            : <span className={"cip" + (bayat ? " tg-bayat" : "")} title="Penceredeki son tamamlanmış ölçüm saati">{bayat ? "son ölçüm " + yasTr(new Date(sonOlcumMs as number).toISOString(), nowMs) : olcumYasSaat < 1.5 ? "ölçüm güncel" : `son ölçüm ${Math.round(olcumYasSaat)} sa önce`}</span>)}
          <span className="tg-yon" title="Görsel yön (önizleme karşılaştırması): URL ?yon=A ya da ?yon=B">yön {yon}</span>
        </div>
      </div>
      <dl className="tg-kpi">
          <div><dt>Şimdi</dt><dd><span className="tg-deger">{nowValue !== null ? gucYaz(nowValue, gunluk ? { ad: "kW", bol: 1, eksenHane: 0, degerHane: 0 } : b) : "—"}</span>{nowValue !== null && <small>beklenen</small>}</dd></div>
          {!bos && <div><dt>{gunluk ? `Dönem toplamı (P50)` : `Beklenen toplam (P50)`}</dt><dd><span className="tg-deger">{enerjiYaz(ozet.p50ToplamKwh)}</span><small>{gunluk ? `${ozet.gunlukSatir} gün` : `${pencereSaat} sa`}</small></dd></div>}
          {!bos && !gunluk && ozet.tepeKw !== null && ozet.tepeMs !== null && <div><dt>Tepe güç</dt><dd><span className="tg-deger">{gucYaz(ozet.tepeKw, b)}</span><small>{tamZamanYaz(ozet.tepeMs, tz)}</small></dd></div>}
          {!bos && gunluk && ozet.tepeGunKwh !== null && <div><dt>En yüksek gün</dt><dd><span className="tg-deger">{enerjiYaz(ozet.tepeGunKwh)}</span><small>{ozet.tepeGunEtiket}</small></dd></div>}
          {!bos && !gunluk && ozet.gercekSaat > 0 && <div><dt>Gerçekleşen</dt><dd><span className="tg-deger">{enerjiYaz(ozet.gercekToplamKwh)}</span><small>{ozet.gercekSaat} sa ölçüm{ozet.boslukSaat > 0 ? ` · ${ozet.boslukSaat} sa yok` : ""}</small></dd></div>}
          {!bos && gunluk && ozet.tamGunGercek > 0 && <div><dt>Gerçekleşen</dt><dd><span className="tg-deger">{enerjiYaz(ozet.gercekToplamKwh)}</span><small>{ozet.tamGunGercek} tam gün</small></dd></div>}
      </dl>
      {!bos && (
        <div className="tg-lejant">
          <div className="lejant" role="list" aria-label="grafik açıklaması">
            {gunluk ? <>
              <span role="listitem"><CubukOrnek renk={tema.renk.p50Gecmis} />Geçmiş günler (P50)</span>
              <span role="listitem"><CubukOrnek renk={tema.renk.p50Gelecek} />Tahmin (P50)</span>
              {ozet.disBant && <span role="listitem"><BiyikOrnek renk={tema.renk.bantGelecekKenar} />P10–P90 aralığı</span>}
              {ozet.tamGunGercek > 0 && <span role="listitem"><CubukOrnek renk={tema.renk.gerceklesen} />Gerçekleşen (tam gün)</span>}
            </> : <>
              <span role="listitem"><CizgiOrnek renk={tema.renk.p50Gecmis} kalinlik={tema.kalinlik.p50Gecmis} />Geçmiş P50</span>
              <span role="listitem"><CizgiOrnek renk={tema.renk.p50Gelecek} kalinlik={tema.kalinlik.p50Gelecek} />Tahmin P50</span>
              {ozet.icBant && <span role="listitem"><BantOrnek gecmis={tema.renk.bant2Gecmis} gelecek={tema.renk.bant2Gelecek} />P25–P75</span>}
              {ozet.disBant && <span role="listitem"><BantOrnek gecmis={tema.renk.bantGecmis} gelecek={tema.renk.bantGelecek} kenarGecmis={tema.renk.bantGecmisKenar} kenarGelecek={tema.renk.bantGelecekKenar} />P10–P90</span>}
              {ozet.gercekSaat > 0 && <span role="listitem"><CizgiOrnek renk={tema.renk.gerceklesen} kalinlik={tema.kalinlik.gerceklesen} />Gerçekleşen</span>}
              {plant.acCapacityKw !== null && <span role="listitem"><CizgiOrnek renk={tema.renk.sinir} kesik kalinlik={tema.kalinlik.sinir} />AC sınırı</span>}
            </>}
          </div>
          <div className="tg-arac">
          <div className="sekme" role="group" aria-label="görünüm">
            <button type="button" aria-pressed={!tablo} onClick={() => setTablo(false)}>Grafik</button>
            <button type="button" aria-pressed={tablo} onClick={() => setTablo(true)} title="Aynı veriyi tablo olarak göster (ekran okuyucu ve klavye)">Tablo</button>
          </div>
          <button type="button" className="dugme" onClick={desenDegistir} aria-pressed={desen} title="Renk körlüğü için seri desenleri">Desen</button>
          {features.exportButtons && <>
            <button type="button" className="dugme" onClick={exportPng} title="Grafiği PNG olarak indir" disabled={bos || tablo}>PNG</button>
            <button type="button" className="dugme" onClick={exportCsv} title="Seriyi CSV olarak indir" disabled={bos}>CSV</button>
          </>}
          </div>
        </div>)}
      {!bos && (
        <span className="tg-not">
            {gunluk ? `${ozet.gunlukSatir} gün · soluk çubuk kısmî gün · ${b.ad}`
              : yon === "C" ? [ozet.geceSerit > 0 ? "alt şerit: koyu gece, açık gündüz (doğuş–batış)" : "", ozet.boslukSaat > 0 ? "amber çizgideki boşluk ölçüm yok" : "", `saat etiketi aralık başı · ${b.ad}`].filter(Boolean).join(" · ")
              : [ozet.geceSerit > 0 ? "gri şerit gece" : "", ozet.boslukSaat > 0 ? "koyu şerit ölçüm yok" : "", `saat etiketi aralık başı · ${b.ad}`].filter(Boolean).join(" · ")}
          </span>
      )}
      {yukleniyor ? <GrafikIskeleti yukseklik={yukseklik} />
        : hata ? <div className="bos-durum" style={{ minHeight: height }} role="status"><div className="bos-bas">Tahmin gösterilemiyor</div><p>{hata}</p></div>
        : bos ? <div className="bos-durum" style={{ minHeight: Math.min(height, 140) }} role="status"><div className="bos-bas">Bu aralıkta tahmin verisi yok</div><p>Seçili ufukta kayıtlı tahmin saati bulunmadı; başka bir ufuk seçin ya da yeni tahmini bekleyin.</p></div>
        : tablo ? (
          <div key="tablo" className="grafik-kaydir tg-kap" style={{ maxHeight: height, overflow: "auto" }}>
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
        : <div key="grafik" ref={kapRef} className="tg-kap" role="img" aria-label={aria} tabIndex={0} style={{ width: "100%", height: yukseklik, outline: "none" }} />}
      {!bos && !yukleniyor && !hata && (ozet.tutarsizSaat > 0 || ozet.bantsizSaat > 0 || !ozet.duzenli) && (
        <p className="soluk t-ikincil" style={{ margin: 0 }}>
          {ozet.tutarsizSaat > 0 ? `${ozet.tutarsizSaat} saatte aralık değerleri tutarsız (P10 ≤ P50 ≤ P90 sağlanmıyor); o saatlerde bant çizilmedi. ` : ""}
          {ozet.bantsizSaat > 0 ? `${ozet.bantsizSaat} saatin tahmininde aralık yok; o saatlerde yalnız P50 çizildi. ` : ""}
          {!ozet.duzenli ? "Zaman damgaları düzenli saatlik ızgaraya oturmuyor; eksen ham sırayla çizildi." : ""}
        </p>)}
      <span className="gorsel-gizli" aria-live="polite">{!bos && ozet.gercekSaat > 0 ? `Gerçekleşen toplam ${enerjiYaz(ozet.gercekToplamKwh)}.` : ""}</span>
    </div>
  );
}
