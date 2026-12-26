// v2.641 — Santralim denetimi Parti 2 (web pinleri): izleyici rolünde yazma alanları pasif, sessiz catch'ler mesaj veriyor,
// alarm kutusu taslak + tek Kaydet + deneme e-postası, PR kartında GHI uyarısı, bayat kirlenme rozetleri, LDYEÜM boşaltma/ondalık.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");

test("rol: altı yazma kartı fieldset ile pasifleşir, sessiz catch kalmadı", () => {   // 08.12 M2: +1 hava verisi kaynak seçimi; UI03 (24.12): +1 alarmlar ve bildirimler kendi kartında
  const s = oku("../../src/features/santralim/Santralim.tsx");
  assert.match(s, /const yazabilir = rolum\(\) !== "viewer";/);
  // Faz 1 (25.12.2026): veri sekmesinin üç yazma kartı (kaynak, sensör, saha) VeriSaha.tsx'e taşındı; Santralim.tsx'te üç kart kaldı. Saha kartında alan dörde
  // bölündü (şartlar, markaya özgü şartlar, referans, toplayıcı): açıklama düğmeleri alanın dışında kaldığından izleyici rolünde de açılır.
  const veri = oku("../../src/features/santralim/VeriSaha.tsx");
  assert.equal((s.match(/<fieldset className="rol-alan" disabled=\{!yazabilir\}>/g) ?? []).length, 3);
  assert.equal((s.match(/<\/fieldset>/g) ?? []).length, 3);
  assert.equal((veri.match(/<fieldset className="rol-alan" disabled=\{!yazabilir\}>/g) ?? []).length, 6);
  assert.equal((veri.match(/<\/fieldset>/g) ?? []).length, 6);
  assert.match(s, /<VeriSahaSekmesi plantId=\{plantId\} yazabilir=\{yazabilir\}/, "rol bilgisi sekmeye aktarılır");
  // veri çeken efektlerdeki catch(() => {}) kalır; yazma işlemlerinde kalmaz
  for (const yazma of ["api.pilotKapi(", "api.edgeToplayiciOlustur(", "api.edgeToplayiciIptal(", "api.bulutKimlikSil(", "api.segmentAyarla(hedef, segYeni"   /* G1-A (21.11): seçim anında yazma kalktı; yazma Kaydet'te */, "api.tarifeAyarla(plantId, null)"]) {
    const i = s.indexOf(yazma); assert.ok(i > 0, yazma);
    const par = s.slice(i, i + 420);
    assert.doesNotMatch(par, /\.catch\(\(\) => \{\}\)/, yazma);
  }
  assert.match(oku("../../src/index.css"), /\.rol-alan \{ border: 0; padding: 0; margin: 0; min-width: 0; \}/);
});

test("alarm: kutu taslağı, tek Kaydet, deneme e-postası", () => {
  const s = oku("../../src/features/santralim/Santralim.tsx");
  assert.match(s, /const \[akSecili, setAkSecili\] = useState<string\[\]>\(\[\]\)/);
  assert.doesNotMatch(s, /api\.alarmKurallariAyarla\(plantId, k, ak\.esik\)/);
  assert.match(s, /api\.alarmKurallariAyarla\(plantId, akSecili, esik, alicilar\)/);
  assert.match(s, /checked=\{sabit \|\| akSecili\.includes\(k\)\}/);
  assert.match(s, /Kural seçimi değişti; kaydedilmedi\./);
  assert.match(s, /onClick=\{akDeneme\}[^>]*>Deneme e-postası gönder<\/button>/);
  assert.match(oku("../../src/api/client.ts"), /alarmDeneme: \(p: string\)[\s\S]*alarm-kurallari\/deneme`, "POST", \{\}\)/);
});

test("PR GHI uyarısı, bayat kirlenme rozetleri, LDYEÜM", () => {
  const s = oku("../../src/features/santralim/Santralim.tsx");
  assert.match(s, /pr\.isinim_uyari && <span className="rozet rozet-kucuk rozet-uyari"/);
  assert.match(oku("../../src/api/types.ts"), /export interface PrKarti \{ isinim_uyari\?: string \| null;/);
  assert.match(s, /kir\.tazelik\?\.bayat \? "rozet-notr" :/);
  assert.match(s, /Son ölçüm tarihinde üretim kaybı olasıydı; bugünkü durum bilinmiyor\./);
  assert.match(s, /\{kir\.tazelik\?\.bayat \? " \(o tarihte\)" : ""\}/);
  assert.match(s, /const ld = ldyeum\.trim\(\) === "" \? 0 : Number/);
  assert.match(s, /String\(d\.segment\.lisans_yillik_uretim_mwh\)\.replace\("\.", ","\)/);
});

// 10.12 M5 — literatür önerisi kartı: iki eylem düğmesi izleyici fieldset'inin İÇİNDE (rol kapısı), yalnız bekleyen seçimi değiştirir; kanıt kaynakları ayrı satırlar
test("M5: öneri düğmeleri rol fieldset'i içinde; literatür ve ampirik kanıt ayrı; kaydetme/kalibrasyon çağrısı yok", () => {
  const s = readFileSync(new URL("../../src/features/santralim/Santralim.tsx", import.meta.url), "utf8");
  const fs = s.indexOf('<fieldset className="rol-alan" disabled={!yazabilir}>\n          {!yazabilir && <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>İzleyici rolü: kaynak seçimi ve kalibrasyon salt okunur.</p>}');
  const sec = s.indexOf("Önerilen kaynakları seç</button>"); const don = s.indexOf("Otomatik seçime dön</button>"); const kapanis = s.indexOf("</fieldset>", fs);
  assert.ok(fs > 0 && sec > fs && don > fs && sec < kapanis && don < kapanis, "düğmeler izleyici fieldset'i içinde");
  const blok = s.slice(sec - 400, don + 80);
  assert.ok(/setPlan\(literaturPlani\(lit\)\)/.test(blok) && /setPlan\(PLAN_OTOMATIK\)/.test(blok), "yalnız bekleyen plan");
  assert.ok(!/api\.(kalibrasyonCalistir|planKaydet|meteoLiteratur)\(/.test(blok), "düğmeler kaydetmez, kalibrasyon başlatmaz, dış istek atmaz");
  assert.match(s, /<dt>Literatür temelli öneri<\/dt>/); assert.match(s, /<dt>Santrale özgü performans kanıtı<\/dt>/);
  assert.match(s, /<Katla ozet="Bilimsel dayanaklar ve sınırlamalar"/);
  assert.match(s, /onerilenMi\(lit, b, "otomatik"\) \? "Otomatik — Önerilen" : "Otomatik"/); assert.match(s, /onerilenMi\(lit, b, o\.anahtar\) \? " — Önerilen" : ""/);
  assert.equal((s.match(/api\.meteoLiteratur\(/g) ?? []).length, 1, "literatür katmanı tek yerde, görünürlük kapılı okunur");
});
