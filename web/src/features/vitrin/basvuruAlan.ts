/** Başvuru formunun saf parçaları (MKT01, 24.12.2026): rol sözlüğü ve ölçek alanı çözümü. Node testleri doğrudan çağırır.
 *  Rol kodları sunucudaki sözlükle aynıdır (services/basvuru_service.ROLLER). */
export const ROLLER = [["toplayici", "Toplayıcı"], ["dsg", "DSG"], ["santral_sahibi", "Santral sahibi"]] as const;

/** «12», «12 / 48», «12 santral, 48,5 MW» → { santral, mw }. İlk tam sayı santral adedi; «MW» ile ya da bölü/virgülden sonra
 *  gelen sayı toplam kurulu güçtür. Tek sayı ve «MW» yazıyorsa yalnız güç sayılır. Çözülemeyen parça boş kalır (uydurulmaz). */
export function olcekCoz(girdi: string): { santral?: number; mw?: number } {
  const sayilar = [...girdi.matchAll(/\d+(?:[.,]\d+)?/g)].map((m) => Number(m[0].replace(",", ".")));
  if (sayilar.length === 0) return {};
  const mwVar = /mw/i.test(girdi);
  if (sayilar.length === 1) return mwVar ? { mw: sayilar[0] } : Number.isInteger(sayilar[0]) ? { santral: sayilar[0] } : { mw: sayilar[0] };
  return { santral: Number.isInteger(sayilar[0]) ? sayilar[0] : undefined, mw: sayilar[1] };
}
