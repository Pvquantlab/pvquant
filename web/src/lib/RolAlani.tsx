import type { ReactNode } from "react";
import { IZLEYICI_NOTU } from "./rol";

/** YH-033: yazma kontrollerini izleyicide pasifleştiren sarmalayıcı. Mevcut kalıp (Santralim, Veri ve Saha Bağlantısı): `fieldset.rol-alan`
 *  içindeki bütün girdiler ve düğmeler tarayıcı tarafından devre dışı kalır; altında tek satır not durur. Yazabilen kullanıcıda
 *  çıktı aynıdır (kenarlıksız, dolgusuz fieldset), not çizilmez. */
export function RolAlani({ yazabilir, children, not = IZLEYICI_NOTU }: { yazabilir: boolean; children: ReactNode; not?: string }) {
  return (
    <>
      <fieldset className="rol-alan" disabled={!yazabilir}>{children}</fieldset>
      {!yazabilir && <p className="form-not rol-notu">{not}</p>}
    </>
  );
}
