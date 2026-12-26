import { useState } from "react";
import { api } from "../../api/client";

import { CAGRI } from "./eylem";
import { ROLLER, olcekCoz } from "./basvuruAlan";

/** Başvuru (v2.328 formu; v2.384'te yalnız görünüm değişti — uç, bal küpü ve durumlar aynı).
 *  MKT01 (24.12.2026): form toplayıcı, DSG ve santral sahibi başvurusuna uyarlandı — dört alan (kurumsal e-posta, kuruluş adı,
 *  rol, santral sayısı / toplam MW), masaüstünde 2×2 ızgara, mobilde tek sütun. Uç aynı (/v1/vitrin/basvuru); yeni alanlar
 *  isteğe bağlıdır ve eski gövde (eposta, santral_adi, kurulu_guc_kwp) geçerli kalır. Zemin: nötr buz bant (bulut fotoğrafı ve
 *  krem örtü kalktı). Görünür e-posta adresi yok; dönüş formdan. */
export function Basvuru() {
  return (
    <section className="vt-bolum vt-bolum--bant vt-bolum--basvuru" id="basla" aria-labelledby="vt-basla-baslik" data-canlan="">
      <div className="vt-kap">
        <div className="vt-basla-yer">
          <div>
            <p className="vt-eyebrow">Başvuru</p>
            <h2 className="vt-h2" id="vt-basla-baslik">Pilot ve demo talep edin.</h2>
            <p className="vt-giris vt-basla__giris">Kurumsal e-postanızı ve yapınızı bırakın; hesabınızı biz kuralım, doğruluk karnesi ilk günden birikmeye başlasın. Teklif tek santralde kurulu güce (MW), portföyde santral sayısına ve toplayıcı ya da DSG yapısına göre hazırlanır; başvurunuza e-postayla döneriz.</p>
          </div>
          <div className="vt-form-kart"><BasvuruFormu /></div>
        </div>
      </div>
    </section>
  );
}

function BasvuruFormu() {
  const [eposta, setEposta] = useState("");
  const [kurulus, setKurulus] = useState("");
  const [rol, setRol] = useState("");
  const [olcek, setOlcek] = useState("");
  const [web, setWeb] = useState("");            // bal küpü — görünmez
  const [durum, setDurum] = useState<"bos" | "gidiyor" | "tamam" | string>("bos");
  const [teyit, setTeyit] = useState(false);     // v2.334: onay e-postası gitti mi
  if (durum === "tamam") {
    return (
      <div className="vt-basari" role="status">
        {teyit
          ? "Talebiniz alındı; onay e-postası adresinize gönderildi. "
          : "Talebiniz alındı; ekibimiz kurumsal e-posta adresinize dönecek. "}
        Pilot kapsamını birlikte belirledikten sonra hesabınız açılır ve ilk gece sınavıyla karne birikmeye başlar.
      </div>
    );
  }
  return (
    <form className="vt-form" onSubmit={(e) => {
      e.preventDefault();
      if (durum === "gidiyor") return;
      setDurum("gidiyor");
      const { santral, mw } = olcekCoz(olcek);
      void (async () => {
        const r = await api.vitrinBasvuru({ eposta,
          kurulus_adi: kurulus.trim() || undefined, rol: rol || undefined, santral_sayisi: santral,
          kurulu_guc_kwp: mw === undefined ? undefined : mw * 1000,   // MW → kWp
          ...(web ? { web } : {}) } as Parameters<typeof api.vitrinBasvuru>[0]);
        setTeyit(!!r.teyit);
        setDurum(r.tamam ? "tamam" : (r.neden ?? "Gönderilemedi — yeniden deneyin."));
      })();
    }}>
      <div className="vt-form__alanlar">
        <label className="vt-etiket">Kurumsal e-posta *
          <input className="vt-girdi" type="email" name="eposta" required autoComplete="email" spellCheck={false}
            value={eposta} onChange={(e) => setEposta(e.target.value)} />
        </label>
        <label className="vt-etiket">Kuruluş adı
          <input className="vt-girdi" name="kurulus" maxLength={80} autoComplete="organization"
            value={kurulus} onChange={(e) => setKurulus(e.target.value)} />
        </label>
        <label className="vt-etiket">Rol
          <select className="vt-girdi vt-girdi--secim" name="rol" value={rol} onChange={(e) => setRol(e.target.value)}>
            <option value="">Seçin</option>
            {ROLLER.map(([kod, ad]) => <option key={kod} value={kod}>{ad}</option>)}
          </select>
        </label>
        <label className="vt-etiket">Santral sayısı / Toplam MW
          <input className="vt-girdi" name="olcek" maxLength={40} inputMode="text" autoComplete="off" placeholder="12 / 48,5…"
            value={olcek} onChange={(e) => setOlcek(e.target.value)} />
        </label>
      </div>
      {/* bal küpü: ekran okuyucudan ve gözden gizli, botlar doldurur */}
      <input className="vt-bal" tabIndex={-1} aria-hidden="true" autoComplete="off" placeholder="web"
        value={web} onChange={(e) => setWeb(e.target.value)} />
      <button type="submit" className="vt-dugme vt-dugme--dolu vt-form__gonder" disabled={durum === "gidiyor"}>
        {durum === "gidiyor" ? "Gönderiliyor…" : CAGRI}
      </button>
      {durum !== "bos" && durum !== "gidiyor" && <p className="vt-uyari" role="alert">{durum}</p>}
      <p className="vt-kunye vt-form__not">Başvuru için veri yüklemeniz gerekmez; e-postanız yalnız dönüş için kullanılır. Veri işleme çerçevesi: <a className="vt-bag vt-bag--metin" href="/yontem#kvkk">Veri güvenliği ve KVKK</a>.</p>
    </form>
  );
}
