import { useEffect, useMemo, useState } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import type { EChartsOption } from "echarts";
import { api, bellekten, ayniysaEskisi, hataDurumu, rolum } from "../../api/client";
import { IZLEYICI_IPUCU, IZLEYICI_NOTU, tlGorur, yazabilir as yazabilirMi } from "../../lib/rol";   // YH-033; R4: gelir cümlesi izleyicide yok
import { PIYASA_TZ, yerelParca } from "../../lib/takvim";   // T4.5-C (F-16)
import type { AylikBeklenti, SantralOzeti, Bankable, PDegerleri, Performans } from "../../api/types";
import { EChart } from "../../lib/EChart";
import { useTema } from "../../lib/useTema";
import { Cubuklar } from "../santralim/Cubuklar";
import { raporBiyik, raporCubukEkseni, raporDegerEkseni, raporDegerEtiketi, raporIpucu, raporTabanEkseni, seriRengi } from "../../grafik/rapor";
import { GrafikIskeleti, Kart, Kpi, KpiIskeleti, MetinIskeleti, SatirlarIskeleti, Sayfa, sayiTr, isiTonu, isiMetni, TabloIskeleti, type IskeletSutun } from "./parcalar";
import { yuzdeTr } from "../../lib/bicim";   // 16.11: yüzde işaret sırası tek kural (−%8,4)
import { Meta } from "../../lib/Meta";
import { olcumAdi } from "../../lib/olcumKaynagi";   // YH-003
import { ORTALAMA_BILGI, gelirCumlesi, ortalamaAlt, p90Gelir, p90Ortalama, p90TekYil } from "../../lib/pdegerKart";   // YH-007

const AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz",
               "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];

/** v2.78-C — KUTU-2 sayfasi: uc kart (bu ayin P10/50/90) + 20 yil
 *  serpilisi + P10-P90 bandi + gerceklesen uretim cubugu (ozet'ten).
 *  NWP aya UZATILMAZ — beklenti iklimden gelir (sartname). */
export function Aylik({ plantId }: { plantId: string }) {
  const yaz = yazabilirMi(rolum());   // YH-033: izleyicide yeniden hesap pasif (sunucu da reddeder)
  const ds = useDamgaSurumu();   // 26.10 eşzamanlama
  // 24.10 açık tema geçiş turu — ÜÇ İSTEK BAĞIMSIZ, BAYAT-ÖNCE (Portföy kalıbı). v2.327'nin tek kapısı KPI'ları ve ışınım
  // grafiğini en yavaş isteğe (yıllık beklenti hesabı) bekletiyordu. Şimdi aylık beklenti gelir gelmez sayfa; yıllık beklenti
  // ve gerçekleşen üretim kartları kendi yanıtlarını bekler. Bellekte son yanıt varsa anında çizilir. undefined = yolda.
  type Durum = "bekliyor" | "tamam" | "hata";
  const [b, setB] = useState<AylikBeklenti | null | undefined>(() => bellekten.aylik(plantId));
  const [bD, setBD] = useState<Durum>("bekliyor");
  const [bHata, setBHata] = useState<string | null>(null);   // G1-C (UAT Y-3): 404 = «birikiyor»; başka hata boş durum gibi gösterilmez
  const [o, setO] = useState<SantralOzeti | null | undefined>(() => bellekten.ozet(plantId));
  // v2.278: bankable yıllık beklenti — saklı sonuç; "yenile" 1–2 dk sürer (19 yıl × fizik koşusu)
  // 18.11 Aylık (Grup 1): yıllık beklenti, P-değerleri ve performans da BAYAT-ÖNCE (santral geçişinde bellekte olan anında, ağdan tazelenir);
  // sayfa .akis bölüm ritminde (kartlar 0 px bitişikti), sayfaya özel iskelet (başlık anında, 3 KPI + yıllık beklenti kartı kalıbı).
  const [bk, setBk] = useState<Bankable | null | undefined>(() => bellekten.bankable(plantId));
  const [bkMesaj, setBkMesaj] = useState<string | null>(null);
  const [pd, setPd] = useState<PDegerleri | null | undefined>(() => bellekten.pDegerleri(plantId));   // 04.11 v2.534 (P8b-1): yıl yıl P-değerleri ve gerçekleşen kıyası
  const [pf, setPf] = useState<Performans | null | undefined>(() => bellekten.performans(plantId));   // 05.11 v2.542 (P8b-2): ölçülen havayla beklenen üretim ve EPI
  // YH-007: P90 kartları ve gelir cümlesi tek yerden (lib/pdegerKart) — tablonun satırlarıyla aynı sayı
  const tekYil = p90TekYil(bk, pd), ortalama = p90Ortalama(bk, pd), gelir = p90Gelir(bk, pd, tlGorur(rolum()));
  const bkYenile = () => { setBkMesaj("Hesaplanıyor: 19 yıllık fiziksel model hesabı, 1–2 dakika…"); api.bankableHesapla(plantId).then((r) => { setBk(r); setBkMesaj(null); api.pDegerleri(plantId).then(setPd, () => {});   /* YH-007: kartlar P-değeri yanıtını okur — yeni kayıtla birlikte tazelenir */ }).catch((e) => setBkMesaj(String((e as Error).message ?? e))); };
  const { n, oku } = useTema();

  useEffect(() => {
    let acik = true;
    setB(bellekten.aylik(plantId)); setBD("bekliyor"); setBHata(null); setO(bellekten.ozet(plantId)); setBk(bellekten.bankable(plantId));
    api.aylik(plantId).then((v) => { if (acik) { setB((e) => ayniysaEskisi(e, v)); setBD("tamam"); } }, (e) => { if (acik) { setB((x) => x ?? null); setBD("hata"); const d = hataDurumu(e); if (d !== 404) setBHata(d ? `Hata kodu ${d}.` : "Bağlantı kurulamadı."); } });   // G1-C
    api.ozet(plantId).then((v) => { if (acik) setO((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setO((e) => e ?? null); });
    api.bankable(plantId).then((v) => { if (acik) setBk((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setBk(null); });
    setPd(bellekten.pDegerleri(plantId)); api.pDegerleri(plantId).then((v) => { if (acik) setPd((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setPd(null); });
    setPf(bellekten.performans(plantId)); api.performans(plantId).then((v) => { if (acik) setPf((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setPf(null); });
    return () => { acik = false; };
  }, [plantId, ds]);   // 26.10 eşzamanlama
  const hazir = b !== undefined || bD !== "bekliyor";
  const birikiyor = hazir && b === null && !bHata;   // aylık beklenti 404 → «birikiyor» kartı; G1-C: diğer hatalar «alınamadı» kartı
  const tazeleniyor = hazir && bD === "bekliyor";

  // Solargis Tablo 4.3/5.2 formati: sayi + isi-skalasi arka plan (v2.115)
  const matris = useMemo(() => {
    const yl = b?.yillik ?? [];
    const yillar = [...new Set(yl.map((r) => r.yil))].sort();
    const huc = new Map<string, number>();
    let lo = Infinity, hi = -Infinity;
    yl.forEach((r) => { if (r.ghi_kwh_m2 !== null) {
      huc.set(`${r.yil}-${r.ay}`, r.ghi_kwh_m2);
      lo = Math.min(lo, r.ghi_kwh_m2); hi = Math.max(hi, r.ghi_kwh_m2);
    } });
    const satirlar = yillar.map((y) => {
      const aylar = Array.from({ length: 12 }, (_, i) => huc.get(`${y}-${i + 1}`) ?? null);
      const tam = aylar.every((v) => v !== null);
      return { ad: String(y), aylar,
               yil: tam ? aylar.reduce((a, c) => a! + c!, 0) : null };
    });
    const ort = Array.from({ length: 12 }, (_, i) => {
      const v = satirlar.map((r) => r.aylar[i]).filter((x): x is number => x !== null);
      return v.length ? v.reduce((a, c) => a + c, 0) / v.length : null;
    });
    const tamYillar = satirlar.filter((r) => r.yil !== null).map((r) => r.yil as number);
    return { satirlar, ort,
             ortYil: tamYillar.length ? tamYillar.reduce((a, c) => a + c, 0) / tamYillar.length : null,
             lo, hi,
             yilLo: tamYillar.length ? Math.min(...tamYillar) : 0,
             yilHi: tamYillar.length ? Math.max(...tamYillar) : 1 };
  }, [b]);

  // v2.226: rampa parcalar.tsx'ten — Santralim'in parmak iziyle AYNI dil
  // (F duraklari, iki temali); metin rengi de ayni yardimcidan.
  const koyuTema = typeof document !== "undefined" &&
    document.documentElement.dataset.tema === "koyu";
  const solargisTon = (t: number) => isiTonu(t, koyuTema);
  const tonMetni = (t: number) => isiMetni(t, koyuTema);

  const option = useMemo(() => {
    // Solargis PDF standardı (26.12.2026): eksen, ızgara, ipucu ortak rapor kurucusundan; ışınım sütunu PDF'in GHI mavisi (Şekil 4.1), bıyık arduvaz
    const bek = b?.beklenti ?? [];
    // Solargis Fig 4.1 dili: aylik toplam duz-renk sutun; ustune P10-P90
    // hata araligi (bankable "deger + belirsizlik" gelenegi).
    // 26.12.2026: eksen tavanı veriden (en yüksek P90 ucu + değer etiketi payı); değer etiketi bıyığın ÜSTÜNDE çizilir (eskiden çubuğun 16 px üstünde
    // sabit duruyor, uzun bıyıkta üstü çiziliyor ve tavana taşıyordu). Taban 0.
    const tepe = Math.max(0, ...bek.map((r) => Math.max(r.p50 ?? 0, r.p90 ?? 0)));
    const etiketYazisi = raporDegerEtiketi(oku);
    return {
      grid: { left: 52, right: 12, top: 28, bottom: 28 }, animation: false,
      tooltip: { trigger: "axis", ...raporIpucu(oku),
        formatter: (ps: unknown) => {
          const arr = ps as { dataIndex: number }[];
          const r = bek[arr[0]?.dataIndex];
          if (!r) return "";
          const f = (v: number | null) => v === null ? "—" : sayiTr(v);
          return `${AYLAR[r.ay - 1]}<br/>P50: ${f(r.p50)} kWh/m²<br/>` +
                 `P10–P90: ${f(r.p10)} – ${f(r.p90)}`;
        } },
      xAxis: { type: "category", data: AYLAR, ...raporTabanEkseni(oku) },
      yAxis: { type: "value", name: "[kWh/m²]", ...raporDegerEkseni(oku), ...raporCubukEkseni(tepe) },
      series: [
        { name: "P50", type: "bar", barMaxWidth: 34, z: 1,
          itemStyle: { color: seriRengi(oku, "isinim") },
          data: bek.map((r) => r.p50) },
        { name: "P10–P90", type: "custom", z: 2,
          renderItem: (_params: unknown, api0: unknown) => {
            const api = api0 as {
              value: (i: number) => number;
              coord: (v: [number, number]) => [number, number];
              style: (o: object) => object };
            const xi = api.value(0), lo = api.value(1), hi = api.value(2), p50 = api.value(3);
            const araliklı = isFinite(lo) && isFinite(hi);
            if (!araliklı && !isFinite(p50)) return undefined as never;
            const [x, yLo] = api.coord([xi, araliklı ? lo : p50]);
            const yHi = api.coord([xi, araliklı ? hi : p50])[1];
            const w = 7;
            const cizgi = raporBiyik(oku);
            return { type: "group", children: [
              ...(araliklı ? [
                { type: "line", shape: { x1: x, y1: yLo, x2: x, y2: yHi }, style: cizgi },
                { type: "line", shape: { x1: x - w, y1: yLo, x2: x + w, y2: yLo }, style: cizgi },
                { type: "line", shape: { x1: x - w, y1: yHi, x2: x + w, y2: yHi }, style: cizgi },
              ] : []),
              // değer etiketi: bıyığın üst ucunun (yoksa çubuğun) 5 px üstünde, ortalı
              ...(isFinite(p50) ? [{ type: "text", silent: true, style: { text: `${Math.round(p50)}`, x, y: Math.min(yHi, api.coord([xi, p50])[1]) - 5,
                textAlign: "center", textVerticalAlign: "bottom", fill: etiketYazisi.color, font: `${etiketYazisi.fontSize}px ${etiketYazisi.fontFamily}` } }] : []),
            ] } as never;
          },
          data: bek.map((r, i) => [i, r.p10 ?? NaN, r.p90 ?? NaN, r.p50 ?? NaN]),
          tooltip: { show: false } },
      ],
    } as EChartsOption;
  }, [b, n]);  // v2.148

  if (!hazir) return aylikCerceve();   // 18.11 yükleme düzeltmesi: aynı <Sayfa> kökü, dört bölüm gerçek başlıklarıyla
  if (hazir && b === null && bHata) return (   /* G1-C: gerçek hata boş durum gibi gösterilmez */
    <Sayfa baslik="Aylık beklenti" alt="Uzun dönem iklim verisinden aylık üretim aralığı.">
      <Kart baslik="Aylık beklenti alınamadı">
        <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: 0 }} role="status">
          {bHata} Sayfayı yenileyin; sorun sürerse Hakkında sayfasındaki hizmet sağlığına bakın.
        </p>
      </Kart>
    </Sayfa>);
  if (birikiyor) return (
    <Sayfa baslik="Aylık beklenti" alt="Uzun dönem iklim verisinden aylık üretim aralığı.">
      <Kart baslik="Beklenti birikiyor">
        <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: 0 }}>
          İklim beklentisi henüz hesaplanmadı; her ayın 1'inde uzun dönem arşivden
          otomatik olarak hesaplanır. İlk hesaptan sonra bu sayfa dolar.
        </p>
      </Kart>
    </Sayfa>);
  if (!b) return aylikCerceve();   // erişilmez (birikiyor null'u karşılar); tip daraltma

  const buAy = yerelParca(new Date(), bellekten.santralTz(plantId)).m;   // T4.5-C (F-16): içinde bulunulan ay santralin diliminde; cihaz saat dilimi kartı değiştirmez
  const k = b.beklenti.find((r) => r.ay === buAy);
  const hesap = new Date(b.hesap_zamani).toLocaleDateString("tr-TR",
    { day: "numeric", month: "short", year: "numeric" });

  // v2.317 (K2a): pencere artık VERIDEN — /monthly donem+yil_sayisi döndürüyor
  // (kaynak iklim_yil: matrisle aynı satırlar, çip ile matris tutarlı). API eski
  // sürümse ya da hesap yoksa v2.314'ün nötr metnine düşülür — sayı uydurulmaz.
  return (
    <Sayfa baslik="Aylık beklenti"
      alt="Uzun dönem iklim verisinden aylık üretim aralığı; günlük tahminden bağımsızdır."
      sag={<span className="cip">
        {b.donem != null && b.yil_sayisi != null
          ? <Meta items={[`Kaynak: ${b.donem} arşivi`, `${sayiTr(b.yil_sayisi)} yıl`, `hesap ${hesap}`, tazeleniyor && "güncelleniyor", bD === "hata" && "güncellenemedi"]} />
          : <Meta items={["Kaynak: uzun dönem arşiv", `hesap ${hesap}`, tazeleniyor && "güncelleniyor", bD === "hata" && "güncellenemedi"]} />}</span>}>
      <div className="akis">
      <section className="bolum">
      <div className="ozet-bas">Bu ay ve yıl<span className="sag">iklim arşivinden beklenti</span></div>
      <div className="ızgara satir-3">
        <Kpi etiket={`${AYLAR[buAy - 1]} P10`}
             deger={k?.p10 !== null && k ? sayiTr(k.p10) : "—"}
             birim="kWh/m²" alt="kötümser (yılların %10'u bunun altında)" />
        <Kpi etiket={`${AYLAR[buAy - 1]} P50`}
             deger={k?.p50 !== null && k ? sayiTr(k.p50) : "—"}
             birim="kWh/m²" alt={`beklenen (medyan), ${k?.yil_sayisi ?? "—"} yıl`} />
        <Kpi etiket={`${AYLAR[buAy - 1]} P90`}
             deger={k?.p90 !== null && k ? sayiTr(k.p90) : "—"}
             birim="kWh/m²" alt="iyimser (yılların %10'u bunun üstünde)" />
      </div>
      {/* v2.278 (Tablo 3.1 satır 6): bankable yıllık beklenti — ücretsiz uydu türevli arşiv + fizik + belirsizlik bütçesi */}
      <Kart baslik="Yıllık üretim beklentisi — P50 / P90 ve belirsizlik kalemleri"
        sag={<span style={{ display: "flex", gap: 6, alignItems: "center" }}>
          {bk?.durum === "ok" && <span className="cip"><Meta items={[bk.donem, `${sayiTr(bk.yil_sayisi ?? 0)} yıl`]} /></span>}
          {!yaz && <span className="form-not rol-notu">{IZLEYICI_NOTU}</span>}
          <button className="dugme kucuk" onClick={bkYenile} disabled={!yaz} title={yaz ? undefined : IZLEYICI_IPUCU}>{bk?.durum === "ok" ? "Yenile" : "Hesapla"}</button>
        </span>}>
        {bk === undefined ? BANKABLE_ISK
         : !bk || bk.durum !== "ok" ? (
          <p className="soluk" style={{ margin: 0 }}>{bkMesaj ?? (bk?.not ?? "Henüz hesaplanmadı. 'Hesapla' uzun dönem ışınım arşivinden yıllık dağılımı üretir (ayda bir kendiliğinden yenilenir).")}</p>
        ) : (
          <>
            <div className="ızgara satir-4" style={{ marginBottom: 10 }}>
              <Kpi etiket="Yıllık beklenen (P50)" deger={sayiTr((bk.p50_kwh ?? 0) / 1000, 0)} birim="MWh" alt={`${sayiTr(bk.ozgul_verim_kwh_kwp ?? 0, 0)} kWh/kWp özgül verim`} />
              {/* YH-007 (27.12.2026): P90 kartları yıl yıl tablonun satırlarını okur — tek yıl = 1. yıl, N yıl ortalaması = «Ömür ortalaması» (bozunma dâhil) */}
              <Kpi etiket="Güvenli (P90), tek yıl" deger={mwhYaz(tekYil.p90)} birim="MWh" alt={`P99 ${mwhYaz(tekYil.p99)} MWh`} />
              {ortalama
                ? <Kpi etiket={`Güvenli (P90), ${sayiTr(ortalama.nYil)} yıl ortalaması`} bilgi={ORTALAMA_BILGI} deger={mwhYaz(ortalama.p90)} birim="MWh" alt={ortalamaAlt(ortalama, BICIM)} />
                : <KpiIskeleti alt={1} />}
              <Kpi etiket="Toplam belirsizlik" deger={yuzdeTr((bk.sigma_toplam ?? 0) * 100, 1)}
                   alt={bk.katki_pct
                     ? (bk.olcumle_kalibre ? "ölçümle kalibre; " : "") + "katkı: " + Object.entries(bk.katki_pct).sort((x, y) => y[1] - x[1]).slice(0, 3)   /* jsonb anahtar sırası korumaz — değere göre */.map(([k, v]) => `${({ yillar_arasi: "yıllar arası", kaynak: "kaynak", transpozisyon: "düzleme aktarma", model_zinciri: "model", olcum: "ölçüm", degradasyon: "bozunma", kullanilabilirlik: "kullanılabilirlik" } as Record<string, string>)[k] ?? k} ${yuzdeTr(v, 0)}`).join(", ")
                     : bk.bilesenler ? `yıllar arası ${yuzdeTr((bk.bilesenler.yillar_arasi ?? 0) * 100, 1)}, kaynak ${yuzdeTr((bk.bilesenler.kaynak ?? 0) * 100, 0)}, model ${yuzdeTr((bk.bilesenler.model_zinciri ?? bk.bilesenler.model ?? 0) * 100, 1)}` : ""} />
            </div>
            <div className="grafik-kaydir">
              <table className="veri sik dar">
                <thead><tr><th>Yıl</th>{(bk.yillar ?? []).map((y) => <th key={y.yil}>{y.yil}</th>)}</tr></thead>
                <tbody className="mono">
                  <tr><td>Üretim (MWh)</td>{(bk.yillar ?? []).map((y) => <td key={y.yil}>{sayiTr(y.kwh / 1000, 0)}</td>)}</tr>
                  <tr><td>Işınım (kWh/m²)</td>{(bk.yillar ?? []).map((y) => <td key={y.yil}>{sayiTr(y.ghi_kwh_m2, 0)}</td>)}</tr>
                </tbody>
              </table>
            </div>
            <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>
              {bk.mod}. Işınım P50 {sayiTr(bk.ghi?.p50_kwh_m2 ?? 0, 0)} kWh/m² (tek yıl P90 {sayiTr(bk.ghi?.p90_kwh_m2_1yil ?? 0, 0)}).
              {bk.tmy?.p90_yili ? ` P90 senaryo yılı: ${bk.tmy.p90_yili} (${sayiTr(bk.tmy.p90_yili_ghi ?? 0, 0)} kWh/m²); tipik meteorolojik yıl ${sayiTr(bk.tmy.tmy_ghi_kwh_m2 ?? 0, 0)} kWh/m².` : ""}
              {bk.monte_carlo ? ` Çarpımsal sınama (asimetri korunur): P90 ${sayiTr(bk.monte_carlo.p90_1yil / 1000, 0)} MWh, P99 ${sayiTr(bk.monte_carlo.p99_1yil / 1000, 0)} MWh — normal varsayımla ${Math.abs((bk.monte_carlo.p90_1yil - (bk.bir_yil?.p90 ?? 0)) / (bk.bir_yil?.p90 || 1) * 100) < 1 ? "uyumlu" : "farklı"}.` : ""}
              {gelir ? " " + gelirCumlesi(gelir, BICIM) : ""}
              {" "}{bk.not}
            </p>
            {bkMesaj && <p className="soluk t-ikincil" style={{ margin: "6px 0 0" }}>{bkMesaj}</p>}
          </>
        )}
      </Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Yıl yıl ve performans<span className="sag">P-değerleri ve EPI</span></div>
      {/* 04.11 v2.534 (P8b-1; IH-098/099): yıl yıl P-değerleri (bozunma dâhil, biçim etiketli) ve gerçekleşen kıyası — hava düzeltmesiz, etiketli */}
      <Kart baslik="Yıl yıl P-değerleri ve gerçekleşen" alt={PD_ALT}
        sag={pd?.durum === "ok" ? <span className="cip"><Meta items={[`yıl 1 = ${pd.ilk_yil ?? "—"} (${pd.ilk_yil_kaynak ?? "—"})`, `${sayiTr(pd.n_yil ?? 0)} yıl`, `bozunma ${yuzdeTr(pd.bozunma_yuzde_yil ?? 0, 2)}/yıl`]} /></span> : undefined}>
        {pd === undefined ? <TabloIskeleti sutunlar={PD_SUTUN} satir={10} /> : pd?.durum === "ok" && pd.satirlar ? (
          <>
            <div className="grafik-kaydir">
              <table className="veri">
                <thead><tr><th>Yıl</th><th>Takvim yılı</th><th>P50 (MWh)</th><th>P75 (MWh)</th><th>P90 (MWh)</th><th>P99 (MWh)</th><th>Gerçekleşen (MWh)</th><th>Gerçekleşen / P50</th><th>Konum</th>{pd.butce_kwh_yil ? <th>Bütçeye göre</th> : null}</tr></thead>
                <tbody>
                  {pd.satirlar.map((r) => { const k = (pd.kiyas ?? []).find((x) => x.yil === r.takvim_yili); const KON = { ustu: "P50 üstü", arasi: "P50–P90 arası", alti: "P90 altı" } as const;
                    return (<tr key={r.n}><td className="mono">{r.n}</td><td className="mono">{r.takvim_yili ?? "—"}</td><td className="mono">{sayiTr(r.p50 / 1000, 0)}</td><td className="mono">{sayiTr(r.p75 / 1000, 0)}</td><td className="mono">{sayiTr(r.p90 / 1000, 0)}</td><td className="mono">{sayiTr(r.p99 / 1000, 0)}</td>
                      <td className="mono">{k ? <>{sayiTr(k.gerceklesen_kwh / 1000, 0)}{k.durum === "cari_yil" ? <span className="soluk"> (yıl başından bugüne)</span> : k.durum === "kapsam_yetersiz" ? <span className="soluk"> (kapsam {yuzdeTr(k.kapsam_pct ?? 0, 0)})</span> : null}</> : "—"}</td>
                      <td className="mono">{k?.oran_p50 != null ? yuzdeTr(k.oran_p50 * 100, 1) : "—"}</td>
                      <td>{k?.konum ? <span className={`rozet rozet-kucuk ${k.konum === "alti" ? "rozet-uyari" : "rozet-ok"}`}>{KON[k.konum]}{k.durum === "cari_yil" ? " (ışınım payıyla)" : ""}</span> : k?.durum === "kapsam_yetersiz" ? <span className="soluk">kapsam yetersiz</span> : k?.durum === "cari_pay_yok" ? <span className="soluk">iklim payı yok</span> : "—"}</td>
                      {pd.butce_kwh_yil ? <td className="mono">{k?.butce_orani != null ? yuzdeTr(k.butce_orani * 100, 1) : "—"}</td> : null}</tr>);
                  })}
                  {pd.omur_ortalamasi && <tr><td colSpan={2}><b>Ömür ortalaması ({sayiTr(pd.omur_ortalamasi.n_yil)} yıl)</b></td><td className="mono">{sayiTr(pd.omur_ortalamasi.p50 / 1000, 0)}</td><td className="mono">{sayiTr(pd.omur_ortalamasi.p75 / 1000, 0)}</td><td className="mono">{sayiTr(pd.omur_ortalamasi.p90 / 1000, 0)}</td><td className="mono">{sayiTr(pd.omur_ortalamasi.p99 / 1000, 0)}</td><td colSpan={pd.butce_kwh_yil ? 4 : 3} className="soluk">yıllar arası oynaklık √N ile küçülür</td></tr>}
                  {pd.omur_toplami && <tr><td colSpan={2}><b>Ömür toplamı ({sayiTr(pd.omur_toplami.n_yil)} yıl)</b></td><td className="mono">{sayiTr(pd.omur_toplami.p50 / 1000, 0)}</td><td className="mono">{sayiTr(pd.omur_toplami.p75 / 1000, 0)}</td><td className="mono">{sayiTr(pd.omur_toplami.p90 / 1000, 0)}</td><td className="mono">{sayiTr(pd.omur_toplami.p99 / 1000, 0)}</td><td colSpan={pd.butce_kwh_yil ? 4 : 3} className="soluk">biçim: ömür toplamı (yıl n ile karıştırılmasın)</td></tr>}
                </tbody>
              </table>
            </div>
            <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>
              Bozunma: {pd.bozunma_kaynak}. Belirsizlik tek yıl {yuzdeTr((pd.sigma_1yil ?? 0) * 100, 1)}, ömür ortalaması {yuzdeTr((pd.sigma_nyil ?? 0) * 100, 1)}.
              {pd.butce_kwh_yil ? ` Bütçe: ${sayiTr(pd.butce_kwh_yil / 1000, 0)} MWh/yıl (Santral ayarları).` : " Yıllık bütçe girilmedi (Santral ayarları); bütçe sütunu için finansal modeldeki değeri girin."}{" "}{pd.not}
            </p>
          </>
        ) : (
          <p className="soluk" style={{ margin: 0 }}>{pd?.not ?? "P-değeri serisi şu anda alınamadı."}</p>
        )}
      </Kart>
      {/* v2.542 (P8b-2, IH-083/099/104): ölçülen havayla beklenen üretim ve EPI — üç referans (tahmin / ölçülen hava / P50) tek tabloda; ışınım endeksi yalnız yatay sensörde */}
      <Kart baslik="Beklenen üretim (ölçülen hava) ve EPI" alt={PF_ALT}
        sag={pf?.durum === "ok" && pf.toplam ? <span className="cip"><Meta items={[`${sayiTr(pf.toplam.ay_ok)} / ${sayiTr(pf.toplam.ay)} ay`, pf.toplam.epi != null ? `EPI ${yuzdeTr(pf.toplam.epi * 100, 1)}` : "EPI —", pf.referans ? `referans PR ${yuzdeTr(pf.referans.deger * 100, 1)} (${pf.referans.kaynak === "tasarim" ? "tasarım" : "ölçüm"})` : ""]} /></span> : null}>
        {pf === undefined ? <TabloIskeleti sutunlar={PF_SUTUN} satir={12} /> : pf?.durum === "ok" && pf.aylar ? (
          <>
            <div className="grafik-kaydir">
              <table className="veri">
                <thead><tr><th>Ay</th><th>Gerçekleşen (MWh)</th><th>Beklenen, ölçülen hava (MWh)</th><th>EPI</th><th>EPI, kırpma ve kısıntı dışı</th><th>Tahminle beklenen (MWh)</th><th>P50 (MWh)</th>
                  {pf.isinim?.durum === "ok" && <><th>Işınım endeksi</th><th>P50, hava düzeltmeli (MWh)</th></>}<th>Işınım ölçüm kapsamı</th></tr></thead>
                <tbody>
                  {pf.aylar.map((a) => (<tr key={a.ay}>
                    <td className="mono">{a.ay}</td>
                    <td className="mono">{sayiTr(a.uretim_kwh / 1000, 1)}</td>
                    <td className="mono">{a.beklenen_kwh != null ? sayiTr(a.beklenen_kwh / 1000, 1) : <span className="soluk">— ışınım ölçümü yetersiz</span>}</td>
                    <td>{a.epi != null ? <span className={`rozet rozet-kucuk ${a.epi >= 0.95 ? "rozet-ok" : a.epi < 0.85 ? "rozet-uyari" : "rozet-notr"}`}>{yuzdeTr(a.epi * 100, 1)}</span> : "—"}</td>
                    <td className="mono">{a.epi_temiz != null ? yuzdeTr(a.epi_temiz * 100, 1) : "—"}{a.kirpma_saat || a.kisinti_saat ? <span className="soluk"> ({sayiTr(a.kirpma_saat)} kırpma, {sayiTr(a.kisinti_saat)} kısıntı saati)</span> : null}</td>
                    <td className="mono">{a.tahmin_kwh != null ? sayiTr(a.tahmin_kwh / 1000, 1) : "—"}</td>
                    <td className="mono">{a.p50_kwh != null ? sayiTr(a.p50_kwh / 1000, 1) : "—"}</td>
                    {pf.isinim?.durum === "ok" && <><td className="mono">{a.isinim_endeksi != null ? sayiTr(a.isinim_endeksi, 2) : "—"}</td><td className="mono">{a.p50_hava_duzeltmeli_kwh != null ? sayiTr(a.p50_hava_duzeltmeli_kwh / 1000, 1) : "—"}</td></>}
                    <td className="mono">{yuzdeTr(a.poa_kapsam * 100, 0)}</td>
                  </tr>))}
                </tbody>
              </table>
            </div>
            <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>
              Referans PR: {pf.referans?.etiket}. Hücre sıcaklığı: {pf.sicaklik?.etiket}.{pf.ac_sinir_kw ? ` Beklenen üretim ${sayiTr(pf.ac_sinir_kw / 1000, 2)} MW ${pf.ac_sinir_kaynak ?? "EAK"} ile üstten kesildi.` : ""}{" "}
              Işınım sensörü: {pf.sensorler.etiket}. {pf.isinim?.not} {pf.not}
            </p>
          </>
        ) : (
          <p className="soluk" style={{ margin: 0 }}>{pf?.durum === "poa_yok" ? `Hiçbir ayda düzlem-içi ışınım ölçümü gündüz saatlerinin %95'ine ulaşmadı; beklenen üretim yazılmadı. ${pf.not}` : pf?.not ?? "Beklenen üretim şu anda alınamadı."}</p>
        )}
      </Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">İklim arşivi<span className="sag">aylık ışınım, yıl × ay tablosu</span></div>
      <Kart baslik="Aylık yatay ışınım (GHI) — uzun dönem P50 ve P10–P90 aralığı">
        <EChart option={option} height={320}
          ariaLabel="12 ay için uzun dönem GHI serpilisi, P10-P90 bandı ve P50 çizgisi" />
        <p className="t-ikincil" style={{ color: "var(--soluk)", margin: "12px 0 0" }}>
          <b style={{ color: "var(--ikincil)" }}>Ne gösterir:</b>{" "}
          mavi sütun arşivin beklenen (P50) ışınımı, çentikli çizgi
          P10–P90 aralığıdır; yılların %80'i bu aralıkta kalır.{" "}
          <b style={{ color: "var(--ikincil)" }}>Neye bakmalı:</b> bu bir günlük
          tahmin değildir; "bu ay normalde ne getirir" sorusunun cevabıdır.
          Aralık genişse o ay iklim olarak oynaktır; plana pay bırakın.
        </p>
      </Kart>
      <Kart baslik="Yıl × ay ışınım tablosu (GHI)"
        sag={<span className="cip"><Meta items={["kWh/m²", "renk: değer ölçeği"]} /></span>}>
        <div style={{ overflowX: "auto" }}>
          <table className="t-kod" style={{ borderCollapse: "collapse", width: "100%", fontFamily: "var(--font)" }}>{/* 16.11 tek aile: yoğun veri tablosu gövde ailesinde (tabular body düzeyinde) */}
            <thead>
              <tr>
                <th style={{ textAlign: "left", padding: "4px 6px",
                             color: "var(--soluk)", fontWeight: 500 }}></th>
                {AYLAR.map((a) => (
                  <th key={a} style={{ padding: "4px 2px", color: "var(--soluk)",
                                       fontWeight: 500 }}>{a}</th>))}
                <th style={{ padding: "4px 6px", color: "var(--soluk)",
                             fontWeight: 600 }}>Yıl</th>
              </tr>
            </thead>
            <tbody>
              {matris.satirlar.map((r) => (
                <tr key={r.ad}>
                  <td style={{ padding: "2.5px 6px", color: "var(--soluk)" }}>{r.ad}</td>
                  {r.aylar.map((v, i) => (
                    <td key={i} style={{ padding: "2.5px 2px", textAlign: "center",
                      border: "1px solid var(--kart)",
                      color: v === null ? "var(--pi-metin)"
                        : tonMetni((v - matris.lo) / (matris.hi - matris.lo)),
                      background: v === null ? "transparent"
                        : solargisTon((v - matris.lo) / (matris.hi - matris.lo)) }}>
                      {v === null ? <span style={{ color: "var(--soluk)" }}>–</span>
                        : Math.round(v)}
                    </td>))}
                  <td style={{ padding: "2.5px 6px", textAlign: "right", fontWeight: 600,
                    border: "1px solid var(--kart)",
                    color: r.yil === null ? "var(--pi-metin)"
                      : tonMetni((r.yil - matris.yilLo) /
                          Math.max(1, matris.yilHi - matris.yilLo)),
                    background: r.yil === null ? "transparent"
                      : solargisTon((r.yil - matris.yilLo) /
                          Math.max(1, matris.yilHi - matris.yilLo)) }}>
                    {r.yil === null ? <span style={{ color: "var(--soluk)" }}>–</span>
                      : sayiTr(Math.round(r.yil))}
                  </td>
                </tr>))}
              <tr style={{ borderTop: "2px solid var(--marka)" }}>
                <td style={{ padding: "3px 6px", color: "var(--metin)",
                             fontWeight: 600 }}>Ort.</td>
                {matris.ort.map((v, i) => (
                  <td key={i} style={{ padding: "3px 2px", textAlign: "center",
                    fontWeight: 600, border: "1px solid var(--kart)",
                    color: v === null ? "var(--pi-metin)"
                      : tonMetni((v - matris.lo) / (matris.hi - matris.lo)),
                    background: v === null ? "transparent"
                      : solargisTon((v - matris.lo) / (matris.hi - matris.lo)) }}>
                    {v === null ? "–" : Math.round(v)}
                  </td>))}
                <td style={{ padding: "3px 6px", textAlign: "right", fontWeight: 600,
                  border: "1px solid var(--kart)",
                  color: matris.ortYil === null ? "var(--pi-metin)"
                    : tonMetni((matris.ortYil - matris.yilLo) /
                        Math.max(1, matris.yilHi - matris.yilLo)),
                  background: matris.ortYil === null ? "transparent"
                    : solargisTon((matris.ortYil - matris.yilLo) /
                        Math.max(1, matris.yilHi - matris.yilLo)) }}>
                  {matris.ortYil === null ? "–" : sayiTr(Math.round(matris.ortYil))}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="t-ikincil" style={{ color: "var(--soluk)", margin: "12px 0 0" }}>
          <b style={{ color: "var(--ikincil)" }}>Ne gösterir:</b> her hücre bir
          yılın o aydaki yatay ışınım toplamıdır (kWh/m²); sıcak tonlar yüksek ışınımı
          gösterir, ölçek tüm tabloda ortaktır.{" "}
          <b style={{ color: "var(--ikincil)" }}>Neye bakmalı:</b> bir sütundaki
          renk oynaklığı, o ayın yıldan yıla ne kadar değiştiğini gösterir. Yıl
          sütunu tam yılların toplamı, Ort. satırı uzun dönem ortalamasıdır.
        </p>
      </Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Gerçekleşen<span className="sag">ölçümden, ay ay</span></div>
      {o === undefined && <Kart baslik="Gerçekleşen üretim — son 12 ay"><GrafikIskeleti yukseklik={220} /></Kart>}
      {o && o.aylik.length > 0 && (
        <Kart baslik={`Gerçekleşen üretim — son 12 ay (${olcumAdi(o.saglik.olcum_kaynagi)})`}>   {/* YH-003: serinin adı fiilî kaynaktan; «SCADA» yalnız kaynak SCADA iken */}
          {/* v2.316: iç boşluk ayı artık API'den null-mwh satırı olarak gelir (eksen
              atlamaz, çubuk çizilmez) — v2.314'ün "verisi olan" başlığı geri döndü. */}
          {/* v2.311: kapsamPct GEÇİLMİYORDU — Cubuklar'daki `!kapsamPct` kısa devresi
              her ayı "tam" sayıyor, yarım ay (canlıda 10 günlük Ağustos) tam aylarla
              aynı solid çubukla çiziliyor ve "en düşük ay" seçilebiliyordu. Aynı veri
              Santralim'de dürüst çiziliyor (Santralim.tsx:594) — iki sayfa artık aynı
              dili konuşuyor: eksik kapsam kesikli/soluk, tooltip kapsamı söylüyor. */}
          <Cubuklar etiketler={o.aylik.map((a) => a.ay)}
                    degerler={o.aylik.map((a) => a.mwh)}
                    kapsamPct={o.aylik.map((a) => a.kapsam_pct)}
                    birim="MWh" vurguIdx={o.aylik.length - 1} yukseklik={220} />
        </Kart>
      )}
      {o === null && <p className="soluk" style={{ margin: 0 }}>Gerçekleşen üretim alınamadı.</p>}   {/* son kontrol: özet alınamazsa eyebrow altı boş kalmasın */}
      {o && o.aylik.length === 0 && <p className="soluk" style={{ margin: 0 }}>Son 12 ay için ölçüm yok.</p>}
      </section>
      </div>
    </Sayfa>
  );
}

/** 18.11 (Grup 1) → 18.11 yükleme düzeltmesi — yükleme çerçevesi: sayfanın dört bölümü gerçek başlık ve kart adlarıyla anında; gövdeler gerçek
 *  kalıbın iskeleti (ÖLÇÜLDÜ 1440: KPI 128/143, yıllık kart 451, P-değerleri 771, EPI 962, GHI 494, yıl × ay 737, gerçekleşen 369 px). Önceden
 *  yalnız ilk bölüm (3 gri kutu + 1 gri kart, 773 px) ve ayrı bileşen kökü vardı: veri gelince sayfa 4.401 px'e büyüyordu. Düz işlev: içerikle
 *  aynı <Sayfa> kökü ve aynı bölüm/kart konumları. Kart içi yer tutucular (yıllık, P-değerleri, EPI, gerçekleşen) sayfa ile aynı iskeleti kullanır. */
/** YH-007: kart ve gelir cümlesi biçimleri (sayı Türkçe; MWh tam sayı, milyon TL iki ondalık). */
const BICIM = { mwh: (kwh: number) => sayiTr(kwh / 1000, 0), yuzde: (v: number) => yuzdeTr(v, 2), tl: (v: number) => sayiTr(v, 0), milyonTl: (v: number) => sayiTr(v / 1e6, 2) };
const mwhYaz = (kwh: number | null) => (kwh == null ? "—" : BICIM.mwh(kwh));
const PD_ALT = "n. yıl P50 / P75 / P90 / P99 (bozunma dâhil); tamamlanmış yıllar ve cari yıl gerçekleşenle kıyas, hava düzeltmesiz";
const PF_ALT = "Ay ay gerçekleşen; ölçülen düzlem-içi ışınım ve hücre sıcaklığıyla beklenen; tahminle beklenen; P50. EPI = gerçekleşen / beklenen.";
const PD_SUTUN: readonly IskeletSutun[] = [{ ad: "Yıl", tur: "metin" }, { ad: "Takvim yılı" }, { ad: "P50 (MWh)" }, { ad: "P75 (MWh)" }, { ad: "P90 (MWh)" }, { ad: "P99 (MWh)" }, { ad: "Gerçekleşen (MWh)" }, { ad: "Gerçekleşen / P50" }, { ad: "Konum", tur: "rozet" }];
const PF_SUTUN: readonly IskeletSutun[] = [{ ad: "Ay", tur: "metin" }, { ad: "Gerçekleşen (MWh)" }, { ad: "Beklenen, ölçülen hava (MWh)" }, { ad: "EPI" }, { ad: "EPI, kırpma ve kısıntı dışı" }, { ad: "Tahminle beklenen (MWh)" }, { ad: "P50 (MWh)" }, { ad: "Işınım ölçüm kapsamı" }];
const BANKABLE_ISK = (
  <>
    <div className="ızgara satir-4" style={{ marginBottom: 10 }}>
      <KpiIskeleti etiket="Yıllık beklenen (P50)" alt={1} />
      <KpiIskeleti etiket="Güvenli (P90), tek yıl" alt={1} />
      <KpiIskeleti alt={1} />
      <KpiIskeleti etiket="Toplam belirsizlik" alt={1} />
    </div>
    <SatirlarIskeleti satir={3} />
    <div style={{ marginTop: 10 }}><MetinIskeleti satir={2} /></div>
  </>);
function aylikCerceve() {
  const ay = AYLAR[yerelParca(new Date(), PIYASA_TZ).m - 1];
  return (
    <Sayfa baslik="Aylık beklenti" alt="Uzun dönem iklim verisinden aylık üretim aralığı; günlük tahminden bağımsızdır.">
      <div className="akis">
        <section className="bolum">
          <div className="ozet-bas">Bu ay ve yıl<span className="sag">iklim arşivinden beklenti</span></div>
          <div className="ızgara satir-3">
            <KpiIskeleti etiket={`${ay} P10`} alt={1} />
            <KpiIskeleti etiket={`${ay} P50`} alt={1} />
            <KpiIskeleti etiket={`${ay} P90`} alt={1} />
          </div>
          <Kart baslik="Yıllık üretim beklentisi — P50 / P90 ve belirsizlik kalemleri">{BANKABLE_ISK}</Kart>
        </section>
        <section className="bolum">
          <div className="ozet-bas">Yıl yıl ve performans<span className="sag">P-değerleri ve EPI</span></div>
          <Kart baslik="Yıl yıl P-değerleri ve gerçekleşen" alt={PD_ALT}><TabloIskeleti sutunlar={PD_SUTUN} satir={10} /></Kart>
          <Kart baslik="Beklenen üretim (ölçülen hava) ve EPI" alt={PF_ALT}><TabloIskeleti sutunlar={PF_SUTUN} satir={12} /></Kart>
        </section>
        <section className="bolum">
          <div className="ozet-bas">İklim arşivi<span className="sag">aylık ışınım, yıl × ay tablosu</span></div>
          <Kart baslik="Aylık yatay ışınım (GHI) — uzun dönem P50 ve P10–P90 aralığı"><GrafikIskeleti yukseklik={320} /><div style={{ marginTop: 12 }}><MetinIskeleti satir={3} /></div></Kart>
          <Kart baslik="Yıl × ay ışınım tablosu (GHI)"><SatirlarIskeleti satir={12} /></Kart>
        </section>
        <section className="bolum">
          <div className="ozet-bas">Gerçekleşen<span className="sag">ölçümden, ay ay</span></div>
          <Kart baslik="Gerçekleşen üretim — son 12 ay"><GrafikIskeleti yukseklik={220} /></Kart>
        </section>
        <span className="gorsel-gizli" role="status" aria-live="polite">Aylık beklenti yükleniyor…</span>
      </div>
    </Sayfa>
  );
}
