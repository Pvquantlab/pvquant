/** K5 (18.12.2026, §70 F6) — paylaşım seçimi, onay ve gövde: 16 senaryo (saf yardımcılar, iki sentetik santral; ağ yok, gerçek paylaşım yok). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { abonelikNotu, basariMetni, dogrula, etkinSantral, formGorunur, globalSantralOku, imza, iptalEdilebilir, istekGovdesi, ozet, type PaylasimFormu } from "../../src/lib/paylasimSecim.ts";

const A = { id: "s-format", ad: "Format Lab" }, B = { id: "s-karapinar", ad: "Karapınar RT-2579" };
const LISTE = [A, B];   // API sırası: Format Lab önce (eski formun yedeği)
const ETIKET = (d: string) => ({ "tahmin:oku": "tahmin", "karne:oku": "karne", "gerceklesen:oku": "gerçekleşen özeti" } as Record<string, string>)[d] ?? d;
const BUGUN = "2026-12-18";
const form = (p: Partial<PaylasimFormu> = {}): PaylasimFormu => ({ santral: "", eposta: "ortak@karsi.test", izinler: ["tahmin:oku"], bitis: "", takmaAd: "", ...p });

test("1 global A, liste A+B → etkin A (global)", () => { const e = etkinSantral("", A.id, LISTE); assert.equal(e.id, A.id); assert.equal(e.kaynak, "global"); });
test("2 global B (kayıttaki durum), liste A+B → etkin B; ilk öğe A'ya düşülmez", () => { const e = etkinSantral("", B.id, LISTE); assert.equal(e.id, B.id); assert.equal(e.ad, "Karapınar RT-2579"); assert.notEqual(e.id, LISTE[0].id); });
test("3 seçili santral yok → «yok», gönderilemez", () => { const e = etkinSantral("", "", LISTE); assert.equal(e.kaynak, "yok"); assert.match(dogrula(form(), e, BUGUN).join(";"), /santral seçin/); });
test("4 liste yükleniyor (null) → yok + «yükleniyor», gönderilemez", () => { const e = etkinSantral("", B.id, null); assert.equal(e.kaynak, "yok"); assert.match(e.neden!, /yükleniyor/); assert.ok(dogrula(form(), e, BUGUN).length > 0); });
test("5 seçili/global santral listede yok → yok (sessiz yedek yok)", () => { const e = etkinSantral("", "s-yok", LISTE); assert.equal(e.kaynak, "yok"); assert.match(e.neden!, /listede yok/); assert.equal(etkinSantral("s-yok", B.id, LISTE).id, B.id, "açık seçim geçersizse global santrala döner"); });
test("6 kullanıcı başka santral seçer → açık seçim globali ezer", () => { const e = etkinSantral(A.id, B.id, LISTE); assert.equal(e.id, A.id); assert.equal(e.kaynak, "secim"); });
test("7 düzenleme sırasında global değişir → açık seçim yoksa etkin santral ve imza değişir", () => {
  const f = form(); const i1 = imza(f, etkinSantral("", A.id, LISTE)), i2 = imza(f, etkinSantral("", B.id, LISTE));
  assert.notEqual(i1, i2); assert.equal(imza(f, etkinSantral(A.id, B.id, LISTE)), i1, "açık seçim korunur");
  assert.equal(globalSantralOku("#paylasim/s-karapinar", "s-format"), "s-karapinar"); assert.equal(globalSantralOku("#paylasim", "s-format"), "s-format"); assert.equal(globalSantralOku("", null), "");
});
test("8 bayat onay: onaydan sonra alan değişirse gövde üretilmez", () => {
  const e = etkinSantral("", B.id, LISTE); const onay = imza(form(), e);
  assert.ok(istekGovdesi(form(), e, onay)); assert.equal(istekGovdesi(form({ izinler: ["tahmin:oku", "karne:oku"] }), e, onay), null);
  assert.equal(istekGovdesi(form(), etkinSantral("", A.id, LISTE), onay), null, "santral değişti → bayat");
  assert.equal(istekGovdesi(form({ eposta: "  Ortak@Karsi.test " }), e, onay)?.hedef_eposta, "Ortak@Karsi.test", "boşluk/büyük-küçük imzayı bozmaz");
});
test("9 geçersiz alıcı", () => { const e = etkinSantral("", B.id, LISTE); for (const x of ["", "ortak", "ortak@", "@karsi.test", "a b@c.d"]) assert.match(dogrula(form({ eposta: x }), e, BUGUN).join(";"), /e-posta adresi geçersiz/, x); });
test("10 kapsam boş", () => { assert.match(dogrula(form({ izinler: [] }), etkinSantral("", B.id, LISTE), BUGUN).join(";"), /en az bir kapsam/); });
test("11 geçmiş / geçersiz bitiş; bugün ve ileri tarih geçerli", () => {
  const e = etkinSantral("", B.id, LISTE);
  assert.match(dogrula(form({ bitis: "2026-12-17" }), e, BUGUN).join(";"), /geçmişte/); assert.match(dogrula(form({ bitis: "2026-13-40" }), e, BUGUN).join(";"), /geçersiz/);
  assert.deepEqual(dogrula(form({ bitis: BUGUN }), e, BUGUN), []); assert.deepEqual(dogrula(form({ bitis: "2027-01-31" }), e, BUGUN), []);
});
test("12 çift gönderim: aynı onay imzası ikinci kez gövde üretir ama UI kilidi (gonderiliyor) ve onayın sıfırlanması tekrarı keser — yardımcı deterministik", () => {
  const e = etkinSantral("", B.id, LISTE); const o = imza(form(), e);
  assert.deepEqual(istekGovdesi(form(), e, o), istekGovdesi(form(), e, o));   // aynı girdi aynı gövde; tekrar kararı UI'da (gonderiliyor + onay=null)
});
test("13 kısıtlı abonelik: uyarı kipi açıklar, engellemez; zorla kipi engeller (politika değişmez)", () => {
  const a = { plan: { baslik: "Pilot" }, zorlama: "uyari" as const, moduller: { paylasim: { ad: "Kuruluşlar arası paylaşım", dahil: false } } };
  const n1 = abonelikNotu(a)!; assert.equal(n1.engel, false); assert.match(n1.metin, /uyarı kipinde işlem yapılır ve .*denetim kaydına/);
  const n2 = abonelikNotu({ ...a, zorlama: "zorla" })!; assert.equal(n2.engel, true); assert.match(n2.metin, /sunucu bu paylaşımı reddeder/);
  assert.equal(abonelikNotu({ ...a, moduller: { paylasim: { ad: "x", dahil: true } } }), null); assert.equal(abonelikNotu(null), null);
});
test("14 yetkisiz kullanıcı: form yalnız yönetici (sunucu yonetici_yetkisi 403 ile aynı kural)", () => { assert.equal(formGorunur("admin"), true); for (const r of ["editor", "viewer", ""]) assert.equal(formGorunur(r), false, r); });
test("15 iptal: yalnız yönetici ve etkin paylaşım (DELETE yonetici_yetkisi + kaynak_tenant; UI değişmedi)", () => {
  assert.equal(iptalEdilebilir({ aktif: true, iptal: false }, "admin"), true); assert.equal(iptalEdilebilir({ aktif: false, iptal: false }, "admin"), false);
  assert.equal(iptalEdilebilir({ aktif: true, iptal: true }, "admin"), false); assert.equal(iptalEdilebilir({ aktif: true, iptal: false }, "editor"), false);
});
test("16 gönderilen gövde = onaylanan özet (santral adı/kimliği, alıcı, kapsam, bitiş, takma ad); iç kimlik özet metninde yok", () => {
  const f = form({ izinler: ["karne:oku", "tahmin:oku"], bitis: "2027-01-31", takmaAd: " GES-A " }); const e = etkinSantral("", B.id, LISTE);
  const oz = ozet(f, e, ETIKET); const g = istekGovdesi(f, e, imza(f, e))!;
  assert.equal(oz.santral, "Karapınar RT-2579"); assert.equal(g.plant_id, B.id); assert.doesNotMatch(JSON.stringify(oz), /s-karapinar/);
  assert.deepEqual(oz.kapsam, ["karne", "tahmin"]); assert.deepEqual(g.izinler, ["karne:oku", "tahmin:oku"]);
  assert.match(oz.bitis, /31 Ocak 2027 \(o gün dâhil\)/); assert.equal(g.bitis, "2027-01-31"); assert.equal(g.takma_ad, "GES-A"); assert.match(oz.takmaAd, /«GES-A»/);
  assert.match(ozet(form(), e, ETIKET).bitis, /^süresiz — siz Paylaşım sayfasından iptal edene kadar/);   // arka uç: bitis None → iptal edilene dek aktif
  assert.equal(basariMetni(oz, "Karşı Kuruluş"), "Paylaşım kuruldu: Karapınar RT-2579 · karne, tahmin → Karşı Kuruluş (ortak@karsi.test); bitiş: 31 Ocak 2027 (o gün dâhil).");
});
