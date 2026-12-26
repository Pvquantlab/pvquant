/** Netleşme ve maliyet alanı («Kim neyi öder, netleşme ne getirdi?»): DSG/toplayıcı — dönem dengesizlik maliyeti + bakış satırları + netleşmenin kaynağı; dağılım tablosu
 *  (anahtar segmenti, sözleşme anahtarı işaretli, nitelik hapı, fark çubuğu); kanıt katlanırları. Analitik portföyde açıklayıcı boş durum (API bakislar null). */
import type { PortfoyNetlesmeT } from "../../../api/types";
import { KURAL_BELIRSIZ_AD, VARSAYIMSAL_AD, anahtarAd, mwh0, tlIsaretli, tlTam, type TurSinifi } from "../../../lib/portfoyMetin";
import { esikGosterimi, esikKaynagi, yuzdeTr, type EsikDilimi } from "../../../lib/bicim";
import { ON_HESAP_ETIKETI, onHesapSeridi } from "../../../lib/onHesap";
import { sayiTr } from "../parcalar";
import { AlanIskeleti, Bolum, Bos, Etiket, FinansHapi, Hap, Hata, Hucre, Notlar, Yuzey, sol, type Yuk } from "./ortak";
import { IraksakCubuk } from "./grafik/IraksakCubuk";

const ISKELET = [{ baslik: "Netleşme", satir: 5 }, { baslik: "Maliyet paylaşımı", satir: 5 }, { baslik: "Kanıt", satir: 2 }];
const ANAHTARLAR = ["sabit_pay", "sapma", "uretim", "esit"];

export function NetlesmeMaliyet({ n, tur, donemAd, anahtar, onAnahtar, santralSayisi }: { n: Yuk<PortfoyNetlesmeT>; tur: TurSinifi; donemAd: string; anahtar: string | null; onAnahtar: (a: string | null) => void; santralSayisi: number | null }) {
  if (n === undefined) return <AlanIskeleti santral={santralSayisi} bolumler={ISKELET} />;
  if (n === null) return <Hata baslik="Netleşme alanı alınamadı" metin="Bağlantı kurulamadı ya da yanıt gelmedi; sayfayı yenileyin." />;
  if (tur === "analitik" || n.bakislar === null && n.durum === "ok" && n.aciklama) return (
    <Bolum baslik="Netleşme ve maliyet" id="pf-netlesme"><Yuzey><Bos baslik="Analitik portföyde netleşme ve maliyet paylaşımı yoktur" rol="status">
      <p>{n.aciklama ?? "Bu portföy izleme amaçlıdır; dengesizlik her santralde tek başına uzlaştırılır."} Santrallerin tek başına tutarları Genel bakış'ta yan yanadır.</p></Bos></Yuzey></Bolum>);
  if (n.durum !== "ok" || !n.bakislar) return <Yuzey><Bos baslik="Netleşme hesaplanamadı" rol="status"><p>{n.not ?? "Bu dönem için netleşme sonucu yok."}</p></Bos></Yuzey>;
  const dsg = tur === "dsg"; const b = n.bakislar, sk = n.saat_kumesi, ky = n.kaynak, d = n.dagilim; const belirsiz = n.kural_durumu === "belirsiz_2027";
  const mx = Math.max(1, Math.abs(b.tek_basina_H_tl ?? 0), Math.abs(b.kural_H_tl ?? 0));
  const sozlesmeAnahtari = d?.sozlesme_anahtari ?? null; const secili = anahtar ?? d?.anahtar ?? sozlesmeAnahtari;
  const karsilastirma = secili != null && sozlesmeAnahtari != null && secili !== sozlesmeAnahtari;
  const varsayimsal = belirsiz || karsilastirma || !sozlesmeAnahtari || (d?.nitelik ?? "senaryo") === "senaryo" || (d?.etiket ?? "").toLocaleLowerCase("tr").includes("varsayım");
  const uyeler = d?.uyeler ?? []; const maksF = Math.max(1, ...uyeler.map((u) => Math.abs(u.fark_tl ?? 0)));
  const top = (f: (u: typeof uyeler[number]) => number | null) => { let t = 0; let var_ = false; for (const u of uyeler) { const v = f(u); if (v != null) { t += v; var_ = true; } } return var_ ? t : null; };
  const payT = top((u) => u.pay_pct);
  return (
    <div className="pf-akis">
      {belirsiz && <p className="pf-serit dikkat" role="note"><span className="pf-serit-ad">{KURAL_BELIRSIZ_AD}</span><span>{n.belirsiz_gerekce ?? "Ocak 2027 için dengesizlik formülü kurum teyidi bekliyor; tutarlar 2026 formülüyle hesaplandı, 2026 dönemleriyle aynı toplamda gösterilmez."}</span></p>}
      {n.on_hesap && <p className="pf-serit dikkat" role="note"><span className="pf-serit-ad">{ON_HESAP_ETIKETI}</span><span>{onHesapSeridi(n.on_hesap)}</span></p>}   {/* K-1: dönem 2027 saati içeriyor — tutarlar ve üye dağılımı ön hesap */}
      <Bolum baslik="Netleşme" alt={dsg ? "üç bakış: tek başına, grup içinde, sözleşmeye göre" : "tek başına ve toplayıcı düzeyinde"} id="pf-netlesme">
        <Yuzey izgara>
          <Hucre span={7}>
            <Etiket>{donemAd} dengesizlik maliyeti, {dsg ? "DSG kuralıyla" : "toplayıcı düzeyinde"}</Etiket>
            <p className="pf-deger">{b.portfoy_dengesizlik_tl == null ? <span className="pf-deger-yok">Hesaplanmadı</span> : <>{tlTam(b.portfoy_dengesizlik_tl)}<small>TL</small></>}</p>
            <div className="pf-nitelik-satir"><FinansHapi n={belirsiz ? "senaryo" : "hesaplanan"} />{belirsiz && <Hap sinif="dikkat">{KURAL_BELIRSIZ_AD}</Hap>}<span>{dsg ? "DSG faturası yüklenmedi; resmî tutarla karşılaştırılmadı" : "Toplayıcı mutabakatı yüklenmedi"}</span></div>
            <div>
              <div className="pf-perspektif tek"><span className="pf-ad">Tek başına<small>ortak saatlerde, her santral kendi sapmasıyla</small></span><span className="pf-cubuk" aria-hidden="true"><i style={{ width: `${(Math.abs(b.tek_basina_H_tl ?? 0) / mx) * 100}%` }} /></span><span className="pf-v">{tlTam(b.tek_basina_H_tl)} TL</span></div>
              <div className="pf-perspektif"><span className="pf-ad">{dsg ? "DSG içinde" : "Toplayıcı düzeyinde"}<small>ortak saatlerde, {dsg ? "eşik içi sapmalar grupta netleşir" : "portföy sapması tek birimde"}</small></span><span className="pf-cubuk" aria-hidden="true"><i style={{ width: `${(Math.abs(b.kural_H_tl ?? 0) / mx) * 100}%` }} /></span><span className="pf-v">{tlTam(b.kural_H_tl)} TL</span></div>
              <div className="pf-perspektif"><span className="pf-ad">Netleşme farkı<small>yalnız ortak saatler, kural yeniden hesabı</small></span><span /><span className="pf-v">{tlIsaretli(b.netlesme_farki_H_tl)} TL</span></div>
              {sk && sk.h_disi_saat > 0 && <div className="pf-perspektif"><span className="pf-ad">Ortak saat dışı<small>{sayiTr(sk.h_disi_saat)} saatte bir üyenin ölçümü yok; diğerleri tek başına sayıldı</small></span><span /><span className="pf-v">{tlTam(b.h_disi_tek_basina_tl)} TL</span></div>}
            </div>
            <p className="pf-not">Portföy tutarı = ortak saatlerdeki {dsg ? "DSG" : "toplayıcı"} tutarı + ortak saat dışındaki tek başına tutarlar.{sk ? ` Ortak saat kümesi ${sayiTr(sk.h_saat)} / ${sayiTr(sk.beklenen_saat)} saat.` : ""} Fark, EPİAŞ {dsg ? "faturasıyla" : "uzlaştırma bildirimiyle"} karşılaştırılmadan kesinleşmiş sayılmaz.</p>
          </Hucre>
          <Hucre span={5}>
            <Etiket>Netleşmenin kaynağı</Etiket>
            <dl className="pf-kunye">
              {dsg ? <>
                <dt>Üye eşiği</dt><dd>{esikGosterimi(ky?.esik, ky?.esik_dilimleri) ?? "tanımlı değil"}<span className="pf-not">{esikKaynagi(ky?.esik_kaynak, ky?.esik_dilimleri) ?? "eşik içi sapma grupta netleşir"}</span></dd>
                <dt>Eşiği aşan kısım</dt><dd>{tlTam(ky?.asim_tl)} TL<span className="pf-not">üyede kalır</span></dd>
                <dt>Grupta netleşen</dt><dd>{tlTam(ky?.grup_tl)} TL<span className="pf-not">sözleşme anahtarıyla paylaşılır</span></dd>
              </> : <>
                <dt>Dengeden sorumlu</dt><dd>Toplayıcı</dd>
                <dt>Netleşme birimi</dt><dd>Toplayıcı portföyü<span className="pf-not">EPİAŞ uzlaştırma bildirimiyle doğrulanacak</span></dd>
              </>}
              <dt>KGÜP sapma tutarı</dt><dd>{ky?.kupst_tl == null ? "—" : `${tlTam(ky.kupst_tl)} TL`}<span className="pf-not">{dsg ? "her santralde ayrı, dağıtıma girmez" : "toplayıcı öder, sözleşmeyle yansıtır"}</span></dd>
              <dt>Karşıt sapma</dt><dd>{mwh0(ky?.karsit_mwh)} MWh</dd>
              {ky?.dagitilamayan_tl != null && ky.dagitilamayan_tl !== 0 && <><dt>Dağıtılamayan</dt><dd>{tlTam(ky.dagitilamayan_tl)} TL<span className="pf-not">paydası sıfır olan anahtar; grup tutarında kalır</span></dd></>}
            </dl>
            <Notlar notlar={ky?.uyarilar ?? []} />
          </Hucre>
        </Yuzey>
      </Bolum>
      <Bolum baslik="Maliyet paylaşımı" id="pf-dagilim">
        <Yuzey><Hucre>
          <div className="pf-ic-bas" style={{ justifyContent: "space-between" }}>
            <span style={{ display: "flex", gap: 8, alignItems: "baseline", flexWrap: "wrap" }}><h3>{dsg ? "Üyelere dağılım" : "Santrallere yansıtma"}</h3>{n.on_hesap ? <Hap sinif="varsayim">{ON_HESAP_ETIKETI}</Hap> : varsayimsal ? <Hap sinif="varsayim">{VARSAYIMSAL_AD} maliyet dağılımı</Hap> : <Hap sinif="dogrulandi">Sözleşmeye dayalı dağılım</Hap>}</span>
            <span className="pf-segment" role="group" aria-label="Dağıtım anahtarı">{ANAHTARLAR.map((a) => <button key={a} type="button" aria-pressed={secili === a} onClick={() => onAnahtar(a === sozlesmeAnahtari ? null : a)}>{anahtarAd(a)}{a === sozlesmeAnahtari ? " (sözleşme)" : ""}</button>)}</span>
          </div>
          <p className="pf-not">{karsilastirma ? "Karşılaştırma görünümü: sözleşmede olmayan bir anahtarla yeniden dağıtım; kaydedilmez." : !sozlesmeAnahtari ? "Sözleşmede dağılım anahtarı yok; paylar varsayımdır, sonuç bağlayıcı sayılmaz." : belirsiz ? "2027 kuralı belirsiz; paylar varsayımdır." : d?.nedenler?.length ? d.nedenler.join(" ") : "Sözleşmedeki anahtar uygulanıyor; sözleşme ve bütün üyelikler doğrulandı."}</p>
          {uyeler.length === 0 ? <Bos baslik="Dağılım satırı yok"><p>{d?.durum && d.durum !== "ok" ? d.durum : "Bu dönemde dağıtılacak tutar bulunmadı."}</p></Bos> : <>
          <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal pf-tablo yigin">
            <thead><tr><th style={sol}>{dsg ? "Üye" : "Santral"}</th><th>Tek başına{belirsiz && <span className="hucre-alt">2027, kural belirsiz</span>}</th><th>Grup payı oranı</th><th>{dsg ? "Dağıtılan" : "Yansıtılan"}</th><th>Fark</th><th className="pf-mobil-gizle" aria-hidden="true" /><th>KGÜP sapma</th><th>{dsg ? "Yönetim ücreti" : "Hizmet bedeli"}</th></tr></thead>
            <tbody>{uyeler.map((u) => <tr key={u.santral}><td style={sol}><b style={{ fontWeight: 600 }}>{u.santral}</b>{u.durum !== "ok" && <span className="hucre-alt">{u.durum}</span>}</td><td data-etiket="Tek başına">{tlTam(u.tek_basina_tl)} TL</td><td data-etiket="Grup payı">{u.pay_pct == null ? "—" : yuzdeTr(u.pay_pct, 1)}</td><td data-etiket={dsg ? "Dağıtılan" : "Yansıtılan"}>{u.dagitilan_tl == null ? "hesaplanamadı" : `${tlTam(u.dagitilan_tl)} TL`}</td>
              <td data-etiket="Fark" className={(u.fark_tl ?? 0) < 0 ? "eksi" : undefined}>{u.fark_tl == null ? "—" : `${tlIsaretli(u.fark_tl)} TL`}</td><td className="pf-bar pf-mobil-gizle" data-gizle><IraksakCubuk v={u.fark_tl} maks={maksF} /></td><td data-etiket="KGÜP sapma">{tlTam(u.kupst_tl)} TL</td><td data-etiket="Ücret">{tlTam(u.ucret_tl)} TL</td></tr>)}
              <tr className="toplam"><td style={sol}>Toplam</td><td data-etiket="Tek başına">{tlTam(top((u) => u.tek_basina_tl))} TL</td><td data-etiket="Grup payı">{payT == null ? "—" : yuzdeTr(payT, 1)}</td><td data-etiket={dsg ? "Dağıtılan" : "Yansıtılan"}>{tlTam(top((u) => u.dagitilan_tl))} TL</td><td data-etiket="Fark">{tlIsaretli(top((u) => u.fark_tl))} TL</td><td className="pf-mobil-gizle" data-gizle /><td data-etiket="KGÜP sapma">{tlTam(top((u) => u.kupst_tl))} TL</td><td data-etiket="Ücret">{tlTam(top((u) => u.ucret_tl))} TL</td></tr>
            </tbody></table></div>
          <p className="pf-not">Fark = tek başına − dağıtılan; artı değer {dsg ? "üye" : "santral"} lehinedir. Oran yalnız grupta netleşen tutara uygulanır. {d?.dagitilamayan_tl ? `Dağıtılamayan ${tlTam(d.dagitilamayan_tl)} TL ayrı tutulur.` : ""}</p></>}
        </Hucre></Yuzey>
      </Bolum>
      <Bolum baslik="Kanıt" id="pf-kanit">
        <Yuzey>
          <details className="pf-ayrinti"><summary>Mutabakat<span className="pf-not">{dsg ? "EPİAŞ DSG faturası" : "toplayıcı uzlaştırma bildirimi"} ile karşılaştırma</span><span className="pf-sag">{n.mutabakat?.durum === "yok" ? "bekleniyor" : n.mutabakat?.durum ?? "bekleniyor"}</span></summary>
            <div className="pf-ic"><p className="pf-not">{n.mutabakat?.not ?? "Resmî belge yüklendiğinde PVQuant hesabı ile resmî tutar yan yana gösterilir."}</p><a className="dugme" href="#mutabakat">Mutabakat sayfasını aç</a></div></details>
          <details className="pf-ayrinti"><summary>Kullanılan kurallar<span className="pf-not">dayanak ve doğrulama durumu</span></summary>
            <div className="pf-ic"><dl className="pf-kunye">
              {dsg && !(n.kurallar ?? []).some((k) => k.kod === "dsg.esik") && <><dt>DSG üye eşiği</dt><dd>{esikGosterimi(ky?.esik, ky?.esik_dilimleri) ?? "—"}<span className="pf-not">{esikKaynagi(ky?.esik_kaynak, ky?.esik_dilimleri) ?? "—"}</span></dd></>}
              <dt>1 Ocak 2027 sonrası</dt><dd>{belirsiz ? "Dengesizlik formülü belirsiz" : "Bu dönem 2026 kuralıyla"}<span className="pf-not">formül kurum teyidi bekliyor; 15 dakikalık uzlaştırma en erken 1 Ocak 2028</span></dd>
              <dt>Dağıtım anahtarı</dt><dd>{sozlesmeAnahtari ? `Sözleşmeden: ${anahtarAd(sozlesmeAnahtari)}` : "Sözleşmede yok"}<span className="pf-not">mevzuat düzenlemez; belge yoksa varsayımsal</span></dd>
              {(n.kurallar ?? []).map((k, i) => <KuralSatiri key={i} k={k} />)}
            </dl></div></details>
          <details className="pf-ayrinti"><summary>Çift sayım koruması</summary><div className="pf-ic"><p className="pf-not">{dsg ? "DSG içi" : "Toplayıcı düzeyindeki"} dengesizlik tutarı santrallerin tek başına tutarlarının yerine geçer; portföy net etkisinde ikisi birlikte toplanmaz, netleşme farkı ayrı bir gelir satırı olarak eklenmez.</p><Notlar notlar={n.notlar ?? []} /></div></details>
        </Yuzey>
      </Bolum>
    </div>);
}
function KuralSatiri({ k }: { k: Record<string, unknown> }) {
  const ad = typeof k.ad === "string" ? k.ad : typeof k.kod === "string" ? k.kod : null;
  if (!ad) return null;
  const dilimler = Array.isArray(k.esik_dilimleri) ? k.esik_dilimleri as EsikDilimi[] : null;
  const deger = typeof k.esik === "number" ? esikGosterimi(k.esik, dilimler) ?? "—" : typeof k.etiket === "string" ? k.etiket : "—";
  return <><dt>{ad}</dt><dd>{deger}<span className="pf-not">{typeof k.esik_kaynak === "string" ? esikKaynagi(k.esik_kaynak, dilimler) : typeof k.kaynak === "string" ? k.kaynak : ""}{k.belirsiz_2027 ? "; kurum teyidi bekleniyor" : ""}</span></dd></>;
}
