import { useState } from "react";
import { api, giris } from "../../api/client";
import { BandImza } from "../sayfalar/BandImza";
import { Ok } from "../vitrin/Ikon";
import { BANT_UFKU_GUN } from "../vitrin/ufuk";
import { OturumCercevesi } from "./OturumCercevesi";

/** Giriş ekranı (01.01.2027 Solargis katmanı): vitrinin açık yüzü. Sağda form, solda bej tanıtım paneli; dar ekranda form önce gelir.
 *  Kimlik doğrulama akışı (parola, iki adım, parola sıfırlama isteği) değişmedi; alanlar artık bir <form> içinde, Enter gönderir. */
export function Giris({ onGiris }: { onGiris: () => void }) {
  const [email, setEmail] = useState("");
  const [sifre, setSifre] = useState("");
  const [hata, setHata] = useState<string | null>(null);
  const [bekliyor, setBekliyor] = useState(false);
  // v2.335: "parolamı unuttum" kipi — aynı form alanı, iki görünüm
  const [unuttum, setUnuttum] = useState(false);
  const [istekGitti, setIstekGitti] = useState(false);
  const [postaAcik, setPostaAcik] = useState(true);   // v2.339: sunucu mektup atabiliyor mu
  // v2.338: iki adımlı doğrulama — parola geçince kod alanı açılır
  const [ikiAdim, setIkiAdim] = useState(false);
  const [kod, setKod] = useState("");

  async function sifirlamaIste() {
    setHata(null); setBekliyor(true);
    const r = await api.parolaSifirlaIstek(email);
    setPostaAcik(r.postaAcik);
    setBekliyor(false); setIstekGitti(true);   // yanıt her durumda aynı — hesap varlığı sızdırılmaz
  }

  async function gonder() {
    setHata(null); setBekliyor(true);
    try {
      const r = await giris(email, sifre, ikiAdim ? kod : undefined);
      // 16.10 hız turu 4: başarıda düğme «bekliyor»da kalır — panel parçaları inerken bu ekran yerinde durur
      // (App geçişi); önceden düğme yeniden açılıp ekran boşalıyordu.
      if (r === "ok") { onGiris(); return; }
      if (r === "iki_adim") { setIkiAdim(true); setHata(null); }   // kod alanını aç
      else setHata(ikiAdim
        ? "Doğrulama kodu hatalı; uygulamadaki 6 haneyi ya da bir kurtarma kodunu girin."
        : "E-posta ya da parola hatalı.");
    } catch {
      setHata("Sunucuya ulaşılamadı. Bağlantınızı kontrol edip yeniden deneyin.");
    }
    setBekliyor(false);
  }

  const zincir = [
    ["GHI", "küresel ışınım"], ["POA", "panel düzlemi"],
    ["T°", "hücre sıcaklığı"], ["kW", "AC güç"],
  ];

  return (
    <OturumCercevesi>
      <main className="oturum__form-alan">
        <div className="oturum__form-kutu">
          <h1 className="vt-h2 vt-h2--ince">{unuttum ? "Parola sıfırlama" : "Oturum açın"}</h1>
          <p className="vt-orta">
            {unuttum
              ? "E-postanızı yazın; kayıtlıysa sıfırlama bağlantısı gönderilir."
              : "Hesabınızla devam edin."}
          </p>
          <form className="vt-form" noValidate
                onSubmit={(e) => { e.preventDefault(); if (!bekliyor) void (unuttum ? sifirlamaIste() : gonder()); }}>
            <div className="vt-form__alanlar">
              <label className="vt-etiket">E-posta
                <input className="vt-girdi" type="email" name="eposta" value={email} autoComplete="username"
                       autoCapitalize="none" spellCheck={false}
                       onChange={(e) => setEmail(e.target.value)} placeholder="ad@sirket.com" />
              </label>
              {!unuttum && (
                <label className="vt-etiket">Parola
                  <input className="vt-girdi" type="password" name="parola" value={sifre} autoComplete="current-password"
                         disabled={ikiAdim}
                         onChange={(e) => setSifre(e.target.value)} placeholder="••••••••" />
                </label>
              )}
              {ikiAdim && (
                <div>
                  <label className="vt-etiket">Doğrulama kodu
                    <input className="vt-girdi" name="kod" inputMode="numeric" autoComplete="one-time-code" spellCheck={false}
                           value={kod} autoFocus aria-describedby="oturum-kod-yardim"
                           onChange={(e) => setKod(e.target.value)} placeholder="6 haneli kod" />
                  </label>
                  <p className="vt-dipnot oturum__yardim" id="oturum-kod-yardim">
                    Authenticator uygulamanızdaki 6 haneli kodu girin. Telefonunuz
                    yoksa bir kurtarma kodu da kullanabilirsiniz.
                  </p>
                </div>
              )}
            </div>
            {hata && <p role="alert" className="vt-uyari">{hata}</p>}
            {unuttum && istekGitti && (
              postaAcik ? (
                <p className="vt-basari oturum__bilgi" role="status">
                  Bu adrese kayıtlı bir hesap varsa sıfırlama bağlantısı gönderildi;
                  gelen kutunuzu kontrol edin. Bağlantı 30 dakika geçerlidir.
                </p>
              ) : (
                /* v2.339: sunucuda e-posta yapılandırılmamış — "gönderildi" DEMEYİZ */
                <p role="alert" className="vt-uyari">
                  Bu sunucuda e-posta gönderimi yapılandırılmamış, bu yüzden
                  sıfırlama bağlantısı iletilemiyor. Lütfen hesap yöneticinizle
                  iletişime geçin.
                </p>
              )
            )}
            <button type="submit" className="vt-dugme vt-dugme--ana vt-dugme--buyuk oturum__gonder" disabled={bekliyor}>
              {bekliyor ? "Denetleniyor…" : unuttum ? "Bağlantı gönder"
                : ikiAdim ? "Doğrula ve gir" : "Giriş yap"}</button>
          </form>
          <button type="button" className="vt-metin-bag oturum__bag"
            onClick={() => {
              setHata(null); setIstekGitti(false); setKod("");
              if (ikiAdim) setIkiAdim(false);          // 2FA'dan parola adımına dön
              else setUnuttum(!unuttum);
            }}>
            {unuttum || ikiAdim ? "← Girişe dön" : "Parolamı unuttum"}</button>
          <p className="vt-dipnot oturum__not">
            Verinizin sahibi sizsiniz. Veritabanı düzeyinde yalıtılmış tutulur, izniniz
            olmadan paylaşılmaz; dilediğiniz an dışa aktarabilirsiniz. Hesap kapatmada
            silme talebi saklama ve denetim ilkeleri çerçevesinde işlenir.
          </p>
          {/* MKT01 (24.12.2026): hesabı olmayan ziyaretçi için çıkış — başvuru formu ve veri güvenliği çerçevesi (tam sayfa
              bağlantıları: giriş ekranı adres değil durumdur, vitrin ve /yontem ayrı yüklenir) */}
          <p className="oturum__yollar">
            <a className="vt-ok-bag" href="/#basla">Pilot ve demo talebi<Ok /></a>
            <a className="vt-ok-bag" href="/yontem#kvkk">Veri güvenliği ve KVKK<Ok /></a>
          </p>
        </div>
      </main>

      {/* Tanıtım paneli. 01.01.2027 doğruluk düzeltmesi (vitrin dil araştırması): ayar koşulsuz anlatılmaz («veriniz güncel kaldıkça …
          denenir»), aralık yalnız ilk günler içindir, santralleri birlikte kapsayan işlemler canlıda açık olmadığı için anılmaz. */}
      <aside className="oturum__tanitim" aria-labelledby="oturum-tanitim-baslik">
        <div className="oturum__tanitim-ic">
          <h2 className="oturum__baslik" id="oturum-tanitim-baslik">
            Santralinizin<br /><span className="vt-h1__vurgu">kendi fiziği</span>
          </h2>
          <p className="vt-orta">
            Tahmin; panel eğimi ve yönü, kurulu güç, inverter sınırı ve kayıplarla başlar.
            SCADA ya da sayaç veriniz güncel kaldıkça her ay santralinize özel yeni bir ayar denenir.
            İlk {BANT_UFKU_GUN} gün için her saate bir alt, bir üst değer verilir; gerçekleşen üretim
            geldikçe tahminle karşılaştırılır.
          </p>

          <ol className="oturum__zincir" aria-label="Işınımdan güce hesap adımları">
            {zincir.map(([k, a]) => (
              <li key={k} className="oturum__halka">
                <span className="oturum__halka-ad">{k}</span>
                <span className="oturum__halka-aciklama">{a}</span>
              </li>
            ))}
          </ol>

          {/* v2.290: imza motifi — grafik anayasası (mavi = tahmin, amber = gerçekleşen) giriş ekranından itibaren tek çizimdir */}
          <figure className="oturum__pano">
            <BandImza yukseklik={120} />
            <figcaption>
              <ul className="oturum__lejant" role="list">
                <li><i className="oturum__iz" aria-hidden="true" />Tahmin</li>
                <li><i className="oturum__iz oturum__iz--aralik" aria-hidden="true" />Kötümser–iyimser aralık (P10–P90)</li>
                <li><i className="oturum__iz oturum__iz--gercek" aria-hidden="true" />Gerçekleşen üretim</li>
              </ul>
              <p className="oturum__temsil">Temsili eğridir; gerçek santral verisi değildir.</p>
            </figcaption>
          </figure>
        </div>
      </aside>
    </OturumCercevesi>
  );
}
