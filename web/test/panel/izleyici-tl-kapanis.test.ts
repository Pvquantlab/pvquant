// Kalan izleyici TL yüzeyleri (karar R4 takibi, 29.12.2026): karma ekranlarda izleyici teknik veriyi görür, tutarı görmez; tutar uçlarına istek
// atmaz. Tek rol kaynağı lib/rol.tlGorur (sunucuda pvquant/yetki.py). Sunucu kuralları tests/test_izleyici_tl_kapanis.py'de.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const { p90Gelir } = await import("../../src/lib/pdegerKart.ts");
const { tlGorur } = await import("../../src/lib/rol.ts");

test("EK-1: Aylık'ta gelir cümlesi izleyicide kurulmaz — P-değerleri ve bankable kaynaklarının İKİSİ de okunmaz", () => {
  const gelir = { tip: "sabit", fiyat_tl_mwh: 2800, n_yil: 3, not: null, p50_tl: 67.3e6, p90_1yil_tl: 62.0e6, p90_omur_ortalamasi_tl: 62.1e6 };
  const pd = { durum: "ok", p50_kwh: 24.3e6, n_yil: 3, tek_yil: { p50: 24.0e6, p90: 22.1e6 }, omur_ortalamasi: { p90: 22.2e6, n_yil: 3 }, gelir } as never;
  const bk = { durum: "ok", N_yil: 10, gelir: { tip: "sabit", fiyat_tl_mwh: 2800, p50_tl: 68.0e6, p90_1yil_tl: 62.6e6, p90_nyil_tl: 63.8e6, not: null } } as never;
  assert.ok(p90Gelir(bk, pd), "Editör / Yönetici: cümle P-değerleri yanıtından");
  assert.ok(p90Gelir(bk, pd, true));
  assert.equal(p90Gelir(bk, pd, false), null, "izleyici: P-değerleri yanıtında gelir olsa da cümle yok");
  assert.equal(p90Gelir(bk, null, false), null, "izleyici: bankable kaydında gelir olsa da cümle yok");
  // sunucu iki yanıttan `gelir` bloğunu düşer: düşülmüş gövdeyle de cümle kurulmaz (rol yanlış okunsa bile)
  assert.equal(p90Gelir({ durum: "ok", N_yil: 10 } as never, { durum: "ok", p50_kwh: 1, n_yil: 3, tek_yil: {}, omur_ortalamasi: {} } as never), null);
  const a = oku("../../src/features/sayfalar/Aylik.tsx");
  assert.match(a, /gelir = p90Gelir\(bk, pd, tlGorur\(rolum\(\)\)\);/);
  assert.match(a, /\{gelir \? " " \+ gelirCumlesi\(gelir, BICIM\) : ""\}/, "cümle yalnız gelir varsa");
});

test("karma ekranlar: tutar kutusu / sütunu / cümlesi yalnız tlGorur açıkken çizilir; teknik veri koşulsuz", () => {
  const d = oku("../../src/features/sayfalar/Digerleri.tsx");           // Kalibrasyon › kayıp ayrışımı
  assert.match(d, /const tlAcik = tlGorur\(rolum\(\)\);/);
  assert.match(d, /\{tlAcik && <div className="kpi"><div className="kpi-et">TL karşılığı<\/div>/);
  assert.match(d, /<th>Kayıp \(kWh\)<\/th>\{tlAcik && <th>Kayıp \(TL\)<\/th>\}/);
  assert.match(d, /\{tlAcik && <td className="mono">\{r\.kayip_tl != null/);
  assert.match(d, /<div className="kpi-et">Nedeni bilinen kayıp<\/div>/, "kWh kutusu koşulsuz");
  assert.match(d, /\{!tlAcik && <p className="soluk t-ikincil"[^>]*>\{TL_KAPALI_NOTU\}<\/p>\}/, "izleyici nedenini okur");

  const s = oku("../../src/features/sayfalar/Sayac.tsx");              // Sayaç › Karar 14909 varsayımsal bedel
  assert.match(s, /const tlAcik = tlGorur\(rolum\(\)\);/);
  assert.match(s, /\{tlAcik && <th title="Varsayımsal:[^"]*">Varsayımsal tutar \(TL\)<\/th>\}/);
  assert.match(s, /\{tlAcik && <td className="mono">\{k\.tutar_tl != null/);
  assert.match(s, /\{tlAcik && sc\.kalemler\.length > 0 && <tr style=\{\{ fontWeight: 600 \}\}>/, "toplam satırı");
  assert.match(s, /\{tlAcik && <label className="girdi-etiket">Aylık sistem kullanım bedeli \(TL\)/, "bedel girdisi");
  assert.match(s, /<th style=\{sol\}>Karar 14909 bedel göstergesi<\/th><th>Kat<\/th>/, "madde ve kat koşulsuz");
  assert.match(s, /colSpan=\{tlAcik \? 3 : 2\}/);

  const z = oku("../../src/features/santralim/Santralim.tsx");         // Santralim › kirlenme, kullanılabilirlik, tarife
  assert.match(z, /const tlAcik = tlGorur\(rolum\(\)\);/);
  assert.match(z, /\{!tlAcik \? null : kir\.kayip\.son30_kayip_tl != null \?/, "kirlenme kaybının TL karşılığı");
  assert.match(z, /\{!tlAcik \? null : kir\.kayip\.temizlik \? <> Temizlik maliyeti/, "temizlik maliyeti karşılaştırması");
  assert.match(z, /\$\{tlAcik && ku\.sozlesme\.acik_tl != null \? ` \/ \$\{sayiTr\(ku\.sozlesme\.acik_tl\)\} TL/, "sözleşme açığının TL karşılığı");
  assert.match(z, /açık \$\{sayiTr\(ku\.sozlesme\.acik_puan \* 100, 1\)\} puan ≈ \$\{sayiTr\(ku\.sozlesme\.acik_kwh \/ 1000, 1\)\} MWh/, "puan ve MWh koşulsuz");
  assert.match(z, /\{!tlAcik \? <p className="form-not satir-tam">\{tarifeVar == null \? "Tarife bilgisi yükleniyor…" : tarifeVar \? `Tarife türü: /, "izleyici tarifenin yalnız türünü okur");
  assert.doesNotMatch(z, /rol(um\(\))? !== "viewer"[^\n]*tl/i, "tutar kararı tek yardımcıdan");
  // çapraz denetim O-1: işletme ayarlarındaki temizlik maliyeti (TL) girdisi izleyicide çizilmez; sunucu da /eak yanıtından alanı düşer
  assert.match(z, /\{tlAcik && <label className="girdi-etiket" title="Santralın tamamı için BİR temizlik işleminin toplam bedeli[^"]*">Santral temizlik maliyeti \(TL, bir temizlik; isteğe bağlı\)\s*<input className="girdi" inputMode="decimal" placeholder="ör\. 45\.000" value=\{temizlikTl\}[\s\S]{0,140}\/><\/label>\}/);
  assert.equal((z.match(/Santral temizlik maliyeti \(TL, bir temizlik; isteğe bağlı\)/g) ?? []).length, 1, "koşulsuz ikinci girdi yok");
});

test("tutar uçları: izleyici YEKDEM ve netleşme isteği atmaz; iskelette de kart yok", () => {
  const z = oku("../../src/features/santralim/Santralim.tsx");
  assert.match(z, /if \(tlAcik && tarife\.tip === "yekdem"\) api\.yekdem\(plantId, 14\)/);
  assert.equal((z.match(/api\.yekdem\(/g) ?? []).length, 1);
  const g = oku("../../src/features/sayfalar/Dogruluk.tsx");
  assert.match(g, /if \(tl\) api\.yekdem\(plantId\)\.then/);
  assert.equal((g.match(/api\.yekdem\(/g) ?? []).length, 1, "tek çağrı, o da koşullu");
  assert.match(g, /const yekdemKarti = tl && \(yk === undefined \|\| yk\?\.uygulanir\) \? <YekdemKarti yk=\{yk\} \/> : null;/, "iskelet de izleyicide kart çizmez");
  const p = oku("../../src/features/sayfalar/Portfoyler.tsx");
  assert.match(p, /const tlAcik = tlGorur\(rolum\(\)\);/);
  assert.match(p, /if \(!secili \|\| sekme !== "maliyet" \|\| !tlAcik\) return;/, "netleşme isteği izleyicide atılmaz");
  assert.match(p, /\{sekme === "maliyet" && \(tlAcik \? <NetlesmeMaliyet [^>]*\/>\s*: <Yuzey><Bos baslik="Netleşme ve maliyet gösterilmiyor" rol="status"><p>\{TL_KAPALI_NOTU\}<\/p><\/Bos><\/Yuzey>\)\}/);
  assert.match(p, /<GenelBakis [^>]*tl=\{tlAcik\} \/>/); assert.match(p, /<RiskProgram [^>]*tl=\{tlAcik\} \/>/);
});

test("Portföy sekmeleri: izleyicide dengesizlik maliyeti, finansal sonuç, «tek başına» sütunu ve maliyet senaryoları çizilmez", () => {
  const g = oku("../../src/features/sayfalar/portfoy/GenelBakis.tsx");
  assert.match(g, /tl = true \}: \{/, "varsayılan açık: bileşen saf, kararı üst bileşen verir");
  assert.match(g, /<Etiket>Dengesizlik maliyeti, \{donemAd\}<\/Etiket>\{!tl \? <><div className="pf-kpi2">—<\/div><div className="pf-kpi-alt">izleyici rolünde gösterilmez<\/div><\/>/);
  assert.match(g, /\{!tl \? <Bos baslik="Finansal tutarlar gösterilmiyor" rol="status"><p>\{TL_KAPALI_NOTU\}<\/p><\/Bos> : f \? <>/);
  assert.equal((g.match(/\{tl && <td data-etiket="Tek başına">/g) ?? []).length, 2, "satır ve toplam hücresi");
  assert.equal((g.match(/<td data-etiket="Tek başına">/g) ?? []).length, 2, "koşulsuz «tek başına» hücresi kalmadı");
  assert.match(g, /\{tl && <th>\{tur === "analitik" \? "Dengesizlik" : "Tek başına dengesizlik"\}/);
  assert.match(g, /<td data-etiket="Sapma" className=/, "sapma (MWh) sütunu koşulsuz");
  const r = oku("../../src/features/sayfalar/portfoy/RiskProgram.tsx");
  assert.match(r, /\{!tl \? <Yuzey><Bos baslik="Maliyet senaryoları gösterilmiyor" rol="status"><p>\{TL_KAPALI_NOTU\}<\/p><\/Bos><\/Yuzey>\s*: dogru && sen && sen\.length > 0 && secili \?/);
  assert.match(r, /<SaatlikProgram saatlik=\{p\.saatlik \?\? \[\]\}/, "saatlik program (MWh) koşulsuz");
});

test("tek rol kaynağı: boş ya da bilinmeyen rol tutar görmez (sunucudaki TL_ROLLERI ile aynı)", () => {
  for (const r of ["editor", "admin"]) assert.equal(tlGorur(r), true);
  for (const r of ["viewer", "", null, undefined, "operator"]) assert.equal(tlGorur(r), false, `rol ${JSON.stringify(r)}`);
  for (const dosya of ["features/sayfalar/Digerleri.tsx", "features/sayfalar/Sayac.tsx", "features/sayfalar/Aylik.tsx", "features/santralim/Santralim.tsx", "features/sayfalar/Portfoyler.tsx"]) {
    assert.match(oku(`../../src/${dosya}`), /tlGorur\(rolum\(\)\)/, `${dosya}: karar lib/rol.tlGorur'dan`);
  }
});
