import { EAK_VAL, type Nokta, type VeriSeti } from "./temsiliVeri";
import { evalMonotoneY, roundRectPath, traceMonotoneCurve, type Pt } from "./olcek";
import { activeStep, type Layer, type State } from "./oynatma";

/** Tuval çizicisi (Canvas 2D) — saf: yalnız verilen bağlama çizer; tarayıcı nesnesi, React ve dış kütüphane yok. Ölçüler
 *  CSS pikselidir; bağlam çağırandan önce cihaz piksel oranıyla ölçeklenmiştir (HiDPI'de keskin).
 *  Referans telemetri tuvalinin koyu terminal görünümünün (`THEMES.dark`) ve kare çiziminin (`renderFrame`) birebir
 *  taşınmasıdır; palet anahtarları, katman sırası, kalınlıklar ve yardımcı adları kaynakla aynıdır.
 *  SIFIR ÖN-ÇİZİM: tuvalde yalnız yatay ızgara, Y ekseni ve (programda) EAK tavanı sabittir; veri katmanlarının tamamı öncü
 *  noktanın konumunda kırpılır (`revealX`) — noktanın sağında silüet ya da ön-çizim yoktur.
 *  Renk sözleşmesi: mavi = tahmin / program / kötümser–iyimser, kehribar = YALNIZ gerçekleşen; fazla üretim yeşil, eksik
 *  üretim gül. Değerler vitrin.css'teki tuval jetonlarıyla aynıdır (bekçi: test/vitrin/tasarim.test.ts). */
export const THEMES = {
  dark: {
    bg: "#0E1826",
    grid: "rgba(248, 250, 252, 0.065)",
    axisBase: "rgba(248, 250, 252, 0.20)",
    axisText: "#94A3B8",
    pillBg: "#38BDF8",
    pillText: "#071324",
    forecastTint: "rgba(56, 189, 248, 0.035)",
    clearSkyStroke: "rgba(253, 224, 71, 0.24)",
    amber: "#F59E0B",
    amberStroke: "rgba(251, 191, 36, 0.90)",
    amberTop: "rgba(245, 158, 11, 0.32)",
    amberMid: "rgba(245, 158, 11, 0.15)",
    amberBot: "rgba(245, 158, 11, 0.02)",
    blue: "#38BDF8",
    blueBand: "rgba(56, 189, 248, 0.22)",
    blueGlowTop: "rgba(56, 189, 248, 0.18)",
    blueGlowBot: "rgba(56, 189, 248, 0.00)",
    surplusFill: "rgba(52, 211, 153, 0.22)",
    deficitFill: "rgba(251, 113, 133, 0.20)",
    eakStroke: "rgba(148, 163, 184, 0.45)",
    eakBadgeBg: "#24344D",
    eakBadgeText: "#F8FAFC",
    nowLine: "rgba(248, 250, 252, 0.34)",
    nowPillBg: "#F8FAFC",
    nowPillText: "#0E1826",
    crosshair: "rgba(248, 250, 252, 0.38)",
  },
} as const;

type Cizer = CanvasRenderingContext2D;
/** Tuvaldeki iki yazı: eksen (500, 11 px) ve haplar / rozet (600, 10,5 px). */
const FONT_AXIS = '500 11px "IBM Plex Sans", "IBM Plex Sans Yedek", system-ui, sans-serif';
const FONT_PILL = '600 10.5px "IBM Plex Sans", "IBM Plex Sans Yedek", system-ui, sans-serif';
/** Üzerine gelinen seri dışındakilerin açıklığı. */
export const DIM_ALPHA = 0.16;
/** EAK rozetinin metni ve genişliği: sınır değeri veriden okunur. */
export const eakRozeti = () => "EAK %" + EAK_VAL;
const EAK_BADGE_W = 58;

/** Boşluklar: programda sağda EAK rozetine yer açılır. İmleç dönüşümü de bunu okur. Dar tuvalde sol boşluk, Y ekseninin en
 *  geniş etiketi (yüzde işaretli tavan) kırpılmadan sığacak kadardır. */
export function padOf(mode: VeriSeti["mode"], cssW: number) {
  return { top: 32, right: mode === "kgup" ? (cssW < 520 ? 64 : 74) : 18, bottom: 36, left: cssW < 520 ? 40 : 44 };
}

/** Etkin nokta: zaman hapı bunu okur (programda saatin ilk çeyreği → tam saat). Şeridin ve tablonun okuduğu adımla AYNI
 *  kaynaktan (`activeStep`) gelir: başlık, tablo ve hap hiçbir karede farklı saat göstermez. */
export function activePoint(data: VeriSeti, state: State): Nokta {
  return data.points[activeStep(state, data.points.length) * (data.mode === "kgup" ? 4 : 1)];
}

/** Bir kare: zemin → gelecek tonu → ızgara → (kırpılmış) veri katmanları → EAK → «Şimdi» yarığı → öncü nokta → eksen. */
export function renderFrame(ctx: Cizer, data: VeriSeti, state: State, cssW: number, cssH: number, REDUCED_MOTION: boolean) {
  const pts = data.points;
  const n = pts.length;
  const pal = THEMES.dark;
  const visible = (key: Layer) => !state.hidden[data.mode].includes(key);
  const layerAlpha = (key: Layer) => (!visible(key) ? 0 : state.isolatedLayer && state.isolatedLayer !== key ? DIM_ALPHA : 1.0);

  const pad = padOf(data.mode, cssW);
  const plotW = cssW - pad.left - pad.right;
  const plotH = cssH - pad.top - pad.bottom;

  const xOf = (i: number) => pad.left + (i / (n - 1)) * plotW;
  const yOf = (val: number) => pad.top + plotH - (Math.max(0, Math.min(104, val)) / 104) * plotH;

  // Etkin nokta, pürüzsüz imleç X konumu ve canlı çizim sınırı (revealX)
  const idx = Math.max(0, Math.min(n - 1, state.activeIndex));
  const activePt = activePoint(data, state);
  let smoothX = xOf(state.hoverActive ? idx : state.autoCursorPos);

  if (data.mode === "kgup") {
    const b = Math.max(0, Math.min(14, state.kgupHourIdx));
    const floatStep = state.hoverActive ? (b * 4 + 2) : (state.kgupPos * 4 + 2);
    smoothX = xOf(Math.max(0, Math.min(n - 1, floatStep)));
  }

  const revealX = REDUCED_MOTION ? cssW : smoothX;

  // Zemin temizleme
  ctx.fillStyle = pal.bg;
  ctx.fillRect(0, 0, cssW, cssH);

  // 1. Akışta «Şimdi»nin sağında hafif gelecek tonu (çizim oraya ulaştıkça açılır)
  if (data.mode === "flow3d" && data.nowIndex > 0) {
    const sx = xOf(data.nowIndex);
    const futureRight = Math.min(pad.left + plotW, revealX);
    if (futureRight > sx) {
      ctx.save();
      ctx.globalAlpha = state.fadeAlpha;
      ctx.fillStyle = pal.forecastTint;
      ctx.fillRect(sx, pad.top, futureRight - sx, plotH);
      ctx.restore();
    }
  }

  // 2. Yatay saç teli ızgara ve Y ekseni (her zaman sabit)
  const yTicks = [0, 25, 50, 75, 100];
  ctx.font = FONT_AXIS;
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";

  for (let t = 0; t < yTicks.length; t++) {
    const val = yTicks[t];
    const y = Math.round(yOf(val)) + 0.5;
    if (!(data.mode === "kgup" && val === 100)) {
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(pad.left + plotW, y);
      ctx.strokeStyle = val === 0 ? pal.axisBase : pal.grid;
      ctx.lineWidth = 1;
      ctx.stroke();
    }
    ctx.fillStyle = pal.axisText;
    ctx.fillText(val === 100 ? "%" + val : String(val), pad.left - 8, y);
  }

  // Programın pürüzsüz düğümleri (hem çizim hem noktanın eğriye oturması için)
  let kgupSmoothNodes: Pt[] | null = null;
  const hourBlocks = Math.floor((n - 1) / 4);
  if (data.mode === "kgup") {
    kgupSmoothNodes = [{ x: xOf(0), y: yOf(pts[0].kgup) }];
    for (let b = 0; b < hourBlocks; b++) {
      const midIdx = Math.min(n - 1, b * 4 + 2);
      kgupSmoothNodes.push({ x: xOf(midIdx), y: yOf(pts[b * 4].kgup) });
    }
    kgupSmoothNodes.push({ x: xOf(n - 1), y: yOf(pts[(hourBlocks - 1) * 4].kgup) });
  }

  // CANLI KIRPMA: noktanın sağında veri çizilmez
  if (state.fadeAlpha > 0.005) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, Math.max(0, revealX), cssH);
    ctx.clip();
    ctx.globalAlpha = state.fadeAlpha;

    // KATMAN A: açık gökyüzü referans yayı (noktalı, 1,1 px)
    const aClear = layerAlpha("clearsky");
    if (aClear > 0.01 && (data.mode === "flow3d" || data.mode === "actual")) {
      ctx.save();
      ctx.globalAlpha *= aClear;
      ctx.setLineDash([2, 4]);
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const x = xOf(i);
        const y = yOf(pts[i].clearSky);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = pal.clearSkyStroke;
      ctx.lineWidth = 1.1;
      ctx.stroke();
      ctx.restore();
    }

    // KATMAN B: gerçekleşen üretim alanı (sıcak kehribar)
    const aActual = layerAlpha("actual");
    if (aActual > 0.01 && (data.mode === "flow3d" || data.mode === "actual")) {
      const endIdx = data.mode === "flow3d" ? data.nowIndex : n - 1;
      ctx.save();
      ctx.globalAlpha *= aActual;

      const grad = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotH);
      grad.addColorStop(0, pal.amberTop);
      grad.addColorStop(0.55, pal.amberMid);
      grad.addColorStop(1, pal.amberBot);

      ctx.beginPath();
      ctx.moveTo(xOf(0), yOf(0));
      for (let i = 0; i <= endIdx; i++) {
        ctx.lineTo(xOf(i), yOf(pts[i].actual ?? 0));
      }
      ctx.lineTo(xOf(endIdx), yOf(0));
      ctx.closePath();
      ctx.fillStyle = grad;
      ctx.fill();

      ctx.beginPath();
      for (let i = 0; i <= endIdx; i++) {
        const x = xOf(i);
        const y = yOf(pts[i].actual ?? 0);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = pal.amberStroke;
      ctx.lineWidth = 1.35;
      ctx.lineJoin = "round";
      ctx.stroke();
      ctx.restore();
    }

    // KATMAN C: program ve gerçekleşen arasındaki sapma bölgeleri
    const aDiff = layerAlpha("diff");
    if (data.mode === "actual" && aDiff > 0.01) {
      ctx.save();
      ctx.globalAlpha *= aDiff;
      for (let i = 0; i < n - 1; i++) {
        const a0 = pts[i].actual ?? 0;
        const a1 = pts[i + 1].actual ?? 0;
        const k0 = pts[i].kgup;
        const k1 = pts[i + 1].kgup;
        const midDiff = ((a0 + a1) - (k0 + k1)) * 0.5;
        if (Math.abs(midDiff) < 0.25) continue;

        ctx.beginPath();
        ctx.moveTo(xOf(i), yOf(a0));
        ctx.lineTo(xOf(i + 1), yOf(a1));
        ctx.lineTo(xOf(i + 1), yOf(k1));
        ctx.lineTo(xOf(i), yOf(k0));
        ctx.closePath();
        ctx.fillStyle = midDiff > 0 ? pal.surplusFill : pal.deficitFill;
        ctx.fill();
      }
      ctx.restore();
    }

    // KATMAN D: akış — kenarsız kötümser–iyimser şeridi + tahmin eğrisi
    const aBand = layerAlpha("band");
    const aForecast = layerAlpha("forecast");

    if (data.mode === "flow3d") {
      const startIdx = data.nowIndex + 1;

      if (aBand > 0.01) {
        ctx.save();
        ctx.globalAlpha *= aBand;
        ctx.beginPath();
        for (let i = startIdx; i < n; i++) {
          const x = xOf(i);
          const y = yOf(pts[i].p90);
          if (i === startIdx) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        for (let i = n - 1; i >= startIdx; i--) {
          ctx.lineTo(xOf(i), yOf(pts[i].p10));
        }
        ctx.closePath();
        ctx.fillStyle = pal.blueBand;
        ctx.fill();
        ctx.restore();
      }

      if (aForecast > 0.01) {
        ctx.save();
        ctx.globalAlpha *= aForecast;
        ctx.beginPath();
        for (let i = startIdx; i < n; i++) {
          const x = xOf(i);
          const y = yOf(pts[i].forecast);
          if (i === startIdx) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = pal.blue;
        ctx.lineWidth = 2.1;
        ctx.lineJoin = "round";
        ctx.stroke();
        ctx.restore();
      }
    }

    // KATMAN F: program — pürüzsüz eğri, altında ışık ve kenarsız şerit; uzlaştırma gününde duvarsız saat platoları
    const aKgup = layerAlpha("kgup");
    if (kgupSmoothNodes) {
      const nodesMain = kgupSmoothNodes;
      const nodesUpper: Pt[] = [{ x: xOf(0), y: yOf(pts[0].kgupP90) }];
      const nodesLower: Pt[] = [{ x: xOf(0), y: yOf(pts[0].kgupP10) }];

      for (let b = 0; b < hourBlocks; b++) {
        const midIdx = Math.min(n - 1, b * 4 + 2);
        const p = pts[b * 4];
        const xm = xOf(midIdx);
        nodesUpper.push({ x: xm, y: yOf(p.kgupP90) });
        nodesLower.push({ x: xm, y: yOf(p.kgupP10) });
      }

      const lastP = pts[(hourBlocks - 1) * 4];
      nodesUpper.push({ x: xOf(n - 1), y: yOf(lastP.kgupP90) });
      nodesLower.push({ x: xOf(n - 1), y: yOf(lastP.kgupP10) });

      if (aKgup > 0.01) {
        ctx.save();
        ctx.globalAlpha *= aKgup;
        const g = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotH);
        g.addColorStop(0, pal.blueGlowTop);
        g.addColorStop(1, pal.blueGlowBot);
        ctx.beginPath();
        ctx.moveTo(nodesMain[0].x, yOf(0));
        traceMonotoneCurve(ctx, nodesMain, false);
        ctx.lineTo(nodesMain[nodesMain.length - 1].x, yOf(0));
        ctx.closePath();
        ctx.fillStyle = g;
        ctx.fill();
        ctx.restore();
      }

      if (aBand > 0.01) {
        ctx.save();
        ctx.globalAlpha *= aBand;
        const revLower = nodesLower.slice().reverse();
        ctx.beginPath();
        traceMonotoneCurve(ctx, nodesUpper, true);
        traceMonotoneCurve(ctx, revLower, false);
        ctx.closePath();
        ctx.fillStyle = pal.blueBand;
        ctx.fill();
        ctx.restore();
      }

      if (aKgup > 0.01) {
        ctx.save();
        ctx.globalAlpha *= aKgup;
        ctx.beginPath();
        traceMonotoneCurve(ctx, nodesMain, true);
        ctx.strokeStyle = pal.blue;
        ctx.lineWidth = 2.4;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.stroke();

        // saatlik teslim düğümleri
        for (let b = 0; b < hourBlocks; b++) {
          const p = pts[b * 4];
          if (p.kgup < 0.5) continue;
          const pt = nodesMain[b + 1];
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, 2.5, 0, Math.PI * 2);
          ctx.fillStyle = pal.bg;
          ctx.fill();
          ctx.strokeStyle = pal.blue;
          ctx.lineWidth = 1.5;
          ctx.stroke();
        }
        ctx.restore();
      }
    } else if (data.mode === "actual" && aKgup > 0.01) {
      ctx.save();
      ctx.globalAlpha *= aKgup;
      ctx.strokeStyle = pal.blue;
      ctx.lineWidth = 2.2;
      ctx.lineCap = "round";
      for (let b = 0; b < hourBlocks; b++) {
        const i0 = b * 4;
        const i1 = Math.min(n - 1, (b + 1) * 4);
        const y = Math.round(yOf(pts[i0].kgup)) + 0.5;
        ctx.beginPath();
        ctx.moveTo(xOf(i0) + 1, y);
        ctx.lineTo(xOf(i1) - 1, y);
        ctx.stroke();
      }
      ctx.restore();
    }

    ctx.restore();
  }

  // KATMAN G: EAK kesikli tavan çizgisi + sağ kenar rozeti (sabit referans; rozet tuvalin içinde kalır)
  const aEak = layerAlpha("eak");
  if (data.mode === "kgup" && aEak > 0.01) {
    ctx.save();
    ctx.globalAlpha = aEak;
    const yEak = Math.round(yOf(EAK_VAL)) + 0.5;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(pad.left, yEak);
    ctx.lineTo(pad.left + plotW, yEak);
    ctx.strokeStyle = pal.eakStroke;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.setLineDash([]);

    const bw = EAK_BADGE_W;
    const bh = 20;
    const bx = Math.min(pad.left + plotW + 8, cssW - bw - 2);
    const by = yEak - bh / 2;
    roundRectPath(ctx, bx, by, bw, bh, 5);
    ctx.fillStyle = pal.eakBadgeBg;
    ctx.fill();

    ctx.font = FONT_PILL;
    ctx.fillStyle = pal.eakBadgeText;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(eakRozeti(), bx + bw / 2, yEak + 0.5);
    ctx.restore();
  }

  // KATMAN H: akış — «Şimdi» yarığı (nokta oraya ulaşınca açılır)
  if (data.mode === "flow3d" && data.nowIndex > 0) {
    const sx = xOf(data.nowIndex);
    if (revealX >= sx - 2 && state.fadeAlpha > 0.005) {
      ctx.save();
      ctx.globalAlpha = state.fadeAlpha;
      ctx.fillStyle = pal.bg;
      ctx.fillRect(sx - 2, pad.top, 4, plotH);

      ctx.beginPath();
      ctx.moveTo(Math.round(sx) + 0.5, pad.top);
      ctx.lineTo(Math.round(sx) + 0.5, pad.top + plotH);
      ctx.strokeStyle = pal.nowLine;
      ctx.lineWidth = 1;
      ctx.stroke();

      const pw = 46;
      const ph = 18;
      roundRectPath(ctx, sx - pw / 2, pad.top - 22, pw, ph, 9);
      ctx.fillStyle = pal.nowPillBg;
      ctx.fill();
      ctx.font = FONT_PILL;
      ctx.fillStyle = pal.nowPillText;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Şimdi", sx, pad.top - 12.5);

      const nowPt = pts[data.nowIndex];
      const ny = yOf(nowPt.actual ?? nowPt.forecast);
      const pulseR = 4.5 + ((Math.sin(state.pulsePhase) + 1) * 0.5) * 5.5;
      const pulseAlpha = 0.42 * (1 - (pulseR - 4.5) / 5.5);

      ctx.beginPath();
      ctx.arc(sx, ny, pulseR, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(245, 158, 11, ${pulseAlpha.toFixed(3)})`;
      ctx.fill();

      ctx.beginPath();
      ctx.arc(sx, ny, 3.5, 0, Math.PI * 2);
      ctx.fillStyle = pal.amber;
      ctx.fill();
      ctx.strokeStyle = pal.bg;
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.restore();
    }
  }

  // KATMAN I: öncü canlı çizim noktası + bir piksellik ışık huzmesi
  const cx = Math.round(smoothX) + 0.5;
  ctx.save();
  ctx.globalAlpha = state.fadeAlpha;

  const beamGrad = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotH);
  beamGrad.addColorStop(0, "rgba(148, 163, 184, 0.08)");
  beamGrad.addColorStop(0.5, pal.crosshair);
  beamGrad.addColorStop(1, "rgba(148, 163, 184, 0.14)");
  ctx.beginPath();
  ctx.moveTo(cx, pad.top);
  ctx.lineTo(cx, pad.top + plotH);
  ctx.strokeStyle = beamGrad;
  ctx.lineWidth = 1;
  ctx.stroke();

  const drawLeadingDot = (x: number, y: number, color: string, haloRgb: string) => {
    const breathe = ((Math.sin(state.pulsePhase) + 1) * 0.5) * 3.5;
    ctx.beginPath();
    ctx.arc(x, y, 11 + breathe, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(${haloRgb}, 0.15)`;
    ctx.fill();

    ctx.beginPath();
    ctx.arc(x, y, 7.5, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(${haloRgb}, 0.28)`;
    ctx.fill();

    ctx.beginPath();
    ctx.arc(x, y, 4.6, 0, Math.PI * 2);
    ctx.fillStyle = pal.bg;
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.4;
    ctx.stroke();
  };

  // Sürekli on beş dakikalık serilerde noktanın Y değeri de pürüzsüz ara değerle bulunur
  const sampleContinuousY = (getter: (p: Nokta) => number) => {
    const f = state.hoverActive ? idx : state.autoCursorPos;
    const i0 = Math.max(0, Math.min(n - 1, Math.floor(f)));
    const i1 = Math.max(0, Math.min(n - 1, Math.ceil(f)));
    const frac = f - i0;
    const v0 = getter(pts[i0]);
    const v1 = getter(pts[i1]);
    return yOf(v0 + (v1 - v0) * frac);
  };

  // öncü nokta serisinin üstünde durur: seri göstergeden kapatıldıysa noktası da çizilmez (huzme ve zaman hapı kalır)
  if (data.mode === "flow3d") {
    if (activePt.isForecast && visible("forecast")) {
      drawLeadingDot(smoothX, sampleContinuousY((p) => p.forecast), pal.blue, "56, 189, 248");
    } else if (!activePt.isForecast && visible("actual")) {
      drawLeadingDot(smoothX, sampleContinuousY((p) => p.actual ?? p.forecast), pal.amber, "245, 158, 11");
    }
  } else if (kgupSmoothNodes) {
    if (visible("kgup")) drawLeadingDot(smoothX, evalMonotoneY(kgupSmoothNodes, smoothX), pal.blue, "56, 189, 248");
  } else {
    if (visible("kgup")) drawLeadingDot(smoothX, yOf(activePt.kgup), pal.blue, "56, 189, 248");
    if (visible("actual")) drawLeadingDot(smoothX, sampleContinuousY((p) => p.actual ?? 0), pal.amber, "245, 158, 11");
  }
  ctx.restore();

  // X ekseni: etkin zaman hapı + hapın yaklaştığı sabit etiketin VE çentiğinin gizlenmesi
  const pillText = data.mode === "flow3d"
    ? `${activePt.dayName} ${activePt.timeLabel}`
    : data.mode === "kgup"
      ? activePt.hourLabel
      : activePt.timeLabel;

  ctx.font = FONT_PILL;
  const pillW = Math.max(44, Math.ceil(ctx.measureText(pillText).width) + 14);
  const pillH = 20;
  const pillX = Math.max(pad.left, Math.min(pad.left + plotW - pillW, smoothX - pillW / 2));
  const pillCenterX = pillX + pillW / 2;
  const pillY = pad.top + plotH + 6;

  ctx.font = FONT_AXIS;
  ctx.textAlign = "center";
  ctx.textBaseline = "top";

  if (data.mode === "flow3d") {
    const dayCenters = [
      { x: xOf(48), label: pts[48].dayName },
      { x: xOf(144), label: pts[144].dayName },
      { x: xOf(240), label: pts[240].dayName },
    ];
    dayCenters.forEach((dc) => {
      if (Math.abs(dc.x - pillCenterX) < pillW * 0.65 + 16) return;
      ctx.fillStyle = pal.axisText;
      ctx.fillText(dc.label, dc.x, pad.top + plotH + 10);
    });
  } else {
    // 06:00, 09:00, 12:00, 15:00, 18:00 (programda saat bloğunun ortasında)
    const tickHours = [1, 4, 7, 10, 13];
    tickHours.forEach((b) => {
      const tx = data.mode === "kgup" ? xOf(b * 4 + 2) : xOf(b * 4);
      if (Math.abs(tx - pillCenterX) < pillW * 0.65 + 14) return;
      const sx = Math.round(tx) + 0.5;
      ctx.beginPath();
      ctx.moveTo(sx, pad.top + plotH);
      ctx.lineTo(sx, pad.top + plotH + 4);
      ctx.strokeStyle = pal.axisBase;
      ctx.lineWidth = 1;
      ctx.stroke();

      ctx.fillStyle = pal.axisText;
      ctx.fillText(pts[b * 4].hourLabel, tx, pad.top + plotH + 10);
    });
  }

  ctx.save();
  ctx.globalAlpha = Math.max(0.25, state.fadeAlpha);
  roundRectPath(ctx, pillX, pillY, pillW, pillH, 5);
  ctx.fillStyle = pal.pillBg;
  ctx.fill();
  ctx.font = FONT_PILL;
  ctx.fillStyle = pal.pillText;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(pillText, pillCenterX, pillY + pillH / 2 + 0.5);
  ctx.restore();
}
