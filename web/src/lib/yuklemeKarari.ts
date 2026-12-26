// T4.5-B (D06-03): SCADA yeniden yükleme kararının ekrandaki dökümü. Sayılar sunucudan gelir (uydurulmaz, yeniden hesaplanmaz);
// burada yalnız satır başlıkları ve kip (önizleme: gelecek, kayıt: geçmiş) seçilir. Saf işlev: DOM yok, test edilebilir.

/** Sunucunun `karar` gövdesi — apps/api/main.py /scada ve /scada/preview (services/ingest_service.yazim_karari) ile birebir. */
export interface ScadaKarar {
  satir: number; yazilan: number;
  eklenen: number; degisen: number; ayni: number; korunan: number; reddedilen: number;
  korunan_alan: Record<string, number>;
  ret_nedeni: Record<string, number>;
  eski_enerji_birakilan: number;
  isaret_yeniden_degerlendirilen: number;
  aciklama: string[];
}

/** Tablo satırları: [başlık, sayı]. Sınıflar birbirini dışlar (eklenen + değişen + aynı + alınmayan = dosyadaki saat);
 *  «korunan» yazılan saatlerin içindedir, bu yüzden toplamdan sonra ayrı satırdır. */
export function kararSatirlari(k: ScadaKarar, uygulandi: boolean): [string, number][] {
  return uygulandi
    ? [["Dosyadaki saat", k.satir], ["Eklenen saat", k.eklenen], ["Değişen saat", k.degisen], ["Aynı kalan saat", k.ayni],
       ["Alınmayan saat", k.reddedilen], ["Kayıtlı değeri korunan saat", k.korunan]]
    : [["Dosyadaki saat", k.satir], ["Eklenecek saat", k.eklenen], ["Değişecek saat", k.degisen], ["Aynı kalacak saat", k.ayni],
       ["Alınmayacak saat", k.reddedilen], ["Kayıtlı değeri korunacak saat", k.korunan]];
}

/** Ayrıntı cümleleri: sunucunun açıklamasının ilk cümlesi tablonun tekrarıdır, o gösterilmez; kalanlar (neden, hangi alan) aynen gösterilir. */
export function kararAyrintilari(k: ScadaKarar): string[] {
  return (k.aciklama ?? []).slice(1);
}
