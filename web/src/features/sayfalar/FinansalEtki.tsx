import { useEffect, useRef, useState } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { api, bellekten, rolum } from "../../api/client";
import { tlGorur, TL_KAPALI_NOTU } from "../../lib/rol";   // Rapor Faz 0 (R4)
import type { FinansalEtki as FinansalEtkiT, FinansalEtkiGecmis, FinansDonemTur, FinansMercekAd, SantralKisa } from "../../api/types";
import { donemAdresi, donemEtiket, donemSorgusu, donemSurenNotu, varsayilanDonem } from "../../lib/donem";
import { PIYASA_TZ } from "../../lib/takvim";
import { ayarAdi } from "../../lib/olcumKaynagi";   // YH-003: üretim girdisi ayarının ekrandaki adı («tesis ölçümü»)
import { gunYaz, sonGunYaz } from "../../lib/bicim";
import { SEKMELER, durumHapi, tlIsaretli, type FemSekme } from "../../lib/finansMetin";
import { Kart, YerTutucu, sayiTr } from "./parcalar";
import { ModulNotu } from "./Abonelik";
import { useAbonelik } from "../../lib/abonelik";   // v2.609 (Faz 6 F6-D): kapalı özellik notu (uyarı kipi)
import { FemUst, type FemAyar } from "./finans/FemUst";
import { DonemSonucu } from "./finans/DonemSonucu";
import { PortfoySonucu } from "./finans/PortfoySonucu";
import { YarininRiski } from "./finans/YarininRiski";
import { MutabakatSekmesi } from "./finans/MutabakatSekmesi";
import { cerceve } from "./finans/cerceve";
import { Nitelik, saatYaz, sol, type Baglam } from "./finans/ortak";

/** v2.584 (Faz 2 F2-F) → Faz 2 UX (02.12.2026) — Finansal etki: seçilen dönemde planlanan ve gerçekleşen üretim, sapma ve tahmini mali karşılığı.
 *  Var olan hesapların (dengesizlik, KGÜP sapma tutarı, tarife, YEKDEM, kayıp ayrışımı, mutabakat) aynı saat kümesinde derlenmiş hâlidir; formül yazmaz.
 *  Üç alan: Dönem sonucu › Yarının riski › Mutabakat (sekme kodları ve pvq_fem_sekme anahtarı değişmez). «Abonelik değeri» Dalga 2-A ile (YH-024,
 *  27.12.2026) sekme listesinden çıktı; saklı eski seçim «Dönem sonucu»na düşer (sekmeOku listede olmayan kodu kabul etmez). Kök yalnız durum, bayat-önce efekti ve
 *  üst bölge; bölümler features/sayfalar/finans/*. İşaret: artı santral lehine (alacak), eksi aleyhine (borç). Toplama yalnız satış geliri, dengesizlik ve KGÜP
 *  sapma tutarı girer; resmî satırlar, DSG, göstergeler, üretim düşüklüğü ve ileriye dönük maruziyet yan yana gösterilir, toplanmaz (çift sayım yok). */
type Sekme = FemSekme;
const SEKME_ANAHTAR = "pvq_fem_sekme";
const sekmeOku = (): Sekme => { try { const v = localStorage.getItem(SEKME_ANAHTAR); return (SEKMELER.some((s) => s.kod === v) ? v : "ozet") as Sekme; } catch { return "ozet"; } };
const sekmeYaz = (v: Sekme) => { try { localStorage.setItem(SEKME_ANAHTAR, v); } catch { /* özel pencere */ } };

/** YH-010: adresteki dönem anahtarını (`?donem=`) siler — sayfadan çıkarken ve dönem elle değişince; adres seçimle çelişmez, geçmişe kayıt eklenmez. */
const donemParametresiSil = () => { const l = window.location; const hedef = donemAdresi(l.pathname, l.search, l.hash, null); if (hedef !== l.pathname + l.search + l.hash) history.replaceState(history.state, "", hedef); };

/** 18.11: bellekteki sonuç — pozisyon «program» ise finansal etki, değilse senaryo yolu (api.* ile aynı yol kurucular); bileşen dışında, efekt bağımlılığı olmasın diye saf. */
const bellektekiSonuc = (plantId: string, kod: string, uretim: string | null, pozisyon: "program" | "uretim") =>
  pozisyon === "program" ? bellekten.finansalEtki(plantId, kod, uretim) : bellekten.finansalEtkiSenaryo(plantId, kod, pozisyon, null, uretim);
/** T4.2: bellekteki sonuç seçilen dönemi taşımıyorsa yok sayılır (bayat-önce yalnız doğru dönem için); undefined → iskelet, istek yine atılır */
const donemUyumlu = (v: FinansalEtkiT | undefined, kod: string): FinansalEtkiT | undefined => v && v.donem && v.donem.kod === kod ? v : undefined;
/** T4.3 (F-04): istek bağlamı anahtarı — santral · dönem · üretim girdisi · pozisyon; bileşen dışında saf (efekt bağımlılığı olmasın) */
const bagAnahtar = (p: string, k: string, u: string | null, poz: "program" | "uretim") => `${p}|${k}|${u ?? ""}|${poz}`;

/** Rapor Faz 0, karar R4 (29.12.2026): finansal tutarı yalnız Yönetici ve Editör görür. İzleyicide sayfa istek ATMAZ (uçlar 403 döner) ve nedenini
 *  yazar; kancalı asıl sayfa ayrı bileşendedir (koşullu dönüş kanca sırasını bozmasın). */
export function FinansalEtki(p: { plantId: string; santraller?: SantralKisa[]; onSantral?: (id: string) => void }) {
  if (!tlGorur(rolum())) {
    return (
      <div className="fem">
        <h1 className="fem-baslik">Finansal etki</h1>
        <Kart baslik="Bu rolde gösterilmez"><p className="t-ikincil" role="note" style={{ margin: 0 }}>{TL_KAPALI_NOTU}</p></Kart>
      </div>);
  }
  return <FinansalEtkiSayfasi {...p} />;
}

function FinansalEtkiSayfasi({ plantId, santraller = [], onSantral }: { plantId: string; santraller?: SantralKisa[]; onSantral?: (id: string) => void }) {
  const ds = useDamgaSurumu();
  // T4.5-C (F-16): dönem «bugün»ü cihazın değil SANTRALİN dilimindedir (sunucu: finansal_etki_service.donem → plants.tz); liste henüz yoksa piyasa dilimi
  const santralTz = santraller.find((x) => x.id === plantId)?.tz || PIYASA_TZ;
  // YH-010 (kapsamlı ürün denetimi G7-B18): Genel bakış bağlantısı bandın dönemini adreste taşır (`?donem=2026-12`); geçerli ve seçicide olan dönemse sayfa
  // o dönemle ve «Dönem sonucu» sekmesiyle açılır (banttaki tutarın sayfası). Bir kez, açılışta okunur; kayıtlı sekme tercihi ezilmez.
  const [gelen] = useState(() => donemSorgusu(window.location.search, new Date(), santralTz));
  const [tur, setTur] = useState<FinansDonemTur>(gelen?.tur ?? "ay");
  const [kod, setKod] = useState<string>(() => gelen?.kod ?? varsayilanDonem("ay", new Date(), santralTz));   // varsayılan son tam ay
  useEffect(() => donemParametresiSil, []);   // sayfadan çıkınca adreste dönem anahtarı kalmaz
  const [uretim, setUretim] = useState<string | null>(null);
  const [pozisyon, setPozisyon] = useState<"program" | "uretim">("program");
  const [sekme, setSekme] = useState<Sekme>(() => (gelen ? "ozet" : sekmeOku()));
  const [mercek, setMercek] = useState<FinansMercekAd>("nakit");           // F0 K1: varsayılan nakit (C1)
  const [kapsam, setKapsam] = useState<"santral" | "portfoy">("santral");  // F1: santral / portföy görünümü (aynı dönem)
  // 18.11 Finansal etki (Grup 1): sonuç BAYAT-ÖNCE (santral/dönem/üretim/pozisyon geçişinde bellekte olan anında, ağdan tazelenir; tazeleme düşerse bellekteki kalır).
  // Faz 2 UX: geç gelen yanıt güncel seçimi ezmez (acik bayrağı); tek üst bölge kökü, yalnız gövde iskeletten içeriğe geçer.
  const [oHam, setO] = useState<FinansalEtkiT | null | undefined>(() => donemUyumlu(bellektekiSonuc(plantId, kod, uretim, pozisyon), kod));
  // T4.3 (F-04): sonuç kendi istek bağlamına (santral · dönem · üretim · pozisyon) bağlıdır; bağlam değişince efekt çalışmadan önceki karede bile eski sonuç çizilmez
  const anahtar = bagAnahtar(plantId, kod, uretim, pozisyon); const anahtarRef = useRef(anahtar);
  const o = anahtarRef.current !== anahtar ? undefined : oHam === null ? null : donemUyumlu(oHam, kod);   // T4.2: çizim anında da yalnız seçili dönemin sonucu — dönem/santral değişiminde eski sonuç yeni başlıkla bir kare bile görünmez (efekt beklenmez); T4.4 (F-20): HATA / BOŞ durumu (null) da bağlama bağlı — önceki santralın ya da dönemin hata görünümü yeni başlık altında bir kare bile çizilmez
  const [gecmisHam, setGecmis] = useState<FinansalEtkiGecmis | null | undefined>(undefined);
  const gecmis = anahtarRef.current === anahtar ? gecmisHam : undefined;   // T4.3 (F-04): iskelet karesinde bile eski santralın geçmişi yeni başlık altında çizilmez
  const [gecmisAcik, setGecmisAcik] = useState(false);
  const gecmisAcikRef = useRef(false);
  const [hataKodu, setHataKodu] = useState<string | null>(null);   // hata türü ayrılır (geçersiz dönem / sunucu / ağ); bellekte sonuç varsa o kalır, hata gösterilmez
  const [yenile, setYenile] = useState(0);   // T4 (19.12): hata ve dönem uyuşmazlığında «yeniden dene» aynı seçimle isteği tekrarlar
  useEffect(() => {
    let acik = true; anahtarRef.current = bagAnahtar(plantId, kod, uretim, pozisyon); setO(donemUyumlu(bellektekiSonuc(plantId, kod, uretim, pozisyon), kod)); setGecmis(undefined); setHataKodu(null);   // T4.2: bellekteki yanlış dönem kaydı da gösterilmez; T4.3: bağlam anahtarı güncellenir
    if (gecmisAcikRef.current) api.finansalEtkiGecmis(plantId, kod).then((v) => { if (acik) setGecmis(v); }, () => { if (acik) setGecmis(null); });
    const istek = pozisyon === "program" ? api.finansalEtki(plantId, kod, uretim) : api.finansalEtkiSenaryo(plantId, kod, pozisyon, null, uretim);
    istek.then((v) => {
      if (!acik) return;
      // T4 (19.12, dış inceleme F1): yanıtın dönemi seçilen dönemle aynı olmalı — aksi hâlde tutar yanıltıcıdır, gizlenir ve yenileme sunulur
      // (seçici Haziran derken Ekim sonucunun gösterildiği örnek-kip kusuru; gerçek API'de bayat/karışan yanıt için de geçerli). Santral geçişi: bellek anahtarı santral kodunu içerir.
      if (!v || !v.donem || v.donem.kod !== kod) { api.finansalEtkiUnut(plantId, kod, pozisyon, uretim); setO(null); setHataKodu("donem_uyumsuz"); return; }   // T4.2: kayıt unutulur → «yenile» ağa çıkar; dönem bilgisi eksik yanıt da gösterilmez
      setO(v);
    }, (h: unknown) => { if (acik) { setO((e) => e ?? null); setHataKodu(hataKoduOku(h)); } });
    return () => { acik = false; };
  }, [plantId, kod, uretim, pozisyon, ds, yenile]);
  const turDegis = (t: FinansDonemTur) => { donemParametresiSil(); setTur(t); setKod(varsayilanDonem(t, new Date(), santralTz)); };
  const gecmisAc = () => { if (gecmis !== undefined) return; const k = anahtar; api.finansalEtkiGecmis(plantId, kod).then((v) => { if (anahtarRef.current === k) setGecmis(v); }, () => { if (anahtarRef.current === k) setGecmis(null); }); };   // T4.3 (F-04): geç gelen eski geçmiş yanıtı yeni bağlamı ezmez
  const ayar: FemAyar = { uretim, pozisyon, kapsam };
  const ayarDegis = (a: Partial<FemAyar>) => { if (a.uretim !== undefined) setUretim(a.uretim); if (a.pozisyon) setPozisyon(a.pozisyon); if (a.kapsam) setKapsam(a.kapsam); };
  const gecmisDetay = (
    <details className="katla fem-katla" open={gecmisAcik} onToggle={(e) => { gecmisAcikRef.current = e.currentTarget.open; setGecmisAcik(e.currentTarget.open); if (e.currentTarget.open) gecmisAc(); }}>
      <summary><span className="katla-ad">Kayıtlı sürümler ve varsayımların geçmişi</span></summary>
      <div className="katla-govde">
      {!gecmisAcik ? null : gecmis === undefined ? <YerTutucu yukseklik={48} /> : gecmis === null ? <p className="fem-not">Sürüm listesi alınamadı.</p> : gecmis.surumler.length === 0 ? <p className="fem-not">Bu dönem için kayıtlı sürüm yok; gece hesabı ilk kaydı oluşturur.</p> : (
        <div className="grafik-kaydir"><table className="veri sayisal dar">
          <thead><tr><th style={sol}>Hesap zamanı</th><th>Toplam (TL)</th><th style={sol}>Nitelik</th><th style={sol}>Üretim girdisi</th><th style={sol}>Kural</th></tr></thead>
          <tbody>{gecmis.surumler.map((s) => <tr key={s.id}><td style={sol}>{saatYaz(s.hesap_zamani)}</td><td className="mono">{tlIsaretli(s.toplam?.tutar_tl)}</td><td style={sol}><Nitelik n={s.toplam?.nitelik ?? "eksik"} kucuk /></td><td style={sol}>{ayarAdi(s.uretim_girdisi)}</td><td style={sol} className="kimlik">{String((s.varsayimlar as { kural_surumu?: string | null }).kural_surumu ?? "—")}</td></tr>)}</tbody>
        </table></div>)}
      </div>
    </details>);
  const senaryo = o?.meta.senaryo;
  const sekmeDegis = (v: Sekme) => { setSekme(v); sekmeYaz(v); };
  const panelId = "fem-panel";
  const ctx: Baglam = { plantId, kod, mercek, setMercek, kapsam, setKapsam, gecmisDetay, onSantral: (id) => { if (onSantral) onSantral(id); setKapsam("santral"); }, sekmeyeGit: sekmeDegis };
  const hap = durumHapi(o?.uzlastirma, kapsam);
  const abonelik = useAbonelik();
  // T4.3 (F-02): kayıt penceresi boşsa (gece hesabı henüz yok) aralık yerine durum yazılır; kapanmış ama henüz hesaplanmamış dönem «süren» değildir
  const donemAraligi = o ? (o.donem.saat === 0 ? `${gunYaz(o.donem.bas)} – gece hesabı henüz yok, 0 saat` : `${gunYaz(o.donem.bas)} – ${sonGunYaz(o.donem.bit)}${donemSurenNotu(o.donem)}, ${sayiTr(o.donem.saat)} saat`) : null;
  return (
    <div className="fem">
      <FemUst plantId={plantId} santraller={santraller} onSantral={onSantral} tur={tur} kod={kod} onTur={turDegis} onKod={(k) => { donemParametresiSil(); setKod(k); }} donemAraligi={donemAraligi}
        ayar={ayar} onAyar={ayarDegis} sekme={sekme} onSekme={sekmeDegis} hap={hap} onHap={() => sekmeDegis("mutabakat")} panelId={panelId} />
      {abonelik === undefined ? <p className="form-not" style={{ margin: "0 0 12px", minHeight: 20 }} aria-hidden="true" /> : <ModulNotu kod="finansal_etki" />}{/* Faz 2 UX K8: not asenkron gelir; yüklenirken yer ayrılır (CLS 0,018 → 0) */}
      {senaryo ? <p className="fem-serit dikkat fem-senaryo-serit"><span className="fem-serit-ad">Senaryo</span><span>{senaryo.etiket}. {senaryo.not}</span></p> : null}
      <div id={panelId} className="sekme-panel fem-panel" role="tabpanel" aria-labelledby={`${panelId}-h2`}>
        <h2 id={`${panelId}-h2`} className="gorsel-gizli">{SEKMELER.find((t) => t.kod === sekme)?.ad}</h2>{/* Faz 2 UX K9 (axe heading-order): h1 › h2 › kart h3 */}
        {o === undefined ? cerceve(kod, gecmisDetay, sekme) : o === null ? <FinansalEtkiHata kodu={hataKodu} donem={donemEtiket(kod)} onYenile={() => setYenile((n) => n + 1)} /> : icerik(o, ctx, sekme)}
      </div>
    </div>
  );
}

/** Yüklenmiş sonuç — sekmeye göre bölümler. Portföy kapsamı yalnız Dönem sonucu alanında (aynı dönem). */
function icerik(o: FinansalEtkiT, ctx: Baglam, sekme: Sekme) {
  if (sekme === "ozet") return ctx.kapsam === "portfoy" ? <PortfoySonucu kod={ctx.kod} onSantral={ctx.onSantral} /> : <DonemSonucu o={o} ctx={ctx} />;
  if (sekme === "risk") return <>{ctx.kapsam === "portfoy" ? <p className="fem-not">Yarının riski santral bazında hesaplanır; portföy kapsamı yalnız dönem sonucuna uygulanır.</p> : null}<YarininRiski o={o} plantId={ctx.plantId} /></>;
  return <MutabakatSekmesi o={o} ctx={ctx} />;
}

/** api/client getir: hata iletisi «<durum> <yol>» ile başlar; ağ hatası (TypeError) kodsuz. */
const hataKoduOku = (h: unknown): string | null => (h instanceof Error ? /^(\d{3}) / .exec(h.message)?.[1] : null) ?? null;

/** Yanıt alınamadı: yükleme (çerçeve), boş veri (bölüm içi «boş durum»), eksik ölçüm (kapsam/«Hesaplanmadı») ve hesap hatası ayrı dillerde;
 *  burası yalnız SONUCUN HİÇ gelmediği durum. Bellekte önceki sonuç varsa bu görünmez (bayat-önce). */
function FinansalEtkiHata({ kodu, donem, onYenile }: { kodu: string | null; donem: string; onYenile: () => void }) {
  const gecersiz = kodu === "400" || kodu === "404" || kodu === "422";
  const sunucu = kodu != null && kodu !== "donem_uyumsuz" && kodu >= "500";
  if (kodu === "donem_uyumsuz") return (   // T4 (19.12): yanıt dönemi ≠ seçilen dönem → tutar gösterilmez
    <div className="bos-durum fem-hata" role="alert">
      <div className="bos-bas">Dönem uyuşmazlığı: sonuç gösterilmedi</div>
      <p>Sunucu, seçtiğiniz {donem} dönemi yerine başka bir dönemin sonucunu döndürdü. Yanıltıcı olmaması için tutar gizlendi; dönem verisini yenileyin, sürerse sistem yöneticinize bildirin.</p>
      <button type="button" className="dugme kucuk" onClick={onYenile}>Dönem verisini yenile</button>
    </div>);
  return (
    <div className="bos-durum fem-hata" role="alert">
      <div className="bos-bas">{gecersiz ? "Bu dönem için finansal etki hesaplanamadı" : sunucu ? "Sunucu finansal etkiyi üretemedi" : "Finansal etki sunucudan alınamadı"}</div>
      <p>{gecersiz ? "Dönem kodu geçersiz ya da gelecek dönem olabilir; başka bir dönem seçin." : sunucu ? `Sunucu hatası (${kodu}). Sayfayı yenileyin; sürerse sistem yöneticinize bildirin.` : "Bağlantı kurulamadı ya da yanıt gelmedi; bağlantınızı denetleyip sayfayı yenileyin."}</p>
      {!gecersiz && <button type="button" className="dugme kucuk" onClick={onYenile}>Yeniden dene</button>}
    </div>);
}
