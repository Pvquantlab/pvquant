import { KVKK_AYDINLATMA } from "./kurumsal";

/** KVKK aydınlatma metni yuvası (/yontem#kvkk). Metin kurumsal.ts'te KVKK_AYDINLATMA'ya girildiğinde başlıklı bölümler olarak
 *  çizilir. Girilmemişken HİÇBİR ŞEY çizilmez: uydurma hukuki metin ya da «yakında» türü yer tutucu basılmaz; sayfadaki teknik
 *  ilkeler (yontem-metni.ts KVKK) bu yuvadan bağımsızdır. */
export function KvkkAydinlatma() {
  const metin = KVKK_AYDINLATMA;
  if (!metin) return null;
  return (
    <div className="vt-aydinlatma" id="kvkk-aydinlatma">
      <h3 className="vt-h3">KVKK aydınlatma metni</h3>
      <p className="vt-dipnot">Son güncelleme {metin.guncelleme}</p>
      {metin.bolumler.map((b) => (
        <section key={b.baslik} className="vt-aydinlatma__bolum">
          <h4 className="vt-h4">{b.baslik}</h4>
          {b.paragraflar.map((p) => <p key={p}>{p}</p>)}
        </section>
      ))}
    </div>
  );
}
