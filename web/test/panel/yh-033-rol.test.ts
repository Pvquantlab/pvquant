/** YH-033 (28.12.2026): rol kapıları — izleyici çalışmayan form görmez.
 *  Eskiden dört sayfada yazma kontrolü izleyiciye pasifti, sekiz sayfada açıktı; izleyici formu dolduruyor, sunucu 403 ile reddediyordu.
 *  Yetkiyi sunucu zorlar; burada yalnız görünürlük. Kural: yalnız BİLİNEN izleyici rolü pasif görür (rol okunamıyorsa kontrol açık kalır,
 *  sunucu yine reddeder). Sahip kararı: ekip listesi izleyiciye kapalı; alarm kayıtlarında kişi «ekip üyesi». */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { register } from "node:module";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);   // TSX bileşenini (RolAlani) node'da yükler; tarayıcı ve jsdom yok

const { yazabilir, yonetici, IZLEYICI_NOTU, IZLEYICI_IPUCU, ALICI_GIZLI_NOTU, aliciGizliMetni } = await import("../../src/lib/rol.ts");
const { RolAlani } = await import("../../src/lib/RolAlani.tsx");
const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const S = "../../src/features/sayfalar/";

test("YH-033: rol yardımcısı — yalnız bilinen izleyici pasif; yönetici yalnız admin", () => {
  assert.equal(yazabilir("viewer"), false);
  for (const r of ["editor", "admin", "", null, undefined]) assert.equal(yazabilir(r), true, String(r));
  assert.equal(yonetici("admin"), true);
  for (const r of ["editor", "viewer", "", null, undefined]) assert.equal(yonetici(r), false, String(r));
  assert.equal(IZLEYICI_NOTU, "İzleyici rolü: salt okunur.");
  assert.match(IZLEYICI_IPUCU, /Editör ya da Yönetici rolü gerekir/);
});

test("YH-033: RolAlani izleyicide alanı devre dışı bırakır ve notu yazar; yazabilende not yok", () => {
  const ic = createElement("button", { className: "dugme" }, "Yükle");
  const izleyici = renderToStaticMarkup(createElement(RolAlani as never, { yazabilir: false } as never, ic));
  assert.match(izleyici, /<fieldset class="rol-alan" disabled="">/);
  assert.match(izleyici, /<p class="form-not rol-notu">İzleyici rolü: salt okunur\.<\/p>/);
  const editor = renderToStaticMarkup(createElement(RolAlani as never, { yazabilir: true } as never, ic));
  assert.match(editor, /<fieldset class="rol-alan">/);
  assert.doesNotMatch(editor, /disabled|rol-notu/);
});

test("YH-033: sekiz sayfa ve Aylık «Yenile» — her yazma kontrolü rol kapısına bağlı", () => {
  const kgup = oku(S + "Kgup.tsx"), mut = oku(S + "Mutabakat.tsx"), sayac = oku(S + "Sayac.tsx"), olay = oku(S + "Olaylar.tsx"), dig = oku(S + "Digerleri.tsx"),
    aylik = oku(S + "Aylik.tsx"), vs = oku("../../src/features/santralim/VeriSaha.tsx");
  for (const [ad, d] of [["Kgup", kgup], ["Mutabakat", mut], ["Sayac", sayac], ["Olaylar", olay], ["Digerleri", dig], ["Aylik", aylik]] as const)
    assert.match(d, /const yaz = yazabilirMi\(rolum\(\)\);/, `${ad}: rol tek yardımcıdan okunur`);
  // KGÜP: bildirilen dosya yükleme
  assert.match(kgup, /<RolAlani yazabilir=\{yaz\}>\s*<label className="girdi-etiket">Bildirilen dosya/);
  // Mutabakat: EPİAŞ bildirimi formu sarmalı; saatlik kartta yalnız dosya ve «Yükle» pasif, indirme açık kalır
  assert.match(mut, /<RolAlani yazabilir=\{yaz\}>\s*<div className="form-izgara">\s*<label className="girdi-etiket form-tam">Dosya<input key=\{`\$\{dosyaAnahtar\}-\$\{plantId\}`\}/);
  assert.match(mut, /type="file"[^>]*disabled=\{!yaz\} onChange=\{\(e\) => setDosya/);
  assert.match(mut, /<button className="dugme" onClick=\{gonder\} disabled=\{mesgul \|\| !yaz\}>/);
  assert.match(mut, /\{!yaz && <p className="form-tam form-not rol-notu">\{IZLEYICI_NOTU\}<\/p>\}/);
  assert.match(mut, /<button className="dugme" onClick=\{\(\) => api\.saatlikKiyasIndir\(/, "indirme düğmesi rol kapısının dışında");
  // Sayaç
  assert.match(sayac, /<RolAlani yazabilir=\{yaz\}>\s*<div className="form-izgara">\s*<label className="girdi-etiket form-tam">Dosya<input key=\{dosyaAnahtar\}/);
  // Olay kaydı: form sarmalı + üç satır düğmesi
  assert.match(olay, /<RolAlani yazabilir=\{yaz\}>\s*<div className="form-izgara">/);
  for (const d of ["bitir(ol)", "bildirimGeldi(ol)", "gecersiz(ol)"])
    assert.match(olay, new RegExp(`<button className="dugme kucuk" disabled=\\{!yaz\\} title=\\{yaz \\? "[^"]*" : IZLEYICI_IPUCU\\} onClick=\\{\\(\\) => ${d.replace(/[()]/g, "\\$&")}\\}>`), d);
  // Veri yükleme: iki yol düğmesi; EPİAŞ üretim kimliği
  assert.match(dig, /disabled=\{yukleniyor \|\| !yaz\} title=\{yaz \? undefined : IZLEYICI_IPUCU\} onClick=\{\(\) => dosyaRef\.current\?\.click\(\)\}/);
  assert.match(dig, /disabled=\{kosuyor \|\| yukleniyor \|\| !yaz\} title=\{yaz \? undefined : IZLEYICI_IPUCU\} onClick=\{hizliKos\}/);
  assert.match(dig, /inputMode="numeric" disabled=\{!yaz\} \/><\/label>\s*<button className="dugme" onClick=\{kaydet\} disabled=\{!yaz\}/);
  // Kalibrasyon: güç matrisi ve kayıp ağacı «Hesapla / Yenile»
  assert.equal((dig.match(/<button className="dugme kucuk" onClick=\{hesapla\} disabled=\{!yaz\} title=\{yaz \? undefined : IZLEYICI_IPUCU\}>/g) ?? []).length, 2);
  // Raporlar: gönderim formu
  assert.match(dig, /<RolAlani yazabilir=\{yaz\}>\s*<div className="form-izgara">\s*<label className="girdi-etiket" style=\{\{ flexDirection: "row", alignItems: "center", gap: 8 \}\}><input type="checkbox" checked=\{aktif\}/);
  // Aylık beklenti (dokuzuncu yer)
  assert.match(aylik, /<button className="dugme kucuk" onClick=\{bkYenile\} disabled=\{!yaz\} title=\{yaz \? undefined : IZLEYICI_IPUCU\}>/);
  assert.match(aylik, /\{!yaz && <span className="form-not rol-notu">\{IZLEYICI_NOTU\}<\/span>\}/);
  // Veri ve Saha Bağlantısı, Kart 3
  assert.match(vs, /const \{ pilotHaz, pilotGirdi, setPilotGirdi, pilotOnayDurum, pilotOnayla, tarihliBilgiyeGit, yazabilir \} = p;/);
  assert.match(vs, /<Dugme kucuk aria-expanded=\{acik\} disabled=\{!yazabilir\} title=\{yazabilir \? undefined : IZLEYICI_IPUCU\}/);
  assert.match(vs, /<Dugme kucuk disabled=\{mesgul \|\| !yazabilir\} title=\{yazabilir \? undefined : IZLEYICI_IPUCU\} onClick=\{\(\) => pilotOnayla\(ad\)\}>Doğru, onayla<\/Dugme>/);
  assert.match(vs, /\{!yazabilir && <div className="ui-govde"><p className="ui-ipucu">\{IZLEYICI_NOTU\}<\/p><\/div>\}/);
});

test("YH-033 bekçi: yazan uç çağıran her panel sayfası rol denetimi taşır (yazan yöntemler istemciden türetilir)", () => {
  // api nesnesindeki her yöntem: gövdesinde POST / PUT / DELETE varsa «yazan»dır — ad kalıbına güvenilmez (ilk turda «sablonOgren»,
  // «sayacAyar», «kunyeTarihler» ad kalıbından kaçmıştı; izleyici turu yakaladı)
  const istemci = oku("../../src/api/client.ts");
  const yazan = new Set<string>();
  const basliklar = [...istemci.matchAll(/^  ([a-zA-Z0-9]+): /gm)];
  basliklar.forEach((m, i) => {
    const govde = istemci.slice(m.index! + m[0].length, basliklar[i + 1]?.index ?? m.index! + 900);
    if (/method: "(POST|PUT|DELETE|PATCH)"|\bgonder\(/.test(govde)) yazan.add(m[1]);   // `gonder` yalnız yazan uçların yardımcısıdır (POST / PUT / DELETE / PATCH)
  });
  for (const ad of ["kgupBildirilenYukle", "kgupSablonOgren", "kgupSablonSifirla", "mutabakatYukle", "saatlikYukle", "sayacYukle", "sayacAyar", "olayEkle", "olayGuncelle",
    "epiasUretimAyarla", "gucMatrisiHesapla", "kayipAgaciHesapla", "raporGonderimAyarla", "raporGonderimDene", "bankableHesapla", "kunyeTarihler", "tahminKos"])
    assert.ok(yazan.has(ad), `${ad} yazan yöntem olarak tanınmalı`);
  const eksik: string[] = [];
  let yazanSayfa = 0;
  for (const dizin of ["../../src/features/sayfalar/", "../../src/features/santralim/"])
    for (const ad of readdirSync(new URL(dizin, import.meta.url))) {
      if (!ad.endsWith(".tsx")) continue;
      const d = oku(dizin + ad);
      const cagri = [...d.matchAll(/api\.([a-zA-Z0-9]+)\(/g)].map((m) => m[1]).filter((x) => yazan.has(x));
      if (cagri.length === 0) continue;
      yazanSayfa++;
      if (!/rolum\(\)|yazabilir/.test(d)) eksik.push(`${ad}: ${[...new Set(cagri)].join(", ")}`);
    }
  assert.ok(yazanSayfa >= 10, `yazan sayfa sayısı ${yazanSayfa}`);
  assert.deepEqual(eksik, [], "rol denetimi olmayan yazan sayfa");
});

test("YH-033: izleyici turunun yakaladığı ek yerler — KGÜP şablonu, Sayaç ayarları, Takvim tarih formu", () => {
  const kgup = oku(S + "Kgup.tsx"), sayac = oku(S + "Sayac.tsx"), takvim = oku(S + "Takvim.tsx");
  assert.match(kgup, /<RolAlani yazabilir=\{yaz\}>\s*<div className="dugme-sira" style=\{\{ alignItems: "flex-end", flexWrap: "wrap", gap: 8 \}\}>\s*<label className="girdi-etiket">Örnek dosya/);
  assert.equal((kgup.match(/<RolAlani yazabilir=\{yaz\}>/g) ?? []).length, 2, "KGÜP: beyan yükleme + şablon");
  assert.equal((sayac.match(/<RolAlani yazabilir=\{yaz\}>/g) ?? []).length, 3, "Sayaç: dosya yükleme + sayaç türü ayarı + bağlantı durumu ayarı");
  assert.match(sayac, /<RolAlani yazabilir=\{yaz\}>\s*<div className="form-izgara">\s*<label className="girdi-etiket">Sayaç türü<Secici/);
  assert.match(sayac, /<RolAlani yazabilir=\{yaz\}>\s*<div className="form-izgara">\s*<label className="girdi-etiket">Bağlantı durumu<Secici/);
  assert.match(sayac, /onClick=\{\(\) => api\.sayacIndir\(plantId, gun\)/, "indirme açık kalır");
  assert.match(takvim, /const yaz = yazabilirMi\(rolum\(\)\);/);
  assert.match(takvim, /<RolAlani yazabilir=\{yaz\}>\s*<div className="form-izgara">\s*\{KUNYE_SIRA\.map/);
});

test("YH-033: ekip listesi yalnız atama yapabilen rolde istenir; alarm satırı sunucunun gönderdiği kişiyi olduğu gibi yazar", () => {
  const kabuk = oku("../../src/shell/Kabuk.tsx");
  assert.match(kabuk, /if \(zilAcik && yazabilir && kullanicilar === null\) api\.kullanicilar\(\)\.then\(setKullanicilar\)\.catch\(\(\) => \{\}\);/);
  assert.doesNotMatch(kabuk, /if \(zilAcik && kullanicilar === null\) api\.kullanicilar\(\)/);
  assert.match(kabuk, /\{!yazabilir && x\.atanan && <span className="mono">→ \{x\.atanan\}<\/span>\}/, "izleyicide «→ ekip üyesi» (metin sunucudan)");
  // web'de e-posta maskesi yok: gizleme sunucuda yapılır (istemci veriyi hiç almaz)
  assert.doesNotMatch(kabuk, /ekip üyesi/);
});

test("YH-033: alıcı e-posta adresleri izleyicide gösterilmez — sunucu göndermez, ekran sayıyı yazar", () => {
  assert.equal(ALICI_GIZLI_NOTU, "Alıcı adresleri izleyici rolünde gizli");
  assert.equal(aliciGizliMetni(2, 1), "Alıcı adresleri izleyici rolünde gizli · 2 alıcı kayıtlı.");
  assert.equal(aliciGizliMetni(0, 3), "Alıcı adresleri izleyici rolünde gizli · kayıtlı alıcı yok; 3 alarm alıcısı kullanılır.");
  assert.equal(aliciGizliMetni(0, 0), "Alıcı adresleri izleyici rolünde gizli · kayıtlı alıcı yok.");
  assert.equal(aliciGizliMetni(0), "Alıcı adresleri izleyici rolünde gizli · kayıtlı alıcı yok.");
  assert.equal(aliciGizliMetni(undefined), "Alıcı adresleri izleyici rolünde gizli.", "sayı bilinmiyorsa uydurulmaz");
  const dig = oku(S + "Digerleri.tsx"), snt = oku("../../src/features/santralim/Santralim.tsx"), tur = oku("../../src/api/types.ts");
  // Raporlar › zamanlanmış gönderim: işaret sunucudan gelir; adres alanı yerine bilgi satırı. Editör ve yöneticide alan aynen.
  assert.match(dig, /\{g\.alicilar_gizli\s*\? <p className="form-tam form-not"><b>Alıcılar:<\/b> \{aliciGizliMetni\(g\.alici_sayisi, g\.varsayilan_alici_sayisi\)\}<\/p>/);
  assert.match(dig, /: <label className="girdi-etiket form-tam">Alıcılar \(virgülle; boşsa alarm alıcıları\{g\.varsayilan_alicilar\.length \? `: \$\{g\.varsayilan_alicilar\.join\(", "\)\}` : ""\}\)/);
  // Santralim › alarm ayarı: aynı kural
  assert.match(snt, /\{ak\.alicilar_gizli\s*\? <p className="form-not form-tam">\{aliciGizliMetni\(ak\.alici_sayisi\)\}<\/p>/);
  assert.match(snt, /: <label className="girdi-etiket form-tam">E-posta alıcıları \(virgülle ayırın; en çok 10; isteğe bağlı\)/);
  // türler: yeni alanlar isteğe bağlı (eski yanıtla uyumlu)
  assert.match(tur, /alicilar_gizli\?: boolean; alici_sayisi\?: number; varsayilan_alici_sayisi\?: number \}/);
  assert.match(tur, /alicilar_gizli\?: boolean; alici_sayisi\?: number \}/);
});

