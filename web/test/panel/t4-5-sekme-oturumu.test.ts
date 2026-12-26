// T4.5 (D07-03, D07-04) — aynı tarayıcı profilinde BAŞKA SEKMENİN oturumu değiştirmesi. GERÇEK src/api/client.ts modülü; sahte fetch + sahte
// localStorage (tarayıcı DEĞİL). «Öteki sekme» ortak depoyu doğrudan değiştirir; tarayıcı olayları (storage, odak, görünürlük, pageshow) modülün
// kaydettiği dinleyicilere elle verilir. İki sentetik kuruluş (A, B); jetonlar imzasız sentetik JWT'dir. Gerçek App + iki jsdom penceresiyle yapılan
// uçtan uca senaryolar depo dışındadır (teslim: kanit/A/jsdom); gerçek tarayıcı senaryosu 03_Fable_Devir.md içindedir.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./t4-4-yukleyici.mjs", import.meta.url);

const depo = new Map<string, string>();
(globalThis as any).localStorage = { getItem: (k: string) => depo.get(k) ?? null, setItem: (k: string, v: string) => void depo.set(k, String(v)), removeItem: (k: string) => void depo.delete(k) };
const pencereDinleyen = new Map<string, ((e: any) => void)[]>(); const belgeDinleyen = new Map<string, ((e: any) => void)[]>();
const ekle = (m: Map<string, ((e: any) => void)[]>) => (ad: string, f: (e: any) => void) => { m.set(ad, [...(m.get(ad) ?? []), f]); };
(globalThis as any).window = { setTimeout, clearTimeout, location: { hash: "" }, addEventListener: ekle(pencereDinleyen), removeEventListener() {} };
let gorunurluk = "visible";
(globalThis as any).document = { get visibilityState() { return gorunurluk; }, addEventListener: ekle(belgeDinleyen), removeEventListener() {} };
const pencereOlayi = (ad: string, e: any = {}) => { for (const f of pencereDinleyen.get(ad) ?? []) f(e); };
const belgeOlayi = (ad: string) => { for (const f of belgeDinleyen.get(ad) ?? []) f({}); };
type Bekleyen = { yol: string; yontem: string; jeton: string | null; coz: (govde: unknown, durum?: number) => void; dus: () => void };
const kuyruk: Bekleyen[] = [];
(globalThis as any).fetch = (url: string, init?: any) => new Promise((res, rej) => {
  const jeton = (init?.headers?.Authorization ?? "").replace("Bearer ", "") || null;
  kuyruk.push({ yol: String(url), yontem: String(init?.method ?? "GET"), jeton,
    coz: (govde, durum = 200) => res({ ok: durum < 400, status: durum, json: async () => { if (govde === undefined) throw new Error("gövde yok"); return govde; }, headers: { get: () => null } }),
    dus: () => rej(new TypeError("ağ hatası")) });
});
const cl = await import("../../src/api/client.ts");
const b64 = (o: unknown) => Buffer.from(JSON.stringify(o)).toString("base64url");
/** Sentetik jeton: `n` aynı kimliğin yenilenmiş jetonunu ayırır (exp farkı). */
const jeton = (sub: string, kiraci: string, n = 0, ek: Record<string, unknown> = {}) => `${b64({ alg: "HS256" })}.${b64({ sub, tenant_id: kiraci, role: "admin", sv: 1, exp: 2000000000 + n, ...ek })}.imza${n}`;
const A = jeton("uA", "kA"), A2 = jeton("uA", "kA", 1), B = jeton("uB", "kB"), TEMSIL_B = jeton("pAktor", "kB", 0, { temsil: "pAktor", role: "viewer" });
const A_LISTE = [{ id: "A-1111", name: "Alfa GES", capacity_kwp: 1111, tz: "Europe/Istanbul" }];
const B_LISTE = [{ id: "B-2222", name: "Beta GES", capacity_kwp: 2222, tz: "Europe/Istanbul" }];
const tik = async (n = 3) => { for (let i = 0; i < n; i++) await new Promise((r) => setTimeout(r, 0)); };
const izle = <T,>(p: Promise<T>) => { const s: { durum: string; veri?: T; hata?: unknown } = { durum: "bekliyor" }; p.then((v) => { s.durum = "tamam"; s.veri = v; }, (h) => { s.durum = "hata"; s.hata = h; }); return s; };
let dusus = 0; cl.oturumDusunce_kaydet(() => { dusus++; });
/** Bu sekmede A oturumu: çıkış → depoya A jetonu → ilk istekle sekme oturumu devralır (liste bellekte). */
async function aOturumu() {
  cl.cikis(); cl.oturumGecisiBitti(); kuyruk.length = 0; depo.clear(); dusus = 0; gorunurluk = "visible";
  depo.set("pvq_token", A); depo.set("pvq_plant", "A-1111");
  const p = cl.api.santraller(); await tik(); kuyruk[0].coz(A_LISTE); assert.deepEqual(await p, A_LISTE);
}
/** Öteki sekme: çıkış + B girişi (ortak depo değişir; bu sekmeye haber gelmez). */
const otekiSekmedeB = (j = B) => { depo.delete("pvq_token"); depo.delete("pvq_plant"); depo.delete("pvq_portfoy"); depo.delete("pvq_temsil"); depo.set("pvq_token", j); depo.set("pvq_plant", "B-2222"); };
const oku = (yol: string) => readFileSync(new URL("../../src/" + yol, import.meta.url), "utf8");

test("gerçek ağ kipi; sekme kimliği doğrulamasının tetikleyicileri kayıtlı (storage, odak, pageshow, geçmiş, görünürlük, uyanış)", () => {
  assert.equal(cl.ornekKip, false);
  for (const ad of ["storage", "focus", "pageshow", "popstate"]) assert.ok((pencereDinleyen.get(ad) ?? []).length >= 1, `window ${ad}`);
  for (const ad of ["visibilitychange", "resume"]) assert.ok((belgeDinleyen.get(ad) ?? []).length >= 1, `document ${ad}`);
});

test("kimlik = kullanıcı + kuruluş + görüntüleme işareti: yenilenmiş jeton AYNI kimlik; başka kullanıcı, başka kuruluş ve görüntüleme jetonu FARKLI", () => {
  assert.equal(cl.jetonKimligi(A), cl.jetonKimligi(A2), "aynı hesabın yeni jetonu kullanıcı değişimi değildir");
  assert.notEqual(cl.jetonKimligi(A), cl.jetonKimligi(B));
  assert.notEqual(cl.jetonKimligi(jeton("uA", "kA")), cl.jetonKimligi(jeton("uA", "kB")), "aynı kullanıcı kimliği, başka kuruluş");
  assert.notEqual(cl.jetonKimligi(B), cl.jetonKimligi(TEMSIL_B), "görüntüleme (temsil) oturumu ayrı kimliktir");
  assert.equal(cl.jetonKimligi(null), null);
  assert.notEqual(cl.jetonKimligi("cozulemez-1"), cl.jetonKimligi("cozulemez-2"), "gövdesi okunamayan jeton: her değişim kullanıcı değişimi sayılır");
});

for (const [ad, tetik] of [
  ["storage olayı (pvq_token)", () => pencereOlayi("storage", { key: "pvq_token" })],
  ["storage olayı (depo temizlendi: key null)", () => pencereOlayi("storage", { key: null })],
  ["odak", () => pencereOlayi("focus")],
  ["geçmişten dönüş (pageshow)", () => pencereOlayi("pageshow", { persisted: true })],
  ["geri / ileri (popstate)", () => pencereOlayi("popstate")],
  ["görünür olma (visibilitychange)", () => belgeOlayi("visibilitychange")],
  ["uyanış (resume)", () => belgeOlayi("resume")],
] as const) test(`öteki sekmede B girişi → ${ad}: sekme YERELDE kapanır ve bildirir; ortak anahtarlar (B'nin jetonu ve seçimi) silinmez`, async () => {
  await aOturumu();
  const olaylar: string[] = []; const b1 = cl.oturumDegisince((v) => olaylar.push(`degisti:${v}`)); const b2 = cl.oturumKapaninca(() => olaylar.push("kapandi"));
  const yolda = izle(cl.api.finansalEtki("A-1111", "2026-11")); await tik();          // A'nın yoldaki isteği
  otekiSekmedeB();
  tetik();
  assert.deepEqual(olaylar, ["kapandi", "degisti:true"], "önce eski oturum kapandı (seçim / liste sıfırlanır), sonra değişim bildirildi (depoda oturum var)");
  assert.equal(depo.get("pvq_token"), B); assert.equal(depo.get("pvq_plant"), "B-2222");
  kuyruk.at(-1)!.coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 1111 } }); await tik();
  assert.equal(yolda.durum, "bekliyor", "A'nın geç yanıtı teslim edilmedi");
  cl.oturumGecisiBitti();
  const n = kuyruk.length; const p = cl.api.santraller(); await tik();
  assert.equal(kuyruk.length, n + 1, "A'nın bellekteki listesi B'ye verilmedi: ağa çıktı"); assert.equal(kuyruk.at(-1)!.jeton, B);
  kuyruk.at(-1)!.coz(B_LISTE); assert.deepEqual(await p, B_LISTE);
  tetik(); assert.deepEqual(olaylar, ["kapandi", "degisti:true"], "aynı oturumda yinelenen olay yeni bildirim üretmez");
  assert.equal(dusus, 0, "401 düşüşü (oturumDusunce) çağrılmadı"); b1(); b2();
});

test("öteki sekmede yalnız ÇIKIŞ: bildirim «oturum yok»; sekme kimliksiz istek atmaz", async () => {
  await aOturumu();
  const olaylar: boolean[] = []; const birak = cl.oturumDegisince((v) => olaylar.push(v));
  depo.delete("pvq_token"); depo.delete("pvq_plant");
  pencereOlayi("storage", { key: "pvq_token" });
  assert.deepEqual(olaylar, [false]);
  const n = kuyruk.length; const p = izle(cl.api.santraller()); await tik();
  assert.equal(kuyruk.length, n, "geçiş bitene dek (eski görünüm sökülene dek) istek atılmaz"); assert.equal(p.durum, "bekliyor");
  cl.oturumGecisiBitti(); birak();
});

test("storage olayı başka anahtar içinse (tema, menü) doğrulama yapılmaz; gizli sekmenin visibilitychange'i de tetiklemez", async () => {
  await aOturumu();
  let n = 0; const birak = cl.oturumDegisince(() => { n++; });
  otekiSekmedeB();
  pencereOlayi("storage", { key: "pvq_tema" }); assert.equal(n, 0);
  gorunurluk = "hidden"; belgeOlayi("visibilitychange"); assert.equal(n, 0, "gizlenirken doğrulama yok");
  gorunurluk = "visible"; belgeOlayi("visibilitychange"); assert.equal(n, 1, "görünür olunca doğrulandı");
  cl.oturumGecisiBitti(); birak();
});

test("HİÇBİR olay gelmese de: eski sekmeden kayıt (yazma), okuma, dosya ve indirme isteği B'nin jetonuyla ağa ÇIKMAZ", async () => {
  await aOturumu();
  let degisti = 0; const birak = cl.oturumDegisince(() => { degisti++; });
  otekiSekmedeB();
  const n = kuyruk.length;
  const w = izle(cl.api.tarifeAyarla("A-1111", null));                               // gonder (kayıt)
  const g = izle(cl.api.finansalEtki("A-1111", "2026-11"));                          // getir (okuma)
  const d = izle(cl.api.kgupIndir("A-1111"));                                        // doğrudan ağ çağrısı (indirme)
  const y = izle(cl.api.kgupBildirilenYukle("A-1111", "2026-12-22", new Blob(["x"]) as any));   // dosyalı kayıt
  await tik();
  assert.equal(kuyruk.length, n, "tek istek bile atılmadı");
  for (const s of [w, g, d, y]) assert.equal(s.durum, "bekliyor", "eski görünümün çağrısı ne veri ne hata alır");
  assert.equal(degisti, 1, "ilk çağrı değişimi fark edip bildirdi");
  assert.equal(depo.get("pvq_token"), B); assert.equal(depo.get("pvq_plant"), "B-2222");
  cl.oturumGecisiBitti(); birak();
});

test("geçiş kilidi: eski görünüm sökülene dek (oturumGecisiBitti) bu sekmeden istek ve seçim yazımı çıkmaz; sonra yeni oturumun istekleri geçer", async () => {
  await aOturumu();
  const birak = cl.oturumDegisince(() => {});
  otekiSekmedeB(); pencereOlayi("focus");
  const n = kuyruk.length;
  const eski = izle(cl.api.ozet("A-1111")); cl.secimYaz("pvq_plant", "A-1111"); await tik();   // hâlâ takılı eski bileşenin zamanlayıcısı / efekti
  assert.equal(kuyruk.length, n, "kilitliyken istek yok"); assert.equal(eski.durum, "bekliyor"); assert.equal(depo.get("pvq_plant"), "B-2222", "eski seçim ortak depoya yazılmadı");
  assert.equal(cl.oturumDogrula(), false, "kilitliyken çağıranın işi eski oturuma sayılır");
  cl.oturumGecisiBitti();
  assert.equal(cl.oturumDogrula(), true);
  const p = cl.api.santraller(); await tik(); assert.equal(kuyruk.length, n + 1); assert.equal(kuyruk.at(-1)!.jeton, B);
  kuyruk.at(-1)!.coz(B_LISTE); await p; cl.secimYaz("pvq_plant", "B-2222"); assert.equal(depo.get("pvq_plant"), "B-2222");
  birak();
});

test("görünümü yöneten dinleyici yoksa kilit kurulmaz; son dinleyici bırakılınca kilit de kalkar", async () => {
  await aOturumu();
  otekiSekmedeB(); assert.equal(cl.oturumDogrula(), false, "değişimi fark eden çağrı eski oturuma aittir");
  assert.equal(cl.oturumDogrula(), true, "dinleyici yok: kilit yok, sekme yeni oturumda");
  await aOturumu();
  const birak = cl.oturumDegisince(() => {}); otekiSekmedeB(); cl.oturumDogrula(); assert.equal(cl.oturumDogrula(), false, "kilitli");
  birak(); assert.equal(cl.oturumDogrula(), true, "kilidi açacak taraf kalmadı");
});
test("A'nın yoldaki isteği 401 ile GEÇ döner (olay gelmeden): B'nin jetonu ve seçimi silinmez, oturumDusunce çağrılmaz (GET, kayıt, dosya, indirme yolu)", async () => {
  await aOturumu();
  const istekler = [izle(cl.api.finansalEtki("A-1111", "2026-11")), izle(cl.api.tarifeAyarla("A-1111", null)), izle(cl.api.kgupIndir("A-1111")), izle(cl.api.kgupBildirilenYukle("A-1111", "2026-12-22", new Blob(["x"]) as any))];
  await tik(); const benim = kuyruk.slice(-4); assert.ok(benim.every((k) => k.jeton === A));
  otekiSekmedeB();
  for (const k of benim) k.coz({ detail: "oturum geçersiz" }, 401); await tik();
  assert.equal(depo.get("pvq_token"), B, "B'nin jetonu duruyor"); assert.equal(depo.get("pvq_plant"), "B-2222", "B'nin seçimi duruyor");
  assert.equal(dusus, 0); for (const s of istekler) assert.equal(s.durum, "bekliyor");
});

test("A'nın yoldaki isteği BAŞARIYLA geç döner (olay gelmeden): yanıt teslim edilmez, belleğe yazılmaz; ağ hatası da taşınmaz", async () => {
  await aOturumu();
  const g = izle(cl.api.finansalEtki("ORTAK", "2026-11")); const h = izle(cl.api.ozet("A-1111")); await tik(); const [k1, k2] = kuyruk.slice(-2);
  otekiSekmedeB();
  k1.coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 1111 } }); k2.dus(); await tik();
  assert.equal(g.durum, "bekliyor"); assert.equal(h.durum, "bekliyor");
  const n = kuyruk.length; const b = cl.api.finansalEtki("ORTAK", "2026-11"); await tik();
  assert.equal(kuyruk.length, n + 1, "aynı yol B için bellekten dönmedi"); assert.equal(kuyruk.at(-1)!.jeton, B);
  kuyruk.at(-1)!.coz({ donem: { kod: "2026-11" }, toplam: { tutar_tl: 2222 } }); assert.equal((await b as any).toplam.tutar_tl, 2222);
});

test("kopuştan ÖNCE atılmış kaydın yanıtı, sekme yeni oturuma geçtikten SONRA gelse de teslim edilmez ve yeni oturumun belleğini boşaltmaz", async () => {
  await aOturumu();
  const w = izle(cl.api.tarifeAyarla("A-1111", null)); await tik(); const eskiKayit = kuyruk.at(-1)!;
  otekiSekmedeB(); assert.equal(cl.oturumDogrula(), false); assert.equal(cl.oturumDogrula(), true);   // sekme B'ye geçti (dinleyici yok: kilit yok)
  const p = cl.api.santraller(); await tik(); kuyruk.at(-1)!.coz(B_LISTE); await p;
  eskiKayit.coz({ tarife: null }); await tik();
  assert.equal(w.durum, "bekliyor", "eski kaydın yanıtı teslim edilmedi");
  const n = kuyruk.length; assert.deepEqual(await cl.api.santraller(), B_LISTE); assert.equal(kuyruk.length, n, "B'nin belleği duruyor (eski yanıt boşaltmadı)");
});

test("A'nın GEÇ gelen oturum yenileme yanıtı B'nin jetonunu ezmez", async () => {
  await aOturumu();
  const y = izle(cl.api.oturumYenile()); await tik(); const istek = kuyruk.at(-1)!; assert.equal(istek.yol, "/v1/oturum/yenile");
  otekiSekmedeB();
  istek.coz({ token: A2, role: "admin", firma: "Alfa Enerji", email: "a@ornek.test" }); await tik();
  assert.equal(depo.get("pvq_token"), B); assert.equal(y.durum, "bekliyor", "eski kullanıcının kimliği kabuğa verilmez");
});

test("aynı hesabın jeton yenilemesi kullanıcı değişimi DEĞİLDİR: öteki sekme yeniledi → bildirim yok, bellek duruyor, yeni jetonla sürer; bu sekmenin yenilemesi de öyle", async () => {
  await aOturumu();
  let n = 0; const b1 = cl.oturumDegisince(() => { n++; }); const b2 = cl.oturumKapaninca(() => { n++; });
  depo.set("pvq_token", A2);                                                         // öteki sekme aynı hesabın jetonunu yeniledi
  pencereOlayi("storage", { key: "pvq_token" }); pencereOlayi("focus"); belgeOlayi("visibilitychange");
  assert.equal(n, 0, "ne kapanış ne değişim bildirimi"); assert.equal(cl.oturumDogrula(), true);
  const m = kuyruk.length; assert.deepEqual(await cl.api.santraller(), A_LISTE); assert.equal(kuyruk.length, m, "liste bellekten: yeniden istenmedi");
  const g = cl.api.ozet("A-1111").catch(() => null); await tik(); assert.equal(kuyruk.at(-1)!.jeton, A2, "yeni istek yenilenmiş jetonla"); kuyruk.at(-1)!.coz({}, 404); await g;
  const y = cl.api.oturumYenile(); await tik(); kuyruk.at(-1)!.coz({ token: jeton("uA", "kA", 2), role: "admin", firma: "Alfa Enerji", email: "a@ornek.test" });
  assert.equal((await y)?.firma, "Alfa Enerji"); assert.equal(n, 0); assert.equal(cl.oturumDogrula(), true, "kendi yenilemesinden sonra sekme hâlâ aynı oturumda");
  b1(); b2();
});

test("eski sekmede «Çıkış» (cikis): depodaki B oturumuna dokunmaz; kendi oturumunda çıkış eskisi gibi dört anahtarı siler", async () => {
  await aOturumu();
  otekiSekmedeB(); depo.set("pvq_portfoy", "B-PF"); depo.set("pvq_temsil", "{}");
  cl.cikis();
  for (const [k, v] of [["pvq_token", B], ["pvq_plant", "B-2222"], ["pvq_portfoy", "B-PF"], ["pvq_temsil", "{}"]]) assert.equal(depo.get(k), v, `${k} duruyor`);
  await aOturumu(); depo.set("pvq_portfoy", "A-PF"); depo.set("pvq_temsil", "{}"); depo.set("pvq_tema", "koyu");
  cl.cikis();
  for (const k of ["pvq_token", "pvq_plant", "pvq_portfoy", "pvq_temsil"]) assert.equal(depo.get(k), undefined, `${k} silindi`);
  assert.equal(depo.get("pvq_tema"), "koyu");
});

test("seçim yazımı (secimYaz): geçerli oturumun sekmesi yazar ve siler; eski oturumun sekmesi ne yazar ne siler", async () => {
  await aOturumu();
  cl.secimYaz("pvq_plant", "A-2222"); assert.equal(depo.get("pvq_plant"), "A-2222"); cl.secimYaz("pvq_portfoy", "A-PF"); assert.equal(depo.get("pvq_portfoy"), "A-PF");
  cl.secimYaz("pvq_portfoy", null); assert.equal(depo.get("pvq_portfoy"), undefined);
  const birak = cl.oturumDegisince(() => {});                                        // görünümü yöneten taraf (App) dinliyor: eski bileşenler sökülene dek kilit
  otekiSekmedeB(); depo.set("pvq_portfoy", "B-PF");
  cl.secimYaz("pvq_plant", "A-1111"); cl.secimYaz("pvq_portfoy", null);              // hâlâ takılı eski bileşenlerin efektleri
  assert.equal(depo.get("pvq_plant"), "B-2222"); assert.equal(depo.get("pvq_portfoy"), "B-PF");
  cl.oturumGecisiBitti(); birak();
});

test("giriş: depoda BAŞKA kimliğin oturumu duruyorsa onun seçimi ve görüntüleme işareti yeni oturuma taşınmaz; aynı kimlikte seçim korunur", async () => {
  await aOturumu(); cl.cikis(); kuyruk.length = 0;
  depo.set("pvq_token", B); depo.set("pvq_plant", "B-2222"); depo.set("pvq_portfoy", "B-PF"); depo.set("pvq_temsil", "{}");   // öteki sekmede B açık; bu sekme giriş ekranında
  const g = cl.giris("a@ornek.test", "x"); await tik(); kuyruk.at(-1)!.coz({ token: A }); assert.equal(await g, "ok");
  assert.equal(depo.get("pvq_token"), A); for (const k of ["pvq_plant", "pvq_portfoy", "pvq_temsil"]) assert.equal(depo.get(k), undefined, `${k} taşınmadı`);
  assert.equal(cl.oturumDogrula(), true, "giriş yapan sekme yeni oturumun sekmesidir (kendi girişi değişim sayılmaz)");
  depo.set("pvq_plant", "A-1111");
  const g2 = cl.giris("a@ornek.test", "x"); await tik(); kuyruk.at(-1)!.coz({ token: A2 }); assert.equal(await g2, "ok");
  assert.equal(depo.get("pvq_plant"), "A-1111", "aynı hesabın yeniden girişi seçimi silmez");
});

test("görüntüleme (temsil) kipi: başlangıcı ve bitişi açık müşteri sekmesinde kullanıcı değişimidir", async () => {
  await aOturumu();
  const olaylar: boolean[] = []; const birak = cl.oturumDegisince((v) => olaylar.push(v));
  otekiSekmedeB(TEMSIL_B); depo.set("pvq_temsil", JSON.stringify({ kiraci: "Beta", bitis: "2027-01-01T00:00:00Z" }));
  pencereOlayi("storage", { key: "pvq_token" }); cl.oturumGecisiBitti();
  assert.deepEqual(olaylar, [true], "başlangıç: sekme görüntüleme oturumuna geçer");
  depo.delete("pvq_token"); depo.delete("pvq_temsil"); depo.delete("pvq_plant");      // görüntüleme sekmesinde «Kapat»
  pencereOlayi("storage", { key: "pvq_token" }); cl.oturumGecisiBitti();
  assert.deepEqual(olaylar, [true, false], "bitiş: sekme oturumsuz kalır (giriş ekranı)");
  birak();
});

test("kaynak sabitleri: App, temsil, Portföy, Doğruluk ve KGÜP yeni korumaları kullanır", () => {
  const a = oku("App.tsx");
  assert.match(a, /useEffect\(\(\) => oturumDegisince\(\(oturumVar\) => \{/, "App başka sekmenin oturum değişimini dinler");
  assert.match(a, /if \(!ozelYol\(\)\) \{\n\s*setGirdi\(oturumVar\);\n\s*if \(!oturumVar\) \{ setGorunum\("giris"\); setGirisNo\(\(n\) => n \+ 1\); \}\n\s*\}\n\s*setPerde\(true\);/, "eski görünüm perde çizimiyle sökülür; özel yollarda panel durumu değişmez");
  assert.match(a, /if \(!perde\) return;\n\s*oturumGecisiBitti\(\); setPerde\(false\);/, "kilit perde çiziminden sonra açılır");
  assert.match(a, /else if \(perde\)\n\s*icerik = null;/);
  assert.match(a, /if \(plantId\) secimYaz\("pvq_plant", plantId\);\n\s*else if \(listeHazir\) secimYaz\("pvq_plant", null\);/, "seçim secimYaz ile; boş seçim yalnız liste geldikten sonra silinir");
  assert.doesNotMatch(a, /localStorage\.(setItem|removeItem)\("pvq_plant"/, "App ortak seçime doğrudan yazmaz");
  assert.match(a, /l\.some\(\(x\) => x\.id === mevcut\) \? mevcut : l\.some\(\(x\) => x\.id === kayitli\) \? kayitli : \(l\.length \? l\[0\]\.id : ""\)/, "seçim boşsa geçerli oturumun depodaki seçimi, yoksa ilk santral");
  assert.match(oku("features/yonetim/temsil.ts"), /localStorage\.removeItem\("pvq_plant"\); localStorage\.removeItem\("pvq_portfoy"\);\n\s*localStorage\.setItem\("pvq_token", t\.token\);/, "görüntüleme başlarken önceki seçim silinir");
  assert.match(oku("features/sayfalar/Portfoyler.tsx"), /if \(!secili\) return; secimYaz\("pvq_portfoy", secili\);/);
  const c = oku("api/client.ts");
  assert.equal((c.match(/await fetch\(/g) ?? []).length, 6, "kimliksiz ağ çağrısı yalnız: ag'nin kendisi, giriş, parola sıfırlama (2), vitrin başvurusu, doğrulama");
  assert.ok((c.match(/await ag\(/g) ?? []).length >= 27, "kimlik taşıyan bütün çağrılar ag üzerinden");
  const d = oku("features/sayfalar/Dogruluk.tsx");
  assert.match(d, /api\.karne\(p0, d0\)\.then\(\(v\) => \{ if \(acik && bagdas\(p0, d0\)\) \{ setK\(v\); setKD\("tamam"\); \} \}, \(\) => \{ if \(acik && bagdas\(p0, d0\)\) setKD\("hata"\); \}\);/, "dönem isteği bağlamlı ve durumlu");
  assert.doesNotMatch(d, /api\.karne\(plantId, donem\)\.then\(setK\);/, "korumasız dönem isteği kalmadı");
  assert.match(d, /<SaatlikDokum key=\{`\$\{plantId\}\|\$\{dz\.pencere_gun\}`\}/, "saatlik döküm santral × pencere anahtarlı");
  assert.match(d, /api\.dengesizlikGeriTest\(p0\)\.then\(\(v\) => \{ if \(bagdas\(p0\)\) setGt\(v\); \}/);
  const k = oku("features/sayfalar/Kgup.tsx");
  assert.match(k, /const surumleriYenile = \(\) => \{ const p = plantId; api\.kgupSurumler\(p\)\.then\(\(v\) => \{ if \(bagdas\(p\)\) setSurumler\(v\); \}\); \};/);
  assert.doesNotMatch(k, /\.then\(\(v\) => setKgup\(v\)\)/, "korumasız önizleme yazımı kalmadı");
  assert.doesNotMatch(k, /\.catch\(\(e\) => setKgupHata\(/, "korumasız indirme hatası yazımı kalmadı");
});
