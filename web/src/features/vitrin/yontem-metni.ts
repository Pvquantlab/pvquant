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
   "Her santral için saatlik tahmin ve kötümser–iyimser aralık, sabah erken saatte (05:00 TSİ) üretilir ve zaman damgasıyla saklanır. Kayıt üzerinde sonradan düzeltme yapılmaz. Sabah tahmini ölçülürken her saat için en erken yayımlanan tahmin alınır. Program için kullanılan tahmin ayrı ölçülür: bir gün önce 15:30'dan önceki son tahmin. Gün içi güncellemeler de ayrı sayılır."],
  ["Gerçekleşen üretim toplanır",
   "Üretim verisi (santralin izleme sistemi (SCADA), sayaç ya da kamuya açık üretim kaydı) geldikçe saatlik seriye işlenir; hangi kaynaktan geldiği karne künyesinde yazılır. Ölçüm gelmeyen saatler karneye dâhil edilmez; eksik veri sıfır sayılmaz."],
  ["Her gece otomatik karşılaştırma",
   "Kapanan günün tahmini ile gerçekleşen üretimi, tüm santraller için aynı kuralla karşılaştırılır. Hesap kişiye ve güne göre değişmez."],
  ["Sonuç birikir, tahmin değişmez",
   "Tahmin kaydı hiç değişmez. Son günlerin sonucu, güncel ölçümle her gece aynı kuralla yeniden hesaplanır ve bu, yeniden hesap sayacıyla işaretlenir; kötü geçen gün silinmez. Doğruluk değerleri bu birikimin penceresidir."],
] as const;

export const METRIKLER = [
  ["Ortalama tahmin hatası (WMAPE)",
   "Gündüz saatlerinde |tahmin − gerçekleşen| toplanır ve o günün toplam gerçekleşen üretimine bölünür; pencere değeri, günlük değerlerin ortalamasıdır. Üretime ağırlıklıdır: düşük üretimli saatlerdeki küçük mutlak farkların yüzdeyi şişirmesine izin verilmez. Küçük değer iyidir. Gündüz saati: gerçekleşen üretimin kurulu gücün %2'sini aştığı saat."],
  ["Dünü tekrarlayan yöntem (süreklilik referansı)",
   "“Yarın = dün aynı saat” kuralı; değer, güneşin iki gün arasındaki konum farkına göre (açık-gök ışınımı oranıyla) ölçeklenir. Güneş tahmininde en yaygın kıyas yöntemidir; her doğruluk değeri bu yöntemin sonucuyla yan yana gösterilir."],
  ["Birleşik referans",
   "Dünkü üretim ile o ayın aynı saatteki ortalaması, geçmişte en iyi sonucu veren ağırlıkla birleştirilir. Dünü tekrarlamaktan genellikle daha zor bir kıyastır."],
  ["Beceri",
   "Referansa göre iyileşme oranı, pencere ortalamalarıyla: (referansın ortalama tahmin hatası − PVQuant'ın ortalama tahmin hatası) / referansın ortalama tahmin hatası. Günlük oranların ortalaması alınmaz (çok düşük üretimli tek bir gün işareti tersine çevirebilir). Sıfırın üstü, tahminin referanstan iyi olduğu anlamına gelir."],
  ["Aralıkta kalma oranı",
   "Gerçekleşen üretimin, önceden verilen kötümser–iyimser aralık içinde kaldığı gündüz saatlerinin oranı; her gün ayrı hesaplanır, pencere boyunca ortalanır. Hedef %80'dir — %100 değil: her zaman tutan aralık, karar için fazla geniş demektir."],
] as const;

export const KISA_TANIMLAR = [
  ["Ortalama tahmin hatası",
   "Gündüz saatlerinde tahmin ile gerçekleşen üretim arasındaki farklar, yönüne bakılmadan toplanır ve o günün toplam üretimine bölünür; sonra günlerin ortalaması alınır. Küçük değer iyidir. Gündüz saati, üretimin kurulu gücün %2'sini aştığı saattir."],
  ["Dünü tekrarlayan yöntem",
   "Yarının dün gibi geçeceği varsayılır; yalnız güneşin gökteki yerinin değişmesi hesaba katılır. Güneş tahmininde en yaygın kıyas yöntemidir."],
  ["Birleşik referans",
   "Dünkü üretim ile o ayın aynı saatteki ortalaması, geçmişte en iyi sonucu veren ağırlıkla birleştirilir. Dünü tekrarlamaktan genellikle daha zor bir kıyastır. Yeterli geçmiş yoksa hesaplanmaz."],
  ["Aralıkta kalma oranı",
   "Gerçekleşen üretimin, önceden verilen kötümser–iyimser aralığın içinde kaldığı gündüz saatlerinin oranıdır. Hedef 10 saatin 8'idir. Oran uzun dönemde bunun belirgin biçimde üstündeyse aralık gereğinden geniş, altındaysa gereğinden dardır."],
] as const;

export const YONTEM_KAPANIS = "Bütün değerler her gece aynı kuralla, otomatik hesaplanır; yayımlanan tahmin sonradan değiştirilmez.";

/** Veri güvenliği ve KVKK çerçevesi (MKT01, 24.12.2026) — /yontem#kvkk. Hukuki aydınlatma metni DEĞİL; yalnız sistemde
 *  doğrulanabilen teknik ilkeler: satır düzeyinde kuruluş yalıtımı (RLS), izinsiz paylaşım yok, değiştirilemeyen denetim izi
 *  (silme reddi tetikleyicileri), dışa aktarım, saklama. «Dilediğiniz an silersiniz» sözü bu ilkelerle çelişiyordu ve kalktı. */
export const KVKK = [
  ["Yalıtım",
   "Her kuruluşun verisi veritabanı düzeyinde yalıtılmış tutulur; bir kuruluşun kullanıcısı başka kuruluşun kaydını göremez."],
  ["Paylaşım",
   "Verileriniz izniniz olmadan başka bir kurumla paylaşılmaz. Piyasa sistemlerindeki kurum şifreniz istenmez ve saklanmaz."],
  ["Denetim izi",
   "Erişimler ve değişiklikler denetim izine yazılır. Denetim izi ve yayımlanan tahmin sonradan değiştirilmez ve silinmez; doğruluk sonucu aynı kuralla yeniden hesaplanabilir."],
  ["Dışa aktarım",
   "Verinizi dilediğiniz an dışa aktarabilirsiniz: saatlik seriler, doğruluk sonuçları ve raporlar dosya olarak iner."],
  ["Silme ve saklama",
   "Hesap kapatmada silme talebiniz, yasal saklama yükümlülükleri ve denetim ilkeleri çerçevesinde işlenir; saklanması gereken kayıtlar süresi dolana dek korunur."],
  ["İletim",
   "Veri iletimi TLS ile şifrelenir."],
] as const;
