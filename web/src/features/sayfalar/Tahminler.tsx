import { useEffect, useMemo, useState } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { api, bellekten, ayniysaEskisi } from "../../api/client";
import type { SantralOzeti, TahminSerisi, Nowcast } from "../../api/types";
import { Kart, Sayfa, sayiTr, SayfaIskeleti, YerTutucu } from "./parcalar";
import { yuzdeTr } from "../../lib/bicim";   // 16.11: yüzde işaret sırası tek kural (−%8,4)
import { TAHMIN_ETIKETI } from "../../lib/durum";
import { Meta } from "../../lib/Meta";
import { useT0 } from "../../lib/useT0";
import { type ActualPoint, type ForecastPoint, type Plant } from "./ProductionForecastChart";
import { TahminGrafigiSecici, surekliIstendi } from "../../grafik/bilesen/secici";   // 29.11 grafik-p0: yeni grafik katmanı (A/B seçici); 01.12: sürekli prototipte yardım tekil («nasıl okunur»)
import {
  GUNLUK_MOD,
  dilimle,
  gunlukToplamlar,
  mwhOndalik,
  simdiDegeri,
  type Ufuk,
} from "./tahminPencere";

/**
 * v2 (data-correctness pass, D1/D2/D4/D5/D6):
 *  - ONE fetch: the full archive series (ufuk="16d"); every tab is a
 *    client-side slice around ONE anchor t0 (now floored to the hour).
 *  - The now-value is computed once and shared by all views (D2).
 *  - Daily totals derive from the plotted slice, so rows always match the
 *    window; P10–P90 totals populate from the hourly quantiles, and the
 *    column disappears entirely when the run has none (D6).
 *  - "16d" tab renamed "15g": the horizon is 360 h (v2.156 user decision);
 *    the subtitle states the ACTUAL forecast hours in the slice, with the
 *    past context declared separately (D4).
 */

const UFUK = { "24h": "24s", "72h": "72s", "7d": "7g", "16d": "15g" } as const;
// 24.10: grafik özellikleri sabit nesne — her render'da yeni {} üretilip option'ın yeniden kurulmasını önler
const GRAFIK_OZELLIKLERI = { exportButtons: true } as const;  // v2.228: PNG/CSV — SaaS eylemi

export function Tahminler({ plantId, kgupGit }: { plantId: string; kgupGit?: () => void }) {   // v2.608 (F5-A): KGÜP kartları kendi sayfasında
  const ds = useDamgaSurumu();   // 26.10 eşzamanlama
  const [ufuk, setUfuk] = useState<Ufuk>("7d");
  // 24.10 açık tema geçiş turu — BEŞ İSTEK BAĞIMSIZ, BAYAT-ÖNCE (Portföy kalıbı). v2.327'nin tek kapısı grafiği KGÜP
  // önizleme/nowcast/koşu listesine bekletiyordu. Şimdi grafik, tahmin serisi + özet gelir gelmez; program, kısa ufuk ve
  // aralık notu kendi yanıtlarını bekler (yer tutucu). Bellekte son seri/özet varsa sayfa anında çizilir.
  // undefined = yolda, null = yok/alınamadı. ufuk seçici istemci tarafı dilimleme (değişmedi).
  type Durum = "bekliyor" | "tamam" | "hata";
  const [seri, setSeri] = useState<TahminSerisi | null | undefined>(() => bellekten.tahmin(plantId, "16d"));
  const [ozet, setOzet] = useState<SantralOzeti | null | undefined>(() => bellekten.ozet(plantId));
  const [cekD, setCekD] = useState<{ seri: Durum; ozet: Durum }>({ seri: "bekliyor", ozet: "bekliyor" });
  const [nc, setNc] = useState<Nowcast | null | undefined>(undefined);   // v2.266
  // v2.273: son koşunun bant kaynağı (ensemble üyeleri / model) — dip notta dürüstçe söylenir
  const [bantYazisi, setBantYazisi] = useState<string | null>(null);
  useEffect(() => {
    let acik = true;
    setSeri(bellekten.tahmin(plantId, "16d")); setOzet(bellekten.ozet(plantId)); setCekD({ seri: "bekliyor", ozet: "bekliyor" });
    setNc(undefined); setBantYazisi(null);
    api.tahmin(plantId, "16d").then((v) => { if (acik) { setSeri((e) => ayniysaEskisi(e, v)); setCekD((d) => ({ ...d, seri: "tamam" })); } }, () => { if (acik) { setSeri((e) => e ?? null); setCekD((d) => ({ ...d, seri: "hata" })); } });
    api.ozet(plantId).then((v) => { if (acik) { setOzet((e) => ayniysaEskisi(e, v)); setCekD((d) => ({ ...d, ozet: "tamam" })); } }, () => { if (acik) { setOzet((e) => e ?? null); setCekD((d) => ({ ...d, ozet: "hata" })); } });
    api.nowcast(plantId).then((v) => { if (acik) setNc(v); }, () => { if (acik) setNc(null); });
    api.kosular(plantId).then((k) => {
      if (!acik) return;
      const b = k[0]?.bant;
      const s = k[0]?.sapma;
      const sy = s?.aktif ? `; son ${sayiTr(s.n_gun ?? 0)} günün ölçümüyle ${yuzdeTr(((s.oran_genel ?? 1) - 1) * 100, 1)} düzeltildi` : "";
      const gi = k[0]?.etiket === "gun_ici" ? "; gün içi güncelleme (güncel bölgesel hava tahmini)" : "";
      // G2-08: aralığın gerçek ufku künyeden (iddia değil, ölçüm); P50 daha ileri gidiyorsa açıkça söylenir
      const bu = k[0]?.bant_ufuk_saat; const tu = k[0]?.tahmin_ufuk_saat;
      const uf = bu != null ? `; aralık ilk ${sayiTr(Math.floor(bu / 24))} gün için${tu != null && tu > bu ? `, sonrasında yalnız beklenen üretim (bant yok)` : ""}` : "";
      setBantYazisi((!b ? "" : b.kaynak === "gefs" ? `${sayiTr(b.uye ?? 0)} üyeli hava tahmini topluluğundan türetilen aralık` : "model aralığı") + sy + gi + uf || null);
    }, () => { if (acik) setBantYazisi(null); });
    return () => { acik = false; };
  }, [plantId, ds]);   // 26.10 eşzamanlama: damga değişince yeniden çekilir
  // sayfa, seri ve özet ikisi de bilinince (bellekten ya da ağdan) çizilir; biri alınamadıysa boş durum
  const hazir = (seri !== undefined || cekD.seri !== "bekliyor") && (ozet !== undefined || cekD.ozet !== "bekliyor");
  const tazeleniyor = hazir && (cekD.seri === "bekliyor" || cekD.ozet === "bekliyor");

  const t0 = useT0();   // E10 (K2 Teal): dakikalık/görünürlükte yenilenen çıpa (eskiden useMemo(..., []) ile bir kez)
  const nowVal = useMemo(
    () => (seri ? simdiDegeri(seri.saatlik, t0) : null),
    [seri, t0],
  );
  const dilim = useMemo(
    () => (seri ? dilimle(seri.saatlik, t0, ufuk) : null),
    [seri, t0, ufuk],
  );
  const gunlukVeri = useMemo(
    () =>
      dilim && ozet ? gunlukToplamlar(dilim.saatlik, ozet.tz, seri?.gun_kapsami ?? []) : [],   // Paket 7 (T-02): gün kapsamı sunucudan
    [dilim, ozet, seri],
  );
  const bantVar = gunlukVeri.some((g) => g.p10Kwh !== null);
  // 24.10: grafik girdileri dilim/seri/özet değişmeden aynı referans kalır — KGÜP, nowcast, koşu yanıtları ya da
  // tema değişimi geldiğinde ECharts option'ı boşuna yeniden kurulmaz (eski inline map'ler her render'da yeni diziydi)
  const grafikTahmin = useMemo<ForecastPoint[]>(
    () => (dilim ? dilim.saatlik.map((s) => ({ ts: s.ts, p10: s.p10_kw, p50: s.p50_kw, p90: s.p90_kw, p25: s.p25_kw, p75: s.p75_kw })) : []),
    [dilim],
  );
  const grafikGercek = useMemo<ActualPoint[]>(
    () => (dilim ? dilim.saatlik.filter((s) => s.gercek_kw !== null).map((s) => ({ ts: s.ts, kw: s.gercek_kw as number })) : []),
    [dilim],
  );
  const grafikSantral = useMemo<Plant | null>(
    () => (seri && ozet ? { acCapacityKw: seri.ac_tavani_kw ?? ozet.ac_tavani_kw, lat: ozet.lat, lon: ozet.lon, timezone: ozet.tz } : null),
    [seri, ozet],
  );

  // 18.11 gezinme (Parti A #7): iskelet gerçek başlıkla — önceden başlıksız genel iskelet, sayfa adı ancak veri gelince (≈360 ms) görünüyordu
  if (!hazir) return <Sayfa baslik="Tahminler" alt="Saatlik tahmin ve geçmiş; en son tahmin."><SayfaIskeleti kpi={0} kart={2} bas={false} /></Sayfa>;
  return (
    <Sayfa
      baslik="Tahminler"
      alt={
        dilim
          ? `${dilim.tahminSaat} saatlik tahmin, son ${dilim.gecmisSaat} saatin geçmişiyle; en son tahmin.`
          : ""
      }
      sag={
        <>
          {(tazeleniyor || cekD.seri === "hata" || cekD.ozet === "hata") && (
            <span className="cip">{tazeleniyor ? "güncelleniyor" : "güncellenemedi"}</span>
          )}
          <div className="sekme">
            {(Object.keys(UFUK) as Ufuk[]).map((u) => (
              <button
                key={u}
                aria-pressed={u === ufuk}
                onClick={() => setUfuk(u)}
              >
                {UFUK[u]}
              </button>
            ))}
          </div>
        </>
      }
    >
      {/* v2.608 (Faz 5 F5-A): üretim programı (KGÜP) ve revizyon önerisi kendi sayfasına taşındı; eski yer imleri için bağlantı */}
      {kgupGit && <p className="soluk t-ikincil" style={{ margin: "0 0 14px" }}>Yarının üretim programı (KGÜP) ve bugünün revizyon önerisi <button type="button" className="plat-baglanti" onClick={kgupGit}>KGÜP sayfasında</button>.</p>}
      {(!seri || !ozet) && (
        <Kart baslik="Saatlik tahmin ve P10–P90 aralığı">
          <div className="bos-durum">
            <div className="bos-bas">Tahmin gösterilemiyor</div>
            <p>Bu santral için kayıtlı tahmin bulunamadı ya da sunucudan alınamadı; sayfayı yenileyin.</p>
          </div>
        </Kart>
      )}
      {seri && ozet && dilim && grafikSantral && (
        <div className="kart-sutunu">   {/* G2 Y-6 (UAT video, 21.11): «Günlük toplamlar» 1382 px'te 1,9fr/1fr ızgaranın dar sütununda yatay kaydırıyor, değer sütunu hiç görünmüyordu → tam satır; QA İ-2: 14 px aralık */}
          <Kart
            baslik={
              GUNLUK_MOD[ufuk]
                ? "15 günlük üretim tahmini"   /* 01.12 K2S tur 5: günlük enerji sütunları (Σ saatlik P50; günlük medyan değil) */
                : "Saatlik tahmin ve P10–P90 aralığı"
            }
          >
            <TahminGrafigiSecici
              forecast={grafikTahmin}
              actual={grafikGercek}
              nowMs={t0}
              nowValue={nowVal}
              gunes={seri.gunes}
              mode={GUNLUK_MOD[ufuk] ? "daily" : "hourly"}
              plant={grafikSantral}
              features={GRAFIK_OZELLIKLERI}
              height={360}
              kunye={{ kosuZamani: seri.kosu_zamani || null, ufukSaat: dilim.nominalSaat, mod: seri.mod }}
            />
            {/* G4-C1 (QA Ö-2): sentetik/arşiv santralde amber seri «ölçüm» diye okunmasın */}
            {grafikGercek.length > 0 && seri.gercek_veri_turu && seri.gercek_veri_turu !== "canli" && (
              <p className="t-ikincil" style={{ color: "var(--soluk)", margin: "10px 0 0" }}>
                Gerçekleşen seri {seri.gercek_veri_turu === "sentetik" ? "sentetik veridir" : seri.gercek_veri_turu === "tarihsel_arsiv" ? "tarihsel arşiv verisidir" : "canlı ölçüm değildir"}; canlı ölçüm olarak okunmamalı.
              </p>)}
            {/* 23.10 altıncı tur: tahmin kimliği (mod · aralık kaynağı) görünür tek satır; uzun «Ne gösterir»
                açıklaması açılır alanda (details) — metin aynen, bilgi kaybı yok */}
            <p className="soluk t-ikincil" style={{ margin: "12px 0 0" }}>
              {/* v2.605 (F4-K): tahmin etiketi (gece / gün içi / elle) ve hava tahmini kaynaklarının üretim zamanları — etiket sözlüğü parcalar'da */}
              Son tahmin Mod {seri.mod ?? "—"}{seri.mod === "A" && seri.kalibrasyon_var === false ? " · kalibrasyonsuz fiziksel model" : ""}{seri.etiket && TAHMIN_ETIKETI[seri.etiket] ? ` · ${TAHMIN_ETIKETI[seri.etiket]}` : ""}.{bantYazisi ? ` Aralık: ${bantYazisi}.` : ""}
              {seri.nwp_bilesenler && Object.keys(seri.nwp_bilesenler).length > 0 && (
                <> Hava tahmini kaynakları: {Object.entries(seri.nwp_bilesenler).map(([k, v]) => `${k} ${new Date(v).toLocaleString("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`).join(" · ")}.</>
              )}
            </p>
            {!surekliIstendi() && <details className="aciklama">
              <summary>Ne gösterir</summary>
              <p>
                En son tahminin saatlik üretimi. P50 çizgisi beklenen üretim; iç bant P25–P75, dış bant P10–P90 (nominal
                aralıklar; saatlerin %50 / %80'inin içinde kalması beklenir). Geçmiş saatlerdeki çizgi o saat için yayımlanmış tahmindir;
                ölçülen üretim ayrı renkte çizilir. Değerler saatlik ortalamadır; tahminler güncellenmez, her yeni tahmin ayrıca kaydedilir.
              </p>
            </details>}
          </Kart>
          <Kart baslik="Günlük toplamlar">
            {/* 23.10 altıncı tur: grafikle aynı dil — gövde ailesi + tabular (.veri.sayisal), mono kalktı */}
            <div className="grafik-kaydir">
            <table className="veri sayisal">
              <thead>
                <tr>
                  <th>Tarih</th>
                  <th>Beklenen (P50) MWh</th>
                  {bantVar && <th title="Senaryolarda günün toplam üretiminin %10–%90 aralığı. Saatlik aralıkların toplamı değildir; Finansal etki › Yarının riski ile aynı sayıdır.">Günlük olası aralık (MWh)</th>}   {/* YH-006 */}
                </tr>
              </thead>
              <tbody>
                {gunlukVeri.map((g) => (
                  <tr key={g.etiket}>
                    <td>{g.etiket}{g.kismi ? " *" : ""}</td>
                    <td>{g.p50Kwh == null ? "—" : sayiTr(g.p50Kwh / 1000, mwhOndalik(g.p50Kwh))}
                      {g.kapsamNotu && <span className="hucre-alt soluk t-kucuk" style={{ display: "block" }}>{g.kapsamNotu}</span>}</td>
                    {bantVar && (
                      <td style={{ color: "var(--ikincil)" }}>
                        {g.p10Kwh !== null && g.p90Kwh !== null
                          ? `${sayiTr(g.p10Kwh / 1000, mwhOndalik(g.p50Kwh ?? g.p90Kwh))} – ${sayiTr(g.p90Kwh / 1000, mwhOndalik(g.p50Kwh ?? g.p90Kwh))}`
                          : <span className="soluk" title="Bu gün için günlük olası aralık yok: günün yalnız bir bölümü gösteriliyor ya da tahminin alt / üst sınırı eksik (hava tahmini topluluğunun ufku aşılmış olabilir)">Bant yok</span>}   {/* G2-08; YH-006 */}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
            {gunlukVeri.some((g) => g.kismi) && (
              <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>
                * dönemin yalnız bir bölümü kapsanan gün
              </p>
            )}
          </Kart>
        </div>
      )}
      {/* v2.266 (Dalga 5.18): kısa ufuk — ölçüm persistansı; uydu değil. Canlı SCADA yoksa dürüstçe tire. */}
      <Kart baslik="Önümüzdeki 6 saat — son ölçümlere göre düzeltme" style={{ marginTop: 14 }}   /* QA G2 şart 3 (önceden de vardı): «Günlük toplamlar» ile arada 0 px */
        sag={<span className="cip">{nc === undefined ? "hesaplanıyor" : nc?.durum === "ok" ? <Meta items={[`düzeltme oranı ${sayiTr(nc.oran ?? 0, 2)}`, `son ${sayiTr(nc.n_saat)} saat`]} /> : nc?.durum === "gece" ? "gece: beklenen (P50)" : "canlı ölçüm gerektirir"}</span>}>
        {nc === undefined ? <YerTutucu yukseklik={70} />   /* G2 O-1 (P-7): 322 px iskelet boş durumda kartı çökertiyordu; QA ölçümü dolu kart 190 px → içerik ~70; tablo gelirse büyür */
         : !nc || nc.durum === "scada_bayat" || nc.durum === "sanal_test" || nc.durum === "olcum_yok" || nc.durum === "tahmin_yok" ? (
          /* 23.10 altıncı tur: boş durum iki kademe — API'nin nedeni başlık, ne yaptığı açıklama */
          <div className="bos-durum">
            <div className="bos-bas">
              {nc?.not ?? "Hesaplanamadı"}{nc?.tazelik_saat != null && <span className="soluk" style={{ fontWeight: 400 }}> (son ölçüm {nc.tazelik_saat >= 48 ? `${sayiTr(nc.tazelik_saat / 24, 0)} gün` : `${sayiTr(nc.tazelik_saat, 0)} saat`} önce)</span>}
            </div>
            <p>Bu düzeltme, son 3 saatte ölçülen üretimin tahmine oranını ileriye taşır; yalnız canlı SCADA bağlantısı olan santrallerde çalışır.</p>
          </div>
        ) : (
          <>
            <div className="grafik-kaydir">
              <table className="veri">
                <thead><tr><th>Saat</th><th>Beklenen (P50)</th><th>Düzeltilmiş</th><th>Düzeltme ağırlığı</th></tr></thead>
                <tbody className="mono">
                  {nc.ufuk.map((u) => (
                    <tr key={u.ts}><td>{new Date(u.ts).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}</td>
                      <td>{sayiTr(u.p50_kw)} kW</td><td>{sayiTr(u.nowcast_kw)} kW</td><td>{yuzdeTr(u.agirlik * 100, 0)}</td></tr>))}
                </tbody>
              </table>
            </div>
            <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>
              Son {sayiTr(nc.n_saat)} saatin ölçüm/tahmin oranı ({sayiTr(nc.oran ?? 0, 2)}) ileriye doğru azalan ağırlıkla beklenen değere (P50)
              karıştırılır; 6 saat sonrası beklenen değerdir. Gün içi program güncellemesi için yol göstericidir; kayıt yazmaz.
            </p>
          </>
        )}
      </Kart>
    </Sayfa>
  );
}
