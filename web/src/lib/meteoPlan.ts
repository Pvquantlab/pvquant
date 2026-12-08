/** 08.12.2026 M2 (Adaptif Meteoroloji) — kaynak planı SAF yardımcıları (Santralim «Hava verisi kaynakları» kartı). Üstünlük iddiası üretmez;
 *  yalnız seçim listesi, doğrulama ve künye metni. Müşteri dili: «otomatik» = bugünkü seçim sırası; kaynak adları kayıttan okunur. */
import type { MeteoBilesen, MeteoKaynak, MeteoKunye, MeteoPlan } from "../api/types";

export const BILESEN_ETIKETI: Record<MeteoBilesen, string> = { ghi: "Işınım", temp: "Sıcaklık", wind: "Rüzgar" };
export const OTOMATIK = "otomatik";
export const PLAN_OTOMATIK: MeteoPlan = { ghi: OTOMATIK, temp: OTOMATIK, wind: OTOMATIK };
/** Tamamlama zincirinin kısa adları (arsiv_isinim.sicaklik_kaynagi) → kayıt anahtarı. */
export const KAYNAK_ESADI: Record<string, string> = { "nasa-power": "nasa_power", "era5-cds": "era5", "era5-land": "era5_land", "nwp-arsiv": "nwp_arsiv", "pvgis-sarah3": "pvgis", "pvgis-era5": "pvgis" };

/** Bir bileşen için seçilebilir kaynaklar: yalnız o bileşeni veren kaynaklar; kimliği olmayanlar listede kalır ama pasif (eksik nedeniyle). */
export function secenekler(kaynaklar: MeteoKaynak[], bilesen: MeteoBilesen): { anahtar: string; ad: string; pasif: boolean; neden: string | null }[] {
  return kaynaklar.filter((k) => k.bilesenler.includes(bilesen)).map((k) => ({ anahtar: k.anahtar, ad: k.ad, pasif: !k.kullanilabilir, neden: k.eksik }));
}

export function planOtomatikMi(p: MeteoPlan): boolean { return p.ghi === OTOMATIK && p.temp === OTOMATIK && p.wind === OTOMATIK; }

/** İstemci tarafı ön doğrulama (sunucu yine doğrular): seçilen kaynak bileşeni vermeli ve kullanılabilir olmalı. Hata metinleri listesi; boş = geçerli. */
export function planDogrula(p: MeteoPlan, kaynaklar: MeteoKaynak[]): string[] {
  const h: string[] = [];
  (["ghi", "temp", "wind"] as MeteoBilesen[]).forEach((b) => {
    const v = p[b];
    if (v === OTOMATIK) return;
    const k = kaynaklar.find((x) => x.anahtar === v);
    if (!k) h.push(`${BILESEN_ETIKETI[b]}: bilinmeyen kaynak «${v}»`);
    else if (!k.bilesenler.includes(b)) h.push(`${BILESEN_ETIKETI[b]}: ${k.ad} bu veriyi vermez`);
    else if (!k.kullanilabilir) h.push(`${BILESEN_ETIKETI[b]}: ${k.ad} kullanılamaz (${k.eksik ?? "kimlik yok"})`);
  });
  return h;
}

/** Künyeden bileşen satırları: istenen → gerçekleşen, kapsama, denenen adımlar (geri dönüş nedeni). Kaynak adı kayıttan; yoksa anahtar. */
export function kunyeSatirlari(m: MeteoKunye | null | undefined, kaynaklar: MeteoKaynak[]): { bilesen: string; istenen: string; gerceklesen: string; kapsama: string; adimlar: string }[] {
  if (!m) return [];
  const ad = (k: string) => { const a = KAYNAK_ESADI[k] ?? k; return kaynaklar.find((x) => x.anahtar === a)?.ad ?? k; };
  return (["ghi", "temp", "wind"] as MeteoBilesen[]).map((b) => {
    const ist = m.plan?.[b] ?? OTOMATIK;
    const g = m.kunye?.bilesenler?.[b];
    return { bilesen: BILESEN_ETIKETI[b], istenen: ist === OTOMATIK ? "otomatik" : ad(ist),
      gerceklesen: g ? ad(g.kaynak) : (m.uygulandi ? "—" : "uygulanmadı"),
      kapsama: g?.kapsama == null ? "—" : `${Math.round(g.kapsama * 100)} %`,
      adimlar: g?.denenen?.length ? g.denenen.map(adimMetni).join(" → ") : "—" };
  });
}

/** «nwp_arsiv:yok» → «kendi arşivi: yok»; «cams:ok» → «CAMS: alındı»; «cams:kapsama_yetersiz» → «CAMS: kapsama yetersiz». Teknik anahtar kullanıcıya iç terimle gitmez. */
export function adimMetni(adim: string): string {
  const [k, ...r] = adim.split(":");
  const durum = r.join(":");
  const KAYNAK: Record<string, string> = { nwp_arsiv: "kendi arşivi", cams: "CAMS", pvgis: "PVGIS", nasa_power: "NASA POWER", era5: "ERA5", era5_land: "ERA5-Land", "nasa-power": "NASA POWER", "era5-cds": "ERA5", "era5-land": "ERA5-Land", "nwp-arsiv": "kendi arşivi" };
  const DURUM: Record<string, string> = { ok: "alındı", yok: "yok", kapsama_yetersiz: "kapsama yetersiz", "e-posta_yok": "kayıt yok", donem_disi: "dönem dışı", gecikme_esigi: "henüz yayımlanmadı", tamamlama: "tamamlama", ghi_ile: "ışınımla birlikte" };
  const d = durum.startsWith("hata") ? "alınamadı" : (DURUM[durum] ?? durum);
  return `${KAYNAK[k] ?? k}: ${d}`;
}

/** Atıf listesi (lisans metni için kayıt adları). */
export function atiflar(m: MeteoKunye | null | undefined, kaynaklar: MeteoKaynak[]): string[] {
  const a = m?.kunye?.atif ?? [];
  return a.map((k) => { const x = kaynaklar.find((y) => y.atif === k || y.anahtar === k); return x ? `${x.ad} — ${x.kurum}${x.lisans ? `; ${x.lisans}` : ""}` : k; });
}
