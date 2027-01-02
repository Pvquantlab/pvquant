// §63 ek (18.12.2026) — Pilot hazırlığı kartı: teknik kaynak (plants.*, params_json.*, santral_kunye.*) hiçbir kullanıcı niteliğinde
// (title / aria-label / alt / placeholder) ya da görünür metinde sunulmaz; yalnız mantıkta (eskiAlanMi) ve tipte kalır.
// innerText taraması tooltip'i yakalamadığından bu pin kaynak düzeyinde çalışır; çalışma zamanı DOM niteliği taraması §64 kanıtında.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// Faz 1 (25.12.2026): Pilot hazırlığı kartının sunumu VeriSaha.tsx'te, sözlüğü ve eski alan algılaması veriSahaHesap.ts'te — üç dosya birlikte taranır.
const kaynak = ["Santralim.tsx", "VeriSaha.tsx", "veriSahaHesap.ts"].map((ad) => readFileSync(fileURLToPath(new URL(`../../src/features/santralim/${ad}`, import.meta.url)), "utf8")).join("\n");

test("teknik_kaynak hiçbir JSX niteliğine ya da görünür metne bağlanmaz", () => {
  const satirlar = kaynak.split("\n");
  const ihlal = satirlar.map((s, i) => [i + 1, s] as const)
    .filter(([, s]) => /(title|aria-label|aria-description|alt|placeholder|data-[a-z-]+)=\{[^}]*teknik_kaynak/.test(s) || /\{a\.teknik_kaynak\}/.test(s));
  assert.deepEqual(ihlal, [], `teknik kaynak kullanıcı niteliğinde: ${ihlal.map(([n]) => n).join(", ")}`);
  // izin verilen tek kullanım: eski alan algılaması (mantık)
  const kullanim = satirlar.filter((s) => s.includes("teknik_kaynak"));
  assert.ok(kullanim.length >= 1 && kullanim.every((s) => s.includes("eskiAlanMi") || s.trim().startsWith("//") || s.includes("/*")),
    `teknik_kaynak yalnız eskiAlanMi'de kullanılmalı: ${kullanim.join(" | ")}`);
});

test("pilot durum etiketleri müşteri dilinde ve değer yokken yer tutucu tek", () => {
  assert.match(kaynak, /PILOT_DURUM[^\n]*"beyan, onay bekliyor"/);
  assert.doesNotMatch(kaynak, /kunye-durum eksik"[^\n]*>Eksik<\/span>\s*:/);   // «Eksik» + rozet «eksik» yinelemesi geri gelmesin
});
