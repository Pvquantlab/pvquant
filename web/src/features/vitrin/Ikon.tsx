/** Vitrin simge dili (30.12.2026) — tek aile, tek ızgara, tek ağırlık.
 *  - Bütün simgeler Tabler Icons ailesindendir (sürüm 3.64.0, «outline» takımı): yol verisi resmî SVG dosyalarından AYNEN
 *    alınmıştır; hiçbir yol elle çizilmemiş ya da değiştirilmemiştir. Her satırın yorumu özgün Tabler adını verir.
 *  - Her simge TEK güçlü silüettir (küçük boyutta birkaç nesneyi yan yana sıkıştıran çizim yok); 20–24 px okuma boyutunda
 *    seçilmiştir.
 *  - Izgara 24 × 24 birim, çizgi 2 birim, uç ve köşe yuvarlak (ailenin kendi ölçüsü). Kalınlık ve renk yalnız CSS'ten
 *    gelir (.vt-ikon); çizimde stroke / fill niteliği yazılmaz. Menü rozetinde ve hero karosunda simge 24 px çizilir
 *    (çizgi tam 2 px, kenarlar piksel sınırında); kart rozetinde 28 px, dosya satırında 20 px. 20 px altı kullanılmaz.
 *  - Renk currentColor: her yüzeyde koyu lacivert (başlıkla aynı mürekkep). Kart ve menü simgeleri nötr zeminli, ince
 *    kenarlı kare rozette durur (IkonKaro); hero karoları aynı karenin turuncu dolgulu hâlidir. Eylem rengi (turuncu)
 *    yalnız etkileşimli okta kalır.
 *  - Simgeler süstür (aria-hidden): anlam her zaman yanındaki başlıkta yazılıdır. Satır içi stil yok.
 *
 *  Tabler Icons — MIT License — Copyright (c) 2020-2026 Paweł Kuna — https://github.com/tabler/tabler-icons
 *  Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
 *  documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
 *  rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
 *  persons to whom the Software is furnished to do so, subject to the following conditions: The above copyright notice
 *  and this permission notice shall be included in all copies or substantial portions of the Software.
 *  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
 *  WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
 *  COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
 *  OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE. */
const CIZIM = {
  /* ── ürün ve yöntem ── */
  /** Saatlik tahmin: taban çizgisi üstünde üretim eğrisi — Tabler `chart-line`. */
  tahmin: ["M4 19l16 0", "M4 15l4 -6l4 2l4 -5l4 4"],
  /** Aralık: alt ve üst sınır arasındaki açıklık — Tabler `arrows-vertical`. */
  aralik: ["M8 7l4 -4l4 4", "M8 17l4 4l4 -4", "M12 3l0 18"],
  /** Üretim programı (KGÜP): işaretli gün — Tabler `calendar-event`. */
  program: ["M4 7a2 2 0 0 1 2 -2h12a2 2 0 0 1 2 2v12a2 2 0 0 1 -2 2h-12a2 2 0 0 1 -2 -2l0 -12", "M16 3l0 4", "M8 3l0 4", "M4 11l16 0", "M8 15h2v2h-2l0 -2"],
  /** Uzlaştırma kalemleri: terazi — Tabler `scale`. */
  uzlastirma: ["M7 20l10 0", "M6 6l6 -1l6 1", "M12 3l0 17", "M9 12l-3 -6l-3 6a3 3 0 0 0 6 0", "M21 12l-3 -6l-3 6a3 3 0 0 0 6 0"],
  /** Dönem raporu: yazılı belge — Tabler `file-text`. */
  rapor: ["M14 3v4a1 1 0 0 0 1 1h4", "M17 21h-10a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2h7l5 5v11a2 2 0 0 1 -2 2", "M9 9l1 0", "M9 13l6 0", "M9 17l6 0"],
  /** Santrale özel kalibrasyon: ibreli gösterge — Tabler `gauge`. */
  kalibrasyon: ["M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0", "M11 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0", "M13.41 10.59l2.59 -2.59", "M7 12a5 5 0 0 1 5 -5"],
  /** Değişmeyen kayıt: kayıt listesi — Tabler `clipboard-list`. */
  kayit: ["M9 5h-2a2 2 0 0 0 -2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2 -2v-12a2 2 0 0 0 -2 -2h-2", "M9 5a2 2 0 0 1 2 -2h2a2 2 0 0 1 2 2a2 2 0 0 1 -2 2h-2a2 2 0 0 1 -2 -2", "M9 12l.01 0", "M13 12l2 0", "M9 16l.01 0", "M13 16l2 0"],
  /** Tarihli kural motoru: tokmak — Tabler `gavel`. */
  kural: ["M13 10l7.383 7.418c.823 .82 .823 2.148 0 2.967a2.11 2.11 0 0 1 -2.976 0l-7.407 -7.385", "M6 9l4 4", "M13 10l-4 -4", "M3 21h7", "M6.793 15.793l-3.586 -3.586a1 1 0 0 1 0 -1.414l2.293 -2.293l.5 .5l3 -3l-.5 -.5l2.293 -2.293a1 1 0 0 1 1.414 0l3.586 3.586a1 1 0 0 1 0 1.414l-2.293 2.293l-.5 -.5l-3 3l.5 .5l-2.293 2.293a1 1 0 0 1 -1.414 0"],
  /** Alarm kuralları: zil — Tabler `bell`. */
  alarm: ["M10 5a2 2 0 1 1 4 0a7 7 0 0 1 4 6v3a4 4 0 0 0 2 3h-16a4 4 0 0 0 2 -3v-3a7 7 0 0 1 4 -6", "M9 17v1a3 3 0 0 0 6 0v-1"],
  /** Kurulumsuz başlangıç: fiş — Tabler `plug`. */
  kurulum: ["M9.785 6l8.215 8.215l-2.054 2.054a5.81 5.81 0 1 1 -8.215 -8.215l2.054 -2.054", "M4 20l3.5 -3.5", "M15 4l-3.5 3.5", "M20 9l-3.5 3.5"],
  /** Veri güvenliği: kilit — Tabler `lock`. */
  veri: ["M5 13a2 2 0 0 1 2 -2h10a2 2 0 0 1 2 2v6a2 2 0 0 1 -2 2h-10a2 2 0 0 1 -2 -2v-6", "M11 16a1 1 0 1 0 2 0a1 1 0 0 0 -2 0", "M8 11v-4a4 4 0 1 1 8 0v4"],
  /** Dosya ve API ile dışa aktarım: indirme — Tabler `download`. */
  disaAktar: ["M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2 -2v-2", "M7 11l5 5l5 -5", "M12 4l0 12"],
  /** Gün içi güncelleme: yenileme — Tabler `refresh`. */
  guncelleme: ["M20 11a8.1 8.1 0 0 0 -15.5 -2m-.5 -4v4h4", "M4 13a8.1 8.1 0 0 0 15.5 2m.5 4v-4h-4"],
  /* ── kullanım alanları ── */
  /** Program teslimi: onaylı dosya — Tabler `file-check`. */
  teslim: ["M14 3v4a1 1 0 0 0 1 1h4", "M17 21h-10a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2h7l5 5v11a2 2 0 0 1 -2 2", "M9 15l2 2l4 -4"],
  /** Gün öncesi seviye seçimi: yatay seviye kaydırıcıları — Tabler `adjustments-horizontal`. */
  seviye: ["M12 6a2 2 0 1 0 4 0a2 2 0 1 0 -4 0", "M4 6l8 0", "M16 6l4 0", "M6 12a2 2 0 1 0 4 0a2 2 0 1 0 -4 0", "M4 12l2 0", "M10 12l10 0", "M15 18a2 2 0 1 0 4 0a2 2 0 1 0 -4 0", "M4 18l11 0", "M19 18l1 0"],
  /** Operasyon nöbeti: izleme nabzı — Tabler `activity`. */
  nobet: ["M3 12h4l3 8l4 -16l3 8h4"],
  /** Finansman ön değerlendirmesi: sütun grafiği — Tabler `chart-bar`. */
  finans: ["M3 13a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v6a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -6", "M15 9a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v10a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -10", "M9 5a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v14a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1l0 -14", "M4 20h14"],
  /** Lisanslı GES: güneş paneli dizisi — Tabler `solar-panel`. */
  lisansli: ["M4.28 14h15.44a1 1 0 0 0 .97 -1.243l-1.5 -6a1 1 0 0 0 -.97 -.757h-12.44a1 1 0 0 0 -.97 .757l-1.5 6a1 1 0 0 0 .97 1.243", "M4 10h16", "M10 6l-1 8", "M14 6l1 8", "M12 14v4", "M7 18h10"],
  /** Lisanssız GES: sanayi tesisi — Tabler `building-factory-2`. */
  lisanssiz: ["M3 21h18", "M5 21v-12l5 4v-4l5 4h4", "M19 21v-8l-1.436 -9.574a.5 .5 0 0 0 -.495 -.426h-1.145a.5 .5 0 0 0 -.494 .418l-1.43 8.582", "M9 17h1", "M14 17h1"],
  /* ── hero ve gezinme ── */
  /** Güneş — Tabler `sun`. */
  gunes: ["M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0", "M3 12h1m8 -9v1m8 8h1m-9 8v1m-6.4 -15.4l.7 .7m12.1 -.7l-.7 .7m0 11.4l.7 .7m-12.1 -.7l-.7 .7"],
  /** Açılır liste oku — Tabler `chevron-down`. */
  asagi: ["M6 9l6 6l6 -6"],
} as const satisfies Record<string, readonly string[]>;

export type IkonAdi = keyof typeof CIZIM;

export function Ikon({ ad, sinif }: { ad: IkonAdi; sinif?: string }) {
  return (
    <svg className={sinif ? `vt-ikon ${sinif}` : "vt-ikon"} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {CIZIM[ad].map((yol) => <path key={yol} d={yol} />)}
    </svg>
  );
}

/** Kare rozet içinde simge (kart başlıkları): 48 × 48 nötr zeminli, ince kenarlı kare; içinde 28 px simge. */
export function IkonKaro({ ad, sinif }: { ad: IkonAdi; sinif?: string }) {
  return <span className={sinif ? `vt-simge-karo ${sinif}` : "vt-simge-karo"}><Ikon ad={ad} /></span>;
}

/** Düğme ve bağlantı oku (yazı rengini alır). */
export function Ok() {
  return (
    <svg className="vt-ok" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M2.5 8h11M9.5 4l4 4-4 4" />
    </svg>
  );
}

/** Liste onay imi. */
export function Onay() {
  return (
    <svg className="vt-onay__im" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="m2.5 8.5 3.5 3.5 7.5-8" />
    </svg>
  );
}
