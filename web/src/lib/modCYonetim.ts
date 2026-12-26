/** T5-I (21.12.2026) — Mod C yönetim ekranının GÖRÜNÜM MODELİ. Saf modül: DOM yok, ağ yok (Node'da sınanır).
 *
 *  Ekran yalnız GÖSTERİR. Üç ayrı şey ayrı tutulur ve birbirinin yerine yazılmaz:
 *    ön kontrol (kayıtlardan okunan ön şartlar) · tahmin anındaki karar (her tahminde ayrıca verilir) · sahibin onayı (bu ekrandan verilemez).
 *  Sunucunun vermediği hiçbir değer üretilmez: yoksa tire ya da açık bir «yok» cümlesi yazılır; örnek kipte ekran sayı göstermez.
 *  Görünür metinde ekip içi terim, dosya yolu ya da iç kod yoktur. */
import type { ModCAdim, ModCAdimDurumu, ModCDonusProvasi, ModCHarf, ModCKovaMetrik, ModCOnKontrol, ModCYonetim } from "../api/types";
import { gunYaz, sayiBicimi, yuzdeTr, zamanTr } from "./bicim";
import { SERVIS_METNI } from "./modEtiketi";
import { yerelGun } from "./takvim";

export type EkranDurumu = "gizli" | "ornek" | "yukleniyor" | "hazir" | "hata" | "yetki_yok" | "bulunamadi";
export type IstekDurumu = { tur: "bekliyor" } | { tur: "tamam" } | { tur: "hata"; durum?: number };

export const BASLIK = "Mod C yönetimi";
export const BASLIK_NOTU = "yalnız görüntüleme; aktivasyon bu ekrandan yapılmaz";
export const TIRE = "\u2014";

/** Hangi görünüm? Yönetici olmayan oturumda bölüm HİÇ çizilmez ve istek atılmaz (sızıntı yok). Yönetici görünen oturumu sunucu reddederse
 *  (görüntüleme oturumu, rol değişmiş) «yetki_yok»; santral bu hesapta değilse «bulunamadi» — ikisinde de veri gösterilmez. */
export function ekranDurumu(rol: string, ornekKip: boolean, istek: IstekDurumu, veriVar: boolean): EkranDurumu {
  if (rol !== "admin") return "gizli";
  if (ornekKip) return "ornek";
  if (istek.tur === "bekliyor") return "yukleniyor";
  if (istek.tur === "hata") return istek.durum === 403 ? "yetki_yok" : istek.durum === 404 ? "bulunamadi" : "hata";
  return veriVar ? "hazir" : "hata";
}

export const DURUM_METNI: Record<Exclude<EkranDurumu, "gizli" | "hazir" | "yukleniyor">, { bas: string; metin: string }> = {
  ornek: { bas: "Örnek kipte gösterilmez", metin: "Bu bölüm yalnız gerçek kayıtlardan okur; örnek değerler gerçek sonuç gibi gösterilmez. Oturum açtığınızda dolar." },
  hata: { bas: "Şu anda alınamadı", metin: "Sunucu yanıt vermedi ya da yanıt okunamadı. Hiçbir ayar değişmedi; yeniden deneyebilirsiniz." },
  yetki_yok: { bas: "Bu oturumda görüntülenemiyor", metin: "Bu bölüm yalnız yönetici rolüyle ve kendi oturumunuzla açılır. Görüntüleme oturumunda ya da rolünüz değiştiyse kapalıdır." },
  bulunamadi: { bas: "Santral bu hesapta bulunamadı", metin: "Seçili santral oturum açtığınız hesapta görünmüyor. Hesap değiştirdiyseniz santrali yeniden seçin." },
};

const sayi = (v: number | null | undefined, hane = 0): string =>
  v == null || Number.isNaN(v) ? TIRE : sayiBicimi("tr-TR", { minimumFractionDigits: hane, maximumFractionDigits: hane }).format(Number(v.toFixed(hane)));
const tl = (v: number | null | undefined, isaret = false): string => {
  if (v == null || Number.isNaN(v)) return TIRE;
  const n = Math.round(Math.abs(v));
  const on = v < 0 && n !== 0 ? "\u2212" : isaret && v > 0 && n !== 0 ? "+" : "";
  return `${on}${sayi(n)} TL`;
};
const harf = (m: unknown): ModCHarf | null => (m === "A" || m === "B" || m === "C" ? m : null);
export const modAdi = (m: unknown): string => { const h = harf(m); return h ? `Mod ${h} · ${SERVIS_METNI[h]}` : "mod bilinmiyor"; };

export type Rozet = { sinif: "rozet-ok" | "rozet-uyari" | "rozet-notr"; metin: string };
export const ADIM_ROZETI: Record<ModCAdimDurumu, Rozet> = {
  gecti: { sinif: "rozet-ok", metin: "karşılandı" },
  kaldi: { sinif: "rozet-uyari", metin: "karşılanmadı" },
  bilinmiyor: { sinif: "rozet-notr", metin: "ölçülemedi" },
};
export const SONUC_ROZETI: Record<ModCOnKontrol["sonuc"], Rozet> = {
  engel_var: { sinif: "rozet-uyari", metin: "açık engel var" },
  belirsiz: { sinif: "rozet-notr", metin: "ölçülemeyen adım var" },
  on_kosullar_tamam: { sinif: "rozet-ok", metin: "ön şartlar karşılandı" },
};

export type Satir = { etiket: string; deger: string; not?: string; uyari?: boolean };

/** Kart 1 — durum satırları: müşteriye FİİLEN sunulan (son yayımlanmış tahminden), paralel tahmin, ölçüm, model, bağ, onay, anahtar. */
export function durumSatirlari(d: ModCYonetim): Satir[] {
  const tz = d.santral.saat_dilimi || "Europe/Istanbul";
  const s = d.sunulan;
  const sunulan: Satir = s.durum === "yok" || !s.kosu_zamani
    ? { etiket: "Müşteriye sunulan tahmin", deger: "tahmin kaydı yok", not: "Bu santral için yayımlanmış tahmin bulunamadı.", uyari: true }
    : { etiket: "Müşteriye sunulan tahmin", deger: modAdi(s.mod), not: `son tahmin ${zamanTr(s.kosu_zamani, tz)}${s.durum === "eski" ? " · eski: yeni tahmin yok" : ""}`, uyari: s.durum === "eski" };
  const gd = d.geri_donus_gerekcesi;
  const g = d.golge;
  const golge: Satir = g.durum === "yok" || !g.son_kosu
    ? { etiket: "Paralel tahmin (gölge)", deger: "yok", not: "Bu santral için paralel tahmin kaydı bulunmuyor." }
    : { etiket: "Paralel tahmin (gölge)", deger: g.modlar.length ? `Mod ${g.modlar.join(", ")}` : "mod bilinmiyor",
        not: `son başarılı hesap ${zamanTr(g.son_kosu, tz)}${g.durum === "eski" ? " · eski: yeni kayıt yok" : ""} · kanıt amaçlıdır, müşteri tahminini etkilemez`, uyari: g.durum === "eski" };
  const m = d.model;
  const model: Satir = !m.var
    ? { etiket: "Hibrit model", deger: "kayıt yok", not: m.neden ?? undefined }
    : { etiket: "Hibrit model", deger: `${m.etkin ? "etkin" : "onay bekliyor"} · sürüm ${m.surum ?? TIRE}${m.kimlik ? ` · kimlik ${m.kimlik}` : ""}`,
        not: m.yas_gun == null ? undefined : `${sayi(m.yas_gun)} günlük${m.guncel === false ? ` · ${sayi(m.yas_siniri_gun ?? null)} günden eski model güncel sayılmaz` : ""}`,
        uyari: m.guncel === false || !m.etkin };
  const k = d.kalibrasyon;
  const bag: Satir = !k.etkin_var
    ? { etiket: "Kalibrasyon bağı", deger: "etkin kalibrasyon yok", uyari: true }
    : { etiket: "Kalibrasyon bağı", deger: k.bag_uyumlu === true ? "uyumlu" : k.bag_uyumlu === false ? "uyumsuz" : "denetlenemedi",
        not: k.bag_uyumlu === true ? "Hibrit model etkin kalibrasyonla eğitilmiş." : k.bag_uyumlu === false ? "Hibrit model etkin kalibrasyonla eğitilmemiş." : "Model olmadığı için bağ denetlenemedi.",
        uyari: k.bag_uyumlu === false };
  const o = d.santral_onayi;
  const onay: Satir = { etiket: "Santral onayı",
    deger: o.durum === "acik" ? (o.model_eslesiyor === true ? "açık" : "açık, başka model sürümüne ait") : o.durum === "kapali" ? "kapalı" : "kayıt yok",
    not: o.tarih ? `son kayıt ${zamanTr(o.tarih, tz)}` : undefined, uyari: !(o.durum === "acik" && o.model_eslesiyor === true) };
  const an: Satir = { etiket: "Genel anahtar", deger: d.anahtarlar.mod_c_musteri ? "açık" : "kapalı",
    not: "Bütün santralleri kapsar; bu ekrandan değiştirilemez.", uyari: !d.anahtarlar.mod_c_musteri };
  return [
    sunulan,
    { etiket: "Geri dönüş gerekçesi", deger: gd?.metin ?? (gd ? "kayıtlı gerekçe okunamadı" : TIRE),
      not: !gd ? "Kayıtlı bir geri dönüş gerekçesi yok." : s.geri_donus ? "Son tahminde kaydedilen neden: Mod C yerine başka model sunuldu." : "Şu anki ön hükmün nedeni; son tahminde kayıtlı gerekçe yok." },
    golge,
    { etiket: "Son ölçüm", deger: d.veri.son_olcum ? zamanTr(d.veri.son_olcum, tz) : "ölçüm yok", uyari: !d.veri.son_olcum },
    model, bag, onay, an,
    { etiket: "Tahmin anındaki ön hüküm", deger: modAdi(d.bekci_on_hukmu.mod), not: d.bekci_on_hukmu.geri_donus?.metin ? `${d.bekci_on_hukmu.geri_donus.metin}. ${d.bekci_on_hukmu.not}` : d.bekci_on_hukmu.not },
  ];
}

/** Kart 2 — kanıt: tamamlanmış son 30 günün kaçında üç modun da ölçülmüş ortak saati var. 30 gün TEK BAŞINA izin değildir. */
export function kanitOzeti(d: ModCYonetim): { sayac: string; yeterli: boolean; pencere: string; satirlar: Satir[]; neden: string | null; bos: boolean } {
  const k = d.kanit;
  const tz = d.santral.saat_dilimi || "Europe/Istanbul";
  const eksik = k.eksik_gunler;
  const ilkler = eksik.slice(0, 8).map((g) => gunYaz(g)).join(", ");
  const yin = k.yinelenen;
  const celiskili = yin.celiskili_saat + yin.olcum_celiskili_saat;
  const hesapYok = k.durum === "hesaplanamadi";
  return {
    sayac: hesapYok ? TIRE : `${sayi(k.gecerli_gun)} / ${sayi(k.asgari_gun)}`,
    yeterli: !hesapYok && k.gecerli_gun >= k.asgari_gun,
    pencere: `${gunYaz(yerelGun(new Date(k.pencere.bas), tz))} – ${gunYaz(yerelGun(new Date(new Date(k.pencere.bit).getTime() - 1000), tz))}`,   // bitiş dışlayıcı: kapsanan son yerel gün
    neden: k.neden,
    bos: !hesapYok && k.gecerli_gun === 0,
    satirlar: [
      { etiket: "Eşleşmiş farklı gün", deger: hesapYok ? "hesaplanamadı" : `${sayi(k.gecerli_gun)} / ${sayi(k.asgari_gun)}`,
        not: "Üç modun da tahmini ve gündüz ölçümü olan günler. Otuz gün tek başına izin değildir.", uyari: hesapYok || k.gecerli_gun < k.asgari_gun },
      { etiket: "Eksik gün", deger: hesapYok ? TIRE : `${sayi(eksik.length)} gün`,
        not: eksik.length ? `${ilkler}${eksik.length > 8 ? ` ve ${sayi(eksik.length - 8)} gün daha` : ""}. Eksik gün başarı sayılmaz.` : "Pencerenin her gününde eşleşmiş ölçüm var.", uyari: eksik.length > 0 },
      { etiket: "Yinelenen kayıt", deger: `${sayi(yin.tekrar_grubu)} yinelenen · ${sayi(celiskili)} çelişkili`,
        not: celiskili ? "Çelişen kayıtlar karşılaştırmaya girmedi." : "Yinelenen kayıt günü ikinci kez saymaz.", uyari: celiskili > 0 },
      { etiket: "Paralel tahminde eksik mod", deger: k.eksik_mod.length ? k.eksik_mod.map((m) => `Mod ${m}`).join(", ") : "yok",
        not: k.eksik_mod.length ? "İki modun sonucu üç modun sonucu sayılmaz." : undefined, uyari: k.eksik_mod.length > 0 },
    ],
  };
}
export type MetrikSatiri = { mod: ModCHarf; ad: string; hata: string; sapma: string; fark: string; kapsama: string; genislik: string; maliyet: string; maliyetFark: string };
export type MetrikTablosu = { kova: string; baslik: string; durum: "var" | "yok"; neden: string | null; alt: string | null; satirlar: MetrikSatiri[] };
const KOVA_BASLIK: Record<string, string> = { "00-24": "İlk 24 saat", "24-48": "24–48 saat" };

/** Kart 3 — A/B/C hata ve aralık ölçümleri (aynı ortak saatlerde) + dengesizlik maliyeti farkı (yalnız ilk tabloda; B'ye göre). */
export function metrikTablolari(d: ModCYonetim): MetrikTablosu[] {
  const kovalar = Object.entries(d.metrikler.kovalar ?? {}).sort(([a], [b]) => a.localeCompare(b));
  const f = d.maliyet;
  return kovalar.map(([kova, k]: [string, ModCKovaMetrik], sira) => {
    const baslik = KOVA_BASLIK[kova] ?? `${kova} saat`;
    if (k.durum !== "var") return { kova, baslik, durum: "yok", neden: k.neden ?? "Üç modun ortak ölçülmüş saati yok.", alt: null, satirlar: [] };
    const satirlar = (["A", "B", "C"] as const).map((m): MetrikSatiri => {
      const x = k.mod?.[m]; const b = k.bant?.mod?.[m];
      const mt = sira === 0 && f.durum === "var" ? f.mod_tl?.[m] : undefined;
      const mf = sira === 0 && f.durum === "var" && m !== "B" ? f.fark_tl?.[`B-${m}` as "B-A" | "B-C"]   /* T5-Ek2: B − aday */ : undefined;
      return { mod: m, ad: `Mod ${m}`, hata: yuzdeTr(x?.wmape_pct, 1), sapma: yuzdeTr(x?.sapma_pct, 1, true),
               fark: m === "B" ? "referans" : x?.fark_pt == null ? TIRE : `${x.fark_pt > 0 ? "+" : x.fark_pt < 0 ? "\u2212" : ""}${sayi(Math.abs(x.fark_pt), 1)} puan`,
               kapsama: yuzdeTr(b?.picp80_pct, 0), genislik: b?.genislik_kw == null ? TIRE : `${sayi(b.genislik_kw)} kW`,
               maliyet: sira === 0 ? tl(mt ?? null) : TIRE, maliyetFark: m === "B" ? (sira === 0 && f.durum === "var" ? "referans" : TIRE) : tl(mf ?? null, true) };
    });
    return { kova, baslik, durum: "var", neden: null, alt: `${sayi(k.n ?? null)} ortak saat · ${sayi(k.gun ?? null)} gün`, satirlar };
  });
}
export function maliyetNotu(d: ModCYonetim): string {
  const f = d.maliyet;
  if (f.durum === "var") return `Dengesizlik maliyeti ${sayi(f.saat ?? null)} ortak saatte hesaplandı; fark Mod B eksi adaydır; artı fark adayın varsayımsal maliyetinin B'den düşük olduğunu gösterir, kazanç değildir. ${f.uyari ?? ""}`.trim();
  return f.neden ? `Dengesizlik maliyeti farkı: ${f.neden.charAt(0).toLocaleLowerCase("tr-TR")}${f.neden.slice(1)}.` : "Dengesizlik maliyeti farkı hesaplanamadı.";
}

export type AdimSatiri = { kod: string; ad: string; rozet: Rozet; deger: string; aciklama: string };
export function onKontrolGorunumu(ok: ModCOnKontrol): { rozet: Rozet; adimlar: AdimSatiri[]; ayrim: Satir[]; not: string; izinNotu: string } {
  return {
    rozet: SONUC_ROZETI[ok.sonuc] ?? SONUC_ROZETI.belirsiz,
    adimlar: ok.adimlar.map((a: ModCAdim) => ({ kod: a.kod, ad: a.ad, rozet: ADIM_ROZETI[a.durum] ?? ADIM_ROZETI.bilinmiyor, deger: a.deger ?? TIRE, aciklama: a.aciklama })),
    ayrim: [
      { etiket: "Ön kontrol", deger: ok.ayrim.on_kontrol },
      { etiket: "Tahmin anındaki karar", deger: ok.ayrim.calisma_zamani },
      { etiket: "Sahibin onayı", deger: ok.ayrim.kullanici_onayi },
    ],
    not: ok.not,
    izinNotu: "Ön kontrol izin vermez: sonucu ne olursa olsun bu ekran Mod C'yi açmaz.",
  };
}

export type ProvaSatiri = { kod: string; ad: string; aciklama: string; sonuc: string; gerekce: string; doner: boolean };
export function provaGorunumu(p: ModCDonusProvasi): { satirlar: ProvaSatiri[]; ozet: string; hazir: Satir; not: string } {
  return {
    satirlar: p.yollar.map((y) => ({ kod: y.kod, ad: y.ad, aciklama: y.aciklama, sonuc: modAdi(y.sonuc_modu), gerekce: y.geri_donus?.metin ?? TIRE, doner: y.b_ye_doner })),
    ozet: p.hepsi_b_ye_doner ? "Dört yolun dördünde de bir sonraki tahmin kalibre modelle (Mod B) verilir." : "Bazı yollar Mod B'ye döndürmüyor; satırları inceleyin.",
    hazir: { etiket: "Dönülecek model", deger: p.b_hazir.durum ? "hazır" : "hazır değil", not: p.b_hazir.aciklama, uyari: !p.b_hazir.durum },
    not: p.not,
  };
}

/** Değerlendirme özeti dosyası: sunucunun ürettiği düz metin; dosya adı santral ve okuma zamanından (yerel gün). */
export function ozetDosyasi(d: ModCYonetim): { ad: string; icerik: string } {
  const gun = d.zaman.slice(0, 10);
  return { ad: `mod-c-degerlendirme-ozeti-${d.santral.id.slice(0, 8)}-${gun}.txt`, icerik: `${d.ozet_metni}\n\nOkuma zamanı: ${zamanTr(d.zaman, d.santral.saat_dilimi || "Europe/Istanbul")}\nYalnız görüntüleme: bu özet hiçbir ayarı değiştirmez.\n` };
}

/** Hesap ya da santral değişince eldeki yanıt YENİ bağlama taşınmaz: yanıtın santrali istenen santral değilse gösterilmez. */
export function yanitGecerli(d: { santral: { id: string } } | null | undefined, plantId: string): boolean {
  return !!d && d.santral.id === plantId;
}
