/** K2S «Sürekli» kap bileşeni — 01.12 görsel düzeltme PROTOTİPİ (?grafik=surekli / localStorage pvq_grafik=surekli). Ürün yolu (K2Grafik)
 *  ve geri dönüşler değişmez. Aynı props (TahminGrafigiProps), aynı saf katman, aynı okuma rayı/lejant/tablo/nasıl okunur; fark: tek
 *  tam genişlik sürekli çizim (SurekliCizim), isteğe bağlı «Basamak» görünümü. 15 gün (daily) → K2Grafik. */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import "./k2.css";
import { GrafikIskeleti } from "../../features/sayfalar/parcalar";
import type { TahminGrafigiProps } from "../bilesen/TahminGrafigi";
import { yasTr } from "../../lib/bicim";
import { SAAT_MS, birimSec, bitSaat, enerji, guc, gucSayi, gunKisa, saat, toMs } from "./saf/bicim";
import { veriHazirla } from "./saf/veriHazirla";
import { pencereKur } from "./saf/pencere";
import { gunleriKur } from "./saf/gunModeli";
import { bugunAyrimi } from "./saf/bugunAyrimi";
import { kapsamaHesapla } from "./saf/kapsama";
import { eksenAdimlari } from "./saf/olcek";
import { gunIcerik, saatIcerik, type Baglam, type Icerik } from "./saf/okuma";
import { gunlukSerit } from "./saf/gunluk";
import { GunlukSutun, sutunYerlesim } from "./GunlukSutun";
import { fontlarKur, genKur } from "./olcum";
import { SurekliCizim, surekliYerlesim } from "./SurekliCizim";
import { Lejant, kalibrasyonVaryantlari, type LejantOgesi } from "./Lejant";
import { ParcaSatiri, SecimSatirlari, YuzerOkuma, varyantSec } from "./OkumaRayi";
import { TabloGorunumu } from "./TabloGorunumu";
import { NasilOkunur } from "./NasilOkunur";

const DESEN_ANAHTARI = "pvq_grafik_desen", BASAMAK_ANAHTARI = "pvq_grafik_basamak";
const oku = (k: string) => { try { return localStorage.getItem(k) === "1"; } catch { return false; } };
function useKoyu(override?: boolean): boolean {
  const bak = () => typeof document !== "undefined" && document.documentElement.dataset.tema === "koyu";
  const [koyu, setKoyu] = useState(bak);
  useEffect(() => { if (typeof document === "undefined") return; const g = new MutationObserver(() => setKoyu(bak())); g.observe(document.documentElement, { attributes: true, attributeFilter: ["data-tema"] }); return () => g.disconnect(); }, []);
  return override ?? koyu;
}

export function K2SGrafik(props: TahminGrafigiProps) {
  const { forecast, plant, nowMs, nowValue, mode, actual, gunes, dark, features = {}, height = 360, kunye, yukleniyor, hata } = props;
  const gunluk = mode === "daily";   // tur 4: 15 gün = günlük enerji sütunları (aynı kimlik)
  const kokRef = useRef<HTMLDivElement>(null), cizimRef = useRef<HTMLDivElement>(null);
  const koyu = useKoyu(dark);
  const [W, setW] = useState(0);
  const [aile, setAile] = useState("'Inter Variable', 'Inter', system-ui, sans-serif");
  const [fontN, setFontN] = useState(0);
  const [sec, setSec] = useState<number | null>(null);
  const [sabit, setSabit] = useState(false);
  const [tablo, setTablo] = useState(false);
  const [desen, setDesen] = useState(() => oku(DESEN_ANAHTARI));
  const [basamak, setBasamak] = useState(() => oku(BASAMAK_ANAHTARI));
  const [dogrulama, setDogrulama] = useState(false);
  const [nasil, setNasil] = useState(false);
  const [hedef, setHedef] = useState<{ top: number; bottom: number } | null>(null);
  const olc = useMemo(() => genKur(), []);
  const F = useMemo(() => fontlarKur(aile), [aile]);
  const gen = olc.gen;
  useLayoutEffect(() => {
    const k = kokRef.current; if (!k) return;
    const a = getComputedStyle(k).fontFamily; if (a) setAile(a);
    const olcW = () => { const cs = getComputedStyle(k); const w = Math.floor(k.clientWidth - parseFloat(cs.paddingLeft || "0") - parseFloat(cs.paddingRight || "0")); if (w > 0) setW((e) => (e === w ? e : w)); };
    olcW(); const ro = new ResizeObserver(olcW); ro.observe(k); return () => ro.disconnect();
  }, []);
  useEffect(() => { olc.sifirla(); }, [aile, olc]);
  useEffect(() => {
    if (typeof document === "undefined" || !document.fonts) return;
    let acik = true; document.fonts.ready.then(() => { if (acik) { olc.sifirla(); setFontN((n) => n + 1); } }).catch(() => {});
    return () => { acik = false; };
  }, [olc]);

  const tz = plant.timezone, yayinMs = kunye?.kosuZamani ? toMs(kunye.kosuZamani) : null;
  const dar = W > 0 && W < 600, bos = forecast.length === 0;
  const v = useMemo(() => veriHazirla({ forecast, actual, gunes, nowMs, tz, acKw: plant.acCapacityKw }), [forecast, actual, gunes, nowMs, tz, plant.acCapacityKw]);
  const b = useMemo(() => birimSec(Math.max(plant.acCapacityKw ?? 0, v.enBuyukKw)), [plant.acCapacityKw, v.enBuyukKw]);
  const pencere = useMemo(() => pencereKur(v), [v]);
  const tumGun = useMemo(() => ({ bas: 0, bit: 24, n: 24, gizliSaat: 0, sifirDisi: 0 }), []);
  const gunler = useMemo(() => gunleriKur(v, tumGun), [v, tumGun]);
  const bugunGun = useMemo(() => gunler.find((d) => d.bugun) ?? null, [gunler]);
  const B = useMemo(() => (bugunGun ? bugunAyrimi(bugunGun, v.simdi) : null), [bugunGun, v.simdi]);
  const K = useMemo(() => kapsamaHesapla(v), [v]);
  const simdiSatir = useMemo(() => v.satir.find((s) => s.suruyor) ?? null, [v]);
  const olcek = useMemo(() => eksenAdimlari(Math.max(plant.acCapacityKw ?? 0, v.enBuyukKw, 1) * 1.08, 6), [plant.acCapacityKw, v.enBuyukKw]);   // AC sınırı üstünde ~%6–10 pay
  const plotH = dar ? 240 : 360;   // masaüstü 320–360 px
  const L = useMemo(() => surekliYerlesim(W || 1160, plotH, v.satir.length, gen, F, olcek, b, dar), [W, plotH, v.satir.length, gen, F, olcek, b, dar, fontN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const G15 = useMemo(() => (gunluk ? gunlukSerit(v) : null), [gunluk, v]);
  const olcek15 = useMemo(() => (G15 ? eksenAdimlari(Math.max(1, ...G15.map((g) => Math.max(g.p90 ?? 0, g.p50 ?? 0, g.olculen ?? 0, (g.olculenSimdiyeKadar ?? 0) + (g.kalanP50 ?? 0)))) * 1.08, 6) : null), [G15]);
  const L15 = useMemo(() => (G15 && olcek15 ? sutunYerlesim(W || 1160, plotH, G15.length, gen, F, olcek15, b, dar) : null), [G15, olcek15, W, plotH, gen, F, b, dar, fontN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const artikOlcek = useMemo(() => {
    const gec = v.satir.filter((s) => s.gecmis && s.p50 != null);
    const am = Math.max(1, ...gec.map((s) => Math.max(Math.abs((s.p90 ?? s.p50 as number) - (s.p50 as number)), Math.abs((s.p50 as number) - (s.p10 ?? s.p50 as number)), s.olculen != null ? Math.abs(s.olculen - (s.p50 as number)) : 0)));
    return Math.ceil(am / olcek.adim) * olcek.adim;
  }, [v, olcek.adim]);
  const gorunur = useMemo(() => (gunluk ? (G15 ?? []).map((_, i) => i) : v.satir.map((s) => s.i)), [gunluk, G15, v]);
  const tazelik = useMemo(() => {
    if (bos) return null;
    if (v.sonOlcumMs === null) return { t: "ölçüm yok", bayat: false };
    const yas = Math.max(0, (nowMs - (v.sonOlcumMs + SAAT_MS)) / SAAT_MS);
    if (yas > 48) return { t: "son ölçüm " + yasTr(new Date(v.sonOlcumMs).toISOString(), nowMs) + " (bayat)", bayat: true };
    return { t: yas < 1.5 ? "ölçüm güncel" : `son ölçüm ${Math.round(yas)} sa önce`, bayat: false };
  }, [bos, v.sonOlcumMs, nowMs]);
  const ctx: Baglam = useMemo(() => ({ v, b, tz, yayinMs, simdiSatir, nowValue, bugunGun, B, modEtiketi: kunye?.mod ?? null, tazelik, pencere: tumGun }), [v, b, tz, yayinMs, simdiSatir, nowValue, bugunGun, B, kunye?.mod, tazelik, tumGun]);
  const secIcerik: Icerik | null = useMemo(() => (sec == null ? null : gunluk ? (G15?.[sec] ? gunIcerik(ctx, G15[sec]) : null) : v.satir[sec] ? saatIcerik(ctx, v.satir[sec]) : null), [sec, v, ctx, gunluk, G15]);

  const vurgula = useCallback((i: number | null) => {
    setSec(i); if (i == null) { setHedef(null); return; }
    const svg = cizimRef.current?.querySelector("svg[data-surekli]"); if (!svg) return;
    if (gunluk) { const r = svg.getBoundingClientRect(); setHedef({ top: r.top, bottom: r.bottom }); return; }
    const s = v.satir[i]; if (!s) return;
    const r = svg.getBoundingClientRect(), vs = [s.p90, s.p75, s.p50, s.p25, s.p10, s.olculen].filter((x): x is number => x != null);
    const Yv = (x: number) => L.padT + L.plotH - (x / olcek.tavan) * L.plotH;
    setHedef(vs.length ? { top: r.top + Yv(Math.max(...vs)) - 4, bottom: r.top + Yv(Math.min(...vs)) + 4 } : { top: r.top, bottom: r.bottom });
  }, [v, L, olcek, gunluk]);
  const kapat = useCallback(() => { setSabit(false); vurgula(null); }, [vurgula]);
  const baslangic = useCallback(() => (gunluk ? Math.max(0, (G15 ?? []).findIndex((g) => g.bugun)) : simdiSatir ? simdiSatir.i : gorunur[0] ?? null), [gunluk, G15, simdiSatir, gorunur]);
  const simdiyeDon = useCallback(() => { setSabit(true); vurgula(baslangic()); }, [baslangic, vurgula]);
  const isaretciIndeks = useCallback((ev: React.PointerEvent): number | null => {
    const svg = cizimRef.current?.querySelector("svg[data-surekli]"); if (!svg || !v.satir.length) return null;
    const r = svg.getBoundingClientRect(), px = ev.clientX - r.left;
    if (gunluk) { if (!L15 || !G15) return null; const i = Math.floor((px - L15.padL) / L15.cw); return i >= 0 && i < G15.length ? i : null; }
    const bas = v.satir[0].t, bit = v.satir[v.satir.length - 1].bit;
    if (px < L.padL || px > L.padL + L.plotW) return null;
    const ms = bas + ((px - L.padL) / L.plotW) * (bit - bas);
    const s = v.satir.find((x) => x.t <= ms && ms < x.bit);   // seride olmayan saatte okuma yok
    return s ? s.i : null;
  }, [v, L, gunluk, L15, G15]);
  useEffect(() => { const dis = (ev: PointerEvent) => { const k = kokRef.current; if (k && !k.contains(ev.target as Node)) { setSabit(false); setSec((e) => (e == null ? e : null)); setHedef(null); } }; document.addEventListener("pointerdown", dis); return () => document.removeEventListener("pointerdown", dis); }, []);
  useEffect(() => { setSec(null); setSabit(false); setHedef(null); }, [forecast]);
  const klavye = (ev: React.KeyboardEvent) => {
    const g = gorunur; if (!g.length) return;
    const i = sec, konum = i == null ? -1 : g.indexOf(i);
    const sonraki = (yon: number) => (konum >= 0 ? g[Math.min(g.length - 1, Math.max(0, konum + yon))] : baslangic());
    const adim = gunluk ? 7 : 24;
    let yeni: number | null = null;
    switch (ev.key) {
      case "ArrowRight": yeni = ev.shiftKey && i != null ? (g.includes(i + adim) ? i + adim : g[g.length - 1]) : sonraki(+1); break;
      case "ArrowLeft": yeni = ev.shiftKey && i != null ? (g.includes(i - adim) ? i - adim : g[0]) : sonraki(-1); break;
      case "Home": yeni = g[0]; break;
      case "End": yeni = g[g.length - 1]; break;
      case "Escape": kapat(); ev.preventDefault(); return;
      case "Enter": case " ": if (i != null) setSabit((s) => !s); ev.preventDefault(); return;
      default: return;
    }
    ev.preventDefault(); vurgula(yeni);
  };
  const exportCsv = () => {
    const head = ["ts_utc", "p10_kw", "p25_kw", "p50_kw", "p75_kw", "p90_kw", "gerceklesen_kw"], aBy = new Map((actual ?? []).map((a) => [a.ts, a.kw]));
    const satirlar = forecast.map((p) => [p.ts, p.p10 ?? "", p.p25 ?? "", p.p50, p.p75 ?? "", p.p90 ?? "", aBy.get(p.ts) ?? ""].join(","));
    const blob = new Blob([[head.join(","), ...satirlar].join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = "pvquant_tahmin.csv"; a.click(); URL.revokeObjectURL(url);
  };
  const exportPng = async () => {
    const svg = cizimRef.current?.querySelector<SVGSVGElement>("svg[data-surekli]"); if (!svg) return;
    const DPR = 2, r = svg.getBoundingClientRect(), tuval = document.createElement("canvas"); tuval.width = Math.ceil(r.width * DPR); tuval.height = Math.ceil(r.height * DPR);
    const c = tuval.getContext("2d"); if (!c) return; c.scale(DPR, DPR);
    const yuzey = getComputedStyle(svg).getPropertyValue("--c-yuzey").trim(); if (yuzey) { c.fillStyle = yuzey; c.fillRect(0, 0, r.width, r.height); }
    const OZ = ["fill", "fill-opacity", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray", "stroke-linejoin", "stroke-linecap", "font-family", "font-size", "font-weight", "text-anchor", "paint-order", "opacity", "shape-rendering"];
    const kopya = svg.cloneNode(true) as SVGSVGElement, kay = svg.querySelectorAll<SVGElement>("*"), kop = kopya.querySelectorAll<SVGElement>("*");
    kay.forEach((e, i) => { const cs = getComputedStyle(e); let st = ""; for (const o of OZ) st += `${o}:${cs.getPropertyValue(o)};`; kop[i].setAttribute("style", st); kop[i].removeAttribute("class"); });
    const defs = kokRef.current?.querySelector("svg > defs"); if (defs) { const dk = defs.cloneNode(true) as Element; const dKay = defs.querySelectorAll<SVGElement>("*"), dKop = dk.querySelectorAll<SVGElement>("*"); dKay.forEach((e, i) => { const cs = getComputedStyle(e); let st = ""; for (const o of OZ) st += `${o}:${cs.getPropertyValue(o)};`; dKop[i].setAttribute("style", st); dKop[i].removeAttribute("class"); }); kopya.prepend(dk); }
    kopya.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    const img = new Image(), url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(kopya)], { type: "image/svg+xml;charset=utf-8" }));
    await new Promise<void>((res) => { img.onload = () => res(); img.onerror = () => res(); img.src = url; });
    c.drawImage(img, 0, 0, r.width, r.height); URL.revokeObjectURL(url);
    const a = document.createElement("a"); a.href = tuval.toDataURL("image/png"); a.download = "pvquant_tahmin.png"; a.click();
  };
  const anahtar = (k: string, setter: (f: (d: boolean) => boolean) => void) => () => setter((d) => { try { localStorage.setItem(k, d ? "0" : "1"); } catch { /* özel pencere */ } return !d; });

  const rayW = Math.max(120, W - (sec != null ? 180 : 0) - 8);
  // tur 3: kompakt durum satırı — 1. satır Şimdi (hap · P50 · P10–P90), 2. satır Bugün (ölçülen · kalan Σ P50 · tahmini toplam); uzun açıklamalar dipnotta
  const simdiSatirP = useMemo(() => {
    const s = simdiSatir; if (!s) return [{ t: "Şimdi", f: "etiket" as const, hap: true }, { t: "bu saat için tahmin yok", f: "govde" as const }];
    const p50 = nowValue ?? s.p50, ay = { t: "·", f: "govde" as const, ay: true };
    const bant = s.p10 != null && s.p90 != null ? [ay, { t: "P10–P90", f: "govde" as const }, { t: `${gucSayi(s.p10, b)}–${guc(s.p90, b)}`, f: "govde" as const, b: true }] : s.p25 != null && s.p75 != null ? [ay, { t: "P25–P75", f: "govde" as const }, { t: `${gucSayi(s.p25, b)}–${guc(s.p75, b)}`, f: "govde" as const, b: true }] : [];
    return [{ t: `Şimdi ${saat(s.t, tz)}–${saat(s.bit, tz)}`, f: "etiket" as const, hap: true }, { t: "P50", cls: "p50", f: "govde" as const }, { t: guc(p50, b), cls: "p50", f: "ipucu" as const, b: true }, ...bant];
  }, [simdiSatir, nowValue, b, tz]);
  const bugunSatirP = useMemo(() => {
    if (!B || !bugunGun) return [{ t: "Bugün", f: "etiket" as const }, { t: "bugün için saatlik veri yok", f: "eksen" as const }];
    const ay = { t: "·", f: "govde" as const, ay: true }, ek = B.eksik ? "≥" : "";
    const uzun = [{ t: "Bugün", f: "etiket" as const }, { t: "Ölçülen", cls: "olc", f: "eksen" as const }, { t: ek + enerji(B.olculenKwh, b), cls: "olc", f: "ipucu" as const, b: true }, { t: `${saat(B.olcBas, tz)}–${saat(B.olcBit, tz)}`, cls: "olc", f: "eksen" as const }, ay,
      { t: "Kalan tahmin Σ P50", cls: "p50", f: "eksen" as const }, { t: enerji(B.kalanKwh, b), cls: "p50", f: "ipucu" as const, b: true }, { t: `${saat(B.kalanBas, tz)}–${bitSaat(B.kalanBit, bugunGun.takvimBit, tz)}`, cls: "p50", f: "eksen" as const }, ay,
      { t: "Tahmini gün toplamı", f: "eksen" as const }, { t: enerji(B.birlesikKwh, b), f: "ipucu" as const, b: true }, { t: "(ölçülen + kalan, gerçekleşen değil)", f: "eksen" as const }];
    const orta = uzun.filter((x) => !/^\(/.test(x.t));
    const kisa = [uzun[0], uzun[1], uzun[2], ay, { t: "Kalan Σ P50", cls: "p50", f: "eksen" as const }, uzun[6], ay, { t: "Tahmini toplam", f: "eksen" as const }, uzun[10]];
    return varyantSec([uzun, orta, kisa], gen, F, rayW);
  }, [B, bugunGun, b, tz, gen, F, rayW, fontN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const bantDurum = useMemo(() => ({ dis: v.satir.some((s) => s.p10 != null && s.p90 != null), ic: v.satir.some((s) => s.p25 != null && s.p75 != null) }), [v]);
  const lejant: LejantOgesi[] = useMemo(() => {
    const o: LejantOgesi[] = [];
    if (gunluk && G15) {
      if (G15.some((g) => !g.gecmis && !g.bugun && g.p50 != null)) o.push({ k: "sutunP50", uzun: "Σ saatlik P50 (gelecek gün)", kisa: "Σ P50" });
      if (G15.some((g) => (g.gecmis && g.olculen != null) || (g.bugun && (g.olculenSimdiyeKadar ?? 0) > 0))) o.push({ k: "sutunOlc", uzun: "Ölçülen enerji", kisa: "Ölçülen" });
      if (G15.some((g) => g.bugun && g.kalanP50 != null)) o.push({ k: "sutunKalan", uzun: "Kalan Σ P50 (bugün)", kisa: "Kalan Σ P50" });
      if (G15.some((g) => g.gecmis && g.p50 != null)) o.push({ k: "gecmisP50", uzun: "Σ P50 (o gün için yayımlanmış tahmin)", kisa: "Σ P50 geçmiş" });
      if (G15.some((g) => g.bantVar)) o.push({ k: "biyik", uzun: "Σ saatlik P10–P90 ve P25–P75 (üst sınır yaklaşımı; günlük kantil değil)", kisa: "Σ saatlik bant" });
      return o;
    }
    if (v.satir.some((s) => !s.gecmis && s.p50 != null)) o.push({ k: basamak ? "p50" : "p50s", uzun: "P50 güncel koşu", kisa: "P50" });
    if (v.satir.some((s) => s.gecmis && s.p50 != null)) o.push({ k: basamak ? "p50g" : "p50gs", uzun: "P50 geçmiş yayın", kisa: "P50 geçmiş" });
    if (v.satir.some((s) => s.olculen != null)) o.push({ k: basamak ? "olc" : "olcs", uzun: "Ölçülen", kisa: "Ölçülen" });
    if (bantDurum.ic) o.push({ k: "icTek", uzun: "P25–P75", kisa: "P25–P75" });
    if (bantDurum.dis) o.push({ k: "bantDis", uzun: "P10–P90", kisa: "P10–P90" });
    if (v.satir.some((s) => s.olcumBoslugu)) o.push({ k: "bos", uzun: "Ölçüm yok", kisa: "Ölçüm yok" });
    if (dogrulama) o.push({ k: "art", uzun: "ölçülen − P50 (bant P10−P50…P90−P50)", kisa: "ölçülen − P50" });
    return o;
  }, [v, bantDurum, dogrulama, basamak, gunluk, G15]);
  const kalibV = useMemo(() => kalibrasyonVaryantlari(K, kunye?.mod ?? null, gunluk, bantDurum), [K, kunye?.mod, gunluk, bantDurum]);
  const lejantSecim = useMemo(() => {
    const lw = (kisa: boolean) => lejant.reduce((a, o) => a + 32 + gen(kisa ? o.kisa : o.uzun, F.eksen), 0), kw = (t: string) => gen(t + " · ayrıntı", F.eksen) + 16;
    if (lw(true) + kw(kalibV[kalibV.length - 1]) > W) return { kisa: true, kalib: kalibV[0], sar: true };
    for (const t of kalibV) for (const kisa of [false, true]) if (lw(kisa) + kw(t) <= W) return { kisa, kalib: t, sar: false };
    return { kisa: true, kalib: kalibV[0], sar: true };
  }, [lejant, kalibV, gen, F, W, fontN]);   // eslint-disable-line react-hooks/exhaustive-deps
  const aria = useMemo(() => {
    if (bos) return "Tahmin verisi yok.";
    if (gunluk && G15) return `Günlük üretim tahmini, ${gunKisa(G15[0].ms, tz)} – ${gunKisa(G15[G15.length - 1].ms, tz)}; sütunlar Σ saatlik P50 ya da ölçülen enerji. Ayrıntı için Tablo düğmesi.`;
    const s = simdiSatir, ilk = v.satir[0], son = v.satir[v.satir.length - 1];
    return `Saatlik üretim tahmini, ${gunKisa(ilk.t, tz)} – ${gunKisa(son.t, tz)}, tek sürekli zaman serisi; değerler saatlik ortalama.${s ? ` Şimdi ${saat(s.t, tz)}–${saat(s.bit, tz)}: P50 ${guc(nowValue ?? s.p50, b)}${s.p10 != null && s.p90 != null ? `, P10–P90 ${gucSayi(s.p10, b)}–${guc(s.p90, b)}` : ""}.` : ""}` +
      (B ? ` Bugün ölçülen ${enerji(B.olculenKwh, b)}, kalan tahmin Σ P50 ${enerji(B.kalanKwh, b)}.` : "") + ` Ok tuşlarıyla saat saat gezilebilir; ayrıntı için Tablo düğmesi.`;
  }, [bos, v, tz, simdiSatir, nowValue, b, B, gunluk, G15]);
  const canli = secIcerik ? `${secIcerik.baslik}: ` + secIcerik.degerler.map((d) => `${d.ad} ${d.v}`).join(", ") + ". " + secIcerik.not.map((n) => n.t).join(". ") : "";
  const E11 = v.sorun.bozukSira > 0 || v.sorun.bantsiz > 0 || !v.sorun.duzenli;

  if (yukleniyor) return <div className="k2" data-k2-tema={koyu ? "koyu" : "acik"}><GrafikIskeleti yukseklik={height} /></div>;
  if (hata) return <div className="k2" data-k2-tema={koyu ? "koyu" : "acik"}><div className="bos-durum" style={{ minHeight: height }} role="status"><div className="bos-bas">Tahmin gösterilemiyor</div><p>{hata}</p></div></div>;
  if (bos) return <div className="k2" data-k2-tema={koyu ? "koyu" : "acik"}><div className="bos-durum" style={{ minHeight: Math.min(height, 140) }} role="status"><div className="bos-bas">Bu aralıkta tahmin verisi yok</div><p>Seçili ufukta kayıtlı tahmin saati bulunmadı; başka bir ufuk seçin ya da yeni tahmini bekleyin.</p></div></div>;
  return (
    <div ref={kokRef} className={"k2 k2s" + (dar ? " k2-dar" : "") + (desen ? " desen" : "")} data-k2-tema={koyu ? "koyu" : "acik"}>
      <svg width={0} height={0} aria-hidden="true" style={{ position: "absolute" }}><defs>
        <pattern id="k2-desen-dis" width={6} height={6} patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect className="d-zemin-dis" width={6} height={6} /><line className="d-dis" x1={0} y1={0} x2={0} y2={6} strokeWidth={2} /></pattern>
        <pattern id="k2-desen-ic" width={5} height={5} patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect className="d-zemin-ic" width={5} height={5} /><line className="d-ic" x1={0} y1={0} x2={0} y2={5} strokeWidth={2} /></pattern>
      </defs></svg>
      <header className="k2-bas">
        <div className="k2-araclar">
          <div className="sol">
            <button type="button" className="k2-dug" aria-pressed={tablo} aria-controls="k2-tablo" onClick={() => { setTablo((t) => !t); kapat(); }} title="Aynı veriyi tablo olarak göster">{tablo ? "Grafik" : "Tablo"}</button>
            {!gunluk && <button type="button" className="k2-dug k2-anahtar" aria-pressed={basamak} onClick={anahtar(BASAMAK_ANAHTARI, setBasamak)} title="Analitik görünüm: aralık sınırlarında basamak">Basamak</button>}
            {!gunluk && <button type="button" className="k2-dug k2-anahtar" aria-pressed={dogrulama} onClick={() => setDogrulama((x) => !x)} title="Çizimin altında ölçülen − P50 şeridi">Doğrulama</button>}
          </div>
          <div className="sag">
            <button type="button" className="k2-dug" onClick={anahtar(DESEN_ANAHTARI, setDesen)} aria-pressed={desen} title="Renk körlüğü için bant dolgularına desen">Desen</button>
            {features.exportButtons && <>
              <button type="button" className="k2-dug" onClick={() => { void exportPng(); }} title="Grafiği PNG olarak indir" disabled={tablo}>PNG</button>
              <button type="button" className="k2-dug" onClick={exportCsv} title="Seriyi CSV olarak indir">CSV</button>
            </>}
          </div>
        </div>
      </header>
      <div className="k2-ray k2-durum">
        <div style={{ minWidth: 0 }}>
          {secIcerik && !dar ? <SecimSatirlari ic={secIcerik} gunluk={gunluk} /> : <><div className="r-sat r1 d-sat"><ParcaSatiri v={simdiSatirP} /></div><div className="r-sat r2 d-sat d2"><ParcaSatiri v={bugunSatirP} /></div></>}
        </div>
        {secIcerik && !dar && <div className="k2-ray-eylem"><button type="button" onClick={simdiyeDon}>Şimdi'ye dön</button><button type="button" aria-label="Okumayı kapat" onClick={kapat}>×</button></div>}
      </div>
      {tablo ? <div id="k2-tablo"><TabloGorunumu v={v} gunler={gunler} G15={gunluk ? G15 : null} b={b} tz={tz} B={B} yayinMs={yayinMs} aria={aria} /></div> : (
        <div ref={cizimRef} className="k2-cizim k2-s-cizim" tabIndex={0} role="img" aria-label={aria}
          onKeyDown={klavye}
          onPointerMove={(ev) => { if (ev.pointerType === "mouse" && sabit) return; const i = isaretciIndeks(ev); if (i != null && i !== sec) vurgula(i); }}
          onPointerDown={(ev) => { const i = isaretciIndeks(ev); if (ev.pointerType !== "mouse") { setSabit(i != null); vurgula(i); return; } setSabit(i != null && !(sabit && sec === i)); vurgula(i); }}
          onPointerLeave={(ev) => { if (ev.pointerType === "mouse" && !sabit && document.activeElement !== cizimRef.current) vurgula(null); }}
          onFocus={() => { if (sec == null) vurgula(baslangic()); }}
          onBlur={(ev) => { if (!sabit && !(ev.relatedTarget && kokRef.current?.contains(ev.relatedTarget as Node))) vurgula(null); }}>
          {gunluk && G15 && L15 && olcek15 ? <GunlukSutun G={G15} L={L15} olcek={olcek15} b={b} tz={tz} gen={gen} F={F} sec={sec} />
            : <SurekliCizim v={v} gunler={gunler} L={L} olcek={olcek} b={b} tz={tz} acKw={plant.acCapacityKw} simdi={v.simdi} yayinMs={yayinMs} gen={gen} F={F} basamak={basamak} dogrulama={dogrulama} artikOlcek={artikOlcek} secI={sec} />}
        </div>)}
      <Lejant ogeler={lejant} kisa={lejantSecim.kisa} kalib={lejantSecim.kalib} sar={lejantSecim.sar} onAyrinti={() => setNasil((n) => !n)} />
      <p className="k2-dipnot">{gunluk ? "Günlük enerji · * kısmi gün" : basamak ? "Basamak: değer aralık boyunca sabit" : "Değerler saatlik ortalama (aralık başı damgası)"} · {yayinMs != null ? `yayın ${saat(yayinMs, tz)}` : "yayın zamanı yok"}{tazelik ? <> · <span className={tazelik.bayat ? "bayat" : undefined}>{tazelik.t}</span></> : null} · {lejantSecim.kalib} · <button type="button" onClick={() => setNasil((n) => !n)} aria-expanded={nasil} aria-controls="k2-nasil">nasıl okunur</button></p>
      {E11 && <p className="k2-not">
        {v.sorun.bozukSira > 0 ? `${v.sorun.bozukSira} saatte aralık değerleri tutarsız (P10 ≤ P25 ≤ P50 ≤ P75 ≤ P90 sağlanmıyor); o saatlerde bant çizilmedi. ` : ""}
        {v.sorun.bantsiz > 0 ? `${v.sorun.bantsiz} saatin tahmininde aralık yok; o saatlerde yalnız P50 çizildi. ` : ""}
        {!v.sorun.duzenli ? "Seride olmayan saatler var; çizgi ve bant orada kopar (ara değer yok). " : ""}
      </p>}
      {nasil && <NasilOkunur v={v} pencere={pencere} B={B} K={K} b={b} tz={tz} yayinMs={yayinMs} modEtiketi={kunye?.mod ?? null} gunluk={gunluk} />}
      {secIcerik && dar && !tablo && <YuzerOkuma ic={secIcerik} gunluk={gunluk} hedef={hedef} onSimdi={simdiyeDon} onKapat={kapat} />}
      <span className="sr" aria-live="polite">{canli}</span>
    </div>
  );
}
