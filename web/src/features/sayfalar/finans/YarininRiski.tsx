/** Faz 2 UX (02.12.2026) — Yarının riski: kesim durumu, yarın beklenen maliyet (tam TL) + aralık çizgisi, saatlik iki panel, kıyaslanabilir program seçenekleri,
 *  önümüzdeki günler tablosu, varsayımlar. Kalibre değilse SAYI YOK (aralık doğrulanmadığı için maliyet çizilmez). Formül yok. */
import { useEffect, useState } from "react";
import { api, ornekKip } from "../../../api/client";
import type { FinansRisk, FinansalEtki as FinansalEtkiT } from "../../../api/types";
import { KAPI_AD, donemGunMetni, gunEnerjisi, kesimDurumu, secenekKapsami, senaryoFarkMetni } from "../../../lib/finansRisk";
import { tlIsaretli, tlTam } from "../../../lib/finansMetin";
import { gunYaz, sonGunYaz, yuzdeTr } from "../../../lib/bicim";
import { Kart, Katla, SatirlarIskeleti, sayiTr } from "../parcalar";
import { KART, Nitelik, saatYaz, sol } from "./ortak";
import { AralikCizgisi } from "./grafik/AralikCizgisi";
import { SaatlikRisk } from "./grafik/SaatlikRisk";
import { ProgramSecenekleri, type Secenek } from "./grafik/ProgramSecenekleri";
import { KUPST_RESMI } from "../../../lib/terimler";   // 2-C (YH-046): mevzuat terimlerinin resmî adı

export function YarininRiski({ o, plantId }: { o: FinansalEtkiT; plantId: string }) {
  const [r, setR] = useState<FinansRisk | null | undefined>(undefined);
  const [simdi, setSimdi] = useState(() => Date.now());
  useEffect(() => { let canli = true; setR(undefined); api.finansRisk(plantId, 3).then((v) => { if (canli) setR(v); }, () => { if (canli) setR(null); }); return () => { canli = false; }; }, [plantId]);
  useEffect(() => { const t = setInterval(() => setSimdi(Date.now()), 60_000); return () => clearInterval(t); }, []);
  const ma = o.maruziyet; const u = o.uretim;
  if (r === undefined) return <div className="akis fem-akis" aria-busy="true"><section className="bolum fem-yuzey"><SatirlarIskeleti satir={5} /></section><span className="gorsel-gizli" role="status">Risk hesabı yükleniyor…</span></div>;
  if (r === null) return <div className="akis fem-akis"><section className="bolum"><div className="bos-durum"><div className="bos-bas">Risk hesabı alınamadı</div><p>{ornekKip ? "Örnek kipte risk hesabı yok." : "Risk ucuna ulaşılamadı; sayfayı yenileyin."}</p></div><KgupBaglari plantId={plantId} u={u} /></section></div>;
  const kesim = kesimDurumu(r.kesim, simdi); const g0 = r.gunler[0]; const ks = r.kgup_senaryolari;
  const e0 = g0 ? gunEnerjisi(g0) : null;   // T4.6 A: program (nokta), enerji aralığı ve kapsam ayrı okunur
  const kapiAd = KAPI_AD[r.kapi.durum] ?? r.kapi.durum_ad ?? r.kapi.durum;
  const fiyatCip = Object.entries(r.fiyat.kaynak_saat).map(([k, v]) => `${sayiTr(v)} saat ${k === "epias_gop" ? "gün öncesi PTF" : k === "epias" ? "EPİAŞ" : "senaryo fiyatı"}`).join(", ");
  // Kıyaslanabilir seçenekler: aynı gün (yarın), aynı senaryo kümesi, KGÜP sapma tutarı DÂHİL → p50, KÜPST'lü kantil, bildirilen. Kural tabanlı kantil KÜPST içermez → ayrı.
  // YH-009: sunucu seçenekleri yarının saatlerinden hesaplar; gün ve saat sayısı başlıkta. Eski sunucuda tutarlar ufkun toplamıdır: alt başlık bunu söyler.
  const sk = secenekKapsami(r, { say: (n) => sayiTr(n), gun: gunYaz, sonGun: sonGunYaz });
  const secenekler: Secenek[] = ks?.durum === "ok" ? ([
    ks.p50 ? { kod: "p50", etiket: "Ortanca (P50) programı", beklenen_tl: ks.p50.beklenen_tl, p10: ks.p50.kantil_tl?.p10 ?? null, p90: ks.p50.kantil_tl?.p90 ?? null, not: "referans program (tahmin ortancası)", referans: true } : null,
    ks.tau_senaryo ? { kod: "tau_senaryo", etiket: `En düşük maliyetli kantil${ks.tau_senaryo.tau != null ? ` (P${Math.round(ks.tau_senaryo.tau * 100)})` : ""}`, beklenen_tl: ks.tau_senaryo.beklenen_tl, p10: ks.tau_senaryo.kantil_tl?.p10 ?? null, p90: ks.tau_senaryo.kantil_tl?.p90 ?? null, not: "aynı senaryo kümesinde beklenen maliyeti en küçükleyen kantil" } : null,
    ks.bildirilen ? { kod: "bildirilen", etiket: `Bildirilen program${ks.bildirilen.saat != null ? ` (${sayiTr(ks.bildirilen.saat)} saat)` : ""}`, beklenen_tl: ks.bildirilen.beklenen_tl, p10: ks.bildirilen.kantil_tl?.p10 ?? null, p90: ks.bildirilen.kantil_tl?.p90 ?? null, not: "KGÜP sayfasından bildirilen" } : null,
  ].filter((x): x is Secenek => x != null)) : [];
  const fark = ks?.durum === "ok" ? ks.fark?.p50_eksi_tau_senaryo_tl ?? null : null;
  return (
    <div className="akis fem-akis">
      <section className="bolum fem-yuzey">
        <div className="fem-izgara">
          <div className="fem-hucre s7">
            <div className="fem-kesim" role="status">
              <span className={`fem-nokta ${kesim.acik ? "iyi" : "notr"}`} aria-hidden="true" />
              <div><div className="fem-etiket">{kesim.baslik}</div><b className="fem-kesim-sure">{kesim.acik ? kesim.sure : `sonraki kesime ${kesim.sure}`}</b><div className="soluk">{kesim.acik ? <>{gunYaz(r.kesim.teslim_gunu)} teslimi; son bildirim {saatYaz(r.kesim.zaman)}.</> : <>{gunYaz(r.kesim.teslim_gunu)} teslimi için son bildirim {saatYaz(r.kesim.zaman)} geçti; sonraki kesim {saatYaz(r.kesim.sonraki_zaman)}.</>} {kesim.alt} <a href={`#kgup/${plantId}`}>KGÜP sayfası</a></div></div>
            </div>
            {!r.kalibre ? (
              <div className="fem-kahraman">
                <span className="fem-etiket">Yarın beklenen maliyet ({g0 ? gunYaz(g0.tarih) : "—"})</span>
                <p className="fem-deger"><span className="fem-deger-yok">Gösterilmez</span></p>
                <p className="fem-ozet-cumle">Tahmin aralığı doğrulanmadığı için maliyet çizilmez. {r.kapi.neden ?? r.kapi.aciklama ?? "Aralık içinde kalan günler kabul sınırında değil."}{r.kapi.picp80 != null ? ` Son ${sayiTr(r.kapi.pencere_gun)} günde aralık içinde kalan pay ${yuzdeTr(r.kapi.picp80, 1)} (kabul ${r.kapi.kabul_araligi?.map((x) => yuzdeTr(x, 0)).join("–") ?? "—"}), ${sayiTr(r.kapi.n_gun)} gün.` : ""}</p>
                <p className="fem-not">Program ve tahmin aralığı bilgi amaçlı aşağıda; tutar yok.</p>
              </div>
            ) : (
              <div className="fem-kahraman">
                <span className="fem-etiket">Yarın beklenen maliyet ({g0 ? gunYaz(g0.tarih) : "—"})</span>
                <p className="fem-deger">{g0?.beklenen_tl == null ? <span className="fem-deger-yok">Hesaplanmadı</span> : <>{tlTam(g0.beklenen_tl)}<small> TL</small></>}</p>
                {g0?.beklenen_tl == null && (e0?.kapsamNot || (ks && ks.durum !== "ok" && ks.neden)) ? <p className="fem-not">{e0?.kapsamNot ?? ks?.neden}</p> : null}
                <div className="fem-kahraman-alt"><Nitelik n="senaryo" /> <span className="soluk">{sayiTr(r.n_senaryo)} senaryo; {fiyatCip}; {kapiAd}</span></div>
                <AralikCizgisi p10={g0?.kantil_tl?.p10 ?? null} p50={g0?.kantil_tl?.p50 ?? null} p90={g0?.kantil_tl?.p90 ?? null} beklenen={g0?.beklenen_tl ?? null} id="fem-aralik" />
                <dl className="fem-olcutler">
                  <div><dt>Dengesizlik kaybı</dt><dd>{g0?.edt_kayip_tl == null ? "—" : `${tlIsaretli(g0.edt_kayip_tl)} TL`}</dd></div>
                  <div><dt title={KUPST_RESMI}>KGÜP sapma tutarı</dt><dd>{g0?.kupst_tl == null ? "—" : `${tlIsaretli(g0.kupst_tl)} TL`}</dd></div>
                  <div><dt>{donemGunMetni(r, (n) => sayiTr(n))}</dt><dd>{r.donem?.beklenen_tl == null ? "—" : `${tlIsaretli(r.donem.beklenen_tl)} TL`}<small>{r.donem?.kantil_tl ? ` (${tlTam(r.donem.kantil_tl.p10)} … ${tlTam(r.donem.kantil_tl.p90)})` : ""}; 24 saatlik programla kıyaslanmaz</small></dd></div>
                </dl>
              </div>)}
          </div>
          <div className="fem-hucre s5">
            <div className="fem-etiket">{e0?.baslik ?? "Program (yarın)"}</div>   {/* RC8-2: kısmi KGÜP durumunda «Yarının üretim tahmini» */}
            <p className="fem-deger kucuk">{e0?.programMwh == null ? "—" : <>{sayiTr(e0.programMwh, 1)}<small> MWh</small></>}</p>
            <p className="fem-not">{e0 ? `${e0.aralik ? `günlük enerji aralığı ${sayiTr(e0.aralik.p10, 1)} – ${sayiTr(e0.aralik.p90, 1)} MWh` : "günlük enerji aralığı hesaplanmadı"}; ${e0.kaynak}` : "gün verisi yok"}</p>
            {e0?.kapsamNot ? <p className="fem-not" role="note">{e0.kapsamNot}.</p> : null}
            <dl className="kunye fem-kunye">
              <div><dt>Gelecek günler</dt><dd>{Object.entries(ma.kaynak).map(([k, v]) => `${sayiTr(v)} saat ${k === "bildirilen" ? "bildirilen KGÜP" : "son tahmin"}`).join(", ") || "program yok"}<span className="kunye-not">{gunYaz(ma.ufuk.bas)} – {sonGunYaz(ma.ufuk.bit)}</span></dd></div>
            </dl>
            <div className="dugme-sira"><a className="dugme dugme-ana" href={`#kgup/${plantId}`}>KGÜP sayfası</a><a className="dugme" href={`#tahminler/${plantId}`}>Tahminler</a></div>
          </div>
        </div>
      </section>
      {r.saatlik.length > 0 && (
        <section className="bolum"><Kart baslik={KART.saatlik.baslik} alt={r.kalibre ? KART.saatlik.alt : "Program ve tahmin aralığı (MWh). Aralık doğrulanmadığı için maliyet paneli boş."}>
          <SaatlikRisk saatlik={r.kalibre ? r.saatlik : r.saatlik.map((s) => ({ ...s, beklenen_tl: null, p90_tl: null }))} id="fem-saatlik" />
        </Kart></section>)}
      <section className="bolum">
        <div className="fem-sira">
          <Kart baslik={sk.ek ? `${KART.secenek.baslik} (${sk.ek})` : KART.secenek.baslik} alt={sk.alt}>
            {!ks || ks.durum !== "ok" ? <div className="bos-durum"><div className="bos-bas">Program seçenekleri gösterilmez</div><p>{ks?.neden ?? r.kapi.neden ?? "Tahmin aralığı doğrulanmadı ya da tahmin aralığı yok."}</p></div> : <>
              <ProgramSecenekleri secenekler={secenekler} id="fem-secenek" />
              <p className="fem-not"><b>Fark (ortanca − en düşük maliyetli kantil):</b> {fark == null ? "hesaplanmadı" : `${tlIsaretli(fark)} TL`}; {senaryoFarkMetni(fark)}. {ks.fark?.not ?? ""}</p>
            </>}
          </Kart>
        </div>
        <Katla ozet={KART.ufuk.baslik} not={`${sayiTr(r.ufuk.gun)} gün; toplam ${r.donem?.beklenen_tl == null || !r.kalibre ? "—" : `${tlIsaretli(r.donem.beklenen_tl)} TL`}`} className="fem-katla">
            <ul className="fem-gunler" aria-label="Önümüzdeki günler, beklenen maliyet">{r.gunler.map((g) => { const pm = gunEnerjisi(g).programMwh; return <li key={g.tarih}><span>{gunYaz(g.tarih)}</span><b>{r.kalibre && g.beklenen_tl != null ? `${tlIsaretli(g.beklenen_tl)} TL` : "—"}</b><span className="soluk">{pm != null ? `${sayiTr(pm, 1)} MWh` : "program yok"}</span></li>; })}</ul>
            <Katla ozet="Gün gün tablo" not="program, aralık, temkinli ve iyimser" className="fem-katla"><div className="grafik-kaydir"><table className="veri sayisal dar">
              <thead><tr><th style={sol}>Gün</th><th>Program (MWh)</th><th>Aralık (MWh)</th><th>Beklenen (TL)</th><th>Temkinli</th><th>İyimser</th></tr></thead>
              <tbody>{r.gunler.map((g) => { const e = gunEnerjisi(g); return <tr key={g.tarih}><td style={sol}>{gunYaz(g.tarih)}<div className="hucre-alt soluk">{e.kaynak}{e.kapsamNot ? `; ${e.kapsamNot}` : ""}</div></td>
                <td className="mono">{e.programMwh != null ? sayiTr(e.programMwh, 1) : "—"}</td><td className="mono">{e.aralik ? `${sayiTr(e.aralik.p10, 1)} – ${sayiTr(e.aralik.p90, 1)}` : "—"}</td>
                <td className="mono">{r.kalibre && g.beklenen_tl != null ? tlIsaretli(g.beklenen_tl) : "—"}</td><td className="mono">{r.kalibre && g.kantil_tl ? tlIsaretli(g.kantil_tl.p10) : "—"}</td><td className="mono">{r.kalibre && g.kantil_tl ? tlIsaretli(g.kantil_tl.p90) : "—"}</td></tr>; })}</tbody>
            </table></div></Katla>
            {ma.nitelik === "senaryo" && ma.aralik_tl ? <Katla ozet="Geçmiş oran göstergesi" not="son dönemin MWh başına net oranının çeyrekleri; dağılım değil, bilgi" className="fem-katla">
              <dl className="kunye fem-kunye">
                <div><dt>Temkinli (çeyrek 1)</dt><dd>{tlIsaretli(ma.aralik_tl.p25)} TL<span className="kunye-not">{tlIsaretli(ma.oran_tl_mwh?.p25)} TL/MWh</span></dd></div>
                <div><dt>Orta (ortanca)</dt><dd>{tlIsaretli(ma.aralik_tl.p50)} TL<span className="kunye-not">{tlIsaretli(ma.oran_tl_mwh?.p50)} TL/MWh</span></dd></div>
                <div><dt>İyimser (çeyrek 3)</dt><dd>{tlIsaretli(ma.aralik_tl.p75)} TL<span className="kunye-not">{tlIsaretli(ma.oran_tl_mwh?.p75)} TL/MWh</span></dd></div>
              </dl><p className="fem-not">{ma.notlar[0]}</p></Katla> : null}
        </Katla>
        <Katla ozet="Varsayımlar ve kaynaklar" not="sistem yönü, fiyat yayılımı, kural sürümü" className="fem-katla">
          <ul className="not-listesi">{ks?.durum === "ok" && ks.tau_kural ? <li>Kural tabanlı kantil{ks.tau_kural.tau_ort != null ? ` (saat başına, ortalama P${Math.round(ks.tau_kural.tau_ort * 100)})` : ""}: beklenen {ks.tau_kural.beklenen_tl == null ? "—" : `${tlIsaretli(ks.tau_kural.beklenen_tl)} TL`}; KGÜP sapma tutarını içermediği için program seçenekleri sıralamasına girmez.</li> : null}<li>Kural {r.kural_surumu ?? "—"}; sistem yönü {r.yon.kaynak === "gecmis" ? `geçmiş ${sayiTr(r.yon.gun)} günden` : "varsayılan"}; fiyat yayılımı {r.fiyat.spread_kaynak === "gecmis" ? "geçmişten" : "varsayılan"}.</li>{r.varsayimlar.map((v) => <li key={v.kod}>{v.metin}</li>)}{r.notlar.map((n) => <li key={n}>{n}</li>)}
            {r.kosu && <li>Tahmin hesabı: {saatYaz(r.kosu.run_at)}{r.kosu.mode ? `, Mod ${r.kosu.mode}` : ""}.</li>}
            <li>Aralık kapısı: {kapiAd}{r.kapi.picp80 != null ? ` (aralık içinde kalan pay ${yuzdeTr(r.kapi.picp80, 1)}, ${sayiTr(r.kapi.n_gun)} gün)` : ""}.</li></ul>
        </Katla>
      </section>
    </div>);
}

function KgupBaglari({ plantId, u }: { plantId: string; u: FinansalEtkiT["uretim"] }) {
  return <p className="fem-not" style={{ marginTop: 12 }}>Bu dönemin programı: {u.planlanan.kaynak_etiket}. <a href={`#kgup/${plantId}`}>KGÜP sayfası</a></p>;
}
