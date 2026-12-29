import { useState } from "react";
import { api } from "../../api/client";
import { CAGRI } from "./eylem";
import { ROLLER, olcekCoz } from "./basvuruAlan";
import { Onay } from "./Ikon";

/** Başvuru (29.12.2026 Solargis katmanı): referansın form bloğu — beyaz zeminde dar form sütunu (etiket üstte, tam genişlik
 *  girdi, ince çerçeve), sağda bej kartta «Başvurunca» listesi. Uç, bal küpü, alanlar ve durumlar değişmedi:
 *  /v1/vitrin/basvuru; dört alan (kurumsal e-posta, kuruluş adı, rol, santral sayısı / toplam MW); yeni alanlar isteğe bağlıdır.
 *  Liste yeni vaat taşımaz: beş madde de sayfada zaten yazılıdır (SSS, «Neden PVQuant», form notu). */
const BASVURUNCA: readonly string[] = [
  "Hesabınızı biz kurarız; sahada donanım kurulmaz",
  "Piyasa sistemlerindeki kurum şifreniz istenmez",
  "Başvuru için veri yüklemeniz gerekmez",
  "Tahmin ilk geceden üretilir; doğruluk sonuçlarınız panelde birikir",
  "Verinizi dilediğiniz an dışa aktarırsınız",
];

export function Basvuru() {
  return (
    <section className="vt-bolum" id="basla" aria-labelledby="vt-basla-baslik">
      <div className="vt-kap">
        <div className="vt-basvuru">
          <div className="vt-basvuru__form">
            <h2 className="vt-h2 vt-h2--ince" id="vt-basla-baslik">Pilot ve demo talep edin.</h2>
            <p className="vt-orta">Kurumsal e-postanızı ve santral bilginizi bırakın; hesabınızı biz kuralım, tahmin ilk geceden üretilsin. Teklif kurulu güce (MW) göre hazırlanır; başvurunuza e-postayla döneriz.</p>
            <BasvuruFormu />
          </div>
          <aside className="vt-basvuru__yan" aria-labelledby="vt-basvurunca">
            <h3 className="vt-kart__ad" id="vt-basvurunca">Başvurunca</h3>
            <ul className="vt-onay" role="list">{BASVURUNCA.map((m) => <li key={m}><Onay />{m}</li>)}</ul>
          </aside>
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
  const [teyit, setTeyit] = useState(false);     // onay e-postası gitti mi
  if (durum === "tamam") {
    return (
      <div className="vt-basari" role="status">
        {teyit
          ? "Talebiniz alındı; onay e-postası adresinize gönderildi. "
          : "Talebiniz alındı; ekibimiz kurumsal e-posta adresinize dönecek. "}
        Pilot kapsamını birlikte belirledikten sonra hesabınız açılır ve tahmin ilk geceden üretilir.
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
          <input className="vt-girdi" name="olcek" maxLength={40} inputMode="text" autoComplete="off" placeholder="1 / 4,5…"
            value={olcek} onChange={(e) => setOlcek(e.target.value)} />
        </label>
      </div>
      {/* bal küpü: ekran okuyucudan ve gözden gizli, botlar doldurur */}
      <input className="vt-bal" tabIndex={-1} aria-hidden="true" autoComplete="off" placeholder="web"
        value={web} onChange={(e) => setWeb(e.target.value)} />
      <button type="submit" className="vt-dugme vt-dugme--ana vt-dugme--buyuk vt-form__gonder" disabled={durum === "gidiyor"}>
        {durum === "gidiyor" ? "Gönderiliyor…" : CAGRI}
      </button>
      {durum !== "bos" && durum !== "gidiyor" && <p className="vt-uyari" role="alert">{durum}</p>}
      <p className="vt-dipnot vt-form__not">Başvuru için veri yüklemeniz gerekmez; e-postanız yalnız dönüş için kullanılır. Veri işleme çerçevesi: <a className="vt-metin-bag" href="/yontem#kvkk">Veri güvenliği ve KVKK</a>.</p>
    </form>
  );
}
