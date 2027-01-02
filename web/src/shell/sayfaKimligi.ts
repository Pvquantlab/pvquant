/** F2_02 (24.12.2026) — VERİDEN gelen sayfa kimliğinin tek çözücüsü. Saf modül (React ve Kabuk içe aktarılmaz; Node testleri doğrudan çağırır).
 *
 *  Sorun: Genel bakış kartları ayrıntı sayfasının kimliğini sunucudan alır (`baglanti`). 04.12.2026'da «Portföy» sayfasının kimliği `portfoyler`
 *  olarak tekleşti (`portfoy` kalktı), ama sunucu kuruluş geneli satırında hâlâ `portfoy` gönderiyor (sözleşmesi testle sabit:
 *  tests/test_genel_bakis_v2608.py). Arayüz bu dizgiyi denetlemeden sayfa kimliği sayıyordu → «Portföy» düğmesi tanımsız sayfaya gidip
 *  `PARCALAR[s].hazirMi` satırında çöküyordu. Aynı kusur eski `#portfoy` yer imlerinde sayfanın sessizce Genel bakış'a düşmesine yol açıyordu.
 *
 *  Kural: veri (API yanıtı, adres çubuğu) kaynaklı kimlik ÖNCE buradan geçer. Kaldırılmış kimlik bugünkü karşılığına çözülür; ne geçerli ne de
 *  eski olan kimlik `null` döner ve çağıran geçiş YAPMAZ (çökme yok, yanlış sayfa yok). Yeni bir kimlik kaldırılırsa karşılığı buraya eklenir;
 *  bekçi: test/panel/f2-02-sayfa-kimligi.test.ts (sunucunun ve Genel bakış'ın ürettiği her kimlik geçerli bir sayfaya çözülmeli). */
export const ESKI_SAYFA_KIMLIGI: Readonly<Record<string, string>> = Object.freeze({
  portfoy: "portfoyler",   // Faz 3 tur 2 P7 (04.12.2026): kiracı geneli «Portföy» sayfası kalktı; tek «Portföy» = portfoyler
});

/** `ham` → geçerli sayfa kimliği ya da `null`. `gecerli`: bugünkü sayfa kimlikleri (App'te `SAYFALAR`dan). */
export function sayfaKimligi<T extends string>(ham: string | null | undefined, gecerli: readonly T[]): T | null {
  if (typeof ham !== "string" || ham === "") return null;
  const aday = Object.hasOwn(ESKI_SAYFA_KIMLIGI, ham) ? ESKI_SAYFA_KIMLIGI[ham] : ham;
  return (gecerli as readonly string[]).includes(aday) ? (aday as T) : null;
}
