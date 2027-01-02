import { lazy, Suspense, useEffect, useState } from "react";
import { api, ayniysaEskisi, bellekten, rolum, secimYaz } from "../../api/client";
import type { FinansDonemTur, PortfoyGenelT, PortfoyKisa, PortfoyNetlesmeT, PortfoyProgramT, PortfoyUyelikT } from "../../api/types";
import { donemEtiket, varsayilanDonem } from "../../lib/donem";
import { gunEkle, PIYASA_TZ, yerelGun } from "../../lib/takvim";   // T4.5-C (F-16): portföy günü piyasa dilimindedir (sunucu: IST_AD)
import { SEKMELER, TUR_ACIKLAMA, TUR_AD, durumHapi, turSinifi, type PortfoySekme } from "../../lib/portfoyMetin";
import { ModulNotu } from "./Abonelik";
import { AlanUst } from "./portfoy/AlanUst";
import { GenelBakis } from "./portfoy/GenelBakis";
import { useSantralSiniflari } from "../../lib/useSantralSiniflari";   // YH-013: santral satırı rozeti için sınıf eşlemesi
import { RiskProgram } from "./portfoy/RiskProgram";
import { NetlesmeMaliyet } from "./portfoy/NetlesmeMaliyet";
import { UyelikSozlesme, type CekmeceTuru } from "./portfoy/UyelikSozlesme";
import { UyelikCekmecesi } from "./portfoy/UyelikCekmecesi";
import { P6_DERLEMEDE_ACIK } from "../../lib/p6-anahtar";
// P6 V2: portföy işlemleri alanı. Derleme anahtarı kapalıyken (varsayılan) parça hiç indirilmez; açıkken de yalnız sunucu paketi açık bildirirse çizilir.
const P6Alani = lazy(() => import("./portfoy/p6/P6Alani").then((m) => ({ default: m.P6Alani })));
const P6GelenTalepler = lazy(() => import("./portfoy/p6/P6Alani").then((m) => ({ default: m.P6GelenTalepler })));
import { AlanIskeleti, Bos, Hata, Yuzey, type Yuk } from "./portfoy/ortak";
import { TL_KAPALI_NOTU, tlGorur } from "../../lib/rol";   // R4 (kalan izleyici TL yüzeyleri): tek rol yardımcısı

/** Faz 3 tur 2 P7 (04.12.2026) — «Portföy» sayfası: DSG, toplayıcı ve analitik portföyleri tek sayfada, dört alanla (03 §2): Genel bakış › Risk ve program ›
 *  Netleşme ve maliyet › Üyelik ve sözleşmeler. Kök yalnız durum, bayat-önce efektleri ve üst şerit (AlanUst); alanlar features/sayfalar/portfoy/*.
 *  Her alan tek uçtan beslenir (portfoyGenel/portfoyProgram/portfoyNetlesme/portfoyUyelik); sekme değişince yalnız o alanın ucu istenir, bellekte varsa anında çizilir
 *  (ayniysaEskisi ile aynı veri yeniden çizdirmez). Formlar çekmecede; kayıt yalnız kullanıcı eliyle. Eski «Portföy» sayfası (Portfoy.tsx) kaldırıldı; kiracı geneli için
 *  «Tüm santrallerim» sanal portföyü sunucu tarafında sonra gelir — bu turda yalnız seçili portföy (boş durum bunu söyler). Dürüstlük: eksik değer «—», 0 uydurulmaz;
 *  TL senaryoları yalnız API üç şartı sağladığında; dağılım onaysız üyelik ya da doğrulanmamış sözleşmede «varsayımsal». */
const SEKME_ANAHTAR = "pvq_pf_sekme";
const sekmeOku = (): PortfoySekme => { try { const v = localStorage.getItem(SEKME_ANAHTAR); return (SEKMELER.some((s) => s.kod === v) ? v : "genel") as PortfoySekme; } catch { return "genel"; } };
const sekmeYaz = (v: PortfoySekme) => { try { localStorage.setItem(SEKME_ANAHTAR, v); } catch { /* özel pencere */ } };
const bugunIso = () => yerelGun(new Date(), PIYASA_TZ);
const yarinIso = () => gunEkle(bugunIso(), 1);
const PANEL_ID = "pf-panel";
const yukle = <T,>(p: Promise<T | null>, set: (f: (e: Yuk<T>) => Yuk<T>) => void, acik: () => boolean) =>
  p.then((v) => { if (acik()) set((e) => (v ? ayniysaEskisi(e ?? undefined, v) : v)); }, () => { if (acik()) set((e) => e ?? null); });   // tazeleme düşerse bellekteki kalır

export function Portfoyler() {
  const siniflar = useSantralSiniflari();   // YH-013
  const yazabilir = rolum() === "admin" || rolum() === "editor"; const yonetici = rolum() === "admin";
  const tlAcik = tlGorur(rolum());   // R4: izleyicide tutar çizilmez; «Netleşme ve maliyet» sekmesi istek atmaz (sunucu da tutar alanlarını düşer)
  const [liste, setListe] = useState<Yuk<PortfoyKisa[]>>(() => bellekten.portfoyler());   // bayat-önce
  const [secili, setSecili] = useState<string>(() => localStorage.getItem("pvq_portfoy") ?? "");
  const [tur, setTur] = useState<FinansDonemTur>("ay");
  const [kod, setKod] = useState<string>(() => varsayilanDonem("ay"));   // varsayılan son tam ay (piyasa dilimi)
  const [sekme, setSekme] = useState<PortfoySekme>(sekmeOku);
  const [senaryo, setSenaryo] = useState("taslak"); const [anahtar, setAnahtar] = useState<string | null>(null);
  const [genel, setGenel] = useState<Yuk<PortfoyGenelT>>(() => (secili ? bellekten.portfoyGenel(secili, kod) : undefined));
  const [program, setProgram] = useState<Yuk<PortfoyProgramT>>(() => (secili ? bellekten.portfoyProgram(secili, "yarin") : undefined));
  const [netlesme, setNetlesme] = useState<Yuk<PortfoyNetlesmeT>>(() => (secili ? bellekten.portfoyNetlesme(secili, kod, anahtar) : undefined));
  const [uyelik, setUyelik] = useState<Yuk<PortfoyUyelikT>>(() => (secili ? bellekten.portfoyUyelik(secili) : undefined));
  const [cekmece, setCekmece] = useState<{ tur: CekmeceTuru; acanId: string } | null>(null);
  const [yenile, setYenile] = useState(0);

  useEffect(() => {
    let acik = true; setListe(bellekten.portfoyler());
    api.portfoyler().then((l) => { if (!acik) return; setListe(l); if (l && l.length && !l.some((p) => p.id === secili)) setSecili(l[0].id); }, () => { if (acik) setListe((e) => e ?? null); });
    return () => { acik = false; };
  }, [yenile]);   // eslint-disable-line react-hooks/exhaustive-deps -- seçim yalnız ilk listede düzeltilir
  useEffect(() => {   // Genel bakış alanı + üst şerit (kurulu güç, santral sayısı) her sekmede
    if (!secili) return; secimYaz("pvq_portfoy", secili);   // T4.5: seçim ortak depoya yalnız geçerli oturumun sekmesinden yazılır
    let acik = true; setGenel(bellekten.portfoyGenel(secili, kod));
    // 14.12 P-A: iki aşamalı — hafif parça (kpi/finans/üretim/santraller) önce çizilir; ek parça (yarın beklentisi + eylemler) gelince birleştirilir.
    // Hafif yanıt tam yanıtın alt kümesidir (aynı sayılar); ek gelmeden «yükleniyor» görünür, sayı uydurulmaz.
    yukle(api.portfoyGenelHafif(secili, kod), setGenel, () => acik);
    api.portfoyGenelEk(secili, kod).then((ek) => {
      if (!acik || !ek || ek.durum !== "ok") return;
      setGenel((e) => (e && e.durum === "ok" ? { ...e, kpi: e.kpi ? { ...e.kpi, yarin: ek.kpi?.yarin ?? e.kpi.yarin } : e.kpi, eylemler: ek.eylemler ?? e.eylemler, eylem_notu: ek.eylem_notu ?? null,
                                               meta: { ...(e.meta ?? {}), parca: "tam" } } : e));
    }, () => { if (acik) setGenel((e) => (e && e.durum === "ok" ? { ...e, eylem_notu: "Öneriler alınamadı; sayfayı yenileyin.", meta: { ...(e.meta ?? {}), parca: "hafif_hata" } } : e)); });
    return () => { acik = false; };
  }, [secili, kod, yenile]);
  useEffect(() => {
    if (!secili || sekme !== "risk") return;
    let acik = true; setProgram(bellekten.portfoyProgram(secili, "yarin")); yukle(api.portfoyProgram(secili, "yarin"), setProgram, () => acik);
    return () => { acik = false; };
  }, [secili, sekme, yenile]);
  useEffect(() => {
    if (!secili || sekme !== "maliyet" || !tlAcik) return;
    let acik = true; setNetlesme(bellekten.portfoyNetlesme(secili, kod, anahtar)); yukle(api.portfoyNetlesme(secili, kod, anahtar), setNetlesme, () => acik);
    return () => { acik = false; };
  }, [secili, kod, anahtar, sekme, yenile, tlAcik]);
  useEffect(() => {
    if (!secili || sekme !== "uyelik") return;
    let acik = true; setUyelik(bellekten.portfoyUyelik(secili)); yukle(api.portfoyUyelik(secili), setUyelik, () => acik);
    return () => { acik = false; };
  }, [secili, sekme, yenile]);

  const turDegis = (t: FinansDonemTur) => { setTur(t); setKod(varsayilanDonem(t)); };
  const sekmeDegis = (v: PortfoySekme) => { setSekme(v); sekmeYaz(v); };
  const portfoyDegis = (id: string) => { setSecili(id); setAnahtar(null); setSenaryo("taslak"); };
  const cekmeceKapat = () => { const id = cekmece?.acanId; setCekmece(null); if (id) requestAnimationFrame(() => document.getElementById(id)?.focus()); };   // odak açan düğmeye döner (boyut değişse de kimlikle)
  const yenileVeKapat = () => { setYenile((n) => n + 1); };

  if (liste === undefined) return <div className="pf"><header className="pf-bas"><h1 className="pf-baslik">Portföy</h1></header><ModulNotu kod="portfoy_dsg" /><AlanIskeleti santral={null} bolumler={[{ baslik: "Durum", satir: 4 }, { baslik: "Finansal sonuç", satir: 5 }]} /></div>;
  if (liste === null) return <div className="pf"><header className="pf-bas"><h1 className="pf-baslik">Portföy</h1></header><Hata baslik="Portföy listesi alınamadı" metin="Bağlantı kurulamadı ya da yanıt gelmedi; sayfayı yenileyin, sorun sürerse Hakkında sayfasındaki hizmet sağlığına bakın." /></div>;
  if (liste.length === 0) return (
    <div className="pf"><header className="pf-bas"><h1 className="pf-baslik">Portföy</h1></header><ModulNotu kod="portfoy_dsg" />
      <Yuzey><Bos baslik="Henüz portföy tanımlamadınız" rol="status">
        <p>Santrallerinizi bir dengeden sorumlu gruba, bir toplayıcı portföyüne ya da yalnız izleme için analitik bir portföye ekleyin. Tür, hangi hesapların uygulanacağını belirler: netleşme yalnız DSG ve toplayıcıda vardır.</p>
        <ul className="not-listesi">{(["dsg", "toplayici", "analitik"] as const).map((t) => <li key={t}><b style={{ fontWeight: 600 }}>{TUR_AD[t]}:</b> {TUR_ACIKLAMA[t]}</li>)}</ul>
        <p>Bütün santrallerinizi kapsayan hazır bir görünüm («Tüm santrallerim») bu sürümde yok; yalnız tanımladığınız portföyler gösterilir.</p>
        {yazabilir ? <button type="button" id="pf-ilk-portfoy" className="dugme dugme-ana" onClick={() => setCekmece({ tur: "portfoy", acanId: "pf-ilk-portfoy" })}>Portföy tanımla</button> : <p>Portföyü kuruluşunuzun editör ya da yönetici yetkili kullanıcısı tanımlar.</p>}
      </Bos></Yuzey>
      {P6_DERLEMEDE_ACIK && <Suspense fallback={null}><P6GelenTalepler rol={rolum()} /></Suspense>}
      {cekmece && <UyelikCekmecesi tur={cekmece.tur} portfoy={null} portfoyTuru="dsg" uyelikler={[]} onKapat={cekmeceKapat} onBitti={yenileVeKapat} />}
    </div>);

  const p = liste.find((x) => x.id === secili) ?? liste[0]; const ts = turSinifi(p.tur);
  const g = genel && genel.durum === "ok" ? genel : null;
  const katilimci = g?.santraller ? new Set(g.santraller.map((s) => s.katilimci).filter(Boolean)).size : null;
  const hap = durumHapi(ts, netlesme && netlesme.durum === "ok" ? netlesme.mutabakat?.durum : null);
  const donemAd = g?.donem?.etiket ?? donemEtiket(kod);
  const santralSayisi = g?.kpi?.santral ?? p.uye_sayisi;
  const varsayimlar = (
    <><h3>Bu sayfadaki hesabın dayanakları</h3><p>Formüller Finansal etki motorundan gelir; portföy katmanı yalnız toplar, netleştirir ve dağıtır.</p>
      <dl className="kunye">
        <div><dt>Santral sonuçları</dt><dd>Finansal etki kayıtlı sonuçları<span className="kunye-not"> aynı saat kümesi, aynı işaret sözleşmesi</span></dd></div>
        <div><dt>Portföy aralığı</dt><dd>Santraller arası bağımlılıkla birleştirilir<span className="kunye-not"> bağımsızlık varsayılmaz; son günlerin gün öncesi hatalarından</span></dd></div>
        <div><dt>Maliyet senaryosu</dt><dd>Yalnız üç şart birlikte sağlanınca<span className="kunye-not"> aynı yayın kuralı ve ufuk; saatlik ve günlük toplam aralık sınavı</span></dd></div>
        {ts === "dsg" && <div><dt>Üye eşiği</dt><dd>Yürürlükteki kural<span className="kunye-not"> 2026'da %5; 1 Ocak 2027'den %4,9 (Karar 15046)</span></dd></div>}
        <div><dt>Tutarlar</dt><dd>Ön hesap<span className="kunye-not"> EPİAŞ uzlaştırma sonucu ya da fatura değildir</span></dd></div>
      </dl></>);
  return (
    <div className="pf">
      <AlanUst liste={liste} secili={p} onSecili={portfoyDegis} onYeniPortfoy={(id) => setCekmece({ tur: "portfoy", acanId: id })} yazabilir={yazabilir}
        tur={tur} kod={kod} onTur={turDegis} onKod={setKod} yarinGun={program && program.durum === "ok" ? program.gun ?? yarinIso() : yarinIso()}
        sekme={sekme} onSekme={sekmeDegis} hap={hap} onHap={() => sekmeDegis("maliyet")} panelId={PANEL_ID}
        mw={g?.kpi?.kurulu_mw ?? null} santral={santralSayisi} katilimci={katilimci} sorumlu={p.kurulus_ad} varsayimlar={varsayimlar} />
      <ModulNotu kod="portfoy_dsg" />
      <div id={PANEL_ID} className="sekme-panel" role="tabpanel" aria-labelledby={`${PANEL_ID}-h2`}>
        <h2 id={`${PANEL_ID}-h2`} className="gorsel-gizli">{SEKMELER.find((t) => t.kod === sekme)?.ad}</h2>
        {sekme === "genel" && <GenelBakis g={genel} tur={ts} donemAd={donemAd} santralSayisi={santralSayisi} git={sekmeDegis} siniflar={siniflar} tl={tlAcik} />}
        {sekme === "risk" && <RiskProgram p={program} tur={ts} portfoyId={p.id} senaryo={senaryo} onSenaryo={setSenaryo} santralSayisi={santralSayisi} tl={tlAcik} />}
        {sekme === "maliyet" && (tlAcik ? <NetlesmeMaliyet n={netlesme} tur={ts} donemAd={donemAd} anahtar={anahtar} onAnahtar={setAnahtar} santralSayisi={santralSayisi} />
          : <Yuzey><Bos baslik="Netleşme ve maliyet gösterilmiyor" rol="status"><p>{TL_KAPALI_NOTU}</p></Bos></Yuzey>)}
        {sekme === "uyelik" && <UyelikSozlesme u={uyelik} tur={ts} yazabilir={yazabilir} yonetici={yonetici} santralSayisi={santralSayisi} bugun={bugunIso()} portfoyId={p.id} onCekmece={(t, id) => setCekmece({ tur: t, acanId: id })} onYenile={yenileVeKapat} />}
      </div>
      {P6_DERLEMEDE_ACIK && <Suspense fallback={null}><P6Alani key={p.id} portfoyId={p.id} portfoyTuru={ts} rol={rolum()} bugun={bugunIso()} /></Suspense>}
      {cekmece && <UyelikCekmecesi tur={cekmece.tur} portfoy={p} portfoyTuru={ts} uyelikler={uyelik && uyelik.durum === "ok" ? uyelik.uyelikler : []} onKapat={cekmeceKapat} onBitti={yenileVeKapat} />}
    </div>
  );
}
