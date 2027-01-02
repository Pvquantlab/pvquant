// T4.4 (D07-02, F-13, F-20) — oturum ve santral ayrımı. GERÇEK src/api/client.ts modülü; sahte fetch + sahte localStorage (tarayıcı DEĞİL).
// İki sentetik kuruluş (A, B). Ağ sırasını TEST yönetir (rastgele bekleme yok). Kaynak: KANIT/D06_12/07_Coklu_Musteri/testler/d07-oturum.test.ts
// (test 3–4 beklentisi doğru davranışa çevrildi; test 5 TODO'suz koşar) ve KANIT/D03 istek sırası örnekleri.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./t4-4-yukleyici.mjs", import.meta.url);

const depo = new Map<string, string>();
(globalThis as any).localStorage = { getItem: (k: string) => depo.get(k) ?? null, setItem: (k: string, v: string) => void depo.set(k, String(v)), removeItem: (k: string) => void depo.delete(k) };
(globalThis as any).window = { setTimeout, clearTimeout, location: { hash: "" }, addEventListener() {}, removeEventListener() {} };
type Bekleyen = { yol: string; yontem: string; jeton: string | null; coz: (govde: unknown, durum?: number) => void; dus: () => void };
const kuyruk: Bekleyen[] = [];
(globalThis as any).fetch = (url: string, init?: any) => new Promise((res, rej) => {
  const jeton = (init?.headers?.Authorization ?? "").replace("Bearer ", "") || null;
  kuyruk.push({ yol: String(url), yontem: String(init?.method ?? "GET"), jeton,
    coz: (govde, durum = 200) => res({ ok: durum < 400, status: durum, json: async () => { if (govde === undefined) throw new Error("gövde yok"); return govde; }, headers: { get: () => null } }),
    dus: () => rej(new TypeError("ağ hatası")) });
});
const cl = await import("../../src/api/client.ts");
const A_LISTE = [{ id: "A-1111", name: "Örnek GES 1", capacity_kwp: 1111, tz: "Europe/Istanbul" }];
const B_LISTE = [{ id: "B-2222", name: "Örnek GES 1", capacity_kwp: 2222, tz: "Europe/Istanbul" }];
const tik = async (n = 3) => { for (let i = 0; i < n; i++) await new Promise((r) => setTimeout(r, 0)); };
/** Sözün durumu: "bekliyor" | "tamam" | "hata" — asla çözülmeyen (eski oturum) sözler beklenmeden sınanır. */
const izle = <T,>(p: Promise<T>) => { const s: { durum: string; veri?: T; hata?: unknown } = { durum: "bekliyor" }; p.then((v) => { s.durum = "tamam"; s.veri = v; }, (h) => { s.durum = "hata"; s.hata = h; }); return s; };
const sifirla = (jeton: string | null) => { cl.cikis(); kuyruk.length = 0; depo.clear(); if (jeton) depo.set("pvq_token", jeton); };
let dusus = 0; cl.oturumDusunce_kaydet(() => { dusus++; });
const oku = (yol: string) => readFileSync(new URL("../../src/" + yol, import.meta.url), "utf8");

test("gerçek ağ kipi (örnek kip değil)", () => { assert.equal(cl.ornekKip, false); });

test("çıkıştan sonra bellek boş; yeni oturum aynı yolu kendi jetonuyla yeniden ister", async () => {
  sifirla("jeton-A");
  const p = cl.api.santraller(); await tik(); kuyruk[0].coz(A_LISTE); assert.deepEqual(await p, A_LISTE);
  cl.cikis(); assert.equal(depo.get("pvq_token"), undefined);
  depo.set("pvq_token", "jeton-B");
  const q = cl.api.santraller(); await tik();
  assert.equal(kuyruk.length, 2, "B için yeni ağ isteği"); assert.equal(kuyruk[1].jeton, "jeton-B");
  kuyruk[1].coz(B_LISTE); assert.deepEqual(await q, B_LISTE);
});

test("D07-02 (eski test 3, beklenti çevrildi): A'nın UÇUŞTAKİ isteği çıkışta düşer; B aynı yolu isteyince KENDİ isteğini atar ve A'nın yanıtını almaz", async () => {
  sifirla("jeton-A");
  const pA = izle(cl.api.santraller()); await tik(); assert.equal(kuyruk.length, 1);
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  const pB = izle(cl.api.santraller()); await tik();
  assert.equal(kuyruk.length, 2, "B için YENİ istek atıldı (eski uçuşa katılmadı)"); assert.equal(kuyruk[1].jeton, "jeton-B");
  kuyruk[0].coz(A_LISTE); await tik();                        // A'nın jetonuyla üretilmiş yanıt şimdi geldi
  assert.equal(pB.durum, "bekliyor", "A'nın yanıtı B'ye teslim edilmedi");
  assert.equal(pA.durum, "bekliyor", "eski oturumun sözü çözülmez (eski ekran yeni oturuma veri yazamaz)");
  kuyruk[1].coz(B_LISTE); await tik(); assert.deepEqual(pB.veri, B_LISTE);
  const pB2 = cl.api.santraller(); await tik();
  assert.equal(kuyruk.length, 2, "B'nin KENDİ yanıtı bellekte: yeni istek yok"); assert.deepEqual(await pB2, B_LISTE);
});

test("D07-02b (eski test 4, beklenti çevrildi): B hiç istemese de A'nın geç yanıtı B oturumunun belleğine YAZILMAZ", async () => {
  sifirla("jeton-A");
  const pA = izle(cl.api.santraller()); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  kuyruk[0].coz(A_LISTE); await tik();
  assert.equal(pA.durum, "bekliyor");
  const pB = cl.api.santraller(); await tik();
  assert.equal(kuyruk.length, 2, "bellekten dönmedi: ağa çıktı"); assert.equal(kuyruk[1].jeton, "jeton-B");
  kuyruk[1].coz(B_LISTE); assert.deepEqual(await pB, B_LISTE);
});

test("D07 test 5 (TODO'suz): çıkıştan sonra eski uçuş yeni oturuma veri veremez — iki istek, B kendi listesini alır", async () => {
  sifirla("jeton-A");
  const pA = izle(cl.api.santraller()); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  const pB = cl.api.santraller(); await tik();
  assert.equal(kuyruk.length, 2); kuyruk[0].coz(A_LISTE); kuyruk[1].coz(B_LISTE);
  assert.deepEqual(await pB, B_LISTE);
  await tik(); assert.equal(pA.durum, "bekliyor");   // özgün testte `await pA` vardı; düzeltmede eski oturumun sözü bilerek çözülmez (bekleme yerine durum sınanır)
});

test("ters sıra: B'nin yanıtı önce, A'nın geç yanıtı sonra gelir — bellek B'nin kalır", async () => {
  sifirla("jeton-A");
  izle(cl.api.santraller()); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  const pB = cl.api.santraller(); await tik();
  kuyruk[1].coz(B_LISTE); assert.deepEqual(await pB, B_LISTE);
  kuyruk[0].coz(A_LISTE); await tik();
  const pB2 = cl.api.santraller(); await tik();
  assert.equal(kuyruk.length, 2); assert.deepEqual(await pB2, B_LISTE, "geç gelen A yanıtı B'nin kaydını ezmedi");
});

test("eski oturumun BOŞ yanıtı yeni oturuma yazılmaz (B'nin santralı varken «santral yok» görünmesin)", async () => {
  sifirla("jeton-A");
  izle(cl.api.santraller()); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  kuyruk[0].coz([]); await tik();
  const pB = cl.api.santraller(); await tik();
  assert.equal(kuyruk.length, 2); kuyruk[1].coz(B_LISTE); assert.deepEqual(await pB, B_LISTE);
});

for (const durum of [404, 422, 500]) test(`eski oturumun HATALI yanıtı (${durum}) yeni oturuma taşınmaz: teslim edilmez, olumsuz belleğe yazılmaz`, async () => {
  sifirla("jeton-A");
  const pA = izle(cl.api.finansalEtki("ORTAK", "2026-11")); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  const pB = izle(cl.api.finansalEtki("ORTAK", "2026-11")); await tik();
  assert.equal(kuyruk.length, 2, "B kendi isteğini attı");
  kuyruk[0].coz({ detail: "A'nın hatası" }, durum); await tik();
  assert.equal(pA.durum, "bekliyor"); assert.equal(pB.durum, "bekliyor", "A'nın hatası B'ye teslim edilmedi");
  kuyruk[1].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 2222 } }); await tik();
  assert.equal(pB.durum, "tamam"); assert.equal((pB.veri as any).toplam.tutar_tl, 2222);
});

test("eski oturumun ağ hatası yeni oturuma taşınmaz", async () => {
  sifirla("jeton-A");
  const pA = izle(cl.api.santraller()); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  kuyruk[0].dus(); await tik();
  assert.equal(pA.durum, "bekliyor");
  const pB = cl.api.santraller(); await tik(); kuyruk[1].coz(B_LISTE); assert.deepEqual(await pB, B_LISTE);
});

test("eski oturumun 401'i yeni oturumu DÜŞÜRMEZ (GET ve yazma yolu)", async () => {
  sifirla("jeton-A"); dusus = 0;
  izle(cl.api.santraller()); const w = izle(cl.api.tarifeAyarla("A-1111", null)); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B"); depo.set("pvq_plant", "B-2222");
  for (const k of kuyruk) k.coz({ detail: "süresi doldu" }, 401); await tik();
  assert.equal(dusus, 0, "oturumDusunce çağrılmadı"); assert.equal(depo.get("pvq_token"), "jeton-B"); assert.equal(depo.get("pvq_plant"), "B-2222");
  assert.equal(w.durum, "bekliyor");
});

test("aynı oturumun 401'i eskisi gibi girişe düşürür (GET ve yazma yolu)", async () => {
  sifirla("jeton-A"); dusus = 0;
  izle(cl.api.santraller()); await tik(); kuyruk[0].coz({}, 401); await tik();
  assert.equal(dusus, 1); assert.equal(depo.get("pvq_token"), undefined);
  depo.set("pvq_token", "jeton-A2"); dusus = 0;
  izle(cl.api.tarifeAyarla("A-1111", null)); await tik(); kuyruk.at(-1)!.coz({}, 401); await tik();
  assert.equal(dusus, 1); assert.equal(depo.get("pvq_token"), undefined);
});

test("eski isteğin finally temizliği yeni oturumun uçuş kaydını silmez (üçüncü istek yok)", async () => {
  sifirla("jeton-A");
  izle(cl.api.santraller()); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  const b1 = cl.api.santraller(); await tik(); assert.equal(kuyruk.length, 2);
  kuyruk[0].dus(); await tik();                                 // eski istek hatayla bitti → finally çalışır
  const b2 = cl.api.santraller(); await tik();
  assert.equal(kuyruk.length, 2, "B'nin ikinci okuması B'nin uçuşuna katıldı");
  kuyruk[1].coz(B_LISTE); assert.deepEqual(await b1, B_LISTE); assert.deepEqual(await b2, B_LISTE);
});

test("aynı oturum ve bağlamdaki eşdeğer okumalar TEK istekte kalır; yanıt bellekten döner", async () => {
  sifirla("jeton-A");
  const a = cl.api.santraller(); const b = cl.api.santraller(); const c = cl.api.finansalEtki("A-1111", "2026-11"); const d = cl.api.finansalEtki("A-1111", "2026-11"); await tik();
  assert.equal(kuyruk.length, 2, "iki farklı yol → iki istek; eşdeğer okumalar birleşti");
  kuyruk[0].coz(A_LISTE); kuyruk[1].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 1 } });
  assert.deepEqual(await a, A_LISTE); assert.deepEqual(await b, A_LISTE); assert.equal(await c, await d);
  await cl.api.santraller(); await tik(); assert.equal(kuyruk.length, 2, "bellekten");
});

test("çıkış: jeton, görüntüleme işareti, santral ve portföy seçimi silinir; oturum-kapandı kanalı bir kez yayar", () => {
  sifirla("jeton-A"); depo.set("pvq_plant", "A-1111"); depo.set("pvq_portfoy", "A-PF"); depo.set("pvq_temsil", "{}"); depo.set("pvq_tema", "koyu");
  let n = 0; const birak = cl.oturumKapaninca(() => { n++; });
  cl.cikis();
  for (const k of ["pvq_token", "pvq_plant", "pvq_portfoy", "pvq_temsil"]) assert.equal(depo.get(k), undefined, k);
  assert.equal(depo.get("pvq_tema"), "koyu", "cihaz tercihi (tema) oturuma bağlı değildir, kalır");
  assert.equal(n, 1); birak(); cl.cikis(); assert.equal(n, 1, "dinleyici bırakıldı");
});

test("A→B→A: her oturum kendi listesini ağdan alır; aradaki oturumların geç yanıtları hiçbirine yazılmaz", async () => {
  sifirla("jeton-A");
  const a1 = cl.api.santraller(); await tik(); kuyruk[0].coz(A_LISTE); assert.deepEqual(await a1, A_LISTE);
  const aGec = izle(cl.api.finansalEtki("ORTAK", "2026-11")); await tik();          // A'nın yavaş isteği (kuyruk[1])
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  const b1 = cl.api.santraller(); await tik(); const bGec = izle(cl.api.finansalEtki("ORTAK", "2026-11")); await tik();   // kuyruk[2], kuyruk[3]
  kuyruk[2].coz(B_LISTE); assert.deepEqual(await b1, B_LISTE);
  cl.cikis(); depo.set("pvq_token", "jeton-A-yeni");
  const a2 = cl.api.santraller(); await tik(); assert.equal(kuyruk.length, 5, "A yeniden girince liste bellekten DEĞİL ağdan"); assert.equal(kuyruk[4].jeton, "jeton-A-yeni");
  const a3 = izle(cl.api.finansalEtki("ORTAK", "2026-11")); await tik(); assert.equal(kuyruk.length, 6);
  kuyruk[3].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 2222 } }); kuyruk[1].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 1111 } }); await tik();   // B'nin ve ESKİ A oturumunun geç yanıtları
  assert.equal(aGec.durum, "bekliyor"); assert.equal(bGec.durum, "bekliyor"); assert.equal(a3.durum, "bekliyor", "eski oturumların yanıtı yeni A oturumuna da yazılmaz");
  kuyruk[4].coz(A_LISTE); kuyruk[5].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 1234 } }); await tik();
  assert.deepEqual(await a2, A_LISTE); assert.equal((a3.veri as any).toplam.tutar_tl, 1234);
});

test("çıkış yapılmadan başka jetonla giriş de oturum sınırıdır", async () => {
  sifirla("jeton-A");
  const a = cl.api.santraller(); await tik(); kuyruk[0].coz(A_LISTE); await a;
  const aGec = izle(cl.api.finansalEtki("ORTAK", "2026-11")); await tik();
  const g = cl.giris("b@ornek.test", "x"); await tik(); kuyruk.at(-1)!.coz({ token: "jeton-B" }); assert.equal(await g, "ok");
  const b = cl.api.santraller(); await tik(); assert.equal(kuyruk.at(-1)!.jeton, "jeton-B", "A'nın bellekteki listesi B'ye verilmedi");
  kuyruk[1].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 1111 } }); await tik(); assert.equal(aGec.durum, "bekliyor");
  kuyruk.at(-1)!.coz(B_LISTE); assert.deepEqual(await b, B_LISTE);
});

test("kayan oturum yenilemesi: eski oturumun geç yenileme yanıtı yeni oturumun jetonunu EZMEZ; aynı oturumda yenileme çalışır", async () => {
  sifirla("jeton-A");
  const y = cl.api.oturumYenile(); await tik();
  cl.cikis(); depo.set("pvq_token", "jeton-B");
  kuyruk[0].coz({ token: "jeton-A-yenilenmis", role: "yonetici", firma: "A Enerji", email: "a@ornek.test" });
  assert.equal(await y, null, "eski kullanıcının kimliği kabuğa verilmez"); assert.equal(depo.get("pvq_token"), "jeton-B");
  const y2 = cl.api.oturumYenile(); await tik(); kuyruk.at(-1)!.coz({ token: "jeton-B2", role: "yonetici", firma: "B Enerji", email: "b@ornek.test" });
  assert.equal((await y2)?.firma, "B Enerji"); assert.equal(depo.get("pvq_token"), "jeton-B2");
  // aynı oturumda yenilemeden ÖNCE atılmış yazmanın 401'i (jeton-B ile) eskisi gibi girişe düşürür
  dusus = 0; depo.set("pvq_token", "jeton-B2");
  sifirla("jeton-C"); const w = izle(cl.api.tarifeAyarla("C-1", null)); await tik();
  const y3 = cl.api.oturumYenile(); await tik(); kuyruk.at(-1)!.coz({ token: "jeton-C2", role: "yonetici", firma: "C", email: "c@ornek.test" }); await y3;
  dusus = 0; kuyruk[0].coz({}, 401); await tik();
  assert.equal(dusus, 1, "aynı oturumun eski jetonuyla dönen 401 girişe düşürür"); assert.equal(w.durum, "bekliyor");
});

test("F-13: ayar kaydından ÖNCE başlamış GET sonradan dönse bile eski tutar belleğe yazılmaz; kayıttan sonraki okuma eski isteğe katılmaz", async () => {
  // (a) yeni okuma, eski yanıt GELDİKTEN SONRA
  sifirla("jeton-A");
  const g1 = cl.api.finansalEtki("A-1111", "2026-11"); await tik();
  const w = cl.api.tarifeAyarla("A-1111", null); await tik(); kuyruk[1].coz({ tarife: null }); await w;
  kuyruk[0].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 100 } }); assert.equal((await g1 as any).toplam.tutar_tl, 100, "isteği atan çağrı kendi yanıtını alır");
  const g2 = cl.api.finansalEtki("A-1111", "2026-11"); await tik();
  assert.equal(kuyruk.length, 3, "eski tutar bellekten dönmedi: yeni istek"); kuyruk[2].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 300 } });
  assert.equal((await g2 as any).toplam.tutar_tl, 300);
  assert.equal((await cl.api.finansalEtki("A-1111", "2026-11") as any).toplam.tutar_tl, 300); assert.equal(kuyruk.length, 3);
  // (b) yeni okuma, eski yanıt GELMEDEN ÖNCE
  sifirla("jeton-A");
  const h1 = cl.api.finansalEtki("A-1111", "2026-11"); await tik();
  const w2 = cl.api.tarifeAyarla("A-1111", null); await tik(); kuyruk[1].coz({ tarife: null }); await w2;
  const h2 = cl.api.finansalEtki("A-1111", "2026-11"); await tik();
  assert.equal(kuyruk.length, 3, "kayıttan sonraki okuma eski bekleyen isteğe katılmadı");
  kuyruk[2].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 300 } }); assert.equal((await h2 as any).toplam.tutar_tl, 300);
  kuyruk[0].coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 100 } }); await h1; await tik();                    // ters sıra: eski yanıt en son
  assert.equal((await cl.api.finansalEtki("A-1111", "2026-11") as any).toplam.tutar_tl, 300, "geç gelen eski tutar yeni kaydın üzerine yazmadı");
  assert.equal(kuyruk.length, 3);
});

test("kaynak sabitleri: App oturum kapanınca seçimi, listeyi ve adresteki santralı sıfırlar; finans hata durumu bağlama bağlı", () => {
  const a = oku("App.tsx");
  assert.match(a, /useEffect\(\(\) => oturumKapaninca\(\(\) => \{\n\s*setPlantId\(""\); setSantraller\(\[\]\); setListeHazir\(false\);/);
  assert.match(a, /history\.replaceState\(history\.state, "", window\.location\.hash\.split\("\/"\)\[0\]\);/);
  assert.match(a, /\{listeHazir && !plantId && !SANTRALSIZ\.includes\(sayfa\) && <SantralYok \/>\}/, "liste gelmeden «santral eklenmedi» denmez");
  assert.match(oku("features/sayfalar/FinansalEtki.tsx"), /const o = anahtarRef\.current !== anahtar \? undefined : oHam === null \? null : donemUyumlu\(oHam, kod\);/);
  assert.match(oku("shell/Kabuk.tsx"), /const kapat = \(\) => \{ cikis\(\); setT\(null\); window\.location\.href = "\/"; \};/, "görüntülemeyi kapatmak tam çıkıştır");
  const c = oku("api/client.ts");
  assert.equal((c.match(/cikis\(\); oturumDusunce\?\.\(\);/g) ?? []).length, 2, "401 düşüşü yalnız iki yerde: oturum denetimli GET ve oturumDustu");
  assert.match(c, /soz\.finally\(\(\) => \{ if \(ucustakiler\.get\(yol\) === soz\) ucustakiler\.delete\(yol\); \}\)/);
});
