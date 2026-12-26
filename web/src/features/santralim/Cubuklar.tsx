/** Deger etiketli cubuk grafik — 7 gunluk gorunum ve aylik uretim icin.
 *  v2.196 (D karari): en dusuk donem NOTR koyulasir — amber artik yalniz
 *  "gerceklesen" grafik murekkebi (anayasa); eski K7 amber'i kaldirildi. */
import { useMemo } from "react";
import type { EChartsOption } from "echarts";
import { EChart } from "../../lib/EChart";
import { useTema } from "../../lib/useTema";
import { Lejant, sayiTr } from "../sayfalar/parcalar";
import { raporCubukEkseni, raporDegerEkseni, raporDegerEtiketi, raporEksenYazisi, raporIpucu, raporTabanEkseni, seriRengi } from "../../grafik/rapor";
import { yuzdeTr } from "../../lib/bicim";   // 16.11: yüzde işaret sırası tek kural (−%8,4)

export function Cubuklar({ etiketler, degerler, birim, vurguIdx, yukseklik = 260, ondalik = 1, kapsamPct, beklenti }:
  { etiketler: string[];
    /** v2.316 — null: takvimde var ama verisi yok; çubuk çizilmez, sıfır uydurulmaz. */
    degerler: (number | null)[]; birim: string;
    vurguIdx?: number; yukseklik?: number; ondalik?: number;
    kapsamPct?: number[];
    /** v2.203 (D bullet imleci): donem basina beklenti-P50; null = imlec yok */
    beklenti?: (number | null)[] }) {
  const { n, oku } = useTema();
  const option = useMemo<EChartsOption>(() => {
    // v2.148: mr/ar/grad kalıntısı söküldü — üretim derlemesi (tsc -b)
    // ilk kez koşunca döküldü; dev-Vite tip denetimi yapmıyordu. nr kullanımda.
    // Solargis PDF standardı (26.12.2026): eksen, ızgara, ipucu ve seri renkleri ortak rapor kurucusundan (grafik/rapor.ts).
    // Çubuklar ÖLÇÜLEN üretimdir → amber (sözleşme: amber = yalnız gerçekleşen); son ay arduvaz, en düşük ay nötr gri, eksik ay soluk + kesikli çerçeve.
    const nr = oku("--notr-r");
    // v2.118: kapsam <%50 aylar "eksik veri" sayilir — en-dusuk aramasina
    // girmez (Solargis: olculmemis donem, kotu donemle karistirilmaz)
    const tam = (i: number) => !kapsamPct || (kapsamPct[i] ?? 100) >= 50;
    const adaylar = degerler.map((v, i) => (tam(i) && v != null ? v : Infinity));
    const enDusuk = adaylar.indexOf(Math.min(...adaylar));
    // 26.12.2026: değer ekseni HER ZAMAN 0'dan başlar (çubuk boyu değerle orantılı okunur) ve tavan veriden hesaplanır: en yüksek çubuk ya da beklenti
    // iminin üstünde değer etiketi için pay kalır. Dar ekranda birbirine binen değer etiketleri gizlenir (ipucunda değer yine okunur).
    const tepe = Math.max(0, ...degerler.map((v) => v ?? 0), ...(beklenti ?? []).map((v) => v ?? 0));
    return {
      grid: { left: 46, right: 10, top: 26, bottom: 26 }, animation: false,
      tooltip: { trigger: "axis", ...raporIpucu(oku),
        formatter: (ps: unknown) => {
          const a = ps as { dataIndex: number; value: number }[];
          const i = a[0]?.dataIndex ?? 0;
          if (degerler[i] == null) return `${etiketler[i]}: veri yok`;
          let satir = `${etiketler[i]}: ${sayiTr(Number(a[0]?.value), ondalik)} ${birim}`;
          const b = beklenti?.[i];
          if (b !== null && b !== undefined)
            satir += `<br/>beklenti (P50): ${sayiTr(b, ondalik)} ${birim}`;
          return tam(i) ? satir
            : `${satir}<br/><span style="opacity:.75">kapsam ${yuzdeTr(kapsamPct![i], 1)} (eksik veri)</span>`;
        } },
      xAxis: { type: "category", data: etiketler, ...raporTabanEkseni(oku) },
      yAxis: { type: "value", ...raporDegerEkseni(oku), ...raporCubukEkseni(tepe),
        axisLabel: { ...raporEksenYazisi(oku), formatter: (v: number) => sayiTr(v) } },
      series: [{
        type: "bar", barMaxWidth: 34, labelLayout: { hideOverlap: true },
        data: degerler.map((v, i) => ({ value: v, itemStyle: {
          color: !tam(i) ? seriRengi(oku, "eksik")
               : i === enDusuk ? seriRengi(oku, "enDusuk")
               : i === vurguIdx ? seriRengi(oku, "vurgu")
               : seriRengi(oku, "gerceklesen"),
          borderType: !tam(i) ? "dashed" as const : "solid" as const,
          borderColor: !tam(i) ? `rgba(${nr},.5)` : "transparent",
          borderWidth: !tam(i) ? 1 : 0 },
          // v2.311: eksik-veri cubugunun degeri tam agirlikta basiliyordu —
          // hayalet cubugun rakami kendinden emin okunuyordu.
          label: tam(i) ? undefined : { color: oku("--soluk") } })),
        label: { show: true, position: "top", ...raporDegerEtiketi(oku),
                 formatter: (p: unknown) =>
                   sayiTr(Number((p as { value: number }).value), ondalik) },
      },
      // v2.203: beklenti-P50 imleci — cubugun ustune binen yatay cizgi
      // (D bullet dili); yalniz degeri olan donemlerde cizilir, uydurma yok.
      ...(beklenti && beklenti.some((b) => b !== null) ? [{
        type: "scatter" as const, silent: true, z: 5,
        symbol: "rect", symbolSize: [40, 2.4],
        itemStyle: { color: seriRengi(oku, "ortalama") },
        tooltip: { show: false },
        data: beklenti.map((b, i) => (b === null ? null : [i, b])),
      }] : []),
      ],
    } as EChartsOption;
  // eslint-disable-next-line react-hooks/exhaustive-deps
  // v2.311: kapsamPct/beklenti deps'te yoktu; Aylik ilk kez kapsamPct gecirmeye
  // basladigi icin veri tazelendiginde bayat option riski dogardi.
  }, [etiketler, degerler, kapsamPct, beklenti, vurguIdx, n]);

  // v2.315 (K4): grafikte dört ISTISNAI kodlama var ama bugüne dek yalnız tooltip
  // söylüyordu — fare kullanmayan icin bilgi yoktu. Lejant KOŞULLU: yalnız o örnekte
  // gerçekten görünen kodlamalar listelenir; olağan (amber, ölçülen) çubuk varsayılan olduğu
  // için ayrıca yazılmaz. Öncelik zinciri (eksik > en düşük > vurgu) korunur —
  // vurgu ayı aynı zamanda en düşükse "son ay" öğesi de basılmaz (renk görünmüyor).
  const tamMi = (i: number) => !kapsamPct || (kapsamPct[i] ?? 100) >= 50;
  const tamSayisi = degerler.filter((v, i) => v != null && tamMi(i)).length;
  const adaylar2 = degerler.map((v, i) => (tamMi(i) && v != null ? v : Infinity));
  const enDusukIdx = adaylar2.indexOf(Math.min(...adaylar2));
  const ogeler = [
    ...(vurguIdx != null && vurguIdx >= 0 && tamMi(vurguIdx) && vurguIdx !== enDusukIdx
      ? [{ renk: "var(--cubuk-vurgu)", ad: "son ay" }] : []),
    ...(tamSayisi >= 2 ? [{ renk: "var(--ch-dusuk)", ad: "en düşük ay" }] : []),
    ...(kapsamPct && degerler.some((v, i) => v != null && !tamMi(i))
      ? [{ renk: "var(--notr)", ad: "eksik veri (kapsam <%50)", kesik: true }] : []),
    ...(beklenti && beklenti.some((b) => b != null)
      ? [{ renk: "var(--seri-ref)", ad: "beklenti (P50)", cizgi: true }] : []),
  ];
  return (
    <>
      <EChart option={option} height={yukseklik}
        ariaLabel={`${etiketler.length} sütunlu üretim grafiği, ${birim}`} />
      {ogeler.length > 0 && <div style={{ marginTop: 8 }}><Lejant ogeler={ogeler} /></div>}
    </>
  );
}
