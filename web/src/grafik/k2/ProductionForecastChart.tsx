/** K2 Teal — ProductionForecastChart (P0) kap bileşeni (direktif §2, §4, §7, §8). Props sözleşmesi TahminGrafigiProps ile AYNI (E1);
 *  dışa `K2Grafik` adıyla da verilir (features/sayfalar/ProductionForecastChart ile ad çakışmasın). React + SVG; ECharts yok; yeni bağımlılık yok.
 *  Durum: ufuk tipi (props'tan türetilir: daily → 15 gün şeridi; kunye.ufukSaat yok → bugünün tek paneli; aksi hâlde gün panelleri),
 *  seçili saat, sabit, tablo, doğrulama, desen, geçmiş katlı; ResizeObserver; klavye (←/→, Shift, Home/End, Esc); aria-live.
 *  Renk YOK (A9): yalnız k2.css sınıf ve jetonları. Mod C seçilmez/açılmaz: yalnız verilen `mod` gösterilir. */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import "./k2.css";
import { GrafikIskeleti } from "../../features/sayfalar/parcalar";
import type { TahminGrafigiProps } from "../bilesen/TahminGrafigi";
import { yasTr } from "../../lib/bicim";
import { SAAT_MS, birimSec, enerji, guc, gucSayi, gunKisa, saat, tarihKisa, toMs } from "./saf/bicim";
import { veriHazirla } from "./saf/veriHazirla";
import { pencereKur } from "./saf/pencere";
import { gunleriKur, type Gun } from "./saf/gunModeli";
import { bugunAyrimi } from "./saf/bugunAyrimi";
import { kapsamaHesapla } from "./saf/kapsama";
import { eksenAdimlari, eksenTepesi, xOlcek, yerlesim, type Yerlesim } from "./saf/olcek";
import { gunlukSerit } from "./saf/gunluk";
import { bugunVaryantlari, gunIcerik, saatIcerik, simdiVaryantlari, type Baglam, type Icerik } from "./saf/okuma";
import { fontlarKur, genKur } from "./olcum";
import { GunPaneli } from "./GunPaneli";
import { GunlukSerit, seritYerlesim } from "./GunlukSerit";
import { Lejant, kalibrasyonVaryantlari, type LejantOgesi } from "./Lejant";
import { ParcaSatiri, SecimSatirlari, YuzerOkuma, varyantSec } from "./OkumaRayi";
import { TabloGorunumu } from "./TabloGorunumu";
import { NasilOkunur } from "./NasilOkunur";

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

type UfukTipi = "gunici" | "paneller" | "15g";

export function K2Grafik(props: TahminGrafigiProps) {
  const { forecast, plant, nowMs, nowValue, mode, actual, gunes, dark, features = {}, height = 360, kunye, yukleniyor, hata } = props;
  const kokRef = useRef<HTMLDivElement>(null), cizimRef = useRef<HTMLDivElement>(null);
  const koyu = useKoyu(dark);
  const [W, setW] = useState(0);
  const [aile, setAile] = useState("'Inter Variable', 'Inter', system-ui, sans-serif");
  const [fontN, setFontN] = useState(0);
  const [sec, setSec] = useState<number | null>(null);
  const [sabit, setSabit] = useState(false);
  const [tablo, setTablo] = useState(false);
  const [desen, setDesen] = useState(desenOku);
  const [dogrulama, setDogrulama] = useState(false);
  const [nasil, setNasil] = useState(false);
  const [gecmisAcik, setGecmisAcik] = useState(false);
  const [hedef, setHedef] = useState<{ top: number; bottom: number } | null>(null);
  const olc = useMemo(() => genKur(), []);
  const F = useMemo(() => fontlarKur(aile), [aile]);
  const gen = olc.gen;

  // genişlik ve yazı ailesi (jetondan); font yüklenince genişlikler değişir → bir kez yeniden ölç
  useLayoutEffect(() => {
    const k = kokRef.current; if (!k) return;
    const a = getComputedStyle(k).fontFamily; if (a) setAile(a);
    const olcW = () => { const w = Math.floor(k.clientWidth); if (w) setW((e) => (e === w ? e : w)); };
    olcW();
    const ro = new ResizeObserver(olcW); ro.observe(k);
    return () => ro.disconnect();
  }, []);
  useEffect(() => { olc.sifirla(); }, [aile, olc]);
  useEffect(() => {
    if (typeof document === "undefined" || !document.fonts) return;
    let acik = true;
    document.fonts.ready.then(() => { if (acik) { olc.sifirla(); setFontN((n) => n + 1); } }).catch(() => {});
    return () => { acik = false; };
  }, [olc]);

  const tz = plant.timezone;
  const yayinMs = kunye?.kosuZamani ? toMs(kunye.kosuZamani) : null;
  const tip: UfukTipi = mode === "daily" ? "15g" : kunye?.ufukSaat == null ? "gunici" : "paneller";
  const dar = W > 0 && W < 600;
  const bos = forecast.length === 0;

  // ---- saf katman ----
  const v = useMemo(() => veriHazirla({ forecast, actual, gunes, nowMs, tz, acKw: plant.acCapacityKw }), [forecast, actual, gunes, nowMs, tz, plant.acCapacityKw]);
  const b = useMemo(() => birimSec(Math.max(plant.acCapacityKw ?? 0, v.enBuyukKw)), [plant.acCapacityKw, v.enBuyukKw]);
  const pencere = useMemo(() => pencereKur(v), [v]);
  const gunler = useMemo(() => gunleriKur(v, pencere), [v, pencere]);
  const bugunGun = useMemo(() => gunler.find((d) => d.bugun) ?? null, [gunler]);
  const B = useMemo(() => (bugunGun ? bugunAyrimi(bugunGun, v.simdi) : null), [bugunGun, v.simdi]);
  const K = useMemo(() => kapsamaHesapla(v), [v]);
  const G15 = useMemo(() => (tip === "15g" ? gunlukSerit(v) : null), [tip, v]);
  const simdiSatir = useMemo(() => v.satir.find((s) => s.suruyor) ?? null, [v]);
  // kısmi uç günler yalnız gece sıfırlarından oluşuyorsa (ör. 72 sa ufkunun 00:00 kapanış örneği) panel çizilmez — satırlar tabloda kalır
  const tum: Gun[] = useMemo(() => {
    if (tip === "gunici") return bugunGun ? [bugunGun] : gunler.slice(0, 1);
    const bosGece = (d: Gun) => d.kismi && !d.bugun && d.pen.length === 0;
    return gunler.filter((d, k) => !((k === 0 || k === gunler.length - 1) && bosGece(d)));
  }, [tip, bugunGun, gunler]);
  const L: Yerlesim = useMemo(() => yerlesim(W || 1160, tip === "gunici" ? "gunici" : "paneller", pencere.n), [W, tip, pencere.n]);
  const katli = useMemo(() => (tip === "paneller" && L.dar && !gecmisAcik ? tum.filter((d) => d.tamamenGecmis) : []), [tip, L.dar, gecmisAcik, tum]);
  const liste = useMemo(() => tum.filter((d) => !katli.includes(d)), [tum, katli]);
  const olcek = useMemo(() => eksenAdimlari(eksenTepesi(plant.acCapacityKw, Math.max(0, ...tum.flatMap((d) => d.satirlar.map((s) => Math.max(s.p90 ?? 0, s.olculen ?? 0, s.p50 ?? 0)))))), [tum, plant.acCapacityKw]);
  const artikOlcek = useMemo(() => {
    const gec = tum.flatMap((d) => d.pen).filter((s) => s.gecmis && s.p50 != null);
    const am = Math.max(1, ...gec.map((s) => Math.max(Math.abs((s.p90 ?? s.p50 as number) - (s.p50 as number)), Math.abs((s.p50 as number) - (s.p10 ?? s.p50 as number)), s.olculen != null ? Math.abs(s.olculen - (s.p50 as number)) : 0)));
    const kat = olcek.adim;   // ana ölçeğin adımı (ör. 2,5 MW) → artık ölçeği onun katı
    return Math.ceil(am / kat) * kat;
  }, [tum, olcek.adim]);
  const olcek15 = useMemo(() => (G15 ? eksenAdimlari(Math.max(1, ...G15.map((g) => Math.max(g.p90 ?? 0, g.p50 ?? 0, g.olculen ?? 0)))) : null), [G15]);
  const L15 = useMemo(() => (G15 && olcek15 ? seritYerlesim(W || 1160, G15.length, gen, F, olcek15, b) : null), [G15, olcek15, W, gen, F, b, fontN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const gorunur = useMemo(() => (tip === "15g" ? (G15 ?? []).map((_, i) => i) : liste.flatMap((d) => d.pen.map((s) => s.i))), [tip, G15, liste]);
  const satirGun = useMemo(() => { const m = new Map<number, Gun>(); gunler.forEach((d) => d.satirlar.forEach((s) => m.set(s.i, d))); return m; }, [gunler]);

  // ölçüm tazeliği (E12): penceredeki son tamamlanmış ölçüm saati ile «şimdi» farkı
  const tazelik = useMemo(() => {
    if (bos) return null;
    if (v.sonOlcumMs === null) return { t: "ölçüm yok", bayat: false };
    const yas = Math.max(0, (nowMs - (v.sonOlcumMs + SAAT_MS)) / SAAT_MS);
    if (yas > 48) return { t: "son ölçüm " + yasTr(new Date(v.sonOlcumMs).toISOString(), nowMs) + " (bayat)", bayat: true };
    return { t: yas < 1.5 ? "ölçüm güncel" : `son ölçüm ${Math.round(yas)} sa önce`, bayat: false };
  }, [bos, v.sonOlcumMs, nowMs]);
  const ctx: Baglam = useMemo(() => ({ v, b, tz, yayinMs, simdiSatir, nowValue, bugunGun, B, modEtiketi: kunye?.mod ?? null, tazelik, pencere }), [v, b, tz, yayinMs, simdiSatir, nowValue, bugunGun, B, kunye?.mod, tazelik, pencere]);

  // ---- seçim ----
  const secIcerik: Icerik | null = useMemo(() => {
    if (sec == null) return null;
    if (tip === "15g") { const g = G15?.[sec]; return g ? gunIcerik(ctx, g) : null; }
    const s = v.satir[sec]; return s ? saatIcerik(ctx, s) : null;
  }, [sec, tip, G15, v, ctx]);
  const vurgula = useCallback((i: number | null) => {
    setSec(i);
    if (i == null) { setHedef(null); return; }
    const k = cizimRef.current; if (!k) return;
    if (tip === "15g") {
      const svg = L15?.dar ? k.querySelector("svg[data-liste]") : k.querySelector(`svg[data-sira="${Math.floor(i / (L15?.cols ?? 1))}"]`);
      if (svg && L15) { const r = svg.getBoundingClientRect(); setHedef(L15.dar ? { top: r.top + L15.topH + i * L15.rowH, bottom: r.top + L15.topH + (i + 1) * L15.rowH } : { top: r.top, bottom: r.bottom }); }
      return;
    }
    const s = v.satir[i], d = s ? satirGun.get(i) : null;
    if (!s || !d) return;
    if (katli.includes(d)) { setGecmisAcik(true); return; }
    const svg = k.querySelector(`svg[data-gun="${d.k}"]`); if (!svg) return;
    const r = svg.getBoundingClientRect(), vs = [s.p90, s.p75, s.p50, s.p25, s.p10, s.olculen].filter((x): x is number => x != null);
    const Yv = (x: number) => L.padT + L.plotH - (x / olcek.tavan) * L.plotH;
    setHedef(vs.length ? { top: r.top + Yv(Math.max(...vs)) - 4, bottom: r.top + Yv(Math.min(...vs)) + 4 } : { top: r.top, bottom: r.bottom });
  }, [tip, L15, v, satirGun, katli, L, olcek]);
  const kapat = useCallback(() => { setSabit(false); vurgula(null); }, [vurgula]);
  const baslangic = useCallback((): number | null => {
    if (tip === "15g") return Math.max(0, (G15 ?? []).findIndex((g) => g.bugun));
    return simdiSatir && gorunur.includes(simdiSatir.i) ? simdiSatir.i : gorunur[0] ?? null;
  }, [tip, G15, simdiSatir, gorunur]);
  const simdiyeDon = useCallback(() => {
    const i = baslangic(); setSabit(true); vurgula(i);
    if (tip !== "15g" && bugunGun && dar) cizimRef.current?.querySelector(`svg[data-gun="${bugunGun.k}"]`)?.scrollIntoView({ block: "center" });
  }, [baslangic, vurgula, tip, bugunGun, dar]);

  const isaretciIndeks = useCallback((ev: React.PointerEvent): number | null => {
    const t = ev.target as Element;
    if (tip === "15g") {
      const h = t.closest?.(".vurgu-hedef") as SVGElement | null;
      if (h) return Number(h.dataset.i);
      const svg = cizimRef.current?.querySelector("svg[data-liste]");
      if (L15?.dar && svg) { const r = svg.getBoundingClientRect(); const i = Math.floor((ev.clientY - r.top - L15.topH) / L15.rowH); return i >= 0 && i < (G15?.length ?? 0) ? i : null; }
      return null;
    }
    let ps = t.closest?.("svg[data-gun]") as SVGSVGElement | null;
    if (!ps) { const a = document.elementFromPoint(ev.clientX, ev.clientY); ps = a?.closest?.("svg[data-gun]") as SVGSVGElement | null; if (!ps) return null; }
    const d = gunler[Number(ps.dataset.gun)], r = ps.getBoundingClientRect(), px = ev.clientX - r.left;
    if (!d || px < 0 || px > L.plotW) return null;
    const X = xOlcek(L, pencere.bas); let h = pencere.bas; while (h < pencere.bit - 1 && X(h + 1) <= px) h++;
    const s = d.pen.find((x) => x.saat === h);   // verisiz saatte (kısmi gün) okuma yok — son veri saatine kaymaz
    return s ? s.i : null;
  }, [tip, L15, G15, gunler, L, pencere]);

  useEffect(() => {
    const dis = (ev: PointerEvent) => { const k = kokRef.current; if (k && !k.contains(ev.target as Node)) { setSabit(false); setSec((e) => (e == null ? e : null)); setHedef(null); } };
    document.addEventListener("pointerdown", dis);
    return () => document.removeEventListener("pointerdown", dis);
  }, []);
  useEffect(() => { setSec(null); setSabit(false); setHedef(null); }, [tip, forecast]);

  const klavye = (ev: React.KeyboardEvent) => {
    const g = gorunur; if (!g.length) return;
    const i = sec, konum = i == null ? -1 : g.indexOf(i);
    const sonraki = (yon: number) => (konum >= 0 ? g[Math.min(g.length - 1, Math.max(0, konum + yon))] : baslangic());
    const gunAdim = tip === "15g" ? 7 : 24;
    let yeni: number | null = null;
    switch (ev.key) {
      case "ArrowRight": yeni = ev.shiftKey && i != null ? (g.includes(i + gunAdim) ? i + gunAdim : g[g.length - 1]) : sonraki(+1); break;
      case "ArrowLeft": yeni = ev.shiftKey && i != null ? (g.includes(i - gunAdim) ? i - gunAdim : g[0]) : sonraki(-1); break;
      case "Home": yeni = g[0]; break;
      case "End": yeni = g[g.length - 1]; break;
      case "Escape": kapat(); ev.preventDefault(); return;
      case "Enter": case " ": if (i != null) setSabit((s) => !s); ev.preventDefault(); return;
      default: return;
    }
    ev.preventDefault(); vurgula(yeni);
  };

  // ---- dışa aktarma (E3): CSV sütunları aynen; PNG = panel SVG'leri → canvas DPR 2 ----
  const exportCsv = () => {
    const head = ["ts_utc", "p10_kw", "p25_kw", "p50_kw", "p75_kw", "p90_kw", "gerceklesen_kw"];
    const aBy = new Map((actual ?? []).map((a) => [a.ts, a.kw]));
    const satirlar = forecast.map((p) => [p.ts, p.p10 ?? "", p.p25 ?? "", p.p50, p.p75 ?? "", p.p90 ?? "", aBy.get(p.ts) ?? ""].join(","));
    const blob = new Blob([[head.join(","), ...satirlar].join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = "pvquant_tahmin.csv"; a.click(); URL.revokeObjectURL(url);
  };
  const exportPng = async () => {
    const kap = cizimRef.current; if (!kap) return;
    const svgler = [...kap.querySelectorAll<SVGSVGElement>("svg")], kr = kap.getBoundingClientRect();
    if (!svgler.length) return;
    const DPR = 2, tuval = document.createElement("canvas"); tuval.width = Math.ceil(kr.width * DPR); tuval.height = Math.ceil(kr.height * DPR);
    const c = tuval.getContext("2d"); if (!c) return;
    c.scale(DPR, DPR); const yuzey = getComputedStyle(kap).getPropertyValue("--c-yuzey").trim(); if (yuzey) { c.fillStyle = yuzey; c.fillRect(0, 0, kr.width, kr.height); }
    const OZ = ["fill", "fill-opacity", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray", "stroke-linejoin", "stroke-linecap", "font-family", "font-size", "font-weight", "text-anchor", "paint-order", "opacity", "shape-rendering"];
    const stilleriGom = (kaynak: Element, kopya: Element) => {
      const kay = kaynak.querySelectorAll<SVGElement>("*"), kop = kopya.querySelectorAll<SVGElement>("*");
      kay.forEach((e, i) => { const cs = getComputedStyle(e); let st = ""; for (const o of OZ) st += `${o}:${cs.getPropertyValue(o)};`; kop[i].setAttribute("style", st); kop[i].removeAttribute("class"); });
    };
    const defsKaynak = kokRef.current?.querySelector("svg > defs") ?? null;   // desen kipi: <pattern> tanımları her panel kopyasına gömülür
    for (const svg of svgler) {
      const r = svg.getBoundingClientRect(), kopya = svg.cloneNode(true) as SVGSVGElement;
      stilleriGom(svg, kopya);
      if (defsKaynak) { const dk = defsKaynak.cloneNode(true) as Element; stilleriGom(defsKaynak, dk); kopya.prepend(dk); }
      kopya.setAttribute("xmlns", "http://www.w3.org/2000/svg");
      const img = new Image(); const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(kopya)], { type: "image/svg+xml;charset=utf-8" }));
      await new Promise<void>((res) => { img.onload = () => res(); img.onerror = () => res(); img.src = url; });
      c.drawImage(img, r.left - kr.left, r.top - kr.top, r.width, r.height); URL.revokeObjectURL(url);
    }
    const a = document.createElement("a"); a.href = tuval.toDataURL("image/png"); a.download = "pvquant_tahmin.png"; a.click();
  };
  const desenDegistir = useCallback(() => { setDesen((d) => { try { localStorage.setItem(DESEN_ANAHTARI, d ? "0" : "1"); } catch { /* özel pencere */ } return !d; }); }, []);

  // ---- ray satırları ve lejant ----
  const rayW = Math.max(120, W - (sec != null ? 180 : 0) - 8);
  const simdiSatirP = useMemo(() => varyantSec(simdiVaryantlari(ctx), gen, F, rayW), [ctx, gen, F, rayW, fontN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const bugunSatirP = useMemo(() => varyantSec(bugunVaryantlari(ctx), gen, F, rayW), [ctx, gen, F, rayW, fontN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const gunluk = tip === "15g";
  const bantDurum = useMemo(() => {
    const pen = gunluk ? v.satir : liste.flatMap((d) => d.pen);
    return { dis: pen.some((s) => s.p10 != null && s.p90 != null), ic: pen.some((s) => s.p25 != null && s.p75 != null) };
  }, [gunluk, v, liste]);
  const lejant: LejantOgesi[] = useMemo(() => {
    if (gunluk) {
      const o: LejantOgesi[] = [{ k: "p50k", uzun: "Σ saatlik P50 (soluk: geçmiş yayın)", kisa: "Σ saatlik P50" }];
      if ((G15 ?? []).some((g) => g.gecmis && g.olculen != null)) o.push({ k: "nok", uzun: "Ölçülen (gün)", kisa: "Ölçülen" });
      if (bantDurum.dis || bantDurum.ic) o.push({ k: "bantK", uzun: "Σ saatlik bant (üst sınır yaklaşımı)", kisa: "Σ saatlik bant" });
      return o;
    }
    const pen = liste.flatMap((d) => d.pen), o: LejantOgesi[] = [];
    if (pen.some((s) => !s.gecmis && s.p50 != null)) o.push({ k: "p50", uzun: "P50 güncel koşu", kisa: "P50" });
    if (pen.some((s) => s.gecmis && s.p50 != null)) o.push({ k: "p50g", uzun: "P50 geçmiş yayın", kisa: "P50 geçmiş" });
    if (pen.some((s) => s.olculen != null)) o.push({ k: "olc", uzun: "Ölçülen", kisa: "Ölçülen" });
    if (bantDurum.dis && bantDurum.ic) o.push({ k: "bant", uzun: "P25–P75 / P10–P90 (nominal)", kisa: "P25–P75 / P10–P90" });
    else if (bantDurum.dis) o.push({ k: "bantDis", uzun: "P10–P90 (nominal) · P25–P75 yok", kisa: "P10–P90" });
    else if (bantDurum.ic) o.push({ k: "bantIc", uzun: "P25–P75 (nominal) · P10–P90 yok", kisa: "P25–P75" });
    if (pen.some((s) => s.olcumBoslugu)) o.push({ k: "bos", uzun: "Ölçüm yok", kisa: "Ölçüm yok" });
    if (dogrulama) o.push({ k: "art", uzun: "ölçülen − P50 (bant P10−P50…P90−P50)", kisa: "ölçülen − P50" });
    return o;
  }, [gunluk, G15, liste, bantDurum, dogrulama]);
  const kalibV = useMemo(() => kalibrasyonVaryantlari(K, kunye?.mod ?? null, gunluk, bantDurum), [K, kunye?.mod, gunluk, bantDurum]);
  const lejantSecim = useMemo(() => {
    const lw = (kisa: boolean) => lejant.reduce((a, o) => a + 30 + gen(kisa ? o.kisa : o.uzun, F.eksen), 0);
    const kw = (t: string) => gen(t + " · ayrıntı", F.eksen) + 16;
    if (lw(true) + kw(kalibV[kalibV.length - 1]) > W) return { kisa: true, kalib: kalibV[0], sar: true };
    for (const t of kalibV) for (const kisa of [false, true]) if (lw(kisa) + kw(t) <= W) return { kisa, kalib: t, sar: false };
    return { kisa: true, kalib: kalibV[0], sar: true };
  }, [lejant, kalibV, gen, F, W, fontN]);   // eslint-disable-line react-hooks/exhaustive-deps

  // ---- aria (E7) ----
  const aria = useMemo(() => {
    if (bos) return "Tahmin verisi yok.";
    if (gunluk && G15) {
      const ileri = G15.filter((g) => !g.gecmis && g.p50 != null), m = ileri.reduce<typeof ileri[0] | null>((a, g) => (!a || (g.p50 as number) > (a.p50 as number) ? g : a), null);
      return `Günlük üretim tahmini, ${gunKisa(G15[0].ms, tz)} – ${gunKisa(G15[G15.length - 1].ms, tz)}.${m ? ` En yüksek Σ saatlik P50 ${gunKisa(m.ms, tz)}: ${enerji(m.p50, b, 0)}.` : ""} Ayrıntı için Tablo düğmesi.`;
    }
    const s = simdiSatir, pb = String(pencere.bas).padStart(2, "0");
    return `Saatlik üretim tahmini, ${liste.length > 1 ? `${gunKisa(liste[0].bas, tz)} – ${gunKisa(liste[liste.length - 1].bas, tz)}, her gün ayrı panel` : liste.length ? `${gunKisa(liste[0].bas, tz)}` : ""}, ` +
      `yalnız ${pb}:00–${pencere.bit}:00 gösteriliyor, gece değerleri 0.${s ? ` Şimdi ${saat(s.t, tz)}–${saat(s.bit, tz)}: P50 ${guc(nowValue ?? s.p50, b)}${s.p10 != null && s.p90 != null ? `, P10–P90 ${gucSayi(s.p10, b)}–${guc(s.p90, b)}` : ""}.` : ""}` +
      (B ? ` Bugün ölçülen ${enerji(B.olculenKwh, b)}, kalan tahmin Σ P50 ${enerji(B.kalanKwh, b)}.` : "") +
      ` ${bantDurum.dis ? "P10–P90 bandı" : bantDurum.ic ? "P25–P75 bandı" : "aralık yok"}. Ok tuşlarıyla saat saat gezilebilir; ayrıntı için Tablo düğmesi.`;
  }, [bos, gunluk, G15, tz, b, simdiSatir, pencere, liste, nowValue, B, bantDurum]);
  const canli = secIcerik ? `${secIcerik.baslik}: ` + secIcerik.degerler.map((d) => `${d.ad} ${d.v}`).join(", ") + ". " + secIcerik.not.map((n) => n.t).join(". ") : "";

  // ---- durumlar (E4) ----
  if (yukleniyor) return <div className="k2" data-k2-tema={koyu ? "koyu" : "acik"}><GrafikIskeleti yukseklik={height} /></div>;
  if (hata) return <div className="k2" data-k2-tema={koyu ? "koyu" : "acik"}><div className="bos-durum" style={{ minHeight: height }} role="status"><div className="bos-bas">Tahmin gösterilemiyor</div><p>{hata}</p></div></div>;
  if (bos) return <div className="k2" data-k2-tema={koyu ? "koyu" : "acik"}><div className="bos-durum" style={{ minHeight: Math.min(height, 140) }} role="status"><div className="bos-bas">Bu aralıkta tahmin verisi yok</div><p>Seçili ufukta kayıtlı tahmin saati bulunmadı; başka bir ufuk seçin ya da yeni tahmini bekleyin.</p></div></div>;

  const gc = tip === "paneller" ? tum.filter((d) => d.tamamenGecmis) : [];
  const katlaMetni = gc.length > 1 ? `${tarihKisa(gc[0].bas, tz).split(" ")[0]}–${tarihKisa(gc[gc.length - 1].bas, tz)}: ` : gc.length ? `${tarihKisa(gc[0].bas, tz)}: ` : "";
  const katlaDeger = gc.map((d) => (d.olculenKwh == null ? "–" : (d.eksikOlcum ? "≥" : "") + enerji(d.olculenKwh, b, 0).replace(/ .*$/, ""))).join(" · ");
  const E11 = v.sorun.bozukSira > 0 || v.sorun.bantsiz > 0 || !v.sorun.duzenli || pencere.sifirDisi > 0;

  return (
    <div ref={kokRef} className={"k2" + (dar ? " k2-dar" : "") + (desen ? " desen" : "")} data-k2-tema={koyu ? "koyu" : "acik"}>
      <svg width={0} height={0} aria-hidden="true" style={{ position: "absolute" }}>
        <defs>
          <pattern id="k2-desen-dis" width={6} height={6} patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect className="d-zemin-dis" width={6} height={6} /><line className="d-dis" x1={0} y1={0} x2={0} y2={6} strokeWidth={2} /></pattern>
          <pattern id="k2-desen-ic" width={5} height={5} patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect className="d-zemin-ic" width={5} height={5} /><line className="d-ic" x1={0} y1={0} x2={0} y2={5} strokeWidth={2} /></pattern>
        </defs>
      </svg>
      <header className="k2-bas">
        <div className="k2-araclar">
          {!gunluk && <button type="button" className="k2-dug k2-anahtar" aria-pressed={dogrulama} onClick={() => setDogrulama((x) => !x)} title="Geçmiş panellerin altında ölçülen − P50 şeridi">Doğrulama</button>}
          <button type="button" className="k2-dug" aria-pressed={tablo} aria-controls="k2-tablo" onClick={() => { setTablo((t) => !t); kapat(); }} title="Aynı veriyi tablo olarak göster (ekran okuyucu ve klavye)">{tablo ? "Grafik" : "Tablo"}</button>
          <button type="button" className="k2-dug" onClick={desenDegistir} aria-pressed={desen} title="Renk körlüğü için bant dolgularına desen">Desen</button>
          {features.exportButtons && <>
            <button type="button" className="k2-dug" onClick={() => { void exportPng(); }} title="Grafiği PNG olarak indir" disabled={tablo}>PNG</button>
            <button type="button" className="k2-dug" onClick={exportCsv} title="Seriyi CSV olarak indir">CSV</button>
          </>}
          <button type="button" className="k2-dug" aria-expanded={nasil} aria-controls="k2-nasil" onClick={() => setNasil((n) => !n)}>Nasıl okunur</button>
        </div>
      </header>
      <div className="k2-ray">
        <div style={{ minWidth: 0 }}>
          {secIcerik && !dar ? <SecimSatirlari ic={secIcerik} gunluk={gunluk} /> : <>
            <div className="r-sat r1"><ParcaSatiri v={simdiSatirP} /></div>
            <div className="r-sat r2"><ParcaSatiri v={bugunSatirP} /></div>
          </>}
        </div>
        {secIcerik && !dar && <div className="k2-ray-eylem"><button type="button" onClick={simdiyeDon}>Şimdi'ye dön</button><button type="button" aria-label="Okumayı kapat" onClick={kapat}>×</button></div>}
      </div>
      {tablo ? (
        <div id="k2-tablo"><TabloGorunumu v={v} gunler={gunler} G15={G15} b={b} tz={tz} B={B} yayinMs={yayinMs} aria={aria} /></div>
      ) : (
        <>
        {tip === "paneller" && L.dar && gc.length > 0 && (   /* role="img" kabının DIŞINDA: klavye ve ekran okuyucu erişir */
          <button type="button" className="k2-katla" aria-expanded={gecmisAcik} onClick={() => setGecmisAcik((x) => !x)}>
            <span>{katlaMetni}<span className="k-deg">{katlaDeger}{"\u00A0"}{b.enerji}</span> ölçülen</span><span className="k-eylem">{gecmisAcik ? "Gizle ▴" : "Göster ▾"}</span>
          </button>)}
        <div ref={cizimRef} className="k2-cizim" tabIndex={0} role="img" aria-label={aria} style={{ minHeight: Math.min(height, 200) }}
          onKeyDown={klavye}
          onPointerMove={(ev) => { if (ev.pointerType === "mouse" && sabit) return; const i = isaretciIndeks(ev); if (i != null && i !== sec) vurgula(i); }}
          onPointerDown={(ev) => { const i = isaretciIndeks(ev); if (ev.pointerType !== "mouse") { setSabit(i != null); vurgula(i); return; } setSabit(i != null && !(sabit && sec === i)); vurgula(i); }}
          onPointerLeave={(ev) => { if (ev.pointerType === "mouse" && !sabit && document.activeElement !== cizimRef.current) vurgula(null); }}
          onFocus={() => { if (sec == null) vurgula(baslangic()); }}
          onBlur={(ev) => { if (!sabit && !(ev.relatedTarget && kokRef.current?.contains(ev.relatedTarget as Node))) vurgula(null); }}>
          {gunluk && G15 && L15 && olcek15 ? <GunlukSerit G={G15} L={L15} olcek={olcek15} b={b} tz={tz} sec={sec} /> : <>
            
            <div className={"k2-paneller" + (L.dar ? " dar" : "")}>
              {liste.map((d, k) => {
                const secS = sec != null && satirGun.get(sec) === d ? (v.satir[sec]?.saat ?? null) : null;
                return <div key={d.gun} className="k2-panel" style={{ width: L.plotW }} data-gun={d.k}>
                  <GunPaneli d={d} L={L} olcek={olcek} pencere={pencere} acKw={plant.acCapacityKw} simdi={v.simdi} yayinMs={yayinMs} tz={tz} b={b} ufukSaat={kunye?.ufukSaat ?? null}
                    gen={gen} F={F} B={d.bugun ? B : null} ilkSutun={k % L.cols === 0} kesik={k % L.cols > 0} etiketler={k === 0} sonGun={d === gunler[gunler.length - 1]} dogrulama={dogrulama} artikOlcek={artikOlcek} secSaat={secS} />
                </div>;
              })}
            </div>
          </>}
        </div>
        </>
      )}
      <Lejant ogeler={lejant} kisa={lejantSecim.kisa} kalib={lejantSecim.kalib} sar={lejantSecim.sar} onAyrinti={() => setNasil(true)} />
      {E11 && <p className="k2-not">
        {v.sorun.bozukSira > 0 ? `${v.sorun.bozukSira} saatte aralık değerleri tutarsız (P10 ≤ P25 ≤ P50 ≤ P75 ≤ P90 sağlanmıyor); o saatlerde bant çizilmedi. ` : ""}
        {v.sorun.bantsiz > 0 ? `${v.sorun.bantsiz} saatin tahmininde aralık yok; o saatlerde yalnız P50 çizildi. ` : ""}
        {!v.sorun.duzenli ? "Zaman damgaları düzenli saatlik ızgaraya oturmuyor; saatler yerel saate göre yerleştirildi. " : ""}
        {pencere.sifirDisi > 0 ? <span className="u">{`${pencere.sifirDisi} saatte gündüz penceresi dışında sıfırdan büyük değer var (veri hatası kaydedildi). `}</span> : ""}
      </p>}
      {nasil && <NasilOkunur v={v} pencere={pencere} B={B} K={K} b={b} tz={tz} yayinMs={yayinMs} modEtiketi={kunye?.mod ?? null} gunluk={gunluk} />}
      {secIcerik && dar && !tablo && <YuzerOkuma ic={secIcerik} gunluk={gunluk} hedef={hedef} onSimdi={simdiyeDon} onKapat={kapat} />}
      <span className="sr" aria-live="polite">{canli}</span>
    </div>
  );
}
export default K2Grafik;
