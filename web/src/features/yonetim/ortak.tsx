import type { ReactNode } from "react";
import { zamanTr } from "../../api/yonetim";
import { sayiTr } from "../sayfalar/parcalar";
import { OzetOlcut } from "../../ui/Ozet";
export { KotaRozet } from "../sayfalar/parcalar";   // v2.609 (F6-D): kota rozeti müşteri ve platformda tek parça
export { BantHucre, Bildirim, Bos, DurumBandi, DurumHucre, GeriBag, Hata } from "./bant";   // saf rapor parçaları (Node'da çizilip sınanır)

/** Platform sayfalarının ortak parçaları (Solargis PDF standardı, 26.12.2026). Görünüş: features/yonetim/platform.css + shell/rapor.css.
 *  Hüküm ve sözcük uçtan ya da sözlükten gelir; buradaki parçalar yalnız çizer. Veriye ve istemciye bağlı olmayan parçalar bant.tsx'te durur. */

/** 25.10 denetim tablo turu (O1/O3) — platform tablolarının ortak zaman hücresi: tek tipografi (gövde ailesi, tabular; platform.css .zaman). */
export function Zaman({ s, sar }: { s: string | null | undefined; sar?: boolean }) {
  return <span className={sar ? "zaman zaman--sar" : "zaman"}>{zamanTr(s)}</span>;   // sar: dar hücrede tarih/saat iki satıra kırılabilir
}

/** 26.10 Faz 5 — kullanım/limit rozeti (UYARI kipi, zorlama yok): limit null → «sınırsız» soluk; ≥ %100 «aşıldı»; ≥ %80 uyarı; altı sakin. */
export function LimitRozet({ kullanim, limit }: { kullanim: number; limit: number | null | undefined }) {
  if (limit == null) return <span className="soluk" title="plan sınırsız">{sayiTr(kullanim)}</span>;
  const oran = limit === 0 ? (kullanim > 0 ? 2 : 0) : kullanim / limit;
  const sinif = oran >= 1 ? "rozet-uyari" : oran >= 0.8 ? "rozet-uyari plat-rozet-sari" : "rozet-notr";
  return <span className={`rozet ${sinif}`} title={oran >= 1 ? "plan limiti aşıldı (uyarı; kısıt yok)" : `plan limiti ${sayiTr(limit)}`}>{sayiTr(kullanim)} / {sayiTr(limit)}{oran >= 1 && " aşıldı"}</span>;
}

/** Özet ölçütü (Sistem özeti): eski ölçüt kartıyla aynı girdiler (etiket, değer, birim, alt, ton); rapor dilinde özet bandı hücresi çizer.
 *  `ton="uyari"` hücrenin tepesinde 3 px dikkat çizgisidir: dolgu ve renkli sayı yok; durum, değerin kendisinde ve alt satırda yazılıdır. */
export function Olcut({ etiket, deger, birim, alt, ton }: { etiket: string; deger: string; birim?: string; alt?: ReactNode; ton?: "uyari" }) {
  return <OzetOlcut etiket={etiket} deger={deger} birim={birim} ton={ton === "uyari" ? "dikkat" : undefined} alt={alt} />;
}
