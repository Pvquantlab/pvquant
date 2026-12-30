import { useLayoutEffect, useMemo, useRef, useState, type FocusEvent, type KeyboardEvent, type PointerEvent } from "react";
import { TAM_DURUM, oynatmaMotoru, type Adimlar, type Motor, type OynatmaDurumu } from "./oynatma";
import { indeksBul } from "./olcek";

/** Canlı oynatma kancası: saf motoru (oynatma.ts) tarayıcıya bağlar.
 *   - IntersectionObserver: grafik ekrana girince akış başlar, çıkınca kare istenmez;
 *   - requestAnimationFrame: akışın tek saati (CSS canlandırması yok);
 *   - prefers-reduced-motion: açıkken hiç kare istenmez, grafik eksiksiz son karede kalır (tercih değişirse izlenir);
 *   - yazdırma: baskı öncesinde eksiksiz son kareye geçer (ekrana girmemiş grafik boş basılmaz);
 *   - tarama: fare üstündeyken, parmak basılıyken ya da klavye odağındayken akış durur, imleç altındaki saat dilimine
 *     kilitlenir (üç görünümde aynı kural: yatay konum → [s:00, s+1:00) dilimi).
 *  Sunucuda (derlemede HTML'e dökülen kabuk) etki çalışmaz: ilk kare her yerde TAM_DURUM'dur, React devraldığında değişmez. */
export interface CanliAyar {
  /** Çizilen görünüm (gorunum.ts modeli): adım sayısı, odak saati, sayfa adımı ve zaman eğrisi. */
  gorunum: Adimlar;
  baslangic: "bas" | "bekleme";
  dongu?: (tur: number) => void;
}

export function useCanliOynatma(ayar: CanliAyar) {
  const [durum, setDurum] = useState<OynatmaDurumu>(TAM_DURUM);
  const alan = useRef<HTMLDivElement>(null);
  const motor = useRef<Motor | null>(null);
  const guncel = useRef(ayar);
  const parmak = useRef(false);
  useLayoutEffect(() => { guncel.current = ayar; });

  useLayoutEffect(() => {
    const ilk = guncel.current;
    const m = oynatmaMotoru({
      baslangic: ilk.baslangic, adet: ilk.gorunum.adet, odak: ilk.gorunum.odak, sayfa: ilk.gorunum.sayfa, zaman: ilk.gorunum.zaman, bildir: setDurum,
      dongu: (tur) => guncel.current.dongu?.(tur),
      ortam: { simdi: () => performance.now(), kareIste: (geri) => requestAnimationFrame(geri), kareIptal: (k) => cancelAnimationFrame(k) },
    });
    motor.current = m;
    const tercih = typeof window.matchMedia === "function" ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
    const tercihDegisti = () => m.hareketAzalt(tercih?.matches === true);
    tercihDegisti();
    tercih?.addEventListener("change", tercihDegisti);
    // yazdırma: ekrana hiç girmemiş grafik boş tuvalde kalmasın — baskıda her grafik eksiksiz son karesiyle çıkar
    const baski = () => m.hareketAzalt(true);
    window.addEventListener("beforeprint", baski);
    window.addEventListener("afterprint", tercihDegisti);
    let gozlemci: IntersectionObserver | null = null;
    if (typeof IntersectionObserver === "undefined" || !alan.current) m.gorunur(true);
    else {
      gozlemci = new IntersectionObserver((kayitlar) => m.gorunur(kayitlar[kayitlar.length - 1].isIntersecting), { threshold: 0.2 });
      gozlemci.observe(alan.current);
    }
    setDurum(m.durum());
    return () => {
      tercih?.removeEventListener("change", tercihDegisti);
      window.removeEventListener("beforeprint", baski);
      window.removeEventListener("afterprint", tercihDegisti);
      gozlemci?.disconnect();
      m.yokEt();
      motor.current = null;
    };
  }, []);

  const sabit = useMemo(() => {
    const konum = (e: PointerEvent<HTMLDivElement>) => {
      const k = e.currentTarget.getBoundingClientRect();
      return indeksBul(k.width > 0 ? (e.clientX - k.left) / k.width : 0, guncel.current.gorunum.adet);
    };
    const birak = (e: PointerEvent<HTMLDivElement>) => {
      if (e.pointerType === "mouse") return;
      parmak.current = false;
      motor.current?.taramaBitir();
    };
    return {
      alan,
      dugme: () => motor.current?.dugme(),
      sifirla: (gorunum: Adimlar) => motor.current?.sifirla(gorunum),
      gecis: (uygula: () => Adimlar) => motor.current?.gecis(uygula),
      olaylar: {
        onPointerDown: (e: PointerEvent<HTMLDivElement>) => {
          if (e.pointerType !== "mouse") parmak.current = true;
          motor.current?.taramaBasla(konum(e));
        },
        onPointerMove: (e: PointerEvent<HTMLDivElement>) => {
          if (e.pointerType === "mouse" || parmak.current) motor.current?.taramaBasla(konum(e));
        },
        onPointerUp: birak,
        onPointerCancel: birak,
        onPointerLeave: (e: PointerEvent<HTMLDivElement>) => { if (e.pointerType === "mouse") motor.current?.taramaBitir(); },
        onFocus: (e: FocusEvent<HTMLDivElement>) => { if (e.currentTarget.matches(":focus-visible")) motor.current?.taramaBasla(guncel.current.gorunum.odak); },
        onBlur: () => motor.current?.taramaBitir(),
        onKeyDown: (e: KeyboardEvent<HTMLDivElement>) => { if (motor.current?.tus(e.key)) e.preventDefault(); },
      },
    };
  }, []);
  return { durum, ...sabit };
}

export type Canli = ReturnType<typeof useCanliOynatma>;
