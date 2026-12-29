import { KUNYE, MARKA, TELIF_YILI, kunyeSatirlari, type KunyeAlani } from "./kurumsal";

/** Altbilgi künyesi: telif satırı + kurumsal künye yuvası. Veri kurumsal.ts'ten; yuva boşken yalnız «© yıl marka» çizilir —
 *  uydurma unvan, adres ya da iletişim bilgisi ve yer tutucu cümle yok. Dolu alanlar etiket–değer satırı olarak gelir;
 *  e-posta ve telefon tıklanabilir bağlantıdır. */
const bag = (alan: KunyeAlani, deger: string) =>
  alan === "eposta" ? `mailto:${deger}` : alan === "telefon" ? `tel:${deger.replace(/[^\d+]/g, "")}` : null;

export function Kunye() {
  const satirlar = kunyeSatirlari();
  return (
    <div className="vt-kunye" id="kunye">
      <span className="vt-kunye__telif">© {TELIF_YILI} {KUNYE.unvan?.trim() || MARKA}</span>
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
