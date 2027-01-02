/** P6 6.10 — saklanan portföy sonuçlarının sayaçları (yalnız yönetici). Kuruluş verisi, anahtar içeriği ya da saklanan sonuç gösterilmez. */
import { p6 } from "../../../../api/p6";
import { Bolum, Hucre, Yuzey } from "../ortak";
import { Kap } from "./ortak";
import { useP6 } from "./kanca";

const AD: Record<string, string> = { isabet: "Saklanandan dönen", iska: "Yeniden hesaplanan", atlandi: "Saklanmayan (kimlik eksik)", yazildi: "Saklanan" };

export function SistemDurumu() {
  const [yuk, yenile] = useP6(() => p6.olcek(), []);
  return (
    <Bolum baslik="Sistem durumu" alt="Saklanan portföy sonuçlarının sayaçları" id="p6-sistem" sag={<button type="button" className="dugme" onClick={yenile}>Yenile</button>}>
      <Kap yuk={yuk} ad="Sistem durumu">{(o) => <Yuzey><Hucre>
        <dl className="pf-kunye">{Object.entries(o.onbellek.sayac).map(([k, v]) => <span key={k} style={{ display: "contents" }}><dt>{AD[k] ?? k}</dt><dd>{v}</dd></span>)}
          <dt>Saklanan kayıt</dt><dd>{o.onbellek.kayit} / {o.onbellek.azami_kayit}</dd><dt>Saklama süresi</dt><dd>{Math.round(o.onbellek.varsayilan_omur_sn / 60)} dakika</dd></dl>
        <p className="pf-not">{o.not}</p>
        <p className="pf-not">Sayaçlar bu sunucu sürecine aittir; kuruluşa özgü değildir ve sunucu yeniden başlayınca sıfırlanır.</p>
      </Hucre></Yuzey>}</Kap>
    </Bolum>);
}
