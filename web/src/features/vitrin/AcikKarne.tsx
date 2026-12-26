import type { Dogrulama } from "../../api/types";
import { Meta } from "../../lib/Meta";
import type { DogrulamaDurumu } from "./dogrulamaDurumu";
import { yuzdeTr, kisaTarihTr, ayTr } from "./bicim";
import { KISA_TANIMLAR, YONTEM_KAPANIS } from "./yontem-metni";
import { ReferansEgri } from "./ReferansEgri";
import { CAGRI } from "./eylem";

/** Açık karne — sayfadaki tek koyu bant (v2.384, spec §3.6 + V1 kilitli kart). 11.10 «Tek gök»: zemin
 *  bulutların üstünden çekilmiş gök (Pexels 6623685, dosya değiştirilmeden) + CSS lacivert örtü; güneş yayı çizimi kalktı. Açık: karne kutusu
 *  + aylık tablo. Kapalı: yayın koşulu kutusu, dört metrik tanımı kartın içinde (tek kaynak: yontem-metni).
 *  Hata: kilitli kartla aynı (13.10). Yöntem paragrafı yalnız açık durumda (kilitli kartta tanımlar zaten var — yinelenmez). */
export function AcikKarne({ durum }: { durum: DogrulamaDurumu }) {
  return (
    <section className="vt-bolum vt-bolum--gece vt-bolum--karne-bulut" id="karne" aria-labelledby="vt-karne-baslik" data-canlan="">
      <div className="vt-kap">
        {/* 13.10: örnek gün grafiği hero'dan buraya — tahmin/gerçekleşen karşılaştırması bu bölümün konusu;
            jua kalıbı: solda başlık, sağda ürün kartı; kilitli/açık karne altta tam genişlik */}
        <div className="vt-karne-ust">
          <div className="vt-bolum-bas">
            <p className="vt-eyebrow">Doğruluk</p>
            <h2 className="vt-h2" id="vt-karne-baslik"><span className="vt-h2__soluk">Sözümüze değil,</span> karneye bakın.</h2>
            <p className="vt-giris">Her gece günün tahmini gerçekleşen üretimle karşılaştırılır. Sonuç gizlenmez, düzeltilmez; panelde gün gün birikir.</p>
          </div>
          <div className="vt-karne-pencere">
            <ReferansEgri veri={null} />
          </div>
        </div>
        {durum.tur === "acik" && <KarneKutusu veri={durum.veri} />}
        {/* 13.10: hata durumu da kilitli kartı gösterir — vitrin zayıf durum cümlesi taşımaz (KanitSeridi ile aynı karar);
            kapı cümlesi her iki durumda da doğru, uç yeniden erişilince sayılar kendiliğinden gelir */}
        {(durum.tur === "kapali" || durum.tur === "hata") && <KilitliKarne />}
        {durum.tur === "acik" && (
          <p className="vt-yontem">
            {KISA_TANIMLAR.map(([ad, tanim]) => <span key={ad}><b>{ad}</b>: {tanim} </span>)}
            {YONTEM_KAPANIS}
          </p>
        )}
        <div className="vt-eylemler vt-karne__son">
          <a className="vt-dugme vt-dugme--gece vt-dugme--ok" href="#basla">{CAGRI}</a>
          <a className="vt-bag" href="/yontem">Yöntemin tamamı</a>
        </div>
        <p className="vt-kunye vt-karne__ilkeler">Geçmiş sonuç değiştirilmez; yenisi eklenir. Veriniz sizindir: veritabanı düzeyinde yalıtılır, izniniz olmadan paylaşılmaz ve dilediğiniz an dışa aktarılır.</p>
      </div>
    </section>
  );
}

/** Kapalı durumun kartı: yayın koşulu solda, dört metrik tanımı sağda. MKT01 (24.12.2026): boş kilit simgesi kalktı.
 *  İlerleme göstergesi (X / 30 sınav günü) BİLEREK yok: GET /v1/dogrulama kapalı durumda yalnız {durum: "kapali"} döner,
 *  gün sayısı alanı taşımaz (services/dogrulama_service.ozet) — sayı uydurulmaz; uç bu alanı verirse gösterge buraya eklenir.
 *  Tanımlar yontem-metni.ts'ten — vt-yontem paragrafı bu durumda çizilmez ki metin yinelenmesin. */
function KilitliKarne() {
  return (
    <div className="vt-karne">
      <div className="vt-karne__bas">
        <h3 className="vt-h3">Açık karne — Referans santral, 10 MW üzeri, İç Anadolu</h3>
        <span className="vt-kunye"><Meta items={["Yayın koşulu: en az 30 sınav günü", "Tahmin ufku: 0–24 saat"]} /></span>
      </div>
      <div className="vt-kilitli">
        <div className="vt-kilitli__sol">
          <p className="vt-kilitli__ust">Yayın koşulu</p>
          <p className="vt-kilitli__baslik">Açık karne, en az 30 sınav günü biriken referans santral için yayımlanır.</p>
          <p className="vt-kilitli__cumle">Koşul sağlandığında dört değer (PVQuant, basit yöntem, sıkı referans, bant kapsaması) ve aylık tablo bu alanda görünür; koşul sağlanmadan değer gösterilmez. Kendi santralinizin karnesi panelde ilk gece sınavından itibaren birikir.</p>
        </div>
        <dl className="vt-kilitli__tanimlar">
          {KISA_TANIMLAR.map(([ad, tanim]) => (
            <div key={ad} className="vt-kilitli__tanim"><dt>{ad}</dt><dd>{tanim}</dd></div>
          ))}
        </dl>
      </div>
      <p className="vt-kunye vt-kilitli__kapanis"><Meta items={[YONTEM_KAPANIS, "GET /v1/dogrulama"]} /></p>
    </div>
  );
}

function KarneKutusu({ veri }: { veri: Dogrulama }) {
  const degerler = [
    { ad: "PVQuant", deger: yuzdeTr(veri.wmape_pct), alt: "saatlik ortalama sapma", referans: false },
    { ad: "Basit yöntem", deger: yuzdeTr(veri.naif_wmape_pct), alt: "dünü tekrarlar", referans: true },
    { ad: "Sıkı referans", deger: yuzdeTr(veri.siki_referans_wmape_pct), alt: "iklim beklentisi + süreklilik", referans: true },
    { ad: "Bant kapsaması", deger: yuzdeTr(veri.bant_kapsama_pct), alt: `hedef ${yuzdeTr(veri.bant_hedef_pct)}`, referans: false },
  ];
  const aylar = veri.aylar ?? [];
  return (
    <div className="vt-karne">
      <div className="vt-karne__bas">
        <h3 className="vt-h3">Açık karne — {veri.santral_etiketi ?? "Referans santral"}</h3>
        <span className="vt-kunye"><Meta items={[`${veri.pencere_gun ?? "—"} sınav günü`, `güncelleme ${kisaTarihTr(veri.son_gun)}`]} /></span>
      </div>
      <dl className="vt-karne__degerler">
        {degerler.map((d) => (
          <div key={d.ad} className={d.referans ? "vt-karne__deger vt-karne__deger--referans" : "vt-karne__deger"}>
            <dt>{d.ad}</dt>
            <dd className="vt-karne__sayi">{d.deger}</dd>
            <dd className="vt-karne__alt">{d.alt}</dd>
          </div>
        ))}
      </dl>
      {aylar.length > 0 && (
        <table className="vt-karne__tablo">
          <thead>
            <tr><th scope="col">Ay</th><th scope="col">Sınav günü</th><th scope="col">PVQuant</th><th scope="col">Basit yöntem</th><th scope="col">Bant kapsaması</th></tr>
          </thead>
          <tbody>
            {aylar.map((a) => (
              <tr key={a.ay}>
                <th scope="row">{ayTr(a.ay)}</th>
                <td>{a.gun.toLocaleString("tr-TR")}</td>
                <td>{yuzdeTr(a.wmape_pct)}</td>
                <td>{yuzdeTr(a.naif_wmape_pct)}</td>
                <td>{yuzdeTr(a.bant_kapsama_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="vt-kunye vt-karne__not">{veri.not ? `${veri.not} ` : ""}Sapma yüzdeleri gün içinde üretime ağırlıklıdır, günler ortalanır — küçük olan iyidir.</p>
    </div>
  );
}
