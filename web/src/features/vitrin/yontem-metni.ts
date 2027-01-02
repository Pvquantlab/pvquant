/** Yöntem metni — TEK KAYNAK (v2.384). Karne bandının yöntem kutusu ve /yontem sayfası buradan okur.
 *  Tanımlar hesapla eşlendi (v2.568: koşu seçimi services/karne_kurali.py — geriye bakışlı koşular dışarıda, gün içi ayrı kova,
 *  ana kovalarda saat başına en erken koşu; «program» kovası D-1 KGÜP kesimi öncesi son koşu):
 *    - apps/worker/main.py gece_skill: gündüz saati = gerçekleşen > %2 kurulu güç;
 *      naif = dünkü üretim × açık-gök(t) / açık-gök(t − 24 sa), oran [1/4, 4].
 *    - ext/tahmin/dogrulama.py picp: saatlerin ortalaması; services/dogrulama_service.py avg(picp80):
 *      günlük değerlerin ortalaması.
 *  Hesap tanımı değişirse YALNIZ burası güncellenir. */

export const ADIMLAR = [
  ["Tahmin önceden kaydedilir",
   "Her santral için saatlik tahmin ve iyimser–kötümser aralık, sabah erken saatte (05:00 TSİ) üretilir ve zaman damgasıyla saklanır. Kayıt üzerinde sonradan düzeltme yapılmaz. Gün içi güncellemeler ayrı kaydedilir ve karnede ayrı sayılır; her saat için karneye yalnızca en erken yayımlanan tahmin girer."],
  ["Gerçekleşen üretim toplanır",
   "Üretim verisi (müşteri SCADA'sı, sayaç ya da kamuya açık resmî üretim ölçümü (piyasa platformu yayını)) geldikçe saatlik seriye işlenir; hangi kaynaktan geldiği karne künyesinde yazılır. Ölçüm gelmeyen saatler karneye dâhil edilmez; eksik veri sıfır sayılmaz."],
  ["Her gece otomatik karşılaştırma",
   "Kapanan günün tahmini ile gerçekleşen üretimi, tüm santraller için aynı kuralla karşılaştırılır. Hesap kişiye ve güne göre değişmez."],
  ["Sonuç birikir, geçmiş değişmez",
   "Tahmin kaydı hiç değişmez. Karne satırı yalnızca o günün ölçümü ya da ölçüm bayrağı sonradan güncellenirse aynı kuralla yeniden hesaplanır ve bu, satırdaki yeniden hesap sayacıyla işaretlenir; kötü geçen gün silinmez. Doğruluk değerleri bu birikimin penceresidir."],
] as const;

export const METRIKLER = [
  ["Ortalama sapma (WMAPE)",
   "Gündüz saatlerinde |tahmin − gerçekleşen| toplanır ve o günün toplam gerçekleşen üretimine bölünür; pencere değeri, günlük değerlerin ortalamasıdır. Üretime ağırlıklıdır: düşük üretimli saatlerdeki küçük mutlak farkların yüzdeyi şişirmesine izin verilmez. Küçük değer iyidir. Gündüz saati: gerçekleşen üretimin kurulu gücün %2'sini aştığı saat."],
  ["Basit yöntem (referans)",
   "“Yarın = dün aynı saat” kuralı; değer, güneşin iki gün arasındaki konum farkına göre (açık-gök ışınımı oranıyla) ölçeklenir. Maliyeti sıfır olduğu için sektörde taban kabul edilir; her doğruluk değeri bu tabanla yan yana yayımlanır. Tabanı geçemeyen tahminin değeri yoktur."],
  ["Sıkı referans",
   "Ay ve saate göre iklim beklentisi ile akıllı sürekliliğin birleşimi — basit yöntemden belirgin ölçüde zor bir kıyas çıtası. Kolay rakibe karşı değil, güçlü referansa karşı ölçülürüz."],
  ["Beceri",
   "Referansa göre iyileşme oranı, pencere ortalamalarıyla: (referansın ortalama sapması − PVQuant'ın ortalama sapması) / referansın ortalama sapması. Günlük oranların ortalaması alınmaz (çok düşük üretimli tek bir gün işareti tersine çevirebilir). Sıfırın üstü, tahminin referanstan iyi olduğu anlamına gelir."],
  ["Bant kapsaması",
   "Gerçekleşen üretimin, önceden ilan edilen iyimser–kötümser aralık içinde kaldığı gündüz saatlerinin oranı; her gün ayrı hesaplanır, pencere boyunca ortalanır. Hedef %80'dir — %100 değil: her zaman tutan bant, karar için fazla geniş demektir."],
] as const;

export const KISA_TANIMLAR = [
  ["Ortalama sapma",
   "Her gündüz saatinde tahmin ile gerçekleşen üretim arasındaki fark toplanır, o günün toplam gerçekleşen üretimine bölünür ve günler ortalanır. Hesap gün içinde üretime ağırlıklıdır; gündüz saati, gerçekleşen üretimin kurulu gücün %2'sini aştığı saattir."],
  ["Basit yöntem",
   "Referans kuralı “yarın = dün aynı saat” olarak alınır; değer, güneşin iki gün arasındaki konum farkına göre açık-gök ışınımı oranıyla ölçeklenir. Maliyeti sıfır olduğu için sektörde taban kabul edilir."],
  ["Sıkı referans",
   "Aya ve saate göre iklim beklentisi ile sürekliliğin en iyi ağırlıklı birleşimidir; basit yöntemden belirgin ölçüde zor bir kıyas ölçütüdür."],
  ["Bant kapsaması",
   "Gerçekleşen üretimin, önceden ilan edilen iyimser–kötümser aralık içinde kaldığı gündüz saatlerinin oranıdır. Her gün ayrı hesaplanır ve pencere boyunca ortalanır."],
] as const;

export const YONTEM_KAPANIS = "Tüm değerler her gece aynı kuralla, otomatik olarak hesaplanır; geçmiş değiştirilmez.";

/** Veri güvenliği ve KVKK çerçevesi (MKT01, 24.12.2026) — /yontem#kvkk. Hukuki aydınlatma metni DEĞİL; yalnız sistemde
 *  doğrulanabilen teknik ilkeler: satır düzeyinde kuruluş yalıtımı (RLS), izinli paylaşım, değiştirilemeyen denetim izi
 *  (silme reddi tetikleyicileri), dışa aktarım, saklama. «Dilediğiniz an silersiniz» sözü bu ilkelerle çelişiyordu ve kalktı. */
export const KVKK = [
  ["Yalıtım",
   "Her kuruluşun verisi veritabanı düzeyinde yalıtılmış tutulur; bir kuruluşun kullanıcısı başka kuruluşun kaydını göremez."],
  ["İzinli paylaşım",
   "Kurumlar arası paylaşım yalnızca veri sahibinin verdiği izinle açılır. İzin süreli ve kapsamı sınırlıdır, tek adımda iptal edilir; piyasa sistemlerindeki kurum şifreniz istenmez."],
  ["Denetim izi",
   "Erişimler ve değişiklikler denetim izine yazılır. Denetim izi ve yayımlanmış kayıtlar değiştirilemez ve silinemez; düzeltme yeni kayıtla yapılır."],
  ["Dışa aktarım",
   "Verinizi dilediğiniz an dışa aktarabilirsiniz: saatlik seriler, karne ve raporlar dosya olarak iner."],
  ["Silme ve saklama",
   "Hesap kapatmada silme talebiniz, yasal saklama yükümlülükleri ve denetim ilkeleri çerçevesinde işlenir; saklanması gereken kayıtlar süresi dolana dek korunur."],
  ["İletim",
   "Veri iletimi TLS ile şifrelenir."],
] as const;
