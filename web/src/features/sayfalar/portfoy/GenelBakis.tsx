/** Genel bakış alanı («Portföyüm nerede duruyor?»): 4 KPI, kahraman net etki + kalemler, üretim ↔ program + santral-saat kapsamı, en çok 3 eylem, günlük seyir, santral tablosu.
 *  Bütün sayılar API genel yanıtından; formül yok; eksik değer «—», 0 yazılmaz. */
import type { PortfoyGenelT, PortfoyOneri } from "../../../api/types";
import { EYLEM_TUR_AD, KALEM_AD, KURAL_BELIRSIZ_AD, SAYFA_AD, aralikEtiketi, isaretliMwh, mwh0, sapmaYonu, tlTam, yuzde, type PortfoySekme, type TurSinifi } from "../../../lib/portfoyMetin";
import { yuzdeTr } from "../../../lib/bicim";
import { ON_HESAP_ETIKETI, onHesapSeridi } from "../../../lib/onHesap";
import { sayiTr } from "../parcalar";
import { sinifIsareti, type SinifBilgi } from "../../../lib/santralSinifi";   // YH-013
import { TL_KAPALI_NOTU } from "../../../lib/rol";   // R4 (kalan izleyici TL yüzeyleri)
import { AlanIskeleti, Bolum, Bos, Etiket, FinansHapi, Hap, Hata, Hucre, Notlar, OnayHapi, Yuzey, sol, type Yuk } from "./ortak";
import { GunlukSeyir } from "./grafik/GunlukSeyir";
import { IraksakCubuk } from "./grafik/IraksakCubuk";

const ISKELET = [{ baslik: "Durum", satir: 4 }, { baslik: "Finansal sonuç", satir: 5 }, { baslik: "Sıradaki adımlar" }, { baslik: "Günlük seyir", satir: 6 }, { baslik: "Santraller", satir: 4 }];
const EYLEM_SAYFA: Partial<Record<string, PortfoySekme>> = { tahminler: "risk", finans: "maliyet" };   // 06.12 İ-8: kgup/kurulus gibi sayfalar sekmeye değil sayfaya gider (aynı düğme iki kez çıkmaz)

export function GenelBakis({ g, tur, donemAd, santralSayisi, git, siniflar = {}, tl = true }: { g: Yuk<PortfoyGenelT>; tur: TurSinifi; donemAd: string; santralSayisi: number | null; git: (s: PortfoySekme) => void;
  /** R4: finansal tutar gösterilir mi (üst bileşen `lib/rol.tlGorur` ile verir). İzleyicide dengesizlik maliyeti, finansal sonuç ve «tek başına» sütunu çizilmez; sunucu da alanları düşer. */ tl?: boolean;
  /** YH-013: santral kimliği → sınıf işareti (üst bileşen santral listesinden verir; bileşen saf kalır, veri çekmez) */ siniflar?: Record<string, SinifBilgi | null | undefined> }) {
  if (g === undefined) return <AlanIskeleti santral={santralSayisi} bolumler={ISKELET} />;
  if (g === null) return <Hata baslik="Portföy genel bakışı alınamadı" metin="Bağlantı kurulamadı ya da yanıt gelmedi; sayfayı yenileyin, sorun sürerse Hakkında sayfasındaki hizmet sağlığına bakın." />;
  if (g.durum !== "ok" || !g.kpi) return <Hata baslik="Portföy hesabı üretilemedi" metin={g.not ?? "Bu dönem için portföy sonucu hesaplanamadı."} />;
  const k = g.kpi, f = g.finans ?? null, u = g.uretim, belirsiz = g.kural_durumu === "belirsiz_2027";
  const ar = aralikEtiketi(k.yarin.dogrulama);
  const net = f?.net.tutar_tl ?? null;
  const kalemler = (f?.kalemler ?? []).filter((x) => x.toplanir !== false && x.kod !== "satis_geliri" && x.kod !== "satis_geliri_uevm");
  const satis = f?.satis ?? null;
  const enbKalem = Math.max(1, ...kalemler.map((x) => Math.abs(x.tutar_tl ?? 0)));
  const santraller = [...(g.santraller ?? [])].sort((a, b) => Math.abs(b.sapma_mwh ?? 0) - Math.abs(a.sapma_mwh ?? 0));
  const maksSapma = Math.max(1, ...santraller.map((s) => Math.abs(s.sapma_mwh ?? 0)));
  const kap = f?.kapsam ?? null; const eksikSantral = f?.kismi?.santraller ?? [];
  const sapPct = k.sapma.pct;
  return (
    <div className="pf-akis">
      {belirsiz && <p className="pf-serit dikkat" role="note"><span className="pf-serit-ad">{KURAL_BELIRSIZ_AD}</span><span>{g.belirsiz_gerekce ?? "Ocak 2027 için dengesizlik formülü yayımlanmadı; tutarlar 2026 kuralıyla hesaplandı, kesin değildir."}</span></p>}
      {g.on_hesap && <p className="pf-serit dikkat" role="note"><span className="pf-serit-ad">{ON_HESAP_ETIKETI}</span><span>{onHesapSeridi(g.on_hesap)}</span></p>}   {/* K-1: tutar etiketiyle; toplamlara girmez */}
      <Bolum baslik="Durum" alt={`${donemAd}, ${g.portfoy?.ad ?? ""}`} id="pf-durum">
        <Yuzey className="pf-kpi-satir">
          <Hucre><Etiket>Kurulu güç</Etiket><div className="pf-kpi2">{k.kurulu_mw == null ? "—" : sayiTr(k.kurulu_mw, 1)}<small>MW</small></div><div className="pf-kpi-alt">{sayiTr(k.santral)} santral{k.tam_veri_pct != null ? `, ölçüm kapsamı ${yuzdeTr(k.tam_veri_pct, 0)}` : ""}</div></Hucre>
          <Hucre><Etiket>Yarın üretim beklentisi</Etiket><div className="pf-kpi2">{mwh0(k.yarin.p50)}{k.yarin.p50 != null && <small>MWh</small>}</div>
            <div className="pf-kpi-alt">{k.yarin.p10 != null && k.yarin.p90 != null ? <>Aralık <b>{mwh0(k.yarin.p10)}–{mwh0(k.yarin.p90)}</b> MWh</> : (k.yarin.neden ?? "yarın için tahmin yok")}</div>
            {/* Paket 7 (T-10): bir üyede gündüz saati eksikse toplam tam gün gibi okunmasın */}
            {k.yarin.kapsam_notu && <div className="pf-kpi-alt">{k.yarin.kapsam_notu}</div>}
            <div className="pf-nitelik-satir"><Hap sinif={ar.sinif}>{ar.ad}</Hap></div></Hucre>
          <Hucre><Etiket>Program sapması, {donemAd}</Etiket><div className="pf-kpi2">{isaretliMwh(k.sapma.mwh)}{k.sapma.mwh != null && <small>MWh</small>}</div>
            <div className="pf-kpi-alt">{sapPct != null ? `programın ${yuzde(sapPct)} kadarı ${sapmaYonu(k.sapma.mwh)}` : "program ve ölçüm birlikte yok"}{k.sapma.karsit_mwh != null ? `; ${mwh0(k.sapma.karsit_mwh)} MWh karşıt sapma birbirini dengeledi` : ""}</div></Hucre>
          <Hucre><Etiket>Dengesizlik maliyeti, {donemAd}</Etiket>{!tl ? <><div className="pf-kpi2">—</div><div className="pf-kpi-alt">izleyici rolünde gösterilmez</div></> : <><div className="pf-kpi2">{tlTam(k.dengesizlik.tl)}{k.dengesizlik.tl != null && <small>TL</small>}</div>
            <div className="pf-kpi-alt">{tur === "analitik" ? "santrallerin kendi tutarları toplamı" : k.dengesizlik.tek_basina_tl != null ? <>tek başına olsaydı <b>{tlTam(k.dengesizlik.tek_basina_tl)} TL</b></> : k.dengesizlik.etiket}</div></>}</Hucre>
        </Yuzey>
      </Bolum>
      <Bolum baslik="Finansal sonuç" alt="satış, dengesizlik ve program sapması" id="pf-finans" sag={<a href="#finans">Santral ayrıntısı Finansal etki sayfasında</a>}>
        <Yuzey izgara>
          <Hucre span={7}>
            <Etiket>{donemAd} portföy net etkisi{tur !== "analitik" ? ", santraller toplamı görünümü" : ""}</Etiket>
            {!tl ? <Bos baslik="Finansal tutarlar gösterilmiyor" rol="status"><p>{TL_KAPALI_NOTU}</p></Bos> : f ? <>
              <p className="pf-deger">{net == null ? <span className="pf-deger-yok">Hesaplanmadı</span> : <>{tlTam(net)}<small>TL</small></>}</p>
              <div className="pf-nitelik-satir"><FinansHapi n={f.nitelik} />{eksikSantral.length > 0 && <Hap sinif="dikkat">Kısmi: {eksikSantral.join(", ")}</Hap>}<span>{f.kaynak === "kapanis" ? "kapanış kaydından (kesin)" : f.kaynak === "ara_kayit" ? "gece hesabından (ara, kesinleşmedi)" : "dönem hesabı"}; EPİAŞ bildirimiyle karşılaştırılmadı</span></div>
              {tur !== "analitik" && <p className="pf-cumle">{tur === "dsg" ? "DSG içi" : "Toplayıcı düzeyindeki"} dengesizlik tutarı santrallerin tek başına tutarlarının yerine geçer; ikisi birlikte toplanmaz.</p>}
              <div className="pf-kalemler">
                {satis && <div className="pf-kalem"><span className="pf-ad">{KALEM_AD[satis.kod] ?? satis.ad}</span><span className="pf-tutar">{tlTam(satis.tutar_tl)} TL</span></div>}
                {kalemler.map((x) => <div key={x.kod} className="pf-kalem"><span className="pf-ad">{KALEM_AD[x.kod] ?? x.ad}<span style={{ display: "block", marginTop: 4 }}><FinansHapi n={x.nitelik} /></span></span><span className={`pf-tutar${(x.tutar_tl ?? 0) < 0 ? " eksi" : ""}`}>{x.tutar_tl == null ? "Hesaplanmadı" : `${tlTam(x.tutar_tl)} TL`}</span>{x.tutar_tl != null && <span className="pf-mini" aria-hidden="true"><i style={{ width: `${(Math.abs(x.tutar_tl) / enbKalem) * 100}%` }} /></span>}</div>)}
                <div className="pf-kalem toplam"><span className="pf-ad">Net etki</span><span className="pf-tutar">{net == null ? "—" : `${tlTam(net)} TL`}</span></div>
                {f.rejimler && Object.entries(f.rejimler).map(([r, v]) => <div key={r} className="pf-kalem"><span className="pf-ad">Rejim alt toplamı<small>{r}, {sayiTr(v.santral)} santral</small></span><span className="pf-tutar">{tlTam(v.tutar_tl)} TL</span></div>)}
              </div>
              <p className="pf-not">Kesinti çubukları birbirine göre ölçeklidir. {f.not ?? ""}</p>
            </> : <Bos baslik="Finansal sonuç hesaplanmadı"><p>{g.finans_notu ?? "Bu dönem için santral sonuçları henüz yok."}</p></Bos>}
          </Hucre>
          <Hucre span={5}>
            <Etiket>Üretim ve program, {donemAd}</Etiket>
            {u && (u.program_mwh != null || u.gerceklesen_mwh != null) ? (() => { const mx = Math.max(1, u.program_mwh ?? 0, u.gerceklesen_mwh ?? 0); return <>
              <div className="pf-uretim-satir plan"><span>Program</span><span className="pf-cubuk" aria-hidden="true"><i style={{ width: `${((u.program_mwh ?? 0) / mx) * 100}%` }} /></span><span className="pf-v">{mwh0(u.program_mwh)}<small>MWh</small></span></div>
              <div className="pf-uretim-satir olculen"><span>Gerçekleşen</span><span className="pf-cubuk" aria-hidden="true"><i style={{ width: `${((u.gerceklesen_mwh ?? 0) / mx) * 100}%` }} /></span><span className="pf-v">{mwh0(u.gerceklesen_mwh)}<small>MWh</small></span></div>
              <div className="pf-fark-satir"><span className="pf-buyuk">{isaretliMwh(u.sapma_mwh)}</span><span className="soluk">MWh, portföy net sapması</span></div>
              <p className="pf-kpi-alt">Karşıt yönlü santral sapmaları portföyde birbirini dengeler; bu fiziksel bir dengelenmedir, finansal karşılığı {tur === "analitik" ? "yoktur" : "Netleşme ve maliyet bölümündedir"}.</p>
            </>; })() : <p className="pf-kpi-alt">Bu dönemde program ve ölçüm birlikte bulunan saat yok.</p>}
            {kap && <div><div className="pf-kapsama-not"><span>Ölçülen santral-saat</span><span>{sayiTr(kap.santral_saat_kapsam)} / {sayiTr(kap.santral_saat_beklenen)}{kap.santral_saat_kapsama_pct != null ? ` (${yuzdeTr(kap.santral_saat_kapsama_pct, 1)})` : ""}</span></div>
              <div className="pf-serit-cubuk" aria-hidden="true"><i style={{ width: `${kap.santral_saat_kapsama_pct ?? 0}%` }} /><b style={{ width: `${100 - (kap.santral_saat_kapsama_pct ?? 0)}%` }} /></div>
              <div className="pf-kapsama-not"><span>{eksikSantral.length ? `Eksik: ${eksikSantral.join(", ")}; eksik saat sıfır sayılmaz.` : "Tüm saatler ölçüldü."}</span></div></div>}
          </Hucre>
        </Yuzey>
      </Bolum>
      <Bolum baslik="Sıradaki adımlar" alt="en çok üç, öncelik sırasıyla" id="pf-adimlar">
        {g.eylemler && g.eylemler.length > 0 ? <Yuzey><ol className="pf-eylemler">{g.eylemler.slice(0, 3).map((e, i) => <Eylem key={e.kod} e={e} ana={i === 0} git={git} />)}</ol></Yuzey>
          : g.meta?.parca === "hafif" ? <Yuzey><Bos baslik="Öneriler yükleniyor"><p>Yarın beklentisi ve eylemler ayrı yükleniyor.</p></Bos></Yuzey>   /* 14.12 P-A: ek parça gelmeden «yok» denmez */
          : <Yuzey><Bos baslik="Önerilen adım yok"><p>{g.eylem_notu ?? "Bu dönem için eylem gerektiren bir durum bulunmadı."}</p></Bos></Yuzey>}
      </Bolum>
      <Bolum baslik="Günlük seyir" alt={`${donemAd}, MWh`} id="pf-gunluk">
        <Yuzey><Hucre><GunlukSeyir gunluk={g.gunluk ?? []} donemAd={donemAd} id="pf-gunluk-g" /></Hucre></Yuzey>
      </Bolum>
      <Bolum baslik="Santraller" alt="katkı sırasıyla" id="pf-santraller">
        <Yuzey><Hucre>
          <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal pf-tablo yigin">
            <thead><tr><th style={sol}>Santral</th><th>Kurulu güç</th><th>Program</th><th>Gerçekleşen</th><th>Sapma</th><th className="pf-mobil-gizle" aria-hidden="true" /><th>Sapmaya katkı</th>{tl && <th>{tur === "analitik" ? "Dengesizlik" : "Tek başına dengesizlik"}{belirsiz && <span className="hucre-alt">2027, kural belirsiz</span>}</th>}<th>Ölçülen saat</th>{tur !== "analitik" && <th>Üyelik</th>}</tr></thead>
            <tbody>{santraller.map((s) => (
              <tr key={s.plant_id} className="satir-tikla" tabIndex={0} onClick={() => { location.hash = `#finans/${s.plant_id}`; }} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); location.hash = `#finans/${s.plant_id}`; } }}>
                <td style={sol}><b style={{ fontWeight: 600 }}>{s.ad ?? s.plant_id.slice(0, 8)}</b>
                  {/* YH-013: santral sınıfı rozeti (sunucu sözlüğü); toplamlar ve sıralama değişmez */}
                  {sinifIsareti(siniflar[s.plant_id]) && <>{" "}<span className="rozet rozet-kucuk rozet-notr" title={sinifIsareti(siniflar[s.plant_id])!.aciklama}>{sinifIsareti(siniflar[s.plant_id])!.rozet}</span></>}
                  {s.katilimci && <span className="hucre-alt">{s.katilimci}</span>}</td>
                <td data-gizle data-etiket="Kurulu güç">{s.mw == null ? "—" : `${sayiTr(s.mw, 1)} MW`}</td><td data-gizle data-etiket="Program">{mwh0(s.program_mwh)}</td><td data-gizle data-etiket="Gerçekleşen">{mwh0(s.gerceklesen_mwh)}</td>
                <td data-etiket="Sapma" className={(s.sapma_mwh ?? 0) < 0 ? "eksi" : undefined}>{isaretliMwh(s.sapma_mwh, 1)} MWh</td><td className="pf-bar pf-mobil-gizle" data-gizle><IraksakCubuk v={s.sapma_mwh} maks={maksSapma} /></td>
                <td data-etiket="Sapmaya katkı">{s.pay_pct == null ? "—" : `${s.pay_pct < 0 ? "−" : ""}${yuzdeTr(Math.abs(s.pay_pct), 0)}`}</td>{tl && <td data-etiket="Tek başına">{s.tek_basina_tl == null ? (s.hata ? "hesaplanamadı" : "—") : `${tlTam(s.tek_basina_tl)} TL`}</td>}
                <td data-etiket="Ölçülen saat">{s.olculen_saat != null && s.beklenen_saat != null ? <span className={s.olculen_saat < s.beklenen_saat ? "eksi" : undefined}>{sayiTr(s.olculen_saat)} / {sayiTr(s.beklenen_saat)}</span> : "—"}</td>
                {tur !== "analitik" && <td data-etiket="Üyelik"><OnayHapi d={s.uyelik_durumu} /></td>}
              </tr>))}
              <tr className="toplam"><td style={sol}>Portföy</td><td data-gizle>{k.kurulu_mw == null ? "—" : `${sayiTr(k.kurulu_mw, 1)} MW`}</td><td data-gizle>{mwh0(u?.program_mwh)}</td><td data-gizle>{mwh0(u?.gerceklesen_mwh)}</td><td data-etiket="Sapma">{isaretliMwh(u?.sapma_mwh, 1)} MWh</td><td data-gizle className="pf-mobil-gizle" /><td data-etiket="Sapmaya katkı">%100</td>{tl && <td data-etiket="Tek başına">{k.dengesizlik.santral_toplami_tl != null ? `${tlTam(k.dengesizlik.santral_toplami_tl)} TL${k.dengesizlik.santral_toplami_kismi ? " (kısmi)" : ""}` : "—"}</td>}<td data-gizle>{kap ? `${sayiTr(kap.santral_saat_kapsam)} / ${sayiTr(kap.santral_saat_beklenen)}` : "—"}</td>{tur !== "analitik" && <td data-gizle />}</tr>
            </tbody></table></div>
          <p className="pf-not">Sapma = gerçekleşen − program; sapmaya katkı = santral sapması / portföy net sapması (karşıt yönlü santral eksi katkı verir, toplam %100; %100'ü aşan katkı diğer santrallerin dengelediği kısımdır). «Tek başına» santralin dönem boyunca kendi dengesizlik tutarıdır (satış geliri hariç); Portföy satırı bunların toplamıdır{tur === "analitik" ? "" : "; portföyün ödediği tutar Netleşme ve maliyet bölümündedir"}. Satır santralin Finansal etki sayfasını açar.</p>
          <Notlar notlar={[g.finans_notu, g.not]} />
        </Hucre></Yuzey>
      </Bolum>
    </div>);
}

function Eylem({ e, ana, git }: { e: PortfoyOneri; ana: boolean; git: (s: PortfoySekme) => void }) {
  const ilk = /^(.*?[.!?])(\s|$)/.exec(e.metin.trim())?.[1] ?? e.metin;
  const sekme = e.sayfa ? EYLEM_SAYFA[e.sayfa] : undefined;
  const sayfaAd = e.sayfa ? SAYFA_AD[e.sayfa] : null;
  return (
    <li className="pf-eylem"><div className="pf-metin"><div className={`pf-eylem-tur${e.tur === "eylem" ? " yap" : ""}`}>{EYLEM_TUR_AD[e.tur] ?? e.tur_ad}</div><div className="pf-eylem-baslik">{ilk}</div>{e.metin.length > ilk.length && <p>{e.metin.slice(ilk.length).trim()}</p>}</div>
      {sekme ? <button type="button" className={`dugme${ana ? " dugme-ana" : ""}`} onClick={() => git(sekme)}>{sekme === "risk" ? "Senaryoları karşılaştır" : "Netleşmeyi aç"}</button>
        : e.sayfa && sayfaAd ? <a className={`dugme${ana ? " dugme-ana" : ""}`} href={`#${e.sayfa}`}>{sayfaAd}</a> : null}
    </li>);
}
