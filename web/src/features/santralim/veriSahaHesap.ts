/** Faz 1 (25.12.2026) — «Veri ve Saha Bağlantısı» sekmesinin sözlükleri ve saf hesapları. React ve tarayıcı yok: Node'da doğrudan sınanır.
 *  Sözlükler Santralim.tsx'ten AYNEN taşındı (sekmenin sunum bileşenleri ayrı dosyaya çıktığı için ortak modül); metin ve davranış değişmedi. */
import type { EdgeToplayici, KunyeAlan, KunyeDurum, PilotDurum, PilotHazirlik, PilotKapi, Sensorler, VeriYolu, VeriYoluEtkin, VeriYoluOzet } from "../../api/types";
import { tarihBicimi } from "../../lib/bicim";

// ---------------------------------------------------------------- sözlükler (Santralim.tsx'ten taşındı)
/** v2.542 (P8b-2, IH-092): sensör envanteri seçenekleri — performans_service.SENSOR_TURLERI / OLCUMLER ile birebir (sunucu yanıtı varsa o esas). */
export const SENSOR_TURLERI: Record<string, string> = { piranometre: "Piranometre (termopil)", referans_hucre: "Referans hücre (fotovoltaik)", uydu: "Uydu türevli ışınım (saha sensörü değil)",
  modul_sicaklik: "Modül sıcaklık sensörü", meteo_istasyonu: "Meteoroloji istasyonu (hava sıcaklığı, rüzgâr)" };
export const OLCUMLER: Record<string, string> = { poa: "düzlem-içi ışınım (POA)", ghi: "yatay ışınım (GHI)", t_module: "modül sıcaklığı", t_air: "hava sıcaklığı", wind: "rüzgâr hızı" };
export const OLCUM_SECENEKLERI: Record<string, string[]> = { piranometre: ["poa", "ghi"], referans_hucre: ["poa", "ghi"], uydu: ["ghi", "poa"], modul_sicaklik: ["t_module"], meteo_istasyonu: ["t_air", "wind"] };
export const SENSOR_DURUM: Record<string, string> = { gecti: "Vadesi geçti", yaklasiyor: "Vade yaklaşıyor", uygun: "Uygun", tarih_yok: "Tarih yok" };
export type SensorForm = { tur: string; olcum: string; marka_model: string; seri_no: string; sinif: string; kalibrasyon_tarihi: string; periyot: string };
export const SENSOR_FORM_BOS: SensorForm = { tur: "piranometre", olcum: "poa", marka_model: "", seri_no: "", sinif: "", kalibrasyon_tarihi: "", periyot: "24" };
export const gunKisa = (iso: string) => tarihBicimi("tr-TR", { day: "numeric", month: "short", year: "numeric" }).format(new Date(iso.slice(0, 10) + "T00:00:00"));
export const anKisa = (iso: string) => tarihBicimi("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));   // v2.557: çekiş/alınma anı (yerel saat)
/** v2.641 (02A-B10): ölçüm sınırı seçenekleri — kaynak kıyası ve referans kıyası aynı listeyi kullanır (api kaynak_secim.SINIR_ETIKET ile birebir) */
export const SINIR_SECENEK = [["inverter_ac", "inverter AC çıkışı"], ["plant_gross_ac", "tesis brüt AC"], ["pcc_net", "bağlantı noktası net"], ["settlement", "uzlaştırma sayacı"]] as const;
export const KAYNAK_ETIKET: Record<string, string> = { fusionsolar: "FusionSolar bulutu", scada_dosya: "SCADA dosyası", sayac_dosya: "sayaç dosyası", iec104: "IEC 104", modbus_sunspec: "Modbus / SunSpec", epias_seffaflik: "EPİAŞ Şeffaflık", bulut: "bulut API" };   // v2.550: gölge kartı; kod müşteri yüzüne çıkmaz
/** 08.11 inceleme II (faz 4): bağlantı sınaması durum adları — anlık sonuç ve kalıcı «son sınama» satırı aynı sözlüğü kullanır */
export const SINAMA_ETIKET: Record<string, string> = { ok: "bağlantı başarılı", kismi: "cihaza erişildi, inverter modeli yok", veri_modeli_yok: "cihaza erişildi, veri modeli desteklenmiyor", protokol_yaniti_yok: "istasyona ulaşıldı, 104 onayı yok", kimlik_hatasi: "kimlik doğrulanamadı", saglayici_desteklenmiyor: "sağlayıcı desteklenmiyor", saglayici_kapandi: "üretici API'si kapandı", onay_yok: "onay yok", adres_reddedildi: "adres reddedildi", ayar_hatasi: "ayar hatası", baglanti_hatasi: "ulaşılamadı" };
export const PILOT_DURUM: Record<string, string> = { dogrulandi: "doğrulandı", eski: "onay yenilenmeli", beyan: "beyan, onay bekliyor", varsayilan: "varsayılan", eksik: "girilmemiş" };
/** §54: değer eski params alanından (isletmeye_giris / ara anahtar) geliyorsa — tarihli kayda taşıma yalnız açık onayla, otomatik değil. */
export function eskiAlanMi(a: { deger: unknown; teknik_kaynak?: string | null }): boolean { return a.deger != null && !!a.teknik_kaynak && a.teknik_kaynak.startsWith("params_json."); }
export const PILOT_GUVEN: Record<string, string> = { yuksek: "yüksek", orta: "orta", dusuk: "düşük" };
/** 10.11 inceleme: tür düzeyindeki «bağlantı henüz kurulmadı» etiketi, santralin kendi bağlantı durumuyla çelişmesin.
 *  Santralin beyan ettiği türde tek durum kodu (baglanti_durumu) gösterilir; diğer türlerde tür etiketi kalır. */
export function yolDurumu(vy: VeriYoluOzet, y: VeriYolu): { etiket: string; ok: boolean } {
  if (y.durum === "kurulmadi" && vy.beyan?.tur === y.tur && vy.baglanti_durumu) return { etiket: vy.baglanti_durumu.etiket, ok: vy.baglanti_durumu.kod === "veri_akisi" || vy.baglanti_durumu.kod === "veri_akisi_toplayici" };   // v2.640: toplayıcı akışı ayrı kod
  return { etiket: y.durum_etiketi, ok: y.durum === "mevcut" };
}
export const buyukBas = (s: string) => (s ? s.charAt(0).toLocaleUpperCase("tr-TR") + s.slice(1) : s);

// ---------------------------------------------------------------- hedef bağlantı formu ↔ sunucu durumu
// Form sunucu yanıtından bu eşlemeyle dolar ve aynı gövdeyle kaydedilir; «kaydedilecek değişiklik var mı» sorusu da aynı gövdeden yanıtlanır.
export type HedefFormu = { tur: string; saglayici: string; periyot: string; onay: boolean; not: string; cekis: boolean; startdt: boolean };   // v2.548: startdt = IEC 104 sahip onayı
export type BaglantiFormu = { host: string; port: string; birim: string; zaman: string; profil: string; ca: string; cihazlar: string };   // v2.554: ca = IEC 104 ortak adres · v2.552 (S2): kayıt haritası · v2.545: Modbus TCP/SunSpec hedefi
export const HEDEF_FORMU_BOS: HedefFormu = { tur: "", saglayici: "", periyot: "", onay: false, not: "", cekis: false, startdt: false };
export const BAGLANTI_FORMU_BOS: BaglantiFormu = { host: "", port: "502", birim: "1", zaman: "", profil: "sunspec", ca: "1", cihazlar: "" };
export function hedefFormu(v: VeriYoluOzet | null): HedefFormu {
  return v?.beyan ? { tur: v.beyan.tur, saglayici: v.beyan.saglayici ?? "", periyot: v.beyan.periyot_dk != null ? String(v.beyan.periyot_dk) : "", onay: v.beyan.salt_okuma_onayi, not: v.beyan.not ?? "", cekis: !!v.beyan.ornekleme_acik, startdt: !!v.beyan.startdt_onayi } : { ...HEDEF_FORMU_BOS };
}
export function baglantiFormu(v: VeriYoluOzet | null): BaglantiFormu {
  const b = v?.beyan?.baglanti;
  return b ? { host: b.host, port: String(b.port), birim: String(b.birim ?? 1), zaman: b.zaman_asimi_sn != null ? String(b.zaman_asimi_sn) : "", profil: b.profil ?? "sunspec", ca: v?.beyan?.iec104?.ca != null ? String(v.beyan.iec104.ca) : "1", cihazlar: (b.cihazlar ?? []).map((c) => String(c.birim)).join(", ") }
    : { ...BAGLANTI_FORMU_BOS, port: v?.beyan?.tur === "iec104" ? "2404" : "502" };   // v2.549 (D3): zaman aşımı bağlantı başına
}
/** PUT /veri-yolu gövdesi (yalnız okuma onayı, çekiş kararı, protokol adresi). Kimlik bilgisi bu gövdede YOKTUR. */
export function hedefGovdesi(vyf: HedefFormu, vyb: BaglantiFormu) {
  return { tur: vyf.tur || null, saglayici: vyf.saglayici || null, periyot_dk: vyf.periyot ? Number(vyf.periyot) : null, salt_okuma_onayi: vyf.onay, not: vyf.not || null, ornekleme_acik: vyf.cekis, startdt_onayi: vyf.tur === "iec104" && vyf.onay && vyf.startdt, iec104: vyf.tur === "iec104" ? { ca: vyb.ca ? Number(vyb.ca) : 1 } : null,
    baglanti: (vyf.tur === "modbus_sunspec" || vyf.tur === "iec104") && vyb.host.trim() ? { host: vyb.host.trim(), port: vyb.port ? Number(vyb.port) : null, birim: vyf.tur === "modbus_sunspec" && vyb.birim ? Number(vyb.birim) : null, zaman_asimi_sn: vyb.zaman ? Number(vyb.zaman) : null, profil: vyf.tur === "modbus_sunspec" ? vyb.profil || "sunspec" : null, cihazlar: vyf.tur === "modbus_sunspec" && vyb.cihazlar.trim() ? vyb.cihazlar.split(/[,;\s]+/).filter(Boolean).map((x) => ({ birim: Number(x) })) : undefined } : null };
}
/** Form, sunucudaki kayıttan farklı bir gövde üretiyor mu? (alan sırası sabit olduğundan dize kıyası yeterli) */
export function hedefDegisti(vyf: HedefFormu, vyb: BaglantiFormu, v: VeriYoluOzet | null): boolean {
  return JSON.stringify(hedefGovdesi(vyf, vyb)) !== JSON.stringify(hedefGovdesi(hedefFormu(v), baglantiFormu(v)));
}

export interface HedefDugmeleri {
  kaydet: { pasif: boolean; ipucu: string };
  kaldir: { gorunur: boolean };
  /** eylem null: sınanacak bağlantı yok (düğme pasif ve nedenini söyler) */
  sina: { etiket: string; pasif: boolean; ipucu: string; eylem: "cihaz" | "bulut" | null };
}
/** Kart 1 eylem satırı: kaydet yalnız hedef seçiliyken ve kayıttan fark varken; kaldır yalnız seçim ya da kayıt varken; sınama yalnız sınanabilir bağlantıda. */
export function hedefDugmeleri(g: { vy: VeriYoluOzet; vyf: HedefFormu; vyb: BaglantiFormu; sinaniyor: boolean; kimlikDolu: boolean; kimlikKayitli: boolean; kimlikDegistir: boolean }): HedefDugmeleri {
  const { vy, vyf, vyb } = g; const b = vy.beyan;
  const degisti = hedefDegisti(vyf, vyb, vy);
  const kaydet = { pasif: !vyf.tur || !degisti, ipucu: !vyf.tur ? "Önce bir hedef seçin" : degisti ? "" : "Kaydedilecek değişiklik yok" };
  const kaldir = { gorunur: !!b || !!vyf.tur };
  const etiketBekle = (e: string) => (g.sinaniyor ? "Sınanıyor…" : e);
  if ((b?.tur === "modbus_sunspec" || b?.tur === "iec104") && vyf.tur === b.tur && b.baglanti) {
    const gi = !!(b.startdt_onayi && b.nokta_tablosu?.length);
    return { kaydet, kaldir, sina: { eylem: "cihaz", pasif: g.sinaniyor || !b.salt_okuma_onayi,
      etiket: etiketBekle(b.tur === "iec104" ? (gi ? "Noktaları oku" : "Ulaşılabilirliği sına") : "Bağlantıyı sına"),
      ipucu: !b.salt_okuma_onayi ? "Önce «yalnızca veri okunmasını onaylıyorum» kutusunu işaretleyip kaydedin"
        : b.tur === "iec104" ? (gi ? "STARTDT gönderilir ve genel sorgulama (yalnız tip 100) ile noktalar okunup tabloyla eşlenir; komut gönderilmez" : b.startdt_onayi ? "Kayıtlı adrese bağlanılır ve STARTDT gönderilir (sahip onayı var); komut gönderilmez, veri okunmaz" : "Kayıtlı adrese yalnız TCP bağlantısı açılır; STARTDT gönderilmez (istasyonun SCADA oturumunu etkilememek için)")
        : "Kayıtlı adres, port ve birimle cihaza yalnız okuma amaçlı bağlanır (Modbus fonksiyon 3); veri çekişi başlatmaz" } };
  }
  const sg = vy.bulut?.saglayicilar.find((x) => x.kod === vyf.saglayici);
  if (b?.tur === "inverter_bulut_api" && vyf.tur === "inverter_bulut_api" && sg && sg.durum !== "kapandi" && sg.elle_giris !== false && (g.kimlikDegistir || !g.kimlikKayitli)) {
    return { kaydet, kaldir, sina: { eylem: "bulut", pasif: g.sinaniyor || !b.salt_okuma_onayi || !g.kimlikDolu, etiket: etiketBekle("Bulut bağlantısını sına"),
      ipucu: b.salt_okuma_onayi ? "Girilen kimlikle giriş yapılır ve santral listesi okunur; anahtar kaydedilmez, veri çekişi başlamaz" : "Önce «yalnızca veri okunmasını onaylıyorum» kutusunu işaretleyip kaydedin" } };
  }
  return { kaydet, kaldir, sina: { eylem: null, pasif: true, etiket: "Bağlantıyı sına", ipucu: "Sınanacak cihaz bağlantısı tanımlı değil" } };
}

// ---------------------------------------------------------------- özet şeridi (dört atlama hücresi; tümü gerçek yanıttan)
export type OzetTon = "ok" | "uyari" | "notr";
export interface OzetHucresi { kod: "kaynak" | "kunye" | "sensor" | "saha"; ad: string; deger: string; rozet?: { metin: string; ton: OzetTon }; alt: string }
const KUNYE_SIRA: KunyeDurum[] = ["eksik", "varsayilan", "beyan", "eski"];
const KUNYE_SAYIM_ADI: Record<KunyeDurum, string> = { dogrulandi: "onaylı", eksik: "eksik", varsayilan: "varsayılan", beyan: "onay bekliyor", eski: "onay yenilenmeli" };
export function kunyeSayimi(alanlar: Record<string, KunyeAlan>): { toplam: number; onayli: number; ozet: string } {
  const liste = Object.values(alanlar); const say = (d: KunyeDurum) => liste.filter((a) => a.durum === d).length;
  return { toplam: liste.length, onayli: say("dogrulandi"), ozet: KUNYE_SIRA.filter((d) => say(d) > 0).map((d) => `${say(d)} ${KUNYE_SAYIM_ADI[d]}`).join(" · ") };
}
export function tazelikTonu(e: VeriYoluEtkin): OzetTon {
  return e.tazelik === "guncel" ? (e.birim_dogrulandi === false ? "notr" : "ok") : e.tazelik === "gecikmis" || e.tazelik === "dosya_eski" ? "uyari" : "notr";
}
/** Özet şeridi için tek satırlık kısa durum: «16 gün eski», «güncel», «gecikmiş», «tanımlı değil». Uzun veri cümlesi defter tablosundadır. */
export function kisaTazelik(e: VeriYoluEtkin): { metin: string; ton: OzetTon } {
  if (!e.tanimli) return { metin: "tanımlı değil", ton: "notr" };
  const ton = tazelikTonu(e);
  if (e.tazelik === "dosya" || e.tazelik === "dosya_eski") return { metin: e.yas_saat == null ? e.tazelik_etiketi : e.yas_saat < 24 ? `${Math.max(1, Math.round(e.yas_saat))} saat eski` : `${Math.round(e.yas_saat / 24)} gün eski`, ton };
  return { metin: e.tazelik === "guncel" ? "güncel" : e.tazelik === "gecikmis" ? "gecikmiş" : "veri yok", ton };
}
export function ozetSeridi(g: { vy: VeriYoluOzet | null; vyDurum: "bekliyor" | "tamam" | "hata"; pilotHaz: PilotHazirlik | null | undefined; sens: Sensorler | null; pilot: PilotDurum | null; edge: { toplayicilar: EdgeToplayici[] } | null }): OzetHucresi[] {
  const bekle = "yükleniyor…";
  const kaynaklar = g.vy?.etkin ?? []; const ilk = kaynaklar.find((e) => e.tanimli) ?? kaynaklar[0];
  const kaynak: OzetHucresi = !g.vy ? { kod: "kaynak", ad: "Veri kaynağı", deger: "—", alt: g.vyDurum === "hata" ? "bilgi alınamadı" : bekle }
    : !ilk ? { kod: "kaynak", ad: "Veri kaynağı", deger: "Veri gelmedi", alt: "etkin kaynak yok" }
    : { kod: "kaynak", ad: "Veri kaynağı", deger: ilk.etiket, rozet: kisaTazelik(ilk),
        alt: [ilk.son_olcum ? `Son ölçüm: ${gunKisa(ilk.son_olcum)}` : ilk.son ? `Son veri: ${gunKisa(ilk.son)}` : "ölçüm yok", kaynaklar.length > 1 ? `+${kaynaklar.length - 1} kaynak` : ""].filter(Boolean).join(" · ") };
  const ks = g.pilotHaz ? kunyeSayimi(g.pilotHaz.kunye.alanlar) : null;
  const kunye: OzetHucresi = ks ? { kod: "kunye", ad: "Santral bilgileri", deger: `${ks.onayli} / ${ks.toplam} onaylı`, rozet: ks.onayli === ks.toplam ? { metin: "tam", ton: "ok" } : undefined, alt: ks.ozet || "tüm alanlar onaylı" }
    : { kod: "kunye", ad: "Santral bilgileri", deger: "—", alt: g.pilotHaz === undefined ? bekle : "bilgi alınamadı" };
  const sensor: OzetHucresi = g.sens ? { kod: "sensor", ad: "Sensör envanteri", deger: `${g.sens.sensorler.length} sensör`, alt: g.sens.isinim.duzlem ? (g.sens.isinim.duzlem === "poa" ? "Düzlem-içi ışınım" : "Yatay ışınım") : "Işınım sensörü yok" }
    : { kod: "sensor", ad: "Sensör envanteri", deger: "—", alt: bekle };
  const etkin = (g.edge?.toplayicilar ?? []).filter((t) => t.durum === "etkin");
  const saha: OzetHucresi = g.pilot ? { kod: "saha", ad: "Canlı saha bağlantısı", deger: etkin.length ? (etkin.some((t) => t.son_gorulme) ? "Toplayıcı veri gönderiyor" : "Toplayıcı tanımlı") : "Kurulmadı",
        alt: g.pilot.p0_acik.length ? `${g.pilot.p0_acik.length} açık ön şart` : "ön şartlar tamam" }
    : { kod: "saha", ad: "Canlı saha bağlantısı", deger: "—", alt: "ön şart bilgisi yok" };
  return [kaynak, kunye, sensor, saha];
}

// ---------------------------------------------------------------- Kart 3: santral künyesi satırı
export const KUNYE_ROZET: Record<KunyeDurum, { etiket: string; ton: OzetTon }> = { dogrulandi: { etiket: "Onaylı", ton: "ok" }, eski: { etiket: "Onay yenilenmeli", ton: "uyari" }, beyan: { etiket: "Onay bekliyor", ton: "notr" }, varsayilan: { etiket: "Varsayılan", ton: "notr" }, eksik: { etiket: "Eksik", ton: "uyari" } };
export const KUNYE_YAZILABILIR = ["panel_tipi", "izleyici", "devreye_alma_tarihi"] as const;
export const KUNYE_SECENEK: Record<string, { bos: string; secenekler: [string, string][] }> = {
  panel_tipi: { bos: "panel tipi seçin", secenekler: [["monofacial", "tek yüzlü"], ["bifacial", "çift yüzlü"]] },
  izleyici: { bos: "izleyici seçin", secenekler: [["sabit", "sabit eğim"], ["tek_eksen", "tek eksenli izleyici"]] } };
/** duzenle: satır içi düzenleyici açılır (değer girilir ve onaylanır) · onayla: mevcut değer tek tıkla onaylanır ·
 *  tarihli: değer tarihli santral bilgilerinden girilir (bu karttan yazılamaz) · onayli: yapılacak iş yok */
export type KunyeIslem = "duzenle" | "onayla" | "tarihli" | "onayli";
/** Görünen değer için ISO günü Türkçe rapor biçimine çevirir (2024-03-18 → 18.03.2024). Yalnız GÖSTERİM: sunucuya giden değer ISO kalır. */
export const tarihTr = (deger: string) => deger.replace(/^(\d{4})-(\d{2})-(\d{2})$/, "$3.$2.$1");
export function kunyeDegeri(a: KunyeAlan): string | null {
  return a.deger == null ? null : typeof a.deger === "boolean" ? (a.deger ? "evet" : "hayır") : tarihTr(a.deger_etiketi ?? String(a.deger));
}
/** Her satırın soluk kaynak etiketi: sunucunun kaynağı; kaynak yoksa varsayılan değerde «varsayılan». Hiçbir satır etiketsiz kalmaz. */
export function kunyeKaynagi(a: KunyeAlan): string {
  return a.kaynak ?? (a.durum === "varsayilan" ? "varsayılan" : "kaynak belirtilmemiş");
}
export function kunyeIslemi(ad: string, a: KunyeAlan): KunyeIslem {
  if (a.durum === "dogrulandi") return "onayli";
  if ((KUNYE_YAZILABILIR as readonly string[]).includes(ad)) return "duzenle";
  return (a.durum === "beyan" || a.durum === "eski") && a.deger != null ? "onayla" : "tarihli";
}

// ---------------------------------------------------------------- Kart 5: ön şart sunumu
/** Kod şartlarının müşteri dilindeki açıklaması. Sunucunun teknik açıklaması ve test notu görünür satırda değil, «denetim izi» kutusundadır. */
export const KOD_SARTI_METNI: Record<string, string> = {
  G05: "Cihazdan okunan değerler türüne göre çözülür; geçersiz ve «veri yok» işaretli değerler ayıklanır. Bir saat ancak kapanış örneği geldiğinde tam sayılır; eksik kalan saat ayrı sınıfta tutulur.",
  G06: "Cihazdan gelen her yanıtın protokol başlığı doğrulanır; her bağlantıya zaman aşımı uygulanır. Her ölçüm cihaz, kaynak ve ölçüm sınırı kimliğiyle, revizyon numarasıyla kaydedilir." };
export const KOD_SARTI_DURUMU = "yazılım denetimi geçti · gerçek cihazda doğrulanmadı";
/** Görünür satır metni: saha şartında sunucunun açıklaması; kod şartında müşteri dili (sözlükte yoksa sunucu metninin test atfı kırpılmış hâli). */
export function sartMetni(k: Pick<PilotKapi, "kod" | "kaynak" | "aciklama">): string {
  if (k.kaynak !== "kod") return k.aciklama;
  return KOD_SARTI_METNI[k.kod] ?? k.aciklama.replace(/\s*[—–-]\s*PVQuant testleri.*$/u, "").replace(/[.\s]*$/u, ".");
}
export function sartGruplari(kapilar: PilotKapi[]): { saha: PilotKapi[]; kod: PilotKapi[]; marka: PilotKapi[] } {
  return { saha: kapilar.filter((k) => k.p0 && k.kaynak === "saha"), kod: kapilar.filter((k) => k.kaynak === "kod"), marka: kapilar.filter((k) => !k.p0 && k.kaynak !== "kod") };
}

// ---------------------------------------------------------------- protokol kuralları metni
const KISALTMA = /(?:^|[\s(«])(?:ör|vb|vs|bkz|yak|yakl|No|Md|md|sn|dk|kr)$/u;
/** Sunucu notunu cümlelere ayırır (madde listesi için). Kısaltmadan («ör.», «vb.») ve sayıdan («v2.0», «3.») sonra bölmez. */
export function cumleler(metin: string | null | undefined): string[] {
  const parca: string[] = []; let bas = 0; const m = (metin ?? "").trim();
  for (const e of m.matchAll(/[.!?](?=\s+[A-ZÇĞİÖŞÜ«])/gu)) {
    const son = (e.index ?? 0) + 1; const cumle = m.slice(bas, son);
    if (KISALTMA.test(cumle.slice(0, -1)) || /\d$/u.test(cumle.slice(0, -1)) && /^\s+\d/u.test(m.slice(son))) continue;
    parca.push(cumle.trim()); bas = son;
  }
  if (bas < m.length) parca.push(m.slice(bas).trim());
  return parca.filter(Boolean);
}
/** Protokol kuralları çekmecesi: sunucunun genel notu maddelere ayrılır. Öncekine gönderme yapan cümle («Bu liste …») kendi maddesi olmaz, önceki
 *  maddeye eklenir. Kapanan bağlantının uyarısı («SolarEdge V1 …») genel maddelerden çıkar ve kendi bloğunda bir kez görünür: sağlayıcı sicilinin
 *  notu varsa o (daha ayrıntılı), yoksa genel nottaki cümle. */
export function protokolKurallari(genelNot: string | null | undefined, kapananNot?: string | null): { maddeler: string[]; kapanan: { baslik: string; metin: string } | null } {
  const konu = /^SolarEdge V1\b/u, maddeler: string[] = [], uyari: string[] = [];
  for (const c of cumleler(genelNot)) {
    if (konu.test(c)) uyari.push(c);
    else if (/^Bu(nlar|nun|na)?\s/u.test(c) && maddeler.length > 0) maddeler[maddeler.length - 1] += ` ${c}`;
    else maddeler.push(c);
  }
  const metin = kapananNot?.trim() || uyari.join(" ");
  return { maddeler, kapanan: metin ? { baslik: "SolarEdge V1", metin } : null };
}
/** Aynı uyarı iki yerde yinelenmesin: genel kurallarda «SolarEdge V1 …» cümlesi varsa seçili kaynağın notundaki eşleniği çıkarılır. */
export function tekilNot(genel: string | null | undefined, ozel: string | null | undefined): string {
  const konu = /^SolarEdge V1\b/u;
  if (!cumleler(genel).some((c) => konu.test(c))) return (ozel ?? "").trim();
  return cumleler(ozel).filter((c) => !konu.test(c)).join(" ");
}

// ---------------------------------------------------------------- açılır liste (yerel <select> penceresinin yerine): saf klavye ve yerleşim mantığı
export interface AcilirSecenek { deger: string; etiket: string; pasif?: boolean; grup?: string }
/** Bir sonraki seçilebilir seçenek; uçta kalır (sarmaz). bas verilirse oradan başlar (Home / End). */
export function acilirAdim(secenekler: AcilirSecenek[], etkin: number, yon: 1 | -1, bas?: number): number {
  let i = bas === undefined ? etkin : bas - yon;
  for (let k = 0; k < secenekler.length; k++) { i += yon; if (i < 0 || i >= secenekler.length) return etkin; if (!secenekler[i].pasif) return i; }
  return etkin;
}
/** Yazarak atlama: tek harfte bir sonraki eşleşme, çok harfte bulunduğu yerden. Türkçe küçük harf kuralı uygulanır ve noktalı / noktasız i
 *  eş sayılır: «i» hem «İnverter…» hem «IEC…» seçeneğini bulur (kısaltmalar iki klavye düzeninde de yazılabilsin). */
const yaziAnahtari = (s: string) => s.trim().toLocaleLowerCase("tr").replace(/ı/g, "i");
export function acilirYaziyla(secenekler: AcilirSecenek[], etkin: number, yazilan: string): number {
  const n = secenekler.length, aranan = yaziAnahtari(yazilan), bas = yazilan.length === 1 ? etkin + 1 : Math.max(etkin, 0);
  for (let j = 0; j < n; j++) { const i = (((bas + j) % n) + n) % n; if (!secenekler[i].pasif && yaziAnahtari(secenekler[i].etiket).startsWith(aranan)) return i; }
  return etkin;
}
export type AcilirDurum = { acik: boolean; etkin: number };
export type AcilirSonuc = AcilirDurum & { /** seçilecek sıra (varsa) */ sec?: number; /** tarayıcının varsayılanı engellensin mi */ engelle: boolean };
/** Tuş → yeni durum. Kapalıyken Enter / boşluk / ok açar; açıkken oklar gezer, Enter / boşluk seçer, Esc ve Tab kapatır (Tab seçimi değiştirmez). */
export function acilirTus(d: AcilirDurum, tus: string, secenekler: AcilirSecenek[], secili: number): AcilirSonuc {
  const ilk = () => (secili >= 0 && !secenekler[secili]?.pasif ? secili : acilirAdim(secenekler, -1, 1, 0));
  if (!d.acik) return tus === "Enter" || tus === " " || tus === "ArrowDown" || tus === "ArrowUp" ? { acik: true, etkin: ilk(), engelle: true } : { ...d, engelle: false };
  if (tus === "Escape") return { acik: false, etkin: -1, engelle: true };
  if (tus === "Tab") return { acik: false, etkin: -1, engelle: false };
  if (tus === "ArrowDown" || tus === "ArrowUp") return { acik: true, etkin: acilirAdim(secenekler, d.etkin, tus === "ArrowDown" ? 1 : -1), engelle: true };
  if (tus === "Home") return { acik: true, etkin: acilirAdim(secenekler, d.etkin, 1, 0), engelle: true };
  if (tus === "End") return { acik: true, etkin: acilirAdim(secenekler, d.etkin, -1, secenekler.length - 1), engelle: true };
  if (tus === "Enter" || tus === " ") return d.etkin >= 0 && !secenekler[d.etkin]?.pasif ? { acik: false, etkin: -1, sec: d.etkin, engelle: true } : { ...d, engelle: true };
  return { ...d, engelle: false };
}
/** Menü yerleşimi: düğmenin altına; altta yer yoksa ve üstte daha çok yer varsa yukarı. Görünür alanın dışına taşmaz. */
export function acilirKonum(dugme: { left: number; top: number; bottom: number; width: number }, gorunum: { genislik: number; yukseklik: number }, menu: { genislik: number; dogalYukseklik: number }):
  { left: number; top: number; minWidth: number; maxHeight: number; yukari: boolean } {
  const BOSLUK = 12, ARA = 4, TAVAN = 380, TABAN = 96;
  const alt = gorunum.yukseklik - dugme.bottom - BOSLUK, ust = dugme.top - BOSLUK;
  const yukari = menu.dogalYukseklik > alt && ust > alt;
  const maxHeight = Math.max(TABAN, Math.min(TAVAN, yukari ? ust : alt));
  const yukseklik = Math.min(menu.dogalYukseklik, maxHeight);
  return { left: Math.max(BOSLUK, Math.min(dugme.left, gorunum.genislik - Math.max(menu.genislik, dugme.width) - BOSLUK)), top: yukari ? dugme.top - ARA - yukseklik : dugme.bottom + ARA, minWidth: dugme.width, maxHeight, yukari };
}
