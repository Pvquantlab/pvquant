/** P6 V2 P22 — bağımsız denetimde bulunan iki web kusuru ve 6.4 etiket rozetinin ön hesap dönemindeki sınıfı.
 *  1) Saat gösterimi sabit konumdan kesilmez. 2) İzleyici rolünde toplu dağılım isteği hiç çıkmaz. 3) Ön hesap etiketi «doğrulandı» rozetiyle çizilmez. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as p6 from "../../src/lib/p6.ts";

const KOK = dirname(fileURLToPath(import.meta.url));
const kaynak = (yol: string): string => readFileSync(join(KOK, "..", "..", "src", yol), "utf-8");

test("P22 saat gösterimi: piyasa saatiyle, etiketli; boş ya da bozuk değerde tire (boş metin değil)", () => {
  assert.equal(p6.saatYaz("2026-12-14T13:30+03:00"), "13:30 TSİ");
  assert.equal(p6.saatYaz("2026-12-14T10:30:00+00:00"), "13:30 TSİ");            // sunucu UTC gönderse de piyasa saati
  assert.equal(p6.saatYaz("2026-12-31T21:30:00+00:00"), "00:30 TSİ");            // gün sınırı
  for (const v of [null, undefined, "", "2026-13-45T99:99", "yarın"]) assert.equal(p6.saatYaz(v), "—");
  // eski gösterim: anYaz(...).slice(11) — değer yokken «—».slice(11) boş metin bırakıyordu
  assert.equal(p6.anYaz(null).slice(11), "");
  const bildirimler = kaynak("features/sayfalar/portfoy/p6/Bildirimler.tsx");
  assert.ok(bildirimler.includes("saatYaz(h.iki_saat_kala_tsi)"));
  assert.ok(!/anYaz\([^)]*\)\.slice\(/.test(bildirimler), "an metni sabit konumdan kesilmemeli");
  for (const f of ["Belge", "BildirimAyar", "Bildirimler", "Dagilim", "DisBildirim", "Erisim", "Program", "ProgramBildirilen", "Rapor", "Risk", "Toplu"])
    assert.ok(!/anYaz\([^)]*\)\.slice\(/.test(kaynak(`features/sayfalar/portfoy/p6/${f}.tsx`)), `${f}: an metni sabit konumdan kesilmemeli`);
});

test("P22 dağılım: izleyici rolünde toplu görünüm isteği çıkmaz; ön hesap etiketi doğrulandı rozetiyle çizilmez", () => {
  const dagilim = kaynak("features/sayfalar/portfoy/p6/Dagilim.tsx");
  // istek yalnız yazma yetkisi olan rolde; bağımlılık listesinde rol de var (rol değişirse yeniden değerlendirilir)
  assert.ok(dagilim.includes("useP6(() => (yazar ? p6.dagilim(portfoyId, donem) : new Promise<never>(() => {})), [portfoyId, donem, yazar])"));
  assert.equal(dagilim.split("p6.dagilim(").length - 1, 1, "toplu görünüm ucu tek yerden, koşullu çağrılmalı");
  assert.ok(dagilim.includes("{yazar && <Bolum baslik=\"Üye dağılımı\""), "bölüm izleyicide çizilmez");
  assert.equal(p6.yazabilirMi("viewer"), false); assert.equal(p6.yazabilirMi("editor"), true); assert.equal(p6.yazabilirMi("admin"), true);
  // ön hesap döneminde sunucu etiketi «Ön hesap — kurum teyidi bekliyor» gönderir; rozet «doğrulandı» sınıfını ALMAZ
  assert.ok(dagilim.includes("<Hap sinif={d.k1 || d.etiket.startsWith(\"Varsayımsal\") ? \"varsayim\" : \"dogrulandi\"}>{d.etiket}</Hap>"));
});
