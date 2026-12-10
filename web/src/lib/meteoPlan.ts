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


/** 09.12 M3 — karşılaştırma sonucu satırları (kompakt tablo): plan özeti, gerçekleşen kaynaklar, kabul, holdout/doğrulama metrikleri. Üstünlük yorumu yok. */
import type { DeneyPlanSonucu, DeneyMetrik } from "../api/types";
export function planOzeti(p: MeteoPlan, kaynaklar: MeteoKaynak[]): string {
  const ad = (k: string) => kaynaklar.find((x) => x.anahtar === k)?.ad.split(" (")[0] ?? k;
  const parcalar = (["ghi", "temp", "wind"] as MeteoBilesen[]).filter((b) => p[b] !== OTOMATIK).map((b) => `${BILESEN_ETIKETI[b].toLocaleLowerCase("tr")} ${ad(p[b])}`);
  return parcalar.length ? parcalar.join(", ") : "otomatik";
}
export function metrikMetni(m: DeneyMetrik | null | undefined, alan: keyof DeneyMetrik): string {
  if (!m || m[alan] == null) return "—";
  const v = m[alan] as number;
  if (alan === "n") return String(v);
  const s = alan === "wmape_pct" ? `${v.toFixed(1).replace(".", ",")} %` : `${v.toFixed(1).replace(".", ",")} kW`;
  return alan === "mbe_kw" && v > 0 ? `+${s}` : s;
}
export function deneySatirlari(planlar: DeneyPlanSonucu[], kaynaklar: MeteoKaynak[]) {
  const ad = (k: string | null | undefined) => (k ? (kaynaklar.find((x) => x.anahtar === (KAYNAK_ESADI[k] ?? k))?.ad.split(" (")[0] ?? k) : "—");
  return planlar.map((p) => ({
    plan: planOzeti(p.plan, kaynaklar),
    kaynaklar: p.kaynaklar ? `${ad(p.kaynaklar.ghi)} / ${ad(p.kaynaklar.temp)} / ${ad(p.kaynaklar.wind)}` : "—",
    kapsama: p.kapsama ? (["ghi", "temp", "wind"] as MeteoBilesen[]).map((b) => (p.kapsama?.[b] == null ? "—" : `${Math.round((p.kapsama[b] as number) * 100)}`)).join(" / ") + " %" : "—",
    durum: !p.uygulandi ? `uygulanamadı: ${p.neden ?? "—"}` : p.kabul ? (p.kabul.gecti ? "kabul edilir" : `kabul edilmez: ${p.kabul.sebep ?? "—"}`) : "—",
    kabul: p.uygulandi ? !!p.kabul?.gecti : null,
    holdout: p.holdout, dogrulama: p.dogrulama, sure: p.sure_sn == null ? "—" : `${Math.round(p.sure_sn)} s`,
  }));
}


/** 09.12 M4 — bölgesel öneri metni: yetersizse SABİT cümle (sıralama/üstünlük yok); öneriyse sunucunun gözlem cümlesi + bölge notu. */
import type { MeteoOneri } from "../api/types";
export function oneriMetni(o: MeteoOneri | null | undefined, kaynaklar: MeteoKaynak[]): { baslik: string; metin: string; durum: "yok" | "yetersiz" | "oneri" } {
  if (!o) return { baslik: "Bölgesel öneri", metin: "Kanıt yetersiz — varsayılan kaynak zinciri", durum: "yok" };
  const b = o.bolge ? `${o.bolge} (yaklaşık)` : "bölge belirlenemedi";
  if (o.durum !== "oneri") return { baslik: `Bölgesel öneri · ${b}`, metin: `Kanıt yetersiz — varsayılan kaynak zinciri (${o.n_santral} santral / ${o.n_deney} deney; eşik ${o.esik?.asgari_santral ?? 3} santral, ${o.esik?.asgari_fark_pt ?? 1} puan, tutarlılık %${Math.round((o.esik?.asgari_tutarlilik ?? 0.75) * 100)})`, durum: "yetersiz" };
  const ad = (k?: string) => (k ? (kaynaklar.find((x) => x.anahtar === k)?.ad ?? k) : "");
  return { baslik: `Bölgesel öneri · ${b}`, metin: o.mesaj.replace(`«${o.aday}»`, `«${ad(o.aday)}»`), durum: "oneri" };
}


/** 10.12 M5 — literatür danışma katmanı yardımcıları (SAF). Yalnız bekleyen UI seçimi için plan üretir; kaydetmez, kalibrasyon başlatmaz.
 *  Kural: yüklenmemiş/geçersiz katman → otomatik; her bileşende tam BİR seçenek «Önerilen» etiketi alır (otomatik ya da desteklenen kaynak). */
import type { MeteoLiteratur, MeteoLiteraturBilesen } from "../api/types";
export function literaturPlani(l: MeteoLiteratur | null | undefined): MeteoPlan {
  if (!l || !l.yuklendi || !l.kaynak_plani) return PLAN_OTOMATIK;
  return { ghi: l.kaynak_plani.ghi || OTOMATIK, temp: l.kaynak_plani.temp || OTOMATIK, wind: l.kaynak_plani.wind || OTOMATIK };
}
export function onerilenMi(l: MeteoLiteratur | null | undefined, bilesen: MeteoBilesen, anahtar: string): boolean { return literaturPlani(l)[bilesen] === anahtar; }
export function planEsitMi(a: MeteoPlan, b: MeteoPlan): boolean { return a.ghi === b.ghi && a.temp === b.temp && a.wind === b.wind; }
/** Kart üstü tek satır: «ışınım otomatik · sıcaklık ERA5 (Orta, 2 kanıt) · rüzgar ERA5 (Orta, 1 kanıt)». Üstünlük sözcüğü yok. */
export function literaturOzeti(l: MeteoLiteratur | null | undefined, kaynaklar: MeteoKaynak[]): string {
  if (!l) return "Literatür katmanı alınamadı — otomatik seçim";
  if (!l.yuklendi) return `Literatür katmanı kullanılamıyor — otomatik seçim${l.hata ? ` (${l.hata})` : ""}`;
  const ad = (k: string) => (k === OTOMATIK ? "otomatik" : (kaynaklar.find((x) => x.anahtar === k)?.ad.split(" (")[0] ?? k));
  return (["ghi", "temp", "wind"] as MeteoBilesen[]).map((b) => {
    const x = l.bilesenler[b];
    const ek = x.onerilen === OTOMATIK ? "" : ` (${x.guven_etiketi ?? "—"}, ${x.n_bagimsiz_kanit} kanıt)`;
    return `${BILESEN_ETIKETI[b].toLocaleLowerCase("tr")} ${ad(x.onerilen)}${ek}`;
  }).join(" · ");
}
export interface LiteraturSatiri { bilesen: string; onerilen: string; kanitKaynagi: string; guven: string; n: string; sebep: string; kisitlar: string[]; atiflar: { metin: string; url: string | null; dogrulandi: boolean }[]; kullanilabilir: boolean | null }
export function literaturSatirlari(l: MeteoLiteratur | null | undefined, kaynaklar: MeteoKaynak[]): LiteraturSatiri[] {
  if (!l) return [];
  const ad = (k: string) => (k === OTOMATIK ? "Otomatik seçim" : (kaynaklar.find((x) => x.anahtar === k)?.ad ?? k));
  return (["ghi", "temp", "wind"] as MeteoBilesen[]).map((b) => {
    const x: MeteoLiteraturBilesen = l.bilesenler[b];
    return { bilesen: BILESEN_ETIKETI[b], onerilen: ad(x.onerilen), kanitKaynagi: "Literatür temelli öneri", guven: x.guven_etiketi ?? "—",
      n: String(x.n_bagimsiz_kanit), sebep: x.sebep, kisitlar: x.kisitlar.slice(0, 2), kullanilabilir: x.kullanilabilir,
      atiflar: x.atiflar.map((a) => ({ metin: `${a.yazarlar.join(", ")}${a.yil ? ` (${a.yil})` : ""}${a.baslik ? `. ${a.baslik}` : ""}${a.doi ? ` DOI ${a.doi}` : ""}`,
        url: a.doi ? `https://doi.org/${a.doi}` : a.url, dogrulandi: (a.atif_dogrulama ?? "").startsWith("DOGRULANDI") })) };
  });
}
