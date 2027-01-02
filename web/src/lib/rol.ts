/** YH-033 (28.12.2026): tek rol yardımcısı — yazma kontrollerinin görünürlük kararı.
 *
 *  Yetkiyi SUNUCU zorlar (yazma uçları Editör / Yönetici ister, 403 döner); burada yalnız izleyicinin çalışmayan form görmemesi sağlanır.
 *  Kural (v2.641 ile aynı): yalnız BİLİNEN izleyici rolü pasif görür; rol okunamıyorsa (örnek kip, jetonsuz) kontroller açık kalır ve
 *  sunucu yine reddeder. Rol `api/client.rolum()` ile okunur ve buraya verilir: bu dosya ağa ve oturuma dokunmaz (node testinde yüklenir). */
export const yazabilir = (rol: string | null | undefined): boolean => rol !== "viewer";
export const yonetici = (rol: string | null | undefined): boolean => rol === "admin";
export const IZLEYICI_NOTU = "İzleyici rolü: salt okunur.";
/** Sunucu izleyiciye alıcı e-posta adreslerini göndermez (yalnız sayı); ekranda adres yerine bu bilgi yazılır. `varsayilan` verilirse
 *  ve kayıtlı alıcı yoksa, kullanılacak alarm alıcılarının sayısı söylenir. Sayı bilinmiyorsa uydurulmaz. */
export const ALICI_GIZLI_NOTU = "Alıcı adresleri izleyici rolünde gizli";
export function aliciGizliMetni(sayi: number | null | undefined, varsayilan?: number | null): string {
  if (sayi == null) return `${ALICI_GIZLI_NOTU}.`;
  if (sayi > 0) return `${ALICI_GIZLI_NOTU} · ${sayi} alıcı kayıtlı.`;
  if (varsayilan != null && varsayilan > 0) return `${ALICI_GIZLI_NOTU} · kayıtlı alıcı yok; ${varsayilan} alarm alıcısı kullanılır.`;
  return `${ALICI_GIZLI_NOTU} · kayıtlı alıcı yok.`;
}
/** Kontrolün yanına yazılan kısa ipucu (düğme `title`'ı): neden pasif olduğu. */
export const IZLEYICI_IPUCU = "İzleyici rolü: bu işlem için Editör ya da Yönetici rolü gerekir.";

/** Rapor Faz 0, karar R4 (29.12.2026): finansal tutarı (TL) yalnız Yönetici ve Editör görür. Sunucu zorlar (Finansal etki uçları ve TL taşıyan
 *  şablon raporlar izleyiciye 403; dönem raporu, Excel ve JSON izleyicide TL'siz üretilir). Burada yalnız izleyicinin boşa istek atmaması ve
 *  neden göremediğini okuması sağlanır. Kural SUNUCUYLA aynıdır (pvquant/yetki.py TL_ROLLERI; Duet R4-6): yalnız bilinen iki rol görür —
 *  boş, okunamayan ya da bilinmeyen rol «TL görmez» sayılır (`yazabilir`den farklı: tutar yanlış kişiye açık kalmaz). */
export const tlGorur = (rol: string | null | undefined): boolean => rol === "editor" || rol === "admin";
export const TL_KAPALI_NOTU = "Finansal tutarlar izleyici rolünde gösterilmez; Editör ya da Yönetici rolü görür.";
export const TL_KAPALI_IPUCU = "İzleyici rolü: finansal tutar taşıyan rapor için Editör ya da Yönetici rolü gerekir.";

/** Dönem raporu önizlemesi — kullanılabilirlik kutusu. Olay kaydı hiç girilmemişse sunucu oran vermez (`oran: null`): «%100» yazılmaz. */
export const OLAY_KAYDI_GIRILMEDI = "Olay kaydı girilmedi";

