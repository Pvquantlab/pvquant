/** Ornek veri — Konya GES'in 30 Tem 2026 kosusundan. API baglanana kadar. */
import type { FinansRisk, SantralOzeti, TahminSerisi, Karne } from "./types";
import { donemEtiket } from "../lib/donem";
import { aralikSaati, gunBasi, gunEkle, gunFarki, gunIso, haftaGunu, PIYASA_TZ, yerelAn, yerelGun } from "../lib/takvim";   // T4.5-C (F-17): örnek kipin takvimi cihazdan bağımsız, piyasa diliminde

const PROFIL = [0, 0, 0, 0, 0, 40, 300, 900, 1500, 1620, 2600, 3300,
                3560, 3560, 3560, 3400, 2900, 2100, 1300, 500, 60, 0, 0, 0];

/** T4.3 (19.12.2026, F-01): ÖRNEK KİPİN ORTAK SENTETİK ZAMAN ÇİZELGESİ — son geçerli SCADA ölçümü = son TAMAMLANMIŞ saat (şimdi − 1 saat, saate yuvarlı; sanal saat varsa onu izler).
 *  Özet şeridi (son veri · tazelik) ve finansal etki (ölçülen saat) aynı değeri kullanır; bu saatten sonrası hiçbir dönemde ölçülmüş sayılmaz. Kesinti örneği: ornekFinansalEtki(kod, bugun, { sonOlcum }). */
export function ornekSonOlcum(simdi = new Date()): Date { return new Date(Math.floor(simdi.getTime() / 36e5) * 36e5 - 36e5); }   // T4.5-C: saat yuvarlaması mutlak anda (cihaz diliminden bağımsız)
const gunTsi = (d: Date) => d.toLocaleDateString("en-CA", { timeZone: PIYASA_TZ });
export function ornekSaglik(simdi = new Date()): SantralOzeti["saglik"] {
  // Paket 6 (F-14): örnek kip SUNUCU SÖZLÜĞÜNÜ üretir — kod «taze» / «gecikmis», eşik 48 saat (kalite_sozlugu.TAZELIK_ESIK_SAAT), etiketler aynı.
  // Eski örnek «guncel» kodu ve 6 saat eşiği kullanıyordu; arayüz yalnız onu sağlıklı sayınca gerçek sunucunun «taze» kodu sarı ışık yakıyordu.
  const son = ornekSonOlcum(simdi); const ham = (simdi.getTime() - son.getTime()) / 36e5; const yas = Math.round(ham * 10) / 10; const gecikmis = ham > 48;
  return { son_scada: son.toLocaleDateString("tr-TR", { day: "numeric", month: "short", year: "numeric", timeZone: PIYASA_TZ }), son_scada_iso: son.toISOString(), kesinti_gun: Math.floor(ham / 24), islenen_saat: 5781, anomali: 11737,
    veri_durumu: { kod: gecikmis ? "gecikmis" : "taze", nitelik: gecikmis ? "gecikmis" : "olculmus", etiket: gecikmis ? `son ölçüm ${Math.floor(ham / 24)} gün önce` : "veri güncel", yas_saat: yas,
                   bugun_olcum: gunTsi(son) === gunTsi(simdi) },   // YH-011: sunucunun ek alanı — son ölçüm piyasa gününde bugüne mi ait
    // YH-003: örnek kip sunucu sözlüğünü üretir — örnek santralin ölçümü SCADA dosyasıdır (olcum_uygunluk_service.OLCUM_KAYNAGI["scada"])
    olcum_kaynagi: { kaynak_kod: "scada", kaynak_ad: "SCADA", kaynak_etiket: "SCADA (tesis ölçümü; uzlaştırmaya esas sayaç değil)" } };
}
export const ornekOzet: SantralOzeti = {
  ad: "Konya GES", kapasite_kwp: 4514, ac_tavani_kw: 3560,
  lat: 37.87, lon: 32.49, tz: "Europe/Istanbul",
  egim_azimut: "20° / 180° (varsayılan)",
  mod: "C", model_adi: "Hibrit", sapma_pct: 1.65, son_kalibrasyon: "29 Tem 2026",
  golge: { durum: "var", son_kosu: "2026-07-30T02:00:15+00:00", yas_saat: 13.5, modlar: ["A", "B", "C"], pencere: { gun: 11, hedef_gun: 30, ilk_kosu: "2026-07-20T02:00:00+00:00" }, listede: true, not: "paralel kanıt koşusu; müşteri tahminini ve yayını etkilemez; aktivasyon kararı değildir" },   // K8.4
  saatlik_mape: 60.6, son_kosu: "30.07 12:58",
  bugun_kwh: 30356, yarin_kwh: 30626, hafta_mwh: 212.9,
  anlati: "Yarın beklenen üretim bugünle aynı seviyede.",
  hava: [
    { etiket: "Bugün", sicaklik: 25.6, isinim: 7.7 },
    { etiket: "Yarın", sicaklik: 25.5, isinim: 7.7 },
    { etiket: "Cmt", sicaklik: 28.3, isinim: 8.0 },
  ],
  gunler: [
    { etiket: "Bugün", mwh: 30.4 }, { etiket: "Yarın", mwh: 30.6 },
    { etiket: "Cmt", mwh: 31.6 }, { etiket: "Paz", mwh: 31.5 },
    { etiket: "Pzt", mwh: 29.8 }, { etiket: "Sal", mwh: 29.3 },
    { etiket: "Çar", mwh: 29.8 },
  ],
  aylik: [
    { ay: "May 25", mwh: 722.5, saglam_saat: 402, kapsam_pct: 54.0, beklenti_mwh: null },
    { ay: "Haz 25", mwh: 866.1, saglam_saat: 431, kapsam_pct: 59.9, beklenti_mwh: null },
    { ay: "Tem 25", mwh: 892.4, saglam_saat: 446, kapsam_pct: 60.0, beklenti_mwh: null },
    { ay: "Ağu 25", mwh: 865.4, saglam_saat: 438, kapsam_pct: 58.9, beklenti_mwh: null },
    { ay: "Eyl 25", mwh: 767.4, saglam_saat: 421, kapsam_pct: 58.5, beklenti_mwh: null },
    { ay: "Eki 25", mwh: 606.3, saglam_saat: 442, kapsam_pct: 59.4, beklenti_mwh: null },
    { ay: "Kas 25", mwh: 494.0, saglam_saat: 376, kapsam_pct: 52.2, beklenti_mwh: null },
    { ay: "Ara 25", mwh: 449.2, saglam_saat: 401, kapsam_pct: 53.9, beklenti_mwh: null },
    { ay: "Oca 26", mwh: 380.6, saglam_saat: 402, kapsam_pct: 54.0, beklenti_mwh: null },
    { ay: "Şub 26", mwh: 406.8, saglam_saat: 387, kapsam_pct: 57.6, beklenti_mwh: null },
    { ay: "Mar 26", mwh: 641.8, saglam_saat: 449, kapsam_pct: 60.3, beklenti_mwh: null },
    { ay: "Nis 26", mwh: 630.2, saglam_saat: 484, kapsam_pct: 67.2, beklenti_mwh: null },
  ],
  saglik: ornekSaglik(),   // T4.3 (F-01): ortak zaman çizelgesi — eskiden sabit «30 Nis 2026 / 91 gün» idi, Haziran'ın 697 ölçülmüş saatiyle çelişiyordu
};

export function ornekTahmin(ufuk: "24h" | "72h" | "7d" | "16d"): TahminSerisi {
  const saat = { "24h": 24, "72h": 72, "7d": 168, "16d": 384 }[ufuk];
  const bas = new Date("2026-07-30T00:00:00+03:00").getTime();
  const saatlik = Array.from({ length: saat }, (_, i) => {
    const p50 = PROFIL[i % 24];
    return { ts: new Date(bas + i * 3600_000).toISOString(), p50_kw: p50,
             p10_kw: Math.round(p50 * 0.958), p90_kw: Math.round(p50 * 1.096),
             // v2.204: ornek kipte ic bant da temsili — ayni sabit profil ailesi
             p25_kw: Math.round(p50 * 0.978), p75_kw: Math.round(p50 * 1.049),
             gercek_kw: null };
  });
  const gunluk = Array.from({ length: Math.ceil(saat / 24) }, (_, g) => {
    const d = saatlik.slice(g * 24, g * 24 + 24);
    const t = (k: "p50_kw" | "p10_kw" | "p90_kw") =>
      Math.round(d.reduce((a, s) => a + (s[k] ?? 0), 0));
    return { tarih: yerelGun(bas + g * 86_400_000, PIYASA_TZ),   // T4.5-C: örnek santralin yerel günü (eskiden UTC günü: 30 Tem yerine 29 Tem)
             p50_kwh: t("p50_kw"), p10_kwh: t("p10_kw"), p90_kwh: t("p90_kw") };
  });
  return { mod: "C", model: "hybrid_residual", kosu_zamani: "2026-07-30T12:58:48Z",
           ufuk_saat: saat, ac_tavani_kw: 3560,
           simdi_idx: ufuk === "24h" ? 18 : null,
           gunes: [],  // v2.203: ornek kip astronomi uydurmaz
           // YH-006: sunucunun gün kapsamı ve günlük olası aralığı. Örnek kipte senaryo motoru yok; aralık, saatlik uçların toplamının
           // gün içi bağımlılık (ρ = 0,5) kadar daraltılmış hâlidir (temsilî). Gerçek sunucuda `gunluk_olasi_araliklar` üretir.
           gun_kapsami: gunluk.map((g) => ({ gun: g.tarih, kapsam: "tam" as const, gecerli_gunduz_saat: 14, beklenen_gunduz_saat: 14, saat: 24, takvim_saat: 24, neden: null, aciklama: "", p50_kwh: g.p50_kwh,
             aralik_p10_kwh: Math.round((g.p50_kwh - 0.74 * (g.p50_kwh - g.p10_kwh)) * 10) / 10, aralik_p90_kwh: Math.round((g.p50_kwh + 0.74 * (g.p90_kwh - g.p50_kwh)) * 10) / 10 })),
           saatlik, gunluk };
}

export const ornekKarne: Karne = {
  kova: "0-24", gun_sayisi: 2, wmape_ort: 60.6, naife_ustunluk_pct: 16,
  ilk_tarih: "2026-04-15", son_tarih: "2026-04-18",
  gunluk: [
    { tarih: "15 Nis", kova: "0-24", wmape: 83, naif_wmape: 99 },
    { tarih: "16 Nis", kova: "0-24", wmape: 39, naif_wmape: 46 },
    { tarih: "17 Nis", kova: "24-72", wmape: 47, naif_wmape: 56 },
    { tarih: "18 Nis", kova: "24-72", wmape: 53, naif_wmape: 63 },
  ],
};

export const ornekAylik = {
  plant_id: "ornek",
  hesap_zamani: new Date().toISOString(),
  donem: "2006\u20132025", yil_sayisi: 20,
  beklenti: Array.from({ length: 12 }, (_, i) => ({
    ay: i + 1, p10: 60 + i * 14, p50: 75 + i * 15, p90: 90 + i * 16,
    yil_sayisi: 20 })),
  yillik: Array.from({ length: 60 }, (_, i) => ({
    yil: 2005 + (i % 5), ay: (i % 12) + 1,
    ghi_kwh_m2: 70 + ((i * 37) % 180) })),
};

/** v2.575 (Faz 1 F1-D): örnek kip — bağımsız doğrulama (temsili; sayılar canlı hesap değildir). */
export const ornekBagimsiz = {
  kayitli: false, gun: 30, kaynak: "scada",
  metrik: { n_saat: 318, n_gun: 29, wmape: 11.4, wmape_gunluk_ort: 12.1, mae_kw: 186.2, rmse_kw: 262.9, nmae: 4.1, nrmse: 5.8, mbe_kw: 41.0, nmbe: 0.9, enerji_sapma_kwh_gun: 450.3,
            picp80: 78.6, p10_alti: 12.3, p90_ustu: 9.1, bant_genisligi_oran: 19.4, winkler_kw: 1210.5, bant_n: 318 },
  kesit: { gun: [], en_zayif_gunler: [{ kesit: "2026-04-11", n_saat: 11, wmape: 27.9, mae_kw: 410.2, nmbe: -6.1, enerji_sapma_kwh_gun: -2940.0 }, { kesit: "2026-04-03", n_saat: 12, wmape: 22.4, mae_kw: 355.0, nmbe: 4.4, enerji_sapma_kwh_gun: 2110.0 }],
           ufuk: [{ kesit: "24-48", n_saat: 318, wmape: 11.4 }] },
  referans: { fizik: { n_saat: 318, wmape: 14.9, model_wmape_ayni_saatler: 11.4, beceri_pct: 23.5, sonuc: "model daha iyi", tanim: "aynı tahminin saf fizik modeli" },
              persistans: { n_saat: 301, wmape: 24.6, model_wmape_ayni_saatler: 11.5, beceri_pct: 53.3, sonuc: "model daha iyi" },
              cliper: { n_saat: 0, wmape: null, beceri_pct: null, sonuc: null, tanim: "hesaplanamadı: dönem öncesi yeterli ölçüm yok" } },
  butunluk: { olcum: { beklenen_saat: 720, olculdu_saat: 684, kapsama_pct: 95.0, dislanan: { eksik: 24, "bayrak:frozen_value": 8, "olay:ariza": 4 }, kirpma_saat: 31, kapsama_bilinmeyen_saat: 684, kaynak: "scada", sinir: "plant_gross_ac", sinir_etiketi: "tesis brüt AC (SCADA)" },
              gunduz_saat: 348, degerlendirilen_saat: 318, degerlendirilen_pct: 91.4, gunduz_dislanan: { eksik: 18, "bayrak:frozen_value": 8, "olay:ariza": 4 }, kirpma_saat_degerlendirilen: 31,
              gece: { n_saat: 372, tahmin_pozitif_saat: 12, tahmin_kwh: 9.6, gercek_pozitif_saat: 0 } },
  meta: { sozluk_surumu: "2026-11-10", kural: "program", kaynak: "scada", kapasite_kwp: 4514, gunduz_orani: 0.02, donem: { bas: "2026-03-19", bit: "2026-04-18", tz: "Europe/Istanbul" },
          kosu_sayisi: 29, kosu_kumesi_sha: "3b8f6bc9000ebbd5", saat_kumesi_sha: "24cf6d3a7a88664d", hesap_zamani: "2026-04-18T03:50:00+00:00", yazilim_surumu: null,
          kosu_kunyesi: { mode: ["C"], model: ["hybrid_residual"], meteo_source: ["acik-nwp"], kalibrasyon_id: [], yazilim_surumu: [], nwp_yasi_saat_ort: 4.2, ilk_run_at: "2026-03-18", son_run_at: "2026-04-17" } },
};

/** v2.584 (Faz 2 F2-F): Finansal etki — örnek kipte TEMSİLİ veri (API yok); yapı finansal_etki_service.ozet ile aynı. Sonuç değildir. */
const _fb = (kod: string, ad: string, tutar: number | null, nitelik: string, kaynak: string, toplanir = true, kapsam: number | null = 720, beklenen: number | null = 744, notlar: string[] = []) => ({
  kod, ad, tutar_tl: tutar, alacak_tl: tutar == null ? null : Math.max(tutar, 0), borc_tl: tutar == null ? null : Math.max(-tutar, 0), nitelik, nitelik_ad: ({ resmi: "resmî", hesaplanan: "hesaplanan", sozlesme_tahmini: "sözleşme tahmini", senaryo: "senaryo", eksik: "eksik" } as Record<string, string>)[nitelik],
  kaynak, kapsam_saat: kapsam, beklenen_saat: beklenen, kapsam_orani: kapsam == null || !beklenen ? null : +(kapsam / beklenen).toFixed(4), kural_surumu: kod === "dengesizlik" || kod === "kupst" ? "edt-2026-V100-edta_ayrik" : null, dayanak: null, toplanir, notlar });
/** F2 (02.12.2026): temsili risk yanıtı — kapı geçmiş varsayımıyla, sayılar temsilidir (örnek kip); nitelik senaryo. */
export function ornekFinansRisk(plantId: string): FinansRisk {
  const bas = "2026-12-03";
  const saat = (h: number) => `${bas}T${String(h).padStart(2, "0")}:00:00+03:00`;
  const p50 = [0, 0, 0, 0, 0, 0, 0.1, 0.6, 1.4, 2.1, 2.6, 2.9, 3.0, 2.8, 2.4, 1.7, 0.9, 0.3, 0, 0, 0, 0, 0, 0];
  const saatlik = p50.map((v, h) => ({ zaman: saat(h), program_mwh: v, p10_mwh: +(v * 0.7).toFixed(3), p90_mwh: +(v * 1.3).toFixed(3), bildirilen_mwh: v ? +(v * 0.98).toFixed(3) : null,
    beklenen_tl: v ? -Math.round(v * 118) : 0, p90_tl: v ? -Math.round(v * 310) : 0, kupst_tl: v ? -Math.round(v * 31) : 0, kayip_tl: v ? -Math.round(v * 87) : 0, ptf: 2651.81, fiyat_kaynak: h < 24 ? "epias_gop" : "senaryo" }));
  const gun = (t: string, e: number) => ({ tarih: t, program_mwh: 20.8, program_kaynak: "son_tahmin" as const, bant_mwh: { p10: 14.6, p50: 20.8, p90: 27.0 }, saat: 24, bant_saat: 24,
    beklenen_tl: e, kantil_tl: { p10: Math.round(e * 2.6), p50: Math.round(e * 0.9), p90: Math.round(e * 0.2) }, edt_kayip_tl: Math.round(e * 0.74), kupst_tl: Math.round(e * 0.26) });
  // YH-009: program seçenekleri yarının (ilk günün) saatlerinden; ortanca programın tutarı ilk günün beklenen maliyetine eşit (sunucu f2-risk-1.1)
  const g0 = gun(bas, -2460); const oran = (k: number) => Math.round(g0.beklenen_tl * k);
  return { plant_id: plantId, surum: "f2-risk-1.1", nitelik: "senaryo", ufuk: { bas, bit: "2026-12-06", gun: 3 },
    kapi: { durum: "dogrulandi", durum_ad: "doğrulandı", picp80: 81.4, n_gun: 30, n_saat: 318, kabul_araligi: [75, 85], gecti: true, neden: null, pencere_gun: 30 }, kalibre: true,
    kosu: { run_id: "ornek-kosu", run_at: "2026-12-02T06:05:00+03:00", model: "fizik", mode: "B" }, bant_hata: null,
    fiyat: { kaynak_saat: { epias_gop: 24, senaryo: 48 }, spread: { acik: 0.12, fazla: 0.09 }, spread_kaynak: "gecmis" }, yon: { kaynak: "gecmis", gun: 30 },
    kesim: { teslim_gunu: bas, zaman: "2026-12-02T15:30:00+03:00", gecti: false, sonraki_zaman: "2026-12-03T15:30:00+03:00", dayanak: "DUY m.69(1); RG 17.12.2024-32755" },
    varsayimlar: [{ kod: "yon", metin: "Sistem yönü: son 30 günün saat başına EPİAŞ yön sıklığı" }, { kod: "smf", metin: "SMF senaryosu: PTF·(1 ± yayılım); yayılım son 30 günün ortancası (açık +12%, fazla −9%)" },
      { kod: "ptf", metin: "PTF: gün öncesi piyasası yayımlanmışsa EPİAŞ D-1 PTF (epias_gop), yoksa EPDK yıllık ortalama senaryo fiyatı" },
      { kod: "bant", metin: "Gerçekleşen üretim senaryoları tahmin bandının kantil fonksiyonundan, gün içi ρ=0,5 korelasyonlu kopulayla; saatlik kantiller toplanmaz" },
      { kod: "kupst", metin: "KÜPST: yürürlükteki m/n ve taban (kural sicili); BUDÜP = program, UEÇM = 0 (SCADA varsayımı)" }],
    n_senaryo: 400, seed: 0, kural_surumu: "edt-2026-V100-edta_ayrik+kupst-14907",
    gunler: [g0, gun("2026-12-04", -2910), gun("2026-12-05", -1980)], saatlik,
    donem: { beklenen_tl: -7350, kantil_tl: { p10: -19100, p50: -6600, p90: -1500 } },
    kgup_senaryolari: { durum: "ok", kapsam: { tarih: bas, saat: 24 }, p50: { etiket: "P50 programı", beklenen_tl: g0.beklenen_tl, kantil_tl: g0.kantil_tl },
      tau_kural: { etiket: "kural τ* (KÜPST'siz, yöne ve teslim gününe bağlı)", tau_ort: 0.43, beklenen_tl: oran(0.969) }, tau_senaryo: { etiket: "KÜPST'lü kantil (senaryo taraması)", tau: 0.45, beklenen_tl: oran(0.958) },
      bildirilen: { etiket: "bildirilen KGÜP", beklenen_tl: oran(1.008), saat: 24 },
      fark: { p50_eksi_tau_senaryo_tl: oran(0.958) - g0.beklenen_tl, p50_eksi_tau_kural_tl: oran(0.969) - g0.beklenen_tl, etiket: "senaryo farkı", not: "Aynı senaryo kümesinde iki programın beklenen maliyet farkı; kazanç vaadi değildir. Artı = kantil programı daha düşük maliyetli." } },
    notlar: ["Senaryo hesabıdır; EPİAŞ uzlaştırma sonucu ya da vaat değildir. Eksi tutar santralin ödeyeceği beklenen maliyettir (artı = lehte).", "Bildirim yalnız KGÜP sayfasında yapılır; bu sekme program önermez, maliyet dağılımını gösterir."] };
}


/** T4 (19.12.2026): örnek kipte dönem bilgisi seçilen koddan türetilir (eskiden sabit «Ekim 2026 / 744 saat» dönüyordu; seçici Haziran derken sonuç Ekim yazıyordu).
 *  Biçimler lib/donem ile aynı: YYYY-MM-DD | YYYY-Wnn | YYYY-MM | YYYY-QN | YYYY. Süren dönem bugüne (sanal saat) kırpılır. Parasal değerler örnek veri olarak sabittir. */
/** T4.3 (F-02): üç olgu ayrı — (1) TAKVİM aralığı [bas, bit); (2) dönem SÜRÜYOR mu: bas ≤ bugün < bit; (3) KAYIT penceresi: son gece hesabı (03:55 TSİ, ≤ şimdi)
 *  önceki günün sonuna kadar hesaplar → pencere [bas, min(bit, hesapGünü 00:00)). kirpildi = pencere < takvim (kapanmamış dönem KESİN kayıt gibi görünmez; hesap zamanı gelecekte olamaz).
 *  Dönemin son gününde (ör. 31 Ara öğlen) dönem sürüyor, pencere 30 Ara sonu; ertesi gün 01:00'de dönem kapandı ama kayıt henüz yok → yine kırpılmış (kesin değil), hesap zamanı dünkü 03:55.
 *  T4.5-C (F-17): «bugün», «03:55» ve gün sınırları CİHAZIN değil örnek santralin (piyasa, Europe/Istanbul) dilimindedir. Eskiden cihaz yerelinden
 *  hesaplanıp sonuna sabit «+03:00» ekleniyordu: Tokyo cihazında hesap zamanı gelecekte, UTC ve New York cihazında kapanmış ay «süren» görünüyordu. */
export function sonGeceHesabi(simdi = new Date()): Date {
  const bugun = yerelGun(simdi, PIYASA_TZ); const h = yerelAn(bugun, 3, 55, PIYASA_TZ);
  return new Date(h > simdi.getTime() ? yerelAn(gunEkle(bugun, -1), 3, 55, PIYASA_TZ) : h);
}
export function ornekDonem(kod: string, bugun = new Date()): { tur: "gun" | "hafta" | "ay" | "ceyrek" | "yil"; kod: string; bas: string; bit: string; etiket: string; kirpildi: boolean; gun: number; saat: number; tz: string;
                                                             suren: boolean; takvim_bit: string; takvim_saat: number; hesap: Date } {
  let tur: "gun" | "hafta" | "ay" | "ceyrek" | "yil" = "ay"; let bas: string; let bit: string; let m: RegExpExecArray | null;
  const bugunGun = yerelGun(bugun, PIYASA_TZ);
  const ayBasi = (y: number, a: number) => { let yy = y, aa = a; while (aa > 12) { aa -= 12; yy += 1; } return gunIso(yy, aa, 1); };
  if ((m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(kod))) { tur = "gun"; bas = gunIso(+m[1], +m[2], +m[3]); bit = gunEkle(bas, 1); }
  else if ((m = /^(\d{4})-W(\d{2})$/.exec(kod))) { tur = "hafta"; const o4 = gunIso(+m[1], 1, 4); bas = gunEkle(o4, -(haftaGunu(o4) - 1) + (+m[2] - 1) * 7); bit = gunEkle(bas, 7); }
  else if ((m = /^(\d{4})-Q([1-4])$/.exec(kod))) { tur = "ceyrek"; bas = gunIso(+m[1], (+m[2] - 1) * 3 + 1, 1); bit = ayBasi(+m[1], +m[2] * 3 + 1); }
  else if ((m = /^(\d{4})$/.exec(kod))) { tur = "yil"; bas = gunIso(+m[1], 1, 1); bit = gunIso(+m[1] + 1, 1, 1); }
  else { const mm = /^(\d{4})-(\d{2})$/.exec(kod) ?? ["", bugunGun.slice(0, 4), bugunGun.slice(5, 7)]; bas = gunIso(+mm[1], +mm[2], 1); bit = ayBasi(+mm[1], +mm[2] + 1); }
  const suren = bas <= bugunGun && bugunGun < bit;   // «YYYY-MM-DD» metinleri sözlük sırasıyla karşılaştırılır
  const hesap = sonGeceHesabi(bugun); const kayitBit = yerelGun(hesap, PIYASA_TZ);
  const pencereBit = kayitBit < bit ? kayitBit : bit; const kirpildi = pencereBit < bit;
  const gun = pencereBit > bas ? gunFarki(bas, pencereBit) : 0;
  // pencere boşsa (gelecek dönem ya da gece hesabı henüz yok) takvim aralığı korunur, saat 0 → «gece hesabı henüz yok»; kesin kayıt gibi görünmez
  return { tur, kod, bas, bit: pencereBit > bas ? pencereBit : bit, etiket: donemEtiket(kod), kirpildi, gun, saat: gun > 0 ? aralikSaati(bas, pencereBit, PIYASA_TZ) : 0, tz: PIYASA_TZ,
           suren, takvim_bit: bit, takvim_saat: aralikSaati(bas, bit, PIYASA_TZ), hesap };
}
/** T4.2 (19.12.2026): tek saat kümesinden TUTARLI sentetik örnek — Ekim 2026 (744 saat) kontrol örneğiyle birebir; diğer dönemler aynı saatlik oranlardan türer.
 *  Varsayımlar (açıkça): ölçümsüz saatler = eksik SCADA kaydı (takvimin ~1/31'i, en az 1 saat; 19/24'ü eksik kayıt, 5/24'ü sabit-donmuş bayrağı), bu saatler gece
 *  olduğundan programları 0 MWh (GEÇERLİ SIFIR; ölçüm yok ≠ sıfır: toplamlara girmez); programsız ölçüm saati yok. Böylece program = ortak + yalnız program (ölçümsüz),
 *  ölçüm = ortak + 0; kapsama, kaynak saatleri, MWh, TL ve kayıp sınıfları aynı saat kümesinden gelir. Gerçek finans formülü yok: oranlar örnek veridir.
 *  Eski _saatOlcekle (ad/sabit sayı eşleme) kaldırıldı — iç içe alanlar, kapsama ve tutarlar eski değerleri koruyordu (dış inceleme T4 s.2). */
const _r1 = (v: number) => Math.round(v * 10) / 10;
const _yuz = (v: number) => Math.round(v / 100) * 100;
const _trSayi = (v: number) => v.toLocaleString("tr-TR");
/** dönemin örnek saat kümesi — testler ve rapor bu fonksiyonu kullanır (uygulamadaki yardımcıdan bağımsız kontrol için değerler elle de hesaplanır) */
export function ornekSaatKumesi(S: number) {
  const eksik = Math.min(S, Math.max(1, Math.round(S / 31)));           // ölçümsüz saat (Ekim 744 → 24)
  const olculen = S - eksik, ortak = olculen;                            // programsız ölçüm yok → ortak = ölçülen
  const frozen = Math.min(eksik, Math.round(5 * eksik / 24)), eksikKayit = eksik - frozen;   // Ekim: 19 + 5
  const yonEksik = Math.min(ortak, Math.round(8 * ortak / 720)), hesap = ortak - yonEksik;   // dengesizlik/KÜPST hesabına giren saat (Ekim 712)
  const oneri = Math.min(144, Math.round(144 * S / 744)), bildirilen = S - oneri;
  return { S, eksik, olculen, ortak, frozen, eksikKayit, yonEksik, hesap, oneri, bildirilen };
}
/** T4.3: bugun ve secenek.sonOlcum test/kesinti örneği içindir; üretimde ikisi de saatten gelir */
export const ornekFinansalEtki = (kod = "2026-10", bugun = new Date(), secenek?: { sonOlcum?: Date }) => _ornekFinansOlustur(ornekDonem(kod, bugun), bugun, secenek?.sonOlcum ?? ornekSonOlcum(bugun));
/** T4.3 (F-01): ölçülmüş saat üst sınırı — pencere başından son geçerli ölçümün bittiği saate kadar (sonOlcum + 1 saat) */
const _olcumSiniri = (basIso: string, S: number, sonOlcum: Date): number => Math.max(0, Math.min(S, Math.floor((sonOlcum.getTime() + 36e5 - gunBasi(basIso, PIYASA_TZ)) / 36e5)));
const _ornekFinansOlustur = (D: ReturnType<typeof ornekDonem>, simdi: Date, sonOlcum: Date = ornekSonOlcum(simdi)) => {
  const K0 = ornekSaatKumesi(D.saat); const sinir = _olcumSiniri(D.bas, D.saat, sonOlcum);
  const olculen = Math.min(K0.olculen, sinir), sonrasi = K0.olculen - olculen;                 // son ölçümden sonraki pencere saatleri ölçülmüş sayılmaz (kesinti)
  const K = { ...K0, olculen, ortak: olculen, eksik: K0.eksik + sonrasi, eksikKayit: K0.eksikKayit + sonrasi, yonEksik: Math.min(olculen, Math.round(8 * olculen / 720)), hesap: olculen - Math.min(olculen, Math.round(8 * olculen / 720)) };
  const { S, eksik, ortak, frozen, eksikKayit, yonEksik, hesap, oneri, bildirilen } = K; const olcVar = olculen > 0;   // ölçüm yok ≠ sıfır: olcVar=false → tutarlar null
  const RP = 1240.5 / 744, RO = 1198.2 / 720, RT = 1251.0 / 744;        // MWh/saat — Ekim kontrol örneği (program, ölçüm, gün öncesi tahmin)
  const planMwh = _r1(RP * S), olcMwh = _r1(RO * olculen), tahMwh = _r1(RT * S);
  const sapma = _r1(olcMwh - planMwh), pct = planMwh ? Math.round(10000 * sapma / planMwh) / 100 : null;
  const tahmineGore = _r1(olcMwh - tahMwh);                              // tahmin de gece saatlerinde 0 → ortak saat tahmini = dönem tahmini
  const f = ortak / 720;                                                 // kayıp/gündüz ölçeği (Ekim 1)
  const gelir = olcVar ? _yuz(olcMwh * 2000) : null;                     // sabit tarife 2.000 TL/MWh (Ekim 2.396.400); ölçüm yoksa null
  const dAlacak = _yuz(12400 * hesap / 712), dBorc = _yuz(73700 * hesap / 712), dengesizlik = dAlacak - dBorc;   // Ekim −61.300
  const kupst = -_yuz(8900 * hesap / 712);                               // Ekim −8.900
  const toplamTl = gelir == null ? null : gelir + dengesizlik + kupst;    // Ekim 2.326.200; ölçüm yoksa null («Hesaplanmadı», sıfır değil)
  const fazla = _r1(19.1 * f), eksikM = _r1(fazla - sapma);              // net (fazla − eksik) = sapma
  const s1 = Math.round(14 * f), s2 = Math.round(9 * f), s4 = Math.round(318 * f);
  const k1 = _yuz(16300 * f), k2 = _yuz(20800 * f), k4 = _yuz(48900 * f), kayipKwh = k1 + k2, kayipTl = kayipKwh * 2;   // 2 TL/kWh = tarife
  const mumkun = Math.round(365 * f), veri = Math.round(341 * f), dogrulamaN = Math.round(360 * f);
  const refGelir = _yuz(2515200 * olculen / 720), dKayip = -_yuz(47900 * hesap / 712), perfToplam = refGelir + dKayip + kupst;
  const hesapTarihi = D.kirpildi ? D.hesap : new Date(yerelAn(D.bit, 3, 55, PIYASA_TZ));   // kırpılmış: son gece hesabı (≤ şimdi); kapanmış ve tam: dönem bitiş gününün gece hesabı
  const hesapGun = yerelGun(hesapTarihi, PIYASA_TZ); const hesapZamani = `${hesapGun}T03:55:00+03:00`;   // T4.5-C: gün piyasa diliminde → «+03:00» eki doğru (Türkiye yıl boyu UTC+3)
  const ufukBas = hesapGun; const ufukBit = gunEkle(hesapGun, 7);
  const kayipKapsam = Math.max(0, S - eksik - Math.round(19 * S / 744));
  const dislanan: Record<string, number> = {}; if (eksikKayit) dislanan.eksik = eksikKayit; if (frozen) dislanan["bayrak:frozen_value"] = frozen;
  const b = [
    _fb("satis_geliri", "Enerji satışı", gelir, "sozlesme_tahmini", "gerçekleşen üretim × tarife (sabit fiyat)", true, olculen, S, ["Satış geliri santral ayarlarındaki tarifeyle gerçekleşen üretimin çarpımıdır; fatura ya da EPİAŞ uzlaştırma sonucu değildir."]),
    _fb("dengesizlik", "Enerji dengesizlik tutarı", dengesizlik, "hesaplanan", "PVQuant yeniden hesabı (Doğruluk ve Mutabakat ile aynı saatlik hesap)", true, hesap, S, [`${_trSayi(S - hesap)} saat hesaba girmedi (ölçüm, program ya da fiyat yok).`]),
    _fb("kupst", "KGÜP sapma tutarı (KÜPST)", kupst, "hesaplanan", "kural tablosu", true, hesap, S),
    _fb("teminat", "Dengesizlik teminatı (gösterge)", null, "eksik", "EPİAŞ teminat tanımı", false, null, null, ["Risk katsayısı girilmedi ya da yeterli ay yok; tutar verilmez."]),
    _fb("uretim_dusuklugu", "Üretim düşüklüğü (gelir kaybı tahmini)", -kayipTl, "sozlesme_tahmini", "kayıp ayrışımı × sabit tarife", false, kayipKapsam, S, [`Nedeni bilinen kayıp ${_trSayi(kayipKwh)} kWh; EPI 0,94.`]),
    _fb("sozlesme_acigi", "Kullanılabilirlik sözleşme açığı (kıyas tabanı)", null, "eksik", "santral ayarı", false, null, null, ["Sözleşme eşiği girilmedi ya da kullanılabilirlik hesaplanamadı."]),
    _fb("ileri_maruziyet", "İleriye dönük maruziyet (senaryo)", -14000, "senaryo", "gelecek 168 saat programı × son 30 günün planlanan MWh başına net uzlaştırma oranı", false, 168, 168, ["Aralık (çeyrekler): -21.000 … -6.000 TL."]),
  ];
  const dengesizlikB = { ...b[1], alacak_tl: dAlacak, borc_tl: dBorc };
  b[1] = dengesizlikB;
  const toplam = { tutar_tl: toplamTl, alacak_tl: toplamTl == null ? null : Math.max(toplamTl, 0), borc_tl: toplamTl == null ? null : Math.max(-toplamTl, 0), nitelik: "sozlesme_tahmini", nitelik_ad: "sözleşme tahmini", giren: toplamTl == null ? [] : ["satis_geliri", "dengesizlik", "kupst"], eksik: toplamTl == null ? ["satis_geliri", "dengesizlik", "kupst"] : [], isaret: "artı = santral lehine (alacak), eksi = santral aleyhine (borç)" };
  return {
    donem: D, kayitli: !D.kirpildi, hesap_zamani: hesapZamani,
    uretim: { planlanan: { mwh: planMwh, saat: S, kaynak: "karisik", kaynak_etiket: "bildirilen KGÜP ve PVQuant önerisi", bildirilen_saat: bildirilen, oneri_saat: oneri, yok_saat: 0, tamamlanan_saat: eksik },
      gerceklesen: { mwh: olcVar ? olcMwh : null, saat: olculen, beklenen_saat: S, secim: "scada", secim_etiket: "SCADA ölçümü", sinir: "plant_gross_ac", sinir_etiket: "tesis brüt AC (SCADA)", kaynak_saat: { scada: olculen }, kaynak_kod: "scada", kaynak_etiket: "SCADA (tesis ölçümü; uzlaştırmaya esas sayaç değil)", ayar_etiketi: "SCADA ölçümü", kaynak_ad: "SCADA", ayar_ad: "tesis ölçümü",   // YH-003: sunucu sözlüğünün yeni alanları
        kapsama: { beklenen_saat: S, olculdu_saat: olculen, kapsama_pct: S ? _r1(100 * olculen / S) : null, dislanan } },
      tahmin: { mwh: tahMwh, saat: S, etiket: "gün öncesi tahmin (P50)" },
      sapma: { mwh: olcVar ? sapma : null, pct: olcVar ? pct : null, yon: !olcVar ? null : sapma < 0 ? "eksik" : sapma > 0 ? "fazla" : "dengede", ortak_saat: ortak, etiket: "gerçekleşen − program (artı = fazla üretim)", tahmine_gore_mwh: tahmineGore, tahmin_ortak_saat: ortak,
        ortak_program_mwh: olcVar ? planMwh : null, ortak_olculen_mwh: olcVar ? olcMwh : null, olcumsuz_program_mwh: 0.0, programsiz_olculen_mwh: null,
        saat_kumesi: { ortak, planlanan: S, olculen, program_olcumsuz: eksik, olculen_programsiz: 0, izgara: S } },   // K8.4 sunucu saat kümesi — aynı küme
      notlar: [`Dönem takvimi ${_trSayi(D.takvim_saat)} saat; gece hesabı (${hesapGun} 03:55) itibarıyla ${_trSayi(S)} saat hesaba girdi${D.takvim_saat > S ? `, kalan ${_trSayi(D.takvim_saat - S)} saat gelecek` : ""}.`, `${_trSayi(eksik)} saatte ölçüm yok${sonrasi ? ` (${_trSayi(sonrasi)} saati son geçerli ölçümden sonra)` : " (gece; program 0 MWh)"}; bu saatler 0 sayılmadı, toplamlara girmedi.`, `Program ${_trSayi(bildirilen)} saatte bildirilen KGÜP, ${_trSayi(oneri)} saatte PVQuant önerisinden kuruldu.`] },
    gelir: { bilesenler: [b[0]], toplam: { ...toplam, tutar_tl: gelir, alacak_tl: gelir, borc_tl: gelir == null ? null : 0, giren: gelir == null ? [] : ["satis_geliri"], eksik: gelir == null ? ["satis_geliri"] : [] }, tarife: { tip: "sabit", etiket: "sabit fiyat", ortalama_fiyat_tl_mwh: 2000 }, uretim_mwh: olcVar ? olcMwh : null, fiyat: { epias_saat: olculen, senaryo_saat: 0 }, resmi: null, fark_tl: null, fark_etiket: null,
      notlar: ["Serbest satışta (ikili anlaşma / GÖP) enerji satış tutarı EPİAŞ uzlaştırma bildiriminin bir kalemiyle birebir eşleşmez; resmî karşılaştırma yapılmaz."] },
    uzlastirma: { bilesenler: [b[1], b[2]], toplam: { ...toplam, tutar_tl: dengesizlik + kupst, alacak_tl: Math.max(dengesizlik + kupst, 0), borc_tl: Math.max(-(dengesizlik + kupst), 0), nitelik: "hesaplanan", nitelik_ad: "hesaplanan", giren: ["dengesizlik", "kupst"] },
      fiyat: { epias_saat: hesap, senaryo_saat: 0, yon_varsayilan_saat: 0, yon_eksik_saat: yonEksik },
      hesaplanamayan_saat: yonEksik, kural_surumu: "edt-2026-V100-edta_ayrik", segment: "lisansli_serbest", santral_tasir: true, notlar: ["Enerji dengesizlik tutarı ve KGÜP sapma tutarı PVQuant'ın EPİAŞ saatlik fiyatı ve sistem yönüyle yeniden hesabıdır; EPİAŞ uzlaştırma sonucu değildir."],
      resmi: { bilesenler: [], fark: {}, durum: null, not: "Bu dönem için EPİAŞ bildirimi yüklenmedi; Mutabakat sayfasından yüklendiğinde hesaplanan tutar ile bildirilen tutar karşılaştırılır." }, gostergeler: { bilesenler: [b[3]] }, dsg: { neden: null, uye: null } },
    dusukluk: { tahmin_hatasi: { n_saat: ortak, eksik_mwh: eksikM, fazla_mwh: fazla, net_mwh: sapma, program: "bildirilen KGÜP ve öneri karışık", wmape: 9.8, etiket: "program ile gerçekleşen farkı", dogrulama_n_saat: dogrulamaN },
      siniflar: [{ kod: "kisinti_bakim", ad: "Kısıntı, talimat ve planlı bakım", saat: s1, kayip_kwh: k1, kayip_tl: k1 * 2, nedenler: [] }, { kod: "fiziksel", ad: "Fiziksel kayıp (arıza, şebeke, kırpma)", saat: s2, kayip_kwh: k2, kayip_tl: k2 * 2, nedenler: [] },
        { kod: "olcum", ad: "Ölçüm yok", saat: eksik, kayip_kwh: null, kayip_tl: null, nedenler: [] }, { kod: "aciklanmayan", ad: "Açıklanmayan sapma (tahmin belirsizliği dâhil)", saat: s4, kayip_kwh: k4, kayip_tl: null, nedenler: [] }],
      kayip: { durum: "ok", mumkun_saat: mumkun, veri_saat: veri, epi: 0.94, toplam_kayip_kwh: kayipKwh, toplam_kayip_tl: kayipTl, fiyatsiz_saat: 0 }, fiyat: { kaynak: "tarife", tip: "sabit", senaryo_saat: 0, etiket: "sabit tarife" }, sozlesme: null,
      bilesenler: [b[4], b[5]], notlar: ["Üretim düşüklüğü, hava tahmini girdili fizik beklentisi ile gerçekleşen arasındaki farkın neden sınıflarıdır; TL karşılığı gelir kaybı tahminidir, uzlaştırma kalemi değildir.", "Program ile gerçekleşen arasındaki fark tahmin hatasıdır; mali karşılığı enerji dengesizlik tutarı ve KGÜP sapma tutarıdır."] },
    maruziyet: { program_mwh: 286.4, saat: 168, kaynak: { bildirilen: 24, son_tahmin: 144 }, gecmis_gun: 30, oran_tl_mwh: { p25: -73.4, p50: -48.9, p75: -21.0 }, aralik_tl: { p25: -21000, p50: -14000, p75: -6000 }, nitelik: "senaryo",
      notlar: ["İleriye dönük maruziyet senaryodur: gelecek günlerin programı × son dönemde planlanan MWh başına gerçekleşen net uzlaştırma tutarının dağılımı (çeyrekler)."], bilesenler: [b[6]], ufuk: { bas: ufukBas, bit: ufukBit, gun: 7, gecmis_gun_pencere: 30 } },
    bilesenler: b, toplam, toplam_etiket: "nakit merceği (C1): pozisyon × fiyat + EDT(+) − EDT(−) − KÜPST (net; resmî satırlar, DSG, referans gelir, kayıp, göstergeler, üretim düşüklüğü ve maruziyet toplama girmez)",
    // F0/F1 (02.12.2026): mercekler TEMSİLİ — sabit tarife rejimi: nakit = UEVM×tarife + EDT − KÜPST (sorumlu beyanı yok → senaryo); performans = UEVM×PTF referansı − kayıp − KÜPST (bilgi)
    mercekler: {
      nakit: { bilesenler: [{ ...b[0], taban: "uevm_tarife" }, { ...dengesizlikB, nitelik: "senaryo", nitelik_ad: "senaryo", taban: "edt_brut", notlar: [...dengesizlikB.notlar, "Dengesizlik sorumlusu beyan edilmedi; santral varsayımıyla senaryo (doğrulanmadı)."] }, { ...b[2] }],
        toplam: { ...toplam, nitelik: "senaryo", nitelik_ad: "senaryo" }, etiket: "nakit (C1): pozisyon × fiyat + EDT(+) − EDT(−) − KÜPST" },
      performans: { bilesenler: [_fb("satis_geliri_uevm", "Referans gelir (UEVM × PTF)", refGelir, "senaryo", "gerçekleşen (UEVM) × PTF — performans merceği referansı", true, hesap, S),
        _fb("dengesizlik_kaybi", "Dengesizlik kaybı (referansa göre)", dKayip, "senaryo", "UEVM×PTF − (pozisyon×PTF + EDT) (dengesizlik.saatlik)", true, hesap, S, ["Performans merceği (C2): referans gelir UEVM × PTF'den düşülür; brüt EDT ile aynı toplama girmez."]), { ...b[2] }],
        toplam: { ...toplam, tutar_tl: perfToplam, alacak_tl: Math.max(perfToplam, 0), borc_tl: Math.max(-perfToplam, 0), nitelik: "senaryo", nitelik_ad: "senaryo", giren: ["satis_geliri_uevm", "dengesizlik_kaybi", "kupst"] }, etiket: "performans (C2): referans gelir (UEVM × PTF) − dengesizlik kaybı − KÜPST" },
      varsayilan: "nakit", rejim: "sabit", dengesizlik_sorumlusu: { sorumlu: "beyan_yok", kaynak: "beyan yok — santral varsayımıyla senaryo", dogrulandi: false },
      notlar: ["sabit rejimi: nakit = UEVM×tarife + EDT (sorumlu: beyan_yok) − KÜPST; performans merceği PTF referanslı bilgi görünümüdür."] },
    basabas: { kayip_mwh_basina_tl: olcMwh ? Math.round(100 * -dKayip / olcMwh) / 100 : null, kayip_tl: dKayip, gerceklesen_mwh: olcMwh, kapsam_saat: hesap, beklenen_saat: S, nitelik: "senaryo", kaynak: "dengesizlik.saatlik kayıp (C2) / gerçekleşen üretim",
      not: "Birim maliyet varsayılanı: bu dönemde referansa göre dengesizlik kaybının gerçekleşen MWh başına değeri; senaryodur, model katkısı kanıtı değildir." },
    uyarilar: [{ kod: "dengesizlik_sorumlusu_beyan_yok", seviye: "uyari", metin: "sabit rejiminde dengesizlik tutarını kimin taşıdığı beyan edilmedi; santral varsayımıyla senaryo hesaplandı (NOT VERIFIED). Santral ayarlarında dengesizlik_sorumlusu (santral | karsi_taraf) beyan edin." }],
    oneriler: [
      { kod: "bildirim_yok", tur: "eylem", tur_ad: "eylem", metin: "Resmî uzlaştırma bildirimi yüklendiğinde hesaplanan tutar ile bildirilen tutar karşılaştırılabilir; EPYS'den indirdiğiniz dosyayı Mutabakat sayfasına yükleyin.", sayfa: "mutabakat", dayanak: null },
      { kod: "sozlesme_esigi", tur: "bilgi", tur_ad: "bilgi", metin: "Kullanılabilirlik sözleşme eşiği girilmediğinden sözleşme açığı hesaplanmadı; O&M sözleşmenizdeki eşiği Santral ayarlarına girebilirsiniz.", sayfa: "santralim", dayanak: null },
      { kod: "maruziyet", tur: "bilgi", tur_ad: "bilgi", metin: "Gelecek 7 günün programı için tahmini net uzlaştırma aralığı -21.000 … -6.000 TL (senaryo). Program düzeltmesi bu aralığı değiştirebilir; gerçekleşen tutar piyasa fiyatına ve sapmaya bağlıdır.", sayfa: "tahminler", dayanak: null },
      { kod: "dsg_kodu", tur: "bilgi", tur_ad: "bilgi", metin: "DSG kodu girilmediğinden DSG içi netleşme hesaplanmadı; Dengeden Sorumlu Grup üyeliğiniz varsa kodu Santral ayarlarına girin.", sayfa: "santralim", dayanak: null }],
    meta: { hesap_zamani: hesapZamani, sozluk_surumu: "2026-11-11", yazilim_surumu: "v2.584-ornek", uretim_girdisi: "scada", pencere_gun: D.gun, segment: "lisansli_serbest", pozisyon: { kaynak: "program", sabit_mwh: null },
      kural_surumu: "edt-2026-V100-edta_ayrik", fiyat: { epias_saat: hesap, senaryo_saat: 0 }, program_kaynak: { kaynak: "karisik", bildirilen_saat: bildirilen, oneri_saat: oneri, tamamlanan_saat: eksik }, tarife: { tip: "sabit", sha: "3b8f6bc9000ebbd5" }, bildirim: null, rejim: "sabit", dengesizlik_sorumlusu: { sorumlu: "beyan_yok", kaynak: "beyan yok — santral varsayımıyla senaryo", dogrulandi: false }, cikti_surumu: "1.2", hesap_durumu: "kismi", senaryo: null,
      isaret: "artı = santral lehine (alacak), eksi = santral aleyhine (borç)" },
  };
};
