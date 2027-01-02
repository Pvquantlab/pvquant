import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { ornekDonem, ornekFinansalEtki, ornekSaatKumesi } = await import("../../src/api/ornek.ts");
const { saatKumesiOzeti } = await import("../../src/lib/finansMetin.ts");

// T4.2 (19.12.2026) — dış inceleme T4 s.1–2: örnek finans verisi tek saat kümesinden türesin; Ekim 2026 kontrol örneği birebir.
const kok = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const oku = (p: string) => fs.readFileSync(path.join(kok, p), "utf8");
const rhu = (x: number) => Math.floor(x + 0.5);   // elle hesap (uygulama yardımcısından bağımsız)
const KODLAR = ["2026-06", "2026-10", "2024-02", "2026-06-12", "2026-W20", "2026-Q2", "2025", "2026-12"];

test("T4.2 A: sekiz dönemde saat kümesi tutarlı — program = ortak + yalnız program, ölçüm = ortak + yalnız ölçüm, kaynak/kapsama/MWh/TL aynı kümeden", () => {
  for (const kod of KODLAR) {
    const o = ornekFinansalEtki(kod) as any; const u = o.uretim; const sk = u.sapma.saat_kumesi; const S = o.donem.saat;
    const eksik = Math.min(S, Math.max(1, rhu(S / 31))), olc = S - eksik;                      // elle
    assert.equal(u.planlanan.saat, sk.ortak + sk.program_olcumsuz, `${kod}: program = ortak + yalnız program`);
    assert.equal(u.gerceklesen.saat, sk.ortak + sk.olculen_programsiz, `${kod}: ölçüm = ortak + yalnız ölçüm`);
    assert.deepEqual([u.sapma.ortak_saat, sk.ortak, sk.izgara, sk.planlanan, sk.olculen, u.gerceklesen.saat, u.gerceklesen.kaynak_saat.scada], [olc, olc, S, S, olc, olc, olc], `${kod}: üst/alt ortak, ızgara, scada`);
    const k = u.gerceklesen.kapsama; assert.deepEqual([k.beklenen_saat, k.olculdu_saat, k.kapsama_pct], [S, olc, Math.round(1000 * olc / S) / 10], `${kod}: kapsama`);
    assert.equal(Object.values(k.dislanan as Record<string, number>).reduce((a, b) => a + b, 0), eksik, `${kod}: dışlanan toplamı = ölçümsüz saat`);
    const plan = Math.round(1240.5 / 744 * S * 10) / 10, olcm = Math.round(1198.2 / 720 * olc * 10) / 10;
    assert.deepEqual([u.planlanan.mwh, u.gerceklesen.mwh, u.sapma.mwh, u.sapma.ortak_program_mwh, u.sapma.ortak_olculen_mwh, u.sapma.olcumsuz_program_mwh], [plan, olcm, Math.round((olcm - plan) * 10) / 10, plan, olcm, 0], `${kod}: MWh`);
    assert.equal(o.toplam.tutar_tl, o.gelir.toplam.tutar_tl + o.uzlastirma.toplam.tutar_tl, `${kod}: toplam = gelir + uzlaştırma`);
    assert.equal(o.gelir.toplam.tutar_tl, rhu(olcm * 2000 / 100) * 100, `${kod}: gelir = ölçülen MWh × 2.000`);
    assert.equal(o.dusukluk.tahmin_hatasi.net_mwh, u.sapma.mwh, `${kod}: tahmin hatası neti = sapma`);
    assert.equal(o.dusukluk.kayip.toplam_kayip_kwh, o.dusukluk.siniflar.filter((x: any) => x.kod !== "aciklanmayan" && x.kayip_kwh != null).reduce((a: number, x: any) => a + x.kayip_kwh, 0), `${kod}: nedeni bilinen kayıp toplamı`);
    for (const h of [u.planlanan.saat, u.gerceklesen.saat, u.sapma.ortak_saat, ...Object.values(sk) as number[]]) assert.ok(h >= 0 && h <= S, `${kod}: saat 0..takvim`);
    const oz = saatKumesiOzeti(u); assert.equal(oz.kaynak, "sunucu"); assert.doesNotMatch(oz.aciklama, /ölçüm saatinde program yok/, `${kod}: programsız ölçüm cümlesi yok`);
    assert.ok(new Date(o.hesap_zamani) <= new Date(), `${kod}: hesap zamanı gelecekte değil`);
  }
});

test("T4.2 A: Ekim 2026 kontrol örneği birebir (saat, MWh, TL)", () => {
  const o = ornekFinansalEtki("2026-10") as any; const u = o.uretim;
  assert.deepEqual([o.donem.saat, u.planlanan.saat, u.gerceklesen.saat, u.sapma.ortak_saat, u.gerceklesen.kaynak_saat.scada], [744, 744, 720, 720, 720]);
  assert.deepEqual(u.sapma.saat_kumesi, { ortak: 720, planlanan: 744, olculen: 720, program_olcumsuz: 24, olculen_programsiz: 0, izgara: 744 });
  assert.deepEqual([u.planlanan.mwh, u.gerceklesen.mwh, u.sapma.mwh, u.sapma.pct, u.sapma.tahmine_gore_mwh], [1240.5, 1198.2, -42.3, -3.41, -52.8]);
  assert.deepEqual([o.gelir.toplam.tutar_tl, o.uzlastirma.toplam.tutar_tl, o.toplam.tutar_tl, o.mercekler.performans.toplam.tutar_tl], [2396400, -70200, 2326200, 2458400]);
  assert.deepEqual([o.dusukluk.tahmin_hatasi.eksik_mwh, o.dusukluk.tahmin_hatasi.fazla_mwh, o.dusukluk.kayip.toplam_kayip_kwh, o.dusukluk.kayip.toplam_kayip_tl], [61.4, 19.1, 37100, 74200]);
  assert.deepEqual(u.gerceklesen.kapsama.dislanan, { eksik: 19, "bayrak:frozen_value": 5 });
});

test("T4.2 A: dönem tablosu — takvim/ölçüm/ortak (Haziran 720/697/697, Ekim 744/720/720, Şubat 2024 696/674/674, gün 24/23/23, hafta 168/163/163, çeyrek 2184/2114/2114, yıl 8760/8477/8477)", () => {
  const sabit = new Date(2026, 11, 19, 12);
  const bek: Record<string, [number, number, number]> = { "2026-06": [720, 697, 697], "2026-10": [744, 720, 720], "2024-02": [696, 674, 674], "2026-06-12": [24, 23, 23], "2026-W20": [168, 163, 163], "2026-Q2": [2184, 2114, 2114], "2025": [8760, 8477, 8477] };
  for (const [kod, [S, olc, ortak]] of Object.entries(bek)) { const D = ornekDonem(kod, sabit); const K = ornekSaatKumesi(D.saat); assert.deepEqual([D.saat, K.olculen, K.ortak], [S, olc, ortak], kod); }
  // T4.3 (F-02): 19 Ara 12:00 → son gece hesabı 19 Ara 03:55 → kayıt penceresi 1–18 Ara = 432 saat (eskiden bugünün 24 saati de sayılıyordu: 456)
  const suren = ornekDonem("2026-12", sabit); assert.deepEqual([suren.kirpildi, suren.suren, suren.saat, suren.takvim_saat], [true, true, 432, 744]);
  assert.equal(ornekSaatKumesi(432).olculen, 418);
});

test("T4.2: neden dağılımı etiketi kapsamını yazar; _saatOlcekle kalktı", () => {
  const d = oku("src/features/sayfalar/finans/DonemSonucu.tsx");
  assert.match(d, /Nedeni bilinen kayıp toplamı \$\{mwh1\(nedenToplamKwh \/ 1000\)\} MWh \(kısıntı\/bakım ve fiziksel sınıflar; beklenen üretime göre\)/);
  assert.match(d, /açıklanmayan sapma \$\{mwh1\(ac \/ 1000\)\} MWh bu toplama girmez/);
  assert.doesNotMatch(oku("src/api/ornek.ts"), /function _saatOlcekle/);
});

test("T4.2 B: yanlış dönemle gelen 200 yanıtı yeniden kullanılmaz — tek kayıt unutulur, bellekteki yanlış dönem de gösterilmez", () => {
  const c = oku("src/api/client.ts"); assert.match(c, /export function bellekUnut\(yol: string\): void \{ bellekte\.delete\(yol\); olumsuz\.delete\(yol\); \}/);
  assert.match(c, /finansalEtkiUnut: \(p: string, donem: string \| null, pozisyon: "program" \| "uretim" \| "sabit", uretim\?: string \| null\): void => \{ const d = donem \?\? null; bellekUnut\(finansalEtkiYolu\(p, d, uretim\)\); if \(pozisyon !== "program"\) bellekUnut\(finansalEtkiSenaryoYolu\(p, d, pozisyon, null, uretim\)\); \}/);
  assert.doesNotMatch(c.split("finansalEtkiUnut:")[1].split("\n")[0], /taze|true\)/, "unutma yolu taze=1 kullanmaz (sunucuda yeniden hesap tetiklenmez)");
  const s = oku("src/features/sayfalar/FinansalEtki.tsx"); assert.match(s, /api\.finansalEtki\(plantId, kod, uretim\)/, "sayfa taze=1 istemez (sunucuda yeniden hesap yok)");
  assert.match(s, /const donemUyumlu = \(v: FinansalEtkiT \| undefined, kod: string\): FinansalEtkiT \| undefined => v && v\.donem && v\.donem\.kod === kod \? v : undefined;/);
  assert.equal((s.match(/donemUyumlu\(bellektekiSonuc\(plantId, kod, uretim, pozisyon\), kod\)/g) ?? []).length, 2, "başlangıç + efekt bellek okumaları denetlenir");
  assert.doesNotMatch(s, /bellekBosalt|bellekEskit/, "genel önbellek kapatılmaz/boşaltılmaz");
});

test("T4.2 B: çizim anında dönem koruması — eski dönemin sonucu yeni başlıkla bir kare bile görünmez", () => {
  const s = oku("src/features/sayfalar/FinansalEtki.tsx");
  assert.match(s, /const \[oHam, setO\] = useState<FinansalEtkiT \| null \| undefined>\(\(\) => donemUyumlu\(bellektekiSonuc\(plantId, kod, uretim, pozisyon\), kod\)\);\n  \/\/ T4\.3 \(F-04\)[^\n]*\n  const anahtar = bagAnahtar\(plantId, kod, uretim, pozisyon\); const anahtarRef = useRef\(anahtar\);\n  const o = anahtarRef\.current !== anahtar \? undefined : oHam === null \? null : donemUyumlu\(oHam, kod\);/);   // T4.3: bağlam anahtarı (santral dahil); T4.4 (F-20): beklenti güncellendi — eski satır `oHam === null ? null : …` idi ve hata/boş durumu bağlama bağlamıyordu (A'nın hatası B başlığı altında bir kare çiziliyordu)
});

test("T4.2 C: Mutabakat saatlik dosya seçimi santral/dönem değişince düşer (yanlış hedefe yükleme olmaz)", () => {
  const s = oku("src/features/sayfalar/Mutabakat.tsx");
  assert.match(s, /useEffect\(\(\) => \{ setDosya\(null\); setMesaj\(null\); setAnahtar\(\(x\) => x \+ 1\); \}, \[plantId, donem\]\);/);
  assert.match(s, /useEffect\(\(\) => \{ setDosya\(null\); setMesaj\(null\); setDosyaAnahtar\(\(k\) => k \+ 1\); \}, \[plantId\]\);/, "aylık kart: santral değişince dosya düşer (T4)");
});
