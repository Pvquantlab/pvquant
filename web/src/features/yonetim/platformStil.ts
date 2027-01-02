/** Platform kabuğunun stil katmanı (26.12.2026, ürün sahibi kararı: platform da Solargis PDF standardında).
 *  Müşteri paneliyle AYNI tembel parça istenir (shell/panelStil: IBM Plex Sans 400/500/600/700 + ui/ui.css + shell/rapor.css); ardından platforma
 *  özgü yerleşim ve kimlik şeridi (platform.css) iner. Sıra bilinçlidir: platform.css rapor katmanından SONRA yüklenir.
 *  Yalnız oturum açıldıktan sonra çağrılır (Yonetim.tsx): platform giriş kapısı ve zorunlu iki adım kurulumu (.giris) bu katmanı yüklemez; vitrin,
 *  müşteri girişi ve parola yenileme demetlerine hiçbir şey eklenmez. Yazılar inene dek kabuk en çok 1,2 sn bekler (müşteri kabuğuyla aynı kalıp),
 *  sonra yine açılır; yükleme hatası kabuğu kilitlemez. Bekçi: test/panel/platform-solargis.test.ts */
export function platformStili(): Promise<void> {
  return import("../../shell/panelStil")
    .then(() => import("./platform.css"))
    .then(() => {
      if (typeof document === "undefined" || !document.fonts?.load) return;
      const yukle = Promise.all(["400", "500", "600", "700"].map((a) => document.fonts.load(`${a} 15px 'IBM Plex Sans'`, "Aa ğşİ"))).catch(() => {});
      return Promise.race([yukle, new Promise((coz) => window.setTimeout(coz, 1200))]);
    })
    .then(() => undefined, () => undefined);
}
