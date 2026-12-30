import { useLayoutEffect, useMemo, useRef, useState, type FocusEvent, type KeyboardEvent, type PointerEvent } from "react";
import { ilkDurum, oynatmaMotoru, type Motor, type OynatmaDurumu } from "./oynatma";
import { imlecCiz, kutu, zeminCiz, type Seri } from "./cizim";
import type { GorunumModeli } from "./gorunum";

/** Canlı grafik kancası: saf motoru (oynatma.ts) ve saf çiziciyi (cizim.ts) tarayıcıya bağlar.
 *   - tuval cihaz piksel oranında boyutlanır (HiDPI'de keskin); boyut değişince yeniden çizilir (ResizeObserver);
 *   - grafiğin tamamı bir kez arka tuvale çizilir; her karede yalnız o görüntü ve imleç katmanı basılır (60 kare/sn);
 *   - React durumu yalnız ADIM değişince güncellenir (şerit ve ekran okuyucu); kare başına yeniden çizim React'ten geçmez;
 *   - IntersectionObserver: ekrandayken akar; requestAnimationFrame tek saattir (CSS canlandırması yok);
 *   - prefers-reduced-motion ve yazdırma: kare istenmez, imleç odak adımında durur;
 *   - fare üstündeyken, parmak basılıyken ya da klavye odağındayken imleç kullanıcıya sabitlenir.
 *  Sunucuda etki çalışmaz: şerit görünümün açılış durumunu (odak adımı) okur, tuval tarayıcıda ilk yerleşimde dolar. */
export interface CanliAyar {
  model: GorunumModeli;
  dongu?: (tur: number) => void;
}

export function useCanliOynatma(ayar: CanliAyar) {
  // durum, ait olduğu görünümle saklanır: görünüm değiştiği karede (motor devralmadan) eski adım yeni görünümde okunmaz
  const [kayit, setKayit] = useState<{ model: GorunumModeli; durum: OynatmaDurumu }>(() => ({ model: ayar.model, durum: ilkDurum(ayar.model) }));
  const durum = kayit.model === ayar.model ? kayit.durum : { ...kayit.durum, konum: 0, adim: 0, elde: false };
  const alan = useRef<HTMLDivElement>(null);
  const tuval = useRef<HTMLCanvasElement>(null);
  const motor = useRef<Motor | null>(null);
  const guncel = useRef(ayar);
  const cizim = useRef<{ zemin: HTMLCanvasElement | null; anahtar: string; vurgu: Seri | null; konum: number; son: OynatmaDurumu | null }>({ zemin: null, anahtar: "", vurgu: null, konum: 0, son: null });
  const parmak = useRef(false);
  const ilkModel = useRef(ayar.model);
  useLayoutEffect(() => { guncel.current = ayar; });

  const sabit = useMemo(() => {
    /** Tuvali boya: arka tuval (grafiğin tamamı) yalnız boyut, görünüm ya da vurgu değişince yenilenir. */
    const boya = () => {
      const t = tuval.current, c = t?.getContext("2d"), kap = alan.current, s = cizim.current;
      if (!t || !c || !kap) return;
      const w = kap.clientWidth, h = kap.clientHeight, oran = window.devicePixelRatio || 1, model = guncel.current.model;
      if (w === 0 || h === 0) return;
      const anahtar = `${model.tur}|${w}|${h}|${oran}|${s.vurgu}`;
      if (anahtar !== s.anahtar) {
        t.width = Math.round(w * oran); t.height = Math.round(h * oran);
        s.zemin ??= document.createElement("canvas");
        s.zemin.width = t.width; s.zemin.height = t.height;
        const z = s.zemin.getContext("2d");
        if (!z) return;
        z.setTransform(oran, 0, 0, oran, 0, 0);
        zeminCiz(z, model, { w, h }, s.vurgu);
        s.anahtar = anahtar;
      }
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.clearRect(0, 0, t.width, t.height);
      if (s.zemin) c.drawImage(s.zemin, 0, 0);
      c.setTransform(oran, 0, 0, oran, 0, 0);
      imlecCiz(c, model, { w, h }, s.konum);
    };
    /** Motorun her bildirimi: tuval hemen boyanır; React yalnız adım ya da denetim durumu değişince haberdar edilir. */
    const bildir = (d: OynatmaDurumu) => {
      const s = cizim.current, o = s.son;
      s.konum = d.konum; s.son = d;
      boya();
      if (!o || o.adim !== d.adim || o.oynuyor !== d.oynuyor || o.hareket !== d.hareket) setKayit({ model: guncel.current.model, durum: d });
    };
    const konum = (e: PointerEvent<HTMLDivElement>) => {
      const r = e.currentTarget.getBoundingClientRect(), k = kutu(guncel.current.model, { w: r.width, h: r.height });
      return (e.clientX - r.left - k.x0) / (k.x1 - k.x0);
    };
    const birak = (e: PointerEvent<HTMLDivElement>) => {
      if (e.pointerType === "mouse") return;
      parmak.current = false;
      motor.current?.birak();
    };
    return {
      alan, tuval, boya, bildir,
      dugme: () => motor.current?.dugme(),
      /** Seri vurgusu (gösterge üzerine gelince): yalnız o seri öne çıkar. */
      vurgula: (seri: Seri | null) => { if (cizim.current.vurgu === seri) return; cizim.current.vurgu = seri; boya(); },
      olaylar: {
        onPointerDown: (e: PointerEvent<HTMLDivElement>) => {
          if (e.pointerType !== "mouse") parmak.current = true;
          motor.current?.tara(konum(e));
        },
        onPointerMove: (e: PointerEvent<HTMLDivElement>) => {
          if (e.pointerType === "mouse" || parmak.current) motor.current?.tara(konum(e));
        },
        onPointerUp: birak,
        onPointerCancel: birak,
        onPointerLeave: (e: PointerEvent<HTMLDivElement>) => { if (e.pointerType === "mouse") motor.current?.birak(); },
        onFocus: (e: FocusEvent<HTMLDivElement>) => { if (e.currentTarget.matches(":focus-visible")) motor.current?.tara(cizim.current.konum); },
        onBlur: () => motor.current?.birak(),
        onKeyDown: (e: KeyboardEvent<HTMLDivElement>) => { if (motor.current?.tus(e.key)) e.preventDefault(); },
      },
    };
  }, []);

  useLayoutEffect(() => {
    const m = oynatmaMotoru({
      ...guncel.current.model, bildir: sabit.bildir, dongu: (tur) => guncel.current.dongu?.(tur),
      ortam: { simdi: () => performance.now(), kareIste: (geri) => requestAnimationFrame(geri), kareIptal: (k) => cancelAnimationFrame(k) },
    });
    motor.current = m;
    const tercih = typeof window.matchMedia === "function" ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
    const tercihDegisti = () => m.hareketAzalt(tercih?.matches === true);
    tercihDegisti();
    tercih?.addEventListener("change", tercihDegisti);
    const baski = () => m.hareketAzalt(true);
    window.addEventListener("beforeprint", baski);
    window.addEventListener("afterprint", tercihDegisti);
    const kap = alan.current;
    let gozlemci: IntersectionObserver | null = null;
    if (typeof IntersectionObserver === "undefined" || !kap) m.gorunur(true);
    else {
      gozlemci = new IntersectionObserver((kayitlar) => m.gorunur(kayitlar[kayitlar.length - 1].isIntersecting), { threshold: 0.2 });
      gozlemci.observe(kap);
    }
    const boyut = typeof ResizeObserver === "undefined" || !kap ? null : new ResizeObserver(sabit.boya);
    if (kap) boyut?.observe(kap);
    // yazı tipi sonradan gelirse tuvaldeki etiketler onunla yeniden çizilir
    let canli = true;
    void document.fonts?.ready.then(() => { if (canli) { cizim.current.anahtar = ""; sabit.boya(); } });
    sabit.bildir(m.durum());
    return () => {
      canli = false;
      tercih?.removeEventListener("change", tercihDegisti);
      window.removeEventListener("beforeprint", baski);
      window.removeEventListener("afterprint", tercihDegisti);
      gozlemci?.disconnect();
      boyut?.disconnect();
      m.yokEt();
      motor.current = null;
    };
  }, [sabit]);

  // görünüm değişti (hero sekmesi): motor yeni görünümü devralır, imleç en soldan akar
  useLayoutEffect(() => {
    if (ilkModel.current === ayar.model) return;
    ilkModel.current = ayar.model;
    cizim.current.son = null;
    motor.current?.sifirla(ayar.model, true);
  }, [ayar.model]);

  return { durum, alan: sabit.alan, tuval: sabit.tuval, dugme: sabit.dugme, vurgula: sabit.vurgula, olaylar: sabit.olaylar };
}

export type Canli = ReturnType<typeof useCanliOynatma>;
