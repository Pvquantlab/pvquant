/** K2 Teal — «Nasıl okunur» açılır paneli (direktif §2.1, §5.5): künye, pencere/gece, damga, bugün ayrımı, geçmiş saat tahmini, bant ve
 *  gözlenen kapsama (tek taraflı iç bandı açıklar), Σ saatlik P50, AC. Gizli içerik: açılınca yazılır. */
import { enerji, guc, saat, type Birim } from "./saf/bicim";
import type { BugunAyrimi } from "./saf/bugunAyrimi";
import type { Kapsama } from "./saf/kapsama";
import type { Pencere } from "./saf/pencere";
import type { Veri } from "./saf/veriHazirla";
import { yuzde } from "./saf/bicim";
import { acEksende } from "./saf/olcek";

type Props = { v: Veri; pencere: Pencere; B: BugunAyrimi | null; K: Kapsama; b: Birim; tz: string; yayinMs: number | null; modEtiketi: string | null; gunluk: boolean };

export function NasilOkunur({ v, pencere, B, K, b, tz, yayinMs, modEtiketi, gunluk }: Props) {
  const pb = String(pencere.bas).padStart(2, "0"), pe = String(pencere.bit).padStart(2, "0");
  return <div className="k2-nasil" id="k2-nasil">
    <ul>
      <li><b>Künye:</b> {modEtiketi ? `Mod ${modEtiketi}` : "tahmin modu bilinmiyor"} · {yayinMs != null ? `yayın ${saat(yayinMs, tz)}` : "yayın zamanı bilinmiyor"} · {v.acKw != null ? `AC ${guc(v.acKw, b, 0)}` : "AC sınırı tanımlı değil"} · şimdi {saat(v.simdi, tz)}.</li>
      {gunluk
        ? <><li><b>Her sütun bir yerel takvim günü.</b> Gelecek günlerde sütun yüksekliği saatlik P50 tahminlerinin TOPLAMIDIR (Σ saatlik P50); bu günlük medyan ya da «beklenen değer» değildir. Geçmiş günlerde sütun ölçülen enerji, gri çizgi o gün için yayımlanmış Σ P50. Bugün: düz kısım ölçülen, taramalı kısım kalan saatlerin Σ P50'si.</li>
          <li><b>Belirsizlik:</b> saatlik P10–P90 toplamları günlük kantil değildir (tam bağımlılık varsayan üst sınır yaklaşımı); bu yüzden sütunlarda çizilmez, Tablo ve okumada «Σ saatlik» etiketiyle verilir.</li>
          <li><b>Kısmi gün (*)</b> pencerenin 24 saatini kapsamayan gündür; toplamı tam günle kıyaslanmaz. Yalnız gece kırpığından oluşan uç günler çizilmez (gerçek sıfır tahmin günü çizilir). Metrikler yalnız tam gelecek günlerden hesaplanır.</li></>
        : <li><b>Her panel bir yerel gün.</b> Ortak y ölçeği ({b.guc}) ve ortak saat ölçeği; x ekseni yalnız gündüz penceresi {pb}:00–{pe}:00. <b>Gece gösterilmiyor</b> (// kesik işareti); veriyle denetlendi: pencere dışındaki {pencere.gizliSaat} saatin {pencere.sifirDisi ? `${pencere.sifirDisi} tanesinde değer var (veri hatası kaydedildi)` : "tamamında tahmin ve ölçüm 0"}. Panel içindeki açık alan doğuş öncesi / batış sonrası; tabandaki kısa tikler doğuş ve batış. {b.guc} değerleri ve AC etiketi her satırın ilk panelinde.</li>}
      {!gunluk && <li><b>Damga aralık başıdır.</b> Her basamak o saatin ortalama gücüdür: «13:00» = [13:00, 14:00). Değerler yumuşatılmaz, ara değer yok.</li>}
      {!gunluk && B && <li><b>Bugün ayrımı:</b> ölçülen enerji {enerji(B.olculenKwh, b)} ({saat(B.olcBas, tz)}–{saat(B.olcBit, tz)}, {B.olcSaat} sa) ve kalan tahmin Σ P50 {enerji(B.kalanKwh, b)} ({saat(B.kalanBas, tz)}–24:00, devam eden saat dahil) ayrı yazılır. Toplamları {enerji(B.birlesikKwh, b)} yalnız <b>gün sonu tahminidir (ölçülen + kalan), gerçekleşen değildir</b>.</li>}
      {!gunluk && <li><b>Geçmiş saatlerde kesikli gri çizgi</b> o saat için yayımlanmış tahmindir; gelecek saatler güncel koşudur{yayinMs != null ? ` (yayın ${saat(yayinMs, tz)})` : ""}; güncel koşu geçmişe uzatılmaz.</li>}
      {!gunluk && <li><b>Bant ve kalibrasyon:</b> açık dış bant P10–P90, koyu iç bant P25–P75 — <b>nominal</b> kantiller. Bu pencerede gözlenen kapsama (geçmiş gündüz saatleri): P10–P90 {K.dis.n ? `${yuzde(K.dis.oran)} (${K.dis.icinde}/${K.dis.n}; nominal %80)` : "hesaplanamadı"}, P25–P75 {K.ic.n ? `${yuzde(K.ic.oran)} (${K.ic.icinde}/${K.ic.n}; nominal %50)` : "hesaplanamadı"}.
        {K.tekTaraf > 0 ? ` Gündüz saatlerinin ${K.tekTaraf}/${K.gunduzN}'inde P25 = P50; iç bant orada tek taraflı görünür — bu veridir, düzeltilmez.` : ""} Bant genişliği gösterim için değiştirilmez. Kantil sırası bozuk saat: {v.sorun.bozukSira}.</li>}
      {gunluk && <li><b>Metrikler</b> yalnız tam (24 saatlik) gelecek günlerden hesaplanır (tarih aralığı ve gün sayısı başlıkta); bugün, geçmiş ve kısmi günler toplama girmez. «Tahmin toplamı» Σ saatlik P50 tahminlerinin toplamıdır; günlük medyan ya da beklenen değer değildir.</li>}
      {!gunluk && <li><b>Σ saatlik P50</b> günlük toplamdır, günlük medyan değildir; saatlik P10/P90 toplanıp «günlük P10–P90» diye sunulmaz.</li>}
      {!gunluk && v.acKw != null && <li><b>AC {guc(v.acKw, b, 0)}</b> {acEksende(v.acKw, v.seriTepesiKw) ? "kesik çizgi" : "bu pencerede eksenin üstünde kalır (üretim sınırın yarısının altında): çizgi çizilmez, değer üst köşede yazılır"}; P90 AC'yi aşarsa kırpılmaz, okumada not düşülür. <b>Doğrulama</b> anahtarı geçmiş panellerin altında ölçülen − P50 şeridini açar (bant: P10−P50…P90−P50).</li>}
      {gunluk && <li><b>Üç ayrı durum:</b> gerçek sıfır tahmin (tam gün) tabanda kobalt tik + «0»; eksik veri «veri yok» / «ölçüm yok» metni; kısmi gün kesikli çerçeve + «*» (ölçülen kısmi sütun taramalı).</li>}
    </ul>
  </div>;
}
