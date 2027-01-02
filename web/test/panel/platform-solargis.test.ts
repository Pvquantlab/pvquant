/** Platform Solargis PDF standardı (26.12.2026, ürün sahibi kararı) — bekçi. Platform yönetim uygulamasının TAMAMI (kabuk + on sayfa + detay
 *  görünümleri + satır içi paneller) müşteri paneliyle aynı Solargis Evaluate rapor diline alındı. Bu dosya şunları korur:
 *   1) envanter: platform dosya ve sayfa listesi sabit (yeni dosya bekçinin dışında kalamaz);
 *   2) yerel <select> 0: her açılır liste ui/Secici;
 *   3) eski süs kalmadı: hap, gölge, yuvarlak kart, giriş ailesi sınıfları, çip duvarı;
 *   4) platform.css yalnız platform kabuğuna kapsamlı; jeton tanımlamaz; köşe ≤ 2 px;
 *   5) kimlik işareti («PLATFORM · PVQuant personeli») iki temada keskin ve okunur;
 *   6) Genel bakış rapor yaprağı, durum bantları, özet bandı; «Son işlemler» sütun planı 1440 px'te kesilmez;
 *   7) Denetim izi: müşteri «Denetim kaydı» ile aynı tablo dili; süzgeçler, sayfalama ve arka uç alanları eksiksiz;
 *   8) tablolar: sabit başlık kabı, sayı sütunu sağa; ad–değer listeleri Ek I parametre tablosu;
 *   9) VİTRİN ve GİRİŞ demetlerine sızıntı 0 (platform giriş kapısı dâhil): bu katman onlara ulaşamaz;
 *  10) 26.12.2026 P0 sütunları (Hesap / Abonelik; AC sınırı, Tür / veri, Künye): Solargis sütun planı — sayı başlıkları sağa, on sütunlu santral
 *      tablosu 1440 px'te kabına sığar, etiketler rapor katmanının 2 px köşeli tonlarıyla çizilir; P0'ın kendi testi (yonetim.test) değişmez.
 *  Kaynak metni ve hesap; tarayıcı gerekmez. Tarayıcı denetimi: Fable_2_Gelistirme/kanit/platform_solargis/. */
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { register } from "node:module";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);   // saf rapor parçaları Node'da çizilir (stil içe aktarmazlar)

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { BantHucre, Bildirim, DurumBandi, DurumHucre, GeriBag, Hata } = await import("../../src/features/yonetim/bant.tsx");
const { durumTonu } = await import("../../src/features/yonetim/yardimci.ts");

const KOK = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (yol: string) => readFileSync(join(KOK, yol), "utf8");
const yorumsuzCss = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "");
/** kaynak: blok yorumları (JSX yorumları dâhil) ve tam satır // yorumları atılır */
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const say = (s: string, d: RegExp) => (s.match(d) ?? []).length;
const PLATFORM = "features/yonetim/";
const DOSYALAR = readdirSync(join(KOK, PLATFORM)).sort();
/** oturum açıldıktan sonra çizilen dosyalar (giriş kapısı PlatformGiris.tsx hariç: giriş ekranları sabit yüzdür) */
const KABUK_KAYNAKLARI = DOSYALAR.filter((d) => /\.tsx$/.test(d) && d !== "PlatformGiris.tsx");
const css = yorumsuzCss(oku(PLATFORM + "platform.css"));
const taban = oku("index.css");
const kurallar = (k: string): [string, string][] => [...k.replace(/@media[^{]+\{/g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => [m[1].trim(), m[2]]);

// ---- renk hesabı (WCAG 2.1) ----
const blok = (bas: string) => { const i = taban.indexOf(bas); assert.ok(i >= 0, `blok bulunamadı: ${bas}`); return yorumsuzCss(taban.slice(i, taban.indexOf("\n}", i))); };
const jetonlar = (b: string) => new Map([...b.matchAll(/(?<![a-z0-9-])(--[a-z0-9-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()] as const));
const ACIK = jetonlar(blok(":root {")), KOYU = jetonlar(blok('[data-tema="koyu"] {'));
const renk = (v: string) => { const h = /^#([0-9a-f]{6})$/i.exec(v); assert.ok(h, `renk çözülemedi: ${v}`); return [0, 2, 4].map((i) => parseInt(h[1].slice(i, i + 2), 16)); };
const parlaklik = (c: number[]) => { const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
const kontrast = (a: string, b: string) => { const x = parlaklik(renk(a)), y = parlaklik(renk(b)); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
const ciz = (bilesen: unknown, ozellik: Record<string, unknown>, ...cocuk: unknown[]) => renderToStaticMarkup(createElement(bilesen as never, ozellik as never, ...(cocuk as never[])));

test("envanter: platform dosyaları ve on sayfa sabit; her sayfa kökte çizilir (atlanan görünüm yok)", () => {
  assert.deepEqual(DOSYALAR, ["Abonelik.tsx", "Kullanim.tsx", "Planlar.tsx", "PlatformGiris.tsx", "PlatformKabugu.tsx", "Sistem.tsx", "Yonetim.tsx", "bant.tsx", "ortak.tsx", "platform.css",
    "platformStil.ts", "sayfaListesi.ts", "sayfalar.tsx", "temsil.ts", "yardimci.ts"], "yeni platform dosyası bu listeye ve aşağıdaki taramalara girer");
  const liste = oku(PLATFORM + "sayfaListesi.ts"), kok = oku(PLATFORM + "Yonetim.tsx");
  const sayfalar = [...liste.matchAll(/\{ id: "([a-z]+)", ad: "([^"]+)"/g)].map((m) => `${m[1]}:${m[2]}`);
  assert.deepEqual(sayfalar, ["genel:Genel bakış", "sistem:Sistem", "musteriler:Müşteriler", "kullanim:Kullanım", "kullanicilar:Kullanıcılar", "basvurular:Başvurular", "denetim:Denetim izi",
    "operatorler:Operatörler", "planlar:Planlar", "hesap:Hesabım"]);
  for (const s of sayfalar) assert.match(kok, new RegExp(`\\{sayfa === "${s.split(":")[0]}" &&`), `${s}: kökte çizilir`);
  // detay görünümleri ve satır içi paneller (kipli pencere ve çekmece yok): hepsi aynı dosyalarda, aynı katmanla çizilir
  const s = oku(PLATFORM + "sayfalar.tsx");
  for (const ad of ["function MusteriDetay(", "function KullaniciTablosu(", "function DenetimTablosu(", "function DenetimSatiri(", "function TekSeferlik(", "function IkiAdimKarti(", "function SaglikSeridi("]) assert.ok(s.includes(ad), ad);
  for (const [dosya, ad] of [["Kullanim.tsx", "function KullanimDetay("], ["Kullanim.tsx", "export function KullanimKarti("], ["Abonelik.tsx", "export function AbonelikKarti("], ["Sistem.tsx", "function HizmetSagligiBolumu("],
    ["Sistem.tsx", "function SantralEnvanteri("], ["Sistem.tsx", "function IsKayitlari("], ["Sistem.tsx", "function YekdemFiyatlari("]]) assert.ok(oku(PLATFORM + dosya).includes(ad), `${dosya}: ${ad}`);
  for (const d of KABUK_KAYNAKLARI) assert.doesNotMatch(yorumsuz(oku(PLATFORM + d)), /<dialog\b|role="dialog"|createPortal\(/, `${d}: kipli pencere / çekmece yok (satır içi panel)`);
});

test("platformda yerel <select> 0: on dört açılır liste ui/Secici; seçenekler ve onChange sözleşmesi aynen", () => {
  let secici = 0;
  for (const d of DOSYALAR.filter((x) => /\.tsx?$/.test(x))) {
    const k = yorumsuz(oku(PLATFORM + d));
    assert.doesNotMatch(k, /<select\b|<\/select>|<datalist\b/, `${d}: yerel select / datalist`);
    const n = say(k, /<Secici\b/g); secici += n;
    assert.equal(say(k, /<\/Secici>/g), n, `${d}: her Secici kapanır`);
    if (n > 0) assert.match(oku(PLATFORM + d), /import \{ Secici \} from "\.\.\/\.\.\/ui\/Secici";/, `${d}: Secici src/ui'den`);
    // seçenek öğesi yalnız Secici çocuğu olarak yazılır
    if (n === 0) assert.doesNotMatch(k, /<option\b/, `${d}: Secici dışında option`);
  }
  assert.equal(secici, 14, "platformdaki açılır liste sayısı (Müşteriler 2, Denetim izi 3, Operatörler 2, Sistem 5, Kullanım 1, Abonelik 1)");
  const s = oku(PLATFORM + "sayfalar.tsx"), sis = oku(PLATFORM + "Sistem.tsx");
  // süzgeç değerleri ve seçenek kaynakları değişmedi
  assert.match(s, /<Secici className="girdi" value=\{kapsam\} onChange=\{\(e\) => setKapsam\(e\.target\.value\)\}><option value="">tümü<\/option><option value="platform">platform<\/option><option value="musteri">müşteri<\/option><\/Secici>/);
  assert.match(s, /Object\.entries\(SOZLUK\.eylem\)\.map\(\(\[kod, ad\]\) => <option key=\{kod\} value=\{kod\}>\{ad\}<\/option>\)/);
  assert.match(s, /<Secici className="girdi kucuk" aria-label=\{`\$\{o\.email\} rolü`\} value=\{o\.rol\} disabled=\{o\.id === ben\?\.id\}/, "tablo içi seçici erişilebilir ad taşır; kendi satırında kapalı");
  assert.match(sis, /<Secici className="girdi" value=\{saat\} onChange=\{\(e\) => setSaat\(Number\(e\.target\.value\)\)\}>/);
  assert.match(sis, /<Secici className="girdi" value=\{yalnizHata \? "hata" : ""\} onChange=\{\(e\) => setYalnizHata\(e\.target\.value === "hata"\)\}>/);
});

test("eski süs kalmadı: hap, gölge, yuvarlak köşe, çip duvarı, giriş ailesi ve eski platform sınıfları kabuk kaynaklarında yok", () => {
  for (const d of KABUK_KAYNAKLARI) {
    const k = yorumsuz(oku(PLATFORM + d));
    assert.doesNotMatch(k, /giris-(hata|bilgi|bag|yardim|not)\b/, `${d}: giriş ailesi sınıfı (rapor notu: plat-not, dönüş: plat-geri)`);
    assert.doesNotMatch(k, /plat-(saglik|ayrinti|ust-rozet|yan-rozet|yan-not|cikis|rozet")/, `${d}: eski platform sınıfı`);
    assert.doesNotMatch(k, /rozet-kucuk|className="(?:[\w-]+ )?mono\b|className="uc-not|className="kpi\b|<dl className="kunye"/, `${d}: eski ortak sınıf`);
    assert.doesNotMatch(k, /boxShadow|borderRadius|backdropFilter|textShadow|gradient\(/, `${d}: satır içi gölge, köşe, cam ya da gradyan`);
    assert.doesNotMatch(k, /style=\{\{[^}]*(#[0-9a-fA-F]{3,8}\b|rgba?\()/, `${d}: satır içi ham renk`);
    assert.doesNotMatch(k, /AyrintiCipleri/, `${d}: çip duvarı bileşeni`);
    assert.doesNotMatch(k, /from "(\.\.\/)+(lib\/echarts|lib\/EChart|grafik\/k2)[^"]*"|from "echarts/, `${d}: platformda grafik yok; eklenirse yalnız grafik/rapor kurucusuyla`);
    for (const m of k.matchAll(/<svg[^>]*>[\s\S]*?<\/svg>/g)) assert.doesNotMatch(m[0], /\brx="/, `${d}: simgede yuvarlak köşe`);
  }
  // Genel bakış ve Sistem eski ölçüt kartını (parcalar.Kpi) çizmez; kimlik işareti dışında dolu yüzey yok
  for (const d of ["sayfalar.tsx", "Sistem.tsx"]) assert.doesNotMatch(oku(PLATFORM + d), /import \{[^}]*\bKpi\b[^}]*\} from "\.\.\/sayfalar\/parcalar"/, `${d}: eski ölçüt kartı içe aktarılmaz`);
  // kullanılmayan çip bileşeni ve kuralları kaldırıldı
  assert.ok(!existsSync(join(KOK, "lib/AyrintiCipleri.tsx")));
  assert.doesNotMatch(yorumsuzCss(taban) + css, /plat-ayrinti|plat-saglik|plat-ust-rozet|plat-yan-rozet|plat-cikis/);
});

test("platform.css: yalnız platform kabuğuna kapsamlı; jeton tanımlamaz; köşe ≤ 2 px; gölge yalnız çizgi; 12 px altı punto yok", () => {
  const k = kurallar(css);
  assert.ok(k.length >= 110, `kural sayısı ${k.length}`);
  for (const [sec, govde] of k) {
    for (const kol of sec.split(/,\s*(?=:root)/)) {
      assert.match(kol, /^:root\[data-yuz="platform"\](\[data-tema="(acik|koyu)"\])? \.kabuk\b/, `kapsam dışı seçici «${kol.slice(0, 90)}»`);
      assert.doesNotMatch(kol, /\.giris\b|\.vt\b|\.vt-/, `giriş ya da vitrin seçicisi «${kol.slice(0, 90)}»`);
    }
    for (const m of govde.matchAll(/border-radius:\s*([^;}]+)/g)) assert.match(m[1].trim(), /^(var\(--r(k|-etiket|-hap)?\)|0|[0-2]px)$/, `«${sec.slice(0, 70)}» köşe ${m[1].trim()}`);
    for (const m of govde.matchAll(/box-shadow:\s*([^;}]+)/g)) assert.match(m[1].trim(), /^(none|(inset )?0 0 0 \d+px var\(--[a-z0-9-]+\)|inset -?\d+px 0 0 var\(--[a-z0-9-]+\))$/, `«${sec.slice(0, 70)}» gölge ${m[1].trim()}`);
    for (const m of govde.matchAll(/font-size:\s*([\d.]+)px/g)) assert.ok(Number(m[1]) >= 12, `«${sec.slice(0, 70)}» ${m[1]} px`);
  }
  assert.doesNotMatch(css, /#[0-9a-fA-F]{3,8}\b|\b(rgb|rgba|hsl|hsla)\(|gradient\(|backdrop-filter|text-shadow|drop-shadow\(/, "ham renk, gradyan, cam ya da gölge süzgeci");
  assert.deepEqual([...css.matchAll(/(?:^|[;{\s])(--[a-z0-9-]+)\s*:/g)].map((m) => m[1]), [], "jeton tanımlamaz (tek jeton katmanı index.css)");
  for (const j of new Set([...css.matchAll(/var\((--[a-z0-9-]+)/g)].map((m) => m[1]))) { assert.ok(ACIK.has(j), `${j} index.css açık blokta tanımlı değil`); }
  assert.doesNotMatch(css, /!important/);
  // yükleme: yalnız platformStil.ts, tembel; başka hiçbir kaynak içe aktarmaz
  const iceAktaran: string[] = [];
  const gez = (d: string) => { for (const a of readdirSync(d)) { const y = join(d, a); if (statSync(y).isDirectory()) gez(y); else if (/\.(tsx?|css)$/.test(a) && /(import\s*\(?\s*|@import\s+(url\()?)["'][^"']*platform\.css["']/.test(readFileSync(y, "utf8"))) iceAktaran.push(y.slice(KOK.length)); } };
  gez(KOK);
  assert.deepEqual(iceAktaran, ["features/yonetim/platformStil.ts"], "platform.css'i yalnız platformStil.ts yükler (tembel)");
  assert.match(oku(PLATFORM + "platformStil.ts"), /\.then\(\(\) => import\("\.\/platform\.css"\)\)/);
});

test("kimlik işareti: «PLATFORM · PVQuant personeli» yan menüde ve üst çubukta yazılı, keskin ve iki temada okunur", () => {
  const kabuk = oku(PLATFORM + "PlatformKabugu.tsx");
  assert.match(kabuk, /<div className="plat-kimlik"><b>PLATFORM<\/b><span>PVQuant personeli<\/span><\/div>/);
  assert.match(kabuk, /<span className="plat-ust-kimlik" title="Müşteriler arası yetkili alan"><b>PLATFORM<\/b><span className="plat-ust-kimlik-not"><i aria-hidden="true">·<\/i>PVQuant personeli<\/span><\/span>/);
  assert.match(kabuk, /<div className="kabuk plat-kabuk">/, "müşteri kabuğuyla aynı ızgara ve rapor katmanı");
  // pencerenin tepesinde 3 px mercan kural: yan menü + üst çubuk boyunca; dolu bant ve etiket ters mürekkepte, solda mercan çizgi
  assert.match(css, /\.kabuk \.yan \{ border-top: 3px solid var\(--mercan\); \}/); assert.match(css, /\.kabuk \.ust \{ border-top: 3px solid var\(--mercan\);/);
  for (const sinif of ["plat-kimlik", "plat-ust-kimlik"]) {
    const kural = kurallar(css).find(([sec]) => sec.endsWith(`.kabuk .${sinif}`)); assert.ok(kural, sinif);
    assert.match(kural[1], /background: var\(--vurgu\); color: var\(--vurgu-ustu\);/, `${sinif}: dolu, ters mürekkep`);
    assert.match(kural[1], /box-shadow: inset [34]px 0 0 var\(--mercan\);/, `${sinif}: mercan çizgi`);
    assert.match(kural[1], /border-radius: var\(--rk?\);/, `${sinif}: keskin köşe`);
  }
  for (const [ad, j] of [["açık", ACIK], ["koyu", KOYU]] as const) {
    const al = (n: string) => { const v = j.get(n); assert.ok(v, `${n} ${ad}`); return v; };
    assert.ok(kontrast(al("--vurgu-ustu"), al("--vurgu")) >= 7, `${ad}: kimlik metni ${kontrast(al("--vurgu-ustu"), al("--vurgu")).toFixed(2)} < 7`);
    for (const yuzey of ["--kart", "--zemin", "--vurgu"]) assert.ok(kontrast(al("--mercan"), al(yuzey)) >= 3, `${ad}: mercan kural ${yuzey} üstünde ${kontrast(al("--mercan"), al(yuzey)).toFixed(2)} < 3`);
    assert.ok(kontrast(al("--vurgu"), al("--kart")) >= 7, `${ad}: bant, yan menü yüzeyinden ayrışır`);
  }
  // müşteri kabuğu bu işaretleri taşımaz
  assert.doesNotMatch(oku("shell/Kabuk.tsx"), /plat-kimlik|plat-ust-kimlik|plat-kabuk/);
});

test("saf rapor parçaları: durum bandı ve hücresi hap değil; ad + sözcük yazılı, ton sınıfta; not satırları erişilebilir rol taşır", () => {
  assert.equal(ciz(BantHucre, { ton: "kritik", ad: "Hüküm" }, "Kritik"), '<span class="plat-bant-hucre kritik"><span class="plat-bant-et">Hüküm</span><span class="plat-bant-dg">Kritik</span></span>');
  assert.equal(ciz(BantHucre, {}, "3"), '<span class="plat-bant-hucre notr"><span class="plat-bant-dg">3</span></span>', "ton yoksa nötr çizgi");
  const tiklanir = ciz(DurumBandi, { baslik: "Sistem", title: "Sistem sağlığı", git: "Sistem sağlığı →", onClick: () => {} }, "x");
  assert.equal(tiklanir, '<button type="button" class="plat-bant tikla" title="Sistem sağlığı"><span class="plat-bant-ad">Sistem</span><span class="plat-bant-hucreler">x</span><span class="plat-bant-git">Sistem sağlığı →</span></button>');
  assert.equal(ciz(DurumBandi, { baslik: "Sistem", mesgul: true }, "y"), '<div class="plat-bant" aria-busy="true"><span class="plat-bant-ad">Sistem</span><span class="plat-bant-hucreler">y</span></div>', "tıklanmayan bant düğme değildir");
  assert.equal(ciz(DurumHucre, { ad: "Hava verisi", ton: "dikkat", durum: "Dikkat gerekiyor", alt: "eski kaynak" }),
    '<div class="plat-hucre dikkat"><div class="plat-hucre-ad">Hava verisi</div><div class="plat-hucre-durum">Dikkat gerekiyor</div><div class="plat-hucre-alt">eski kaynak</div></div>');
  assert.equal(ciz(Hata, { m: "Sunucuya ulaşılamadı." }), '<p role="alert" class="plat-not plat-not--hata">Sunucuya ulaşılamadı.</p>'); assert.equal(ciz(Hata, { m: null }), "");
  assert.equal(ciz(Bildirim, { m: "Plan güncellendi." }), '<p role="status" class="plat-not plat-not--bilgi">Plan güncellendi.</p>');
  // sınıf çakışması bekçisi (tarayıcı denetiminde yakalandı: «plat-not bilgi», genel .bilgi simge kuralını alıp 16 px'lik kutuya sıkışıyordu):
  // platform.css'te bir platform sınıfına eklenen HER değiştirici sınıf, ortak stil dosyalarında tek başına kural taşımamalı
  const ortakStil = [taban, oku("shell/rapor.css"), oku("ui/ui.css"), oku("features/genel/genelBakis.css")].map(yorumsuzCss).join("\n");
  const degistiriciler = new Set([...css.matchAll(/\.plat-[a-z0-9-]+\.([a-z][a-z0-9-]*)/g)].map((m) => m[1]).filter((m) => !m.startsWith("plat-")));
  assert.ok(degistiriciler.size >= 6, `değiştirici sınıf: ${[...degistiriciler].join(", ")}`);
  for (const m of degistiriciler) assert.doesNotMatch(ortakStil, new RegExp(`(^|[\\s,>+~}(])\\.${m}(?![\\w-])`, "m"), `«.${m}» ortak stilde tek başına kural taşıyor: platform değiştiricisi olarak kullanılamaz`);
  for (const d of KABUK_KAYNAKLARI) assert.doesNotMatch(oku(PLATFORM + d), /className="[^"]*\bplat-not (hata|bilgi|uyari)\b/, `${d}: öneksiz not değiştiricisi`);
  assert.equal(ciz(GeriBag, { ad: "Müşteriler", onClick: () => {} }), '<button type="button" class="plat-geri">← Müşteriler</button>');
  // ton, uçtan gelen hizmet durumu kodundan sözlük yoluyla türetilir; bilinmeyen kod hiçbir zaman sağlıklı görünmez
  assert.deepEqual(["saglikli", "dikkat", "kritik", "veri_bekleniyor", "dogrulanamadi", "uygulanmiyor", "plan_disi", "bilinmeyen", null].map((kod) => durumTonu(kod)), ["ok", "dikkat", "kritik", "notr", "notr", "notr", "notr", "notr", "notr"]);
  // 2 px anlam çizgisi ve kıl çizgili bant: hap köşesi yok
  for (const sinif of ["plat-bant-hucre", "plat-hucre"]) assert.match(css, new RegExp(`\\.${sinif} \\{[^}]*border-left: 2px solid var\\(--kenar-guclu\\);`), `${sinif}: 2 px çizgi`);
  for (const [ton, jeton] of [["ok", "--basari-metin"], ["dikkat", "--uyari-amber"], ["kritik", "--kritik"]]) for (const sinif of ["plat-bant-hucre", "plat-hucre"]) assert.ok(css.includes(`.${sinif}.${ton} { border-left-color: var(${jeton}); }`), `${sinif}.${ton}`);
  assert.match(css, /\.plat-bant \+ \.plat-bant \{ border-top: 1px solid var\(--kenar-hafif\); \}/, "bantlar arasında kıl çizgi");
});

test("Genel bakış: tek rapor yaprağı — iki durum bandı, beş ölçütlü özet bandı, iki rapor bölümü; «Son işlemler» 1440 px'te kesilmez", () => {
  const s = oku(PLATFORM + "sayfalar.tsx");
  const g = s.slice(s.indexOf("export function GenelBakis("), s.indexOf("// ---------------- Müşteriler"));
  assert.match(g, /<div className="ui plat-gb">\s*<RaporYapragi>/); assert.match(g, /<OzetBandi className="plat-ozet-5" aria-label="Platform özeti">/);
  assert.equal(say(g, /<OzetOlcut /g), 5, "beş ölçüt: Müşteri, Etkin santral, Etkin kullanıcı, Okunmamış başvuru, Açık alarm");
  for (const ad of ["Müşteri", "Etkin santral", "Etkin kullanıcı", "Okunmamış başvuru", "Açık alarm"]) assert.ok(g.includes(`<OzetOlcut etiket="${ad}"`), ad);
  // kritik gösterge sakin: 3 px üst çizgi + yazılı durum; dolgu yok. Hüküm yine uçtan gelen sayıdan
  assert.match(g, /ton=\{alarm && alarm\.acik > 0 \? "kritik" : undefined\}/); assert.match(g, /<Durum ton="kritik">\{sayiTr\(alarm\.musteri\)\} müşteride açık<\/Durum>/);
  assert.match(g, /ton=\{okunmamis > 0 \? "dikkat" : undefined\}/);
  assert.doesNotMatch(g, /<Kpi\b|<Kart\b|className="ızgara/, "yuvarlak ölçüt kartı ve kart ızgarası yok");
  assert.equal(say(g, /<Bolum id="plat-/g), 2); assert.match(g, /<Bolum id="plat-son-islemler" baslik="Son işlemler"/);
  assert.equal(say(g, /<OkBaglanti onClick=/g), 2, "«Tümü» oklu bağlantı (hap düğme değil)");
  const band = s.slice(s.indexOf("function SaglikSeridi("), s.indexOf("export function GenelBakis("));
  assert.equal(say(band, /<DurumBandi baslik="(Sistem|Müşteri hizmeti)" title=/g), 2); assert.equal(say(band, /<Saglik ok=\{/g), 3);
  assert.doesNotMatch(band, /className="rozet|<HizmetDurumu/, "durum bandında hap etiketi yok");
  // sütun planı: sabit yerleşim, toplam genişlik kabı aşmaz; 1440 px görünümde (içerik ≈ 1 096 px) Ayrıntı sütununa ≥ 240 px kalır
  assert.match(css, /\.plat-dk > table\.veri \{ table-layout: fixed; width: 100%; min-width: 0;/);
  // iki plan: geniş (masaüstü) ve sıkı (701–1180 px: dizüstü, tablet). Plan, ortam sorgusunun DIŞINDAKİ ve İÇİNDEKİ kurallardan okunur
  const sutunlar = (kaynak: string) => [1, 2, 3, 4].map((n) => { const m = new RegExp(`\\.plat-dk > table\\.veri th:nth-child\\(${n}\\) \\{ width: ([\\d.]+)(px|%); \\}`).exec(kaynak); assert.ok(m, `sütun ${n}`); return { v: Number(m[1]), birim: m[2] }; });
  const kalan = (plan: { v: number; birim: string }[], kap: number) => kap - plan.reduce((a, x) => a + (x.birim === "px" ? x.v : (x.v / 100) * kap), 0);
  const siki = /@media \(max-width: 1180px\) \{([\s\S]*?)\n\}/.exec(css); assert.ok(siki, "sıkı plan ortam sorgusu");
  const genis = sutunlar(css.slice(0, css.indexOf("@media"))), dar = sutunlar(siki[1]);
  assert.ok(kalan(genis, 1096) >= 240, `geniş plan, kap 1 096 px: Ayrıntı sütununa ${Math.round(kalan(genis, 1096))} px`);
  for (const kap of [884, 680]) assert.ok(kalan(dar, kap) >= 150, `sıkı plan, kap ${kap} px: Ayrıntı sütununa ${Math.round(kalan(dar, kap))} px`);
  assert.match(siki[1], /\.plat-dk \.dk-liste \{ grid-template-columns: minmax\(0, 1fr\); \}/, "dar sütunda açılır liste tek sütun");
  assert.doesNotMatch(siki[1], /\.plat-dk > table\.veri \{ min-width/, "dizüstü ve tablette tablo kendi içinde kaymaz");
  assert.match(css, /@media \(max-width: 700px\) \{\s*:root\[data-yuz="platform"\] \.kabuk \.plat-dk > table\.veri \{ min-width: 700px; \}/, "telefonda tablo kendi kabında kayar; sayfa taşmaz");
});

test("Denetim izi: beş sütunlu Solargis tablosu; arka uç alanlarının tamamı, süzgeçler ve sayfalama korunur; uzun listede başlık sabit", () => {
  const s = oku(PLATFORM + "sayfalar.tsx");
  const t = s.slice(s.indexOf("function DenetimTablosu("), s.indexOf("export function Denetim()"));
  assert.match(t, /<div className=\{`grafik-kaydir dk-tablo plat-dk\$\{sabit \? " tablo-sabit" : ""\}`\}><table className="veri">/);
  assert.match(t, /<thead><tr><th scope="col">Zaman<\/th><th scope="col">İşlem<\/th><th scope="col">Aktör<\/th><th scope="col">Müşteri<\/th><th scope="col">Ayrıntı<\/th><\/tr><\/thead>/);
  // hiçbir alan düşmedi: zaman, kapsam, eylem (ad + kod), aktör (e-posta ya da kimlik), IP, müşteri (ad ya da kimlik), nesne türü ve kimliği, ayrıntı
  for (const alan of ["k.zaman", "k.kapsam", "k.eylem", "k.aktor_eposta", "k.aktor_id", "k.ip", "k.kiraci_ad", "k.tenant_id", "k.nesne_tur", "k.nesne_id", "k.ayrinti"]) assert.ok(t.includes(alan), `${alan} çizilir`);
  assert.match(t, /<span className="dk-islem">\{ad\}<\/span>/); assert.match(t, /\{k\.ip && <span className="dk-kod">IP \{k\.ip\}<\/span>\}/);
  assert.match(t, /<span className="dk-ozet">\{ozet\.map\(/); assert.match(t, /\{kalan\.map\(\(\[alan, deger\]\) => <Fragment key=\{alan\}><dt>\{alanAdi\(alan\)\}<\/dt><dd>\{deger\}<\/dd><\/Fragment>\)\}/);
  assert.doesNotMatch(t, /className="rozet/, "işlem adı gri hap değil, düz metin");
  const d = s.slice(s.indexOf("export function Denetim()"), s.indexOf("// ---------------- Operatörler"));
  assert.match(d, /yonetim\.denetim\(\{ kapsam: kapsam \|\| undefined, eylem: eylem \|\| undefined, tenant_id: tenant \|\| undefined, limit: 100, once_id: onceId \}\)/);
  assert.equal(say(d, /<Secici className="girdi"/g), 3, "üç süzgeç: kapsam, eylem, müşteri");
  assert.match(d, /<DenetimTablosu kayitlar=\{liste\} sabit \/>/);
  assert.match(d, /\{liste\.length >= 100 && <button className="dugme kucuk" style=\{\{ marginTop: 12 \}\} onClick=\{\(\) => getir\(liste\[liste\.length - 1\]\.id\)\}>Daha eski<\/button>\}/);
  // sabit başlık ve Ek I listesi rapor katmanından (müşteri «Denetim kaydı» ile aynı kurallar; kabuk kapsamı platformu da kapsar)
  const rapor = yorumsuzCss(oku("shell/rapor.css"));
  for (const kural of [":where(.kabuk) .tablo-sabit table.veri thead th { position: sticky; top: 0;", ":where(.kabuk) .dk-ayrinti summary {", ":where(.kabuk) .dk-liste {", ":where(.kabuk) .dk-islem {"]) assert.ok(rapor.includes(kural), kural);
});

test("tablolar: uzun listeler sabit başlıklı kapta; sayı sütunları sağa; ad–değer listeleri Ek I parametre tablosu; başlık hiyerarşisi", () => {
  const sabit: Record<string, number> = { "sayfalar.tsx": 5, "Sistem.tsx": 3, "Kullanim.tsx": 2, "Abonelik.tsx": 1 };
  for (const [d, n] of Object.entries(sabit)) assert.ok(say(oku(PLATFORM + d), /className="grafik-kaydir tablo-sabit"/g) >= n, `${d}: sabit başlıklı tablo ≥ ${n}`);
  const sayi: Record<string, number> = { "sayfalar.tsx": 10, "Sistem.tsx": 20, "Kullanim.tsx": 5 };
  for (const [d, n] of Object.entries(sayi)) assert.ok(say(oku(PLATFORM + d), /className="sayi"/g) >= n, `${d}: sayı hücresi ≥ ${n}`);
  for (const d of KABUK_KAYNAKLARI) assert.doesNotMatch(yorumsuz(oku(PLATFORM + d)), /style=\{sol\}|textAlign: "(left|right)"/, `${d}: hiza satır içi değil, sınıftan (.sayi)`);
  assert.ok(css.includes(".kabuk table.veri :is(th, td).sayi { text-align: right; }"));
  // Ek I parametre tablosu (ui/ParametreTablosu): Sistem iki liste, Kullanım özeti, Abonelik iki liste
  assert.equal(say(oku(PLATFORM + "Sistem.tsx"), /<Parametreler etiket=/g), 2); assert.match(oku(PLATFORM + "Sistem.tsx"), /return <div className="ui"><ParametreTablosu satirlar=\{satirlar\} aria-label=\{etiket\} \/><\/div>;/);
  assert.match(oku(PLATFORM + "Kullanim.tsx"), /<div className="ui"><ParametreTablosu aria-label="Bu ayın kullanım sayımları"/);
  assert.equal(say(oku(PLATFORM + "Abonelik.tsx"), /<ParametreTablosu aria-label=/g), 2);
  // alt bölüm başlığı gerçek başlık öğesi (14 px, 600); büyük harfli mikro etiket değil
  for (const d of ["Sistem.tsx", "Planlar.tsx", "Abonelik.tsx"]) assert.match(oku(PLATFORM + d), /<h4 className="(form-tam )?plat-alt-baslik">/, `${d}: alt bölüm başlığı`);
  assert.match(css, /\.plat-alt-baslik \{[^}]*font-size: var\(--tr-etiket\); font-weight: 600;/);
  // Sistem özeti tek bant: hükümler yine uçtan (ton pinleri yonetim.test.ts'te)
  const sis = oku(PLATFORM + "Sistem.tsx");
  assert.match(sis, /<div className="ui plat-ozet-yaprak"><OzetBandi className="plat-ozet-3 plat-ozet-metin" aria-label="Sistem özeti">/); assert.equal(say(sis, /<Olcut etiket=/g), 6);
  assert.match(oku(PLATFORM + "ortak.tsx"), /return <OzetOlcut etiket=\{etiket\} deger=\{deger\} birim=\{birim\} ton=\{ton === "uyari" \? "dikkat" : undefined\} alt=\{alt\} \/>;/, "uyarı tonu sakin dikkat çizgisi: dolgu ve renkli sayı yok");
  assert.equal(say(sis, /<DurumHucre /g), 2); assert.match(sis, /durum=\{hizmetDurumu\(b\.durum\)\.etiket\}/, "durum sözcüğü sözlükten");
});

test("P0 sütun planı (26.12.2026): Hesap / Abonelik ve AC sınırı, Tür / veri, Künye sütunları Solargis dilinde; sayı başlıkları sağa, künye ve zaman sarar", () => {
  const s = oku(PLATFORM + "sayfalar.tsx"), css = yorumsuzCss(oku(PLATFORM + "platform.css")), rapor = yorumsuzCss(oku("shell/rapor.css"));
  const basliklar = (tablo: string) => { const m = new RegExp(`<table className="veri sayisal santral ${tablo}">\\s*<thead><tr>([\\s\\S]*?)</tr></thead>`).exec(s); assert.ok(m, `${tablo} tablosu`); return [...m[1].matchAll(/<th[^>]*>([^<]*)/g)].map((x) => x[1]); };
  // müşteri listesi: on sütun; Hesap ve Abonelik ayrı sütun; «Santral» başlığı P0 testinde sınıfsız iğneli olduğu için sütun sırasıyla sağa yaslanır
  const ml = basliklar("plat-musteriler");
  assert.deepEqual(ml, ["Müşteri", "Plan", "Hesap", "Abonelik", "Santral", "Kurulu güç", "Kullanıcı", "Son giriş", "Oluşturma", ""]);
  assert.match(css, new RegExp(`table\\.veri\\.plat-musteriler th:nth-child\\(${ml.indexOf("Santral") + 1}\\) \\{ text-align: right; \\}`), "Santral başlığı hücreleriyle aynı kenara yaslı");
  assert.match(s, /<td><AbonelikRozet k=\{k\} \/><\/td>\s*<td className="sayi"><LimitRozet kullanim=\{k\.santral\}/, "Santral hücresi sayı sütunu");
  // santral tablosu: on sütun; «AC sınırı» başlığı sağa; künye sütunu kalan genişliği alır ve sarar; son sütun daralır
  const st = basliklar("plat-santraller");
  assert.deepEqual(st, ["Santral", "Kapasite", "AC sınırı", "Tür", "Künye", "Saat dilimi", "Segment", "Son veri", "Son tahmin", "Durum"]);
  assert.match(css, new RegExp(`table\\.veri\\.plat-santraller th:nth-child\\(${st.indexOf("AC sınırı") + 1}\\) \\{ text-align: right; \\}`), "AC sınırı başlığı sağa");
  assert.match(css, new RegExp(`table\\.veri\\.plat-santraller th:nth-child\\(${st.indexOf("Künye") + 1}\\), [^{]*td\\.plat-kunye \\{ width: auto; white-space: normal; min-width: 150px; \\}`), "Künye sütunu esnek");
  assert.match(css, /table\.veri\.plat-santraller :is\(th, td\):last-child \{ width: 1%; \}/, "kalan genişlik künyeye gider, durum sütununa değil");
  assert.match(s, /<td className="sayi plat-ac">\{s\.ac_limit_kw != null \? gucTr\(s\.ac_limit_kw\)/, "AC sınırı sayı sütunu");
  assert.match(css, /td\.plat-ac \.birim \{ display: block; margin-left: 0;/, "«künye» notu sayının altında: rakamlar sağ kenarda hizalı");
  assert.match(s, /<td className="plat-kunye">\{s\.kunye \? <KunyeHucresi k=\{s\.kunye\} \/>/);
  assert.match(s, /<td className="plat-zaman-sar"><Zaman s=\{s\.son_scada\} sar \/><\/td><td className="plat-zaman-sar"><Zaman s=\{s\.son_kosu\} sar \/><\/td>/, "zaman iki satıra kırılır (tarih üstte, saat altta)");
  assert.match(css, /td\.plat-zaman-sar \{ white-space: normal; \}/);
  // künye özeti: sıra P0 ile aynı; her parça bölünmez, satır yalnız ayraçtan sonra kırılır. Platform mini (27.12.2026): parçalar
  // Türkçe etiket ve gg.aa.yyyy ile lib/kunyeEtiket'ten gelir (ham kod ve ISO tarih hücrede basılmaz)
  const kh = s.slice(s.indexOf("function KunyeHucresi("), s.indexOf("function MusteriDetay("));
  assert.match(kh, /const parca = kunyeParcalari\(k\);/);
  assert.doesNotMatch(kh, /\$\{k\.(lisans_durumu|devreye_alma_tarihi|dogrulama|kaynak|gecerli_bas)\}/, "ham alan doğrudan basılmaz");
  assert.match(kh, /parca\.map\(\(p, i\) => <Fragment key=\{i\}><span className="plat-kunye-parca">\{p\}\{i < parca\.length - 1 && " ·"\}<\/span>\{" "\}<\/Fragment>\)/);
  assert.match(css, /\.plat-kunye-parca \{ white-space: nowrap; \}/);
  // tür hücresi: iki satır (tür / veri türü künye puntosunda) + «beyansız» uyarı etiketi; satır içi stil ve eski süs yok
  const p0 = s.slice(s.indexOf("function AbonelikRozet("), s.indexOf("/** Bir kez gösterilen sır")) + s.slice(s.indexOf("function SinifHucresi("), s.indexOf("function MusteriDetay("));
  assert.match(p0, /<span className="plat-sinif" title=/); assert.match(p0, /<div className="kunye-not">\{veriTuruKisa\(sinif\.veri_turu\)\}<\/div>/);
  assert.doesNotMatch(p0, /style=\{|r-hap|box-shadow|className="cip/);
  // etiket tonları rapor katmanından: 2 px köşe, kritik çerçeveli; platform.css bu etiketlere köşe ya da gölge eklemez
  assert.match(rapor, /:where\(\.kabuk\) \.rozet \{[^}]*border-radius: var\(--r-etiket\);/);
  assert.match(rapor, /:where\(\.kabuk\) \.rozet-kritik \{ background: var\(--uyari-zemin\); color: var\(--uyari-metin\); box-shadow: inset 0 0 0 1px var\(--uyari-metin\); \}/);
  for (const sinif of ["rozet-notr", "rozet-ok", "rozet-uyari", "rozet-kritik"]) assert.ok(oku("lib/sozluk.ts").includes(`"${sinif}"`), `abonelik durumu ${sinif} tonunu kullanır`);
  // dizüstü ve tablet: müşteri listesi kabına sığar (oluk 10 px, birim başlığın altında); santral tablosu kendi kabında kayar (sayfa taşmaz)
  const siki = /@media \(max-width: 1180px\) \{([\s\S]*?)\n\}/.exec(css); assert.ok(siki);
  assert.match(siki[1], /table\.veri\.santral\.plat-musteriler th \+ th, [^{]*table\.veri\.santral\.plat-musteriler td \+ td \{ padding-left: 10px; \}/);
  assert.match(siki[1], /table\.veri\.plat-musteriler th \.birim \{ display: block; margin-left: 0; \}/);
});

test("Vitrin ve Giriş demetlerine sızıntı 0: platform katmanı giriş kapısına, müşteri girişine, parola yenilemeye ve vitrine ulaşamaz", () => {
  const disDosyalar: string[] = ["App.tsx", "main.tsx", "fontlar.ts", PLATFORM + "PlatformGiris.tsx"];
  const gez = (d: string) => { for (const a of readdirSync(join(KOK, d))) { const y = d + "/" + a; if (statSync(join(KOK, y)).isDirectory()) gez(y); else if (/\.(tsx?|css)$/.test(a)) disDosyalar.push(y); } };
  gez("features/vitrin"); gez("features/giris");
  assert.ok(disDosyalar.length >= 12, `taranan dış yüz dosyası: ${disDosyalar.length}`);
  for (const d of disDosyalar) {
    const k = oku(d);
    assert.doesNotMatch(k, /platformStil|platform\.css|yonetim\/(ortak|bant|yardimci)|plat-(kimlik|ust-kimlik|bant|hucre|dk|ozet|not|geri|ikili|kabuk)/, `${d}: platform katmanına başvuru`);
    if (d !== "App.tsx") assert.doesNotMatch(k, /panelStil|rapor\.css|ui\/ui\.css|ibm-plex-sans/, `${d}: panel rapor katmanı ya da Plex Sans`);
    if (/\.tsx$/.test(d) && d !== "App.tsx") assert.doesNotMatch(k, /className="kabuk\b/, `${d}: kabuk çizmez (rapor ve platform katmanı .kabuk dışına etki etmez)`);
  }
  const html = readFileSync(join(KOK, "../index.html"), "utf8");
  assert.doesNotMatch(html, /platformStil|platform\.css|panelStil|ibm-plex-sans|rapor\.css/);
  // giriş kapısı .giris ailesinde kalır ve stil istemez; kök, katmanı yalnız oturum varken ister
  const giris = oku(PLATFORM + "PlatformGiris.tsx");
  assert.equal(say(giris, /<div className="giris giris--tek">/g), 2, "platform girişi ve zorunlu iki adım kurulumu giriş ailesinde");
  assert.doesNotMatch(giris, /^import [^\n]*(\.css|ui\/|ortak|bant)/m);
  // index.css: kabuğun yeni sınıfları giriş demetine girmez; platforma özgü kalan her kural giriş kapısına kapsamlı (faz2 bekçisi) ve sabit yüz blokları yerinde
  assert.doesNotMatch(yorumsuzCss(taban), /\.plat-(kimlik|ust-kimlik|bant|hucre|dk|ozet|not|geri|ikili|kabuk|tek-seferlik|suzgec)\b/, "kabuk sınıfları index.css'te tanımlanmaz");
  for (const sec of [':root:where(:has(.giris), :has(.vt)) {', '[data-tema="koyu"]:where(:has(.giris), :has(.vt)) {', ':root[data-yuz="platform"]:has(.giris) {', ':root[data-yuz="platform"][data-tema="acik"]:has(.giris) {']) assert.ok(taban.includes(sec), sec);
  // rapor katmanı ve platform katmanı yalnız .kabuk altında: giriş ve vitrin köklerinde .kabuk yoktur
  const rapor = yorumsuzCss(oku("shell/rapor.css"));
  for (const [sec] of kurallar(rapor)) for (const kol of sec.split(/,\s*(?=:where)/)) assert.ok(kol.startsWith(":where(.kabuk)"), `rapor.css kapsam dışı «${kol.slice(0, 80)}»`);
  // App.tsx bu işte değişmedi: platform parçası ve panel yazıları eskisi gibi ayrı tembel parçalar
  const app = oku("App.tsx");
  assert.match(app, /const Yonetim = lazy\(\(\) => import\("\.\/features\/yonetim\/Yonetim"\)\.then\(\(m\) => \(\{ default: m\.Yonetim \}\)\)\);/);
  assert.equal(app.split('import("./shell/panelStil")').length - 1, 1); assert.doesNotMatch(app, /platformStil/);
});
