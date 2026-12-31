import { useState } from "react";
import { api } from "../../api/client";
import { OturumCercevesi } from "./OturumCercevesi";

/** /parola-yenile?jeton=… — sıfırlama e-postasındaki bağlantının indiği sayfa
 *  (v2.335). Giriş ekranının çerçevesini ve form dilini kullanır (01.01.2027 Solargis katmanı); jeton adresten
 *  okunur ve görünmez. Başarıda tek çıkış: girişe dönüş bağlantısı. */
export function ParolaYenile() {
  const jeton = new URLSearchParams(window.location.search).get("jeton") ?? "";
  const [p1, setP1] = useState("");
  const [p2, setP2] = useState("");
  const [durum, setDurum] = useState<"bos" | "gidiyor" | "tamam" | string>("bos");

  async function gonder() {
    if (p1.length < 10) { setDurum("Parola en az 10 karakter olmalı."); return; }
    if (p1 !== p2) { setDurum("Parolalar birbirini tutmuyor."); return; }
    setDurum("gidiyor");
    const r = await api.parolaSifirla(jeton, p1);
    setDurum(r.tamam ? "tamam"
      : (r.neden ?? "Bağlantı geçersiz ya da süresi dolmuş."));
  }

  return (
    <OturumCercevesi tek>
      <main className="oturum__form-alan">
        <div className="oturum__form-kutu">
          <h1 className="vt-h2 vt-h2--ince">Yeni parola belirleyin</h1>
          {durum === "tamam" ? (
            <>
              <p className="vt-orta">
                Parolanız güncellendi. Yeni parolanızla oturum açabilirsiniz.
              </p>
              <a className="vt-dugme vt-dugme--ana vt-dugme--buyuk oturum__gonder" href="/">Girişe dön</a>
            </>
          ) : !jeton ? (
            <p className="vt-orta">
              Bu sayfa, e-postayla gönderilen sıfırlama bağlantısıyla açılır.
              Bağlantınız yoksa giriş ekranındaki "Parolamı unuttum"
              adımını kullanın.
            </p>
          ) : (
            <>
              <p className="vt-orta">
                En az 10 karakter.
              </p>
              <form className="vt-form" noValidate
                    onSubmit={(e) => { e.preventDefault(); if (durum !== "gidiyor") void gonder(); }}>
                <div className="vt-form__alanlar">
                  <label className="vt-etiket">Yeni parola
                    <input className="vt-girdi" type="password" name="parola" value={p1}
                      autoComplete="new-password"
                      onChange={(e) => setP1(e.target.value)} placeholder="••••••••••" />
                  </label>
                  <label className="vt-etiket">Yeni parola (tekrar)
                    <input className="vt-girdi" type="password" name="parola-tekrar" value={p2}
                      autoComplete="new-password"
                      onChange={(e) => setP2(e.target.value)} placeholder="••••••••••" />
                  </label>
                </div>
                {durum !== "bos" && durum !== "gidiyor" && (
                  <p role="alert" className="vt-uyari">{durum}</p>
                )}
                <button type="submit" className="vt-dugme vt-dugme--ana vt-dugme--buyuk oturum__gonder"
                  disabled={durum === "gidiyor"}>
                  {durum === "gidiyor" ? "Kaydediliyor…" : "Parolayı güncelle"}
                </button>
              </form>
            </>
          )}
        </div>
      </main>
    </OturumCercevesi>
  );
}
