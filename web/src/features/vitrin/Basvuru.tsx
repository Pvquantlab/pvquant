import { useEffect, useState } from "react";
import { api } from "../../api/client";
import { CAGRI } from "./eylem";
import { ROLLER, olcekCoz } from "./basvuruAlan";
import { Onay } from "./Ikon";
import { kapsamCoz, kapsamEtiketleri, type Kapsam } from "./paket";

/** Başvuru: beyaz zeminde dar form sütunu, sağda bej kartta «Başvurduğunuzda» listesi (yeni vaat taşımaz). Uç
 *  /v1/vitrin/basvuru; dört alan (kurumsal e-posta, kuruluş adı, rol, santral sayısı / toplam MW).
 *  Fiyatlandırma sayfasından gelen seçim adresle taşınır («#basla?paket=program&api=1»; paket.ts): seçim varsa formun
 *  üstünde tek bilgi satırı çıkar («Temizle» ile kalkar) ve gönderime eklenir; yoksa form ve gövde aynıdır. */
const BASVURUNCA: readonly string[] = [
  "Hesabınızı biz açarız; sahada donanım kurulmaz",
  "Piyasa sistemlerindeki kurum şifreniz istenmez",
  "Başvuru için veri yüklemeniz gerekmez",
  "Hesap açılınca tahmin ilk geceden üretilir; doğruluk sonuçları üretim verisi geldikçe birikir",
  "Verinizi dilediğiniz an dışa aktarırsınız",
];

export function Basvuru() {
  return (
    <section className="vt-bolum" id="basla" aria-labelledby="vt-basla-baslik">
      <div className="vt-kap">
        <div className="vt-basvuru">
          <div className="vt-basvuru__form">
            <h2 className="vt-h2 vt-h2--ince" id="vt-basla-baslik">Pilot ve demo talep edin.</h2>
            <p className="vt-orta">Kurumsal e-postanızı ve santral bilginizi yazın, size e-postayla dönelim. Pilot kapsamını birlikte belirler, hesabınızı biz açarız; tahmin ilk geceden üretilir. Toplayıcı ve dengeden sorumlu grup (DSG) için santralleri birlikte kapsayan işlemler canlı panelde açık değildir; santraller tek tek izlenir.</p>
            <BasvuruFormu />
          </div>
          <aside className="vt-basvuru__yan" aria-labelledby="vt-basvurunca">
            <h3 className="vt-kart__ad" id="vt-basvurunca">Başvurduğunuzda</h3>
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
  const [kapsam, setKapsam] = useState<Kapsam>(() => (typeof window === "undefined" ? {} : kapsamCoz(window.location.hash, window.location.search)));
  useEffect(() => {
    // sayfa içinde yeni bir seçimle gelinirse (adres değişti) satır güncellenir; seçim taşımayan çapa mevcut seçimi silmez
    const oku = () => { const k = kapsamCoz(window.location.hash); if (kapsamEtiketleri(k).length > 0) setKapsam(k); };
    window.addEventListener("hashchange", oku);
    return () => window.removeEventListener("hashchange", oku);
  }, []);
  const secili = kapsamEtiketleri(kapsam);
  const temizle = () => {
    setKapsam({});
    const p = new URLSearchParams(window.location.search);
    for (const a of ["paket", "tur", "api"]) p.delete(a);
    const sorgu = p.toString();
    window.history.replaceState(null, "", `${window.location.pathname}${sorgu ? `?${sorgu}` : ""}#basla`);
  };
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
          ...(secili.length > 0 ? { paket: kapsam.paket, santral_turu: kapsam.tur, api_ihtiyaci: kapsam.api, kaynak: "fiyatlandirma" } : {}),
          ...(web ? { web } : {}) } as Parameters<typeof api.vitrinBasvuru>[0]);
        setTeyit(!!r.teyit);
        setDurum(r.tamam ? "tamam" : (r.neden ?? "Gönderilemedi — yeniden deneyin."));
      })();
    }}>
      {secili.length > 0 && (
        <p className="vt-secili">
          <span className="vt-secili__ad">Seçili kapsam</span>
          <span className="vt-secili__deger">{secili.join(" · ")}</span>
          <button type="button" className="vt-secili__temizle" onClick={temizle}>Temizle</button>
        </p>
      )}
      <div className="vt-form__alanlar">
        <label className="vt-etiket">Kurumsal e-posta *
          <input className="vt-girdi" type="email" name="eposta" required autoComplete="email" spellCheck={false}
            value={eposta} onChange={(e) => setEposta(e.target.value)} />
        </label>
        <label className="vt-etiket">Kuruluş adı
          <input className="vt-girdi" name="kurulus" maxLength={80} autoComplete="organization"
            value={kurulus} onChange={(e) => setKurulus(e.target.value)} />
        </label>
        {/* üç seçenek: yerel açılır liste yerine basılı düğme grubu (sayfanın yazı tipiyle çizilir). İsteğe bağlı: seçili düğme yeniden basılınca boşalır */}
        <div className="vt-etiket" role="group" aria-labelledby="vt-rol-ad"><span id="vt-rol-ad">Rol</span>
          <div className="vt-rol">
            {ROLLER.map(([kod, ad]) => (
              <button key={kod} type="button" className="vt-secim__ad" aria-pressed={rol === kod}
                onClick={() => setRol(rol === kod ? "" : kod)}>{ad}</button>
            ))}
          </div>
        </div>
        <label className="vt-etiket">Santral sayısı / Toplam MW
          <input className="vt-girdi" name="olcek" maxLength={40} inputMode="text" autoComplete="off" placeholder="3 santral, 12 MW"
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
