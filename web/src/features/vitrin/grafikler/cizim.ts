import type { GorunumModeli, ProgramModeli, SapmaModeli, TahminModeli, Ton } from "./gorunum";
import { araDeger, indeksBul, sikistir } from "./olcek";

/** Tuval çizicisi (Canvas 2D) — saf: yalnız verilen bağlama çizer; tarayıcı nesnesi, React ve dış kütüphane yok. Ölçüler
 *  CSS pikselidir; bağlam çağırandan önce cihaz piksel oranıyla ölçeklenmiştir (HiDPI'de keskin).
 *  İki katman: `zeminCiz` grafiğin TAMAMINI çizer (ızgara, seriler, etiketler — her karede dolu, boş açılış yok) ve yalnız
 *  boyut ya da seri vurgusu değişince yeniden çalışır; `imlecCiz` her karede üstüne imleci, etkin noktayı, eksen
 *  işaretlerini ve zaman hapını çizer.
 *  Renk sözleşmesi: mavi = tahmin / program / aralık, kehribar = YALNIZ gerçekleşen; sapma çubukları yeşil (fazla) ve
 *  kırmızı (eksik). Değerler vitrin.css'teki tuval jetonlarıyla aynıdır (bekçi: test/vitrin/tasarim.test.ts). */
export const RENK = { gercek: "#F59E0B", tahmin: "#38BDF8", fazla: "#34D399", eksik: "#F87171", sinir: "#8FA0B8", yazi: "#F4F7FB", soluk: "#A9B7CB", zemin: "#0B1523" } as const;
export const KALINLIK = { egri: 2.25, plato: 2.5, kenar: 1.25 } as const;
/** Vurgulanabilen seriler: şeritteki ölçümün tonu buna çevrilir (üç fark tonu tek seridir). */
export type Seri = "gercek" | "tahmin" | "bant" | "sinir" | "fark";
export const seriAdi = (ton: Ton): Seri => (ton === "eksik" || ton === "fazla" || ton === "notr" ? "fark" : ton);

export interface Boyut { w: number; h: number }
type Cizer = CanvasRenderingContext2D;
const PAY = { sol: 34, sag: 12, ust: 28, alt: 28 } as const;
const PANEL_ARASI = 14;
const Y_ISARET = [0, 0.25, 0.5, 0.75, 1] as const;
const YAZI = (agirlik: number) => `${agirlik} 12px "IBM Plex Sans", "IBM Plex Sans Yedek", system-ui, sans-serif`;
const beyaz = (a: number) => `rgba(255, 255, 255, ${a})`;
const ton = (hex: string, a: number) => `rgba(${parseInt(hex.slice(1, 3), 16)}, ${parseInt(hex.slice(3, 5), 16)}, ${parseInt(hex.slice(5, 7), 16)}, ${a})`;
/** Bir piksellik çizgi piksel ızgarasına oturur. */
const keskin = (v: number) => Math.round(v) + 0.5;

/** Çizim alanı: ana panel ve (yalnız sapma görünümünde) alttaki sapma paneli. İmleç dönüşümü de bunu okur. */
export function kutu(model: GorunumModeli, b: Boyut) {
  const x0 = PAY.sol, x1 = b.w - PAY.sag, y0 = PAY.ust, taban = b.h - PAY.alt;
  if (model.tur !== "sapma") return { x0, x1, y0, y1: taban, alt: null, taban };
  const ana = Math.round((taban - y0 - PANEL_ARASI) * 0.72);
  return { x0, x1, y0, y1: y0 + ana, alt: { y0: y0 + ana + PANEL_ARASI, y1: taban }, taban };
}
type Kutu = ReturnType<typeof kutu>;
const olcek = (k: Kutu) => ({ X: (u: number) => k.x0 + u * (k.x1 - k.x0), Y: (v: number) => k.y1 - v * (k.y1 - k.y0) });

function cizgi(c: Cizer, noktalar: readonly (readonly [number, number])[]) {
  c.beginPath();
  noktalar.forEach(([x, y], i) => (i === 0 ? c.moveTo(x, y) : c.lineTo(x, y)));
}
function yatay(c: Cizer, x0: number, x1: number, y: number) { c.beginPath(); c.moveTo(x0, y); c.lineTo(x1, y); c.stroke(); }
function dikey(c: Cizer, x: number, y0: number, y1: number) { c.beginPath(); c.moveTo(x, y0); c.lineTo(x, y1); c.stroke(); }
function hap(c: Cizer, x: number, y: number, w: number, h: number) { c.beginPath(); c.roundRect(x, y, w, h, h / 2); }

/** Eğrinin altında tabana eriyen dikey ışık. */
function isik(c: Cizer, noktalar: readonly (readonly [number, number])[], taban: number, renk: string, a: number) {
  if (noktalar.length < 2) return;
  const g = c.createLinearGradient(0, Math.min(...noktalar.map((n) => n[1])), 0, taban);
  g.addColorStop(0, ton(renk, a)); g.addColorStop(1, ton(renk, 0));
  cizgi(c, noktalar);
  c.lineTo(noktalar[noktalar.length - 1][0], taban); c.lineTo(noktalar[0][0], taban); c.closePath();
  c.fillStyle = g; c.fill();
}
function egri(c: Cizer, noktalar: readonly (readonly [number, number])[], renk: string) {
  c.lineWidth = KALINLIK.egri; c.lineJoin = "round"; c.lineCap = "round"; c.strokeStyle = renk;
  cizgi(c, noktalar); c.stroke();
}

function izgara(c: Cizer, k: Kutu, tavanCizgisi: boolean) {
  const { Y } = olcek(k);
  c.font = YAZI(400); c.fillStyle = RENK.soluk; c.textAlign = "right"; c.textBaseline = "middle"; c.lineWidth = 1;
  c.fillText("%", k.x0 - 8, k.y0 - 16);
  for (const v of Y_ISARET) {
    const y = keskin(Y(v));
    c.fillText(String(v * 100), k.x0 - 8, y);
    if (v === 1 && !tavanCizgisi) continue;
    c.strokeStyle = beyaz(v === 0 ? 0.28 : 0.07);
    yatay(c, k.x0, k.x1, y);
  }
}

function tahminZemin(c: Cizer, m: TahminModeli, k: Kutu, a: (s: Seri) => number) {
  const { X, Y } = olcek(k), n = m.adet;
  const nokta = (i: number, v: number) => [X((i + 0.5) / n), Y(v)] as const;
  c.lineWidth = 1; c.strokeStyle = beyaz(0.07);
  for (let g = 1; g < m.gunSayisi; g++) dikey(c, keskin(X(g / m.gunSayisi)), k.y0, k.y1);
  // açık gök tavanı: en arkada, noktalı
  c.setLineDash([1.5, 4]); c.lineCap = "round"; c.lineWidth = KALINLIK.kenar; c.strokeStyle = beyaz(0.22);
  c.beginPath();
  m.degerler.forEach((d, i) => { if (d.tavan <= 0) return; const [x, y] = nokta(i, d.tavan); if (i === 0 || m.degerler[i - 1].tavan <= 0) c.moveTo(x, y); else c.lineTo(x, y); });
  c.stroke(); c.setLineDash([]);
  // aralık: «Şimdi»den sonra açılan dolgu + keskin üst ve alt sınır
  const ileri = m.degerler.map((d, i) => ({ d, i })).filter(({ i }) => i >= m.simdi);
  c.globalAlpha = a("bant");
  cizgi(c, ileri.map(({ d, i }) => nokta(i, d.iyimser)));
  for (let j = ileri.length - 1; j >= 0; j--) c.lineTo(...nokta(ileri[j].i, ileri[j].d.kotumser));
  c.closePath(); c.fillStyle = ton(RENK.tahmin, 0.18); c.fill();
  c.lineWidth = KALINLIK.kenar; c.lineJoin = "round"; c.strokeStyle = ton(RENK.tahmin, 0.55);
  for (const al of [(d: (typeof ileri)[number]["d"]) => d.iyimser, (d: (typeof ileri)[number]["d"]) => d.kotumser]) {
    c.beginPath();
    ileri.forEach(({ d, i }, j) => { if (d.iyimser <= 0) return; const [x, y] = nokta(i, al(d)); if (j === 0 || ileri[j - 1].d.iyimser <= 0) c.moveTo(x, y); else c.lineTo(x, y); });
    c.stroke();
  }
  const gercek = m.degerler.flatMap((d, i) => (d.gercek === null ? [] : [nokta(i, d.gercek)]));
  c.globalAlpha = a("gercek");
  isik(c, gercek, k.y1, RENK.gercek, 0.26);
  egri(c, gercek, RENK.gercek);
  c.globalAlpha = a("tahmin");
  egri(c, ileri.map(({ d, i }) => nokta(i, d.tahmin)), RENK.tahmin);
  c.globalAlpha = 1;
  // «Şimdi»: net dikey ayrım ve üstünde etiket
  const sx = keskin(X(m.simdiKonum));
  c.lineWidth = 1; c.strokeStyle = beyaz(0.78);
  dikey(c, sx, k.y0, k.y1);
  c.font = YAZI(600);
  const gen = c.measureText("Şimdi").width + 18;
  hap(c, sx - gen / 2, k.y0 - 24, gen, 18); c.fillStyle = "#FFFFFF"; c.fill();
  c.fillStyle = RENK.zemin; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("Şimdi", sx, k.y0 - 14.5);
}

/** Saatlik program platoları: dikey duvar yok (yalnız silik iz); her saat net bir yatay çizgi. */
function platolar(c: Cizer, k: Kutu, program: readonly number[], a: number) {
  const { X, Y } = olcek(k), n = program.length;
  c.globalAlpha = a;
  c.lineWidth = 1; c.strokeStyle = ton(RENK.tahmin, 0.14);
  for (let i = 1; i < n; i++) if (program[i] !== program[i - 1]) dikey(c, keskin(X(i / n)), Y(program[i - 1]), Y(program[i]));
  c.lineWidth = KALINLIK.plato; c.lineCap = "butt"; c.strokeStyle = RENK.tahmin;
  program.forEach((p, i) => yatay(c, X(i / n), X((i + 1) / n), Y(p)));
  c.globalAlpha = 1;
}

/** EAK rozetinin metni: sınır değeri veriden okunur. */
export const eakRozeti = (m: ProgramModeli) => `EAK %${Math.round(m.eak * 100)}`;

function programZemin(c: Cizer, m: ProgramModeli, k: Kutu, a: (s: Seri) => number) {
  const { X, Y } = olcek(k), n = m.adet;
  const tepe = Math.max(...m.saatler.map((s) => s.program));
  const g = c.createLinearGradient(0, Y(tepe), 0, k.y1);
  g.addColorStop(0, ton(RENK.tahmin, 0.18)); g.addColorStop(1, ton(RENK.tahmin, 0));
  m.saatler.forEach((s, i) => {
    if (s.iyimser <= 0) return;
    const x0 = X(i / n), x1 = X((i + 1) / n);
    c.globalAlpha = a("tahmin");
    c.fillStyle = g; c.fillRect(x0, Y(s.program), x1 - x0, k.y1 - Y(s.program));
    c.globalAlpha = a("bant");
    c.fillStyle = ton(RENK.tahmin, 0.2); c.fillRect(x0, Y(s.iyimser), x1 - x0, Y(s.kotumser) - Y(s.iyimser));
    c.lineWidth = KALINLIK.kenar; c.strokeStyle = ton(RENK.tahmin, 0.55);
    yatay(c, x0, x1, Y(s.iyimser)); yatay(c, x0, x1, Y(s.kotumser));
  });
  platolar(c, k, m.saatler.map((s) => s.program), a("tahmin"));
  // EAK tavanı: kesikli çizgi ve grafiğin İÇİNDE, sağ kenarda çerçeveli rozet
  c.globalAlpha = a("sinir");
  const y = keskin(Y(m.eak));
  c.setLineDash([4, 4]); c.lineWidth = 1; c.strokeStyle = RENK.sinir;
  yatay(c, k.x0, k.x1, y); c.setLineDash([]);
  c.font = YAZI(500);
  const yazi = eakRozeti(m), gen = Math.ceil(c.measureText(yazi).width) + 14, x = Math.floor(k.x1 - gen - 4) + 0.5;
  c.fillStyle = RENK.zemin; c.fillRect(x, y + 6, gen, 20);
  c.strokeStyle = beyaz(0.34); c.strokeRect(x, y + 6, gen, 20);
  c.fillStyle = RENK.yazi; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(yazi, x + gen / 2, y + 16.5);
  c.globalAlpha = 1;
}

function sapmaZemin(c: Cizer, m: SapmaModeli, k: Kutu, a: (s: Seri) => number) {
  const { X, Y } = olcek(k), n = m.adet, alt = k.alt!;
  const gercek = m.gercek.map((v, i) => [X((i + 0.5) / m.gercek.length), Y(v)] as const);
  c.globalAlpha = a("gercek");
  isik(c, gercek, k.y1, RENK.gercek, 0.22);
  egri(c, gercek, RENK.gercek);
  platolar(c, k, m.saatler.map((s) => s.program), a("tahmin"));
  // alt panel: ince ayırıcı, sıfır ekseni, saatlik sapma çubukları
  const sifir = keskin((alt.y0 + alt.y1) / 2), yari = (alt.y1 - alt.y0) / 2 - 1;
  c.lineWidth = 1; c.strokeStyle = beyaz(0.14);
  yatay(c, k.x0, k.x1, keskin(alt.y0 - PANEL_ARASI / 2));
  c.strokeStyle = beyaz(0.28);
  yatay(c, k.x0, k.x1, sifir);
  c.font = YAZI(400); c.fillStyle = RENK.soluk; c.textBaseline = "middle";
  c.textAlign = "right"; c.fillText("0", k.x0 - 8, sifir);
  c.textAlign = "left"; c.fillText("Saatlik sapma (puan)", k.x0 + 4, alt.y0 + 7);
  c.globalAlpha = a("fark");
  m.saatler.forEach((s, i) => {
    if (s.yon === "esit") return;
    const x0 = X((i + 0.19) / n), x1 = X((i + 0.81) / n), boy = Math.max(2, (Math.abs(s.fark) / m.enBuyukFark) * yari);
    c.fillStyle = RENK[s.yon];
    c.fillRect(x0, s.yon === "fazla" ? sifir - boy : sifir, x1 - x0, boy);
  });
  c.globalAlpha = 1;
}

/** Grafiğin tamamı (imleç dışında). `vurgu` verilirse yalnız o seri tam, ötekiler beşte bir açıklıkta çizilir. */
export function zeminCiz(c: Cizer, model: GorunumModeli, b: Boyut, vurgu: Seri | null = null) {
  const k = kutu(model, b), a = (s: Seri) => (vurgu === null || vurgu === s ? 1 : 0.2);
  c.clearRect(0, 0, b.w, b.h);
  izgara(c, k, model.tur !== "program");
  if (model.tur === "tahmin") tahminZemin(c, model, k, a);
  else if (model.tur === "program") programZemin(c, model, k, a);
  else sapmaZemin(c, model, k, a);
}

/** İmleç konumundaki etkin nokta: çizilen çizginin tam üstünde. Üretim yoksa nokta çizilmez. */
export function etkinNokta(model: GorunumModeli, konum: number): { deger: number; renk: string } | null {
  if (model.tur === "tahmin") {
    const gecmis = konum <= model.simdiKonum;
    const deger = araDeger(model.degerler.map((d, i) => (gecmis ? (i <= model.simdi ? d.gercek : null) : i >= model.simdi ? d.tahmin : null)), konum);
    return deger === null ? null : { deger, renk: gecmis ? RENK.gercek : RENK.tahmin };
  }
  if (model.tur === "program") return { deger: model.saatler[indeksBul(konum, model.adet)].program, renk: RENK.tahmin };
  return { deger: araDeger(model.gercek, konum) ?? 0, renk: RENK.gercek };
}

const HAP_BOYU = 18;
/** Her karede: eksen işaretleri, bir piksellik imleç, dış halkalı etkin nokta ve eksendeki zaman hapı. Hapın yaklaştığı
 *  sabit işaretin yazısı çizilmez; ikincil işaret (ara saat) dar tuvalde komşusuna değiyorsa atlanır. */
export function imlecCiz(c: Cizer, model: GorunumModeli, b: Boyut, konum: number) {
  const k = kutu(model, b), { X, Y } = olcek(k), u = sikistir(konum);
  c.font = YAZI(600);
  const hapGen = Math.ceil(c.measureText("00:00").width) + 16;
  const hapX = sikistir(X(u) - hapGen / 2, k.x0 - 6, b.w - hapGen - 1), hapY = k.taban + 5;
  // eksen işaretleri: dilimin başlangıç sınırında kısa çentik, yazısı sağında
  c.font = YAZI(400); c.textAlign = "left"; c.textBaseline = "middle"; c.lineWidth = 1;
  let sonSag = -Infinity;
  for (const i of model.isaretler) {
    const x = X(i.konum), gen = c.measureText(i.ad).width;
    c.strokeStyle = beyaz(0.28);
    dikey(c, keskin(x), k.taban + 1, k.taban + 6);
    if (x + 5 + gen > b.w - 1 || (i.ikincil && x < sonSag + 14)) continue;
    if (!i.ikincil) sonSag = x + 5 + gen;
    if (x + 5 < hapX + hapGen + 6 && x + 5 + gen > hapX - 6) continue;
    if (i.ikincil) sonSag = x + 5 + gen;
    c.fillStyle = RENK.soluk;
    c.fillText(i.ad, x + 5, hapY + HAP_BOYU / 2 + 0.5);
  }
  const ix = keskin(X(u));
  c.strokeStyle = beyaz(0.62);
  dikey(c, ix, k.y0, k.alt ? k.alt.y1 : k.y1);
  const n = etkinNokta(model, u);
  if (n && n.deger > 0) {
    const y = Y(n.deger);
    c.beginPath(); c.arc(ix, y, 7.5, 0, Math.PI * 2); c.fillStyle = ton(n.renk, 0.3); c.fill();
    c.beginPath(); c.arc(ix, y, 4, 0, Math.PI * 2); c.fillStyle = n.renk; c.fill();
    c.lineWidth = 1.5; c.strokeStyle = "#FFFFFF"; c.stroke();
  }
  hap(c, hapX, hapY, hapGen, HAP_BOYU); c.fillStyle = "#FFFFFF"; c.fill();
  c.font = YAZI(600); c.fillStyle = RENK.zemin; c.textAlign = "center";
  c.fillText(model.saat(u), hapX + hapGen / 2, hapY + HAP_BOYU / 2 + 0.5);
}
