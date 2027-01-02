/** YH-013 (27.12.2026; kapsamlı ürün denetimi G1-B18, karar K5) — SANTRAL SINIFI İŞARETİ: panelin her yüzeyi aynı kuraldan okur.
 *
 *  Sorun: ekrandaki bütün veriler deneme ya da kamu referans verisiyken «Kritik», «alacak / borç», «Uzlaştırma belgesi eksik» gerçek
 *  yükümlülük gibi okunuyordu; sınıfı beyan edilmemiş santral hiçbir işaret taşımıyordu.
 *
 *  Kural: rozet ve işaret cümlesi BU DOSYADA YAZILMAZ; sunucunun tek sözlüğünden gelir (`durum_sozlugu.santral_sinifi`: `rozet`, `isaret`,
 *  `beyan_edildi`). Rozet yoksa (beyanlı operasyonel santral ya da eski sunucu) işaret de yoktur. Sözcükler («Kritik», «borç») ve tutarlar
 *  değişmez; işaret yalnız bir nottur. Bu dosya SAF: çalışma zamanı içe aktarımı yok. */

export interface SinifBilgi {
  santral_turu?: string | null; santral_turu_etiketi?: string | null;
  /** «SANAL TEST» · «KAMU REFERANS» · «SINIF GİRİLMEDİ»; beyanlı operasyonelde null */ rozet?: string | null;
  /** tek işaret cümlesi (sunucu sözlüğü) */ isaret?: string | null;
  beyan_edildi?: boolean | null;
}
export interface SinifIsareti { rozet: string; aciklama: string; beyansiz: boolean }

/** Santral işaret taşıyor mu? Taşıyorsa rozet + açıklama; taşımıyorsa null. */
export function sinifIsareti(s: SinifBilgi | null | undefined): SinifIsareti | null {
  const rozet = typeof s?.rozet === "string" ? s.rozet.trim() : "";
  if (!s || !rozet) return null;
  const isaret = typeof s.isaret === "string" ? s.isaret.trim() : "";
  const etiket = typeof s.santral_turu_etiketi === "string" ? s.santral_turu_etiketi.trim() : "";
  return { rozet, aciklama: isaret || etiket || rozet, beyansiz: s.beyan_edildi === false };
}

/** Üst şerit kalemi: beyanlı sınıfta «KAMU REFERANS · kamu referans kaydı (…)»; beyansızda yalnız rozet (santrale «operasyonel» denmez). */
export function seritKalemi(s: SinifBilgi | null | undefined): string | null {
  const i = sinifIsareti(s);
  if (!i) return null;
  const etiket = typeof s?.santral_turu_etiketi === "string" ? s.santral_turu_etiketi.trim() : "";
  return i.beyansiz || !etiket ? i.rozet : `${i.rozet} · ${etiket}`;
}

/** Santral seçicide adın yanındaki kısa ek: « · kamu referans» · « · sanal test» · « · sınıf girilmedi»; işaret yoksa boş. */
export function sinifEki(s: SinifBilgi | null | undefined): string {
  const i = sinifIsareti(s);
  return i ? ` · ${i.rozet.toLocaleLowerCase("tr")}` : "";
}

/** Santralim ayarı: seçicinin başlangıç değeri — beyansız santralde boş («seçin»), yoksa kayıtlı tür. */
export function seciciDegeri(secim: string | undefined, kayitli: { santral_turu: string; beyan?: boolean } | null): string {
  if (secim !== undefined) return secim;
  if (!kayitli) return "";
  return kayitli.beyan === false ? "" : kayitli.santral_turu;
}

/** Santralim ayarı: seçim sunucuya gönderilsin mi? Beyansız santralde seçim varsayılana («operasyonel») eşit olsa da gönderilir: beyan odur. */
export function turGonderilsin(secim: string | undefined, kayitli: { santral_turu: string; beyan?: boolean } | null): boolean {
  if (secim === undefined || secim === "") return false;
  return secim !== kayitli?.santral_turu || kayitli?.beyan === false;
}
