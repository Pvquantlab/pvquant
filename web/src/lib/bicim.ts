/** 24.10 performans turu — Intl biçimleyici önbelleği. `new Intl.DateTimeFormat/NumberFormat` kurmak pahalıdır
 *  (yüzlerce µs); saat serisi döngülerinde nokta başına yeniden kuruluyordu (Santralim gün gruplaması 384 nokta × 2:
 *  4× CPU'da 145 ms tek işlev). Aynı yerel ayar + seçenek için tek nesne; biçim sonucu birebir aynı. */
const tarihler = new Map<string, Intl.DateTimeFormat>();
const sayilar = new Map<string, Intl.NumberFormat>();
export function tarihBicimi(yerel: string, secenek: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  const k = yerel + JSON.stringify(secenek);
  let b = tarihler.get(k);
  if (!b) { b = new Intl.DateTimeFormat(yerel, secenek); tarihler.set(k, b); }
  return b;
}
export function sayiBicimi(yerel: string, secenek: Intl.NumberFormatOptions): Intl.NumberFormat {
  const k = yerel + JSON.stringify(secenek);
  let b = sayilar.get(k);
  if (!b) { b = new Intl.NumberFormat(yerel, secenek); sayilar.set(k, b); }
  return b;
}


/** 26.10 ortak sözlük — göreli yaş: «3 dk önce», «10 saat önce», «2 gün önce» (iki panel aynı eşikler: 60 dk, 48 saat). */
export function yasTr(s: string | null | undefined, simdi = Date.now()): string {
  if (!s) return "—";
  const dk = Math.max(0, Math.round((simdi - new Date(s).getTime()) / 60000));
  if (dk < 60) return `${dk} dk önce`;
  if (dk < 48 * 60) return `${Math.round(dk / 60)} saat önce`;
  return `${Math.round(dk / 1440)} gün önce`;
}

/** 26.10 ortak sözlük — kısa tarih-saat «26.10.2026 12:33» (tarayıcının yerel saati; iki panel de yerel saat gösterir). */
/** 16.11: API dönem sınırları DIŞLAYICI bitişlidir (`donem_bit`, `ufuk.bit`: ertesi günün 00:00'ı; sorgular `ts_utc < :b`). Ekranda kapsanan SON gün
 *  yazılır; aksi hâlde «1 Eki – 1 Kas» 32 gün, «25 Ağu – 24 Eki» 61 gün gibi okunur. */
export function kapsananSonGun(bitIso: string): string {
  const d = new Date(bitIso.slice(0, 10) + "T12:00:00"); d.setDate(d.getDate() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** 16.11 (inceleme): kısa gün «1 Eki 2026» — öğlen sabitlenir, saat dilimi günü kaydırmaz; değer yoksa tire. */
export function gunYaz(iso: string | null | undefined): string {
  return iso ? tarihBicimi("tr-TR", { day: "numeric", month: "short", year: "numeric" }).format(new Date(iso.slice(0, 10) + "T12:00:00")) : "—";
}
/** Dışlayıcı bitişin kapsadığı son günü yazar; null-güvenli (Finansal etki ve Doğruluk künyeleri aynı yardımcıyı kullanır). */
export function sonGunYaz(bitIso: string | null | undefined): string {
  return bitIso ? gunYaz(kapsananSonGun(bitIso)) : "—";
}

/** 16.11 (yüzde işaret sırası): «%» ÖNEK, işaret ondan önce — «−%8,4», isaret=true ile «+%2,1»; sıfırda işaret yok. Değer yoksa tire.
 *  Eskiden `%${sayiTr(v)}` kalıbı «%−8,4» üretiyordu; Sayaç/Genel bakış ise «−%3,2» — tek kural burada. */
export function yuzdeTr(v: number | null | undefined, hane = 1, isaret = false): string {
  if (v == null || Number.isNaN(v)) return "—";
  const n = Number(Math.abs(v).toFixed(hane));
  const govde = sayiBicimi("tr-TR", { minimumFractionDigits: hane, maximumFractionDigits: hane }).format(n);
  const on = v < 0 && n !== 0 ? "\u2212" : isaret && v > 0 && n !== 0 ? "+" : "";
  return `${on}%${govde}`;
}

/** M2 (P6-20261222-V2) — ORAN gösteriminin tek yardımcısı: oran (0,10 / 0,05 / 0,049) → «%10» / «%5» / «%4,9». YUVARLAMAZ, gereksiz sıfır yazmaz
 *  («%5,0» yok). Eskiden dört ayrı yerde `yuzdeTr(oran * 100, 0)` ya da iki haneli sayı %4,9'u %5 gösteriyordu. Değer yoksa tire. */
export function oranYuzdeTr(oran: number | null | undefined): string {
  if (oran == null || Number.isNaN(oran)) return "—";
  const y = Number((oran * 100).toPrecision(12));   // 0,049 × 100 = 4,9000000000000004 → 4,9
  return `%${sayiBicimi("tr-TR", { minimumFractionDigits: 0, maximumFractionDigits: 6 }).format(y)}`;
}

/** M2: oranın kendisi (yüzde değil) kayıpsız — en az iki hane, gerekirse daha çok: 0,05 → «0,05», 0,10 → «0,10», 0,049 → «0,049». Değer yoksa tire. */
export function oranTr(oran: number | null | undefined): string {
  if (oran == null || Number.isNaN(oran)) return "—";
  return sayiBicimi("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 6 }).format(Number(oran.toPrecision(12)));
}

/** T4.5-Ek (21.12.2026): saat diliminin kısa etiketi — Türkiye piyasa saati «TSİ»; başka dilimde Intl kısa adı (örn. GMT+9, UTC). */
export function saatDilimiEtiketi(tz: string | null | undefined): string {
  const dilim = tz || "Europe/Istanbul";
  if (dilim === "Europe/Istanbul") return "TSİ";
  try {
    const parca = new Intl.DateTimeFormat("tr-TR", { timeZone: dilim, timeZoneName: "short" }).formatToParts(new Date()).find((p) => p.type === "timeZoneName");
    return parca?.value ?? dilim;
  } catch { return dilim; }
}

export function zamanTr(s: string | null | undefined, tz: string = "Europe/Istanbul", etiket: boolean = true): string {
  // T4.5-C (F-16): saat CİHAZIN değil piyasanın dilimiyle yazılır (varsayılan Europe/Istanbul; santrale bağlı yerde santralin dilimi verilir).
  // Eskiden dilim belirtilmiyordu: 03:55 TSİ gece hesabı Berlin'deki kullanıcıya 01:55, Tokyo'dakine 09:55 görünüyordu. İstanbul cihazında değişiklik yok.
  // T4.5-Ek (21.12.2026): dilim etiketi eklenir («TSİ»; yabancı santralde yerel saat + o dilimin kısa adı). `etiket=false` ile kapatılabilir.
  if (!s) return "—";
  const metin = new Intl.DateTimeFormat("tr-TR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: tz }).format(new Date(s));
  return etiket ? `${metin} ${saatDilimiEtiketi(tz)}` : metin;
}

/** v2.641 (Parti 3, 02B-B6): Türkçe yazılmış sayıyı okur — «12.000,5» → 12000.5, «12,5» → 12.5, «12.5» → 12.5, «12.000» → 12000
 *  (yalnız nokta ve 3'lü gruplar → binlik ayracı). Boş ya da okunamayan → null. Number("12.000".replace(",", ".")) = 12 tuzağının yerine. */
export function sayiOku(metin: string | null | undefined): number | null {
  const s = (metin ?? "").trim().replace(/\s/g, "");
  if (s === "") return null;
  let duz: string;
  if (s.includes(",") && s.includes(".")) duz = s.replace(/\./g, "").replace(",", ".");
  else if (s.includes(",")) duz = s.replace(",", ".");
  else if (/^-?\d{1,3}(\.\d{3})+$/.test(s)) duz = s.replace(/\./g, "");
  else duz = s;
  const v = Number(duz);
  return Number.isFinite(v) ? v : null;
}

export type EsikDilimi = { bas: string; bit: string; esik: number | null; kaynak?: string | null };
/** M2: dönem birden çok eşik dilimi içeriyorsa her dilimin KENDİ kaynağı yazılır (tek kaynak, öteki dilimin oranını da o karara bağlamış gibi okunurdu). */
export function esikKaynagi(kaynak: string | null | undefined, dilimler?: EsikDilimi[] | null): string | null {
  const ayri = dilimler && dilimler.length > 1 ? [...new Set(dilimler.map((d) => d.kaynak).filter((x): x is string => typeof x === "string" && x.length > 0))] : [];
  return ayri.length > 1 ? ayri.join("; ") : kaynak ?? null;
}
/** M2 (MT-207, MT-208): üye eşiği yuvarlanmadan (%10, %5, %4,9); dönem birden çok oran içeriyorsa hepsi, tarih aralığıyla. Eşik yoksa null. */
export function esikGosterimi(esik: number | null | undefined, dilimler?: EsikDilimi[] | null): string | null {
  if (dilimler && dilimler.length > 1) return dilimler.map((d) => `${gunYaz(d.bas)}–${gunYaz(d.bit)}: ${d.esik == null ? "eşik yok" : oranYuzdeTr(d.esik)}`).join("; ");
  return esik == null ? null : oranYuzdeTr(esik);
}

/** UI01 (24.12.2026) — kurulu güç ölçeğine göre: 1.000 kWp ve üstü MWp, altı kWp (parcalar.gucTr ile aynı kural: küçük güçte bir ondalık korunur).
 *  MWp'de ondalık büyüklüğe göre azalır (dört anlamlı basamak; dar özet kutusunda taşmaz): 100 MWp altı en çok iki (15.230 → «15,23»),
 *  1.000 MWp altı en çok bir (328.732 → «328,7»), üstü tam sayı; sondaki sıfır yazılmaz (200.000 → «200»). Alan DC tepe gücüdür (capacity_kwp); AC sınırı
 *  ayrı alandır ve kW yazılır — bu yüzden büyük birim «MW» değil «MWp». Değer ve birim ayrı döner: birim ayrı kesimde yazılır, dar kutuda değer taşmaz. */
export const GUC_BUYUK_BIRIM = "MWp";
export function gucOlcekli(kwp: number): [string, string] {
  if (kwp >= 1000) { const mw = kwp / 1000; return [sayiBicimi("tr-TR", { maximumFractionDigits: mw < 100 ? 2 : mw < 1000 ? 1 : 0 }).format(mw), GUC_BUYUK_BIRIM]; }
  const ond = Number.isInteger(kwp) || kwp >= 100 ? 0 : 1;
  return [sayiBicimi("tr-TR", { minimumFractionDigits: ond, maximumFractionDigits: ond }).format(Number(kwp.toFixed(ond))), "kWp"];
}
