import type { ReactNode } from "react";
import { GunesLogo } from "../vitrin/GunesLogo";
import "./oturum.css";

/** Müşteri girişi ve parola yenilemenin ortak çerçevesi (01.01.2027): vitrinin üst çubuğuyla aynı bej şerit ve aynı logo,
 *  altında gövde. Kök .vt sınıfını taşır: jetonlar, yazı tipi ve form kuralları vitrin.css'ten okunur (ana pakette hazır). */
export function OturumCercevesi({ tek = false, children }: { tek?: boolean; children: ReactNode }) {
  return (
    <div className={tek ? "vt oturum oturum--tek" : "vt oturum"}>
      <header className="oturum__ust">
        <div className="vt-kap oturum__ust-ic">
          <a className="vt-logo" href="/" aria-label="PVQuant ana sayfa"><GunesLogo />PVQuant</a>
        </div>
      </header>
      <div className="oturum__govde">{children}</div>
    </div>
  );
}
