/** Faz 2 UX (02.12.2026) — Finansal etki tasarım bekçisi (04 §7): saf yardımcılar (tlTam, ozetCumlesi, durumHapi, kesimDurumu, basabasGirdi, dayanakMetni, eksenTavani),
 *  kaynak taraması (iç kod/alan adı, «NOT VERIFIED», «·», bin TL kısaltması kahraman tutarda yok), grafik dosyalarında hex/rgb yok, ARIA (role=tab aria-selected gezici tabIndex, sekmede aria-pressed yok), FEM jetonları iki yüzde. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { tlTam, tlIsaretli, ozetCumlesi, durumHapi, dayanakMetni, eksenTavani, sicilDegerYaz, SEKMELER, ONERI_BASLIK, UYARI_METNI, KAYNAK_KISA, oneriBaslik } = await import("../../src/lib/finansMetin.ts");
const { kesimDurumu } = await import("../../src/lib/finansRisk.ts");
const { basabasGirdi, MODEL_SEKMESI, REJIM_AD } = await import("../../src/lib/finansMercek.ts");
const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (y: string) => readFileSync(kok + y, "utf8");
const FINANS = "features/sayfalar/finans/";
const dosyalar = [...readdirSync(kok + FINANS).filter((a) => a.endsWith(".tsx")).map((a) => FINANS + a), ...readdirSync(kok + FINANS + "grafik").map((a) => FINANS + "grafik/" + a), "features/sayfalar/FinansalEtki.tsx"];
const yorumsuz = (k: string) => k.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");

test("tlTam: tam TL, tr-TR binlik, eksi işareti, null → «—»; kısaltma yok", () => {
  assert.equal(tlTam(2326200), "2.326.200"); assert.equal(tlTam(-1234.6), "−1.235"); assert.equal(tlTam(0), "0"); assert.equal(tlTam(null), "—"); assert.equal(tlTam(Number.NaN), "—");
  assert.equal(tlIsaretli(1500), "+1.500"); assert.equal(tlIsaretli(-1500), "−1.500"); assert.equal(tlIsaretli(0), "0");
});
test("ozetCumlesi: yalnız eksik yokken ve gelir satırı varken; fark = toplam − gelir; başka türev sayı yok", () => {
  const b = (kod: string, tutar: number | null, taban: string | null = null, toplanir = true) => ({ kod, ad: kod, tutar_tl: tutar, alacak_tl: null, borc_tl: null, nitelik: "hesaplanan" as const, nitelik_ad: "", kaynak: "", kapsam_saat: null, beklenen_saat: null, kapsam_orani: null, kural_surumu: null, dayanak: null, toplanir, notlar: [], taban });
  const top = (tutar: number | null, eksik: string[] = []) => ({ tutar_tl: tutar, alacak_tl: null, borc_tl: null, nitelik: "hesaplanan" as const, nitelik_ad: "", giren: [], eksik, isaret: "" });
  const r = ozetCumlesi({ bilesenler: [b("satis_geliri", 2_500_000, "pozisyon_tarife"), b("dengesizlik", -150_000, "edt_brut"), b("kupst", -23_800)], toplam: top(2_326_200) }, "nakit");
  assert.ok(r); assert.equal(r.fark, -173_800); assert.match(r.metin, /2\.500\.000 TL/); assert.match(r.metin, /173\.800 TL azalttı/);
  assert.equal(ozetCumlesi({ bilesenler: [b("satis_geliri", 2_500_000, "pozisyon_tarife"), b("dengesizlik", null)], toplam: top(2_500_000, ["dengesizlik"]) }, "nakit"), null, "eksik varken özet yok");
  assert.equal(ozetCumlesi({ bilesenler: [b("x", -5)], toplam: top(-5) }, "nakit"), null, "gelir satırı yoksa özet yok");
  assert.match(ozetCumlesi({ bilesenler: [b("satis_geliri_uevm", 100, "uevm_ptf"), b("dengesizlik_kaybi", 0, "kayip")], toplam: top(100) }, "performans")!.metin, /piyasa değeri 100 TL; .*değiştirmedi/);
});
test("durumHapi: dört bağımsız durum; belge var + fark → «Bildirim yüklü, fark var»; portföy her zaman ön hesap; ön yüzde yeniden sınıflama yok", () => {
  const b = (kod: string) => ({ kod, ad: kod, tutar_tl: 1, alacak_tl: null, borc_tl: null, nitelik: "resmi" as const, nitelik_ad: "", kaynak: "", kapsam_saat: null, beklenen_saat: null, kapsam_orani: null, kural_surumu: null, dayanak: null, toplanir: false, notlar: [] });
  const uz = (bil: string[], durum: Record<string, string> | null) => ({ resmi: { bilesenler: bil.map(b), fark: {}, durum, not: null } });
  assert.equal(durumHapi(uz([], null), "santral").tur, "on_hesap"); assert.equal(durumHapi(uz(["dengesizlik_resmi"], { dengesizlik: "uyumlu" }), "portfoy").tur, "on_hesap");
  assert.equal(durumHapi(uz(["dengesizlik_resmi"], { dengesizlik: "fark", kupst: "uyumlu" }), "santral").metin, "Bildirim yüklü, fark var");
  assert.equal(durumHapi(uz(["dengesizlik_resmi"], { dengesizlik: "uyumlu" }), "santral").tur, "resmi_uyumlu");
  assert.equal(durumHapi(uz(["dengesizlik_resmi"], null), "santral").tur, "resmi_karsilastirildi", "durum alanı yoksa başarı iddiası yok");
  assert.equal(durumHapi(undefined, "santral").tur, "on_hesap");
});
test("kesimDurumu: açık/kapalı, süre, başlık; metin iddiası yok", () => {
  const k = { teslim_gunu: "2026-12-03", zaman: "2026-12-02T15:30:00+03:00", gecti: false, sonraki_zaman: "2026-12-03T15:30:00+03:00", dayanak: "x" };
  const a = kesimDurumu(k, Date.parse("2026-12-02T13:00:00+03:00")); assert.equal(a.acik, true); assert.equal(a.sure, "2 sa 30 dk"); assert.match(a.baslik, /bildirim süresi$/);
  const g = kesimDurumu({ ...k, gecti: true }, Date.parse("2026-12-02T16:00:00+03:00")); assert.equal(g.acik, false); assert.match(g.baslik, /geçti/);
});
test("basabasGirdi: Türkçe sayı ayrıştırma, pozitif sonlu, boş/geçersiz girdi alan özel hata; formül basabasHesap değişmedi", () => {
  assert.deepEqual(basabasGirdi("15.000"), { deger: 15000, hata: null }); assert.deepEqual(basabasGirdi("15000"), { deger: 15000, hata: null }); assert.deepEqual(basabasGirdi("15.000,50"), { deger: 15000.5, hata: null }); assert.deepEqual(basabasGirdi("1500,5"), { deger: 1500.5, hata: null });
  assert.deepEqual(basabasGirdi(""), { deger: null, hata: null }); assert.deepEqual(basabasGirdi("   "), { deger: null, hata: null });
  assert.equal(basabasGirdi("0").deger, null); assert.match(basabasGirdi("0").hata!, /sıfırdan büyük/); assert.match(basabasGirdi("-5").hata!, /sıfırdan büyük/); assert.match(basabasGirdi("abc").hata!, /okunamadı/); assert.equal(basabasGirdi("abc").deger, null);
  assert.match(oku("lib/finansMercek.ts"), /yaklasik_mwh: bedel != null && birim != null \? bedel \/ birim : null/, "formül aynen");
  for (const m of [...MODEL_SEKMESI.madde]) assert.doesNotMatch(m, /aşağıdaki durum panelinde|etkinleştir/);
  for (const v of Object.values(REJIM_AD)) assert.ok(v.length <= 24, `REJIM_AD kısa: ${v}`);
});
test("dayanakMetni RG tekrarı yok; sicilDegerYaz okunur anahtar; eksenTavani 1–2–5", () => {
  assert.equal(dayanakMetni("Madde 5, RG 32455", "32455"), "Madde 5, RG 32455"); assert.equal(dayanakMetni("Madde 5", "32455"), "Madde 5, RG 32455"); assert.equal(dayanakMetni("", null), "—");
  assert.equal(sicilDegerYaz({ acik: 0.03, fazla: 0.97 }), "açık: 0,030, fazla: 0,970"); assert.doesNotMatch(sicilDegerYaz({ pencere_acilis: "10:00", bytm_son: "15:30" }), /·|_/);
  assert.equal(eksenTavani(0), 1); assert.equal(eksenTavani(7), 10); assert.equal(eksenTavani(1800), 2000); assert.equal(eksenTavani(4.2), 5); assert.equal(eksenTavani(10), 10);
});
test("sözlükler: sekme kodları değişmez; öneri/uyarı/kaynak sözlükleri Türkçe, iç kod yok; bilinmeyen öneri kodu metnin ilk cümlesi", () => {
  assert.deepEqual(SEKMELER.map((s) => s.kod), ["ozet", "risk", "mutabakat"]);   // Dalga 2-A (YH-024): «Abonelik değeri» (model) sekme listesinden çıktı; kod sözleşmede kalır
  for (const v of [...Object.values(ONERI_BASLIK), ...Object.values(KAYNAK_KISA), ...Object.values(UYARI_METNI).flatMap((u) => [u.uzun, u.kisa])]) assert.doesNotMatch(v, /_|NOT VERIFIED|·/, v);
  assert.equal(oneriBaslik({ kod: "bilinmeyen_kod", tur: "bilgi", tur_ad: "bilgi", metin: "İlk cümle burada. İkinci cümle.", sayfa: null, dayanak: null }), "İlk cümle burada.");
});
test("kaynak taraması: görünür yüzeyde NOT VERIFIED / alan adı / «·» yok; grafik dosyalarında hex-rgb yok; ARIA tablist; FEM jetonları iki yüzde", () => {
  for (const y of dosyalar) {
    const m = yorumsuz(oku(y));
    assert.doesNotMatch(m, /NOT VERIFIED|dengesizlik\.saatlik|\(C2\)|\(C1\)/, `${y}: iç kod görünür yüzeyde`);
    assert.doesNotMatch(m, /[>"'`\s]·[\s<"'`]/, `${y}: «·» ayırıcı yok (02 §9)`);
    assert.doesNotMatch(m, /bin TL/, `${y}: birincil tutar tam TL (kısaltma yok)`);
  }
  for (const y of dosyalar.filter((d) => d.includes("/grafik/"))) {
    const m = oku(y);
    assert.doesNotMatch(m, /#[0-9a-fA-F]{3,8}\b(?![^\n]*\/\/)/, `${y}: hex literal`); assert.doesNotMatch(m, /\brgba?\(|\bhsla?\(/, `${y}: rgb/hsl literal`);
    if (!y.endsWith(".tsx")) continue;   // YH-002: yerlesim.ts saf hesap modülüdür (bileşen değil); hex / rgb taraması ona da uygulanır, erişilebilirlik koşulları yalnız bileşenlere
    if (!y.includes("NedenCubuklari")) { assert.match(m, /role="img"/, `${y}: role=img`); assert.match(m, /gorsel-gizli/, `${y}: gizli veri tablosu`); }   // neden çubukları HTML liste (etiket+değer metinde)
    else assert.match(m, /aria-label="Kayıp sınıfları"/);
  }
  const ust = oku(FINANS + "FemUst.tsx");
  assert.match(ust, /role="tablist"/); assert.match(ust, /role="tab" id=\{`\$\{uid\}-tab-\$\{t\.kod\}`\} aria-selected=\{p\.sekme === t\.kod\} aria-controls=\{p\.panelId\} tabIndex=\{p\.sekme === t\.kod \? 0 : -1\}/);
  assert.doesNotMatch(ust.slice(ust.indexOf('role="tablist"')), /aria-pressed/, "sekmede aria-pressed yok");
  assert.match(ust, /ArrowRight/); assert.match(ust, /e\.key === "Escape"/, "menü Escape ile kapanır, odak düğmeye döner");
  assert.match(ust, /role="menuitemradio" aria-checked=/);
  const css = oku("index.css");
  for (const j of ["--fem-plan", "--fem-plan-bant", "--fem-olculen", "--fem-resmi", "--fem-resmi-zemin"]) {
    assert.match(css, new RegExp(`:root \\{[^}]*${j}:`), `${j} açık yüz`); assert.match(css, new RegExp(`\\[data-tema="koyu"\\] \\{[^}]*${j}:`), `${j} koyu yüz`);
  }
  assert.match(css, /\.fem-sekmeler button\[aria-selected="true"\]::after \{[^}]*background: var\(--fem-plan\)/, "aktif sekme çizgisi kobalt");
  assert.match(css, /--t-fem-baslik: 22px/, "masaüstü sayfa başlığı 22 px");
  assert.match(oku("features/sayfalar/finans/AbonelikDegeri.tsx"), /aria-invalid=\{bedelG\.hata != null\}/);
  assert.match(oku("features/sayfalar/finans/MutabakatSekmesi.tsx"), /yu\.durum === "uyusuyor" \? "bit bit aynı"/, "«bit bit aynı» yalnız gerçek yeniden kurma sonucu");
  assert.doesNotMatch(oku("features/sayfalar/finans/MutabakatSekmesi.tsx"), /setTimeout/, "zamanlayıcı tabanlı sahte doğrulama yok");
});
