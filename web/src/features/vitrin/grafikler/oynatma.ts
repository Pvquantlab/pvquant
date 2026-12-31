import { NOW_IDX_3D, type Mode } from "./temsiliVeri";

/** Canlı çizim motorunun durumu ve saati — saf mantık (React ve tarayıcı nesnesi yok; kare zamanı dışarıdan verilir, bu
 *  yüzden node:test içinde sahte saatle sınanır: test/vitrin/grafik-oynatma.test.ts). Referans telemetri tuvalinin durum
 *  nesnesi (`state`) ile kare döngüsünün ilerleme bölümünün birebir taşınmasıdır; alan adları kaynakla aynıdır.
 *  Döngü: grafik öncü noktanın ardından soldan sağa ÇİZİLİR (`drawing`) → sağ uçta tam dolu bekler (`hold`, 2400 ms) →
 *  yumuşakça söner (`fadeout`, 380 ms) → soldan yeniden başlar. Fare, parmak ya da klavye odağı çizimi kullanıcının konumuna
 *  kilitler (`hoverActive`); bırakılınca 1200 ms sonra akış kaldığı yerden sürer. Ok tuşları akışı duraklatır ve adım adım
 *  gezdirir. Hareket azaltma tercihinde hiç ilerlemez: grafik tam dolu açılır, imleç odak adımında durur.
 *  Gösterge: düğmeye tıklanan seri kapanır / açılır (`hidden`, görünüm başına tutulur: sekme değişince her sekme kendi
 *  durumunu korur); üzerine gelinen AÇIK seri öne çıkar (`isolatedLayer`), kapalı seri öne çıkarılamaz. */
export type Layer = "actual" | "forecast" | "band" | "kgup" | "diff" | "clearsky" | "eak";
export type Phase = "drawing" | "hold" | "fadeout";

export interface State {
  mode: Mode;
  isPlaying: boolean;
  /** Üzerine gelinen seri: yalnız o tam, ötekiler kısık çizilir. */
  isolatedLayer: Layer | null;
  /** İmlecin üzerinde durduğu seri denetimi (kapalı seri de olabilir: açılınca hemen öne çıkar). */
  hoverLayer: Layer | null;
  /** Göstergeden kapatılan seriler, görünüm başına. */
  hidden: Record<Mode, Layer[]>;
  phase: Phase;
  phaseMs: number;
  fadeAlpha: number;
  /** flow3d: 0..288, actual: 0..60. */
  activeIndex: number;
  /** Kare başına pürüzsüz kayan konum. */
  autoCursorPos: number;
  /** Üretim programı: tam saat indeksi (0..14) ve sürekli çizim konumu. */
  kgupHourIdx: number;
  kgupPos: number;
  hoverActive: boolean;
  /** Bırakılan imlecin akışa dönmesine kalan süre (ms); 0 ise sayaç kurulu değil. */
  resumeMs: number;
  pulsePhase: number;
  lastFrameTime: number;
}

export const HOLD_MS = 2400;
export const FADE_MS = 380;
export const RESUME_MS = 1200;
/** Çizim hızı: flow3d ve actual nokta / sn (≈ 9,5 sn ve ≈ 7,7 sn), kgup saat / sn (≈ 7,2 sn). */
export const SPEED = { flow3d: 30, actual: 7.8, kgup: 1.95 } as const;
/** Üretim programı ekseninin son saat indeksi (05:00 → 19:00). */
export const KGUP_LAST = 14;
/** Hareket azaltmada ve derleme kabuğunda okunan adım: akışta «Şimdi», öteki iki görünümde 12:00. */
export const odakAdimi = (mode: Mode) => (mode === "flow3d" ? NOW_IDX_3D : mode === "kgup" ? 7 : 28);

function basaSar(state: State, reduced: boolean) {
  state.phase = "drawing";
  state.phaseMs = 0;
  state.fadeAlpha = 1.0;
  state.activeIndex = reduced ? (state.mode === "flow3d" ? NOW_IDX_3D : 28) : 0;
  state.autoCursorPos = state.activeIndex;
  state.kgupHourIdx = reduced ? 7 : 0;
  state.kgupPos = state.kgupHourIdx;
}

export function createState(mode: Mode, reduced: boolean): State {
  const state: State = {
    mode, isPlaying: !reduced, isolatedLayer: null, hoverLayer: null, hidden: { flow3d: [], kgup: [], actual: [] }, phase: "drawing", phaseMs: 0, fadeAlpha: 1.0,
    activeIndex: 0, autoCursorPos: 0, kgupHourIdx: 0, kgupPos: 0, hoverActive: false, resumeMs: 0, pulsePhase: 0, lastFrameTime: 0,
  };
  basaSar(state, reduced);
  return state;
}

/** Sekme geçişi: yeni görünüm en soldan çizilir (hareket azaltmada odak adımında durur). */
export function setMode(state: State, mode: Mode, reduced: boolean) {
  state.mode = mode;
  state.isolatedLayer = null;
  state.hoverLayer = null;
  state.hoverActive = false;
  state.resumeMs = 0;
  basaSar(state, reduced);
}

/** Bir kare ilerletir (`ts` milisaniye, `n` nokta sayısı). Bir tur bittiğinde (sönme tamamlandı) true döner. */
export function advance(state: State, ts: number, n: number, reduced: boolean): boolean {
  const dt = state.lastFrameTime ? Math.min(0.05, (ts - state.lastFrameTime) / 1000) : 0.016;
  state.lastFrameTime = ts;
  state.pulsePhase += dt * 3.4;
  if (state.resumeMs > 0) {
    state.resumeMs -= dt * 1000;
    if (state.resumeMs <= 0) { state.resumeMs = 0; state.hoverActive = false; }
  }
  if (!state.isPlaying || state.hoverActive || reduced) return false;

  if (state.phase === "hold") {
    state.phaseMs += dt * 1000;
    if (state.phaseMs >= HOLD_MS) {
      state.phase = "fadeout";
      state.phaseMs = 0;
    }
  } else if (state.phase === "fadeout") {
    state.phaseMs += dt * 1000;
    state.fadeAlpha = Math.max(0, 1 - state.phaseMs / FADE_MS);
    if (state.phaseMs >= FADE_MS) {
      basaSar(state, false);
      return true;
    }
  } else {
    state.fadeAlpha = 1.0;
    if (state.mode === "kgup") {
      state.kgupPos += dt * SPEED.kgup;
      if (state.kgupPos >= KGUP_LAST) {
        state.kgupPos = KGUP_LAST;
        state.kgupHourIdx = KGUP_LAST;
        state.phase = "hold";
        state.phaseMs = 0;
      } else {
        state.kgupHourIdx = Math.round(state.kgupPos);
      }
    } else {
      state.autoCursorPos += dt * SPEED[state.mode];
      if (state.autoCursorPos >= n - 1) {
        state.autoCursorPos = n - 1;
        state.activeIndex = n - 1;
        state.phase = "hold";
        state.phaseMs = 0;
      } else {
        state.activeIndex = Math.round(state.autoCursorPos);
      }
    }
  }
  return false;
}

/** Fare / parmak: çizim, çizim alanındaki yatay orana (0–1) kilitlenir. */
export function handlePointer(state: State, ratio: number, n: number) {
  state.hoverActive = true;
  state.phase = "drawing";
  state.phaseMs = 0;
  state.fadeAlpha = 1.0;
  state.resumeMs = 0;
  if (state.mode === "kgup") {
    const hourFloat = Math.max(0, Math.min(KGUP_LAST, ratio * KGUP_LAST));
    state.kgupPos = hourFloat;
    state.kgupHourIdx = Math.round(hourFloat);
  } else {
    const idx = Math.round(Math.max(0, Math.min(1, ratio)) * (n - 1));
    state.activeIndex = idx;
    state.autoCursorPos = idx;
  }
}

/** Klavye odağı: imleç bulunduğu adımda kilitlenir (okunan değer kullanıcının altından kaymaz). */
export function handleFocus(state: State) {
  state.hoverActive = true;
  state.resumeMs = 0;
  if (state.phase !== "drawing") { state.phase = "drawing"; state.phaseMs = 0; state.fadeAlpha = 1.0; }
  state.kgupPos = state.kgupHourIdx;
  state.autoCursorPos = state.activeIndex;
}

/** Tutuş bırakıldı: RESUME_MS sonra akış kaldığı yerden sürer. Kare akmıyorsa (`hemen`) kilit hemen kalkar. */
export function handleLeave(state: State, hemen = false) {
  if (!state.hoverActive) return;
  if (hemen) { state.hoverActive = false; state.resumeMs = 0; } else state.resumeMs = RESUME_MS;
}

/** Klavye: ok tuşları akışı duraklatır ve adım adım gezdirir (akışta saat başı, günde çeyrek saat, programda saat).
 *  Home / End eksenin uçlarına götürür. İşlenen tuşta true döner. */
export function handleKey(state: State, key: string, n: number): boolean {
  const dir = key === "ArrowRight" ? 1 : key === "ArrowLeft" ? -1 : key === "End" ? n : key === "Home" ? -n : 0;
  if (dir === 0) return false;
  state.isPlaying = false;
  state.phase = "drawing";
  state.fadeAlpha = 1.0;
  if (state.mode === "kgup") {
    state.kgupHourIdx = Math.max(0, Math.min(KGUP_LAST, state.kgupHourIdx + dir));
    state.kgupPos = state.kgupHourIdx;
  } else {
    const step = state.mode === "flow3d" ? 4 : 1;
    state.activeIndex = Math.max(0, Math.min(n - 1, state.activeIndex + dir * step));
    state.autoCursorPos = state.activeIndex;
  }
  return true;
}

/** Seri açık mı (etkin görünümde göstergeden kapatılmamış mı). */
export const isVisible = (state: State, layer: Layer) => !state.hidden[state.mode].includes(layer);

/** Gösterge düğmesi: seriyi kapatır ya da geri açar. Kapanan seri öne çıkarılmışsa vurgu kalkar; imleç hâlâ düğmenin
 *  üzerindeyken geri açılan seri hemen öne çıkar. Yeni görünürlüğü döner. */
export function toggleLayer(state: State, layer: Layer): boolean {
  const gizli = state.hidden[state.mode], i = gizli.indexOf(layer);
  if (i >= 0) gizli.splice(i, 1); else gizli.push(layer);
  state.isolatedLayer = state.hoverLayer !== null && isVisible(state, state.hoverLayer) ? state.hoverLayer : null;
  return i >= 0;
}

/** Seri vurgusu: imleç bir seri denetiminin üzerine geldi (null: ayrıldı). Yalnız AÇIK seri öne çıkarılır; kapalı seri
 *  tuvalde bir şey kısmaz. Çizim değiştiyse true döner. */
export function isolate(state: State, layer: Layer | null): boolean {
  const yeni = layer !== null && isVisible(state, layer) ? layer : null;
  state.hoverLayer = layer;
  if (state.isolatedLayer === yeni) return false;
  state.isolatedLayer = yeni;
  return true;
}

/** Şeridin ve ekran okuyucunun okuduğu adım: akışta ve günde nokta indeksi, programda saat indeksi. */
export const activeStep = (state: State, n: number) =>
  state.mode === "kgup" ? Math.max(0, Math.min(KGUP_LAST, state.kgupHourIdx)) : Math.max(0, Math.min(n - 1, state.activeIndex));

/** React'e bildirilen durum: yalnız adım ya da denetim durumu değişince güncellenir. */
export interface OynatmaDurumu {
  adim: number;
  /** Akış sürüyor mu (düğme «Duraklat» mı gösterir). */
  oynuyor: boolean;
  /** Hareket serbest mi; değilse oynatma denetimi çizilmez. */
  hareket: boolean;
  /** Üzerine gelinen seri (gösterge öteki serileri kısar). */
  vurgu: Layer | null;
  /** Etkin görünümde göstergeden kapatılan seriler. */
  gizli: readonly Layer[];
}

/** Görünümün açılış durumu: derleme kabuğunda ve ilk karede şerit odak adımını okur. */
export const ilkDurum = (g: { odak: number }): OynatmaDurumu => ({ adim: g.odak, oynuyor: true, hareket: true, vurgu: null, gizli: [] });

/** Hero konsolunun sekme döndürme kuralı: kullanıcı bir sekme seçtiyse konsol o sekmede sabitlendidir; seçmediyse her turun
 *  sonunda sıradaki sekmeye geçer. Dönmeyecekse null. */
export function sonrakiSekme(secili: number, adet: number, sabitlendi: boolean): number | null {
  return sabitlendi ? null : (secili + 1) % adet;
}
