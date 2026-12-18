// 13.12.2026 K-3 (onboarding kalibrasyon mimarisi; yetki «K-1 + K-3 — APPROVED»): Santralim «Hava verisi kaynakları» kartında
// «Kalibrasyon penceresi» satırları — tarihsel (geçmiş dönem) ile operasyonel (işletme dönemi) ayrı; işletme dönemi ölçümü n/100
// yalnız örneklem ilerlemesi; uygunluk/doğruluk iddiası yok; kayıt yokken de görünür. Kalibrasyon mantığı/eşik değişmez (web pinleri).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const blokMetni = (s: string) => s.slice(s.indexOf('aria-label="Kalibrasyon penceresi"'), s.indexOf("{kalOz?.meteo ? (")).replace(/\{\/\*[\s\S]*?\*\/\}/g, "");

test("tip + istemci: PencereDurumu ve kalibrasyonPencere aynı uçtan, yok:true durumunda da okunur", () => {
  const t = oku("../../src/api/types.ts");
  assert.match(t, /export interface PencereDurumu \{/);
  assert.match(t, /pencere_durumu\?: PencereDurumu \| null;/);
  assert.match(t, /ilerleme_pct\?: number \| null;/);
  const c = oku("../../src/api/client.ts");
  assert.match(c, /kalibrasyonPencere: async \(p: string\): Promise<PencereDurumu \| null>[\s\S]*`\/v1\/plants\/\$\{p\}\/kalibrasyon`\); return v\.pencere_durumu \?\? null; \}/);
  assert.match(c, /^import type \{ PencereDurumu, /m);
  // mevcut kalibrasyonOzeti sözleşmesi değişmedi (yok:true → null)
  assert.match(c, /kalibrasyonOzeti: async \(p: string\): Promise<KalibrasyonOzeti \| null>[\s\S]*\.yok === true \? null : \(v as KalibrasyonOzeti\); \},/);
});

test("Santralim: üç satır, iki sınıf ayrı adlandırılır, örneklem ilerlemesi iddia taşımaz", () => {
  const s = oku("../../src/features/santralim/Santralim.tsx");
  assert.match(s, /const \[pencereDurumu, setPencereDurumu\] = useState<PencereDurumu \| null \| undefined>\(undefined\);/);
  assert.match(s, /api\.kalibrasyonPencere\(plantId\)\.then\(\(v\) => \{ if \(plantRef\.current === plantId\) setPencereDurumu\(v\); \}\)/);
  assert.match(s, /<dl className="kunye" style=\{\{ margin: "0 0 10px" \}\} aria-label="Kalibrasyon penceresi">/);
  for (const dt of ["Son kalibrasyon penceresi", "İşletme dönemi ölçümü", "Otomatik pencere seçimi"]) assert.match(s, new RegExp(`<dt>${dt}</dt>`), dt);
  // iki sınıf ayrı ve açık adlarla; «üstünlük»/«garanti» dili yok
  assert.match(s, /sinif === "tarihsel" \? "tarihsel kalibrasyon \(geçmiş dönem, dış meteo zinciri\)" : sinif === "operasyonel" \? "operasyonel kalibrasyon \(işletme dönemi, kendi hava tahmini arşivi\)"/);
  assert.match(s, /temiz gündüz saati/);
  assert.match(s, /uygunluk iddiası değil \(örneklem dışı doğrulama ve tavan kapıları ayrı\)/);
  assert.doesNotMatch(blokMetni(s), /\bNWP\b|holdout/, "görünür metinde iç terim yok (dil.test ile uyumlu)");
  assert.match(s, /"asgari örneklem tamam" : "örneklem birikiyor"/);
  assert.doesNotMatch(s, /Mod B'ye uygun|Mod B uygun|garanti|üstün doğruluk/);
  // kayıt yokken Mod A servisi açıkça söylenir, «—» uydurma değil
  assert.match(s, /aktif kalibrasyon kaydı yok<span className="kunye-not"> · tahmin kalibrasyonsuz \(Mod A\) servis edilir<\/span>/);
  assert.match(s, /!pencereDurumu \|\| pencereDurumu\.hata \? <>—<span className="kunye-not"> · hesaplanamadı<\/span><\/>/);
  // renk/eylem sözleşmesi: yeni satırlarda yalnız mevcut künye sınıfları, ek renk/rozet yok
  const blok = s.slice(s.indexOf('aria-label="Kalibrasyon penceresi"'), s.indexOf("{kalOz?.meteo ? ("));
  assert.doesNotMatch(blok, /rozet|amber|color:|style=\{\{ color/);
});
