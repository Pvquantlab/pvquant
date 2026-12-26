import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);   // ornek.ts uzantısız «../lib/donem» içe aktarır
const { ornekDonem, ornekFinansalEtki } = await import("../../src/api/ornek.ts");
const { dislamaAdi } = await import("../../src/lib/durum.ts");

// T4 (19.12.2026) — ürün güvenilirliği: dış inceleme bulguları (F1 finans dönem bütünlüğü, F2 ölçüm iddiası, F3 mutabakat sayaçları) ve müşteri dili.
const kok = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const oku = (p: string) => fs.readFileSync(path.join(kok, p), "utf8");

test("T4 F1: örnek kip dönemi seçilen koddan türer — Haziran 720, Ekim 744, artık yıl Şubat 696, yıl sınırı, çeyrek, yıl, süren ay kırpılır", () => {
  const sabit = new Date(2026, 11, 19, 12, 0, 0);   // sanal «bugün»: 19.12.2026
  assert.deepEqual([ornekDonem("2026-06", sabit).saat, ornekDonem("2026-06", sabit).gun, ornekDonem("2026-06", sabit).etiket, ornekDonem("2026-06", sabit).bas, ornekDonem("2026-06", sabit).bit], [720, 30, "Haziran 2026", "2026-06-01", "2026-07-01"]);
  assert.equal(ornekDonem("2026-10", sabit).saat, 744);
  assert.equal(ornekDonem("2024-02", sabit).saat, 696, "artık yıl Şubat 29 gün");
  assert.equal(ornekDonem("2025-02", sabit).saat, 672);
  assert.deepEqual([ornekDonem("2026-11", sabit).saat, ornekDonem("2026-11", sabit).bit], [720, "2026-12-01"]);
  // T4.3 (F-02): gelecek dönemde takvim aralığı korunur ama kayıt penceresi boştur (saat 0, kirpildi) — eskiden 744 saatlik kesin kayıt gibi görünüyordu
  assert.deepEqual([ornekDonem("2027-01", sabit).bas, ornekDonem("2027-01", sabit).bit, ornekDonem("2027-01", sabit).saat, ornekDonem("2027-01", sabit).kirpildi], ["2027-01-01", "2027-02-01", 0, true], "Ocak/Aralık yıl sınırı");
  assert.deepEqual([ornekDonem("2026-Q3", sabit).bas, ornekDonem("2026-Q3", sabit).bit, ornekDonem("2026-Q3", sabit).gun], ["2026-07-01", "2026-10-01", 92]);
  assert.deepEqual([ornekDonem("2025", sabit).gun, ornekDonem("2025", sabit).saat], [365, 8760]);
  // T4.3 (F-02): süren ay son gece hesabının kapsadığı güne kırpılır (19 Ara 12:00 → 1–18 Ara); bugünün saatleri henüz hesaba girmedi (eskiden yarın 00:00: 19 gün/456 saat)
  const suren = ornekDonem("2026-12", sabit); assert.deepEqual([suren.kirpildi, suren.bit, suren.gun, suren.saat], [true, "2026-12-19", 18, 432], "süren ay son gece hesabına kırpılır");
  assert.equal(ornekDonem("2026-11", sabit).kirpildi, false);
});

test("T4 F1: örnek finansal etki yanıtı seçilen dönemi taşır; takvim saati ile ölçülü saat ayrı", () => {
  const haz = ornekFinansalEtki("2026-06") as unknown as { donem: { kod: string; saat: number; etiket: string }; uretim: { gerceklesen: { saat: number; beklenen_saat: number }; planlanan: { saat: number } }; dusukluk: { tahmin_hatasi: { n_saat: number } } };
  assert.deepEqual([haz.donem.kod, haz.donem.saat, haz.donem.etiket], ["2026-06", 720, "Haziran 2026"]);
  assert.deepEqual([haz.uretim.gerceklesen.beklenen_saat, haz.uretim.gerceklesen.saat, haz.uretim.planlanan.saat], [720, 697, 720], "T4.2: ölçülü = takvim − round(takvim/31) (Haziran 23 saat eksik), planlanan = takvim");
  const eki = ornekFinansalEtki("2026-10") as unknown as { donem: { saat: number; etiket: string }; uretim: { gerceklesen: { saat: number; beklenen_saat: number } } };
  assert.deepEqual([eki.donem.saat, eki.donem.etiket, eki.uretim.gerceklesen.saat, eki.uretim.gerceklesen.beklenen_saat], [744, "Ekim 2026", 720, 744], "Ekim örneği eski değerlerle aynı");
});

test("T4 F1: FinansalEtki yanıt dönemi ≠ seçilen dönem → tutar gizlenir, yenileme sunulur; örnek kip sabit Ekim döndürmez", () => {
  const s = oku("src/features/sayfalar/FinansalEtki.tsx");
  assert.match(s, /if \(!v \|\| !v\.donem \|\| v\.donem\.kod !== kod\) \{ api\.finansalEtkiUnut\(plantId, kod, pozisyon, uretim\); setO\(null\); setHataKodu\("donem_uyumsuz"\); return; \}/);   // T4.2: dönem bilgisi eksik yanıt da gizlenir; kayıt unutulur (yenileme ağa çıkar)
  assert.match(s, /Dönem uyuşmazlığı: sonuç gösterilmedi/); assert.match(s, /onClick=\{onYenile\}>Dönem verisini yenile</);
  assert.match(s, /\}, \[plantId, kod, uretim, pozisyon, ds, yenile\]\);/, "yeniden dene aynı seçimle isteği yineler");
  const o = oku("src/api/ornek.ts");
  assert.doesNotMatch(o, /bas: "2026-10-01", bit: "2026-11-01", etiket: "Ekim 2026"/, "sabit Ekim dönemi kalktı");
  assert.match(o, /donem: D, kayitli: !D\.kirpildi/);
});

test("T4 F2: Genel bakış ölçüm iddiası ölçüm durumundan türer; ölçüm yokken yönlendirme ve «Tekrar dene»", () => {
  const s = oku("src/features/genel/GenelBakis.tsx");
  assert.doesNotMatch(s, /<p>Ölçüm güncel, okunmamış alarm/, "sabit «Ölçüm güncel» cümlesi kalktı");
  assert.match(s, /b\.olcum\.durum === "saglikli" \? `Ölçüm güncel \(son ölçüm \$\{saatTr\(b\.olcum\.son, o\.santral\.tz\)\}\)` : b\.olcum\.son \? `Ölçüm \$\{b\.olcum\.etiket\} \(son ölçüm \$\{saatTr\(b\.olcum\.son, o\.santral\.tz\)\}\)` : "Bugün için geçerli ölçüm alınmadı"/);
  assert.match(s, /b\.olcum\.son \? "bugünün ölçümü henüz gelmedi" : "bugün için geçerli ölçüm alınmadı"/);
  assert.match(s, /b\.sapma_not \?\? "üretim sapması henüz hesaplanamıyor"/);
  assert.match(s, /<Ayrinti sayfa="veri" ad="Veri yükleme" git=\{git\} \/>/); assert.match(s, />Tekrar dene<\/button>/);
  assert.match(s, /className="gbr-oncelik" role="status"/, "dar ekranda eylem gerektiren ilk madde başta");
  assert.match(s, /r\.liste\.length > 0 && \(r\.durum === "dikkat" \|\| r\.durum === "kritik"\)/, "şerit yalnız eylem gerektiren madde varken");
});

test("T4 F3: Mutabakat sayaçları satır durumundan; bildirim yokken «karşılaştırılan» yazılmaz; eylemli hata; santral/dönem bağlamı", () => {
  const s = oku("src/features/sayfalar/Mutabakat.tsx");
  assert.doesNotMatch(s, /\$\{sayiTr\(hesaplanan\.length\)\} karşılaştırılan/);
  assert.match(s, /kiyas: m\.satirlar\.filter\(\(s\) => s\.durum === "uyumlu" \|\| s\.durum === "fark"\)\.length/);
  assert.match(s, /\$\{sayiTr\(sayim\.senaryo\)\} senaryo hesabı\$\{bil \? "" : " · bildirim bekleniyor"\}/);
  assert.match(s, /hesaplanamaz: \{ etiket: "yalnız bildirim"/, "PVQuant kapsamı dışı kalem = yalnız bildirim"); assert.match(s, /hesap_yok: \{ etiket: "hesaplanamadı"/, "gerçek hesap yokluğu korunur");
  assert.match(s, /Mutabakat sunucudan alınamadı/); assert.match(s, /\{deneniyor \? "Deneniyor…" : "Yeniden dene"\}/);
  assert.match(s, /<b>Santral:<\/b> \{santralAd \?\? "seçili santral"\} · <b>Yüklenecek dönem:<\/b>/);
  assert.match(s, /key=\{`\$\{dosyaAnahtar\}-\$\{plantId\}`\}/, "santral değişince dosya alanı sıfırlanır");
  assert.match(s, /\{sayim\.kiyas > 0 \? <>\{kalemBolumu\}\{girdiBolumu\}<\/> : <>\{girdiBolumu\}\{kalemBolumu\}<\/>\}/, "karşılaştırma varsa sonuç önce");
});

test("T4 F5: müşteri dili — dışlama anahtarları Türkçe; Hakkında uç yolu ve Doğruluk karma özeti müşteri satırında değil", () => {
  assert.equal(dislamaAdi("bayrak:frozen_value"), "sabit (donmuş) ölçüm"); assert.equal(dislamaAdi("eksik"), "ölçüm eksik"); assert.equal(dislamaAdi("olay:ariza"), "arıza olayı");
  const d = oku("src/features/sayfalar/finans/DonemSonucu.tsx"); assert.match(d, /\$\{sayiTr\(v\)\} saat \$\{dislamaAdi\(k\)\}/); assert.doesNotMatch(d, /`\$\{k\} \$\{sayiTr\(v\)\}`/);
  assert.doesNotMatch(oku("src/features/sayfalar/Hakkinda.tsx"), /Dış API: GET/);
  const g = oku("src/features/sayfalar/Dogruluk.tsx"); assert.doesNotMatch(g, /tahmin, özet <span className="kimlik">/); assert.match(g, /Denetim izi: tahmin kümesi özeti <span className="kimlik">/);
});

test("T4 F7: tablo içinde boşluk üreten JSX yorumu yok (React «whitespace text nodes» uyarısı)", () => {
  for (const f of ["src/features/sayfalar/Mutabakat.tsx", "src/features/sayfalar/Hakkinda.tsx"]) {
    const s = oku(f);
    assert.doesNotMatch(s, /<\/(tbody|thead|tr|td|th)>[ \t]+\{\/\*/, `${f}: aynı satırda tablo öğesinden sonra boşluk + yorum (metin düğümü)`);
    assert.doesNotMatch(s, /<table[^>]*>[ \t]+\{\/\*/, `${f}: <table> içinde aynı satırda boşluk + yorum`);
  }
});
