/** YH-033 (28.12.2026): tek rol yardımcısı — yazma kontrollerinin görünürlük kararı.
 *
 *  Yetkiyi SUNUCU zorlar (yazma uçları Editör / Yönetici ister, 403 döner); burada yalnız izleyicinin çalışmayan form görmemesi sağlanır.
 *  Kural (v2.641 ile aynı): yalnız BİLİNEN izleyici rolü pasif görür; rol okunamıyorsa (örnek kip, jetonsuz) kontroller açık kalır ve
 *  sunucu yine reddeder. Rol `api/client.rolum()` ile okunur ve buraya verilir: bu dosya ağa ve oturuma dokunmaz (node testinde yüklenir). */
export const yazabilir = (rol: string | null | undefined): boolean => rol !== "viewer";
export const yonetici = (rol: string | null | undefined): boolean => rol === "admin";
export const IZLEYICI_NOTU = "İzleyici rolü: salt okunur.";
/** Kontrolün yanına yazılan kısa ipucu (düğme `title`'ı): neden pasif olduğu. */
export const IZLEYICI_IPUCU = "İzleyici rolü: bu işlem için Editör ya da Yönetici rolü gerekir.";
