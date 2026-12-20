/** Paket 3 (F-24) — finansal etki görünümünde kısmi kapsam: kısmi kalemli toplamdan özet cümlesi kurulmaz; kalem satırı «kısmi» ve saat kapsamını,
 *  hesaplanamayan tutarı «Hesaplanmadı» diye gösterir; üst kart «kısmi kapsam» der. Eski kayıtlar (alan yok) aynen çizilir. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { ozetCumlesi } = await import("../../src/lib/finansMetin.ts");
const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (y: string) => readFileSync(kok + y, "utf8");
const b = (kod: string, tutar: number | null, taban: string | null = null, ek: Record<string, unknown> = {}) => ({ kod, ad: kod, tutar_tl: tutar, alacak_tl: null, borc_tl: null, nitelik: "hesaplanan" as const, nitelik_ad: "", kaynak: "", kapsam_saat: null, beklenen_saat: null, kapsam_orani: null, kural_surumu: null, dayanak: null, toplanir: true, notlar: [], taban, ...ek });
const top = (tutar: number | null, ek: Record<string, unknown> = {}) => ({ tutar_tl: tutar, alacak_tl: null, borc_tl: null, nitelik: "hesaplanan" as const, nitelik_ad: "", giren: [], eksik: [] as string[], isaret: "", ...ek });

test("F-24: kısmi kapsamlı kalem varken özet cümlesi kurulmaz; alan yokken (eski kayıt) ve boş listeyle kurulur", () => {
  const kalemler = [b("satis_geliri", 30_000, "pozisyon_ptf"), b("dengesizlik", -5_830, "edt_brut", { kismi: true, kapsam_saat: 5, gereken_saat: 6 }), b("kupst", -198)];
  assert.equal(ozetCumlesi({ bilesenler: kalemler, toplam: top(23_972, { kismi: ["dengesizlik"] }) }, "nakit"), null);
  assert.ok(ozetCumlesi({ bilesenler: kalemler, toplam: top(23_972, { kismi: [] }) }, "nakit"));
  assert.ok(ozetCumlesi({ bilesenler: kalemler, toplam: top(23_972) }, "nakit"), "eski kayıtta kismi alanı yok: davranış değişmez");
});

test("F-24: kalem satırı ve üst kart kaynak sabitleri", () => {
  const d = oku("features/sayfalar/finans/DonemSonucu.tsx");
  assert.match(d, /\{b\.tutar_tl == null \? "Hesaplanmadı" : tlIsaretli\(b\.tutar_tl\)\}/, "hesaplanamayan tutar 0 değil «Hesaplanmadı»");
  assert.match(d, /<Nitelik n=\{b\.nitelik\} kucuk \/>\{b\.kismi \? <div className="hucre-alt soluk">kısmi\{b\.gereken_saat \? `, \$\{sayiTr\(b\.kapsam_saat \?\? 0\)\} \/ \$\{sayiTr\(b\.gereken_saat\)\} saat` : ""\}<\/div> : null\}/);
  assert.match(d, /const kismiKalem = top\.kismi \?\? \[\];/);
  assert.match(d, /const kismi = top\.eksik\.length > 0 \|\| kismiKalem\.length > 0 \|\|/);
  assert.match(d, /kismiKalem\.length \? `: \$\{kismiKalem\.map\(\(k\) => KALEM_AD\[k\] \?\? k\)\.join\(", "\)\} bütün saatlerde hesaplanamadı` : ""/);
  const t = oku("api/types.ts");
  assert.match(t, /gereken_saat\?: number \| null; kismi\?: boolean; eksik_saat\?: Record<string, number> \| null \}/);
  assert.match(t, /kismi\?: string\[\]; isaret: string \}/);
});
