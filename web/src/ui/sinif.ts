/** Sınıf adlarını tek dizgede birleştirir: boş, yanlış ve tanımsız parçalar atlanır, fazla boşluk temizlenir. */
export function sinif(...parcalar: (string | false | null | undefined)[]): string {
  return parcalar.flatMap((p) => (p ? p.split(/\s+/) : [])).filter(Boolean).join(" ");
}
