import { useEffect, useRef, useState } from "react";
import { api, rolum, bellektenOku } from "../../api/client";
import type { PaylasimListesi, PaylasilanVeri, SantralKisa } from "../../api/types";
import { Kart, Sayfa, sayiTr, SayfaIskeleti } from "./parcalar";
import { yuzdeTr } from "../../lib/bicim";   // 16.11: yüzde işaret sırası tek kural (−%8,4)
import { ModulNotu } from "./Abonelik";   // v2.609 (Faz 6 F6-D): kapalı özellik notu (uyarı kipi)
import { Meta } from "../../lib/Meta";
import { useAbonelik } from "../../lib/abonelik";   // K5: abonelik notu (politika değişmez)
import { abonelikNotu, basariMetni, dogrula, etkinSantral, globalSantralOku, imza, istekGovdesi, ozet, paylasimBugun, type PaylasimFormu } from "../../lib/paylasimSecim";   // K5 (§70 F6)
import { mwhOndalik } from "./tahminPencere";   // YH-006: günlük enerji MWh yazımı Tahminler ile aynı
import { Secici } from "../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

/** v2.608 (Faz 5 F5-A) — PAYLAŞIM sayfası: «Kuruluşlar arası paylaşım» kartı Ayarlar'dan (Kurulus.tsx) TAŞINDI — bileşen ve mantığı
 *  aynen (bayat-önce liste, izin seçenekleri uçtan, yazma yalnız yönetici); Yönetim grubunda kendi hedefi, Ayarlar'da kalmadı (çift hedef yok). */
const PAYLASIM_ALT = "Kuruluşlar arası veri paylaşımı: başka bir kuruluşa verdiğiniz ve sizinle paylaşılan santral verileri, izinler ve süreler.";

export function Paylasim() {
  // K5 (§70 F6): liste yüklenirken null (gönderim kapalı), alınamazsa [] + hata notu; ilk öğeye sessiz düşüş yok
  const [santraller, setSantraller] = useState<{ id: string; ad: string }[] | null>(null);
  const [listeHata, setListeHata] = useState(false);
  useEffect(() => { let acik = true; api.santraller().then((l: SantralKisa[]) => { if (acik) setSantraller(l.map((s) => ({ id: s.id, ad: s.name }))); })
    .catch(() => { if (acik) { setSantraller([]); setListeHata(true); } }); return () => { acik = false; }; }, []);
  return (
    <Sayfa baslik="Paylaşım" alt={PAYLASIM_ALT}>
      <ModulNotu kod="paylasim" />
      {listeHata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>Santral listesi alınamadı; yeni paylaşım için sayfayı yenileyin.</p>}
      <Paylasimlar santraller={santraller} />
    </Sayfa>
  );
}

/** Global santral (#sayfa/<santral> ya da saklanan son seçim); hash ve depo değişince tazelenir (K5: düzenleme sırasında global değişimi). */
function useGlobalSantral(): string {
  const oku = () => globalSantralOku(window.location.hash, (() => { try { return localStorage.getItem("pvq_plant"); } catch { return null; } })());
  const [g, setG] = useState(oku);
  useEffect(() => { const f = () => setG(oku()); window.addEventListener("hashchange", f); window.addEventListener("storage", f); return () => { window.removeEventListener("hashchange", f); window.removeEventListener("storage", f); }; }, []);
  return g;
}

/** v2.289: kuruluşlar arası paylaşım — verdiklerimiz (kurmak yalnız yönetici) + aldıklarımız (herkes görür). */
function Paylasimlar({ santraller }: { santraller: { id: string; ad: string }[] | null }) {
  const [liste, setListe] = useState<PaylasimListesi | null>(() => bellektenOku<PaylasimListesi>("/v1/paylasimlar") ?? null);   // 24.10: bayat-önce
  const [santral, setSantral] = useState(""); const [eposta, setEposta] = useState("");
  const [izinler, setIzinler] = useState<string[]>(["tahmin:oku"]);
  const [bitis, setBitis] = useState(""); const [takmaAd, setTakmaAd] = useState("");
  const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  const [acik, setAcik] = useState<{ id: string; tur: string; veri: PaylasilanVeri } | null>(null);
  // K5 (§70 F6): etkin santral = açık seçim ▸ global santral ▸ yok; onay = imzalı özet; gönderim yalnız onaylı imzayla, tek seferlik kilit
  const global = useGlobalSantral();
  const etkin = etkinSantral(santral, global, santraller);
  const form: PaylasimFormu = { santral, eposta, izinler, bitis, takmaAd };
  const [onay, setOnay] = useState<string | null>(null);      // onaylanmış imza
  const [gonderiliyor, setGonderiliyor] = useState(false);
  const onayRef = useRef<HTMLDivElement>(null);
  const abonelik = useAbonelik(); const aNot = abonelikNotu(abonelik);
  const simdiImza = imza(form, etkin);
  const onayBayat = onay !== null && onay !== simdiImza;   // alan değişti → önceki onay geçersiz
  useEffect(() => { if (onay !== null && onayRef.current) onayRef.current.focus(); }, [onay]);
  const bugun = paylasimBugun();   // T4.5-C (D09-02): piyasa günü (sunucuyla aynı sınır); eskiden UTC günü
  const hatalar = dogrula(form, etkin, bugun);
  const yenile = () => { api.paylasimlar().then(setListe).catch((e) => setHata(String((e as Error).message ?? e))); };
  useEffect(yenile, []);
  const dene = async (fn: () => Promise<unknown>) => { setHata(null); setMesaj(null); try { await fn(); yenile(); } catch (e) { setHata(String((e as Error).message ?? e)); } };
  const etiket = (i: string) => liste?.izin_secenekleri.find((x) => x.deger === i)?.etiket ?? i;
  const yonetici = rolum() === "admin";
  const paylas = async () => {
    if (gonderiliyor || onay === null) return;   // çift gönderim yok
    const govde = istekGovdesi(form, etkin, onay);
    if (!govde) { setOnay(null); setHata("Bilgiler değişti; özeti yeniden gözden geçirip onaylayın."); return; }
    const oz = ozet(form, etkin, etiket);
    setGonderiliyor(true);
    try {
      await dene(async () => { const r = await api.paylasimEkle(govde); setMesaj(basariMetni(oz, r.hedef_kurulus)); setEposta(""); setTakmaAd(""); setOnay(null); });
    } finally { setGonderiliyor(false); }
  };
  if (liste === null) return <Sayfa baslik="Paylaşım" alt={PAYLASIM_ALT}><SayfaIskeleti kpi={0} kart={1} bas={false} /></Sayfa>;   // 18.11 gezinme (Parti A #7): iskelet gerçek başlıkla
  if (!yonetici && liste.verilenler.length === 0 && liste.alinanlar.length === 0)
    return <div className="bos-durum"><div className="bos-bas">Paylaşım yok.</div><p>Kuruluşunuzun verdiği ya da aldığı paylaşım bulunmuyor; paylaşım açmak yönetici yetkisi ister.</p></div>;
  return (
    <Kart baslik="Kuruluşlar arası paylaşım" sag={<span className="cip"><Meta items={["yalnız okuma", "zaman sınırlı"]} /></span>}>
      <p className="soluk t-ikincil" style={{ margin: "0 0 10px" }}>
        Bir santralin tahmin, karne ya da gerçekleşen özetini başka bir kuruluşa (toplayıcı, danışman, alıcı) açar.
        Karşı taraf yalnız seçtiğiniz kapsamı, günlük toplam düzeyinde görür; istenirse santral adı takma adla gizlenir.
        Her erişim denetim iziyle kayda geçer.
      </p>
      {hata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>{hata}</p>}
      {mesaj && <p className="ayar-durum ok" style={{ margin: "0 0 8px" }}>{mesaj}</p>}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(340px, 100%), 1fr))", gap: 16 }}>
        <div>
          <div className="etiket-ust">Verdiklerimiz</div>
          {liste.verilenler.length === 0 ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Henüz paylaşım yok.</p> : (
            <div className="grafik-kaydir"><table className="veri dar">
              <thead><tr><th>Santral</th><th>Kuruluş</th><th>Kapsam</th><th>Bitiş</th><th>Durum</th><th></th></tr></thead>
              <tbody>{liste.verilenler.map((x) => (
                <tr key={x.id} style={{ opacity: x.aktif ? 1 : 0.5 }}>
                  <td>{x.santral}{x.takma_ad ? <span className="soluk"> → “{x.takma_ad}”</span> : null}</td>
                  <td>{x.karsi_kurulus}</td><td>{x.izinler.map(etiket).join(", ")}</td>
                  <td>{x.bitis ? new Date(x.bitis).toLocaleDateString("tr-TR") : "süresiz"}</td>
                  <td>{x.iptal ? "iptal" : x.aktif ? "etkin" : "süresi doldu"}</td>
                  <td>{yonetici && x.aktif && <button className="dugme kucuk"
                        onClick={() => dene(async () => { await api.paylasimIptal(x.id); setMesaj("Paylaşım iptal edildi."); })}>İptal et</button>}</td>
                </tr>))}</tbody>
            </table></div>
          )}
        </div>
        <div>
          <div className="etiket-ust">Aldıklarımız</div>
          {liste.alinanlar.length === 0 ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Bize açılmış paylaşım yok.</p> : (
            <div className="grafik-kaydir"><table className="veri dar">
              <thead><tr><th>Santral</th><th>Kuruluş</th><th>Bitiş</th><th>Görüntüle</th></tr></thead>
              <tbody>{liste.alinanlar.map((x) => (
                <tr key={x.id} style={{ opacity: x.aktif ? 1 : 0.5 }}>
                  <td>{x.santral}</td><td>{x.karsi_kurulus}</td>
                  <td>{x.bitis ? new Date(x.bitis).toLocaleDateString("tr-TR") : "süresiz"}</td>
                  <td style={{ whiteSpace: "nowrap" }}>{x.aktif ? x.izinler.map((i) => (
                    <button key={i} className="dugme kucuk" style={{ marginRight: 4 }}
                            onClick={() => dene(async () => setAcik({ id: x.id, tur: i.split(":")[0], veri: await api.paylasimVeri(x.id, i.split(":")[0]) }))}>{etiket(i)}</button>
                  )) : <span className="soluk">kapandı</span>}</td>
                </tr>))}</tbody>
            </table></div>
          )}
          {acik && (
            <div style={{ marginTop: 10, padding: 10, border: "1px solid var(--kenar)", borderRadius: "var(--rk)", background: "var(--yuzey2)" }}>
              <div className="t-ikincil" style={{ marginBottom: 6, display: "flex", justifyContent: "space-between", gap: 8 }}>
                <span><Meta items={[<strong key="ad">{acik.veri.santral}</strong>, etiket(`${acik.tur}:oku`)]} /></span>
                <button className="dugme kucuk" onClick={() => setAcik(null)}>Kapat</button>
              </div>
              {acik.tur === "karne" ? (
                <table className="veri dar"><tbody>
                  <tr><td>Değerlendirilen gün</td><td className="mono">{sayiTr(acik.veri.gun ?? 0)}</td></tr>
                  <tr><td>Ağırlıklı hata (WMAPE)</td><td className="mono">{acik.veri.wmape_pct == null ? "—" : yuzdeTr(acik.veri.wmape_pct, 1)}</td></tr>
                  <tr><td>Kurulu güce göre hata (nMAE)</td><td className="mono">{acik.veri.nmae_pct == null ? "—" : yuzdeTr(acik.veri.nmae_pct, 1)}</td></tr>
                  <tr><td>Tahmin aralığı isabeti (P10–P90)</td><td className="mono">{acik.veri.picp80 == null ? "—" : yuzdeTr(acik.veri.picp80 * 100, 1)}</td></tr>
                </tbody></table>
              ) : (acik.veri.gunler?.length ?? 0) === 0 ? <p className="soluk t-ikincil" style={{ margin: 0 }}>{acik.veri.not ?? "Veri yok."}</p> : (
                <div className="grafik-kaydir"><table className="veri dar">
                  <thead>{acik.tur === "tahmin"
                    ? <tr><th>Gün</th><th>Beklenen (P50) MWh</th><th title="Senaryolarda günün toplam üretiminin %10–%90 aralığı. Saatlik aralıkların toplamı değildir.">Günlük olası aralık (MWh)</th></tr>   /* YH-006: Tahminler ve Yarının riski ile aynı sayı */
                    : <tr><th>Gün</th><th>Üretim (kWh)</th></tr>}</thead>
                  <tbody className="mono">{acik.veri.gunler!.map((g) => (
                    <tr key={g.gun}>
                      <td>{new Date(g.gun).toLocaleDateString("tr-TR", { day: "numeric", month: "short" })}</td>
                      {acik.tur === "tahmin"
                        ? <><td>{g.p50_kwh == null ? "—" : sayiTr(g.p50_kwh / 1000, mwhOndalik(g.p50_kwh))}</td>
                            <td>{g.aralik_p10_kwh == null || g.aralik_p90_kwh == null ? "—" : `${sayiTr(g.aralik_p10_kwh / 1000, mwhOndalik(g.p50_kwh ?? g.aralik_p90_kwh))} – ${sayiTr(g.aralik_p90_kwh / 1000, mwhOndalik(g.p50_kwh ?? g.aralik_p90_kwh))}`}</td></>
                        : <td>{g.kwh == null ? "—" : sayiTr(g.kwh, 0)}</td>}
                    </tr>))}</tbody>
                </table></div>
              )}
            </div>
          )}
        </div>
      </div>
      {/* 23.10 beşinci tur: yeni paylaşım formu iki listenin ALTINDA tam satır (önce yarım sütuna sıkışıp sağda boşluk
          bırakıyordu) — soldan sağa: santral, karşı taraf, kapsam, bitiş, takma ad, Paylaş; isteğe bağlı alanlar
          etiketinde işaretli; gönderilen parametreler ve doğrulamalar aynı */}
      {yonetici && (
        <div className="alt-bolum">
          <div className="etiket-ust">Yeni paylaşım</div>
          <form className="form-izgara" style={{ marginTop: 6 }}
                onSubmit={(e) => { e.preventDefault(); if (hatalar.length === 0) { setHata(null); setMesaj(null); setOnay(simdiImza); } else setHata(hatalar.join("; ")); }}>
            {/* K5 (§70 F6): eski form listenin İLK santralını sessizce seçiyordu (global Karapınar iken «Format Lab»); şimdi global santral varsayılan,
                liste yüklenmeden ya da seçim yokken «Santral seçin» ve gönderim kapalı */}
            <label className="girdi-etiket"><span className="girdi-etiket-ad">Santral{etkin.kaynak === "global" && <small>· seçili santral</small>}</span>
              <Secici className="girdi" value={etkin.id} disabled={santraller === null} aria-invalid={etkin.kaynak === "yok" || undefined}
                      onChange={(e) => { setSantral(e.target.value); }}>
                <option value="" disabled>{santraller === null ? "santral listesi yükleniyor…" : "Santral seçin"}</option>
                {(santraller ?? []).map((x) => <option key={x.id} value={x.id}>{x.ad}</option>)}
              </Secici></label>
            <label className="girdi-etiket">Karşı tarafın e-postası
              <input className="girdi" type="email" value={eposta} onChange={(e) => setEposta(e.target.value)} required /></label>
            <div className="girdi-etiket">Kapsam
              <div className="onay-grubu">
                {liste.izin_secenekleri.map((k) => (
                  <label key={k.deger} className="ayar-onay">
                    <input type="checkbox" checked={izinler.includes(k.deger)}
                           onChange={(e) => setIzinler(e.target.checked ? [...izinler, k.deger] : izinler.filter((x) => x !== k.deger))} />
                    <span>{k.etiket}</span>
                  </label>))}
              </div>
            </div>
            <label className="girdi-etiket">Bitiş (isteğe bağlı)
              <input className="girdi" type="date" min={bugun} value={bitis} onChange={(e) => setBitis(e.target.value)} /></label>
            <label className="girdi-etiket">Takma ad (isteğe bağlı)
              <input className="girdi" value={takmaAd} onChange={(e) => setTakmaAd(e.target.value)} placeholder="ör. GES-A" /></label>
            <button className="dugme" type="submit" disabled={santraller === null || gonderiliyor || (onay !== null && !onayBayat)}>Paylaş</button>
          </form>
          {hatalar.length > 0 && eposta && <p className="soluk t-ikincil" style={{ margin: "6px 0 0" }}>{hatalar.join("; ")}</p>}
          {onay !== null && (() => { const oz = ozet(form, etkin, etiket); return (
            <div ref={onayRef} tabIndex={-1} role="dialog" aria-modal="false" aria-labelledby="paylasim-onay-baslik" className="paylasim-onay"
                 onKeyDown={(e) => { if (e.key === "Escape") setOnay(null); }}>   {/* T2: satır içi stiller → .paylasim-onay (jetonlu yüzey, köşe --rk, hiyerarşi) */}
              <div id="paylasim-onay-baslik" className="etiket-ust">Paylaşımı onaylayın</div>
              {onayBayat
                ? <p className="ayar-durum hata">Bilgiler değişti; özet güncellendi, yeniden onaylayın.</p>
                : <p className="soluk t-ikincil">Aşağıdaki bilgiler karşı kuruluşa açılacak. Gönderilen istek bu özetle birebirdir.</p>}
              <dl className="md-dizi">
                <div><span className="e">Santral</span><span className="d t-ikincil"><strong>{oz.santral}</strong></span></div>
                <div><span className="e">Alıcı</span><span className="d t-ikincil">{oz.alici}</span></div>
                <div><span className="e">Paylaşılan bilgi</span><span className="d t-ikincil">{oz.kapsam.join(", ")}</span></div>
                <div><span className="e">Erişim</span><span className="d t-ikincil">{oz.erisim}</span></div>
                <div><span className="e">Bitiş</span><span className="d t-ikincil">{oz.bitis}</span></div>
                <div><span className="e">Görünen ad</span><span className="d t-ikincil">{oz.takmaAd}</span></div>
              </dl>
              {aNot && <p className={`form-not ${aNot.engel ? "ayar-durum hata" : ""}`}>{aNot.metin}</p>}
              <div className="paylasim-onay-eylemler">
                <button type="button" className="dugme dugme-ana" disabled={onayBayat || gonderiliyor || !!aNot?.engel} onClick={() => void paylas()}>
                  {gonderiliyor ? "Gönderiliyor…" : onayBayat ? "Özeti yeniden onaylayın" : "Onayla ve paylaş"}</button>
                {onayBayat && <button type="button" className="dugme" disabled={hatalar.length > 0} onClick={() => setOnay(simdiImza)}>Özeti güncelle</button>}
                <button type="button" className="dugme" onClick={() => setOnay(null)}>Vazgeç</button>
              </div>
            </div>); })()}
        </div>
      )}
    </Kart>
  );
}
