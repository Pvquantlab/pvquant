/** YH-013 (27.12.2026): santral kimliği → sınıf işareti. Kaynak panel santral listesi (`/v1/plants` → `sinif`, sunucu sözlüğü); Portföy tablosu gibi
 *  yalnız kimlik taşıyan satırlar rozetini buradan alır. Liste gelmezse boş: rozet çizilmez (uydurulmaz). */
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { SinifBilgi } from "./santralSinifi";

export function useSantralSiniflari(): Record<string, SinifBilgi | null | undefined> {
  const [m, setM] = useState<Record<string, SinifBilgi | null | undefined>>({});
  useEffect(() => { let acik = true; api.santraller().then((l) => { if (acik) setM(Object.fromEntries(l.map((s) => [s.id, s.sinif]))); }).catch(() => {}); return () => { acik = false; }; }, []);
  return m;
}
