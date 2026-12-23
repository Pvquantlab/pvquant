/** Faz 2 UX (02.12.2026) — Dönem sonucu: kahraman tutar (tam TL) + özet cümlesi, köprü, üretim kıyası ve kapsama, neden çubukları, sıradaki adımlar,
 *  hesap ayrıntısı (kalemler tablosu, DSG, saatlik döküm) açılır. Formül yok; bütün sayılar aynı API yanıtından (mk = seçilen görünüm). */
import { useEffect, useRef, useState } from "react";
import { api, ornekKip } from "../../../api/client";
import type { DengesizlikSaatlik, FinansBilesen, FinansMercekAd, FinansalEtki as FinansalEtkiT } from "../../../api/types";
import { MERCEK_AD, REJIM_AD, mercekSec, sorumluMetni } from "../../../lib/finansMercek";
import { KAYNAK_KISA, KALEM_AD, MERCEK_BASLIK, MERCEK_KISA, ONERI_TUR_AD, SAYFA_AD, ilkCumle, mwh1, onerileriSirala, oneriBaslik, ozetCumlesi, tlIsaretli, tlTam, durumCumlesi, programFarkiNotu, saatKumesiOzeti, tahminHatasiMetni, yuvarlamaNotu } from "../../../lib/finansMetin";   // K6 (§70 F4)
import { HesapDurumu, Kart, Katla, SatirlarIskeleti, sayiTr } from "../parcalar";
import { yuzdeTr } from "../../../lib/bicim";
import { onHesapCumlesi } from "../../../lib/onHesap";
import { dislamaAdi } from "../../../lib/durum";
import { BILESEN_SUTUN, KART, Nitelik, Uyarilar, saatYaz, sol, type Baglam } from "./ortak";
import { KopruCubugu } from "./grafik/KopruCubugu";
import { UretimKiyas } from "./grafik/UretimKiyas";
import { NedenCubuklari } from "./grafik/NedenCubuklari";

export function KalemSatiri({ b }: { b: FinansBilesen }) {
  return (
    <tr className={b.toplanir ? undefined : "soluk"}>
      <td style={{ ...sol, whiteSpace: "normal" }}>{KALEM_AD[b.kod] ?? b.ad}{b.notlar.length > 0 && <div className="hucre-alt soluk" style={{ whiteSpace: "normal", maxWidth: "48ch" }}>{b.notlar[0]}</div>}</td>
      <td className="mono" style={{ fontWeight: b.toplanir ? 600 : 400 }}>{b.tutar_tl == null ? "Hesaplanmadı" : tlIsaretli(b.tutar_tl)}</td>
      <td className="mono">{b.alacak_tl == null ? "—" : sayiTr(b.alacak_tl, 0)}</td>
      <td className="mono">{b.borc_tl == null ? "—" : sayiTr(b.borc_tl, 0)}</td>
      <td><Nitelik n={b.nitelik} kucuk />{b.kismi ? <div className="hucre-alt soluk">kısmi{b.gereken_saat ? `, ${sayiTr(b.kapsam_saat ?? 0)} / ${sayiTr(b.gereken_saat)} saat` : ""}</div> : null}</td>
      <td className="mono">{b.kapsam_saat != null && b.beklenen_saat ? `${sayiTr(b.kapsam_saat)} / ${sayiTr(b.beklenen_saat)}` : "—"}</td>
      <td style={{ ...sol, whiteSpace: "normal" }} className="soluk">{KAYNAK_KISA[b.kod] ?? (b.kaynak || "—")}</td>
    </tr>);
}

export function DonemSonucu({ o, ctx }: { o: FinansalEtkiT; ctx: Baglam }) {
  const u = o.uretim; const uz = o.uzlastirma; const du = o.dusukluk; const m = o.meta;
  const mk = mercekSec(o, ctx.mercek); const top = mk.toplam;
  const ozet = ozetCumlesi(mk, mk.ad);
  const digerleri = [...mk.bilesenler.filter((b) => !b.toplanir), ...o.bilesenler.filter((b) => !b.toplanir && !mk.bilesenler.some((x) => x.kod === b.kod))];
  const kapsama = u.gerceklesen.kapsama; const th = du.tahmin_hatasi;
  const rejim = o.mercekler?.rejim ?? m.rejim ?? null; const sorumlu = o.mercekler?.dengesizlik_sorumlusu ?? m.dengesizlik_sorumlusu ?? null;
  const kismiKalem = top.kismi ?? [];   // F-24: toplama giren ama ölçümü ve programı olan saatlerin yalnız bir bölümünde hesaplanan kalemler (eski kayıtta alan yok)
  const kismi = top.eksik.length > 0 || kismiKalem.length > 0 || (kapsama && kapsama.olculdu_saat < kapsama.beklenen_saat);
  const oneriler = onerileriSirala(o.oneriler); const ilkUc = oneriler.slice(0, 3); const kalan = oneriler.slice(3); let anaVerildi = false;
  const hesapZamani = o.kayitli ? `gece hesabı, ${saatYaz(o.hesap_zamani ?? m.hesap_zamani)}` : m.senaryo ? "senaryo hesabı" : `anlık hesap, ${saatYaz(m.hesap_zamani)}`;
  const nedenToplamKwh = du.kayip?.toplam_kayip_kwh ?? null;
  // K6 (§70 F4): saat kümesi özeti, durum cümlesi, yuvarlama notu, tahmin hatası metni — hepsi aynı API yanıtından, formül yok
  const sk = saatKumesiOzeti(u); const hdGosterim = o.on_hesap && m.hesap_durumu === "tam" ? "kismi" : m.hesap_durumu; const durum = durumCumlesi(o.on_hesap ? { ...o, meta: { ...o.meta, hesap_durumu: hdGosterim } } : o);   /* K-1: ön hesaplı dönem «tam» gösterilmez (sunucu alanı değişmez) */ const yuvarlama = yuvarlamaNotu(mk.bilesenler, top.tutar_tl); const thM = tahminHatasiMetni(th); const pfNot = programFarkiNotu(th, u.sapma.ortak_saat);
  return (
    <div className="akis fem-akis">
      <Uyarilar uyarilar={o.uyarilar} plantId={ctx.plantId} />
      <section className="bolum fem-yuzey">
        <div className="fem-izgara">
          <div className="fem-hucre s7">
            <div className="fem-kahraman">
              <div className="fem-kahraman-ust">
                <span className="fem-etiket">Dönem sonucu, {MERCEK_BASLIK[mk.ad === "eski" ? "nakit" : mk.ad]}</span>
                {o.mercekler ? <span className="fem-segment" role="group" aria-label="Görünüm">
                  {(["nakit", "performans"] as FinansMercekAd[]).map((a) => <button key={a} type="button" aria-pressed={ctx.mercek === a} onClick={() => ctx.setMercek(a)}>{MERCEK_AD[a]}</button>)}</span> : null}
              </div>
              <p className="fem-deger" aria-live="polite">{top.tutar_tl == null ? <span className="fem-deger-yok">Hesaplanmadı</span> : <>{tlTam(top.tutar_tl)}<small> TL</small></>}</p>
              <div className="fem-kahraman-alt">
                <Nitelik n={top.nitelik} /> <HesapDurumu d={hdGosterim} />
                <span className="soluk">{kismi ? `kısmi kapsam${top.eksik.length ? `: ${top.eksik.length} kalem eksik` : kismiKalem.length ? `: ${kismiKalem.map((k) => KALEM_AD[k] ?? k).join(", ")} bütün saatlerde hesaplanamadı` : ""}` : "tam kapsam"}; {o.donem.etiket}</span>
              </div>
              <p className="fem-ozet-cumle">{top.tutar_tl == null ? `Toplam verilmedi: ${top.eksik.length ? `${top.eksik.map((k) => KALEM_AD[k] ?? k).join(", ")} hesaplanamadı.` : "toplanacak kalem yok."}` : ozet ? ozet.metin : kismi ? "Kapsam kısmi olduğu için özet cümlesi kurulmadı; kalemler aşağıda." : mk.kaynak === "eski_kayit" ? mk.notlar[0] : "Gelir kalemi ayrışmadığı için özet cümlesi kurulmadı."}</p>
              <p className="fem-not">{MERCEK_KISA[mk.ad === "eski" ? "nakit" : mk.ad]} {rejim ? `Gelir tabanı: ${REJIM_AD[rejim] ?? rejim}.` : ""}</p>
              <p className="fem-not fem-durum-cumlesi">{durum}{yuvarlama ? ` ${yuvarlama}` : ""}</p>
              {o.on_hesap && <p className="fem-not" role="note">{onHesapCumlesi(o.on_hesap, o.on_hesap.tutar_tl == null ? null : `${tlIsaretli(o.on_hesap.tutar_tl)} TL`)}</p>}   {/* K-1: tutar etiketiyle; toplama girmez */}
              {/* T4 (19.12): dar ekranda köprü grafiği yerine hizalı, işaretli kalem satırları (yalnız ≤560 px CSS ile görünür); veri aynı mercek bileşenleri */}
              <dl className="fem-kalem-liste" aria-label="Kalemler">{mk.bilesenler.filter((x) => x.toplanir).map((x) => <div key={x.kod}><dt>{x.ad}</dt><dd>{tlIsaretli(x.tutar_tl)} TL</dd></div>)}<div className="toplam"><dt>Net</dt><dd>{tlIsaretli(top.tutar_tl)} TL</dd></div></dl>
            </div>
            <div className="fem-kopru-kap"><KopruCubugu bilesenler={mk.bilesenler} toplam={top} id="fem-kopru" /></div>   {/* T4: ≤560 px'te gizli (hizalı liste yerine geçer) */}
          </div>
          <div className="fem-hucre s5">
            <div className="fem-etiket">Üretim ve program</div>
            <UretimKiyas planlanan={u.planlanan.mwh} gerceklesen={u.gerceklesen.mwh} olculenSaat={u.gerceklesen.saat} beklenenSaat={u.gerceklesen.beklenen_saat} bekleniyorSaat={u.gerceklesen.bekleniyor_saat ?? 0} id="fem-uretim" />
            <div className="fem-fark-satir">
              <span>Fark</span><b className="fem-buyuk">{u.sapma.mwh == null ? "—" : `${u.sapma.mwh > 0 ? "+" : u.sapma.mwh < 0 ? "−" : ""}${mwh1(Math.abs(u.sapma.mwh))} MWh`}</b>
              <span className="soluk">{u.sapma.mwh == null ? "program ve ölçüm aynı saatlerde yok" : `${u.sapma.yon === "fazla" ? "fazla üretim" : u.sapma.yon === "eksik" ? "eksik üretim" : "dengede"}${u.sapma.pct != null ? `, programın ${yuzdeTr(Math.abs(u.sapma.pct), 1)}` : ""}; ${sayiTr(u.sapma.ortak_saat)} ortak saat`}</span>
            </div>
            <div className="fem-kapsama">
              <span>Ölçüm kapsamı</span>
              <span className="fem-serit-cubuk" aria-hidden="true"><i style={{ width: `${kapsama?.kapsama_pct ?? (u.gerceklesen.beklenen_saat ? 100 * u.gerceklesen.saat / u.gerceklesen.beklenen_saat : 0)}%` }} /></span>
              <b>{sayiTr(u.gerceklesen.saat)} / {sayiTr(u.gerceklesen.beklenen_saat)} saat</b>
              <span className="soluk">{u.gerceklesen.kaynak_etiket ?? u.gerceklesen.sinir_etiket}{kapsama && Object.keys(kapsama.dislanan).length ? `; değerlendirme dışı: ${Object.entries(kapsama.dislanan).map(([k, v]) => `${sayiTr(v)} saat ${dislamaAdi(k)}`).join(", ")}` : ""}</span>   {/* T4 (19.12): «bayrak:frozen_value 5» → «5 saat sabit (donmuş) ölçüm» (anlam contracts.py ile doğrulandı) */}
            </div>
            {/* K6 (§70 F4): toplamlar farklı saat kümelerinden — çubuklar 744/720 saat, Fark 720 ortak saat; türetilen ortak-saat toplamları yalnız ortak = ölçülen saat ise */}
            <dl className="kunye fem-kunye fem-saat-kumesi">
              <div><dt>Planlanan program</dt><dd>{sk.planlananMwh == null ? "—" : `${mwh1(sk.planlananMwh)} MWh`}<span className="kunye-not">{sayiTr(sk.planlananSaat)} saat, programı olan tüm saatler</span></dd></div>
              <div><dt>Ölçülen üretim</dt><dd>{sk.olculenMwh == null ? "—" : `${mwh1(sk.olculenMwh)} MWh`}<span className="kunye-not">{sayiTr(sk.olculenSaat)} / {sayiTr(sk.beklenenSaat)} saat</span></dd></div>
              <div><dt>Ortak saatlerde program</dt><dd>{sk.ortakProgramMwh == null ? "—" : `${mwh1(sk.ortakProgramMwh)} MWh`}<span className="kunye-not">{sayiTr(sk.ortakSaat)} ortak saat{sk.kaynak === "sunucu" ? "; sunucu hesabı" : sk.turetildi ? "; ölçülen − fark (türetilmiş)" : "; türetilemedi"}</span></dd></div>
              <div><dt>Ölçümsüz saatlerin programı</dt><dd>{sk.olcumsuzProgramMwh == null ? "—" : `${mwh1(sk.olcumsuzProgramMwh)} MWh`}<span className="kunye-not">{sayiTr(sk.olcumsuzSaat)} saat; farka girmez</span></dd></div>
            </dl>
            <p className="fem-not">{sk.aciklama}</p>
          </div>
        </div>
      </section>
      <section className="bolum">
        <div className="sira-2 fem-sira">
          <Kart baslik={KART.neden.baslik} alt={KART.neden.alt}>
            {du.kayip?.durum === "ok" ? <>
              <NedenCubuklari siniflar={du.siniflar} />
              <p className="fem-not">{(du.kayip?.veri_saat ?? 0) === 0 ? "Ölçüm olmadığından neden dağılımı kurulmadı." : nedenToplamKwh != null ? `Nedeni bilinen kayıp toplamı ${mwh1(nedenToplamKwh / 1000)} MWh (kısıntı/bakım ve fiziksel sınıflar; beklenen üretime göre)${(() => { const ac = du.siniflar.find((x) => x.kod === "aciklanmayan")?.kayip_kwh; return ac != null ? `; açıklanmayan sapma ${mwh1(ac / 1000)} MWh bu toplama girmez` : ""; })()}.` : ""} {pfNot ?? ""} Neden dağılımı beklenen üretime, program farkı programa göredir; birbirine eklenmez.</p>
            </> : <div className="bos-durum"><div className="bos-bas">Neden ayrışımı yapılmadı</div><p>{du.kayip?.durum === "yetersiz" ? "Dönemde üretim mümkün saat yetersiz." : "Beklenen üretim verisi olmadığından neden ayrışımı yapılmadı."}</p></div>}
            <dl className="fem-olcutler">
              <div><dt>Tahmin hatası</dt><dd>{thM.dogrulamaYok ? <span className="kunye-durum eksik">{thM.deger}</span> : thM.deger}<small>{thM.not}{thM.dogrulamaYok ? <> <a href={`#dogruluk/${ctx.plantId}`}>Doğruluk sayfası</a></> : null}</small></dd></div>
              <div><dt>Enerji performansı</dt><dd>{du.kayip?.epi != null ? yuzdeTr(du.kayip.epi * 100, 1) : "Hesaplanmadı"}</dd></div>
              <div><dt>Gelir kaybı tahmini</dt><dd>{du.kayip?.toplam_kayip_tl != null && (du.kayip.veri_saat ?? 0) > 0 ? `${tlTam(du.kayip.toplam_kayip_tl)} TL` : "Hesaplanmadı"}</dd></div>
            </dl>
          </Kart>
          <Kart baslik={KART.adimlar.baslik} alt={KART.adimlar.alt}>
            {oneriler.length === 0 ? <div className="bos-durum"><div className="bos-bas">Dikkat gerektiren bir gözlem yok</div><p>Program, ölçüm, fiyat verisi ve bildirim bu dönem için yeterli.</p></div> : (
              <ol className="fem-eylemler">
                {ilkUc.map((x) => { const ana = x.tur === "eylem" && !anaVerildi; if (ana) anaVerildi = true; const hedef = x.sayfa && SAYFA_AD[x.sayfa] ? `#${x.sayfa}/${ctx.plantId}` : null; return (
                  <li key={x.kod} className="fem-eylem">
                    <span className="fem-eylem-tur">{ONERI_TUR_AD[x.tur] ?? x.tur_ad}</span>
                    <b className="fem-eylem-baslik">{oneriBaslik(x)}</b>
                    <span className="fem-eylem-metin">{ilkCumle(x.metin)}</span>
                    {hedef ? <a className={`dugme${ana ? " dugme-ana" : ""}`} href={hedef}>{SAYFA_AD[x.sayfa!]}</a> : null}
                  </li>); })}
                <li className="fem-eylem-tumu"><details className="katla fem-katla"><summary><span className="katla-ad">Tümü ve dayanaklar ({sayiTr(oneriler.length)})</span>{kalan.length > 0 ? <span className="soluk">{sayiTr(kalan.length)} gözlem daha</span> : null}</summary><ul className="not-listesi">{oneriler.map((x) => <li key={x.kod}><b>{oneriBaslik(x)}:</b> {x.metin}{x.dayanak ? ` (${x.dayanak})` : ""}</li>)}</ul></details></li>
              </ol>)}
          </Kart>
        </div>
      </section>
      <section className="bolum">
        <details className="fem-ayrinti">
          <summary><span className="fem-ayrinti-bas">{KART.kalemler.baslik}</span><span className="soluk">{sayiTr(o.donem.saat)} saat; {uz.fiyat.senaryo_saat > 0 ? `${sayiTr(uz.fiyat.senaryo_saat)} saat senaryo fiyatı` : "EPİAŞ fiyatı"}{uz.hesaplanamayan_saat > 0 ? `; ${sayiTr(uz.hesaplanamayan_saat)} saat hesaplanamadı` : ""}; {hesapZamani}</span></summary>
          <div className="fem-ayrinti-ic">
            <p className="fem-not">{KART.kalemler.alt}</p>
            <div className="grafik-kaydir"><table className="veri sayisal">
              <thead><tr>{BILESEN_SUTUN.map((k) => <th key={k.ad} style={k.sol ? sol : undefined}>{k.ad}</th>)}</tr></thead>
              <tbody>
                {mk.bilesenler.filter((b) => b.toplanir).map((b) => <KalemSatiri key={b.kod} b={b} />)}
                <tr className="fem-toplam-satir"><td style={sol}>Toplam</td><td className="mono">{top.tutar_tl == null ? "Hesaplanmadı" : tlIsaretli(top.tutar_tl)}</td><td className="mono">{top.alacak_tl == null ? "—" : sayiTr(top.alacak_tl, 0)}</td><td className="mono">{top.borc_tl == null ? "—" : sayiTr(top.borc_tl, 0)}</td><td><Nitelik n={top.nitelik} kucuk /></td><td className="mono">—</td><td style={{ ...sol, whiteSpace: "normal" }} className="soluk">{mk.etiket}</td></tr>
                {digerleri.length > 0 && <tr><td colSpan={7} className="etiket-ust" style={{ ...sol, paddingTop: 14 }}>Toplama girmeyen kalemler</td></tr>}
                {digerleri.map((b) => <KalemSatiri key={b.kod} b={b} />)}
              </tbody></table></div>
            {yuvarlama && <p className="fem-not">{yuvarlama}</p>}
            <dl className="kunye fem-kunye">
              <div><dt>Gelir tabanı</dt><dd>{rejim ? REJIM_AD[rejim] ?? rejim : "—"}<span className="kunye-not">{o.gelir.tarife.etiket}{o.gelir.tarife.ortalama_fiyat_tl_mwh != null && `; ortalama ${sayiTr(o.gelir.tarife.ortalama_fiyat_tl_mwh, 0)} TL/MWh`}</span></dd></div>
              <div><dt>Dengesizlik sorumlusu</dt><dd>{sorumlu ? sorumluMetni(sorumlu, rejim) : "—"}{sorumlu && !sorumlu.dogrulandi && <span className="kunye-not">{sorumlu.kaynak}</span>}</dd></div>
              <div><dt>Sistem yönü</dt><dd>{uz.fiyat.yon_eksik_saat ? `${sayiTr(uz.fiyat.yon_eksik_saat)} saat yön verisi yok (hesaplanmadı)` : uz.fiyat.yon_varsayilan_saat ? `${sayiTr(uz.fiyat.yon_varsayilan_saat)} saat dengede varsayıldı (senaryo fiyatı)` : "EPİAŞ sistem yönünden (saatlik)"}</dd></div>
            </dl>
            <Katla ozet="Kalem notları" className="fem-katla"><ul className="not-listesi">{o.bilesenler.filter((b) => b.notlar.length > 0).map((b) => <li key={b.kod}><b>{b.ad}:</b> {b.notlar.join(" ")}</li>)}{uz.notlar.map((n) => <li key={n}>{n}</li>)}{o.gelir.notlar.map((n) => <li key={n}>{n}</li>)}</ul></Katla>
            <DsgOzeti uz={uz} plantId={ctx.plantId} />
            <SaatlikDokum plantId={ctx.plantId} pencereGun={m.pencere_gun} />
            <Katla ozet="Üretim düşüklüğü kalemleri" not="toplama girmez" className="fem-katla"><ul className="not-listesi">{du.bilesenler.map((b) => <li key={b.kod}><b>{b.ad}:</b> {b.tutar_tl == null ? b.notlar[0] ?? "hesaplanmadı" : `${tlIsaretli(b.tutar_tl)} TL`} <Nitelik n={b.nitelik} kucuk /></li>)}{du.sozlesme?.not && <li className="soluk">{du.sozlesme.not}</li>}</ul></Katla>
          </div>
        </details>
      </section>
    </div>);
}

/** DSG içi tutar bağımsız tutarın YERİNE geçer; toplama girmez. */
function DsgOzeti({ uz, plantId }: { uz: FinansalEtkiT["uzlastirma"]; plantId: string }) {
  const d = uz.dsg; const dsgB = uz.bilesenler.find((b) => b.kod === "dengesizlik_dsg");
  return (
    <Katla ozet="Dengeden Sorumlu Grup (DSG)" not={d?.grup ? `grup ${d.grup}${d.santral ? `, ${sayiTr(d.santral)} üye` : ""}` : "üyelik yok"} className="fem-katla">
      {d?.uye && dsgB ? (
        <dl className="kunye fem-kunye">
          <div><dt>DSG içi dengesizlik tutarı</dt><dd>{tlIsaretli(dsgB.tutar_tl)} TL <Nitelik n={dsgB.nitelik} kucuk /><span className="kunye-not">toplama girmez; bağımsız tutarın yerine geçer</span></dd></div>
          <div><dt>Tek başına</dt><dd>{tlIsaretli(d.uye.edt_tek_tl)} TL</dd></div>
          <div><dt>Netleşme farkı</dt><dd>{tlIsaretli(d.uye.netlesme_farki_tl)} TL<span className="kunye-not">artı lehte, varsayımsal; üyeye yansıması sözleşmeye bağlı{d.uye.pay_pct != null ? `; üye payı ${yuzdeTr(d.uye.pay_pct, 1)}` : ""}</span></dd></div>
        </dl>
      ) : <p className="fem-not">{d?.neden ?? "Bu santral için DSG üyeliği beyan edilmedi; dengesizlik tutarı bağımsız santral olarak hesaplanır."} <a href="#portfoyler">Portföyler</a>, <a href={`#santralim/${plantId}`}>Santral ayarları</a></p>}
    </Katla>);
}

let dokumAcikTercih = false;   // T4.3 (F-04): kullanıcı tercihi — modül ömrü boyunca
const SAATLIK_KOLON: Record<string, string> = { zaman: "Saat", program_mwh: "Program (MWh)", gerceklesen_mwh: "Gerçekleşen (MWh)", sapma_mwh: "Sapma (MWh)", yon: "Sistem yönü", edt_net_tl: "Dengesizlik (TL)", kupst_tl: "KGÜP sapma (TL)", toplam_maliyet_tl: "Toplam maliyet (TL)", durum: "Durum" };
/** Saatlik döküm (son 48 saat): açılınca yüklenir (bellekteki sonucu değiştirmez). */
function SaatlikDokum({ plantId, pencereGun }: { plantId: string; pencereGun: number }) {
  const [v, setV] = useState<DengesizlikSaatlik | null | undefined>(undefined);
  const [acik, setAcik] = useState(dokumAcikTercih);   // T4.3: açık/kapalı tercihi santral değişiminde korunur (bileşen yeniden kurulsa da)
  const baglamRef = useRef(`${plantId}|${pencereGun}`);
  useEffect(() => { const k = `${plantId}|${pencereGun}`; if (baglamRef.current !== k) { baglamRef.current = k; setV(undefined); } }, [plantId, pencereGun]);   // T4.3 (F-04): santral/pencere değişince eski döküm düşer, açık tercih korunur
  useEffect(() => {
    if (!acik || v !== undefined) return;
    let canli = true;
    api.dengesizlikSaatlik(plantId, Math.max(14, Math.min(365, pencereGun || 30)), 48).then((r) => { if (canli) setV(r); }, () => { if (canli) setV(null); });
    return () => { canli = false; };
  }, [acik, plantId, pencereGun, v]);
  const vG = baglamRef.current === `${plantId}|${pencereGun}` ? v : undefined;   // T4.3: çizim anında da yalnız bu santralın dökümü
  const kolonlar = vG ? vG.kolonlar.filter((k) => k in SAATLIK_KOLON) : [];
  return (
    <details className="katla fem-katla" open={acik} onToggle={(e) => { dokumAcikTercih = e.currentTarget.open; setAcik(e.currentTarget.open); }}>
      <summary><span className="katla-ad">Saatlik döküm (son 48 saat)</span><span className="soluk">hesaplanan; EPİAŞ sonucu değil</span></summary>
      <div className="katla-govde">
        {!acik || vG === undefined ? <SatirlarIskeleti satir={4} /> : vG === null ? <p className="fem-not">{ornekKip ? "Örnek kipte saatlik döküm yok." : "Saatlik döküm alınamadı."}</p> : vG.satirlar.length === 0 ? <p className="fem-not">Pencerede saatlik satır yok.</p> : (
          <div className="grafik-kaydir"><table className="veri sayisal dar">
            <thead><tr>{kolonlar.map((k) => <th key={k} style={k === "zaman" || k === "yon" || k === "durum" ? sol : undefined}>{SAATLIK_KOLON[k]}</th>)}</tr></thead>
            <tbody>{vG.satirlar.slice(0, 48).map((r, i) => <tr key={i}>{kolonlar.map((k) => <td key={k} className={typeof r[k] === "number" ? "mono" : undefined} style={k === "zaman" || k === "yon" || k === "durum" ? sol : undefined}>{r[k] == null ? "—" : typeof r[k] === "number" ? (k.endsWith("_mwh") ? sayiTr(r[k] as number, 3) : tlIsaretli(r[k] as number)) : String(r[k])}</td>)}</tr>)}</tbody>
          </table></div>)}
        {vG && <p className="fem-not">{vG.not}</p>}
      </div>
    </details>);
}
