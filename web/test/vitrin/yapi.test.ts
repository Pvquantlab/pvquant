// Vitrin yapı kuralları (29.12.2026 Solargis katmanı): görünüm .vt kapsamında (panele sızmaz), satır içi stil yok,
// bölüm mimarisi ve bağlantı bütünlüğü. Kaynak metni okunur (derleme gerekmez).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { BOLUMLER, YONTEM_BOLUMLERI, FIYAT_BOLUMLERI } from "../../src/features/vitrin/bolumler.ts";
import { PAKETLER, basvuruHedefi, capaKimligi } from "../../src/features/vitrin/paket.ts";
import { CAGRI, CAGRI_KISA } from "../../src/features/vitrin/eylem.ts";
import { SAYIM_TARIHI, TEST_MOTOR, TEST_ARAYUZ, ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "../../src/features/vitrin/rakamlar.ts";

const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
/** Vitrinin bütün bileşen dosyaları: kök + canlı grafik katmanı (grafikler/). */
const GRAFIK = readdirSync(new URL("grafikler/", KOK)).filter((a) => a.endsWith(".tsx")).map((a) => `grafikler/${a}`);
const tsx = [...readdirSync(KOK).filter((a) => a.endsWith(".tsx")), ...GRAFIK];
const ANA = ["UstCubuk.tsx", "BolumCubugu.tsx", "Hero.tsx", "RakamBandi.tsx", "UrunModulleri.tsx", "NedenPvquant.tsx", "KullanimAlanlari.tsx", "Dogruluk.tsx", "Sss.tsx", "Basvuru.tsx", "Altbilgi.tsx", "UrunGorselleri.tsx", ...GRAFIK, "Kunye.tsx"];
const YONTEM = ["Yontem.tsx", "TurkiyePiyasasi.tsx", "KvkkAydinlatma.tsx", "UstCubuk.tsx", "BolumCubugu.tsx", "Altbilgi.tsx", "Kunye.tsx"];
const FIYAT = ["Fiyatlandirma.tsx", "UstCubuk.tsx", "BolumCubugu.tsx", "Altbilgi.tsx", "Kunye.tsx"];
/** Yalnız tek sayfada çizilen dosyalar: yalın «#çapa» bu sayfanın kimliklerine bakar (ortak parçalar çapayı ana sayfaya çevirir). */
const SAYFA_ICI: Record<string, "yontem" | "fiyatlandirma"> = { "Yontem.tsx": "yontem", "TurkiyePiyasasi.tsx": "yontem", "KvkkAydinlatma.tsx": "yontem", "Fiyatlandirma.tsx": "fiyatlandirma" };

/** Seçici listesini yalnız üst düzey virgüllerden böler: `:where(h1, h2)` içindeki virgüller bölünmez. */
function ustDuzeyBol(liste: string): string[] {
  const parcalar: string[] = [];
  let derinlik = 0;
  let bas = 0;
  for (let i = 0; i < liste.length; i++) {
    if (liste[i] === "(") derinlik++;
    else if (liste[i] === ")") derinlik--;
    else if (liste[i] === "," && derinlik === 0) { parcalar.push(liste.slice(bas, i)); bas = i + 1; }
  }
  parcalar.push(liste.slice(bas));
  return parcalar.map((p) => p.trim()).filter(Boolean);
}

test("vitrin.css'teki her seçici .vt ile başlar", () => {
  const css = oku("vitrin.css")
    .replace(/\/\*[\s\S]*?\*\//g, "")       // yorumlar
    .replace(/@keyframes[^{]*\{(?:[^{}]*\{[^}]*\})*[^{}]*\}/g, "")   // keyframes blokları (from/to seçici değildir)
    .replace(/@(media|container|starting-style|supports)[^{]*\{/g, "");   // at-rule başlıkları (kapanış parantezi seçici üretmez)
  const seciciler = [...css.matchAll(/([^{}]+)\{/g)].flatMap((m) => ustDuzeyBol(m[1]));
  assert.ok(seciciler.length > 200, `seçici sayısı ${seciciler.length}`);
  for (const s of seciciler) assert.ok(s.startsWith(".vt"), `kapsam dışı seçici: ${s}`);
});

test("vitrin bileşenlerinde satır içi stil yok; kullanılan her vt- sınıfının stil kuralı var", () => {
  const css = oku("vitrin.css");
  for (const ad of tsx) {
    const kod = oku(ad);
    assert.doesNotMatch(kod, /style=\{/, ad);
    // sabit sınıf adları (şablon dizgisiyle üretilenler hariç): stil dosyasında tanımlı olmalı
    for (const m of kod.matchAll(/className="([^"]+)"/g)) {
      for (const s of m[1].split(/\s+/).filter((x) => x.startsWith("vt-"))) assert.ok(css.includes(`.${s}`), `${ad}: .${s} için stil kuralı yok`);
    }
  }
  // şablonla üretilen sınıflar: çubuk yükseklikleri, şerit imlerinin tonları ve çizim alanının görünüm sınıfı
  const sablon = [".vt-h--0", ".vt-h--20", ...["gercek", "tahmin", "bant", "sinir", "gok", "fark"].map((t) => `.vt-tim--${t}`), ...["gercek", "tahmin"].map((t) => `.vt-tel__rozet--${t}`), ...["fazla", "eksik", "esit"].map((t) => `.vt-olcum__deger--${t}`)];
  for (const s of sablon) assert.match(css, new RegExp(`\\${s}[ ,{]`), s);
  // tersi: stil dosyasında kullanılmayan (ölü) canlı grafik sınıfı kalmadı
  const kaynak = tsx.map(oku).join("\n");
  for (const m of css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/\.(vt-(?:tel|tuval|konsol|sekme|oynat|olcum|tim|tlejant|cizim)[\w-]*)/g)) {
    const ad = m[1], onEk = /^(.*--)[\w]+$/.exec(ad)?.[1];
    assert.ok(kaynak.includes(ad) || (onEk !== undefined && kaynak.includes(`${onEk}\${`)), `kullanılmayan stil: .${ad}`);
  }
});

test("ana sayfa mimarisi: üst çubuk → alt gezinme → hero → rakam bandı → ürün → neden → kullanım → doğruluk → SSS → başvuru → altbilgi", () => {
  const vitrin = oku("Vitrin.tsx");
  const sira = ["<UstCubuk", "<BolumCubugu", "<Hero", "<RakamBandi", "<UrunModulleri", "<NedenPvquant", "<KullanimAlanlari", "<Dogruluk", "<Sss", "<Basvuru", "<Altbilgi"];
  let son = -1;
  for (const parca of sira) {
    const yer = vitrin.indexOf(parca);
    assert.ok(yer > son, `${parca} sırada değil`);
    son = yer;
  }
  // kabuk, ana sayfanın ilk dört parçasıyla aynı yapıyı kurar
  const kabuk = oku("VitrinKabugu.tsx");
  for (const parca of ['<UstCubuk onPanel={() => {}} kip="ana" />', '<BolumCubugu kip="ana" />', "<Hero />", "<RakamBandi />"]) assert.ok(kabuk.includes(parca), `kabuk: ${parca}`);
  for (const parca of ['<BolumCubugu kip="ana" />', "<Hero />", "<RakamBandi />"]) assert.ok(vitrin.includes(parca), `vitrin: ${parca}`);
  // Türkiye piyasası ana sayfada değil, yöntem sayfasında
  assert.ok(!vitrin.includes("<TurkiyePiyasasi"));
  assert.ok(oku("Yontem.tsx").includes("<TurkiyePiyasasi />"));
  assert.match(oku("Yontem.tsx"), /from "\.\/yontem-metni"/);
  // kart adedi ızgara düzeniyle eşleşir: sekiz kart 4 sütunlu, beş kart 3 + 2 düzeninde (metin ya da kart eksilmedi)
  assert.equal((oku("NedenPvquant.tsx").match(/^\s*\{ ikon: "/gm) ?? []).length, 8);
  assert.match(oku("NedenPvquant.tsx"), /<div className="vt-izgara vt-izgara--4">/);
  assert.equal((oku("TurkiyePiyasasi.tsx").match(/^\s*\{ ikon: "/gm) ?? []).length, 5);
  assert.match(oku("TurkiyePiyasasi.tsx"), /<div className="vt-izgara vt-izgara--5">/);
  // eski yüzeyler geri gelmedi
  for (const eski of ["AcikKarne.tsx", "KanitSeridi.tsx", "ToplayiciDsg.tsx", "DortAdim.tsx", "IsIzgarasi.tsx", "Levha.tsx", "Rozet.tsx", "useDogrulama.ts", "useCanlandir.ts", "keskinGL.ts", "heroHazir.ts"]) {
    assert.equal(existsSync(new URL(eski, KOK)), false, `${eski} geri gelmiş`);
  }
});

test("alt gezinme çapaları gerçek bölümlere, sayfadaki sırayla işaret eder", () => {
  const dosya: Record<string, string> = { nedir: "UrunModulleri.tsx", urun: "UrunModulleri.tsx", neden: "NedenPvquant.tsx", kullanim: "KullanimAlanlari.tsx", dogruluk: "Dogruluk.tsx", sss: "Sss.tsx" };
  assert.deepEqual(BOLUMLER.map(([id]) => id), Object.keys(dosya));
  const vitrin = oku("Vitrin.tsx");
  let son = -1;
  for (const [id] of BOLUMLER) {
    assert.ok(oku(dosya[id]).includes(`id="${id}"`), `#${id} hedefi ${dosya[id]} içinde yok`);
    const yer = vitrin.indexOf("<" + dosya[id].replace(".tsx", ""));
    assert.ok(yer >= son, `#${id}: çubuk sırası sayfa sırasıyla uyuşmuyor`);
    son = yer;
  }
  // aynı dosyadaki iki çapa da belge sırasında
  assert.ok(oku("UrunModulleri.tsx").indexOf('id="nedir"') < oku("UrunModulleri.tsx").indexOf('id="urun"'));
  const yontem = oku("Yontem.tsx");
  const yerler = YONTEM_BOLUMLERI.map(([id]) => (id === "para" ? yontem.indexOf("<TurkiyePiyasasi") : yontem.indexOf(`id="${id}"`)));
  assert.ok(yerler.every((y) => y > 0), "yöntem çapası eksik");
  assert.deepEqual([...yerler].sort((a, b) => a - b), yerler, "yöntem çapaları sayfa sırasında değil");
  assert.match(oku("TurkiyePiyasasi.tsx"), /id="para"/);
  // /fiyatlandirma: çubuktaki her çapa sayfada bir kez ve çubuk sırasıyla
  const fiyat = oku("Fiyatlandirma.tsx");
  const fiyatYerleri = FIYAT_BOLUMLERI.map(([id]) => { assert.equal(fiyat.split(`id="${id}"`).length - 1, 1, `#${id} sayfada tam bir kez`); return fiyat.indexOf(`id="${id}"`); });
  assert.deepEqual([...fiyatYerleri].sort((a, b) => a - b), fiyatYerleri, "fiyatlandırma çapaları sayfa sırasında değil");
});

test("bağlantı bütünlüğü: vitrindeki her iç bağlantı var olan bir bölüme gider (başvuru ve giriş dâhil)", () => {
  const kimlikler = (dosyalar: string[]) => new Set(dosyalar.flatMap((d) => [...oku(d).matchAll(/\bid="([\w-]+)"/g)].map((m) => m[1])));
  const ana = kimlikler(ANA), yontem = kimlikler(YONTEM), fiyat = kimlikler(FIYAT);
  ana.add("icerik"); yontem.add("icerik"); fiyat.add("icerik");
  const sayfalar = { "": ana, "/": ana, "/yontem": yontem, "/fiyatlandirma": fiyat } as const;
  let sayilan = 0;
  // kök dizindeki .ts dosyaları da taranır (paket.ts başvuru adresini orada kurar); kalıp üç sayfayı ve yalın çapayı tanır,
  // çapanın ardındaki sorgu parçasını («/#basla?paket=…») da yakalar
  for (const ad of [...tsx, ...readdirSync(KOK).filter((a) => a.endsWith(".ts"))]) {
    const kod = yorumsuz(oku(ad));
    for (const m of kod.matchAll(/["`]((?:\/yontem|\/fiyatlandirma|\/)?#[\w-]+(?:\?[^"`]*)?|\/yontem|\/fiyatlandirma|\/)["`]/g)) {
      const hedef = m[1];
      sayilan++;
      if (!hedef.includes("#")) continue;
      const [yol, kuyruk] = hedef.split("#");
      const capa = capaKimligi(`#${kuyruk}`);
      // yalın çapa: tek sayfaya ait dosyada o sayfanın, ortak parçada (adres() ana sayfaya çevirir) ana sayfanın kimliği
      const sayfa = yol === "" && SAYFA_ICI[ad] ? `/${SAYFA_ICI[ad]}` : yol;
      assert.ok(sayfa in sayfalar, `${ad}: ${hedef} — tanınmayan sayfa`);
      assert.ok(sayfalar[sayfa as keyof typeof sayfalar].has(capa), `${ad}: ${hedef} — ${sayfa || "ana sayfa"} üzerinde #${capa} yok`);
    }
    // kalıbın dışında kalan iç adres olmasın (kör nokta bırakılmaz): tırnak içinde «/» ile başlayan her yol tanınan üç sayfadan biridir
    for (const m of kod.matchAll(/(?:href|hedef)[=:]\s*\{?["`](\/[^"`]*)["`]/g))
      assert.match(m[1], /^\/(?:yontem|fiyatlandirma)?(?:#[\w-]+(?:\?.*)?)?$/, `${ad}: tanınmayan iç adres ${m[1]}`);
  }
  // kodla kurulan başvuru adresleri (paket.ts › basvuruHedefi): her paket ve eklenti birleşimi ana sayfadaki başvuru bölümüne gider
  for (const [kod] of PAKETLER) for (const api of [undefined, true] as const) {
    const hedef = basvuruHedefi({ paket: kod, api });
    assert.ok(hedef.startsWith("/#") && ana.has(capaKimligi(hedef.slice(1))), hedef);
  }
  assert.equal(capaKimligi(basvuruHedefi().slice(1)), "basla");
  assert.match(oku("useCapaKaydir.ts"), /document\.getElementById\(capaKimligi\(h\)\)\?\.scrollIntoView\(\)/, "sorgu parçalı çapa da bölüme kaydırılır");
  assert.ok(sayilan > 40, `taranan bağlantı ${sayilan}`);
  // dönüşüm yolu: başvuru bölümü ve form; giriş bağlantıları
  for (const ad of ["Hero.tsx", "UstCubuk.tsx", "BolumCubugu.tsx", "Dogruluk.tsx", "Altbilgi.tsx", "Yontem.tsx", "paket.ts"]) assert.match(oku(ad), /#basla/, `${ad}: başvuruya bağ yok`);
  assert.ok((oku("Fiyatlandirma.tsx").match(/href=\{basvuruHedefi\(/g) ?? []).length >= 6, "fiyatlandırma sayfasının çağrıları başvuru bölümüne gider");
  assert.match(oku("Basvuru.tsx"), /<section className="vt-bolum" id="basla"/);
  assert.match(oku("UstCubuk.tsx"), /onClick=\{onPanel\}>Panele giriş<\/button>/);
  assert.match(oku("UstCubuk.tsx"), /onClick=\{\(\) => \{ setAcik\(false\); onPanel\(\); \}\}>Panele giriş<\/button>/);
  assert.match(oku("Altbilgi.tsx"), /\{onPanel && <button type="button" onClick=\{onPanel\}>Panele giriş<\/button>\}/);
  // giriş ekranından vitrine dönen iki bağlantının hedefi yerinde
  const giris = readFileSync(new URL("../../src/features/giris/Giris.tsx", import.meta.url), "utf8");
  assert.match(giris, /<a className="vt-ok-bag" href="\/#basla">Pilot ve demo talebi<Ok \/><\/a>/);
  assert.match(giris, /<a className="vt-ok-bag" href="\/yontem#kvkk">Veri güvenliği ve KVKK<Ok \/><\/a>/);
  assert.ok(ana.has("basla") && yontem.has("kvkk"));
  // 01.01.2027: giriş ve parola yenileme hibrit çerçevede — solda koyu telemetri paneli, sağda vitrin form kuralları (Enter gönderir). Logo tek
  // öğedir ve belgede formdan önce gelir; doğruluk kurallarıyla çelişen ifadeler (koşulsuz kalibrasyon, canlıda kapalı portföy işlemleri) geri gelmez
  const cerceve = readFileSync(new URL("../../src/features/giris/OturumCercevesi.tsx", import.meta.url), "utf8");
  assert.match(cerceve, /<div className="vt oturum">\s*<div className="oturum__logo">\s*<a className="vt-logo" href="\/" aria-label="PVQuant ana sayfa"><GunesLogo \/>PVQuant<\/a>\s*<\/div>\s*<main className="oturum__form-alan">/);
  assert.equal(cerceve.split("<GunesLogo />").length - 1, 1, "logo tek öğe");
  assert.match(cerceve, /<div className="oturum__zemin" aria-hidden="true" \/>\s*<aside className="oturum__tanitim"/);
  assert.match(cerceve, /<span>MAVİ BANT: KÖTÜMSER–İYİMSER ARALIK ·<\/span> <span>AMBER: GERÇEKLEŞEN<\/span>/);
  assert.match(cerceve, /Temsili eğridir; gerçek santral verisi değildir\./);
  assert.match(cerceve, /ilk \{BANT_UFKU_GUN\} gün için saatlik aralık verilir/);
  const parola = readFileSync(new URL("../../src/features/giris/ParolaYenile.tsx", import.meta.url), "utf8");
  for (const d of [giris, parola]) {
    assert.match(d, /<OturumCercevesi>\n/);
    assert.match(d, /<form className="vt-form" noValidate\s+onSubmit=/);
  }
  for (const d of [giris, parola, cerceve]) assert.doesNotMatch(yorumsuz(d), /className="[^"]*giris[^"]*"|Solargis|DSG|toplayıcı|portföy|kalibre edilir|verinizle kalibre|P10|P90/i);
  assert.match(giris, /<h1 className="vt-h2 vt-h2--ince">\{unuttum \? "Parola sıfırlama" : "Oturum açın"\}<\/h1>/);
  const oturumCss = readFileSync(new URL("../../src/features/giris/oturum.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.doesNotMatch(oturumCss, /backdrop-filter|blur\(|box-shadow|url\(/, "koyu panelde bulanıklık, kutu gölgesi ve raster görsel yok");
  assert.match(oturumCss, /\.oturum \{ display: grid; grid-template-columns: minmax\(0, 1fr\) minmax\(0, 1fr\);/);
});

test("eylem sözlüğü: birincil çağrı her yüzeyde tek ad; üst çubukta uzun ve kısa biçim", () => {
  assert.equal(CAGRI, "Pilot ve demo talep et");
  assert.equal(CAGRI_KISA, "Pilot talep et");
  for (const ad of ["UstCubuk.tsx", "Hero.tsx", "Dogruluk.tsx", "Basvuru.tsx", "Altbilgi.tsx", "Yontem.tsx", "BolumCubugu.tsx", "Fiyatlandirma.tsx"]) assert.match(oku(ad), /from "\.\/eylem"/, `${ad} çağrı adını sözlükten almıyor`);
  assert.match(oku("UstCubuk.tsx"), /<span className="vt-cagri__uzun">\{CAGRI\}<\/span><span className="vt-cagri__kisa">\{CAGRI_KISA\}<\/span>/);
  assert.match(oku("vitrin.css"), /\.vt-cagri__kisa \{ display: none; \}/);
  assert.match(oku("vitrin.css"), /\.vt \.vt-cagri__uzun \{ display: none; \}\n\s*\.vt \.vt-cagri__kisa \{ display: inline; \}/);
  for (const ad of readdirSync(KOK).filter((a) => /\.(tsx?|css)$/.test(a))) assert.doesNotMatch(oku(ad), /Kendi karneni|Karnenizi başlatın|Karnemi başlat/, ad);
});

test("başvuru: dört alan, bal küpü yerinde, uç aynı; gönder düğmesi sözlükteki adı taşır", () => {
  const b = oku("Basvuru.tsx");
  assert.match(b, /Pilot ve demo talep edin\./);
  // rol alanı düğme grubudur: etiketi <label> değil, grubun adını veren öğedir (dört alan pini aynı)
  const etiketler = [...b.matchAll(/<(?:label className="vt-etiket"|div className="vt-etiket" role="group" aria-labelledby="vt-rol-ad")>(?:<span id="vt-rol-ad">)?([^\n<]+)/g)].map((m) => m[1].trim());
  assert.deepEqual(etiketler, ["Kurumsal e-posta *", "Kuruluş adı", "Rol", "Santral sayısı / Toplam MW"]);
  assert.match(b, /kurulus_adi: kurulus\.trim\(\) \|\| undefined, rol: rol \|\| undefined, santral_sayisi: santral,/);
  assert.doesNotMatch(b, /<select|<option/, "yerel açılır liste yok (işletim sistemi yazı tipiyle açılır)");
  assert.match(b, /\{ROLLER\.map\(\(\[kod, ad\]\) => \(\s*<button key=\{kod\} type="button" className="vt-secim__ad" aria-pressed=\{rol === kod\}\s*onClick=\{\(\) => setRol\(rol === kod \? "" : kod\)\}>\{ad\}<\/button>/, "rol: sözlükten üç düğme; seçili olana yeniden basınca boşalır");
  assert.match(oku("vitrin.css"), /\.vt-rol \{ display: grid; grid-template-columns: repeat\(3, minmax\(0, 1fr\)\); gap: 8px; \}/);
  assert.match(b, /className="vt-bal" tabIndex=\{-1\} aria-hidden="true"/);
  assert.match(b, /api\.vitrinBasvuru\(/);
  assert.match(b, /\{durum === "gidiyor" \? "Gönderiliyor…" : CAGRI\}/);
  assert.match(b, /<input className="vt-girdi" type="email" name="eposta" required autoComplete="email"/);
  assert.match(b, /role="status"/); assert.match(b, /role="alert"/);
  assert.match(b, /href="\/yontem#kvkk"/);
  // vitrin başvuru dışında ağ isteği yapmaz: API istemcisini yalnız form içe aktarır
  for (const ad of readdirSync(KOK).filter((a) => /\.tsx?$/.test(a) && a !== "Basvuru.tsx")) assert.doesNotMatch(oku(ad), /api\/client|fetch\(/, `${ad}: ağ isteği`);
});

test("SSS: on bir soru, yanıtlar açılır satırda; güven sorusu yerinde", () => {
  const sss = oku("Sss.tsx");
  assert.equal((sss.match(/^\s*\["/gm) ?? []).length, 11);
  assert.match(sss, /Tahminlerinize neden güvenelim\?/);
  assert.match(sss, /<details key=\{soru\} className="vt-sss__oge">\s*<summary>/);
});

test("rakam bandı: sayılar tek kaynaktan ve sayılmış; sayım tarihi, kaynak ve sayım kuralı /yontem'de aynı sabitlerden yazılır, otomasyon iddia edilmez", () => {
  const r = oku("RakamBandi.tsx");
  assert.match(r, /from "\.\/rakamlar"/); assert.match(r, /from "\.\/ufuk"/);
  assert.doesNotMatch(yorumsuz(r), /"\d{2,}"|\d{2}\.\d{2}\.\d{4}/, "elle yazılmış sayı ya da tarih yok");
  assert.doesNotMatch(r, /elle yazılmaz|koşusundan okunur|CI'dan okunur/);
  // ana sayfada dipnot yok: tek satırlık bağlantı sayım kaydına götürür; bant test sayısını yine iki sabitten hesaplar (yüzlüğe aşağı)
  assert.doesNotMatch(yorumsuz(r), /vt-dipnot|itibarıyla|SAYIM_TARIHI/);
  assert.match(r, /<\/dl>\s*<a className="vt-ok-bag vt-rakamlar__kaynak" href="\/yontem#yt-sayim">Rakamlar nasıl sayıldı<Ok \/><\/a>/);
  assert.equal((yorumsuz(r).match(/<a /g) ?? []).length, 1, "kanıt şeridinde tek bağlantı");
  assert.match(r, /const TEST_YUVARLAK = \(Math\.floor\(\(TEST_MOTOR \+ TEST_ARAYUZ\) \/ 100\) \* 100\)\.toLocaleString\("tr-TR"\);/);
  // sayım kaydı /yontem «Aralık ve kayıt disiplini» bölümünde: tarih, kaynak ve sayım kuralı bandın okuduğu sabitlerden
  const y = oku("Yontem.tsx");
  assert.match(y, /import \{ SAYIM_TARIHI, TEST_MOTOR, TEST_ARAYUZ \} from "\.\/rakamlar";/);
  const kayit = /<p className="vt-dipnot" id="yt-sayim">([^\n]*)<\/p>/.exec(y)?.[1] ?? "";
  assert.equal(kayit, 'Ana sayfadaki rakamlar {SAYIM_TARIHI} itibarıyla sayılmıştır. Kaynak: yazılım deposu, otomatik testler ve mevzuat kural kayıtları. Test sayısı iki takımın toplamıdır (hesaplama motoru {TEST_MOTOR.toLocaleString("tr-TR")}, arayüz {TEST_ARAYUZ.toLocaleString("tr-TR")}) ve yüzlüğe aşağı yuvarlanmıştır.');
  assert.ok(y.indexOf('id="yt-disiplin"') < y.indexOf('id="yt-sayim"') && y.indexOf('id="yt-sayim"') < y.indexOf("<TurkiyePiyasasi />"), "sayım kaydı disiplin bölümünde değil");
  assert.doesNotMatch(yorumsuz(y), /"\d{2,}"|\d{2}\.\d{2}\.\d{4}|\d\.\d{3}/, "/yontem: elle yazılmış sayı ya da tarih yok");
  assert.doesNotMatch(y, /elle yazılmaz|koşusundan okunur|CI'dan okunur/);
  assert.match(SAYIM_TARIHI, /^\d{2}\.\d{2}\.\d{4}$/);
  assert.ok(TEST_MOTOR > 1000 && TEST_ARAYUZ > 100, "test adetleri sayılıp yazılmış olmalı");
  assert.equal(ALARM_VARSAYILAN, 2);
  assert.ok(ALARM_SECILEBILIR > 0 && KURAL_SICILI_KAYDI > 0);
  // müşteri, ölçek ya da başarı rakamı yok
  assert.doesNotMatch(yorumsuz(r), /müşteri|kuruluş|MW|santral sayısı|isabet oranı/i);
});

test("ürün görselleri: raster ve video yok; her pano «Örnek santral görünümü» etiketli, veri tek temsili kaynaktan", () => {
  for (const ad of tsx) assert.doesNotMatch(oku(ad), /<img|<video|<picture|\.png"|\.jpe?g"|\.webp"|\.mp4"|\.svg"/, `${ad}: görsel dosyası`);
  // <canvas> yalnız canlı grafiğin tek tuvalidir (grafikler/Tuval.tsx); başka hiçbir bileşen tuval açmaz
  assert.deepEqual(tsx.filter((ad) => /<canvas[ >]/.test(yorumsuz(oku(ad)))), ["grafikler/Tuval.tsx"]);
  assert.equal((yorumsuz(oku("grafikler/Tuval.tsx")).match(/<canvas /g) ?? []).length, 1);
  assert.equal(existsSync(new URL("varlik/", KOK)), false, "varlik/ klasörü kalktı");
  // eski elle yazılmış seri ve durağan grafik kalktı: 09:00'da tepe yapan bozuk gün geri gelmez
  for (const ad of ["numuneGun.ts", "temsiliGun.ts", "egri.ts", "Grafik.tsx"]) assert.equal(existsSync(new URL(ad, KOK)), false, `${ad} kalktı`);
  for (const ad of [...tsx, ...readdirSync(KOK).filter((a) => a.endsWith(".ts")), ...readdirSync(new URL("grafikler/", KOK)).map((a) => `grafikler/${a}`)]) {
    assert.doesNotMatch(oku(ad), /numuneGun|NUMUNE_TARIH|01\.10\.2026|araştırma koşusu/, `${ad}: eski örnek gün`);
  }
  const g = oku("UrunGorselleri.tsx");
  const tuval = oku("grafikler/Tuval.tsx");
  assert.match(tuval, /export const ORNEK = "Örnek santral görünümü";/);
  assert.match(tuval, /export const TEMSILI_NOT = "Temsili gündür; gerçek santral verisi değildir\.";/);
  assert.match(tuval, /<span className="vt-tel__cip">\{ORNEK\}<\/span>/, "canlı panolarda etiket telemetri şeridinin sağında");
  // pano üstü: başlık → (şeritsiz panoda rozet) → künye, tek ızgara; canlı üç pano + dönem raporu aynı bileşeni kullanır
  assert.match(g, /<div className="vt-pano__ust">\s*<p className="vt-pano__ad">\{ad\}<\/p>\s*\{cip && <span className="vt-cip vt-pano__cip">\{ORNEK\}<\/span>\}\s*<p className="vt-pano__alt">\{alt\}<\/p>\s*<\/div>/);
  assert.match(oku("vitrin.css"), /\.vt-pano__ust \{ display: grid; grid-template-columns: minmax\(0, 1fr\) auto; column-gap: 12px; align-items: start; \}/);
  assert.doesNotMatch(oku("vitrin.css"), /\.vt-pano__ust \{ flex-direction: column/, "dar ekranda rozet başlığın altına yığılmaz");
  assert.deepEqual([(g.match(/<PanoUst /g) ?? []).length, (g.match(/<CanliGrafik /g) ?? []).length, (g.match(/<figure className="vt-pano/g) ?? []).length, (g.match(/ cip \/>/g) ?? []).length], [4, 3, 4, 1],
    "dört pano: üçü canlı grafik (etiket şeritte), biri dönem raporu (etiket başlıkta)");
  assert.equal((g.match(/<figcaption className="vt-pano__not">\{TEMSILI_NOT\}(?: \{PENCERE_NOTU\})?<\/figcaption>/g) ?? []).length, 3, "üç canlı panoda tek kısa dipnot");
  assert.equal((g.match(/\{PENCERE_NOTU\}/g) ?? []).length, 1, "pencere notu yalnız üretim programı panosunda");
  // «Program ve gerçekleşen» panosu temsili günle çizilir ve bunu künyede söyler; tarihli ölçüm izlenimi vermez
  const sapmaPano = g.slice(g.indexOf("export function SapmaGorsel"), g.indexOf("export function RaporGorsel"));
  assert.match(sapmaPano, /<PanoUst ad="Program ve gerçekleşen" alt=\{`\$\{GORELI_ADLAR\[UZLASTIRMA_GUNU\]\} · temsili gün · \$\{BIRIM\}`\} \/>/);
  assert.match(sapmaPano, /model\.yon\(aktif\) === "esit" \? "vt-kalem" : "vt-kalem vt-kalem--etkin"/, "fark olan anda iki kalem kartı vurgulanır");
  // veri tek kaynaktan: bileşenler yalnız grafikler/ katmanını okur; bu dosyada sayı ve tutar yazılmaz
  assert.match(g, /from "\.\/grafikler\/temsiliVeri"/);
  assert.match(g, /from "\.\/grafikler\/gorunum"/);
  assert.doesNotMatch(yorumsuz(g), /\d+[.,]\d+|TL|₺/, "panolarda elle yazılmış değer ya da tutar yok");
  assert.doesNotMatch(yorumsuz(g), /useEffect|useState|useRef/, "pano dosyası durumsuz: oynatma durumu CanliGrafik'te");
  // çizim: tuval yardımcı teknolojiden gizli, okunur içerik şeritte ve kaydırıcının değer metninde
  assert.match(tuval, /<canvas className="vt-cizim__tuval" ref=\{canli\.tuval\} aria-hidden="true" \/>/);
  assert.match(tuval, /role="slider" tabIndex=\{0\} aria-orientation="horizontal"/);
  assert.match(tuval, /aria-valuetext=\{okuma\.sesli\}/);
  // sapma grafiği: saatlik program duvarsız yatay platodur (uçları komşu saate bir piksel mesafede); fazla ve eksik üretim,
  // gerçekleşen eğrisi ile program arasındaki bölgedir ve yalnız fark olan aralıkta boyanır
  const cizim = oku("grafikler/cizim.ts");
  const sapma = cizim.slice(cizim.indexOf("// KATMAN C"), cizim.indexOf("// KATMAN D"));
  assert.match(sapma, /if \(Math\.abs\(midDiff\) < 0\.25\) continue;/, "dolgu yalnız fark olan aralıkta");
  assert.match(sapma, /ctx\.fillStyle = midDiff > 0 \? pal\.surplusFill : pal\.deficitFill;/, "fazla yeşil, eksik gül");
  assert.match(cizim, /ctx\.moveTo\(xOf\(i0\) \+ 1, y\);\s*ctx\.lineTo\(xOf\(i1\) - 1, y\);/, "plato yalnız yatay: dikey duvar yok");
  assert.equal(existsSync(new URL("grafikler/Cizimler.tsx", KOK)), false, "eski SVG çizim dosyası kalktı");
  // hero durumsuz: oynatma durumu konsolun içinde; kabukta ve React'te ilk kare aynı (görünümün açılış durumu)
  assert.doesNotMatch(oku("Hero.tsx"), /useEffect|useState|window\./);
  assert.match(oku("Hero.tsx"), /<HeroKonsol \/>/);
  assert.match(oku("grafikler/useCanliOynatma.ts"), /durum: ilkDurum\(ayar\.model\)/, "ilk kare görünümün açılış durumu");
});
