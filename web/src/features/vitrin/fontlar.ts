/* 29.12.2026 Solargis katmanı — vitrin ve /yontem yazısı IBM Plex Sans 400/500/600/700 (SIL OFL-1.1, kendi sunucumuzdan):
   font/plex-sans.css — ağırlık başına latin dosyası + ~4 KB Türkçe alt küme; latin-ext vitrine girmez.
   Inter Tight içe aktarmaları YERİNDE kalır: dosyalarını bu modül yükler, panel aynı yüzleri kullanır (src/fontlar.ts notu,
   test/fontlar.test.ts); vitrin yüzeyi Inter Tight ile dizilmez ve ön yüklemez (vite.config KRITIK_FONT).
   ş/ğ/İ latin alt kümesinde yok: Inter Tight'ta 400/500/600 küçük Türkçe alt kümeden gelir
   (font/inter-tight-tr.css — SIRA ŞART, Fontsource'tan sonra); latin-ext yalnız başka bir harf gerekirse iner. */
import "@fontsource/inter-tight/300.css";
import "@fontsource/inter-tight/400.css";
import "@fontsource/inter-tight/500.css";
import "@fontsource/inter-tight/600.css";
import "./font/inter-tight-tr.css";
import "./font/plex-sans.css";
// font/plex-sans-yedek.css BURADA içe aktarılmaz: vite.config «pvq-yedek-font» onu <head>'e satır içi koyar (Firefox ilk karesi).
