/** Platform mini (27.12.2026): platform müşteri detayındaki «Künye» hücresinin görünen metni.
 *  Hücre eskiden sunucunun ham kodlarını (`lisansli`, `beyan`, `goc`) ve ISO tarihi (`2021-06-30`) basıyordu. Kodlar
 *  `santral_kunye_service` kümeleriyle aynıdır (LISANS_DURUMLARI, DOGRULAMALAR, KAYNAKLAR); API alanları değişmedi, yalnız gösterim.
 *  Sözlükte olmayan kod gizlenmez: olduğu gibi yazılır (yeni bir kod geldiğinde veri kaybolmasın). */
export const LISANS_ETIKET: Record<string, string> = { lisansli: "lisanslı", lisanssiz: "lisanssız", muaf: "lisans muafiyeti" };
export const DOGRULAMA_ETIKET: Record<string, string> = { beyan: "müşteri beyanı", belgeli: "belgeli", dogrulandi: "doğrulandı" };
export const KAYNAK_ETIKET: Record<string, string> = { kayit: "kayıt", beyan: "beyan", belge: "belge", goc: "veri taşıma", epias: "EPİAŞ" };

const etiket = (sozluk: Record<string, string>, kod: string): string => sozluk[kod] ?? kod;

/** ISO gün (`2021-06-30` ya da zaman damgasının ilk on hanesi) → `30.06.2021`; saat dilimi hesabı yok, gün kaymaz. Tanınmayan metin aynen döner. */
export function gunTr(iso: string): string {
  const e = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return e ? `${e[3]}.${e[2]}.${e[1]}` : iso;
}

export interface KunyeGosterim { lisans_durumu: string | null; devreye_alma_tarihi: string | null; dogrulama: string | null; kaynak: string | null }

/** Hücrenin parçaları, sırayla: lisans durumu · devreye alma günü · doğrulama (kaynak). Kaynak, doğrulamayla aynı KODU taşıyorsa yinelenmez. */
export function kunyeParcalari(k: KunyeGosterim): string[] {
  return [
    k.lisans_durumu ? etiket(LISANS_ETIKET, k.lisans_durumu) : null,
    k.devreye_alma_tarihi ? `devreye ${gunTr(k.devreye_alma_tarihi)}` : null,
    k.dogrulama ? `${etiket(DOGRULAMA_ETIKET, k.dogrulama)}${k.kaynak && k.kaynak !== k.dogrulama ? ` (${etiket(KAYNAK_ETIKET, k.kaynak)})` : ""}` : null,
  ].filter((p): p is string => Boolean(p));
}
