/** Saf option kurucu — (girdi, tema) => EChartsOption + özet. Yan etkisiz, DOM yok; snapshot/yapı testli (test/grafik/tahminOption.test.ts).
 *  Veri doğruluğu: UTC→santral tz; damga aralık başı; kW ham veri seride KALIR (eksen/tooltip biçimler, toplam = girdi toplamı);
 *  eksik null (bağlanmaz); bant tutarsızsa o saatte çizilmez ve sayılır; bant tavana dayalıysa kırpık şeridi; sayı uydurulmaz.
 *  Görsel: mavi=tahmin (geçmiş/gelecek iki ton), amber=YALNIZ gerçekleşen, gece şeridi, gün sınırı, AC tavanı, «şimdi», ölçüm boşluğu şeridi. */
import type { EChartsOption, SeriesOption } from "echarts";
import type { GercekNoktasi, GrafikKipi, GunesCifti, Santral, TahminNoktasi } from "../tipler";
import { eksenAdi, eksenYazisi, tabanCizgisi, tooltipKutusu, yonStili, type GrafikTema, type Yon } from "../tema";
import { aralikBasligi, eksenEtiketi, etiketGoster, gunAnahtari, gunHaftaYaz, gunSiniriIndeksleri, saatYaz, tamZamanYaz, toMs, tzSaat } from "../olcek/zaman";
import { eksenDegeriYaz, eksenMerdiveni, enerjiYaz, gucBirimi, gucYaz, yuzdeYaz, type GucBirimi } from "../olcek/birim";
import { gercekHizala, izgaraKur } from "../veri/saatlikSeri";
import { bantHazirla, bantSature } from "../veri/bant";
import { ardisik, boslukAraliklari } from "../veri/eksik";
import { gecmisGelecek, sinirIndeksi } from "../veri/simdi";
import { gunlukEnerji } from "../veri/gunluk";
import { geceAraliklari } from "../veri/gece";
import { tooltipHtml, type TooltipSatiri } from "../etkilesim/tooltip";

export type TahminGirdi = {
  forecast: TahminNoktasi[]; plant: Santral; nowMs: number; nowValue: number | null; mode: GrafikKipi;
  actual?: GercekNoktasi[]; gunes?: GunesCifti[];
  /** kap < 480 px: punto 11, etiket seyrek, tooltip dokunmada, eksen adı yok */
  dar: boolean;
  /** çizim alanı yüksekliği (px) — U2 3 px asgari bant ve kırpık şerit kalınlığı için */
  cizimYuksekligiPx: number;
  dataZoom: boolean;
  /** renk-körü kipi: ECharts decal desenleri (aria) */
  desen?: boolean;
  /** 30.11 yeniden tasarım: görsel yön (A operasyon / B editoryal); varsayılan A */
  yon?: Yon;
};

export type TahminOzeti = {
  birim: GucBirimi; tavanKw: number; n: number; gecmisSaat: number; gelecekSaat: number; eksikSaat: number; duzenli: boolean;
  tepeKw: number | null; tepeMs: number | null; p50ToplamKwh: number; gercekSaat: number; gercekToplamKwh: number; boslukSaat: number;
  disBant: boolean; icBant: boolean; tutarsizSaat: number; bantsizSaat: number; kirpikSaat: number; asimSaat: number; geceSerit: number;
  gunlukSatir: number; basMs: number | null; bitMs: number | null;
  /** günlük enerji kipi (15g): tepe gün ve tam ölçülmüş gün sayısı */
  enerjiKip: boolean; tepeGunKwh: number | null; tepeGunEtiket: string | null; tamGunGercek: number;
};

export type TahminKurulum = { option: EChartsOption; ozet: TahminOzeti };

const enYakinIdx = (zamanMs: number[], ms: number): number => {
  let en = 0, enD = Infinity;
  for (let i = 0; i < zamanMs.length; i++) { const d = Math.abs(zamanMs[i] - ms); if (d < enD) { enD = d; en = i; } }
  return en;
};

export function tahminOption(g: TahminGirdi, t: GrafikTema): TahminKurulum {
  const tz = g.plant.timezone;
  const acKw = g.plant.acCapacityKw ?? null;
  const gunluk = g.mode === "daily";
  const enBuyukKw = gunluk
    ? Math.max(0, ...gunlukEnerji(g.forecast, g.actual ?? [], tz).map((d) => Math.max(d.p50Kwh, d.p90Kwh ?? 0, d.gercekKwh ?? 0)))
    : Math.max(acKw ?? 0, ...g.forecast.map((p) => Math.max(p.p50, p.p90 ?? p.p50)), 0);
  // günlük kipte eksen ENERJİ (kWh/MWh): aynı 10 MW(h) eşiği; GucBirimi yapısı yeniden kullanılır (ad farklı)
  const birim: GucBirimi = gunluk ? { ...gucBirimi(enBuyukKw), ad: (enBuyukKw >= 10_000 ? "MWh" : "kWh") as never } : gucBirimi(Math.max(acKw ?? 0, enBuyukKw));
  const { tavan, aralik } = eksenMerdiveni(enBuyukKw / birim.bol);
  const tavanKw = tavan * birim.bol, aralikKw = aralik * birim.bol;
  const kwPx = tavanKw / Math.max(g.cizimYuksekligiPx, 1);
  const minKw = 3 * kwPx;
  const series: SeriesOption[] = [];
  const yon: Yon = g.yon ?? "A";
  const st = yonStili(yon);
  // A: monoton yumuşatma (değer değişmez, yalnız ara çizim); B: doğrusal (TR referansları: spline tepe kaydırır)
  const puruzsuz = st.dogrusal ? { smooth: 0 } : { smooth: 0.3, smoothMonotone: "x" as const };
  // bant = görünmez taban (alt) + fark yığını (dolgu); kenarlar: dış P10/P90 kesikli/noktalı, iç P25/P75 düz ince (Solargis iki kademe + OCF kenar dili)
  const bantSerisi = (ad: string, alt: (number | null)[], ust: (number | null)[], yigin: string, dolgu: string, kenar: string, dis: boolean, z: number): SeriesOption[] => {
    const fark = ust.map((u, i) => (u === null || alt[i] === null ? null : u - (alt[i] as number)));
    const dolguOp = dis ? st.bantDolguDis : st.bantDolguIc;
    const kenarTur = dis ? st.bantKenarDis : st.bantKenarIc;
    const cizgi = { color: kenar, opacity: st.bantKenarOpak, width: dis ? t.kalinlik.bantKenar : 1, type: kenarTur };
    return [
      { name: ad, type: "line", stack: yigin, data: alt, lineStyle: cizgi, symbol: "none", silent: true, z, ...puruzsuz },
      { name: ad, type: "line", stack: yigin, data: fark, lineStyle: cizgi, symbol: "none", silent: true, z, areaStyle: { color: dolgu, opacity: dolguOp }, ...puruzsuz },
    ];
  };
  let cats: string[] = [], zamanMs: number[] = [], sinir = -1, adimMs = 3_600_000;
  let tooltipFmt: (c: string) => string = () => "";
  let etiketFn: (i: number, v: string) => boolean = () => true;
  let etiketBicim: (v: string) => string = (v) => v;
  let gunCizgileri: string[] = [];
  let asimIdx: boolean[] = [], kirpikIdx: boolean[] = [], boslukSeritleri: [number, number][] = [];
  const ozet: TahminOzeti = {
    birim, tavanKw, n: 0, gecmisSaat: 0, gelecekSaat: 0, eksikSaat: 0, duzenli: true, tepeKw: null, tepeMs: null, p50ToplamKwh: 0,
    gercekSaat: 0, gercekToplamKwh: 0, boslukSaat: 0, disBant: false, icBant: false, tutarsizSaat: 0, bantsizSaat: 0, kirpikSaat: 0, asimSaat: 0,
    geceSerit: 0, gunlukSatir: 0, basMs: null, bitMs: null, enerjiKip: false, tepeGunKwh: null, tepeGunEtiket: null, tamGunGercek: 0,
  };
  const altBaslik = (gecmis: boolean) => (gecmis ? "geçmiş" : "tahmin");

  if (!gunluk) {
    // ---------- saatlik ----------
    const iz = izgaraKur(g.forecast);
    zamanMs = iz.zamanMs; adimMs = iz.adimMs;
    cats = zamanMs.map((ms) => new Date(ms).toISOString());
    sinir = sinirIndeksi(zamanMs, g.nowMs);
    ozet.n = cats.length; ozet.eksikSaat = iz.eksikSaat; ozet.duzenli = iz.duzenli;
    ozet.basMs = zamanMs[0] ?? null; ozet.bitMs = zamanMs.length ? zamanMs[zamanMs.length - 1] + adimMs : null;
    gunCizgileri = gunSiniriIndeksleri(zamanMs, tz).map((i) => cats[i]);
    // 30.11: gün adı ikinci eksende olduğundan birinci eksen YALNIZ saat yazar (00:00 yazılmaz; gün sınırı çizgi + tik); 7g'de etiket yok
    etiketFn = (i, _v) => cats.length > 100 ? false : etiketGoster(zamanMs[i], tz, cats.length, g.dar) && tzSaat(zamanMs[i], tz) !== 0;
    etiketBicim = (v) => (tzSaat(toMs(v), tz) === 0 ? "" : eksenEtiketi(toMs(v), tz));
    const b = bantHazirla(iz.noktalar, acKw);
    ozet.disBant = b.disVar; ozet.icBant = b.icVar; ozet.tutarsizSaat = b.tutarsiz; ozet.bantsizSaat = b.bantsiz;
    asimIdx = b.asim; kirpikIdx = b.kirpik;
    ozet.asimSaat = b.asim.filter(Boolean).length; ozet.kirpikSaat = b.kirpik.filter(Boolean).length;
    const p50 = iz.noktalar.map((p) => (p ? p.p50 : null));
    for (let i = 0; i < p50.length; i++) { const v = p50[i]; if (v === null) continue; ozet.p50ToplamKwh += v * (adimMs / 3_600_000); if (ozet.tepeKw === null || v > ozet.tepeKw) { ozet.tepeKw = v; ozet.tepeMs = zamanMs[i]; } if (i <= sinir) ozet.gecmisSaat += 1; else ozet.gelecekSaat += 1; }
    const gercek = gercekHizala(zamanMs, g.actual ?? [], adimMs);
    boslukSeritleri = boslukAraliklari(gercek);
    for (const [a, c] of boslukSeritleri) ozet.boslukSaat += c - a + 1;
    for (const v of gercek) if (v !== null) { ozet.gercekSaat += 1; ozet.gercekToplamKwh += v * (adimMs / 3_600_000); }

    if (b.disVar) {
      const alt = b.dis.map((x, i) => (x.alt === null ? null : (x.ust as number) - x.alt < minKw ? Math.max(0, (p50[i] as number) - minKw / 2) : x.alt));
      const ust = b.dis.map((x, i) => (x.ust === null ? null : x.ust - (x.alt as number) < minKw ? Math.min(tavanKw, (p50[i] as number) + minKw / 2) : x.ust));
      const A = gecmisGelecek(alt, sinir), U = gecmisGelecek(ust, sinir);
      series.push(...bantSerisi("bantDisGecmis", A.gecmis, U.gecmis, "b_gecmis", t.renk.bantGecmis, t.renk.bantGecmisKenar, true, t.z.bantGecmis),
                  ...bantSerisi("bantDisGelecek", A.gelecek, U.gelecek, "b_gelecek", t.renk.bantGelecek, t.renk.bantGelecekKenar, true, t.z.bantGelecek));
    }
    if (b.icVar) {
      const A = gecmisGelecek(b.ic.map((x) => x.alt), sinir), U = gecmisGelecek(b.ic.map((x) => x.ust), sinir);
      series.push(...bantSerisi("bantIcGecmis", A.gecmis, U.gecmis, "b_ic_gecmis", t.renk.bant2Gecmis, t.renk.bantGecmisKenar, false, t.z.bantGecmis + 0.5),
                  ...bantSerisi("bantIcGelecek", A.gelecek, U.gelecek, "b_ic_gelecek", t.renk.bant2Gelecek, t.renk.bantGelecekKenar, false, t.z.bantGelecek + 0.5));
    }
    if (ozet.gercekSaat > 0) {
      series.push({ name: "gerceklesen", type: "line", data: gercek, lineStyle: { color: t.renk.gerceklesen, width: t.kalinlik.gerceklesen },
                    symbol: st.olcumNokta ? "circle" : "none", symbolSize: 5, showSymbol: st.olcumNokta, itemStyle: { color: t.renk.gerceklesen, borderColor: t.renk.yuzey, borderWidth: 1 },
                    ...(st.gerceklesenDolgu ? { areaStyle: { color: t.renk.gerceklesen, opacity: 0.10 } } : {}),   // C: gerçekleşen ENERJİ dolgusu (SMA/FusionSolar üretim alanı dili; yalnız ölçülü saatler)
                    connectNulls: false, z: t.z.p50Gecmis + 0.6, ...puruzsuz });
    }
    if (g.gunes && g.gunes.length > 0 && cats.length > 1) {
      const tMin = zamanMs[0], tMax = zamanMs[zamanMs.length - 1];
      const isaretler: { cat: string; text: string; i: number }[] = [];
      for (const s of g.gunes) for (const [ms, ad] of [[toMs(s.dogus), "doğuş"], [toMs(s.batis), "batış"]] as [number, string][])
        if (Number.isFinite(ms) && ms >= tMin && ms <= tMax) { const i = enYakinIdx(zamanMs, ms); isaretler.push({ cat: cats[i], text: `${ad} ${saatYaz(ms, tz)}`, i }); }
      // 30.11: çok günlü (>48 sa) ya da dar görünümde tikler eksen etiketlerinin üstüne biniyordu (7g karesi) → gece şeridi yeter, işaret yok
      const etiketli = cats.length <= 48 && !g.dar && !st.gunesSeridi;   // C: güneş günü şeridi doğuş/batışı taşır; çizim içinde tekrar yok
      if (isaretler.length && etiketli) {
        // 30.11: kenara yakın etiket (ilk/son 3 hücre) çizim alanının dışına taşmasın → sağa/sola hizalı
        const hiza = (i: number) => (i <= 2 ? "left" : i >= cats.length - 3 ? "right" : "center");
        series.push({ name: "__gunes", type: "scatter", data: [], silent: true, z: t.z.kurallar,
          markPoint: { symbol: "rect", symbolSize: [2.4, 10], symbolOffset: [0, 5], itemStyle: { color: t.renk.soluk }, silent: true,
            label: { show: etiketli, position: "top", distance: 8, color: t.renk.soluk, fontFamily: t.font, fontSize: t.punto.not },
            data: isaretler.map((m) => ({ coord: [m.cat, 0], label: { formatter: m.text, align: hiza(m.i) } })) } } as unknown as SeriesOption);
      }
    }
    const P = gecmisGelecek(p50, sinir);
    series.push(
      { name: "p50Gecmis", type: "line", data: P.gecmis, lineStyle: { color: st.gecmisAyniTon ? t.renk.p50Guclu : t.renk.p50Gecmis, opacity: st.gecmisAyniTon ? 0.55 : 1, width: t.kalinlik.p50Gecmis, cap: "round", join: "round" }, symbol: "none", connectNulls: false, z: t.z.p50Gecmis, ...puruzsuz },
      { name: "p50Gelecek", type: "line", data: P.gelecek, lineStyle: { color: t.renk.p50Guclu, width: t.kalinlik.p50Gelecek, cap: "round", join: "round", type: st.gelecekKesikli ? [7, 5] : "solid" }, symbol: "none", connectNulls: false, z: t.z.p50Gelecek, ...puruzsuz },
    );
    if (acKw !== null) {
      const ustu = p50.map((v) => (v !== null && v > acKw ? v : null));
      if (ustu.some((v) => v !== null)) series.push({ name: "asim", type: "line", data: ustu, lineStyle: { color: t.renk.p50Guclu, width: t.kalinlik.asim, cap: "round" }, symbol: "none", silent: true, z: t.z.asim, ...puruzsuz });
    }
    const byCat = new Map(cats.map((c, i) => [c, i]));
    tooltipFmt = (c: string) => {
      const i = byCat.get(c); if (i === undefined) return "";
      const p = iz.noktalar[i], gecmis = zamanMs[i] <= g.nowMs, olcum = gercek[i];
      const satirlar: TooltipSatiri[] = [];
      const notlar: string[] = [];
      satirlar.push({ etiket: "Tahmin P50", deger: gucYaz(p?.p50 ?? null, birim), im: gecmis ? t.renk.p50Gecmis : t.renk.p50Guclu });
      if (gecmis) {
        satirlar.push({ etiket: "Gerçekleşen", deger: gucYaz(olcum, birim), im: t.renk.gerceklesen });
        if (olcum !== null && p) {
          const fark = olcum - p.p50;
          satirlar.push({ etiket: "Fark (gerçek − tahmin)", deger: `${fark >= 0 ? "+" : ""}${gucYaz(fark, birim)}${p.p50 > 0 ? ` · ${yuzdeYaz((fark / p.p50) * 100)}` : ""}` });
        } else if (olcum === null && boslukSeritleri.some(([a, c2]) => i >= a && i <= c2)) notlar.push("Bu saatte ölçüm yok; çizgi kesik bırakıldı.");
      }
      if (p && b.icVar) satirlar.push({ etiket: "P25–P75", deger: b.ic[i].alt === null ? "—" : `${gucYaz(b.ic[i].alt, birim, false)} – ${gucYaz(b.ic[i].ust, birim)}`, im: gecmis ? t.renk.bant2Gecmis : t.renk.bant2Gelecek, imTuru: "dolgu" });
      if (p && b.disVar) satirlar.push({ etiket: "P10–P90", deger: b.dis[i].alt === null ? "—" : `${gucYaz(b.dis[i].alt, birim, false)} – ${gucYaz(b.dis[i].ust, birim)}`, im: gecmis ? t.renk.bantGecmis : t.renk.bantGelecek, imTuru: "dolgu" });
      if (p && acKw !== null) satirlar.push({ etiket: "AC payı", deger: gucYaz(acKw - p.p50, birim), im: t.renk.sinir, imTuru: "kesik" });
      if (!p) notlar.push("Bu saat için tahmin kaydı yok.");
      else if (b.disVar && !(typeof p.p10 === "number" && typeof p.p90 === "number")) notlar.push("Bu saatin tahmininde aralık yok.");
      else if ((b.disVar && b.dis[i].alt === null) || (b.icVar && typeof p.p25 === "number" && b.ic[i].alt === null)) notlar.push("Aralık değerleri tutarsız; bu saatte bant çizilmedi.");
      if (p && bantSature(p.p90, acKw)) notlar.push("Aralık AC sınırına dayalı; üst değer kırpılmış.");
      return tooltipHtml(t, { baslik: aralikBasligi(zamanMs[i], adimMs, tz), altBaslik: altBaslik(gecmis), satirlar, notlar });
    };
  } else {
    // ---------- günlük ENERJİ (15g; 30.11 görsel parti): P50 çubuk (geçmiş/gelecek ton), P10–P90 bıyık, tam ölçülmüş günde gerçekleşen çubuğu.
    // Değerler sayfadaki «Günlük toplamlar» tablosuyla aynı kural (saatlik kW × 1 sa); kısmî gün soluk çubuk + tooltip notu. Sayı uydurulmaz.
    const gunler = gunlukEnerji(g.forecast, g.actual ?? [], tz);
    cats = gunler.map((d) => d.etiket); zamanMs = gunler.map((d) => d.ilkMs);
    ozet.n = cats.length; ozet.gunlukSatir = cats.length; ozet.enerjiKip = true;
    ozet.basMs = gunler[0]?.ilkMs ?? null; ozet.bitMs = gunler.length ? gunler[gunler.length - 1].sonMs + 3_600_000 : null;
    let s = -1; for (let i = 0; i < gunler.length; i++) if (gunler[i].sonMs <= g.nowMs) s = i; sinir = s;
    etiketFn = () => true; etiketBicim = (v) => v;
    const qVar = gunler.length > 0 && gunler.some((d) => d.p10Kwh !== null && d.p90Kwh !== null);
    ozet.disBant = qVar;
    for (let i = 0; i < gunler.length; i++) {
      const d = gunler[i]; ozet.p50ToplamKwh += d.p50Kwh;
      if (ozet.tepeGunKwh === null || d.p50Kwh > ozet.tepeGunKwh) { ozet.tepeGunKwh = d.p50Kwh; ozet.tepeGunEtiket = d.etiket; }
      if (i <= sinir) ozet.gecmisSaat += d.saat; else ozet.gelecekSaat += d.saat;
      if (d.gercekKwh !== null) { ozet.tamGunGercek += 1; ozet.gercekToplamKwh += d.gercekKwh; ozet.gercekSaat += d.gercekSaat; }
    }
    const cubuk = (ad: string, renk: string, sec: (d: (typeof gunler)[number], i: number) => number | null, genislik: string, z: number): SeriesOption => ({
      name: ad, type: "bar", barWidth: genislik, barGap: "-100%", barCategoryGap: "32%", z, silent: false,
      itemStyle: { color: renk, borderRadius: [2, 2, 0, 0] },
      data: gunler.map((d, i) => { const v = sec(d, i); return v === null ? null : d.kismi ? { value: v, itemStyle: { opacity: 0.55 } } : v; }) as never,
    });
    if (st.gunlukAralikCubugu) {
      // B: P10–P90 yarı saydam ARALIK çubuğu + P50 kısa yatay çizgi (Solargis Monitor «kutu + çizgi» kalıbı); gerçekleşen amber çubuk tam günlerde
      if (ozet.tamGunGercek > 0) series.push(cubuk("gerceklesenGun", t.renk.gerceklesen, (d) => d.gercekKwh, "34%", t.z.p50Gecmis));
      series.push({
        name: "gunlukAralikKutu", type: "custom", z: t.z.p50Gelecek, silent: true,
        renderItem: ((params: { dataIndex: number }, api: { value: (i: number) => number; coord: (v: number[]) => number[]; size: (v: number[]) => number[] }) => {
          const i = params.dataIndex, lo = api.value(1), hi = api.value(2), p50 = api.value(3), gecmis = api.value(4) === 1, kismi = api.value(5) === 1;
          const gen = api.size([1, 0])[0] * 0.58, [x, yP50] = api.coord([i, p50]);
          const renk = gecmis ? t.renk.p50Gecmis : t.renk.p50Guclu, dolgu = gecmis ? t.renk.bantGecmis : t.renk.bantGelecek;
          const cocuklar: unknown[] = [];
          if (Number.isFinite(lo) && Number.isFinite(hi)) { const [, yUst] = api.coord([i, hi]); const [, yAlt] = api.coord([i, lo]);
            cocuklar.push({ type: "rect", shape: { x: x - gen / 2, y: yUst, width: gen, height: Math.max(1, yAlt - yUst), r: 3 }, style: { fill: dolgu, stroke: renk, lineWidth: 1, opacity: kismi ? 0.55 : 1 } }); }
          cocuklar.push({ type: "rect", shape: { x: x - gen / 2, y: yP50 - 1.5, width: gen, height: 3 }, style: { fill: renk, opacity: kismi ? 0.55 : 1 } });
          return { type: "group", children: cocuklar };
        }) as never,
        encode: { x: 0, y: [1, 2, 3] },
        data: gunler.map((d, i) => [i, d.p10Kwh ?? NaN, d.p90Kwh ?? NaN, d.p50Kwh, i <= sinir ? 1 : 0, d.kismi ? 1 : 0]) as never,
      } as unknown as SeriesOption);
    } else {
      series.push(
        cubuk("gunlukGecmis", t.renk.p50Gecmis, (d, i) => (i <= sinir ? d.p50Kwh : null), "58%", t.z.p50Gecmis),
        cubuk("gunlukGelecek", t.renk.p50Guclu, (d, i) => (i > sinir ? d.p50Kwh : null), "58%", t.z.p50Gelecek),
      );
      if (ozet.tamGunGercek > 0) series.push(cubuk("gerceklesenGun", t.renk.gerceklesen, (d) => d.gercekKwh, "26%", t.z.asim));
    }
    if (qVar && !st.gunlukAralikCubugu) {
      // P10–P90 bıyığı: custom seri — dikey çizgi + kısa kapaklar; renk bant kenarı jetonu (geçmiş/gelecek)
      series.push({
        name: "gunlukAralik", type: "custom", z: t.z.simdiNoktasi, silent: true,
        renderItem: ((params: { dataIndex: number }, api: { value: (i: number) => number; coord: (v: number[]) => number[]; size: (v: number[]) => number[] }) => {
          const i = params.dataIndex, lo = api.value(1), hi = api.value(2), gecmis = api.value(3) === 1;
          if (!Number.isFinite(lo) || !Number.isFinite(hi)) return null;
          const [x, yUst] = api.coord([i, hi]); const [, yAlt] = api.coord([i, lo]);
          const kap = Math.max(4, api.size([1, 0])[0] * 0.16);
          const stil = { stroke: gecmis ? t.renk.bantGecmisKenar : t.renk.bantGelecekKenar, lineWidth: 1.5 };
          return { type: "group", children: [
            { type: "line", shape: { x1: x, y1: yUst, x2: x, y2: yAlt }, style: stil },
            { type: "line", shape: { x1: x - kap, y1: yUst, x2: x + kap, y2: yUst }, style: stil },
            { type: "line", shape: { x1: x - kap, y1: yAlt, x2: x + kap, y2: yAlt }, style: stil },
          ] };
        }) as never,
        encode: { x: 0, y: [1, 2] },
        data: gunler.map((d, i) => [i, d.p10Kwh ?? NaN, d.p90Kwh ?? NaN, i <= sinir ? 1 : 0]) as never,
      } as unknown as SeriesOption);
    }
    const byEtiket = new Map(gunler.map((d, i) => [d.etiket, i]));
    tooltipFmt = (c: string) => {
      const i = byEtiket.get(c); if (i === undefined) return "";
      const d = gunler[i], gecmis = i <= sinir;
      const satirlar: TooltipSatiri[] = [{ etiket: "Tahmin P50", deger: enerjiYaz(d.p50Kwh), im: gecmis ? t.renk.p50Gecmis : t.renk.p50Guclu, imTuru: "dolgu" }];
      const notlar: string[] = [];
      if (gecmis) {
        satirlar.push({ etiket: "Gerçekleşen", deger: enerjiYaz(d.gercekKwh), im: t.renk.gerceklesen, imTuru: "dolgu" });
        if (d.gercekKwh !== null) { const fark = d.gercekKwh - d.p50Kwh; satirlar.push({ etiket: "Fark (gerçek − tahmin)", deger: `${fark >= 0 ? "+" : ""}${enerjiYaz(fark)}${d.p50Kwh > 0 ? ` · ${yuzdeYaz((fark / d.p50Kwh) * 100)}` : ""}` }); }
        else if (d.gercekSaat > 0) notlar.push(`Günün ${d.gercekSaat} saati ölçülü; eksik günün toplamı yazılmaz.`);
      }
      if (d.p10Kwh !== null && d.p90Kwh !== null) satirlar.push({ etiket: "P10–P90", deger: `${enerjiYaz(d.p10Kwh).replace(/ (kWh|MWh)$/, "")} – ${enerjiYaz(d.p90Kwh)}`, im: gecmis ? t.renk.bantGecmisKenar : t.renk.bantGelecekKenar, imTuru: "cizgi" });
      if (d.kismi) notlar.push(`Günün ${d.saat} saati pencerede; kısmî gün.`);
      return tooltipHtml(t, { baslik: `${d.etiket} · günlük toplam`, altBaslik: altBaslik(gecmis), satirlar, notlar });
    };
  }

  // ---------- kurallar: gece şeridi, ölçüm boşluğu, gün sınırı, AC, aşım tintı, kırpık şerit ----------
  const markArea: unknown[] = [];
  if (!gunluk && zamanMs.length > 1 && ozet.basMs !== null && ozet.bitMs !== null) {
    const geceler = geceAraliklari(g.gunes, ozet.basMs, ozet.bitMs);
    for (const ge of geceler) {
      const a = enYakinIdx(zamanMs, ge.basMs), c = enYakinIdx(zamanMs, ge.bitMs);
      if (c > a) {
        if (st.geceSerit) markArea.push([{ xAxis: cats[a], itemStyle: { color: t.renk.gece } }, { xAxis: cats[c] }]);
        if (st.geceRaf) markArea.push([{ xAxis: cats[a], yAxis: 0, itemStyle: { color: t.renk.geceRaf } }, { xAxis: cats[c], yAxis: tavanKw * 0.012 }]);
        ozet.geceSerit += 1;
      }
    }
    if (st.zebra) {   // çift günler hafif dolgu (gün ayrımı; Grafana/Solargis gün kolonu dili)
      const anahtarlar = zamanMs.map((ms) => gunAnahtari(ms, tz));
      let bas = 0;
      for (let i = 1; i <= anahtarlar.length; i++) if (i === anahtarlar.length || anahtarlar[i] !== anahtarlar[bas]) {
        const sira = new Set(anahtarlar.slice(0, bas)).size;
        if (sira % 2 === 1) markArea.push([{ xAxis: cats[bas], itemStyle: { color: t.renk.gunCift } }, { xAxis: cats[Math.min(i, cats.length - 1)] }]);
        bas = i;
      }
    }
    if (!st.gunesSeridi) for (const [a, c] of boslukSeritleri) markArea.push([{ xAxis: cats[Math.max(0, a - 1)], yAxis: 0, itemStyle: { color: t.renk.eksik } }, { xAxis: cats[Math.min(cats.length - 1, c + 1)], yAxis: tavanKw }]);
  }
  if (acKw !== null && !gunluk) {
    for (const [a, c] of ardisik(asimIdx)) markArea.push([{ xAxis: cats[a], yAxis: acKw, itemStyle: { color: t.renk.sinirTint } }, { xAxis: cats[c], yAxis: tavanKw }]);
    for (const [a, c] of ardisik(kirpikIdx)) markArea.push([{ xAxis: cats[a], yAxis: acKw, itemStyle: { color: t.renk.satureTint } }, { xAxis: cats[c], yAxis: Math.max(0, acKw - 3 * kwPx) }]);
  }
  series.push({
    name: "__kurallar", type: "line", data: [], silent: true, z: t.z.kurallar,
    markLine: { silent: true, symbol: ["none", "none"], data: [
      ...gunCizgileri.map((c) => ({ xAxis: c, lineStyle: { type: "solid", color: t.renk.gunSiniri, width: 1 }, label: { show: false } })),
      ...(acKw !== null && !gunluk ? [{ yAxis: acKw, lineStyle: { color: t.renk.sinir, type: [6, 4], width: t.kalinlik.sinir }, label: { show: false } }] : []),
    ] as never },
    ...(markArea.length ? { markArea: { silent: true, data: markArea as never } } : {}),
  });
  if (!gunluk && st.gunesSeridi && zamanMs.length > 1 && ozet.basMs !== null && ozet.bitMs !== null) {
    // Güneş günü şeridi (PVQuant imzası): eksenin altında ince şerit — gece koyu, gündüz açık; doğuş/batış saatleri şeridin üstünde küçük etiket.
    // Veri: yalnız API doğuş/batış çiftleri; yoksa şerit çizilmez (uydurma yok). Piksel konumu grafiğin taban çizgisinden türetilir.
    const geceler = geceAraliklari(g.gunes, ozet.basMs, ozet.bitMs);
    if (geceler.length) {
      const son = zamanMs.length - 1;
      const parcalar: { a: number; c: number; gece: boolean }[] = [];
      let imlec = 0;
      for (const ge of geceler.sort((x, y) => x.basMs - y.basMs)) {
        const a = Math.max(0, enYakinIdx(zamanMs, ge.basMs)), c = Math.min(son, enYakinIdx(zamanMs, ge.bitMs));
        if (a > imlec) parcalar.push({ a: imlec, c: a, gece: false });
        if (c > a) parcalar.push({ a, c, gece: true });
        imlec = Math.max(imlec, c);
      }
      if (imlec < son) parcalar.push({ a: imlec, c: son, gece: false });
      const etiketler: { i: number; metin: string }[] = [];
      for (const sg of g.gunes ?? []) for (const [ms, ad] of [[toMs(sg.dogus), "↑"], [toMs(sg.batis), "↓"]] as [number, string][])
        if (Number.isFinite(ms) && ms >= zamanMs[0] && ms <= zamanMs[son]) etiketler.push({ i: enYakinIdx(zamanMs, ms), metin: `${ad} ${saatYaz(ms, tz)}` });
      const dar = g.dar, seritY = dar ? 20 : 24, seritH = dar ? 5 : 6;
      series.push({
        name: "__gunesSeridi", type: "custom", silent: true, clip: false, z: t.z.simdiNoktasi + 1,
        renderItem: ((params: { dataIndex: number }, api: { value: (i: number) => number; coord: (v: number[]) => number[] }) => {
          const k = params.dataIndex; const pc = parcalar[k]; if (!pc) return null;
          const [x1, y0] = api.coord([pc.a, 0]); const [x2] = api.coord([pc.c, 0]);
          const cocuklar: unknown[] = [{ type: "rect", shape: { x: x1, y: y0 + seritY, width: Math.max(1, x2 - x1), height: seritH }, style: { fill: pc.gece ? t.renk.geceRaf : t.renk.gunCift } }];
          if (!pc.gece) cocuklar.push({ type: "rect", shape: { x: x1, y: y0 + seritY, width: Math.max(1, x2 - x1), height: seritH }, style: { fill: t.renk.gerceklesen, opacity: 0.35 } });   // gündüz: amber tint (güneş)
          // gündüz parçasının altında TEK ortalanmış etiket «07:52–17:36» (doğuş–batış); parça 96 px'ten darsa yazılmaz (çakışma yok)
          if (!dar && !pc.gece && x2 - x1 >= 96) {
            const dogus = etiketler.find((e) => e.i === pc.a && e.metin.startsWith("↑")), batis = etiketler.find((e) => e.i === pc.c && e.metin.startsWith("↓"));
            const metin = [dogus?.metin.slice(2), batis?.metin.slice(2)].filter(Boolean).join("–");
            if (metin) cocuklar.push({ type: "text", style: { text: metin, x: (x1 + x2) / 2, y: y0 + seritY + seritH + 3, textAlign: "center", textVerticalAlign: "top", fill: t.renk.soluk, font: `${t.punto.eksenDar}px ${t.font}` } });
          }
          return { type: "group", children: cocuklar };
        }) as never,
        data: parcalar.map((_pc, i) => [i]) as never,
      } as unknown as SeriesOption);
      ozet.geceSerit = parcalar.filter((pc) => pc.gece).length;
    }
  }
  const simdiCat = sinir >= 0 ? cats[sinir] : cats[0];
  if (simdiCat !== undefined) {
    series.push({ name: "__simdi", type: "line", data: [], silent: true, z: t.z.kurallar,
      markLine: { silent: true, symbol: ["none", "triangle"], symbolSize: 8, symbolRotate: 180,
        label: { show: true, formatter: "şimdi", position: "insideEndTop", rotate: 0, color: t.renk.simdi, fontFamily: t.font, fontSize: t.punto.eksenDar, distance: 6 },
        data: [{ xAxis: simdiCat, lineStyle: { type: [6, 3], color: t.renk.simdi, width: t.kalinlik.simdi } }] as never } });
    if (g.nowValue !== null && !gunluk)
      series.push({ name: "__simdiNoktasi", type: "scatter", data: [[simdiCat, g.nowValue]] as never, symbolSize: 8,
        itemStyle: { color: t.renk.simdi, borderColor: t.renk.yuzey, borderWidth: 1.5 }, silent: true, z: t.z.simdiNoktasi });
  }
  const cokNokta = cats.length > 2000;
  if (cokNokta) for (const s of series) if (s.type === "line" && Array.isArray(s.data) && s.data.length) (s as { sampling?: string }).sampling = "lttb";

  const eksenX = eksenYazisi(t, g.dar);
  const option: EChartsOption = {
    animation: false,
    backgroundColor: "transparent",
    aria: { enabled: true, label: { enabled: false }, decal: { show: !!g.desen } },
    legend: { show: false },   // lejant grafiğin DIŞINDA React bileşeni (grafik-tema.md §3)
    grid: { left: g.dar ? 52 : 76, right: g.dar ? 12 : 16, top: 34, bottom: (g.dataZoom && !g.dar ? 58 : g.dar ? 32 : 40) + (gunluk ? 0 : g.dar ? 14 : 18) + (st.gunesSeridi && !gunluk ? (g.dar ? 10 : 26) : 0) },
    graphic: acKw !== null && !gunluk ? [{
      type: "text", right: (g.dar ? 12 : 16) + 6, top: 34 + g.cizimYuksekligiPx * (1 - acKw / tavanKw) - (g.dar ? 20 : 24),
      style: { text: `AC sınırı ${gucYaz(acKw, birim)}`, fill: t.renk.sinir, font: `500 ${g.dar ? t.punto.eksenDar : 12}px ${t.font}`,
               backgroundColor: t.renk.yuzey, borderColor: t.renk.sinir, borderWidth: 1, borderRadius: 4, padding: [2, 6] }, silent: true, z: 50,
    }] : [],
    xAxis: [{
      type: "category", data: cats, boundaryGap: false,
      axisLabel: { ...eksenX, hideOverlap: true, interval: etiketFn as never, formatter: etiketBicim },
      axisLine: tabanCizgisi(t), axisTick: { show: true, interval: ((i: number, v: string) => gunluk ? true : tzSaat(zamanMs[i], tz) === 0 || etiketFn(i, v)) as never, length: 4, lineStyle: { color: t.renk.taban } },
      splitLine: { show: false },
    }, ...(gunluk ? [] : [{
      // 30.11: gün adı GÜNÜN ORTASINDA (öğlen örneği) ikinci eksen — saat etiketleri ilk eksende; iki eksen aynı kategorileri paylaşır
      type: "category" as const, data: cats, boundaryGap: false, position: "bottom" as const, offset: (g.dar ? 14 : 18) + (st.gunesSeridi ? (g.dar ? 10 : 26) : 0),
      axisLine: { show: false }, axisTick: { show: false }, splitLine: { show: false },
      axisLabel: { color: t.renk.metin, fontFamily: t.font, fontSize: g.dar ? t.punto.eksenDar : t.punto.gunEtiketi, fontWeight: 500 as const,
        interval: ((i: number) => tzSaat(zamanMs[i], tz) === 12) as never, formatter: (v: string) => gunHaftaYaz(toMs(v), tz), hideOverlap: true },
    }])],
    yAxis: {
      type: "value", min: 0, max: tavanKw, interval: aralikKw,
      axisLabel: { ...eksenX, ...(st.gunesSeridi ? { color: t.renk.metin } : {}), formatter: (v: number) => eksenDegeriYaz(v / birim.bol, birim, aralik) },
      splitLine: { lineStyle: { color: t.renk.izgara, width: 1, type: st.izgaraTur } },
      ...(g.dar ? {} : eksenAdi(t, `${gunluk ? "Enerji" : "Güç"} [${birim.ad}]`, "y")),
    },
    ...(g.dataZoom ? { dataZoom: [
      { type: "inside" as const, xAxisIndex: gunluk ? [0] : [0, 1], zoomOnMouseWheel: "ctrl" as const, moveOnMouseWheel: false, moveOnMouseMove: true, filterMode: "none" as const },
      ...(g.dar ? [] : [{ type: "slider" as const, xAxisIndex: gunluk ? [0] : [0, 1], height: 18, bottom: 6, brushSelect: false, borderColor: t.renk.kenar, backgroundColor: "transparent",
          fillerColor: t.renk.sinirTint, handleStyle: { color: t.renk.yuzey, borderColor: t.renk.kenarKontrol }, dataBackground: { lineStyle: { color: t.renk.soluk }, areaStyle: { color: t.renk.izgara } },
          selectedDataBackground: { lineStyle: { color: t.renk.p50Gelecek }, areaStyle: { color: t.renk.bantGelecek } }, textStyle: { color: t.renk.eksenMetin, fontFamily: t.font, fontSize: t.punto.eksenDar },
          labelFormatter: (_v: number, s: string) => (gunluk ? s : eksenEtiketi(toMs(s), tz)) }]),
    ] } : {}),
    tooltip: { trigger: "axis", axisPointer: { type: "cross", label: { show: false }, lineStyle: { color: t.renk.simdi }, crossStyle: { color: t.renk.simdi } },
      ...tooltipKutusu(t, g.dar), formatter: (params: unknown) => { const arr = params as { axisValue: string }[]; return arr?.length ? tooltipFmt(arr[0].axisValue) : ""; } },
    series,
  };
  return { option, ozet };
}

/** Erişilebilirlik cümlesi (role=img aria-label): dönem, tahmin toplamı, tepe, gerçekleşen — sayı uydurmaz, eksikleri söyler. */
export function ariaCumlesi(o: TahminOzeti, tz: string, kip: GrafikKipi): string {
  if (o.n === 0) return "Tahmin grafiği: gösterilecek veri yok.";
  const donem = o.basMs !== null && o.bitMs !== null ? `${tamZamanYaz(o.basMs, tz)} – ${tamZamanYaz(o.bitMs, tz)}` : "";
  const parcalar = [kip === "daily" ? `Günlük üretim tahmini ${donem}, ${o.gunlukSatir} gün` : `Saatlik üretim tahmini ${donem}`];
  parcalar.push(`beklenen toplam ${enerjiYazKisa(o.p50ToplamKwh)}`);
  if (o.enerjiKip) { if (o.tepeGunKwh !== null) parcalar.push(`en yüksek gün ${o.tepeGunEtiket} ${enerjiYazKisa(o.tepeGunKwh)}`); }
  else if (o.tepeKw !== null && o.tepeMs !== null) parcalar.push(`tepe ${gucYaz(o.tepeKw, o.birim)} (${tamZamanYaz(o.tepeMs, tz)}, saat ${tzSaat(o.tepeMs, tz)})`);
  if (o.enerjiKip && o.tamGunGercek > 0) parcalar.push(`gerçekleşen ${o.tamGunGercek} tam günde ${enerjiYazKisa(o.gercekToplamKwh)}`);
  else if (!o.enerjiKip && o.gercekSaat > 0) parcalar.push(`gerçekleşen ${o.gercekSaat} saatte ${enerjiYazKisa(o.gercekToplamKwh)}`);
  if (o.boslukSaat > 0) parcalar.push(`${o.boslukSaat} saat ölçüm yok`);
  if (o.disBant) parcalar.push("P10–P90 aralığı çizili");
  if (o.tutarsizSaat > 0) parcalar.push(`${o.tutarsizSaat} saatte aralık tutarsız`);
  if (o.kirpikSaat > 0) parcalar.push(`${o.kirpikSaat} saatte aralık AC sınırında kırpık`);
  return parcalar.join("; ") + ".";
}
function enerjiYazKisa(kwh: number): string {
  return kwh >= 10_000 ? `${(kwh / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} MWh` : `${Math.round(kwh).toLocaleString("tr-TR")} kWh`;
}
