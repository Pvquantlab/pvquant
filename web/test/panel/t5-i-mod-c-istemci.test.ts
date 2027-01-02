/** T5-I — Mod C yönetim ekranının istemci çağrıları. GERÇEK src/api/client.ts modülü; sahte fetch + sahte localStorage (tarayıcı DEĞİL).
 *  İki sentetik kuruluş (A, B). Sınananlar: üç çağrı da GET ve yalnız kendi yoluna; «çalıştır» çağrıları her seferinde sunucudan yeniden okur;
 *  hesap değişince eski hesabın uçuştaki yanıtı yeni oturuma teslim edilmez ve belleğe yazılmaz; 403 / 404 durum koduyla gelir (veri yok). */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./t4-4-yukleyici.mjs", import.meta.url);

const depo = new Map<string, string>();
(globalThis as any).localStorage = { getItem: (k: string) => depo.get(k) ?? null, setItem: (k: string, v: string) => void depo.set(k, String(v)), removeItem: (k: string) => void depo.delete(k) };
(globalThis as any).window = { setTimeout, clearTimeout, location: { hash: "" }, addEventListener() {}, removeEventListener() {} };
type Bekleyen = { yol: string; yontem: string; jeton: string | null; govde: unknown; coz: (govde: unknown, durum?: number) => void };
const kuyruk: Bekleyen[] = [];
(globalThis as any).fetch = (url: string, init?: any) => new Promise((res) => {
  const jeton = (init?.headers?.Authorization ?? "").replace("Bearer ", "") || null;
  kuyruk.push({ yol: String(url), yontem: String(init?.method ?? "GET"), jeton, govde: init?.body,
    coz: (govde, durum = 200) => res({ ok: durum < 400, status: durum, json: async () => govde, headers: { get: () => null } }) });
});
const cl = await import("../../src/api/client.ts");
const veri = (ad: string) => JSON.parse(readFileSync(new URL(`./veri/t5-i/${ad}.json`, import.meta.url), "utf8"));
const TAM = veri("tam"), EKSIK = veri("eksik29"), ON_KONTROL = veri("tam.on-kontrol"), PROVA = veri("tam.donus-provasi");
const PA = TAM.santral.id, PB = EKSIK.santral.id;
const tik = async (n = 3) => { for (let i = 0; i < n; i++) await new Promise((r) => setTimeout(r, 0)); };
const izle = <T,>(p: Promise<T>) => { const s: { durum: string; veri?: T; hata?: unknown } = { durum: "bekliyor" }; p.then((v) => { s.durum = "tamam"; s.veri = v; }, (h) => { s.durum = "hata"; s.hata = h; }); return s; };
/** İmzası sınanmayan sentetik jeton (rol yalnız görünürlük kararıdır; yetki sunucudadır). */
const jeton = (rol: string, kurulus: string) => `x.${Buffer.from(JSON.stringify({ sub: `${kurulus}-${rol}`, tenant_id: kurulus, role: rol })).toString("base64url")}.y`;
const sifirla = (j: string | null) => { cl.cikis(); kuyruk.length = 0; depo.clear(); if (j) depo.set("pvq_token", j); };
cl.oturumDusunce_kaydet(() => {});

test("üç çağrı da GET; gövde yok; yalnız kendi santralinin mod-c yoluna gider", async () => {
  sifirla(jeton("admin", "A"));
  assert.equal(cl.ornekKip, false); assert.equal(cl.rolum(), "admin");
  const p1 = cl.api.modCYonetim(PA), p2 = cl.api.modCOnKontrol(PA), p3 = cl.api.modCDonusProvasi(PA); await tik();
  assert.deepEqual(kuyruk.map((k) => [k.yontem, k.yol]), [["GET", `/v1/plants/${PA}/mod-c/yonetim`], ["GET", `/v1/plants/${PA}/mod-c/on-kontrol`], ["GET", `/v1/plants/${PA}/mod-c/donus-provasi`]]);
  assert.ok(kuyruk.every((k) => k.govde === undefined && k.jeton === jeton("admin", "A")));
  kuyruk[0].coz(TAM); kuyruk[1].coz(ON_KONTROL); kuyruk[2].coz(PROVA);
  assert.deepEqual(await p1, TAM); assert.equal((await p2)!.on_kontrol.izin, false); assert.equal((await p3)!.donus_provasi.yazma, "yok");
});

test("«çalıştır» çağrıları her seferinde sunucudan yeniden okur; ana görünüm bellekten gelebilir", async () => {
  sifirla(jeton("admin", "A"));
  const a = cl.api.modCOnKontrol(PA); await tik(); kuyruk[0].coz(ON_KONTROL); await a;
  const b = cl.api.modCOnKontrol(PA); await tik();
  assert.equal(kuyruk.length, 2, "ikinci ön kontrol bellekten dönmedi"); kuyruk[1].coz(ON_KONTROL); await b;
  const c = cl.api.modCDonusProvasi(PA); await tik(); kuyruk[2].coz(PROVA); await c;
  const d = cl.api.modCDonusProvasi(PA); await tik();
  assert.equal(kuyruk.length, 4, "ikinci prova bellekten dönmedi"); kuyruk[3].coz(PROVA); await d;
  assert.ok(kuyruk.every((k) => k.yontem === "GET"));
});

test("hesap değişimi: eski hesabın uçuştaki yanıtı yeni oturuma teslim edilmez, belleğe yazılmaz", async () => {
  sifirla(jeton("admin", "A"));
  const eski = izle(cl.api.modCYonetim(PA)); await tik(); assert.equal(kuyruk.length, 1);
  cl.cikis(); depo.set("pvq_token", jeton("admin", "B"));
  const yeni = izle(cl.api.modCYonetim(PB)); await tik();
  assert.equal(kuyruk.length, 2); assert.equal(kuyruk[1].jeton, jeton("admin", "B")); assert.equal(kuyruk[1].yol, `/v1/plants/${PB}/mod-c/yonetim`);
  kuyruk[0].coz(TAM); await tik();
  assert.equal(eski.durum, "bekliyor", "eski oturumun sözü çözülmez: eski ekran yeni oturuma veri yazamaz");
  assert.equal(yeni.durum, "bekliyor");
  kuyruk[1].coz(EKSIK); await tik(); assert.deepEqual(yeni.veri, EKSIK);
  const tekrar = izle(cl.api.modCYonetim(PA)); await tik();
  assert.equal(kuyruk.length, 3, "A'nın yanıtı B oturumunun belleğinde yok: yeniden istenir"); assert.equal(kuyruk[2].jeton, jeton("admin", "B"));
  kuyruk[2].coz({ detail: "santral bulunamadı" }, 404); await tik();
  assert.equal(tekrar.durum, "hata"); assert.equal(cl.hataDurumu(tekrar.hata), 404, "başka kuruluşun santrali: 404, veri yok");
});

test("yetkisiz yanıt durum koduyla gelir; rol görünürlük kararıdır; örnek kipte ağa çıkılmaz", async () => {
  sifirla(jeton("admin", "A"));
  const p = izle(cl.api.modCYonetim(PA)); await tik(); kuyruk[0].coz({ detail: "bu işlem için Yönetici rolü gerekir" }, 403); await tik();
  assert.equal(p.durum, "hata"); assert.equal(cl.hataDurumu(p.hata), 403);
  for (const rol of ["viewer", "editor"]) { sifirla(jeton(rol, "A")); assert.equal(cl.rolum(), rol); }
  sifirla(null); assert.equal(cl.rolum(), "");
  const kaynak = readFileSync(new URL("../../src/api/client.ts", import.meta.url), "utf8");
  for (const ad of ["modCYonetim", "modCOnKontrol", "modCDonusProvasi"]) {
    const govde = kaynak.slice(kaynak.indexOf(`  ${ad}: async`), kaynak.indexOf("\n  },", kaynak.indexOf(`  ${ad}: async`)));
    assert.match(govde, /if \(TABAN == null\) return null;/, `${ad}: örnek kipte null (örnek değer gerçek sonuç gibi gösterilmez)`);
    assert.match(govde, /return getir</); assert.doesNotMatch(govde, /method|gonder|POST|PUT|DELETE|body/, `${ad}: yalnız okuma`);
  }
});
