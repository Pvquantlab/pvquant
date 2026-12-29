// 22.10.2026 — Panel dili: görünür yüzeyde ekip iç terimi yok (anti-slop madde 7'nin panel karşılığı,
// docs/PANEL-DIL-2026-10-22.md §2 terim tablosu tek kaynak). Yorumlar ve tanımlayıcılar kapsam dışı;
// yalnız Türkçe karakter taşıyan, dolayısıyla ancak görünür metinde geçebilen biçimler taranır.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const DOSYALAR = [
  "shell/Kabuk.tsx", "App.tsx",
  "features/sayfalar/Dogruluk.tsx", "features/sayfalar/Tahminler.tsx", "features/sayfalar/Takvim.tsx", "features/sayfalar/Olaylar.tsx", "features/sayfalar/Mutabakat.tsx", "features/sayfalar/FinansalEtki.tsx", "features/sayfalar/Portfoyler.tsx", "features/sayfalar/Sayac.tsx",
  "features/sayfalar/Aylik.tsx", "features/sayfalar/Digerleri.tsx", "features/sayfalar/Hakkinda.tsx",
  "features/sayfalar/JsonOnizleme.tsx", "features/santralim/Santralim.tsx", "features/giris/Giris.tsx",
  "features/santralim/VeriSaha.tsx", "features/santralim/veriSahaHesap.ts",   // Faz 1 (25.12.2026): «Veri ve Saha Bağlantısı» sekmesi
  // Faz 2 Adım 3 (25.12.2026): ortak bileşenler (src/ui). Buraya eklenen her yeni dosya bu listeye de girer (bekçi: faz2-tasarim-sistemi.test.ts)
  "ui/Acilir.tsx", "ui/AdimHatti.tsx", "ui/Bilgi.tsx", "ui/Dugme.tsx", "ui/Girdi.tsx", "ui/Kart.tsx", "ui/OnayKutusu.tsx", "ui/Ozet.tsx", "ui/ParametreTablosu.tsx", "ui/Rapor.tsx", "ui/Rozet.tsx", "ui/Secici.tsx", "ui/Tablo.tsx", "ui/acilirHesap.ts", "ui/seciciHesap.ts", "ui/sinif.ts",
  "features/genel/GenelBakis.tsx",   // v2.608 (Faz 5 F5-B)
  "features/sayfalar/Kgup.tsx", "features/sayfalar/Paylasim.tsx",   // v2.608 (Faz 5 F5-A)
  "features/sayfalar/Abonelik.tsx",   // v2.609 (Faz 6 F6-D)
  // Faz 2 UX (02.12.2026): Finansal etki bölümleri ve sözlükleri
  "features/sayfalar/finans/FemUst.tsx", "features/sayfalar/finans/DonemSonucu.tsx", "features/sayfalar/finans/PortfoySonucu.tsx", "features/sayfalar/finans/YarininRiski.tsx",
  "features/sayfalar/finans/MutabakatSekmesi.tsx", "features/sayfalar/finans/AbonelikDegeri.tsx", "features/sayfalar/finans/cerceve.tsx", "features/sayfalar/finans/ortak.tsx",
  "features/sayfalar/finans/grafik/KopruCubugu.tsx", "features/sayfalar/finans/grafik/UretimKiyas.tsx", "features/sayfalar/finans/grafik/NedenCubuklari.tsx",
  "features/sayfalar/finans/grafik/AralikCizgisi.tsx", "features/sayfalar/finans/grafik/SaatlikRisk.tsx", "features/sayfalar/finans/grafik/ProgramSecenekleri.tsx",
  "features/sayfalar/finans/grafik/yerlesim.ts",   // YH-002: grafik yerleşim hesabı
  "lib/finansMetin.ts", "lib/finansMercek.ts", "lib/finansRisk.ts",
  "lib/uzlastirmaKalem.ts",   // YH-004 (26.12.2026): Doğruluk › Uzlaştırma kalemleri adları
  "lib/olcumKaynagi.ts",   // YH-003 (27.12.2026): gerçekleşen üretim serisinin ekrandaki adı
  "lib/isler.ts",   // Dalga 2-A (YH-025, 27.12.2026): Veri yükleme «Otomatik gece işlemleri» tek durum satırı
  "lib/pdegerKart.ts",   // YH-007 (27.12.2026): Aylık beklenti P90 kartlarının alt satırı ve gelir cümlesi
  // Faz 3 tur 2 P7 (04.12.2026): Portföy dört alan (Portfoy.tsx kaldırıldı)
  "features/sayfalar/portfoy/AlanUst.tsx", "features/sayfalar/portfoy/GenelBakis.tsx", "features/sayfalar/portfoy/RiskProgram.tsx", "features/sayfalar/portfoy/NetlesmeMaliyet.tsx",
  "features/sayfalar/portfoy/UyelikSozlesme.tsx", "features/sayfalar/portfoy/UyelikCekmecesi.tsx", "features/sayfalar/portfoy/KgupHazirlik.tsx", "features/sayfalar/portfoy/ortak.tsx",
  "features/sayfalar/portfoy/grafik/GunlukSeyir.tsx", "features/sayfalar/portfoy/grafik/AralikKarsilastirma.tsx", "features/sayfalar/portfoy/grafik/SaatlikProgram.tsx", "features/sayfalar/portfoy/grafik/SenaryoNoktalari.tsx",
  "features/sayfalar/portfoy/grafik/BagimlilikHaritasi.tsx", "features/sayfalar/portfoy/grafik/UyelikZamani.tsx", "features/sayfalar/portfoy/grafik/IraksakCubuk.tsx", "features/sayfalar/portfoy/grafik/ortak.tsx",
  "lib/portfoyMetin.ts",
  "lib/rol.ts", "lib/RolAlani.tsx",   // YH-033 (28.12.2026): tek rol yardımcısı ve izleyicide pasifleştiren sarmalayıcı
  "lib/olayForm.ts",        // YH-037 (28.12.2026): olay kaydı formunun güvenli varsayılan kuralları ve metinleri
  "lib/kgupProgram.ts",     // YH-031 (29.12.2026): KGÜP saatlik program görünümü ve adım hattı metinleri
  "lib/kunyeEtiket.ts",     // Platform mini (27.12.2026): platform künye hücresinin Türkçe etiketleri
  "lib/santralSinifi.ts",   // YH-013 (27.12.2026): santral sınıfı işareti yardımcısı (metinler sunucu sözlüğünden)
  "lib/terimler.ts",   // Dalga 2-C (YH-046, 27.12.2026): mevzuat terimlerinin resmî adları
  // T5-I (21.12.2026): Mod C yönetim ekranı
  "features/sayfalar/ModCYonetim.tsx", "features/sayfalar/modc/Gorunum.tsx", "lib/modCYonetim.ts",
  // P6 V2 (22.12.2026): portföy işlemleri alanı (6.1–6.10)
  "features/sayfalar/portfoy/p6/P6Alani.tsx", "features/sayfalar/portfoy/p6/ProgramBildirilen.tsx", "features/sayfalar/portfoy/p6/BildirimAyar.tsx", "features/sayfalar/portfoy/p6/ortak.tsx", "features/sayfalar/portfoy/p6/Erisim.tsx", "features/sayfalar/portfoy/p6/Toplu.tsx",
  "features/sayfalar/portfoy/p6/Risk.tsx", "features/sayfalar/portfoy/p6/Program.tsx", "features/sayfalar/portfoy/p6/Belge.tsx", "features/sayfalar/portfoy/p6/Rapor.tsx",
  "features/sayfalar/portfoy/p6/Dagilim.tsx", "features/sayfalar/portfoy/p6/Bildirimler.tsx", "features/sayfalar/portfoy/p6/DisBildirim.tsx", "features/sayfalar/portfoy/p6/SistemDurumu.tsx",
  "lib/p6.ts",
];

// iç terim → müşteri dili (karşılık yalnız hata mesajı için)
const YASAK: [RegExp, string][] = [
  [/koşu/i, "tahmin / tahmin hesabı"],
  [/naif (referans|program)|naife\b/i, "referans tahmin"],   // `naif` tanımlayıcısı (API alanı) kapsam dışı
  [/\bzarf/i, "aralık"],
  [/persistans/i, "süreklilik / son ölçümlere göre düzeltme"],
  [/isabet düş/i, "tahmin doğruluğu düştü"],
  [/künye/i, "santral bilgileri"],
  [/meteoyu|meteosu/i, "hava verisi"],
  [/\bNWP\b/, "sayısal hava tahmini"],
  [/D-1\b/, "bir gün önce"],
  [/bant (kalibrasyonu|kapsaması|sınavı)/i, "aralık ayarı / aralık içinde kalan günler"],
  [/AC tavanı/i, "AC sınırı"],
  [/uzlaştırılmış/i, "santral tahminleriyle tutarlı"],
  [/API ayakta/i, "bağlantınızı kontrol edin"],
  // 29.10 (F-09): vaat ve terim kuralı — «ceza» yalnız 6446 md.16; «tasarruf/kazanç/kurtarılan» TL çıktısında yok
  [/\bceza/i, "tutar / maliyet (ceza yalnız 6446 md.16 için)"],
  [/tasarruf/i, "referansa göre fark (varsayımsal)"],
  [/kurtar(ılan|dı|ır)/i, "referansa göre fark"],
  [/netleşme kazancı/i, "netleşme farkı (varsayımsal)"],
  [/garanti/i, "ölçülen"],
  // 29.10 dil turu (DSG/uzlaştırma kartları): tek sözlük — «maliyet/tutar», «santral», «varsayımsal karşılaştırma»
  [/EDT kaybı/i, "dengesizlik maliyeti"],
  [/karşı-olgu/i, "varsayımsal karşılaştırma"],
  [/katılımcı öder/i, "santral öder"],
  [/bireysel kalan/i, "santralde kalan"],
  [/dengeleme grubu/i, "Dengeden Sorumlu Grup (DSG)"],   // DSG'nin resmî açılımı
  // YH-005 (26.12.2026, kapsamlı ürün denetimi): AFL'nin resmî açılımı azami fiyat limitidir
  [/aylık fiyat limiti/i, "azami fiyat limiti (AFL)"],
];

/** Yorumları (// … ve /* … *\/) ayıkla — kod notlarındaki tarihçe dili testin konusu değil. */
function yorumsuz(kaynak: string): string {
  return kaynak.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
}

test("panel dosyalarında görünür yüzeye sızabilecek iç terim yok", () => {
  const kok = fileURLToPath(new URL("../../src/", import.meta.url));
  const ihlaller: string[] = [];
  for (const d of DOSYALAR) {
    const metin = yorumsuz(readFileSync(kok + d, "utf8"));
    for (const [desen, karsilik] of YASAK) {
      const e = desen.exec(metin);
      if (e) {
        const satir = metin.slice(0, e.index).split("\n").length;
        ihlaller.push(`${d}:${satir} «${e[0]}» → ${karsilik}`);
      }
    }
  }
  assert.deepEqual(ihlaller, [], "iç terim bulundu:\n" + ihlaller.join("\n"));
});
