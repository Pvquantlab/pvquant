/** Risk ve program alanı («Yarının programını revize etmeli miyim?»): bildirim süresi şeridi (tek birincil düğme), yarın beklentisi + üç yöntemli aralık, aralık güvenilirliği,
 *  saat saat grafik, program senaryoları (TL yalnız üç şart birlikte sağlanınca; aksi neden + Doğruluk bağlantısı), bağımlılık haritası. Yazmaz, bildirmez (FD-15). */
import type { PortfoyProgramT } from "../../../api/types";
import { FD14_NOT, aralikEtiketi, gunKisa, isaretliMwh, kalanSure, mwh0, saatKisa, tercihMetni, tlYokNedeni, yuzde, type TurSinifi } from "../../../lib/portfoyMetin";
import { yuzdeTr } from "../../../lib/bicim";
import { sayiTr } from "../parcalar";
import { TL_KAPALI_NOTU } from "../../../lib/rol";   // R4 (kalan izleyici TL yüzeyleri)
import { AlanIskeleti, Bolum, Bos, Etiket, Hap, Hata, Hucre, Yuzey, sol, type Yuk } from "./ortak";
import { AralikKarsilastirma } from "./grafik/AralikKarsilastirma";
import { SaatlikProgram } from "./grafik/SaatlikProgram";
import { SenaryoNoktalari } from "./grafik/SenaryoNoktalari";
import { BagimlilikHaritasi } from "./grafik/BagimlilikHaritasi";

const ISKELET = [{ baslik: "Bildirim süresi", satir: 2 }, { baslik: "Yarının beklentisi", satir: 5 }, { baslik: "Saatlik görünüm", satir: 6 }, { baslik: "Revizyon kararı", satir: 4 }];
const kgupBaglantisi = (portfoyId: string, kod: string, plantId: string | null) => `#kgup${plantId ? `/${plantId}` : ""}?portfoy=${encodeURIComponent(portfoyId)}&senaryo=${encodeURIComponent(kod)}`;

export function RiskProgram({ p, tur, portfoyId, senaryo, onSenaryo, santralSayisi, tl = true }: {
  /** R4: maliyet senaryoları (TL) gösterilir mi (üst bileşen `lib/rol.tlGorur` ile verir); izleyicide senaryo grafiği ve maliyet sıralaması çizilmez. */ tl?: boolean; p: Yuk<PortfoyProgramT>; tur: TurSinifi; portfoyId: string; senaryo: string; onSenaryo: (k: string) => void; santralSayisi: number | null }) {
  if (p === undefined) return <AlanIskeleti santral={santralSayisi} bolumler={ISKELET} />;
  if (p === null) return <Hata baslik="Risk ve program alanı alınamadı" metin="Bağlantı kurulamadı ya da yanıt gelmedi; sayfayı yenileyin." />;
  if (p.durum !== "ok" || !p.beklenti || !p.guven || !p.kesim) return <Yuzey><Bos baslik={p.durum === "uye_yok" ? "Yarın için geçerli üye yok" : "Yarın için tahmin yok"} rol="status"><p>{p.not ?? "Program kuralıyla yayımlanmış tahmin olmadığından beklenti ve senaryo hesaplanamadı."}</p></Bos></Yuzey>;
  const b = p.beklenti, g = p.guven, k = p.kesim; const dogru = g.acik; const sen = p.senaryolar ?? null;
  const secili = sen?.find((x) => x.kod === senaryo) ?? sen?.[0] ?? null;
  const ar = aralikEtiketi(dogru ? "dogrulandi" : g.sinav_saatlik || g.sinav_gunluk ? "dogrulanmadi" : "yetersiz_veri");
  const bag = b.araliklar_mwh.bagimlilikli, bgs = b.araliklar_mwh.bagimsiz;
  const genislik = bag.p10 != null && bag.p90 != null && bgs.p10 != null && bgs.p90 != null ? bag.p90 - bag.p10 - (bgs.p90 - bgs.p10) : null;
  const fark = b.fark_mwh, farkPct = fark != null && b.taslak_mwh ? (Math.abs(fark) / b.taslak_mwh) * 100 : null;
  const senaryoSaatlik = secili && secili.kod !== "taslak" && p.secenek_programlari?.[secili.kod] ? (p.saatlik ?? []).map((_, i) => { let t = 0; let var_ = false; for (const v of Object.values(p.secenek_programlari![secili.kod])) { const x = v[i]; if (x != null) { t += x; var_ = true; } } return var_ ? t : null; }) : null;
  const gunAd = gunKisa(k.hedef_gun, true);
  const kgupHref = kgupBaglantisi(portfoyId, secili?.kod ?? "taslak", secili?.santral[0]?.plant_id ?? null);
  const ok = (v: boolean) => (v ? "sağlandı" : "sağlanmadı");
  return (
    <div className="pf-akis">
      <Bolum baslik="Bildirim süresi" id="pf-kesim">
        <Yuzey><div className="pf-kesim" role="status">
          <span className={`pf-sure${!k.gecti && k.kalan_dk < 180 ? " yakin" : ""}`}>{kalanSure(k.kalan_dk, k.gecti)}</span>
          <span className="pf-aciklama">{k.gecti ? <>{gunAd} teslimi için KGÜP bildirimi {saatKisa(k.son)}'da kapandı. {tur === "toplayici" ? "Gün içi düzeltmeyi toplayıcı yapar; PVQuant güncel tahmini toplayıcı dosyası olarak hazırlar." : "Gün içi düzeltme santral bazında, KGÜP sayfasından yapılır."}</>
            : <>{gunAd} teslimi için KGÜP bildirimine kalan süre; bildirim {saatKisa(k.son)}'da kapanır. {tur === "toplayici" ? "Bu santrallerin KGÜP'ünü toplayıcı bildirir." : "PVQuant program bildirmez: seçtiğiniz senaryo KGÜP sayfasında santral bazında taslak olarak açılır."}{dogru ? "" : " Aralık doğrulanmadığı için senaryo yok; KGÜP sayfası mevcut taslakla açılır."}</>}</span>
          <a className={`dugme${dogru && !k.gecti ? " dugme-ana" : ""}`} href={kgupHref}>{dogru && !k.gecti ? "Seçili senaryoyu KGÜP'te aç" : "KGÜP sayfasını aç"}</a>
        </div></Yuzey>
      </Bolum>
      <Bolum baslik="Yarının beklentisi" alt="bağımlılıkla birleştirilmiş aralık" id="pf-beklenti">
        <Yuzey izgara>
          <Hucre span={7}>
            <Etiket>Yarın, {gunAd}, portföy üretim beklentisi</Etiket>
            <p className="pf-deger">{b.p50_mwh == null ? <span className="pf-deger-yok">Hesaplanmadı</span> : <>{mwh0(b.p50_mwh)}<small>MWh</small></>}</p>
            <div className="pf-nitelik-satir"><Hap sinif={ar.sinif}>{ar.ad}</Hap><span>{p.kural_ad ?? "program kuralı"}, {sayiTr(p.santral ?? 0)} santral{p.tahmin_yok?.length ? `; tahmini olmayan: ${p.tahmin_yok.join(", ")}` : ""}</span></div>
            {b.taslak_mwh != null && fark != null && (Math.abs(farkPct ?? fark) < 0.05 ? <p className="pf-cumle">Taslak program <b>{mwh0(b.taslak_mwh)} MWh</b>, yeni tahminle aynı.</p>
              : <p className="pf-cumle">Taslak program <b>{mwh0(b.taslak_mwh)} MWh</b>; yeni tahmin bunun <b>{farkPct != null ? yuzde(farkPct) : isaretliMwh(fark)} {fark < 0 ? "altında" : "üstünde"}</b>.</p>)}
            <AralikKarsilastirma beklenti={b} id="pf-aralik" />
          </Hucre>
          <Hucre span={5}>
            <Etiket>Aralık ne kadar güvenilir?</Etiket>
            <div className="pf-kpi2">{g.sinav_gunluk?.pct != null ? yuzdeTr(g.sinav_gunluk.pct, 1) : "—"}<small>günlük</small> {g.sinav_saatlik?.pct != null ? yuzdeTr(g.sinav_saatlik.pct, 1) : "—"}<small>saatlik</small></div>
            <div className="pf-kpi-alt">{g.sinav_gunluk?.gun ? `Son ${sayiTr(g.sinav_gunluk.gun)} günde gerçekleşen portföy üretimi %10–%90 aralığının içinde kaldı; hedef %80.` : g.sinav_gunluk ? "Aralık sınavı için yeterli ortak geçmiş yok; gece hesabı yeterli gün birikince sınar." : "Aralık sınavı henüz yok; gece hesabı ilk sınavı yapar."}</div>
            <dl className="pf-kunye">
              <dt>Sınanan aralık</dt><dd>{g.kosul.kural_ufuk ? "Kullanılan aralıkla aynı" : <span className="eksi">Uyuşmuyor</span>}<span className="pf-not">{g.kural_ad}, {sayiTr(g.ufuk_gun)} gün ileri</span></dd>
              <dt>Santraller arası bağımlılık</dt><dd>{g.ort_rho == null ? "—" : `${sayiTr(g.ort_rho, 2)} ortalama`}<span className="pf-not">{g.rho_n_gun ? `son ${sayiTr(g.rho_n_gun)} günün gün öncesi hatalarından` : "yeterli ortak gün yok"}</span></dd>
              <dt>Neden bağımsız sayılmaz</dt><dd>{genislik == null ? "—" : `Aralık ${mwh0(genislik)} MWh daha geniş`}<span className="pf-not">bağımsız varsayım riski olduğundan küçük gösterirdi</span></dd>
              <dt>Maliyet gösterimi</dt><dd>{dogru ? "Açık; maliyet senaryoları gösterilir" : "Kapalı; maliyet senaryoları gösterilmez"}<span className="pf-not">üç şart: aynı yayın kuralı ve ufuk {ok(g.kosul.kural_ufuk)}; saatlik aralık sınavı {ok(g.kosul.saatlik)}; günlük toplam sınavı {ok(g.kosul.gunluk)}</span></dd>
            </dl>
          </Hucre>
        </Yuzey>
      </Bolum>
      <Bolum baslik="Saatlik görünüm" alt="portföy toplamı, MWh" id="pf-saatlik">
        <Yuzey><Hucre>
          <SaatlikProgram saatlik={p.saatlik ?? []} dogru={dogru} senaryo={senaryoSaatlik} senaryoAd={secili?.ad} id="pf-saatlik-g" />
          {!dogru && <p className="pf-not">Aralık doğrulanmadığı için bant yalnız çerçeve olarak çizildi; riskli saatleri yaklaşık kabul edin.</p>}
          {p.fiyat?.etiket && <p className="pf-not">Fiyat: {String(p.fiyat.etiket)}.</p>}
        </Hucre></Yuzey>
      </Bolum>
      <Bolum baslik="Revizyon kararı" alt="karar sizindir; PVQuant piyasaya teklif vermez" id="pf-revizyon">
        {!tl ? <Yuzey><Bos baslik="Maliyet senaryoları gösterilmiyor" rol="status"><p>{TL_KAPALI_NOTU}</p></Bos></Yuzey>
        : dogru && sen && sen.length > 0 && secili ? <Yuzey><Hucre>
          <div className="pf-ic-bas"><h3>Program senaryoları</h3><span className="pf-alt">yarın beklenen dengesizlik ve KGÜP sapma maliyeti, {tur === "dsg" ? "DSG kuralıyla" : tur === "toplayici" ? "toplayıcı düzeyinde" : "santral bazında"}</span></div>
          <SenaryoNoktalari senaryolar={sen} secili={secili.kod} onSec={onSenaryo} enDusuk={p.tercih?.en_dusuk ?? null} id="pf-senaryo" />
          <p className="pf-not">{tercihMetni(p.tercih)} {p.tercih?.metin?.includes("vaadi") ? "" : FD14_NOT}</p>
          <details className="pf-ayrinti"><summary>Seçili senaryonun santral dağılımı<span className="pf-not">KGÜP santral bazında bildirilir</span><span className="pf-sag">{secili.ad}</span></summary>
            <div className="pf-ic"><div className="grafik-kaydir tablo-sabit"><table className="veri sayisal pf-tablo yigin"><thead><tr><th style={sol}>Santral</th><th>Taslak (MWh)</th><th>Senaryo (MWh)</th><th>Fark (MWh)</th><th>Değişen saat</th><th aria-hidden="true" /></tr></thead>
              <tbody>{secili.santral.map((s) => <tr key={s.ad}><td style={sol}><b style={{ fontWeight: 600 }}>{s.ad}</b></td><td data-etiket="Taslak">{sayiTr(s.taslak_mwh, 1)}</td><td data-etiket="Senaryo">{sayiTr(s.senaryo_mwh, 1)}</td><td data-etiket="Fark" className={s.senaryo_mwh - s.taslak_mwh < 0 ? "eksi" : undefined}>{isaretliMwh(s.senaryo_mwh - s.taslak_mwh, 1)}</td><td data-etiket="Değişen saat">{sayiTr(s.degisen_saat)}</td>
                <td>{s.degisen_saat > 0 && s.plant_id ? <a className="dugme" href={kgupBaglantisi(portfoyId, secili.kod, s.plant_id)}>KGÜP'te taslak olarak aç</a> : <span className="soluk">değişiklik yok</span>}</td></tr>)}</tbody></table></div></div></details>
        </Hucre></Yuzey>
        : <Yuzey><Bos baslik="Maliyet senaryoları gösterilmiyor" rol="status">
          <p>{tlYokNedeni(g.neden ?? p.meta?.tl_yok_nedeni)} Aralık güvenilir değilken TL tahmini yanıltıcı olur; üretim grafiği bilgi amaçlı kalır.</p>
          <a className="dugme" href="#dogruluk">Tahmin doğruluğunu incele</a></Bos></Yuzey>}
      </Bolum>
      <Bolum baslik="Yöntem" id="pf-yontem">
        <Yuzey><details className="pf-ayrinti"><summary>Santraller arası bağımlılık<span className="pf-not">son günlerin gün öncesi hatalarından tahmin edilir</span></summary>
          <div className="pf-ic">
            <BagimlilikHaritasi santraller={p.rho?.santraller ?? []} matris={p.rho?.matris ?? null} ortRho={g.ort_rho} id="pf-rho" />
            <p className="pf-not">Koyu hücre, iki santralin aynı yönde sapma eğilimini gösterir. Santraller birlikte saparsa portföy riski santral sayısıyla sanıldığı kadar azalmaz; aralık bu yüzden bağımsız varsayımdan geniştir.</p>
          </div></details></Yuzey>
      </Bolum>
    </div>);
}
