import { useLayoutEffect, useMemo, useRef, useState, type FocusEvent, type KeyboardEvent, type PointerEvent } from "react";
import { flushSync } from "react-dom";
import { activeStep, advance, createState, handleFocus, handleKey, handleLeave, handlePointer, ilkDurum, isolate, setMode, toggleLayer, type Layer, type OynatmaDurumu, type State } from "./oynatma";
import { activePoint, padOf, renderFrame } from "./cizim";
import type { GorunumModeli } from "./gorunum";

/** Canlı grafik kancası: saf durum makinesini (oynatma.ts) ve saf çiziciyi (cizim.ts) tarayıcıya bağlar.
 *   - tuval cihaz piksel oranında boyutlanır (en çok 3; HiDPI'de keskin), boyut değişince yeniden ölçülür (ResizeObserver);
 *   - canlandırma saf requestAnimationFrame döngüsüdür: her karede durum ilerler ve tuvalin TAMAMI yeniden çizilir (60 kare/sn);
 *   - React durumu / üst şeridin DOM'u yalnız zaman damgası ya da değer GERÇEKTEN değişince güncellenir (`lastKpiSig`);
 *     kare başına yeniden çizim React'ten geçmez;
 *   - IntersectionObserver: döngü yalnız ekrandayken çalışır (işlemci ve pil harcamaz), dönünce kaldığı yerden sürer;
 *   - prefers-reduced-motion ve yazdırma: kare istenmez; grafik ilk kareden tam dolu ve sabittir, tarama yine çalışır;
 *   - fare üstündeyken, parmak basılıyken ya da klavye odağındayken çizim kullanıcının konumuna kilitlenir;
 *   - gösterge düğmesi seriyi kapatır / açar, üzerine gelinen açık seri öne çıkar; ikisi de aynı karede tuvale yansır.
 *  Sunucuda etki çalışmaz: şerit görünümün açılış durumunu (odak adımı) okur, tuval tarayıcıda ilk yerleşimde dolar. */
export interface CanliAyar {
  model: GorunumModeli;
  /** Bir tur bitti (sönme tamamlandı). true dönerse görünüm değişiyordur: bu karede eski görünüm yeniden çizilmez. */
  dongu?: () => boolean;
}

export function useCanliOynatma(ayar: CanliAyar) {
  // durum, ait olduğu görünümle saklanır: görünüm değiştiği karede (motor devralmadan) eski adım yeni görünümde okunmaz
  const [kayit, setKayit] = useState<{ model: GorunumModeli; durum: OynatmaDurumu }>(() => ({ model: ayar.model, durum: ilkDurum(ayar.model) }));
  const durum = kayit.model === ayar.model ? kayit.durum : { ...kayit.durum, adim: 0, vurgu: null, gizli: [] };
  const alan = useRef<HTMLDivElement>(null);
  const tuval = useRef<HTMLCanvasElement>(null);
  const guncel = useRef(ayar);
  const ic = useRef<{ state: State | null; cssW: number; cssH: number; kare: number | null; gorunur: boolean; azalt: boolean; lastKpiSig: string; parmak: boolean }>(
    { state: null, cssW: 0, cssH: 0, kare: null, gorunur: false, azalt: false, lastKpiSig: "", parmak: false });
  const ilkModel = useRef(ayar.model);
  useLayoutEffect(() => { guncel.current = ayar; });

  const sabit = useMemo(() => {
    const s = ic.current;
    /** Tuvali kabına ve cihaz piksel oranına göre ölç. */
    const olc = () => {
      const t = tuval.current, c = t?.getContext("2d"), kap = alan.current;
      if (!t || !c || !kap) return;
      const kutu = kap.getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 3);
      // tuval kabının GERÇEK ölçüsünde çizilir (alt sınır yalnız sıfır boyutu önler): dar telefonda görüntü sıkıştırılmaz
      s.cssW = Math.max(160, Math.floor(kutu.width)); s.cssH = Math.max(160, Math.floor(kutu.height));
      const w = Math.floor(s.cssW * dpr), h = Math.floor(s.cssH * dpr);
      if (t.width !== w || t.height !== h) { t.width = w; t.height = h; }
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    /** Üst şerit: React yalnız imza değişince haberdar edilir. `hemen`: kare döngüsünden ya da kullanıcı olayından gelen
     *  boyamada şerit ve tablo tuvalle AYNI karede işlenir (zaman hapı başlıktan bir adım önde görünmez). */
    const bildir = (hemen = false) => {
      const st = s.state, model = guncel.current.model;
      if (!st) return;
      const p = activePoint(model.veri, st);
      const gizli = st.hidden[st.mode];
      const sig = `${st.mode}:${p.fullLabel}:${p.actual}:${p.forecast}:${p.kgup}:${st.isPlaying}:${s.azalt}:${st.isolatedLayer}:${gizli.join()}`;
      if (sig === s.lastKpiSig) return;
      s.lastKpiSig = sig;
      const yaz = () => setKayit({ model, durum: { adim: activeStep(st, model.veri.points.length), oynuyor: st.isPlaying, hareket: !s.azalt, vurgu: st.isolatedLayer, gizli: [...gizli] } });
      if (hemen) flushSync(yaz); else yaz();
    };
    /** Tek kare çiz (durumu ilerletmeden). */
    const boya = (hemen = false) => {
      const c = tuval.current?.getContext("2d"), st = s.state;
      if (!c || !st || s.cssW === 0) return;
      renderFrame(c, guncel.current.model.veri, st, s.cssW, s.cssH, s.azalt);
      bildir(hemen);
    };
    const calisiyor = () => s.gorunur && !s.azalt;
    const kare = (ts: number) => {
      s.kare = null;
      const st = s.state;
      if (!st) return;
      const bitti = advance(st, ts, guncel.current.model.veri.points.length, s.azalt);
      if (!(bitti && guncel.current.dongu?.())) boya(true);
      planla();
    };
    function planla() {
      if (s.kare === null && calisiyor() && s.state) s.kare = requestAnimationFrame(kare);
    }
    const durdur = () => {
      if (s.kare !== null) { cancelAnimationFrame(s.kare); s.kare = null; }
      if (s.state) s.state.lastFrameTime = 0;
    };
    /** Durum döngünün dışında değişti: döngü akmıyorsa (ekran dışı, hareket azaltma) kare elle çizilir. */
    const sonra = () => { if (s.kare === null) boya(true); };
    const oran = (e: PointerEvent<HTMLDivElement>) => {
      const kutu = e.currentTarget.getBoundingClientRect(), pad = padOf(guncel.current.model.veri.mode, s.cssW);
      return Math.max(0, Math.min(1, (e.clientX - kutu.left - pad.left) / (s.cssW - pad.left - pad.right)));
    };
    const tara = (e: PointerEvent<HTMLDivElement>) => { if (s.state) { handlePointer(s.state, oran(e), guncel.current.model.veri.points.length); sonra(); } };
    const birak = () => { if (s.state) { handleLeave(s.state, !calisiyor()); sonra(); } };
    return {
      alan, tuval, olc, boya, planla, durdur,
      /** Duraklat / Oynat. */
      dugme: () => { if (s.state) { s.state.isPlaying = !s.state.isPlaying; sonra(); if (s.kare !== null) bildir(); } },
      /** Seri vurgusu (şerit ölçümü ya da gösterge üzerine gelince): yalnız o seri tam, ötekiler kısık çizilir. */
      vurgula: (seri: Layer | null) => { if (s.state && isolate(s.state, seri)) { sonra(); if (s.kare !== null) bildir(); } },
      /** Gösterge düğmesi: seriyi kapatır / açar. */
      gizle: (seri: Layer) => {
        if (!s.state) return;
        toggleLayer(s.state, seri);
        sonra();
        if (s.kare !== null) bildir();
      },
      olaylar: {
        onPointerDown: (e: PointerEvent<HTMLDivElement>) => { if (e.pointerType !== "mouse") s.parmak = true; tara(e); },
        onPointerMove: (e: PointerEvent<HTMLDivElement>) => { if (e.pointerType === "mouse" || s.parmak) tara(e); },
        onPointerUp: (e: PointerEvent<HTMLDivElement>) => { if (e.pointerType !== "mouse") { s.parmak = false; birak(); } },
        onPointerCancel: (e: PointerEvent<HTMLDivElement>) => { if (e.pointerType !== "mouse") { s.parmak = false; birak(); } },
        onPointerLeave: (e: PointerEvent<HTMLDivElement>) => { if (e.pointerType === "mouse") birak(); },
        onFocus: (e: FocusEvent<HTMLDivElement>) => { if (s.state && e.currentTarget.matches(":focus-visible")) { handleFocus(s.state); sonra(); } },
        onBlur: birak,
        onKeyDown: (e: KeyboardEvent<HTMLDivElement>) => {
          if (!s.state || !handleKey(s.state, e.key, guncel.current.model.veri.points.length)) return;
          e.preventDefault();
          sonra();
        },
      },
    };
  }, []);

  useLayoutEffect(() => {
    const s = ic.current;
    const tercih = typeof window.matchMedia === "function" ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
    /** Hareket azaltma (ya da yazdırma): grafik tam dolu ve sabit; tercih kalkınca çizim en soldan başlar. */
    const azalt = (evet: boolean) => {
      if (s.state && s.azalt === evet) return;
      s.azalt = evet;
      const mode = guncel.current.model.veri.mode;
      if (s.state) { setMode(s.state, mode, evet); s.state.isPlaying = !evet; } else s.state = createState(mode, evet);
      if (evet) sabit.durdur(); else sabit.planla();
      sabit.boya();
    };
    const tercihDegisti = () => azalt(tercih?.matches === true);
    sabit.olc();
    tercihDegisti();
    tercih?.addEventListener("change", tercihDegisti);
    const baski = () => azalt(true);
    window.addEventListener("beforeprint", baski);
    window.addEventListener("afterprint", tercihDegisti);
    const kap = alan.current;
    const gor = (evet: boolean) => { s.gorunur = evet; if (evet) sabit.planla(); else sabit.durdur(); };
    let gozlemci: IntersectionObserver | null = null;
    if (typeof IntersectionObserver === "undefined" || !kap) gor(true);
    else {
      gozlemci = new IntersectionObserver((kayitlar) => gor(kayitlar[kayitlar.length - 1].isIntersecting), { threshold: 0.2 });
      gozlemci.observe(kap);
    }
    const boyut = typeof ResizeObserver === "undefined" || !kap ? null : new ResizeObserver(() => { sabit.olc(); sabit.boya(); });
    if (kap) boyut?.observe(kap);
    // yazı tipi sonradan gelirse tuvaldeki etiketler onunla yeniden çizilir
    let canli = true;
    void document.fonts?.ready.then(() => { if (canli) sabit.boya(); });
    return () => {
      canli = false;
      tercih?.removeEventListener("change", tercihDegisti);
      window.removeEventListener("beforeprint", baski);
      window.removeEventListener("afterprint", tercihDegisti);
      gozlemci?.disconnect();
      boyut?.disconnect();
      sabit.durdur();
      s.state = null;
    };
  }, [sabit]);

  // görünüm değişti (hero sekmesi): yeni görünüm en soldan çizilir
  useLayoutEffect(() => {
    if (ilkModel.current === ayar.model) return;
    ilkModel.current = ayar.model;
    const s = ic.current;
    if (!s.state) return;
    setMode(s.state, ayar.model.veri.mode, s.azalt);
    s.lastKpiSig = "";
    sabit.olc();
    sabit.boya();
  }, [ayar.model, sabit]);

  return { durum, alan: sabit.alan, tuval: sabit.tuval, dugme: sabit.dugme, vurgula: sabit.vurgula, gizle: sabit.gizle, olaylar: sabit.olaylar };
}

export type Canli = ReturnType<typeof useCanliOynatma>;
