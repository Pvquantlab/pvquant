import { SEGMENTLER } from "../../api/types";
import { useEffect, useState } from "react";
import { hesapDurumu, tazelik, eylemAdi, SOZLUK, segmentKisa, santralTuruKisa, veriTuruKisa, abonelikRozet } from "../../lib/sozluk";   // P0 26.12: sınıf/abonelik etiketleri
import { yonetim, oturumYontemi, zamanTr, yasTr, type Plan, type SistemOzet, type HizmetSagligi, type Kiraci, type KiraciDetay, type SantralSinifOzeti, type KunyeOzeti, type Kullanici, type Operator, type Basvuru, type DenetimKaydi, type Ben, type AlarmOzet } from "../../api/yonetim";
import { HizmetDurumu, Kart, Kpi, Sayfa, SayfaIskeleti, sayiTr, gucTr } from "../sayfalar/parcalar";
import { Meta } from "../../lib/Meta";
import { KullanimKarti } from "./Kullanim";
import { AbonelikKarti } from "./Abonelik";   // v2.609 (Faz 6 F6-C)
import { Zaman, AyrintiCipleri, LimitRozet } from "./ortak";
import { temsilAc } from "./temsil";

/** 24.10 Faz 2 — platform sayfaları. Dil: müşteri panelinin bileşen dili (Kart/Kpi/Sayfa, table.veri.santral, .form-izgara,
 *  rozet, Meta). Sayılar uydurulmaz: her değer uçtan; boş durum .bos-durum; hata metni açık. */

function Hata({ m }: { m: string | null }) { return m ? <p role="alert" className="giris-hata" style={{ marginTop: 10 }}>{m}</p> : null; }
function Bos({ bas, alt }: { bas: string; alt?: string }) { return <div className="bos-durum"><div className="bos-bas">{bas}</div>{alt && <p>{alt}</p>}</div>; }
const mesajCikar = (e: unknown) => String((e as Error).message ?? e);
function DurumRozet({ durum }: { durum: string }) {
  return <span className={`rozet ${durum === "active" ? "rozet-ok" : "rozet-uyari"}`}>{hesapDurumu(durum)}</span>;
}
const ROL_AD: Record<string, string> = { admin: "Yönetici", editor: "Editör", viewer: "İzleyici", sahip: "Sahip", operator: "Operatör" };
/** P0 (26.12.2026, denetim 49 B2): abonelik durumu rozeti — etiket uçtan (yetki_service.DURUM_ETIKET), sınıf sözlükten; alan yoksa «—». */
function AbonelikRozet({ k }: { k: Kiraci }) {
  if (!k.abonelik_durum) return <span className="bos">—</span>;
  const bitis = k.abonelik_bitis ? ` · ${k.abonelik_durum === "pilot" || k.abonelik_durum === "sona_erdi" ? "pilot bitişi" : "bitiş"} ${zamanTr(k.abonelik_bitis).slice(0, 10)}` : "";
  return <span className={`rozet ${abonelikRozet(k.abonelik_durum)}`} title={`Abonelik: ${k.abonelik_etiketi ?? k.abonelik_durum}${bitis}`}>{k.abonelik_etiketi ?? k.abonelik_durum}</span>;
}

/** Bir kez gösterilen sır (geçici parola, davet bağlantısı): kapatınca bir daha getirilemez. */
function TekSeferlik({ baslik, deger, not, liste }: { baslik: string; deger: string; not?: string; liste?: boolean }) {
  const [kopya, setKopya] = useState("");
  return (
    <div className="plat-tek-seferlik" role="status">
      <div className="etiket-ust">{baslik}</div>
      <code className={`plat-anahtar plat-anahtar--kucuk${liste ? " plat-anahtar--liste" : ""}`}>{deger}</code>
      <div className="dugme-sira" style={{ marginTop: 8 }}>
        <button className="dugme kucuk" onClick={() => { navigator.clipboard?.writeText(deger).then(() => setKopya("kopyalandı"), () => setKopya("kopyalanamadı")); }}>Kopyala</button>
        {kopya && <span className="cip">{kopya}</span>}
      </div>
      <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>{not ?? "Yalnız bu ekranda görünür; denetim izine yazılmaz."}</p>
    </div>
  );
}

// ---------------- Genel bakış ----------------
/** 26.10 D5 — sağlık şeridi: Sistem özetinden üç hüküm (zamanlayıcı, gece turu, yedek); tıklayınca Sistem sayfası. Hükümler uçtan. */
function SaglikSeridi({ sis, hs, git }: { sis: SistemOzet | null | "hata"; hs: HizmetSagligi | null | "hata"; git: (bolum: "sistem" | "hizmet") => void }) {
  if (sis === null) return <div className="plat-saglik" aria-busy="true"><span className="soluk">sistem durumu alınıyor…</span></div>;
  if (sis === "hata") return <div className="plat-saglik"><span className="rozet rozet-uyari">sistem durumu alınamadı</span></div>;
  const yedekSorun = sis.yedek.bayat || (sis.yedek.son_deneme ? !sis.yedek.son_deneme.tamam : false);
  const isSorun = !sis.gece_turu.taze || (sis.izlenen?.bayat.length ?? 0) > 0;   // v2.516 (#3): izlenen işler de şeride girer
  const R = ({ ok, ad, deger }: { ok: boolean; ad: string; deger: string }) => (
    <span className={`rozet ${ok ? "rozet-ok" : "rozet-uyari"}`}>{ad}: {deger}</span>);
  // v2.608 (F5-D): iki ayrı şerit — teknik sistem (altyapı) ve müşteri hizmeti (kullanılabilir sonuç); biri ötekini yeşile çevirmez
  const hsRozet = hs === null ? <span className="soluk t-ikincil">hizmet sağlığı alınıyor…</span>
    : hs === "hata" ? <span className="rozet rozet-uyari">hizmet sağlığı alınamadı</span>
    : <><HizmetDurumu durum={hs.ozet.durum} etiket={`müşteri hizmeti: ${hs.ozet.etiket.toLocaleLowerCase("tr")}`} />
        <span className="rozet rozet-notr">{sayiTr(hs.ozet.sayim.kritik ?? 0)} kritik · {sayiTr(hs.ozet.sayim.dikkat ?? 0)} dikkat santral</span>
        <span className="rozet rozet-notr">{sayiTr(hs.ozet.dikkat_kurulus ?? 0)} / {sayiTr(hs.ozet.kurulus ?? hs.kuruluslar.length)} kuruluşta dikkat</span></>;
  return (
    <>
      <button type="button" className="plat-saglik plat-saglik--tikla" onClick={() => git("sistem")} title="Sistem sağlığı">
        <R ok={sis.nabiz.durum === "calisiyor"} ad="zamanlayıcı" deger={sis.nabiz.durum === "calisiyor" ? "çalışıyor" : sis.nabiz.durum === "sessiz" ? "sessiz" : "nabız yok"} />
        <R ok={!isSorun} ad="gece işlemleri" deger={tazelik(isSorun)} />
        <R ok={!yedekSorun} ad="yedek" deger={yasTr(sis.yedek.son_basarili)} />
        <span className="soluk t-ikincil">Sistem sağlığı →</span>
      </button>
      <button type="button" className="plat-saglik plat-saglik--tikla" onClick={() => git("hizmet")} title="Müşteri hizmet sağlığı">
        {hsRozet}
        <span className="soluk t-ikincil">Müşteri hizmet sağlığı →</span>
      </button>
    </>
  );
}
export function GenelBakis({ git }: { git: (s: "musteriler" | "basvurular" | "denetim" | "sistem") => void }) {
  const [k, setK] = useState<Kiraci[] | null>(null);
  const [sis, setSis] = useState<SistemOzet | null | "hata">(null);   // 26.10 D5: sağlık şeridi (aynı /sistem ucu)
  const [al, setAl] = useState<AlarmOzet | null | "hata">(null);   // v2.516 (#5): müşteriler arası açık alarm
  const [hs, setHs] = useState<HizmetSagligi | null | "hata">(null);   // v2.608 (F5-D): müşteri hizmet sağlığı (teknik hükümden bağımsız)
  const [b, setB] = useState<Basvuru[] | null>(null);
  const [d, setD] = useState<DenetimKaydi[] | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  useEffect(() => {
    yonetim.sistem().then(setSis).catch(() => setSis("hata"));
    yonetim.alarmlar().then(setAl).catch(() => setAl("hata"));
    yonetim.hizmetSagligi({ yalniz_sorunlu: true }).then(setHs).catch(() => setHs("hata"));   // özet süzgeçsiz hesaplanır; yalnız sorunlu santral satırları iner
    Promise.allSettled([yonetim.kiracilar(), yonetim.basvurular(), yonetim.denetim({ limit: 12, eylem_haric: "kiraci_goruntule" })]).then(([rk, rb, rd]) => {
      setK(rk.status === "fulfilled" ? rk.value.kiracilar : []); setB(rb.status === "fulfilled" ? rb.value.basvurular : []);
      setD(rd.status === "fulfilled" ? rd.value.kayitlar : []);
      const h = [rk, rb, rd].find((r) => r.status === "rejected") as PromiseRejectedResult | undefined; if (h) setHata(mesajCikar(h.reason));
    });
  }, []);
  if (!k || !b || !d) return <Sayfa baslik="Genel bakış"><SayfaIskeleti kpi={4} kart={1} /></Sayfa>;
  const etkin = k.filter((x) => x.durum === "active");
  const kwp = k.reduce((a, x) => a + x.kurulu_guc_kwp, 0);
  return (
    <Sayfa baslik="Genel bakış" alt="Müşteriler, santraller ve son işlemler; tüm sayılar canlı veritabanından.">
      <Hata m={hata} />
      <SaglikSeridi sis={sis} hs={hs} git={(bolum) => { try { sessionStorage.setItem("pvq_platform_sistem_bolum", bolum); } catch { /* gizli pencere */ } git("sistem"); }} />
      <div className="ızgara satir-5" style={{ marginBottom: 14 }}>
        <Kpi etiket="Müşteri" deger={sayiTr(k.length)} alt={`${sayiTr(etkin.length)} etkin, ${sayiTr(k.length - etkin.length)} askıda`} />
        <Kpi etiket="Etkin santral" deger={sayiTr(k.reduce((a, x) => a + x.santral, 0))} alt={kwp ? `${gucTr(kwp)} kWp kurulu güç` : "kurulu güç yok"} />
        <Kpi etiket="Etkin kullanıcı" deger={sayiTr(k.reduce((a, x) => a + x.kullanici, 0))} alt="tüm müşteriler" />
        <Kpi etiket="Okunmamış başvuru" deger={sayiTr(b.filter((x) => !x.okundu).length)} alt={`${sayiTr(b.length)} toplam`} ton={b.some((x) => !x.okundu) ? "uyari" : undefined} />
        {/* v2.516 (#5): açık alarm = okunmamış ve 7 günden yeni (müşteri panelindeki tanım); kural etiketi arka uçtan */}
        <Kpi etiket="Açık alarm" deger={al && al !== "hata" ? sayiTr(al.acik) : "—"} ton={al && al !== "hata" && al.acik > 0 ? "uyari" : undefined}
          alt={al === "hata" ? "alarm özeti alınamadı" : !al ? "alınıyor…" : al.acik === 0 ? `son ${sayiTr(al.pencere_gun)} günde okunmamış alarm yok`
            : `${al.kurallar[0].etiket} ${sayiTr(al.kurallar[0].adet)}${al.kurallar.length > 1 ? `, +${sayiTr(al.kurallar.length - 1)} kural` : ""} · ${sayiTr(al.musteri)} müşteri`} />
      </div>
      {/* v2.608 (F5-D): dikkat gereken santraller — hizmet sağlığından (iş başarısı değil, kayıtların kendisi); tıklayınca Sistem › Müşteri hizmet sağlığı */}
      {hs && hs !== "hata" && (() => { const SIRA = ["kritik", "dikkat"]; const tum = hs.santraller.filter((p) => SIRA.includes(p.durum))
          .sort((a, b) => SIRA.indexOf(a.durum) - SIRA.indexOf(b.durum) || a.ad.localeCompare(b.ad, "tr")); const dikkat = tum.slice(0, 10); return (
        <Kart baslik="Dikkat gereken santraller" alt={`hizmet sağlığı kritik ya da dikkat olan ${sayiTr(tum.length)} santral${tum.length > 10 ? `, kritikler önce, ilk 10` : ""}; hüküm veri, tahmin, program, mutabakat ve alarm boyutlarından`}
          sag={<button className="dugme kucuk" onClick={() => { try { sessionStorage.setItem("pvq_platform_sistem_bolum", "hizmet"); } catch { /* gizli pencere */ } git("sistem"); }}>Tümü</button>}>
          {dikkat.length === 0 ? <Bos bas="Dikkat gereken santral yok." alt="Bütün etkin santrallerde veri, tahmin, program, mutabakat ve alarm boyutları eşik içinde ya da bekleme/doğrulama durumunda." /> : (
            <div className="grafik-kaydir"><table className="veri sayisal" style={{ minWidth: 0 }}>
              <thead><tr><th style={{ textAlign: "left" }}>Müşteri</th><th style={{ textAlign: "left" }}>Santral</th><th>Hüküm</th><th style={{ textAlign: "left" }}>Eylem gereken</th></tr></thead>
              <tbody>{dikkat.map((p) => (
                <tr key={p.id}><td style={{ textAlign: "left" }}>{p.kiraci}</td><td style={{ textAlign: "left" }}>{p.ad}</td><td><HizmetDurumu durum={p.durum} etiket={p.etiket} /></td>
                  <td style={{ textAlign: "left", whiteSpace: "normal", minWidth: 220 }}>{p.eylem_gereken.length ? (p.boyutlar[p.eylem_gereken[0]]?.neden ?? p.eylem_gereken[0]) : "—"}{p.eylem_gereken.length > 1 ? <span className="soluk"> · +{sayiTr(p.eylem_gereken.length - 1)} boyut</span> : null}</td></tr>))}</tbody>
            </table></div>)}
        </Kart>); })()}
      <Kart baslik="Son işlemler" alt={`Denetim izinin son 12 kaydı; «${eylemAdi("kiraci_goruntule")}» izleri yalnız Denetim izi sayfasında`} sag={<button className="dugme kucuk" onClick={() => git("denetim")}>Tümü</button>}>
        {d.length === 0 ? <Bos bas="Henüz kayıt yok." /> : <DenetimTablosu kayitlar={d} />}
      </Kart>
    </Sayfa>
  );
}

// ---------------- Müşteriler ----------------
export function Musteriler({ sahip = false }: { sahip?: boolean }) {
  const [liste, setListe] = useState<Kiraci[] | null>(null);
  const [planlar, setPlanlar] = useState<Record<string, Plan>>({});   // 26.10 Faz 5: limit rozetleri (uyarı kipi)
  const [secili, setSecili] = useState<string | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  const [firma, setFirma] = useState(""); const [eposta, setEposta] = useState(""); const [plan, setPlan] = useState("pilot");
  const [sonuc, setSonuc] = useState<{ tenant_id: string; davet_gonderildi: boolean; davet_baglantisi?: string; not?: string } | null>(null);
  const [mesgul, setMesgul] = useState(false);
  const yenile = () => yonetim.kiracilar().then((r) => setListe(r.kiracilar)).catch((e) => setHata(mesajCikar(e)));
  useEffect(() => { void yenile(); yonetim.planlar().then((r) => setPlanlar(Object.fromEntries(r.planlar.map((p) => [p.ad, p])))).catch(() => {}); }, []);
  if (secili) return <MusteriDetay id={secili} geri={() => { setSecili(null); void yenile(); }} sahip={sahip} />;
  async function olustur() {
    setHata(null); setSonuc(null); setMesgul(true);
    try { const r = await yonetim.kiraciOlustur(firma, eposta, plan); setSonuc(r); setFirma(""); setEposta(""); void yenile(); }
    catch (e) { setHata(mesajCikar(e)); }
    setMesgul(false);
  }
  return (
    <Sayfa baslik="Müşteriler" alt="Müşteri kuruluşları; satır detayı açar." sag={liste ? <span className="cip"><Meta items={[`${sayiTr(liste.length)} müşteri`]} /></span> : undefined}>
      <Hata m={hata} />
      <Kart baslik="Müşteri hesapları" alt={liste ? "ad, plan, hesap durumu, abonelik durumu, santral, kurulu güç, etkin kullanıcı, son giriş, oluşturma" : undefined}>
        {!liste ? <SayfaIskeleti kpi={0} kart={1} /> : liste.length === 0 ? <Bos bas="Henüz müşteri yok." alt="Aşağıdaki formla ilk müşteri hesabını açın." /> : (
          <div className="grafik-kaydir"><table className="veri sayisal santral">
            <thead><tr><th>Müşteri</th><th>Plan</th><th>Hesap</th><th>Abonelik</th><th>Santral</th><th>Kurulu güç<span className="birim">kWp</span></th><th>Kullanıcı</th><th>Son giriş</th><th>Oluşturma</th><th aria-hidden="true"></th></tr></thead>
            <tbody>{liste.map((k) => (
              <tr key={k.id} className="satir-tikla" tabIndex={0} onClick={() => setSecili(k.id)} onKeyDown={(e) => { if (e.key === "Enter") setSecili(k.id); }}>
                <td className="ad">{k.ad}</td><td>{k.plan}</td><td><DurumRozet durum={k.durum} /></td><td><AbonelikRozet k={k} /></td>
                <td><LimitRozet kullanim={k.santral} limit={planlar[k.plan]?.santral_limit} /></td>
                <td>{k.kurulu_guc_kwp ? gucTr(k.kurulu_guc_kwp) : <span className="bos">—</span>}</td>
                <td><LimitRozet kullanim={k.kullanici} limit={planlar[k.plan]?.kullanici_limit} /></td>
                <td><Zaman s={k.son_giris} /></td><td><Zaman s={k.olusturma} /></td>
                <td><svg className="satir-ok" width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M7 4l6 6-6 6"/></svg></td>
              </tr>))}</tbody>
          </table></div>)}
      </Kart>
      <Kart baslik="Yeni müşteri" alt="Firma ve ilk yönetici; yönetici parolasını davet bağlantısıyla kendisi belirler (72 saat)">
        <form className="form-izgara" onSubmit={(e) => { e.preventDefault(); void olustur(); }}>
          <label className="girdi-etiket">Firma adı<input className="girdi" value={firma} onChange={(e) => setFirma(e.target.value)} placeholder="ör. Güneş Enerji A.Ş." required /></label>
          <label className="girdi-etiket">İlk yönetici e-postası<input className="girdi" type="email" value={eposta} onChange={(e) => setEposta(e.target.value)} placeholder="yonetici@firma.com" required /></label>
          <label className="girdi-etiket">Plan<select className="girdi" value={plan} onChange={(e) => setPlan(e.target.value)}><option value="pilot">pilot</option><option value="standart">standart</option><option value="kurumsal">kurumsal</option></select></label>
          <button className="dugme dugme-ana" type="submit" disabled={mesgul}>{mesgul ? "Açılıyor…" : "Hesabı aç"}</button>
        </form>
        {sonuc && (sonuc.davet_gonderildi
          ? <p className="giris-bilgi">Müşteri hesabı açıldı; davet e-postası gönderildi.</p>
          : sonuc.davet_baglantisi
            ? <TekSeferlik baslik="Davet bağlantısı (e-posta gönderilemedi, elden iletin)" deger={sonuc.davet_baglantisi} />
            : <p className="giris-hata">Müşteri hesabı açıldı, ancak davet e-postası gönderilemedi. {sonuc.not ?? "Bağlantıyı yalnız sahip görebilir."}</p>)}
      </Kart>
    </Sayfa>
  );
}

/** P0 (26.12.2026, denetim 49 B1): santral türü + veri türü; beyan edilmediyse varsayılan olduğu açıkça yazılır (müşteri Santralim › Ayarlar'dan beyan eder). */
function SinifHucresi({ sinif }: { sinif: SantralSinifOzeti }) {
  return (
    <span title={`${sinif.santral_turu_etiketi}; ${sinif.veri_turu_etiketi}${sinif.tazelik_izlenir ? "" : " — ölçüm tazeliği izlenmez"}`}>
      {santralTuruKisa(sinif.santral_turu)}<div className="kunye-not">{veriTuruKisa(sinif.veri_turu)}</div>
      {!sinif.beyan_edildi && <span className="rozet rozet-uyari" title="Tür beyan edilmedi; varsayılan operasyonel/canlı sayılıyor — hizmet sağlığı ölçüm tazeliğini izler">beyansız</span>}
    </span>
  );
}
/** P0 (26.12.2026, denetim 49 B3): bugün geçerli künye sürümünün özeti — lisans, devreye alma, doğrulama kaynağı. */
function KunyeHucresi({ k }: { k: KunyeOzeti }) {
  const parca = [k.lisans_durumu ?? null, k.devreye_alma_tarihi ? `devreye ${k.devreye_alma_tarihi}` : null, k.dogrulama ? `${k.dogrulama}${k.kaynak && k.kaynak !== k.dogrulama ? ` (${k.kaynak})` : ""}` : null].filter(Boolean);
  return <span title={`künye geçerlilik başlangıcı ${k.gecerli_bas}; DC ${k.dc_kwp ?? "—"} kWp, AC ${k.ac_kw ?? "—"} kW`}>{parca.length ? parca.join(" · ") : <span className="bos">beyan</span>}</span>;
}

function MusteriDetay({ id, geri, sahip }: { id: string; geri: () => void; sahip: boolean }) {
  const [d, setD] = useState<KiraciDetay | null>(null);
  const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  const [notlar, setNotlar] = useState(""); const [onay, setOnay] = useState(false);
  const [sir, setSir] = useState<{ baslik: string; deger: string } | null>(null);
  const yenile = () => yonetim.kiraci(id).then((r) => { setD(r); setNotlar(r.notlar ?? ""); }).catch((e) => setHata(mesajCikar(e)));
  useEffect(() => { void yenile(); }, [id]);   // eslint-disable-line react-hooks/exhaustive-deps
  const dene = async (fn: () => Promise<unknown>, m: string) => { setHata(null); setMesaj(null); setSir(null); try { await fn(); setMesaj(m); await yenile(); } catch (e) { setHata(mesajCikar(e)); } };
  if (!d) return <Sayfa baslik="Müşteri"><SayfaIskeleti kpi={3} kart={2} /></Sayfa>;
  const askida = d.durum !== "active";
  return (
    <Sayfa baslik={d.ad} alt={`${d.plan} planı; oluşturma ${zamanTr(d.olusturma)}`} sag={<span className="cip"><Meta items={[askida ? "askıda" : "etkin", `${sayiTr(d.santraller.filter((s) => !s.arsivli).length)} santral`, `${sayiTr(d.kullanicilar.length)} kullanıcı`, ...(d.yonetici_2fa_zorunlu ? ["yönetici 2FA zorunlu"] : [])]} /></span>}>
      <button className="giris-bag" onClick={geri}>← Müşteriler</button>
      <Hata m={hata} />{mesaj && <p className="giris-bilgi" style={{ marginTop: 10 }}>{mesaj}</p>}
      {sir && <TekSeferlik baslik={sir.baslik} deger={sir.deger} />}
      <Kart baslik="Durum ve plan" alt="Askıya alma müşterinin tüm oturumlarını bir dakika içinde düşürür; giriş «hesap askıda» der">
        <div className="dugme-sira">
          {askida
            ? <button className="dugme dugme-ana" onClick={() => dene(() => yonetim.kiraciGuncelle(id, { durum: "active" }), "Müşteri yeniden etkin.")}>Etkinleştir</button>
            : onay
              ? <><button className="dugme dugme-tehlike" onClick={() => { setOnay(false); void dene(() => yonetim.kiraciGuncelle(id, { durum: "suspended" }), "Müşteri askıya alındı."); }}>Eminim, askıya al</button><button className="dugme" onClick={() => setOnay(false)}>Vazgeç</button></>
              : <button className="dugme dugme-tehlike" onClick={() => setOnay(true)}>Askıya al</button>}
          {sahip && !askida && <button className="dugme" title="Bu hesabın panelini müşteri gözüyle, salt okunur, 15 dakika; denetim izine yazılır"
            onClick={() => dene(async () => { temsilAc(await yonetim.temsil(id)); }, "Görüntüleme oturumu yeni sekmede açıldı (15 dk, salt okunur).")}>Müşteri gözüyle aç</button>}
          <label className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>Plan
            <select className="girdi kucuk" value={d.plan} onChange={(e) => dene(() => yonetim.kiraciGuncelle(id, { plan: e.target.value }), "Plan güncellendi.")}>
              {["pilot", "standart", "kurumsal", d.plan].filter((v, i, a) => a.indexOf(v) === i).map((p) => <option key={p} value={p}>{p}</option>)}
            </select></label>
        </div>
        <div className="alt-bolum">
          <label className="girdi-etiket">Notlar (yalnız platform görür)
            <textarea className="girdi" rows={3} value={notlar} onChange={(e) => setNotlar(e.target.value)} /></label>
          <button className="dugme kucuk" style={{ marginTop: 8 }} onClick={() => dene(() => yonetim.kiraciGuncelle(id, { notlar }), "Notlar kaydedildi.")}>Notları kaydet</button>
        </div>
      </Kart>
      <AbonelikKarti tenantId={id} sahip={sahip} onDegisti={() => { void yenile(); }} />   {/* v2.609 (Faz 6 F6-C): plan/durum/modül/kota eylemleri burada; «Durum ve plan» kartı Faz 1 kalıbı */}
      <Kart baslik="Kullanıcılar" alt="Rol, durum, 2FA, son giriş; işlemler müşteri kuralına tabidir (son etkin yönetici düşürülemez)">
        <KullaniciTablosu satirlar={d.kullanicilar.map((u) => ({ ...u, tenant_id: id, firma: d.ad }))} firmaGoster={false}
          islem={(fn, m) => dene(fn, m)} sirGoster={(b, v) => setSir({ baslik: b, deger: v })} />
      </Kart>
      <KullanimKarti tenantId={id} />
      <Kart baslik="Santraller" alt="Kapasite, AC sınırı, santral ve veri türü (beyan), künye, saat dilimi, piyasa segmenti, UEVÇB, son SCADA verisi, son tahmin koşusu">
        {d.santraller.length === 0 ? <Bos bas="Santral yok." /> : (
          <div className="grafik-kaydir"><table className="veri sayisal santral">
            <thead><tr><th>Santral</th><th>Kapasite<span className="birim">kWp</span></th><th>AC sınırı<span className="birim">kW</span></th><th>Tür<span className="birim">veri</span></th><th>Künye</th><th>Saat dilimi</th><th>Segment<span className="birim">UEVÇB</span></th><th>Son veri<span className="birim">SCADA</span></th><th>Son tahmin</th><th>Durum</th></tr></thead>
            <tbody>{d.santraller.map((s) => (<tr key={s.id}><td className="ad">{s.ad}</td><td>{gucTr(s.kapasite_kwp)}</td>
              <td>{s.ac_limit_kw != null ? gucTr(s.ac_limit_kw) : s.kunye?.ac_kw != null ? <span title="plants.ac_limit_kw boş; künyedeki AC gücü">{gucTr(s.kunye.ac_kw)}<span className="birim">künye</span></span> : <span className="bos">—</span>}</td>
              <td>{s.sinif ? <SinifHucresi sinif={s.sinif} /> : <span className="bos">—</span>}</td>
              <td>{s.kunye ? <KunyeHucresi k={s.kunye} /> : <span className="rozet rozet-notr" title="santral_kunye satırı yok (göç öncesi santral)">künye yok</span>}</td>
              <td>{s.tz}</td>
              <td>{s.segment ? <span title={SEGMENTLER.find((x) => x.deger === s.segment)?.etiket ?? s.segment}>{segmentKisa(s.segment)}</span> : <span className="rozet rozet-uyari" title="Segment seçilmeden KÜPST ve DSG hesaplanamaz; müşteri Santralim › Santral ayarları'ndan seçer">seçilmedi</span>}
                {s.uevcb && <div className="kunye-not kod-duz">{s.uevcb}</div>}</td>
              <td><Zaman s={s.son_scada} /></td><td><Zaman s={s.son_kosu} /></td>
              <td>{s.arsivli ? <span className="rozet rozet-notr">arşivde</span> : <span className="rozet rozet-ok">etkin</span>}</td></tr>))}</tbody>
          </table></div>)}
      </Kart>
    </Sayfa>
  );
}

function KullaniciTablosu({ satirlar, firmaGoster, islem, sirGoster }:
  { satirlar: Kullanici[]; firmaGoster: boolean; islem: (fn: () => Promise<unknown>, mesaj: string) => Promise<void>; sirGoster: (baslik: string, deger: string) => void }) {
  if (satirlar.length === 0) return <Bos bas="Kullanıcı yok." />;
  return (
    <div className="grafik-kaydir"><table className="veri sayisal santral">
      <thead><tr><th>E-posta</th>{firmaGoster && <th>Müşteri</th>}<th>Rol</th><th>Durum</th><th>2FA</th><th>Son giriş</th><th>İşlem</th></tr></thead>
      <tbody>{satirlar.map((u) => (
        <tr key={u.id}><td className="ad">{u.email}</td>{firmaGoster && <td>{u.firma}</td>}<td>{ROL_AD[u.rol] ?? u.rol}</td>
          <td>{u.aktif ? <span className="rozet rozet-ok">etkin</span> : <span className="rozet rozet-notr">pasif</span>}</td>
          <td>{u.totp_aktif ? "açık" : <span className="bos">kapalı</span>}</td><td><Zaman s={u.son_giris} /></td>
          <td><div className="dugme-sira">
            <button className="dugme kucuk" onClick={() => islem(async () => {
              const r = await yonetim.kullaniciParolaBaglantisi(u.id);
              if (r.gonderildi) return "Parola bağlantısı e-postalandı.";
              if (r.baglanti) { sirGoster("Parola belirleme bağlantısı (e-posta gönderilemedi)", r.baglanti); return "E-posta gönderilemedi; bağlantıyı elden iletin."; }
              throw new Error(r.not ?? "E-posta gönderilemedi; bağlantıyı yalnız sahip görebilir.");   // 26.10 denetim-3: operatöre bağlantı yok
            }, "Parola bağlantısı hazırlandı.")}>Parola bağlantısı</button>
            {u.totp_aktif && <button className="dugme kucuk" onClick={() => islem(() => yonetim.kullaniciIkiAdimSifirla(u.id), "2FA sıfırlandı.")}>2FA sıfırla</button>}
            <button className={`dugme kucuk${u.aktif ? " dugme-tehlike" : ""}`} onClick={() => islem(() => yonetim.kullaniciGuncelle(u.id, { aktif: !u.aktif }), u.aktif ? "Kullanıcı pasifleştirildi." : "Kullanıcı yeniden etkin.")}>{u.aktif ? "Pasifleştir" : "Etkinleştir"}</button>
          </div></td></tr>))}</tbody>
    </table></div>
  );
}

// ---------------- Kullanıcılar ----------------
export function Kullanicilar() {
  const [q, setQ] = useState(""); const [liste, setListe] = useState<Kullanici[] | null>(null);
  const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  const [sir, setSir] = useState<{ baslik: string; deger: string } | null>(null);
  const ara = (s: string) => yonetim.kullanicilar(s).then((r) => setListe(r.kullanicilar)).catch((e) => setHata(mesajCikar(e)));
  useEffect(() => { void ara(""); }, []);
  const islem = async (fn: () => Promise<unknown>, m: string) => { setHata(null); setMesaj(null); setSir(null);
    try { const r = await fn(); setMesaj(typeof r === "string" ? r : m); await ara(q); } catch (e) { setHata(mesajCikar(e)); } };   // fn metin dönerse mesaj odur
  return (
    <Sayfa baslik="Kullanıcılar" alt="Tüm müşterilerin kullanıcıları; e-posta ya da firma adıyla arayın." sag={liste ? <span className="cip"><Meta items={[`${sayiTr(liste.length)} kullanıcı`]} /></span> : undefined}>
      <Hata m={hata} />{mesaj && <p className="giris-bilgi" style={{ marginTop: 0 }}>{mesaj}</p>}
      {sir && <TekSeferlik baslik={sir.baslik} deger={sir.deger} />}
      <Kart baslik="Sonuçlar" alt={liste ? `${sayiTr(liste.length)} kullanıcı; e-posta ya da firma adıyla süzün` : undefined}>
        {/* 26.10 görsel uyum: süzgeç formu kartın içinde (müşteri panelinde form hep kart içinde; Sistem/İş kayıtları ile aynı kalıp) */}
        <form className="form-izgara" style={{ maxWidth: 560, marginTop: 0, marginBottom: 16 }} onSubmit={(e) => { e.preventDefault(); void ara(q); }}>
          <label className="girdi-etiket">Ara<input className="girdi" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e-posta ya da firma" /></label>
          <button className="dugme" type="submit">Ara</button>
        </form>
        {!liste ? <SayfaIskeleti kpi={0} kart={1} /> : <KullaniciTablosu satirlar={liste} firmaGoster islem={islem} sirGoster={(b, v) => setSir({ baslik: b, deger: v })} />}</Kart>
    </Sayfa>
  );
}

// ---------------- Başvurular ----------------
export function Basvurular() {
  const [liste, setListe] = useState<Basvuru[] | null>(null); const [hata, setHata] = useState<string | null>(null);
  const yenile = () => yonetim.basvurular().then((r) => setListe(r.basvurular)).catch((e) => setHata(mesajCikar(e)));
  useEffect(() => { void yenile(); }, []);
  const acik = (liste ?? []).filter((b) => !b.okundu).length;
  return (
    <Sayfa baslik="Başvurular" alt="Vitrindeki «Pilot ve demo talep et» formundan gelenler; dönüş e-postayla elden yapılır." sag={liste ? <span className="cip"><Meta items={[`${sayiTr(acik)} okunmamış`, `${sayiTr(liste.length)} toplam`]} /></span> : undefined}>
      <Hata m={hata} />
      <Kart baslik="Gelen talepler">
        {!liste ? <SayfaIskeleti kpi={0} kart={1} /> : liste.length === 0 ? <Bos bas="Henüz başvuru yok." /> : (
          <div className="grafik-kaydir"><table className="veri sayisal santral">
            <thead><tr><th>E-posta</th><th>Kaynak</th><th>Santral / talep</th><th>Kurulu güç<span className="birim">kWp</span></th><th>Tarih</th><th>Durum</th><th>İşlem</th></tr></thead>
            <tbody>{liste.map((b) => (<tr key={b.id}><td className="ad">{b.eposta}</td>
              <td>{b.kaynak && b.kaynak !== "vitrin" ? <span className="rozet rozet-notr">{b.kaynak_etiketi ?? b.kaynak}</span> : <span className="soluk">vitrin</span>}</td>   {/* v2.609 (F6-D): müşteri paneli talepleri */}
              <td style={{ textAlign: "left", whiteSpace: "normal" }}>{b.santral_adi ?? <span className="bos">—</span>}</td>
              <td>{b.kurulu_guc_kwp != null ? gucTr(b.kurulu_guc_kwp) : <span className="bos">—</span>}</td><td><Zaman s={b.created_at} /></td>
              <td>{b.okundu ? <span className="rozet rozet-notr">okundu</span> : <span className="rozet rozet-uyari">yeni</span>}</td>
              <td>{!b.okundu && <button className="dugme kucuk" onClick={() => yonetim.basvuruOkundu(b.id).then(yenile).catch((e) => setHata(mesajCikar(e)))}>Okundu işaretle</button>}</td></tr>))}</tbody>
          </table></div>)}
      </Kart>
    </Sayfa>
  );
}

// ---------------- Denetim izi ----------------
function DenetimTablosu({ kayitlar }: { kayitlar: DenetimKaydi[] }) {
  return (
    <div className="grafik-kaydir"><table className="veri santral plat-denetim">
      <thead><tr><th>Zaman</th><th>Kapsam</th><th>Eylem</th><th>Aktör</th><th>Müşteri</th><th>Nesne</th><th>IP</th><th className="plat-ayrinti-sutun">Ayrıntı</th></tr></thead>
      <tbody>{kayitlar.map((k) => (<tr key={k.id}><td className="ad"><Zaman s={k.zaman} /></td><td>{k.kapsam === "musteri" ? "müşteri" : k.kapsam}</td><td><span className="rozet rozet-notr" title={k.eylem}>{eylemAdi(k.eylem)}</span></td>
        <td className="plat-aktor">{k.aktor_eposta ? k.aktor_eposta.replace("@", "@\u200b") : (k.aktor_id ? k.aktor_id.slice(0, 8) : "—")}</td>   {/* v2.515: uzun adres yalnız «@» sonrasında kırılır */}
        <td>{k.kiraci_ad ?? (k.tenant_id ? <span title={k.tenant_id}>{k.tenant_id.slice(0, 8)}</span> : "—")}</td>
        <td>{k.nesne_tur ? <>{k.nesne_tur}{k.nesne_id && <span className="soluk t-etiket" title={k.nesne_id} style={{ display: "block" }}>{k.nesne_id.slice(0, 8)}</span>}</> : "—"}</td>
        <td>{k.ip ?? "—"}</td><td className="plat-ayrinti-sutun"><AyrintiCipleri a={k.ayrinti} /></td></tr>))}</tbody>
    </table></div>
  );
}
export function Denetim() {
  const [kapsam, setKapsam] = useState(""); const [eylem, setEylem] = useState(""); const [tenant, setTenant] = useState("");
  const [liste, setListe] = useState<DenetimKaydi[] | null>(null); const [hata, setHata] = useState<string | null>(null);
  const [kiracilar, setKiracilar] = useState<Kiraci[]>([]);
  useEffect(() => { yonetim.kiracilar().then((r) => setKiracilar(r.kiracilar)).catch(() => {}); }, []);
  const getir = (onceId?: number) => yonetim.denetim({ kapsam: kapsam || undefined, eylem: eylem || undefined, tenant_id: tenant || undefined, limit: 100, once_id: onceId })
    .then((r) => setListe((e) => onceId && e ? [...e, ...r.kayitlar] : r.kayitlar)).catch((e) => setHata(mesajCikar(e)));
  useEffect(() => { void getir(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Sayfa baslik="Denetim izi" alt="Platform ve müşteri eylemleri; sırlar hiçbir zaman yazılmaz.">
      <Hata m={hata} />
      <Kart baslik="Kayıtlar" alt={liste ? `${sayiTr(liste.length)} kayıt gösteriliyor` : undefined}>
        {/* 26.10 görsel uyum: süzgeç formu kartın içinde (Sistem/İş kayıtları ile aynı kalıp) */}
        <form className="form-izgara" style={{ maxWidth: 760, marginTop: 0, marginBottom: 16 }} onSubmit={(e) => { e.preventDefault(); void getir(); }}>
          <label className="girdi-etiket">Kapsam<select className="girdi" value={kapsam} onChange={(e) => setKapsam(e.target.value)}><option value="">tümü</option><option value="platform">platform</option><option value="musteri">müşteri</option></select></label>
          <label className="girdi-etiket">Eylem<select className="girdi" value={eylem} onChange={(e) => setEylem(e.target.value)}>
          <option value="">tümü</option>{Object.entries(SOZLUK.eylem).map(([kod, ad]) => <option key={kod} value={kod}>{ad}</option>)}</select></label>
          <label className="girdi-etiket">Müşteri<select className="girdi" value={tenant} onChange={(e) => setTenant(e.target.value)}>
            <option value="">tümü</option>{kiracilar.map((k) => <option key={k.id} value={k.id}>{k.ad}</option>)}</select></label>
          <button className="dugme" type="submit">Süz</button>
        </form>
        {!liste ? <SayfaIskeleti kpi={0} kart={1} /> : liste.length === 0 ? <Bos bas="Süzgece uyan kayıt yok." /> : (<>
          <DenetimTablosu kayitlar={liste} />
          {liste.length >= 100 && <button className="dugme kucuk" style={{ marginTop: 12 }} onClick={() => getir(liste[liste.length - 1].id)}>Daha eski</button>}
        </>)}
      </Kart>
    </Sayfa>
  );
}

// ---------------- Operatörler (sahip) ----------------
export function Operatorler({ ben }: { ben: Ben | null }) {
  const [liste, setListe] = useState<Operator[] | null>(null); const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  const [eposta, setEposta] = useState(""); const [rol, setRol] = useState("operator"); const [gecici, setGecici] = useState<{ email: string; parola: string } | null>(null);
  const yenile = () => yonetim.operatorler().then((r) => setListe(r.operatorler)).catch((e) => setHata(mesajCikar(e)));
  useEffect(() => { void yenile(); }, []);
  const dene = async (fn: () => Promise<unknown>, m: string) => { setHata(null); setMesaj(null); try { await fn(); setMesaj(m); await yenile(); } catch (e) { setHata(mesajCikar(e)); } };
  // 26.10 denetim-3: hassas işlemler (sahip yapma, başkasının 2FA'sını sıfırlama, sahip hesabı açma) parola + kod ister — jeton yetmez
  const [onay, setOnay] = useState<{ baslik: string; gonder: (d: { sifre: string; kod: string }) => Promise<unknown>; mesaj: string } | null>(null);
  const [oSifre, setOSifre] = useState(""); const [oKod, setOKod] = useState("");
  const onayla = (baslik: string, gonder: (d: { sifre: string; kod: string }) => Promise<unknown>, mesaj: string) => { setHata(null); setMesaj(null); setOSifre(""); setOKod(""); setOnay({ baslik, gonder, mesaj }); };
  return (
    <Sayfa baslik="Operatörler" alt="Platform personeli; yalnız sahip yönetir. Son etkin sahip düşürülemez.">
      <Hata m={hata} />{mesaj && <p className="giris-bilgi" style={{ marginTop: 0 }}>{mesaj}</p>}
      {onay && (
        <Kart baslik="Yeniden doğrulama" alt={onay.baslik}>
          <form className="form-izgara" style={{ maxWidth: 640 }} onSubmit={(e) => { e.preventDefault(); const o = onay; setOnay(null); void dene(() => o.gonder({ sifre: oSifre, kod: oKod }), o.mesaj); }}>
            <label className="girdi-etiket">Parolanız<input className="girdi" type="password" autoComplete="current-password" value={oSifre} onChange={(e) => setOSifre(e.target.value)} required /></label>
            <label className="girdi-etiket">Doğrulama kodu<input className="girdi" inputMode="numeric" autoComplete="one-time-code" value={oKod} onChange={(e) => setOKod(e.target.value)} required /></label>
            <div className="dugme-sira"><button className="dugme dugme-ana" type="submit">Onayla</button><button className="dugme" type="button" onClick={() => setOnay(null)}>Vazgeç</button></div>
          </form>
        </Kart>)}
      {gecici && <TekSeferlik baslik={`${gecici.email} için geçici parola`} deger={gecici.parola} not="Yalnız bu ekranda görünür; operatör ilk girişte parolasını değiştirir ve 2FA kurar." />}
      <Kart baslik="Personel">
        {!liste ? <SayfaIskeleti kpi={0} kart={1} /> : (
          <div className="grafik-kaydir"><table className="veri sayisal santral">
            <thead><tr><th>E-posta</th><th>Rol</th><th>Durum</th><th>2FA</th><th>Son giriş</th><th>İşlem</th></tr></thead>
            <tbody>{liste.map((o) => (<tr key={o.id}><td className="ad">{o.email}{o.id === ben?.id && <span className="rozet rozet-notr" style={{ marginLeft: 8 }}>siz</span>}</td>
              <td><select className="girdi kucuk" value={o.rol} disabled={o.id === ben?.id} onChange={(e) => { const rol = e.target.value;
                if (rol === "sahip") onayla(`${o.email} sahip yapılacak`, (d) => yonetim.operatorGuncelle(o.id, { rol, ...d }), "Rol güncellendi.");
                else void dene(() => yonetim.operatorGuncelle(o.id, { rol }), "Rol güncellendi."); }}><option value="operator">Operatör</option><option value="sahip">Sahip</option></select></td>
              <td>{o.aktif ? <span className="rozet rozet-ok">etkin</span> : <span className="rozet rozet-notr">pasif</span>}</td>
              <td>{o.totp_aktif ? "açık" : <span className="bos">kapalı</span>}</td><td><Zaman s={o.son_giris} /></td>
              <td>{o.id === ben?.id ? <span className="bos" title="Kendi hesabınız: rol ve durum başka bir sahip tarafından değiştirilir; parola ve 2FA Hesabım'da">—</span> : <div className="dugme-sira">
                {o.totp_aktif && o.id !== ben?.id && <button className="dugme kucuk" onClick={() => onayla(`${o.email} için 2FA sıfırlanacak`, (d) => yonetim.operatorGuncelle(o.id, { iki_adim_sifirla: true, ...d }), "2FA sıfırlandı; operatör girişte yeniden kurar.")}>2FA sıfırla</button>}
                {o.id !== ben?.id && <button className={`dugme kucuk${o.aktif ? " dugme-tehlike" : ""}`} onClick={() => dene(() => yonetim.operatorGuncelle(o.id, { aktif: !o.aktif }), o.aktif ? "Pasifleştirildi." : "Yeniden etkin.")}>{o.aktif ? "Pasifleştir" : "Etkinleştir"}</button>}
              </div>}</td></tr>))}</tbody>
          </table></div>)}
      </Kart>
      <Kart baslik="Yeni operatör" alt="Geçici parola yalnız bir kez gösterilir">
        <form className="form-izgara" onSubmit={(e) => { e.preventDefault();
          const ekle = async (d?: { sifre: string; kod: string }) => { const r = await yonetim.operatorEkle(eposta, rol, d); setGecici({ email: r.email, parola: r.gecici_parola }); setEposta(""); };
          if (rol === "sahip") onayla(`${eposta} sahip olarak eklenecek`, ekle, "Sahip eklendi."); else void dene(() => ekle(), "Operatör eklendi."); }}>
          <label className="girdi-etiket">E-posta<input className="girdi" type="email" value={eposta} onChange={(e) => setEposta(e.target.value)} required /></label>
          <label className="girdi-etiket">Rol<select className="girdi" value={rol} onChange={(e) => setRol(e.target.value)}><option value="operator">Operatör</option><option value="sahip">Sahip</option></select></label>
          <button className="dugme dugme-ana" type="submit">Ekle</button>
        </form>
        {rol === "sahip" && <p className="uc-not">Sahip eklerken parolanız ve doğrulama kodunuz yeniden sorulur.</p>}
      </Kart>
    </Sayfa>
  );
}

// ---------------- Hesabım ----------------
export function Hesap({ ben, onBen, onCikis }: { ben: Ben | null; onBen?: () => void; onCikis?: () => void }) {
  const [eski, setEski] = useState(""); const [yeni, setYeni] = useState(""); const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  return (
    <Sayfa baslik="Hesabım" alt={ben ? `${ben.email}, ${ben.rol === "sahip" ? "sahip" : "operatör"}; 2FA ${ben.totp_aktif ? "açık" : "kapalı"}` : undefined}>
      <Kart baslik="Parolamı değiştir" alt="Değişince diğer oturumlarınız kapanır; bu oturum yeni jetonla sürer">
        <form className="form-izgara" style={{ maxWidth: 640 }} onSubmit={(e) => { e.preventDefault(); setHata(null); setMesaj(null);
          yonetim.parolaDegistir(eski, yeni).then(() => { setMesaj("Parolanız değiştirildi."); setEski(""); setYeni(""); return yonetim.oturumYenile(); }).catch((er) => setHata(mesajCikar(er))); }}>
          <label className="girdi-etiket">Mevcut parola<input className="girdi" type="password" value={eski} autoComplete="current-password" onChange={(e) => setEski(e.target.value)} /></label>
          <label className="girdi-etiket">Yeni parola (en az 12 karakter)<input className="girdi" type="password" value={yeni} autoComplete="new-password" onChange={(e) => setYeni(e.target.value)} /></label>
          <button className="dugme" type="submit">Değiştir</button>
        </form>
        <Hata m={hata} />{mesaj && <p className="giris-bilgi">{mesaj}</p>}
      </Kart>
      <IkiAdimKarti ben={ben} onBen={onBen} onCikis={onCikis} />
    </Sayfa>
  );
}

/** Faz 0 §24 #2 (21.11.2026) — platform sahibi/operatörü kurtarma kodu yönetimi; A3 uçları yeniden kullanılır:
 *  kalan kod sayısı `ben.kalan_kurtarma` (uçtan, arayüz saymaz), rotasyon `POST /iki-adim/kurtarma-yenile` (TOTP kodu ŞART, sunucu doğrular),
 *  yeniden kurulum `POST /iki-adim/yeniden-kur` (TOTP oturumunda parola + TOTP; kurtarma oturumunda serbest) → sunucu açık oturumları düşürür,
 *  arayüz çıkış yapar, yeniden girişte mevcut IkiAdimKurulum ekranı yeni anahtarı ve kodları BİR KEZ gösterir.
 *  Kodlar yalnız React state'inde; depolama/günlük yok (TekSeferlik notu). Kurtarma oturumu ipucu jetonun `yontem` iddiasından. */
function IkiAdimKarti({ ben, onBen, onCikis }: { ben: Ben | null; onBen?: () => void; onCikis?: () => void }) {
  const [kip, setKip] = useState<"bos" | "yenile" | "yeniden">("bos");
  const [kod, setKod] = useState(""); const [sifre, setSifre] = useState("");
  const [kodlar, setKodlar] = useState<string[] | null>(null);
  const [hata, setHata] = useState<string | null>(null); const [bekliyor, setBekliyor] = useState(false);
  const kurtarmaOturumu = oturumYontemi() === "kurtarma";
  const kalan = ben?.kalan_kurtarma ?? null;
  const kapat = () => { setKip("bos"); setKod(""); setSifre(""); setHata(null); };
  const yenile = async () => {
    setHata(null); setBekliyor(true);
    try { const r = await yonetim.ikiAdimKurtarmaYenile(kod); setKodlar(r.kurtarma_kodlari); kapat(); } catch (e) { setHata(mesajCikar(e)); }
    setBekliyor(false);
  };
  const yenidenKur = async () => {
    setHata(null); setBekliyor(true);
    try { await yonetim.ikiAdimYenidenKur(kurtarmaOturumu ? {} : { sifre, kod }); onCikis?.(); return; } catch (e) { setHata(mesajCikar(e)); }
    setBekliyor(false);
  };
  if (!ben?.totp_aktif) {
    return <Kart baslik="İki adımlı doğrulama" alt="Platformda zorunludur"><p className="soluk" style={{ margin: 0 }}>Kapalı: bu durumda panel açılmamalıydı; çıkıp yeniden girin.</p></Kart>;
  }
  const kalanRozet = kalan === null ? null
    : kalan === 0 ? <span className="rozet rozet-uyari">kurtarma kodu kalmadı</span>
    : kalan <= 2 ? <span className="rozet rozet-uyari">{kalan} kurtarma kodu kaldı</span>
    : <span className="rozet rozet-ok">{kalan} kurtarma kodu</span>;
  return (
    <Kart baslik="İki adımlı doğrulama" alt="Açık; kurtarma kodları doğrulayıcıya erişemediğinizde girişi açar" sag={kalanRozet}>
      {kurtarmaOturumu && <p className="giris-yardim"><b>Bu oturumu kurtarma koduyla açtınız.</b> Doğrulayıcıyı yeniden kurmanız önerilir; bu oturumda kod yenileme ve sahip açma gibi hassas işlemler kapalıdır.</p>}
      {kodlar ? (
        <TekSeferlik liste baslik="Yeni kurtarma kodlarınız" deger={kodlar.join("\n")}
          not="Eski kodlar geçersiz. Her biri bir kez giriş sağlar; parola yöneticisine kaydedin. Yalnız bu ekranda görünür; denetim izine ve tarayıcı depolamasına yazılmaz." />
      ) : null}
      {kodlar ? (
        <div className="dugme-sira"><button className="dugme kucuk" onClick={() => { setKodlar(null); onBen?.(); }}>Kodları kaydettim, kapat</button></div>
      ) : kip === "bos" ? (
        <div className="dugme-sira">
          {!kurtarmaOturumu && <button className="dugme kucuk" onClick={() => setKip("yenile")}>Kurtarma kodlarını yenile</button>}
          <button className="dugme kucuk" onClick={() => setKip("yeniden")}>Doğrulayıcıyı yeniden kur</button>
        </div>
      ) : kip === "yenile" ? (
        <form className="form-izgara" style={{ maxWidth: 640 }} onSubmit={(e) => { e.preventDefault(); void yenile(); }}>
          <label className="girdi-etiket">Uygulamadaki 6 haneli kod<input className="girdi" inputMode="numeric" autoComplete="one-time-code" value={kod} onChange={(e) => setKod(e.target.value)} required autoFocus /></label>
          <button className="dugme" type="submit" disabled={bekliyor}>{bekliyor ? "Üretiliyor…" : "Yeni kodları üret"}</button>
          <button className="dugme" type="button" onClick={kapat} disabled={bekliyor}>Vazgeç</button>
          <p className="uc-not">Mevcut kodların tümü geçersiz olur; yeni 10 kod bir kez gösterilir.</p>
        </form>
      ) : (
        <form className="form-izgara" style={{ maxWidth: 640 }} onSubmit={(e) => { e.preventDefault(); void yenidenKur(); }}>
          {!kurtarmaOturumu && (<>
            <label className="girdi-etiket">Parolanız<input className="girdi" type="password" autoComplete="current-password" value={sifre} onChange={(e) => setSifre(e.target.value)} required autoFocus /></label>
            <label className="girdi-etiket">Uygulamadaki 6 haneli kod<input className="girdi" inputMode="numeric" autoComplete="one-time-code" value={kod} onChange={(e) => setKod(e.target.value)} required /></label>
          </>)}
          <button className="dugme dugme-tehlike" type="submit" disabled={bekliyor}>{bekliyor ? "Sıfırlanıyor…" : "Doğrulayıcıyı yeniden kur"}</button>
          <button className="dugme" type="button" onClick={kapat} disabled={bekliyor}>Vazgeç</button>
          <p className="uc-not">Mevcut doğrulayıcı ve tüm kurtarma kodları silinir, açık oturumlar kapanır. Parolanızla yeniden girince yeni anahtar ve kodlar bir kez gösterilir.</p>
        </form>
      )}
      <Hata m={hata} />
    </Kart>
  );
}
