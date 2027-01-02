/** T4.6 D4 (AS-1) — iki ayrı kişi şartı ekranda: tek yönetici kendi kaydını onaylayamadığında NEDEN ve YAPILACAK İŞ görünür; iç kural kodu ve
 *  ekip terimi ekrana çıkmaz. Şartın kendisi sunucuda ve veritabanında zorlanır (tests/test_db_t46_d_portfoy_gorunurluk.py); burada yalnız metin. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { kararHataMetni } = await import("../../src/lib/portfoyMetin.ts");
const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const hata = (mesaj: string, durum?: number) => Object.assign(new Error(mesaj), durum == null ? {} : { durum });
// Sunucunun gerçek gerekçeleri (portfoy_varlik_service._karar ve API ön denetimi)
const DORT_GOZ = "dört göz: kaydı açan kişi onaylayamaz ya da reddedemez; başka bir yönetici karar vermeli (D-8)";
const GERI_CEKME = "bekleyen kaydı yalnız açan kişi geri çekebilir (D-8)";

test("D4: kaydı açan yönetici onaylamaya çalışınca neden ve yapılacak iş söylenir", () => {
  const m = kararHataMetni(hata(DORT_GOZ, 403));
  assert.match(m, /kaydı açan kişi kendi kaydını onaylayamaz ya da reddedemez/, "neden");
  assert.match(m, /Kararı başka bir yönetici vermeli/, "yapılacak iş");
  assert.match(m, /onay bekler/); assert.match(m, /varsayımsal olarak gösterilir/, "bekleyen kaydın sonucu");
  assert.match(m, /geri çekebilirsiniz/, "açan kişinin elindeki seçenek");
  assert.doesNotMatch(m, /D-8|dört göz|403/, "iç kural kodu, ekip terimi ve durum kodu ekranda yok");
});

test("D4: öteki karar hataları ayrışır; bilinmeyen hata sunucu metniyle, kod eki olmadan", () => {
  assert.match(kararHataMetni(hata(GERI_CEKME, 403)), /yalnız açan kişi geri çekebilir\. Yöneticiyseniz kaydı onaylayabilir ya da reddedebilirsiniz\./);
  assert.match(kararHataMetni(hata("onay ve ret için admin gerekli", 403)), /Onay ve ret yalnız yönetici rolündedir/);
  assert.match(kararHataMetni(hata("onay ve ret için admin rolü gerekli (dört göz, D-8)", 403)), /Onay ve ret yalnız yönetici rolündedir/);
  // YH-012 (27.12.2026): rol iletisi artık rolün ekrandaki adıyla gelir; eski («admin gerekli») ve yeni metin aynı cümleye çevrilir (sürüm geçişinde ikisi de görülebilir)
  for (const m of ["admin gerekli", "editor/admin gerekli", "bu işlem için Yönetici rolü gerekir", "bu işlem için Editör ya da Yönetici rolü gerekir",
    "onay ve ret için Yönetici rolü gerekir"])   // YH-033 (28.12.2026): portföy karar uçlarının yeni iletisi
    assert.match(kararHataMetni(hata(m, 403)), /Onay ve ret yalnız yönetici rolündedir/, m);
  assert.equal(kararHataMetni(hata("kayıt zaten «onaylandi»; yalnız bekleyen kayıt karara bağlanır, son durum değişmez (D-8)", 409)), "Kayıt artık onay beklemiyor.");
  assert.equal(kararHataMetni(hata("403 /v1/sozlesmeler/x/karar")), "Bu işlem için yetkiniz yok; onay ve ret yöneticinin, geri çekme kaydı açanındır.", "gövdesiz 403 (eski davranış)");
  assert.equal(kararHataMetni(hata("görüntüleme oturumu salt okunur", 403)), "Bu işlem için yetkiniz yok; onay ve ret yöneticinin, geri çekme kaydı açanındır.");
  assert.equal(kararHataMetni(hata("üyelik bulunamadı", 404)), "üyelik bulunamadı");
  assert.equal(kararHataMetni(hata("karar onaylandi|reddedildi|geri_cekildi olmalı (D-8)", 422)), "karar onaylandi|reddedildi|geri_cekildi olmalı");
  assert.equal(kararHataMetni(hata("")), "İşlem yapılamadı.");
  for (const x of [DORT_GOZ, GERI_CEKME, "onay ve ret için admin gerekli"]) assert.doesNotMatch(kararHataMetni(hata(x, 403)), /\(D-\d+\)/);
});

test("D4: görünüm aynı metni kullanır; kendi kaydını onaylama için istisna düğmesi yok", () => {
  const v = readFileSync(kok + "features/sayfalar/portfoy/UyelikSozlesme.tsx", "utf8");
  assert.match(v, /const hataMetni = kararHataMetni;/);
  assert.match(v, /\(e\) => setMesaj\(hataMetni\(e\)\)/, "karar hatası şeritte gösterilir");
  assert.match(v, /kaydı açan yönetici kendi kaydını onaylayamaz, kararı başka bir yönetici verir\./);
  assert.match(v, /Bekleyen kayıtla dağılım sözleşmeye dayalı sayılmaz, varsayımsal olarak gösterilir\./);
  assert.doesNotMatch(v, /kendi(m|niz)? onayla|zorla onayla|tek başına onayla/i);
  assert.match(v, /\{yonetici && <><button type="button" className="dugme" onClick=\{\(\) => karar\(p, "onaylandi"\)\}>Onayla<\/button>/, "onay düğmesi yalnız yönetici rolünde; kişi denetimi sunucuda");
});
