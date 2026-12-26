# Grafik tema sözleşmesi (ECharts birincil + uPlot uzman)

Karar (05.10.2026 araştırması): **ECharts 6 korunur ve ustalaşılır**; yalnız 10⁵+ noktalı
ham veri gezgini ekranları için **uPlot** (lazy-load). visx/D3 yeniden yazımı, Recharts,
Plotly, AG Charts, Vega-Lite, Lightweight Charts REDDEDİLDİ (gerekçeler:
`~/Desktop/ges-tasarim-zekasi/03-grafik-kutuphaneleri.md`).

## Sözleşme (30.11.2026'dan beri `web/src/grafik/tema.ts` — pilot grafik-p0-tahmin; Mühür B'nin `lib/grafikTema.ts` adı tarihsel)

1. **Tek kayıtlı tema:** koyu + açık iki tema `registerTheme` ile, değerler CSS
   `--chart-*` jetonlarından okunarak üretilir; geçiş dispose'suz `setTheme`.
2. **Option fabrikaları:** `eksenX()/eksenY()/izgara()/tooltipSablonu()/disLegend()` —
   her grafik option'ı BUNLARDAN kurulur. Grafik kodunda elle `axisLabel`, `splitLine`,
   `tooltip.backgroundColor`, seri rengi yazmak YASAK (bekçi: grep testi, Mühür B).
3. **Kapatılan varsayılanlar:** `toolbox` tamamen; varsayılan `color` paleti (bizim
   mavi/amber dilimiz); `animation` kapalı ya da ilk çizim ≤200 ms; varsayılan beyaz
   tooltip yerine tek şablon (gövde ailesi Inter + tabular — 16.11 tek aile; eksen/etiket `oku("--font")`, Plex yok; künye düzeni, boş «—»); legend grafiğin
   DIŞINDA React bileşeni (`legend.show:false` + `dispatchAction` vurgusu).
4. **İmza custom series:** anomali imi, bant kenar çizgisi, gece/gün-doğumu şeridi — bir
   kez yazılır, her grafikte aynı dil (v6 yeniden kullanılabilir custom series).
5. **Boyut:** `echarts/core` + yalnız kullanılan chart/bileşen importu; tam paket yüklenmez.
6. **Sarmalayıcı sözleşmesi** (`web/src/lib/EChart.tsx`): init bir kez (dpr≥2);
   güncelleme `setOption(option, {notMerge:false, lazyUpdate:true})`; resize
   ResizeObserver (border-box ölçer!); unmount dispose; senkron için `group` prop +
   `echarts.connect(group)`; tema adı context'ten.

## uPlot kuralları

Yalnız ham yüksek-frekans gezgini: `new uPlot` mount'ta, veri `u.setData` (re-init yok),
`uPlot.sync('ges')` paylaşımlı imleç, `bands` ile P10–P90, `hooks.draw` ile gece şeridi
ve anomali bantları; eksen/grid/stroke aynı jeton setinden; SSR yok → lazy import.

## Bant tekniği (ECharts)

P10–P90: stack hilesi (görünmez taban + dolgu) ya da custom series; dış bant soluk
(`--chart-band-*`), iç P25–P75 koyu (`--chart-band2-*`), P50 çizgisi ayrı; geçmiş/gelecek
ton ayrımı future/past jetonlarıyla; «şimdi» çizgisi `--chart-now`.

## Solargis grafik dili (26.12.2026, ürün sahibi kararı — müşteri paneli)

Kaynak ölçüm: [solargis-pdf.md](solargis-pdf.md) «4. Geometri». Değerler `index.css` `--chart-*`, `--ch-*`, `--seri-*` jetonlarında. Sayfa grafikleri (ECharts) eksen,
ızgara, ipucu, lejant ve seri rolünü `web/src/grafik/rapor.ts` kurucularından alır (`raporTabanEkseni`, `raporDegerEkseni`, `raporIpucu`, `raporLejant`,
`seriRengi`); tahmin grafiği (K2 / K2S, SVG) rollerini `grafik/k2/k2.css` içinde aynı jetonlara bağlar. Elle `axisLabel`, `splitLine`, ipucu rengi ya da seri rengi yazılmaz.

1. **Izgara:** yalnız yatay, 1 px kıl çizgi (`--chart-grid`; PDF #E6E6E6). Dikey ızgara, eksen çizgisi ve çentik yok.
2. **Taban:** y = 0 çizgisi koyu ve keskin (`--chart-baseline`; PDF #333333, 1 px).
3. **Yazı:** eksen, etiket, lejant ve ipucu IBM Plex Sans; eksen 12–13 px (PDF 6 pt'nin okunur eşi), birim y ekseninde köşeli ayraçla.
4. **Seri paleti:** tahmin = GHI mavisi `--chart-p50-future`; gerçekleşen = amber `--chart-actual`; uzun dönem beklenen üretim = PVOUT mercanı `--ch-cubuk` /
   `--seri-pvout`; belirsizlik = soğuk gri bantlar (dış açık, iç koyu); ortalama ve min/maks bıyığı arduvaz `--seri-ref`; en uygun / GTI = yeşil.
5. **Çubuk:** düz dolgu, köşesiz (`borderRadius` yazılmaz); yığında dilimler arası 1 px yüzey rengi ayraç.
6. **Çizgi:** seri 2 px, ikincil 1 px; veri imi 4 px daire; gölge ve ışıma yok.
7. **Lejant:** grafiğin ALTINDA, ortalı, yatay; örnek 8 px kare (çubuk), kısa çizgi (çizgi) ya da daire.
8. **İpucu kutusu:** yüzey jetonu, 1 px güçlü çerçeve, köşesiz, gölgesiz (`tooltipKutusu`).
9. **Çubuk ekseni (26.12.2026 görsel inceleme):** değer ekseni HER ZAMAN 0'dan başlar; tavan veriden hesaplanır ve en yüksek çubuğun, bıyık ucunun ve değer
   etiketinin üstünde pay bırakır (`raporCubukEkseni(tepe)`: 4–7 tam aralık, sabit sınır yok). Bıyıklı çubukta değer etiketi bıyığın ÜSTÜNDE çizilir; dar
   ekranda binen etiketler gizlenir (`labelLayout.hideOverlap`).
10. **AC sınırı ve eksen (tahmin grafiği):** sınır, seri tepesi ona yaklaştığında (≥ %50) eksene alınır (`saf/olcek.ts` `eksenTepesi`). Düşük üretimli günde
    eksen seriye göre ölçeklenir; sınır çizgisi çizilmez, değeri grafiğin ALTINDA not olarak yazılır. Seri tepesi (`seriTepesiKw`) AC sınırını içermez.
11. **Koyu zeminde nötr çubuk:** mürekkep beyazı (`--metin`) dolgu olarak kullanılmaz; nötr ve vurgu çubukları `--cubuk-notr` / `--cubuk-vurgu` / `--ch-dusuk`.
