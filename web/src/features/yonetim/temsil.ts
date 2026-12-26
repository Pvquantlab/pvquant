import type { Temsil } from "../../api/yonetim";

/** 26.10 Faz 5 — müşteri gözüyle açma. BİLEREK platform istemcisinin (api/yonetim.ts) dışında: o dosya müşteri jetonuna hiç dokunmaz
 *  (Faz 2 bekçisi). Burada müşteri jetonu + görüntüleme işareti yazılır, müşteri paneli yeni sekmede açılır; Kabuk işareti görüp şeridi çizer. */
export function temsilAc(t: Temsil): void {
  // T4.5 (D07-03): bu tarayıcıda açık kalmış müşteri oturumunun SEÇİMİ görüntüleme oturumuna taşınmaz — yeni sekme önceki kuruluşun santral /
  // portföy kimliğiyle tek istek atmasın (seçim yeni oturumun kendi listesinden gelir). Açık müşteri sekmeleri değişimi kendileri doğrular.
  localStorage.removeItem("pvq_plant"); localStorage.removeItem("pvq_portfoy");
  localStorage.setItem("pvq_token", t.token);
  localStorage.setItem("pvq_temsil", JSON.stringify({ kiraci: t.kiraci, bitis: t.bitis }));
  window.open("/", "_blank", "noopener");
}
