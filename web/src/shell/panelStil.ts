/* Faz 2 (25.12.2026) — müşteri panelinin stil katmanı. Şimdilik yalnız yazı tipi: IBM Plex Sans 400/500/600/700 (SIL OFL-1.1, @fontsource; kendi sunucumuzdan).
   Bu modül YALNIZ panel kabuğuyla birlikte, kendi tembel parçasında iner (App.tsx panelYazilari). Kabuk.tsx giriş demetinde olduğu için
   (SAYFALAR ve logo oradan sabit içe aktarılır) içe aktarım oraya KONMAZ: vitrin, giriş ekranı, platform ve index.html bu kuralları yüklemez.
   Toplu ağırlık dosyaları unicode-range taşır: yalnız sayfadaki harflerin alt kümesi iner. Bekçi: test/panel/faz2-tasarim-sistemi.test.ts */
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-sans/700.css";
