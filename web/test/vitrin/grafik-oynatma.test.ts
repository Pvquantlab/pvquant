// Canlı çizim motorunun durum makinesi (grafikler/oynatma.ts): sahte kare saatiyle sınanır; tarayıcı gerekmez (motor kare
// zamanını dışarıdan alır, useCanliOynatma gerçek requestAnimationFrame zamanını verir).
// Sözleşme: grafik öncü noktanın ardından soldan sağa çizilir (akış ≈ 9,5 sn, üretim programı ≈ 7,2 sn, uzlaştırma günü
// ≈ 7,7 sn) → sağ uçta 2400 ms bekler → 380 ms'de söner → soldan yeniden başlar. Tutulan imleç çizimi kullanıcının
// konumuna kilitler; bırakılınca 1,2 sn sonra akış KALDIĞI yerden sürer. Hareket azaltmada hiç ilerlemez.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import type { State } from "../../src/features/vitrin/grafikler/oynatma.ts";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);   // uzantısız göreli içe aktarmalar (.ts) çözülsün

const { FADE_MS, HOLD_MS, KGUP_LAST, PARK_MS, RESUME_MS, SPEED, activeStep, advance, createState, handleFocus, handleKey, handleLeave, handlePointer, ilkDurum, odakAdimi, parkAdimi, setMode, sonrakiSekme } =
  await import("../../src/features/vitrin/grafikler/oynatma.ts");
const { programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");
const { NOW_IDX_3D } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");

const KARE = 1000 / 60;
const N = { flow3d: 289, kgup: 61, actual: 61 } as const;
/** Sahte saat: 60 kare/sn; `kos` verilen süre boyunca (ya da koşul sağlanana dek) kare ilerletir, biten tur sayısını döndürür. */
function saat(state: State, azalt = false) {
  let an = 1000, kare = 0;
  return {
    an: () => an,
    kos(ms: number, dur?: () => boolean) {
      let tur = 0;
      for (let kalan = ms; kalan > 0 && !dur?.(); kalan -= KARE) { an += KARE; kare++; if (advance(state, an, N[state.mode], azalt)) tur++; }
      return tur;
    },
    kareSayisi: () => kare,
    atla(ms: number) { an += ms; },
  };
}

test("açılış: çizim en soldan başlar; hareket azaltmada odak adımında ve duraklamış açılır", () => {
  for (const mode of ["flow3d", "kgup", "actual"] as const) {
    const s = createState(mode, false);
    assert.deepEqual({ ...s }, { mode, isPlaying: true, isolatedLayer: null, phase: "drawing", phaseMs: 0, fadeAlpha: 1, activeIndex: 0, autoCursorPos: 0, kgupHourIdx: 0, kgupPos: 0, hoverActive: false, resumeMs: 0, pulsePhase: 0, lastFrameTime: 0 });
  }
  const akis = createState("flow3d", true), program = createState("kgup", true), gun = createState("actual", true);
  assert.deepEqual([akis.activeIndex, akis.autoCursorPos, akis.isPlaying], [NOW_IDX_3D, NOW_IDX_3D, false]);
  assert.deepEqual([program.kgupHourIdx, program.kgupPos], [7, 7]);
  assert.deepEqual([gun.activeIndex, gun.autoCursorPos], [32, 32]);
  assert.deepEqual([odakAdimi("flow3d"), odakAdimi("kgup"), odakAdimi("actual")], [150, 7, 32], "Bugün 13:30 · Yarın 12:00 · Dün 13:00");
  // derleme kabuğu ve ilk kare: şerit görünümün odak adımını okur
  for (const m of [tahminModeli(), programModeli(), sapmaModeli()]) {
    assert.deepEqual(ilkDurum(m), { adim: m.odak, oynuyor: true, hareket: true, vurgu: null });
    assert.equal(m.odak, odakAdimi(m.veri.mode));
  }
});

test("çizim süreleri: akış ≈ 9,5 sn, üretim programı ≈ 7,2 sn, uzlaştırma günü ≈ 7,7 sn; sabit hız, kare hızından bağımsız", () => {
  assert.deepEqual({ ...SPEED }, { flow3d: 30, actual: 7.8, kgup: 1.95 });
  assert.deepEqual([HOLD_MS, FADE_MS, RESUME_MS, KGUP_LAST], [2400, 380, 1200, 14]);
  const beklenen = { flow3d: 9.6, kgup: 7.18, actual: 7.69 } as const;
  for (const mode of ["flow3d", "kgup", "actual"] as const) {
    const s = createState(mode, false), t = saat(s), bas = t.an();
    t.kos(20000, () => s.phase === "hold");
    const sn = (t.an() - bas) / 1000;
    assert.ok(Math.abs(sn - beklenen[mode]) < 0.08, `${mode}: ${sn.toFixed(2)} sn`);
    assert.equal(s.fadeAlpha, 1);
    if (mode === "kgup") assert.deepEqual([s.kgupPos, s.kgupHourIdx], [14, 14]); else assert.deepEqual([s.autoCursorPos, s.activeIndex], [N[mode] - 1, N[mode] - 1]);
  }
  // sabit hız: bir saniyede akışta 30 nokta, programda 1,95 saat; etkin adım konumun yuvarlanmışıdır
  const s = createState("flow3d", false), t = saat(s);
  t.kos(1000);
  assert.ok(Math.abs(s.autoCursorPos - 30) < 0.6, String(s.autoCursorPos));
  assert.equal(s.activeIndex, Math.round(s.autoCursorPos));
  // 30 kare/sn'de de aynı sürede aynı yere varır
  const yavas = createState("flow3d", false);
  for (let an = 1000, i = 0; i <= 30; i++, an += 1000 / 30) advance(yavas, an, 289, false);
  assert.ok(Math.abs(yavas.autoCursorPos - 30) < 0.6, String(yavas.autoCursorPos));
});

test("bekleme parkı: çizim bitince imleç gece sıfırında durmaz; günün anlamlı saatine kayar ve şerit dolu değerlerle bekler", () => {
  assert.equal(PARK_MS, 760);
  assert.deepEqual([parkAdimi("flow3d"), parkAdimi("kgup"), parkAdimi("actual")], [96 * 2 + 52, 7, 32], "Yarın 13:00 · Yarın 12:00 · Dün 13:00");
  const modeller = { flow3d: tahminModeli(), kgup: programModeli(), actual: sapmaModeli() } as const;
  for (const mode of ["flow3d", "kgup", "actual"] as const) {
    const s = createState(mode, false), t = saat(s), konum = () => (mode === "kgup" ? s.kgupPos : s.autoCursorPos), son = mode === "kgup" ? KGUP_LAST : N[mode] - 1;
    t.kos(20000, () => s.phase === "hold");
    assert.equal(konum(), son, `${mode}: çizim sağ uçta biter`);
    // kayış: tek yönlü ve yumuşak (sıçrama yok), PARK_MS içinde park adımına varır
    let onceki = konum(), enBuyukAdim = 0;
    for (let ms = 0; ms < PARK_MS + 2 * KARE; ms += KARE) {
      t.kos(KARE);
      assert.ok(konum() <= onceki + 1e-9 && konum() >= parkAdimi(mode) - 1e-9, `${mode}: ${konum()}`);
      enBuyukAdim = Math.max(enBuyukAdim, onceki - konum()); onceki = konum();
    }
    assert.ok(enBuyukAdim < (son - parkAdimi(mode)) * 0.08, `${mode}: kare başına en çok ${enBuyukAdim.toFixed(2)} adım`);
    assert.equal(konum(), parkAdimi(mode));
    assert.deepEqual([s.phase, s.fadeAlpha, activeStep(s, N[mode])], ["hold", 1, parkAdimi(mode)]);
    // şerit park adımında dolu: dört ölçümün hiçbiri sıfır ya da boş değil
    const okuma = modeller[mode].okuma(activeStep(s, N[mode]));
    assert.equal(okuma.olcumler.length, 4);
    for (const o of okuma.olcumler) assert.doesNotMatch(o.deger, /^%0,0|^0,0|—|^%0,0–/, `${mode} · ${okuma.etiket} · ${o.ad}: ${o.deger}`);
    // bekleme ve sönme boyunca parkta kalır; yeni tur en soldan başlar
    t.kos(5000, () => s.phase === "fadeout");
    assert.equal(konum(), parkAdimi(mode));
    assert.equal(t.kos(5000, () => s.phase === "drawing"), 1);
    assert.equal(konum(), 0);
  }
  assert.deepEqual([modeller.flow3d.okuma(parkAdimi("flow3d")).etiket, modeller.kgup.okuma(parkAdimi("kgup")).etiket, modeller.actual.okuma(parkAdimi("actual")).etiket], ["Yarın · 13:00", "Yarın · 12:00", "Dün · 13:00"]);
});

test("tur: çizim bitince 2400 ms tam dolu bekler → 380 ms'de söner → en soldan yeniden çizilir; tur bir kez bildirilir", () => {
  for (const mode of ["flow3d", "kgup", "actual"] as const) {
    const s = createState(mode, false), t = saat(s);
    assert.equal(t.kos(20000, () => s.phase === "hold"), 0);
    // bekleme: konum ve açıklık sabit
    const bekle = t.an();
    assert.equal(t.kos(5000, () => s.phase === "fadeout"), 0);
    assert.ok(Math.abs(t.an() - bekle - HOLD_MS) <= KARE + 1, `${mode}: bekleme ${(t.an() - bekle).toFixed(0)} ms`);
    assert.equal(s.fadeAlpha, 1);
    // sönme: açıklık her karede azalır
    let onceki = 1, turlar = 0;
    const sonme = t.an();
    while (s.phase === "fadeout") {
      turlar += t.kos(KARE);
      if (s.phase === "fadeout") { assert.ok(s.fadeAlpha < onceki && s.fadeAlpha >= 0, `${mode}: ${s.fadeAlpha}`); onceki = s.fadeAlpha; }
    }
    assert.ok(Math.abs(t.an() - sonme - FADE_MS) <= KARE + 1, `${mode}: sönme ${(t.an() - sonme).toFixed(0)} ms`);
    assert.equal(turlar, 1, "tur bir kez biter");
    assert.deepEqual([s.phase, s.phaseMs, s.fadeAlpha, s.activeIndex, s.autoCursorPos, s.kgupHourIdx, s.kgupPos], ["drawing", 0, 1, 0, 0, 0, 0], `${mode}: soldan yeniden`);
    assert.equal(t.kos(1000), 0);
    assert.ok(mode === "kgup" ? s.kgupPos > 1.5 : s.autoCursorPos > 6, "yeni tur akıyor");
  }
});

test("arka plan: uzun kare aralığı atlanmaz, en çok 50 ms sayılır; saat sıfırlanınca ilk kare 16 ms'dir", () => {
  const s = createState("flow3d", false), t = saat(s);
  t.kos(500);
  const once = s.autoCursorPos;
  t.atla(60000);
  t.kos(KARE);
  assert.ok(s.autoCursorPos - once <= 0.05 * 30 + 1e-9, "bir karede en çok 50 ms ilerler");
  s.lastFrameTime = 0;   // kanca ekrandan çıkınca saati sıfırlar
  const yeni = s.autoCursorPos;
  t.atla(90000);
  t.kos(KARE);
  assert.ok(Math.abs(s.autoCursorPos - yeni - 0.016 * 30) < 1e-9, "dönüşte kaldığı yerden, tek kare kadar");
});

test("tarama: çizim imlecin konumuna HEMEN kilitlenir; bırakılınca 1,2 sn bekler ve akış o konumdan sürer", () => {
  const s = createState("flow3d", false), t = saat(s);
  t.kos(2000);
  handlePointer(s, 0.6, 289);
  assert.deepEqual([s.hoverActive, s.activeIndex, s.autoCursorPos], [true, Math.round(0.6 * 288), Math.round(0.6 * 288)]);
  t.kos(3000);
  assert.equal(s.autoCursorPos, 173, "tutulurken akmaz");
  const nefes = s.pulsePhase;
  t.kos(500);
  assert.ok(s.pulsePhase > nefes, "öncü nokta tutulurken de nefes alır");
  handleLeave(s);
  assert.equal(s.resumeMs, RESUME_MS);
  t.kos(1100);
  assert.deepEqual([s.hoverActive, s.autoCursorPos], [true, 173], "1,2 sn dolmadan akış başlamaz");
  t.kos(200);
  assert.equal(s.hoverActive, false);
  t.kos(1000);
  assert.ok(s.autoCursorPos > 173 + 31 && s.autoCursorPos < 173 + 37, `kaldığı yerden (≈ 1,1 sn akış): ${s.autoCursorPos}`);
  // bekleme süresi içinde yeniden tutulursa sayaç iptal olur
  handleLeave(s); handlePointer(s, 0.2, 289); handleLeave(s);
  handlePointer(s, 0.25, 289);
  assert.equal(s.resumeMs, 0);
  t.kos(3000);
  assert.deepEqual([s.hoverActive, s.activeIndex], [true, 72]);
  // uçlar ve sınır dışı oran
  handlePointer(s, -3, 289); assert.equal(s.activeIndex, 0);
  handlePointer(s, 7, 289); assert.equal(s.activeIndex, 288);
  // tutulmayan imlecin bırakılması bir şey değiştirmez
  const bos = createState("actual", false);
  handleLeave(bos);
  assert.deepEqual([bos.hoverActive, bos.resumeMs], [false, 0]);
});

test("tarama bekleme ve sönme anında: grafik tam açıklığa döner ve çizim evresine geçer; programda saat başına oturur", () => {
  const s = createState("actual", false), t = saat(s);
  t.kos(20000, () => s.phase === "fadeout" && s.fadeAlpha < 0.6);
  assert.equal(s.phase, "fadeout");
  handlePointer(s, 0.5, 61);
  assert.deepEqual([s.phase, s.phaseMs, s.fadeAlpha, s.activeIndex], ["drawing", 0, 1, 30]);
  const p = createState("kgup", false);
  handlePointer(p, 0.5, 61);
  assert.deepEqual([p.kgupPos, p.kgupHourIdx], [7, 7]);
  handlePointer(p, 0.52, 61);
  assert.deepEqual([Number(p.kgupPos.toFixed(2)), p.kgupHourIdx], [7.28, 7], "konum süreklidir, okunan saat tamdır");
  handlePointer(p, 2, 61);
  assert.deepEqual([p.kgupPos, p.kgupHourIdx], [14, 14]);
  assert.equal(activeStep(p, 61), 14);
  assert.equal(activeStep(s, 61), 30);
});

test("duraklatma: konum donar, öncü nokta nefes almayı sürdürür; oynatınca kaldığı yerden akar", () => {
  const s = createState("kgup", false), t = saat(s);
  t.kos(2000);
  s.isPlaying = false;
  const [konum, nefes] = [s.kgupPos, s.pulsePhase];
  assert.equal(t.kos(5000), 0);
  assert.equal(s.kgupPos, konum);
  assert.ok(s.pulsePhase > nefes + 15, "nabız 3,4 rad/sn");
  s.isPlaying = true;
  t.kos(1000);
  assert.ok(Math.abs(s.kgupPos - konum - 1.95) < 0.05);
});

test("klavye: oklar akışı duraklatır ve adım adım gezer (akışta saat başı, günde çeyrek, programda saat); işlenmeyen tuş sayfaya kalır", () => {
  const s = createState("flow3d", false), t = saat(s);
  t.kos(1000);
  const bas = s.activeIndex;
  assert.equal(handleKey(s, "ArrowRight", 289), true);
  assert.deepEqual([s.isPlaying, s.activeIndex, s.autoCursorPos, s.phase, s.fadeAlpha], [false, bas + 4, bas + 4, "drawing", 1]);
  handleKey(s, "ArrowLeft", 289); handleKey(s, "ArrowLeft", 289);
  assert.equal(s.activeIndex, bas - 4);
  handleKey(s, "Home", 289); assert.equal(s.activeIndex, 0);
  handleKey(s, "ArrowLeft", 289); assert.equal(s.activeIndex, 0, "uçta durur");
  handleKey(s, "End", 289); assert.equal(s.activeIndex, 288);
  handleKey(s, "ArrowRight", 289); assert.equal(s.activeIndex, 288);
  t.kos(3000);
  assert.equal(s.activeIndex, 288, "duraklatılmışken akmaz, tur bitmez");
  const gun = createState("actual", false);
  handleKey(gun, "ArrowRight", 61); handleKey(gun, "ArrowRight", 61);
  assert.equal(gun.activeIndex, 2);
  const program = createState("kgup", false);
  handleKey(program, "ArrowRight", 61);
  assert.deepEqual([program.kgupHourIdx, program.kgupPos], [1, 1]);
  handleKey(program, "End", 61); assert.equal(program.kgupHourIdx, 14);
  handleKey(program, "Home", 61); assert.equal(program.kgupHourIdx, 0);
  const dokunulmamis = createState("flow3d", false);
  for (const tus of ["Tab", "Enter", " ", "a", "ArrowUp", "ArrowDown", "PageDown"]) assert.equal(handleKey(dokunulmamis, tus, 289), false, tus);
  assert.equal(dokunulmamis.isPlaying, true, "işlenmeyen tuş akışı duraklatmaz");
});

test("klavye odağı: imleç bulunduğu adımda kilitlenir; odak çıkınca akış sürer", () => {
  const s = createState("flow3d", false), t = saat(s);
  t.kos(1500);
  const adim = s.activeIndex;
  handleFocus(s);
  assert.deepEqual([s.hoverActive, s.autoCursorPos], [true, adim]);
  t.kos(2000);
  assert.equal(s.activeIndex, adim);
  handleLeave(s);
  t.kos(RESUME_MS + 100);
  assert.equal(s.hoverActive, false);
  const p = createState("kgup", false), tp = saat(p);
  tp.kos(20000, () => p.phase === "fadeout");
  handleFocus(p);
  assert.deepEqual([p.phase, p.fadeAlpha, p.kgupPos], ["drawing", 1, parkAdimi("kgup")], "sönerken odaklanınca park adımında kilitlenir");
});

test("hareket azaltma: hiç ilerlemez (grafik ilk kareden tam dolu ve sabit); tarama ve klavye yine çalışır, kilit hemen kalkar", () => {
  const s = createState("flow3d", true), t = saat(s, true);
  s.isPlaying = true;   // tercih açıkken oynat denense bile
  assert.equal(t.kos(30000), 0);
  assert.deepEqual([s.activeIndex, s.autoCursorPos, s.phase, s.fadeAlpha], [NOW_IDX_3D, NOW_IDX_3D, "drawing", 1]);
  handlePointer(s, 0.25, 289);
  assert.equal(s.activeIndex, 72);
  handleLeave(s, true);
  assert.deepEqual([s.hoverActive, s.resumeMs, s.activeIndex], [false, 0, 72], "kare akmadığı için bekleme sayacı kurulmaz");
  assert.equal(handleKey(s, "ArrowRight", 289), true);
  assert.equal(s.activeIndex, 76);
});

test("görünüm devri (hero sekmesi): yeni görünüm en soldan çizilir; vurgu ve tutuş sıfırlanır; sekme döndürme kuralı", () => {
  const s = createState("flow3d", false), t = saat(s);
  t.kos(4000);
  s.isolatedLayer = "band";
  handlePointer(s, 0.9, 289);
  setMode(s, "kgup", false);
  assert.deepEqual([s.mode, s.activeIndex, s.autoCursorPos, s.kgupHourIdx, s.kgupPos, s.phase, s.fadeAlpha, s.hoverActive, s.isolatedLayer], ["kgup", 0, 0, 0, 0, "drawing", 1, false, null]);
  t.kos(1000);
  assert.ok(s.kgupPos > 1.8 && s.kgupPos < 2.1);
  setMode(s, "actual", true);
  assert.deepEqual([s.activeIndex, s.kgupHourIdx], [32, 7]);
  assert.deepEqual([sonrakiSekme(0, 3, false), sonrakiSekme(1, 3, false), sonrakiSekme(2, 3, false)], [1, 2, 0]);
  assert.equal(sonrakiSekme(1, 3, true), null, "kullanıcı sekme seçtiyse konsol o sekmede kalır");
});

test("saf modül: tarayıcı nesnesi, React ve ikinci zamanlayıcı yok; durum alanları kaynakla aynı adlarda", () => {
  const kod = readFileSync(new URL("../../src/features/vitrin/grafikler/oynatma.ts", import.meta.url), "utf8");
  assert.doesNotMatch(kod, /window\.|document\.|requestAnimationFrame|from "react"|setTimeout|setInterval|Date\.now|performance\./);
  for (const alan of ["isPlaying", "isolatedLayer", "phase", "phaseMs", "fadeAlpha", "activeIndex", "autoCursorPos", "kgupHourIdx", "kgupPos", "hoverActive", "pulsePhase", "lastFrameTime"]) assert.match(kod, new RegExp(`\\b${alan}: `), alan);
  assert.match(kod, /const dt = state\.lastFrameTime \? Math\.min\(0\.05, \(ts - state\.lastFrameTime\) \/ 1000\) : 0\.016;/);
  assert.match(kod, /state\.pulsePhase \+= dt \* 3\.4;/);
  assert.match(kod, /state\.fadeAlpha = Math\.max\(0, 1 - state\.phaseMs \/ FADE_MS\);/);
});
