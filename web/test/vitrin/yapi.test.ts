// Vitrin yapı kuralları (29.12.2026 Solargis katmanı): görünüm .vt kapsamında (panele sızmaz), satır içi stil yok,
// bölüm mimarisi ve bağlantı bütünlüğü. Kaynak metni okunur (derleme gerekmez).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { BOLUMLER, YONTEM_BOLUMLERI } from "../../src/features/vitrin/bolumler.ts";
import { CAGRI, CAGRI_KISA } from "../../src/features/vitrin/eylem.ts";
import { SAYIM_TARIHI, TEST_MOTOR, TEST_ARAYUZ, ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "../../src/features/vitrin/rakamlar.ts";

const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
const tsx = readdirSync(KOK).filter((a) => a.endsWith(".tsx"));
const ANA = ["UstCubuk.tsx", "BolumCubugu.tsx", "Hero.tsx", "RakamBandi.tsx", "UrunModulleri.tsx", "NedenPvquant.tsx", "KullanimAlanlari.tsx", "Dogruluk.tsx", "Sss.tsx", "Basvuru.tsx", "Altbilgi.tsx", "UrunGorselleri.tsx", "Grafik.tsx", "Kunye.tsx"];
const YONTEM = ["Yontem.tsx", "TurkiyePiyasasi.tsx", "KvkkAydinlatma.tsx", "UstCubuk.tsx", "BolumCubugu.tsx", "Altbilgi.tsx", "Kunye.tsx"];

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
    .replace(/@(media|starting-style|supports)[^{]*\{/g, "");   // at-rule başlıkları (kapanış parantezi seçici üretmez)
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
  // şablonla üretilen sınıflar: eksen konumları, çubuk yükseklikleri ve hero karoları
  for (const s of [".vt-y--0", ".vt-y--100", ".vt-x--6", ".vt-x--18", ".vt-h--0", ".vt-h--20", ".vt-karo--1", ".vt-karo--4"]) assert.ok(css.includes(s), s);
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
});

test("bağlantı bütünlüğü: vitrindeki her iç bağlantı var olan bir bölüme gider (başvuru ve giriş dâhil)", () => {
  const kimlikler = (dosyalar: string[]) => new Set(dosyalar.flatMap((d) => [...oku(d).matchAll(/\bid="([\w-]+)"/g)].map((m) => m[1])));
  const ana = kimlikler(ANA), yontem = kimlikler(YONTEM);
  ana.add("icerik"); yontem.add("icerik");
  let sayilan = 0;
  for (const ad of tsx) {
    const kod = yorumsuz(oku(ad));
    for (const m of kod.matchAll(/"((?:\/yontem|\/)?#[\w-]+|\/yontem|\/)"/g)) {
      const hedef = m[1];
      sayilan++;
      if (hedef === "/" || hedef === "/yontem") continue;
      const [yol, capa] = hedef.split("#");
      if (yol === "/yontem") assert.ok(yontem.has(capa), `${ad}: ${hedef} — /yontem'de #${capa} yok`);
      else assert.ok(ana.has(capa), `${ad}: ${hedef} — ana sayfada #${capa} yok`);
    }
  }
  assert.ok(sayilan > 40, `taranan bağlantı ${sayilan}`);
  // dönüşüm yolu: başvuru bölümü ve form; giriş bağlantıları
  for (const ad of ["Hero.tsx", "UstCubuk.tsx", "BolumCubugu.tsx", "Dogruluk.tsx", "Altbilgi.tsx", "Yontem.tsx"]) assert.match(oku(ad), /#basla/, `${ad}: başvuruya bağ yok`);
  assert.match(oku("Basvuru.tsx"), /<section className="vt-bolum" id="basla"/);
  assert.match(oku("UstCubuk.tsx"), /onClick=\{onPanel\}>Panele giriş<\/button>/);
  assert.match(oku("UstCubuk.tsx"), /onClick=\{\(\) => \{ setAcik\(false\); onPanel\(\); \}\}>Panele giriş<\/button>/);
  assert.match(oku("Altbilgi.tsx"), /\{onPanel && <button type="button" onClick=\{onPanel\}>Panele giriş<\/button>\}/);
  // giriş ekranından vitrine dönen iki bağlantının hedefi yerinde
  const giris = readFileSync(new URL("../../src/features/giris/Giris.tsx", import.meta.url), "utf8");
  assert.match(giris, /<a className="giris-yol" href="\/#basla">Pilot ve demo talebi<\/a>/);
  assert.match(giris, /<a className="giris-yol" href="\/yontem#kvkk">Veri güvenliği ve KVKK<\/a>/);
  assert.ok(ana.has("basla") && yontem.has("kvkk"));
});

test("eylem sözlüğü: birincil çağrı her yüzeyde tek ad; üst çubukta uzun ve kısa biçim", () => {
  assert.equal(CAGRI, "Pilot ve demo talep et");
  assert.equal(CAGRI_KISA, "Pilot talep et");
  for (const ad of ["UstCubuk.tsx", "Hero.tsx", "Dogruluk.tsx", "Basvuru.tsx", "Altbilgi.tsx", "Yontem.tsx", "BolumCubugu.tsx"]) assert.match(oku(ad), /from "\.\/eylem"/, `${ad} çağrı adını sözlükten almıyor`);
  assert.match(oku("UstCubuk.tsx"), /<span className="vt-cagri__uzun">\{CAGRI\}<\/span><span className="vt-cagri__kisa">\{CAGRI_KISA\}<\/span>/);
  assert.match(oku("vitrin.css"), /\.vt-cagri__kisa \{ display: none; \}/);
  assert.match(oku("vitrin.css"), /\.vt \.vt-cagri__uzun \{ display: none; \}\n\s*\.vt \.vt-cagri__kisa \{ display: inline; \}/);
  for (const ad of readdirSync(KOK).filter((a) => /\.(tsx?|css)$/.test(a))) assert.doesNotMatch(oku(ad), /Kendi karneni|Karnenizi başlatın|Karnemi başlat/, ad);
});

test("başvuru: dört alan, bal küpü yerinde, uç aynı; gönder düğmesi sözlükteki adı taşır", () => {
  const b = oku("Basvuru.tsx");
  assert.match(b, /Pilot ve demo talep edin\./);
  const etiketler = [...b.matchAll(/<label className="vt-etiket">([^\n<]+)/g)].map((m) => m[1].trim());
  assert.deepEqual(etiketler, ["Kurumsal e-posta *", "Kuruluş adı", "Rol", "Santral sayısı / Toplam MW"]);
  assert.match(b, /kurulus_adi: kurulus\.trim\(\) \|\| undefined, rol: rol \|\| undefined, santral_sayisi: santral,/);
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

test("rakam bandı: sayılar tek kaynaktan, tarihli ve sayılmış; dipnot sayım kuralını söyler, otomasyon iddia etmez", () => {
  const r = oku("RakamBandi.tsx");
  assert.match(r, /from "\.\/rakamlar"/); assert.match(r, /from "\.\/ufuk"/);
  assert.doesNotMatch(yorumsuz(r), /"\d{2,}"|\d{2}\.\d{2}\.\d{4}/, "elle yazılmış sayı ya da tarih yok");
  assert.doesNotMatch(r, /elle yazılmaz|koşusundan okunur|CI'dan okunur/);
  assert.match(r, /aşağı yuvarlanmış/);
  assert.match(r, /id="vt-dipnot-1"/);
  assert.match(SAYIM_TARIHI, /^\d{2}\.\d{2}\.\d{4}$/);
  assert.ok(TEST_MOTOR > 1000 && TEST_ARAYUZ > 100, "test adetleri sayılıp yazılmış olmalı");
  assert.equal(ALARM_VARSAYILAN, 2);
  assert.ok(ALARM_SECILEBILIR > 0 && KURAL_SICILI_KAYDI > 0);
  // müşteri, ölçek ya da başarı rakamı yok
  assert.doesNotMatch(yorumsuz(r), /müşteri|kuruluş|MW|santral sayısı|isabet oranı/i);
});

test("ürün görselleri: raster ve video yok; her pano «Örnek santral görünümü» etiketli, veri örnek günden", () => {
  for (const ad of tsx) assert.doesNotMatch(oku(ad), /<img|<video|<canvas|<picture|\.png"|\.jpe?g"|\.webp"|\.mp4"|\.svg"/, `${ad}: görsel dosyası`);
  assert.equal(existsSync(new URL("varlik/", KOK)), false, "varlik/ klasörü kalktı");
  const g = oku("UrunGorselleri.tsx");
  assert.match(g, /const ORNEK = "Örnek santral görünümü";/);
  // rozet her genişlikte kartın sağ üst köşesinde: başlık → rozet → künye sırası, tek ızgara (beş panoda aynı bileşen)
  assert.match(g, /<div className="vt-pano__ust">\s*<p className="vt-pano__ad">\{ad\}<\/p>\s*<span className="vt-cip vt-pano__cip">\{ORNEK\}<\/span>\s*<p className="vt-pano__alt">\{alt\}<\/p>\s*<\/div>/);
  assert.match(oku("vitrin.css"), /\.vt-pano__ust \{ display: grid; grid-template-columns: minmax\(0, 1fr\) auto; column-gap: 12px; align-items: start; \}/);
  assert.doesNotMatch(oku("vitrin.css"), /\.vt-pano__ust \{ flex-direction: column/, "dar ekranda rozet başlığın altına yığılmaz");
  assert.deepEqual([(g.match(/<PanoUst /g) ?? []).length, (g.match(/<GrafikPano /g) ?? []).length, (g.match(/<figure className="vt-pano/g) ?? []).length], [4, 2, 5], "beş panonun beşi de etiketli üst satırı kullanır (üçü doğrudan, ikisi GrafikPano üzerinden)");
  // «Program ve gerçekleşen» panosu temsili günle çizilir ve bunu künyede ve notta söyler; tarihli ölçüm izlenimi vermez
  const sapmaPano = g.slice(g.indexOf("export function SapmaGorsel"), g.indexOf("export function RaporGorsel"));
  assert.match(sapmaPano, /<PanoUst ad="Program ve gerçekleşen" alt=\{`\$\{TEMSILI_GUN\} · temsili gün · kurulu güce oran, %`\} \/>/);
  assert.match(sapmaPano, /<figcaption className="vt-pano__not">Temsili gündür; gerçek santral verisi değildir\.<\/figcaption>/, "dipnot tek kısa satır");
  assert.doesNotMatch(sapmaPano, /NUMUNE_TARIH|numuneGun/, "temsili pano gerçek koşu tarihini taşımaz");
  assert.match(g, /canlı panel çıktısı ya da doğruluk sonucu değildir/);
  assert.match(g, /from "\.\/numuneGun"/);
  assert.doesNotMatch(yorumsuz(g), /\d+[.,]\d+|TL|₺/, "panolarda elle yazılmış değer ya da tutar yok");
  const grafik = oku("Grafik.tsx");
  assert.match(grafik, /role="img"/);
  assert.match(grafik, /Örnek santral görünümüdür; canlı panel çıktısı ya da sonuç değildir\./);
  assert.match(grafik, /Temsili örnektir; gerçek santral verisi, canlı panel çıktısı ya da sonuç değildir\./);
  // sapma grafiği: saatlik sütun + sütun genişliğinde yatay program çizgisi; SVG basamak ve dikey bağlantı çizgisi YOK
  assert.match(grafik, /\{temsili \? \(\s*<div className="vt-sutunlar">\{temsili\.map\(\(p\) => <Sutun key=\{p\.saat\} p=\{p\} \/>\)\}<\/div>/);
  const sutun = grafik.slice(grafik.indexOf("function Sutun("), grafik.indexOf("/** Lejant:"));
  assert.match(sutun, /\{gercek < program && <i className=\{`vt-sutun__eksik vt-yz--\$\{program\}`\} \/>\}/, "eksik: yalnız gerçekleşen programın altındaysa");
  assert.match(sutun, /\{gercek > program && <i className=\{`vt-sutun__fazla vt-yz--\$\{gercek\}`\} \/>\}/, "fazla: yalnız gerçekleşen programın üstündeyse");
  assert.match(sutun, /vt-yz--\$\{Math\.min\(program, gercek\)\}/, "sütun gövdesi ikisinden küçüğü");
  assert.match(sutun, /\{program > 0 && <i className=\{`vt-sutun__hedef vt-yz--\$\{program\}`\} \/>\}/, "program çizgisi her dolu saatte");
  assert.doesNotMatch(sutun, /<svg|<path|<line/, "sütun grafiğinde çizgi yolu yok: üst üste binecek dikey çizgi çizilmez");
  assert.doesNotMatch(grafik, /vt-egri--program|adimYolu|farkBloklari/, "çakışan çift basamak çizgisi geri gelmedi");
  assert.match(grafik, /\{tur === "tahmin" && <path className="vt-egri vt-egri--gercek" d=\{cizgiYolu\(gun, "gercek"\)\} \/>\}/, "yumuşak gerçekleşen eğrisi yalnız tahmin grafiğinde");
  // yüzde sınıfları veriyle birebir: temsili günde geçen her sıfırdan büyük değerin kuralı var, artık kural yok
  const veri = oku("temsiliGun.ts");
  const degerler = [...new Set([...veri.matchAll(/(?:program|gercek): ([\d.]+)/g)].map((m) => Math.round(Number(m[1]) * 100)))].filter((n) => n > 0).sort((a, b) => a - b);
  const kurallar = [...oku("vitrin.css").matchAll(/\.vt-yz--(\d+) \{ height: (\d+)%; \}/g)].map((m) => { assert.equal(m[1], m[2]); return Number(m[1]); });
  assert.deepEqual(kurallar, degerler, "vt-yz kuralları temsili günün değerleriyle eşleşmiyor");
  // hero durumsuz: kabukta ve React'te aynı çizilir
  assert.doesNotMatch(oku("Hero.tsx"), /useEffect|useState|window\./);
  assert.match(oku("Hero.tsx"), /<HeroPano \/>/);
});
