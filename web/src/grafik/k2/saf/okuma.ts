/** K2 Teal — okuma rayı / yüzer okuma içerikleri (direktif §2.2–2.3, §5.1–5.2, §7). Saf: parçalar döner, DOM yok.
 *  Kantiller dikey sırayla (P90 → P10); eşit kantiller birleştirilir («P50 = P25 121,3»); okuma başlığı HER ZAMAN aralıktır. */
import { EKSI, NBSP, aralik, bitSaat, enerji, fark, guc, gucSayi, gunKisa, saat, tarihKisa, yerel, type Birim } from "./bicim";
import { BIRLESIK_ETIKET, BIRLESIK_ETIKET_CUMLE, birlesikNotu, birlesikOzeti, type BugunAyrimi } from "./bugunAyrimi";
import type { Gun } from "./gunModeli";
import type { GunlukGun } from "./gunluk";
import { geceMi, type Satir, type Veri } from "./veriHazirla";

export type Font = "govde" | "etiket" | "ipucu" | "eksen";
/** Ray parçası: metin + sınıf + font (ölçüm için) + kalın. `ay` = «·» ayırıcı. */
export type Parca = { t: string; cls?: string; f: Font; b?: boolean; ay?: boolean; hap?: boolean };
export type Icerik = { baslik: string; degerler: { ad: string; v: string; cls?: string; k?: boolean }[]; not: { t: string; u?: boolean }[] };

export type Baglam = {
  v: Veri; b: Birim; tz: string; yayinMs: number | null; simdiSatir: Satir | null; nowValue: number | null;
  bugunGun: Gun | null; B: BugunAyrimi | null; modEtiketi: string | null; tazelik: { t: string; bayat: boolean } | null;
  pencere: { bas: number; bit: number };
};

export function kantilGrup(s: Satir): { ad: string; v: number; p50: boolean }[] {
  const sira: [string, number | null][] = [["P90", s.p90], ["P75", s.p75], ["P50", s.p50], ["P25", s.p25], ["P10", s.p10]];
  const out: { ad: string[]; v: number }[] = [];
  for (const [ad, v] of sira) {
    if (v == null) continue;
    const son = out[out.length - 1];
    if (son && Math.abs(son.v - v) < 0.05) son.ad.push(ad); else out.push({ ad: [ad], v });
  }
  return out.map((g) => { const ad = g.ad.includes("P50") ? ["P50", ...g.ad.filter((a) => a !== "P50")] : g.ad; return { ad: ad.join(" = "), v: g.v, p50: g.ad.includes("P50") }; });
}

const ay: Parca = { t: "·", f: "govde", ay: true };
/** yayın zamanı; koşu bugünden başka bir güne aitse tarihli («yayın 30 Kas 03:12») */
export const yayinYaz = (c: Baglam): string => (c.yayinMs == null ? "" : (yerel(c.yayinMs, c.tz).gun === yerel(c.v.simdi, c.tz).gun ? "" : tarihKisa(c.yayinMs, c.tz) + " ") + saat(c.yayinMs, c.tz));
const yayinMetni = (c: Baglam): string => (c.yayinMs == null ? "güncel koşu" : `güncel koşu, yayın ${yayinYaz(c)}`);

/** Şimdi satırı varyantları (uzun → kısa). «Beklenen» sözcüğü kullanılmaz. */
export function simdiVaryantlari(c: Baglam): Parca[][] {
  const s = c.simdiSatir;
  if (!s) return [[{ t: "Şimdi", f: "etiket", hap: true }, { t: "bu saat için tahmin yok", f: "govde" }]];
  const p50 = c.nowValue ?? s.p50;
  const sonr = c.v.satir.filter((x) => x.t > s.t).slice(0, 4);
  const hap: Parca = { t: `Şimdi ${aralik(s.t, c.tz)}`, f: "etiket", hap: true };
  const p: Parca[] = [{ t: "P50", cls: "p50", f: "govde" }, { t: guc(p50, c.b), cls: "p50", f: "ipucu", b: true }, ay];
  const bant: Parca[] = s.p10 != null && s.p90 != null ? [{ t: "P10–P90", f: "govde" }, { t: `${gucSayi(s.p10, c.b)}–${guc(s.p90, c.b)}`, f: "govde", b: true }, ay]
    : s.p25 != null && s.p75 != null ? [{ t: "P25–P75", f: "govde" }, { t: `${gucSayi(s.p25, c.b)}–${guc(s.p75, c.b)}`, f: "govde", b: true }, ay] : [{ t: "bu koşuda aralık yok", f: "govde" }, ay];
  const sonraki = sonr.length ? [{ t: `sonraki ${sonr.length} sa P50:`, f: "govde" as const }, { t: sonr.map((x) => gucSayi(x.p50, c.b, 0)).join(" · ") + NBSP + c.b.guc, f: "govde" as const, b: true }] : [];
  const sonrakiKisa = sonr.length ? [{ t: "sonraki:", f: "govde" as const }, { t: sonr.map((x) => gucSayi(x.p50, c.b, 0)).join(" · "), f: "govde" as const, b: true }] : [];
  const taze: Parca[] = c.tazelik ? [ay, { t: c.tazelik.t, f: "eksen", cls: c.tazelik.bayat ? "bayat" : undefined }] : [];   // dar ekranda Bugün satırı gizli → tazelik (E12) kısa varyantlarda burada
  return [[hap, ...p, ...bant, ...sonraki, ay, { t: yayinMetni(c), f: "govde" }], [hap, ...p, ...bant, ...sonraki], [hap, ...p, ...bant, ...sonrakiKisa, ...taze], [hap, ...p, ...sonrakiKisa, ...taze]];
}
/** Bugün satırı varyantları: ölçülen ve kalan AYRI; birleşik değer yalnız etiketli («gerçekleşen değil»); sonda ölçüm tazeliği (E12). */
export function bugunVaryantlari(c: Baglam): Parca[][] {
  const B = c.B, d = c.bugunGun;
  const taze: Parca[] = c.tazelik ? [ay, { t: c.tazelik.t, f: "eksen", cls: c.tazelik.bayat ? "bayat" : undefined }] : [];
  if (!B || !d) return [[{ t: "Bugün:", f: "eksen" }, { t: "bugün için saatlik veri yok", f: "eksen" }, ...taze]];
  const ek = B.eksik ? "≥" : "";
  const olcYok = B.olcSaat === 0;   // v2.672: ölçüm hiç yoksa 0 kWh yazılmaz. YH-003: seri kaynağıyla adlandırılmaz (ölçüm yokken kaynak da yoktur)
  const olcUzun: Parca[] = [{ t: "Ölçülen", cls: "olc", f: "eksen" }, { t: olcYok ? "ölçüm yok" : ek + enerji(B.olculenKwh, c.b), cls: "olc", f: "etiket", b: true },
    { t: olcYok ? "bugün veri gelmedi" : `${saat(B.olcBas, c.tz)}–${saat(B.olcBit, c.tz)} (${B.olcSaat} sa${B.eksik ? `, ${B.eksik} sa ölçüm yok` : ""})`, cls: "olc", f: "eksen" }];
  const olcOrta: Parca[] = olcUzun.slice(0, 2).concat(olcYok ? [] : [{ t: `${saat(B.olcBas, c.tz)}–${saat(B.olcBit, c.tz)}`, cls: "olc", f: "eksen" }]);
  const olcKisa: Parca[] = olcUzun.slice(0, 2);
  const kal: Parca[] = [{ t: "Kalan tahmin Σ P50", cls: "p50", f: "eksen" }, { t: enerji(B.kalanKwh, c.b), cls: "p50", f: "etiket", b: true }, { t: `${saat(B.kalanBas, c.tz)}–${bitSaat(B.kalanBit, d.takvimBit, c.tz)}`, cls: "p50", f: "eksen" }];
  const kalKisa: Parca[] = [{ t: "Kalan Σ P50", cls: "p50", f: "eksen" }, kal[1]];
  const bo = birlesikOzeti(B, c.b);   // K1 (§70 F1): ölçüm yokken «hesaplanamadı» + gün tahmini; kısmi ölçümde «≥»; tam/gün başı eskisi gibi
  const birUzun: Parca = { t: `${BIRLESIK_ETIKET_CUMLE} ${bo.deger} — ${birlesikNotu(bo)}`, f: "eksen" };
  const birOrta: Parca = { t: `${BIRLESIK_ETIKET_CUMLE} ${bo.deger} — ${birlesikNotu(bo)}`, f: "eksen" };
  const birKisa: Parca = { t: `tahmini toplam ${bo.deger}, ${bo.notKisa}`, f: "eksen" };
  const bas: Parca = { t: "Bugün:", f: "eksen" };
  return [[bas, ...olcUzun, ay, ...kal, ay, birUzun, ...taze], [bas, ...olcOrta, ay, ...kal, ay, birOrta, ...taze], [bas, ...olcKisa, ay, ...kalKisa, ay, birKisa, ...taze], [bas, ...olcKisa, ay, ...kalKisa, ...taze]];
}

export function saatIcerik(c: Baglam, s: Satir): Icerik {
  const f = s.olculen != null && s.p50 != null ? s.olculen - s.p50 : null;
  const kg = kantilGrup(s);
  const degerler: Icerik["degerler"] = kg.map((g) => ({ ad: g.ad, v: guc(g.v, c.b), cls: g.p50 ? "p50" : "", k: true }));
  if (!kg.length && s.p50 == null) degerler.push({ ad: "P50", v: "yok", cls: "p50", k: true });
  if (s.gecmis || s.olculen != null) degerler.push({ ad: "Ölçülen", v: s.olculen != null ? guc(s.olculen, c.b) : s.olcumBoslugu ? "yok (ölçüm boşluğu)" : "yok", cls: "olc" });
  if (f != null) degerler.push({ ad: "Fark (ölçülen − P50)", v: fark(f, c.b) });
  const not: Icerik["not"] = [{ t: s.gecmis ? "Geçmiş saat: o saat için yayımlanmış tahmin" : yayinMetni(c).replace(/^g/, "G") }];
  if (s.saat < c.pencere.bas || s.saat >= c.pencere.bit) not.push({ t: "Gece saati: panelde gösterilmiyor, tahmin ve ölçüm 0" });
  else if (geceMi(c.v, s)) not.push({ t: "Güneş ufkun altında" });
  if (s.p90AcAsimi && c.v.acKw != null) not.push({ t: `P90 ${guc(s.p90, c.b)} > AC ${guc(c.v.acKw, c.b, 0)}, kırpılmadı`, u: true });
  if (s.bant === "bozuk") not.push({ t: "Kantil sırası bozuk: bant çizilmedi", u: true });
  else if (s.bant === "ic-yok") not.push({ t: "P25–P75 yok" });
  else if (s.bant === "dis-yok") not.push({ t: "P10–P90 yok" });
  else if (s.bant === "yok") not.push({ t: "Bu koşuda aralık yok" });
  if (kg.length === 1 && kg[0].ad.includes("=")) not.push({ t: "Tüm kantiller eşit: aralık sıfır genişlikte" });
  else if (kg.some((g) => g.ad.includes("="))) not.push({ t: "Eşit kantiller birleşik yazılır (bant o tarafta sıfır genişlikte)" });
  return { baslik: `${gunKisa(s.t, c.tz)} · ${aralik(s.t, c.tz)}`, degerler, not };
}

export function gunIcerik(c: Baglam, g: GunlukGun): Icerik {
  const degerler: Icerik["degerler"] = [];
  if (g.bantVar) degerler.push({ ad: "Σ saatlik P90", v: enerji(g.p90, c.b, 0), k: true });
  if (g.icBantVar) degerler.push({ ad: "Σ saatlik P75", v: enerji(g.p75, c.b, 0), k: true });
  degerler.push({ ad: "Σ saatlik P50", v: enerji(g.p50, c.b, 0), cls: "p50", k: true });
  if (g.icBantVar) degerler.push({ ad: "Σ saatlik P25", v: enerji(g.p25, c.b, 0), k: true });
  if (g.bantVar) degerler.push({ ad: "Σ saatlik P10", v: enerji(g.p10, c.b, 0), k: true });
  if (g.gecmis) {
    degerler.push({ ad: "Ölçülen", v: (g.eksikOlcum ? "≥" : "") + enerji(g.olculen, c.b, 0), cls: "olc" });
    if (g.olculen != null && g.p50Eslesen != null) {   // denetim 01.12: fark yalnız ölçümü olan saatlerde (≥ ölçülen ile tam gün Σ P50 kıyaslanmaz)
      const f = g.olculen - g.p50Eslesen, m = enerji(Math.abs(f), c.b, 0), sifir = Number(m.replace(/[^\d,]/g, "").replace(",", ".")) === 0;
      degerler.push({ ad: g.eksikOlcum ? `Fark (eşleşen ${g.olcumSaat} sa)` : "Fark", v: (sifir ? "±" : f > 0 ? "+" : EKSI) + m });
    }
  }
  const not: Icerik["not"] = [{ t: g.gecmis ? "Geçmiş gün: o saatler için yayımlanmış tahminler" : yayinMetni(c).replace(/^g/, "G") + " (tüm gün)" }];
  if (g.bugun && c.B) {   // K1 (§70 F1): ölçüm yokken «Ölçüm yok + kalan = 0,0» toplamı yazılmaz
    const bo = birlesikOzeti(c.B, c.b);
    not.push({ t: bo.guvenilir
      ? `${c.B.olcSaat === 0 ? "Henüz ölçüm yok" : `Ölçülen ${c.B.eksik ? "≥" : ""}${enerji(c.B.olculenKwh, c.b)} (${saat(c.B.olcBas, c.tz)}–${saat(c.B.olcBit, c.tz)}${c.B.eksik ? `, ${c.B.eksik} sa ölçüm yok` : ""})`} + kalan Σ P50 ${enerji(c.B.kalanKwh, c.b)} = tahmini ${bo.deger}, gerçekleşen değil`
      : `${BIRLESIK_ETIKET} ${bo.deger}: ${bo.not}` });
  }
  if (g.bantVar) not.push({ t: "Σ saatlik bant (üst sınır yaklaşımı), günlük P10–P90 değildir" });
  else if (g.p50 != null) not.push({ t: "Bu gün için P10–P90 saklanmamış, yalnız P50" });
  if (g.kismi) not.push({ t: `kısmi gün (${g.saatSayisi} sa pencerede)`, u: true });
  if (g.p50 == null) not.push({ t: "Bu gün için P50 eksik saat var — toplam yazılmadı", u: true });
  return { baslik: `${gunKisa(g.ms, c.tz)} · günlük enerji`, degerler, not };
}
