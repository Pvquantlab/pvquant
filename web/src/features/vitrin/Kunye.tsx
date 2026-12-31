import { KUNYE, MARKA, kunyeSatirlari, telifYili, type KunyeAlani } from "./kurumsal";

/** Altbilgi künyesi: telif satırı + kurumsal künye yuvası. Veri kurumsal.ts'ten; yuva boşken yalnız «© yıl marka» çizilir —
 *  uydurma unvan, adres ya da iletişim bilgisi ve yer tutucu cümle yok. Dolu alanlar etiket–değer satırı olarak gelir;
 *  e-posta ve telefon tıklanabilir bağlantıdır. Telif yılı kurumsal.ts › telifYili'ndan (taban yıl, sonrasında çizim anındaki yıl; yıl dönünce elle güncelleme gerekmez);
 *  altbilgi derlemede HTML'e dökülen kabukta yer almaz, yıl derleme anında donmaz. */
const bag = (alan: KunyeAlani, deger: string) =>
  alan === "eposta" ? `mailto:${deger}` : alan === "telefon" ? `tel:${deger.replace(/[^\d+]/g, "")}` : null;

export function Kunye() {
  const satirlar = kunyeSatirlari();
  return (
    <div className="vt-kunye" id="kunye">
      <span className="vt-kunye__telif">© {telifYili()} {KUNYE.unvan?.trim() || MARKA}</span>
      {satirlar.length > 0 && (
        <dl className="vt-kunye__liste">
          {satirlar.map(([alan, etiket, deger]) => {
            const hedef = bag(alan, deger);
            return (
              <div key={alan} className="vt-kunye__satir">
                <dt>{etiket}</dt>
                <dd>{hedef ? <a href={hedef}>{deger}</a> : deger}</dd>
              </div>
            );
          })}
        </dl>
      )}
    </div>
  );
}
