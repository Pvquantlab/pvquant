/** Günlük zarf (D7/V1): saatlik görünümün çizdiği AYNI (kırpık ya da değil) seriden santral-tz günün tepe P50/P10/P90'ı.
 *  Kuyruktaki <6 örnekli gün düşer (sahte «sıfıra çöküş»); baştaki kısmî gün kalır. Sayı uydurulmaz. */
import type { TahminNoktasi } from "../tipler";
import { gunAnahtari, gunYaz, toMs } from "../olcek/zaman";

export type GunSatiri = { etiket: string; anahtar: string; ilkMs: number; sonMs: number; tepeP50: number; tepeP10: number | null; tepeP90: number | null; saat: number };

export function gunlukZarf(forecast: TahminNoktasi[], tz: string): GunSatiri[] {
  const rows: GunSatiri[] = [];
  for (const p of forecast) {
    const ms = toMs(p.ts);
    const anahtar = gunAnahtari(ms, tz);
    let son = rows[rows.length - 1];
    if (!son || son.anahtar !== anahtar) {
      son = { anahtar, etiket: gunYaz(ms, tz), ilkMs: ms, sonMs: ms, tepeP50: p.p50, tepeP10: p.p10 ?? null, tepeP90: p.p90 ?? null, saat: 1 };
      rows.push(son);
    } else {
      son.saat += 1; son.sonMs = ms; son.tepeP50 = Math.max(son.tepeP50, p.p50);
      son.tepeP10 = son.tepeP10 === null || p.p10 == null ? null : Math.max(son.tepeP10, p.p10);
      son.tepeP90 = son.tepeP90 === null || p.p90 == null ? null : Math.max(son.tepeP90, p.p90);
    }
  }
  while (rows.length > 1 && rows[rows.length - 1].saat < 6) rows.pop();
  return rows;
}

/** 30.11 görsel parti — 15g görünümü GÜNLÜK ENERJİ olarak: saatlik kW × 1 sa = kWh toplamı (sayfadaki «Günlük toplamlar» tablosu
 *  tahminPencere.gunlukToplamlar ile aynı kural: P10/P90 saatlik kantil toplamı, kantil eksikse null; saat < 24 → kısmî; kuyruktaki
 *  tamamen sıfır kısmî gün düşer). Gerçekleşen günlük toplamı YALNIZ günün tüm saatleri ölçülmüşse (aksi hâlde null — eksik gün toplam gibi okunmaz). */
export type GunEnerji = { etiket: string; anahtar: string; ilkMs: number; sonMs: number; p50Kwh: number; p10Kwh: number | null; p90Kwh: number | null; gercekKwh: number | null; saat: number; gercekSaat: number; kismi: boolean };

export function gunlukEnerji(forecast: TahminNoktasi[], gercek: { ts: string; kw: number }[], tz: string): GunEnerji[] {
  const gBy = new Map(gercek.map((g) => [g.ts, g.kw]));
  const rows: (GunEnerji & { qOk: boolean; hepsiSifir: boolean })[] = [];
  for (const p of forecast) {
    const ms = toMs(p.ts);
    const anahtar = gunAnahtari(ms, tz);
    let son = rows[rows.length - 1];
    if (!son || son.anahtar !== anahtar) {
      son = { anahtar, etiket: gunYaz(ms, tz), ilkMs: ms, sonMs: ms, p50Kwh: 0, p10Kwh: 0, p90Kwh: 0, gercekKwh: 0, saat: 0, gercekSaat: 0, kismi: false, qOk: true, hepsiSifir: true };
      rows.push(son);
    }
    son.sonMs = ms; son.saat += 1; son.p50Kwh += p.p50; if (p.p50 > 0) son.hepsiSifir = false;
    if (typeof p.p10 === "number" && typeof p.p90 === "number") { (son.p10Kwh as number) += p.p10; (son.p90Kwh as number) += p.p90; } else son.qOk = false;
    const g = gBy.get(p.ts);
    if (typeof g === "number" && Number.isFinite(g)) { son.gercekSaat += 1; (son.gercekKwh as number) += g; }
  }
  const out = rows.map(({ qOk, hepsiSifir, ...r }) => ({ ...r, kismi: r.saat < 24, p10Kwh: qOk ? r.p10Kwh : null, p90Kwh: qOk ? r.p90Kwh : null,
    gercekKwh: r.gercekSaat === 24 && r.saat === 24 ? r.gercekKwh : null, hepsiSifir }));
  const sonGun = out[out.length - 1];
  if (sonGun && sonGun.kismi && sonGun.hepsiSifir) out.pop();
  return out.map(({ hepsiSifir: _h, ...r }) => r);
}
