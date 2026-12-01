/** v2.673 (01.12.2026) — üst şerit model etiketi: KALİBRASYON uygunluğu (özet `mode` = aktif kalibrasyon kaydının modu) ile
 *  SERVİS EDİLEN tahmin modu (tahmin yanıtı `mode`) AYRI yazılır. Servis modu yalnız aynı santralın geçerli ve taze tahmin
 *  yanıtından alınır; kalibrasyon modundan çıkarılmaz, müşteri aktivasyonu sabitlenmez. Eksik/bayat/bilinmeyen değerler açıkça yazılır.
 *  Saf modül: DOM/ağ yok (test edilebilir). Görünür metinde iç terim yok («koşu» yerine «tahmin»). */
export type ModHarfi = "A" | "B" | "C";
export type ServisBilgisi = { plant_id: string | null; mod: ModHarfi | null; kosu_zamani: string } | null | undefined;

export const KALIB_METNI: Record<ModHarfi | "yok", string> = {
  A: "kalibrasyon A (fiziksel model)",
  B: "kalibrasyon B (kalibre fizik)",
  C: "kalibrasyon C'ye uygun (hibrit)",
  yok: "kalibrasyon yok",
};
export const SERVIS_METNI: Record<ModHarfi, string> = { A: "fiziksel model (kalibrasyonsuz)", B: "kalibre fizik", C: "hibrit" };
export const TAZE_SAAT = 36;   // tahmin bundan eskiyse «eski» etiketiyle yazılır (günlük yayın + gün içi tazeleme ≤ 24 sa)

const harf = (m: unknown): ModHarfi | null => (m === "A" || m === "B" || m === "C" ? m : null);

/** Dizi: [kalibrasyon ifadesi, (servis ifadesi), («Mod C servis edilmiyor»)]. */
export function modEtiketi(kalibMod: unknown, servis: ServisBilgisi, plantId: string | null | undefined, simdiMs: number): string[] {
  const k = harf(kalibMod);
  const out: string[] = [KALIB_METNI[k ?? "yok"]];
  if (!servis || !plantId || servis.plant_id !== plantId) return out;   // bu santral için tahmin yanıtı yok → iddia yok
  const t = Date.parse(servis.kosu_zamani);
  if (!Number.isFinite(t)) return out;   // zaman damgası bilinmiyor → iddia yok
  const yasSaat = (simdiMs - t) / 3_600_000;
  if (yasSaat < -1) return out;   // gelecekten damga: geçersiz
  const sm = harf(servis.mod);
  const eski = yasSaat > TAZE_SAAT ? ` (eski: ${Math.round(yasSaat / 24)} gün önce)` : "";
  out.push(sm ? `servis edilen tahmin: Mod ${sm} · ${SERVIS_METNI[sm]}${eski}` : `servis edilen tahmin: mod bilinmiyor${eski}`);
  if (k === "C" && sm && sm !== "C") out.push("Mod C servis edilmiyor");
  return out;
}
