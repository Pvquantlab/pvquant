import { SEGMENTLER } from "../../api/types";
import { Fragment, useEffect, useState } from "react";
import { hesapDurumu, tazelik, eylemAdi, SOZLUK, segmentKisa, santralTuruKisa, veriTuruKisa, abonelikRozet } from "../../lib/sozluk";   // P0 26.12: sınıf/abonelik etiketleri
import { alanAdi, denetimOzet } from "../../lib/denetimOzet";   // 26.12.2026: müşteri «Denetim kaydı» ile aynı özetleyici (özet satırı + Ek I listesi)
import { yonetim, oturumYontemi, zamanTr, yasTr, type Plan, type SistemOzet, type HizmetSagligi, type Kiraci, type KiraciDetay, type SantralSinifOzeti, type KunyeOzeti, type Kullanici, type Operator, type Basvuru, type DenetimKaydi, type Ben, type AlarmOzet } from "../../api/yonetim";
import { HizmetDurumu, Kart, Sayfa, SayfaIskeleti, sayiTr, gucTr } from "../sayfalar/parcalar";
import { Meta } from "../../lib/Meta";
import { Secici } from "../../ui/Secici";   // 26.12.2026: platformda yerel select kalmadı (aynı onChange sözleşmesi)
import { Bolum, OkBaglanti, RaporYapragi } from "../../ui/Rapor";
import { Durum, OzetBandi, OzetOlcut } from "../../ui/Ozet";
import { Tablo } from "../../ui/Tablo";
import { KullanimKarti } from "./Kullanim";
import { AbonelikKarti } from "./Abonelik";   // v2.609 (Faz 6 F6-C)
import { BantHucre, Bildirim, Bos, DurumBandi, GeriBag, Hata, LimitRozet, Zaman } from "./ortak";
import { durumTonu, mesajCikar } from "./yardimci";
import { temsilAc } from "./temsil";

/** 24.10 Faz 2 — platform sayfaları. Sayılar uydurulmaz: her değer uçtan; boş durum .bos-durum; hata metni açık.
 *  26.12.2026 (ürün sahibi kararı): Solargis PDF standardı. Genel bakış tek rapor yaprağıdır (durum bantları → özet bandı → tablolar; src/ui);
 *  öbür sayfalar müşteri paneliyle aynı rapor kartlarını (Kart/Sayfa + shell/rapor.css) kullanır. Yerel select yok (ui/Secici); uzun tablolar
 *  sabit başlıklı kapta (tablo-sabit); sayı sütunları sağa (.sayi); durum etiketleri 2 px köşeli; hap, gölge ve yuvarlak kart yok. */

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
const PLANLAR_SABIT = ["pilot", "standart", "kurumsal"];

/** Bir kez gösterilen sır (geçici parola, davet bağlantısı, kurtarma kodları): kapatınca bir daha getirilemez.
 *  Köşesiz kutu, 1 px güçlü çerçeve, solda 3 px uyarı çizgisi (gölge yok). */
function TekSeferlik({ baslik, deger, not, liste }: { baslik: string; deger: string; not?: string; liste?: boolean }) {
  const [kopya, setKopya] = useState("");
  return (
    <div className="plat-tek-seferlik" role="status">
      <div className="etiket-ust">{baslik}</div>
      <code className={`plat-anahtar plat-anahtar--kucuk${liste ? " plat-anahtar--liste" : ""}`}>{deger}</code>
      <div className="plat-kopya">
        <button className="dugme kucuk" onClick={() => { navigator.clipboard?.writeText(deger).then(() => setKopya("kopyalandı"), () => setKopya("kopyalanamadı")); }}>Kopyala</button>
        {kopya && <span className="plat-kopya-durum">{kopya}</span>}
      </div>
      <p className="plat-dipnot">{not ?? "Yalnız bu ekranda görünür; denetim izine yazılmaz."}</p>
    </div>
  );
}

// ---------------- Genel bakış ----------------
/** Sağlık bandının tek hücresi: hüküm uçtan (`ok`), solda 2 px anlam çizgisi, ad ve durum sözcüğü yazılı (hap değil). */
function Saglik({ ok, ad, deger }: { ok: boolean; ad: string; deger: string }) {
  return <BantHucre ton={ok ? "ok" : "dikkat"} ad={ad}>{deger}</BantHucre>;
}
/** 26.10 D5 — sağlık bantları: Sistem özetinden üç hüküm (zamanlayıcı, gece işlemleri, yedek); tıklayınca Sistem sayfası. Hükümler uçtan.
 *  v2.608 (F5-D): iki ayrı bant — teknik sistem (altyapı) ve müşteri hizmeti (kullanılabilir sonuç); biri ötekini sağlıklıya çevirmez. */
function SaglikSeridi({ sis, hs, git }: { sis: SistemOzet | null | "hata"; hs: HizmetSagligi | null | "hata"; git: (bolum: "sistem" | "hizmet") => void }) {
  if (sis === null) return <div className="plat-bantlar"><DurumBandi baslik="Sistem" mesgul><span className="plat-bant-not">sistem durumu alınıyor…</span></DurumBandi></div>;
  if (sis === "hata") return <div className="plat-bantlar"><DurumBandi baslik="Sistem"><BantHucre ton="dikkat" ad="Durum">sistem durumu alınamadı</BantHucre></DurumBandi></div>;
  const yedekSorun = sis.yedek.bayat || (sis.yedek.son_deneme ? !sis.yedek.son_deneme.tamam : false);
  const isSorun = !sis.gece_turu.taze || (sis.izlenen?.bayat.length ?? 0) > 0;   // v2.516 (#3): izlenen işler de banda girer
  return (
    <div className="plat-bantlar">
      <DurumBandi baslik="Sistem" title="Sistem sağlığı" onClick={() => git("sistem")} git="Sistem sağlığı →">
        <Saglik ok={sis.nabiz.durum === "calisiyor"} ad="Zamanlayıcı" deger={sis.nabiz.durum === "calisiyor" ? "çalışıyor" : sis.nabiz.durum === "sessiz" ? "sessiz" : "nabız yok"} />
        <Saglik ok={!isSorun} ad="Gece işlemleri" deger={tazelik(isSorun)} />
        <Saglik ok={!yedekSorun} ad="Yedek" deger={yasTr(sis.yedek.son_basarili)} />
      </DurumBandi>
      <DurumBandi baslik="Müşteri hizmeti" title="Müşteri hizmet sağlığı" onClick={() => git("hizmet")} git="Müşteri hizmet sağlığı →" mesgul={hs === null}>
        {hs === null ? <span className="plat-bant-not">hizmet sağlığı alınıyor…</span>
          : hs === "hata" ? <BantHucre ton="dikkat" ad="Durum">hizmet sağlığı alınamadı</BantHucre>
          : <>
            <BantHucre ton={durumTonu(hs.ozet.durum)} ad="Hüküm">{hs.ozet.etiket}</BantHucre>
            <BantHucre ad="Santral">{sayiTr(hs.ozet.sayim.kritik ?? 0)} kritik · {sayiTr(hs.ozet.sayim.dikkat ?? 0)} dikkat</BantHucre>
            <BantHucre ad="Kuruluş">{sayiTr(hs.ozet.dikkat_kurulus ?? 0)} / {sayiTr(hs.ozet.kurulus ?? hs.kuruluslar.length)} kuruluşta dikkat</BantHucre></>}
      </DurumBandi>
    </div>
  );
}
export function GenelBakis({ git }: { git: (s: "musteriler" | "basvurular" | "denetim" | "sistem") => void }) {
  const [k, setK] = useState<Kiraci[] | null>(null);
  const [sis, setSis] = useState<SistemOzet | null | "hata">(null);   // 26.10 D5: sağlık bandı (aynı /sistem ucu)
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
  const okunmamis = b.filter((x) => !x.okundu).length;
  const alarm = al && al !== "hata" ? al : null;
  const hizmeteGit = () => { try { sessionStorage.setItem("pvq_platform_sistem_bolum", "hizmet"); } catch { /* gizli pencere */ } git("sistem"); };
  return (
    <Sayfa baslik="Genel bakış" alt="Müşteriler, santraller ve son işlemler; tüm sayılar canlı veritabanından.">
      <div className="ui plat-gb">
        <RaporYapragi>
          <Hata m={hata} />
          <SaglikSeridi sis={sis} hs={hs} git={(bolum) => { try { sessionStorage.setItem("pvq_platform_sistem_bolum", bolum); } catch { /* gizli pencere */ } git("sistem"); }} />
          {/* yönetici özeti: beş ölçüt tek yüzeyde, aralarında kıl çizgi; dikkat ve kritik hücrede 3 px üst çizgi + yazılı durum (dolgu yok) */}
          <OzetBandi className="plat-ozet-5" aria-label="Platform özeti">
            <OzetOlcut etiket="Müşteri" deger={sayiTr(k.length)} alt={`${sayiTr(etkin.length)} etkin, ${sayiTr(k.length - etkin.length)} askıda`} />
            <OzetOlcut etiket="Etkin santral" deger={sayiTr(k.reduce((a, x) => a + x.santral, 0))} alt={kwp ? `${gucTr(kwp)} kWp kurulu güç` : "kurulu güç yok"} />
            <OzetOlcut etiket="Etkin kullanıcı" deger={sayiTr(k.reduce((a, x) => a + x.kullanici, 0))} alt="tüm müşteriler" />
            <OzetOlcut etiket="Okunmamış başvuru" deger={sayiTr(okunmamis)} ton={okunmamis > 0 ? "dikkat" : undefined}
              durum={okunmamis > 0 ? <Durum ton="dikkat">okunmayı bekliyor</Durum> : undefined} alt={`${sayiTr(b.length)} toplam`} />
            {/* v2.516 (#5): açık alarm = okunmamış ve 7 günden yeni (müşteri panelindeki tanım); kural etiketi arka uçtan */}
            <OzetOlcut etiket="Açık alarm" deger={alarm ? sayiTr(alarm.acik) : "—"} ton={alarm && alarm.acik > 0 ? "kritik" : undefined}
              durum={alarm ? (alarm.acik > 0 ? <Durum ton="kritik">{sayiTr(alarm.musteri)} müşteride açık</Durum> : <Durum ton="ok">açık alarm yok</Durum>) : undefined}
              alt={al === "hata" ? "alarm özeti alınamadı" : !alarm ? "alınıyor…" : alarm.acik === 0 ? `son ${sayiTr(alarm.pencere_gun)} günün okunmamış alarmları sayılır`
                : `${alarm.kurallar[0].etiket} ${sayiTr(alarm.kurallar[0].adet)}${alarm.kurallar.length > 1 ? `, +${sayiTr(alarm.kurallar.length - 1)} kural` : ""}`} />
          </OzetBandi>
          {/* v2.608 (F5-D): dikkat gereken santraller — hizmet sağlığından (iş başarısı değil, kayıtların kendisi); «Tümü» Sistem › Müşteri hizmet sağlığı */}
          {hs && hs !== "hata" && (() => { const SIRA = ["kritik", "dikkat"]; const tum = hs.santraller.filter((p) => SIRA.includes(p.durum))
              .sort((x, y) => SIRA.indexOf(x.durum) - SIRA.indexOf(y.durum) || x.ad.localeCompare(y.ad, "tr")); const dikkat = tum.slice(0, 10); return (
            <Bolum id="plat-dikkat" baslik="Dikkat gereken santraller" altSatir cizgisiz={dikkat.length > 0}
              alt={`Hizmet sağlığı kritik ya da dikkat olan ${sayiTr(tum.length)} santral${tum.length > 10 ? ", kritikler önce, ilk 10" : ""}; hüküm veri, tahmin, program, mutabakat ve alarm boyutlarından.`}
              sag={<OkBaglanti onClick={hizmeteGit}>Tümü</OkBaglanti>}>
              {dikkat.length === 0 ? <Bos bas="Dikkat gereken santral yok." alt="Bütün etkin santrallerde veri, tahmin, program, mutabakat ve alarm boyutları eşik içinde ya da bekleme/doğrulama durumunda." /> : (
                <div className="ui-kaydir"><Tablo>
                  <thead><tr><th scope="col">Müşteri</th><th scope="col">Santral</th><th scope="col" className="dar">Hüküm</th><th scope="col">Eylem gereken</th></tr></thead>
                  <tbody>{dikkat.map((p) => (
                    <tr key={p.id}><td>{p.kiraci}</td><td>{p.ad}</td><td className="dar"><HizmetDurumu durum={p.durum} etiket={p.etiket} /></td>
                      <td className="esnek">{p.eylem_gereken.length ? (p.boyutlar[p.eylem_gereken[0]]?.neden ?? p.eylem_gereken[0]) : "—"}{p.eylem_gereken.length > 1 ? <span className="soluk"> · +{sayiTr(p.eylem_gereken.length - 1)} boyut</span> : null}</td></tr>))}</tbody>
                </Tablo></div>)}
            </Bolum>); })()}
          <Bolum id="plat-son-islemler" baslik="Son işlemler" altSatir cizgisiz={d.length > 0}
            alt={`Denetim izinin son 12 kaydı; «${eylemAdi("kiraci_goruntule")}» izleri yalnız Denetim izi sayfasında.`}
            sag={<OkBaglanti onClick={() => git("denetim")}>Tümü</OkBaglanti>}>
            {d.length === 0 ? <Bos bas="Henüz kayıt yok." /> : <DenetimTablosu kayitlar={d} />}
          </Bolum>
        </RaporYapragi>
      </div>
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
          <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal santral plat-musteriler">
            <thead><tr><th scope="col">Müşteri</th><th scope="col">Plan</th><th>Hesap</th><th>Abonelik</th><th>Santral</th><th scope="col" className="sayi">Kurulu güç<span className="birim">kWp</span></th><th scope="col" className="sayi">Kullanıcı</th><th scope="col">Son giriş</th><th scope="col">Oluşturma</th><th aria-hidden="true"></th></tr></thead>
            <tbody>{liste.map((k) => (
              <tr key={k.id} className="satir-tikla" tabIndex={0} onClick={() => setSecili(k.id)} onKeyDown={(e) => { if (e.key === "Enter") setSecili(k.id); }}>
                <td className="ad">{k.ad}</td><td>{k.plan}</td><td><DurumRozet durum={k.durum} /></td><td><AbonelikRozet k={k} /></td>
                <td className="sayi"><LimitRozet kullanim={k.santral} limit={planlar[k.plan]?.santral_limit} /></td>
                <td className="sayi">{k.kurulu_guc_kwp ? gucTr(k.kurulu_guc_kwp) : <span className="bos">—</span>}</td>
                <td className="sayi"><LimitRozet kullanim={k.kullanici} limit={planlar[k.plan]?.kullanici_limit} /></td>
                <td><Zaman s={k.son_giris} /></td><td><Zaman s={k.olusturma} /></td>
                <td className="sayi"><svg className="satir-ok" width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M7 4l6 6-6 6"/></svg></td>
              </tr>))}</tbody>
          </table></div>)}
      </Kart>
      <Kart baslik="Yeni müşteri" alt="Firma ve ilk yönetici; yönetici parolasını davet bağlantısıyla kendisi belirler (72 saat)">
        <form className="form-izgara" onSubmit={(e) => { e.preventDefault(); void olustur(); }}>
          <label className="girdi-etiket">Firma adı<input className="girdi" value={firma} onChange={(e) => setFirma(e.target.value)} placeholder="ör. Güneş Enerji A.Ş." required /></label>
          <label className="girdi-etiket">İlk yönetici e-postası<input className="girdi" type="email" value={eposta} onChange={(e) => setEposta(e.target.value)} placeholder="yonetici@firma.com" required /></label>
          <label className="girdi-etiket">Plan<Secici className="girdi" value={plan} onChange={(e) => setPlan(e.target.value)}>{PLANLAR_SABIT.map((p) => <option key={p} value={p}>{p}</option>)}</Secici></label>
          <button className="dugme dugme-ana" type="submit" disabled={mesgul}>{mesgul ? "Açılıyor…" : "Hesabı aç"}</button>
        </form>
        {sonuc && (sonuc.davet_gonderildi
          ? <Bildirim m="Müşteri hesabı açıldı; davet e-postası gönderildi." />
          : sonuc.davet_baglantisi
            ? <div style={{ marginTop: 14 }}><TekSeferlik baslik="Davet bağlantısı (e-posta gönderilemedi, elden iletin)" deger={sonuc.davet_baglantisi} /></div>
            : <Hata m={`Müşteri hesabı açıldı, ancak davet e-postası gönderilemedi. ${sonuc.not ?? "Bağlantıyı yalnız sahip görebilir."}`} />)}
      </Kart>
    </Sayfa>
  );
}

/** P0 (26.12.2026, denetim 49 B1): santral türü + veri türü; beyan edilmediyse varsayılan olduğu açıkça yazılır (müşteri Santralim › Ayarlar'dan beyan eder).
 *  Solargis uyarlaması: iki satırlı hücre (tür üstte, veri türü altta künye puntosunda); «beyansız» 2 px köşeli uyarı etiketi olarak üçüncü satıra iner. */
function SinifHucresi({ sinif }: { sinif: SantralSinifOzeti }) {
  return (
    <span className="plat-sinif" title={`${sinif.santral_turu_etiketi}; ${sinif.veri_turu_etiketi}${sinif.tazelik_izlenir ? "" : " — ölçüm tazeliği izlenmez"}`}>
      {santralTuruKisa(sinif.santral_turu)}<div className="kunye-not">{veriTuruKisa(sinif.veri_turu)}</div>
      {!sinif.beyan_edildi && <span className="rozet rozet-uyari" title="Tür beyan edilmedi; varsayılan operasyonel/canlı sayılıyor — hizmet sağlığı ölçüm tazeliğini izler">beyansız</span>}
    </span>
  );
}
/** P0 (26.12.2026, denetim 49 B3): bugün geçerli künye sürümünün özeti — lisans, devreye alma, doğrulama kaynağı.
 *  Solargis uyarlaması: metin ve sıra aynı; her parça tek parça kalır (tarih tirede kırılmaz), satır yalnız «·» ayracından sonra kırılır. */
function KunyeHucresi({ k }: { k: KunyeOzeti }) {
  const parca = [k.lisans_durumu ?? null, k.devreye_alma_tarihi ? `devreye ${k.devreye_alma_tarihi}` : null, k.dogrulama ? `${k.dogrulama}${k.kaynak && k.kaynak !== k.dogrulama ? ` (${k.kaynak})` : ""}` : null].filter(Boolean);
  return <span title={`künye geçerlilik başlangıcı ${k.gecerli_bas}; DC ${k.dc_kwp ?? "—"} kWp, AC ${k.ac_kw ?? "—"} kW`}>{parca.length ? parca.map((p, i) => <Fragment key={i}><span className="plat-kunye-parca">{p}{i < parca.length - 1 && " ·"}</span>{" "}</Fragment>) : <span className="bos">beyan</span>}</span>;
}

function MusteriDetay({ id, geri, sahip }: { id: string; geri: () => void; sahip: boolean }) {
  const [d, setD] = useState<KiraciDetay | null>(null);
  const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  const [notlar, setNotlar] = useState(""); const [onay, setOnay] = useState(false);
  const [sir, setSir] = useState<{ baslik: string; deger: string } | null>(null);
  const yenile = () => yonetim.kiraci(id).then((r) => { setD(r); setNotlar(r.notlar ?? ""); }).catch((e) => setHata(mesajCikar(e)));
  useEffect(() => { void yenile(); }, [id]);   // eslint-disable-line react-hooks/exhaustive-deps
  const dene = async (fn: () => Promise<unknown>, m: string) => { setHata(null); setMesaj(null); setSir(null); try { await fn(); setMesaj(m); await yenile(); } catch (e) { setHata(mesajCikar(e)); } };
  if (!d) return <Sayfa baslik="Müşteri"><GeriBag ad="Müşteriler" onClick={geri} /><Hata m={hata} />{!hata && <SayfaIskeleti kpi={3} kart={2} />}</Sayfa>;
  const askida = d.durum !== "active";
  return (
    <Sayfa baslik={d.ad} alt={`${d.plan} planı; oluşturma ${zamanTr(d.olusturma)}`} sag={<span className="cip"><Meta items={[askida ? "askıda" : "etkin", `${sayiTr(d.santraller.filter((s) => !s.arsivli).length)} santral`, `${sayiTr(d.kullanicilar.length)} kullanıcı`, ...(d.yonetici_2fa_zorunlu ? ["yönetici 2FA zorunlu"] : [])]} /></span>}>
      <GeriBag ad="Müşteriler" onClick={geri} />
      <Hata m={hata} /><Bildirim m={mesaj} />
      {sir && <TekSeferlik baslik={sir.baslik} deger={sir.deger} />}
      <Kart baslik="Durum ve plan" alt="Askıya alma müşterinin tüm oturumlarını bir dakika içinde düşürür; giriş «hesap askıda» der">
        <div className="plat-eylemler">
          {askida
            ? <button className="dugme dugme-ana" onClick={() => dene(() => yonetim.kiraciGuncelle(id, { durum: "active" }), "Müşteri yeniden etkin.")}>Etkinleştir</button>
            : onay
              ? <><button className="dugme dugme-tehlike" onClick={() => { setOnay(false); void dene(() => yonetim.kiraciGuncelle(id, { durum: "suspended" }), "Müşteri askıya alındı."); }}>Eminim, askıya al</button><button className="dugme" onClick={() => setOnay(false)}>Vazgeç</button></>
              : <button className="dugme dugme-tehlike" onClick={() => setOnay(true)}>Askıya al</button>}
          {sahip && !askida && <button className="dugme" title="Bu hesabın panelini müşteri gözüyle, salt okunur, 15 dakika; denetim izine yazılır"
            onClick={() => dene(async () => { temsilAc(await yonetim.temsil(id)); }, "Görüntüleme oturumu yeni sekmede açıldı (15 dk, salt okunur).")}>Müşteri gözüyle aç</button>}
          <label className="girdi-etiket">Plan
            <Secici className="girdi" value={d.plan} onChange={(e) => dene(() => yonetim.kiraciGuncelle(id, { plan: e.target.value }), "Plan güncellendi.")}>
              {[...PLANLAR_SABIT, d.plan].filter((v, i, a) => a.indexOf(v) === i).map((p) => <option key={p} value={p}>{p}</option>)}
            </Secici></label>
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
          <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal santral plat-santraller">
            <thead><tr><th scope="col">Santral</th><th scope="col" className="sayi">Kapasite<span className="birim">kWp</span></th><th>AC sınırı<span className="birim">kW</span></th><th>Tür<span className="birim">veri</span></th><th>Künye</th><th scope="col">Saat dilimi</th><th scope="col">Segment<span className="birim">UEVÇB</span></th><th scope="col">Son veri<span className="birim">SCADA</span></th><th scope="col">Son tahmin</th><th scope="col">Durum</th></tr></thead>
            <tbody>{d.santraller.map((s) => (<tr key={s.id}><td className="ad">{s.ad}</td><td className="sayi">{gucTr(s.kapasite_kwp)}</td>
              <td className="sayi plat-ac">{s.ac_limit_kw != null ? gucTr(s.ac_limit_kw) : s.kunye?.ac_kw != null ? <span title="plants.ac_limit_kw boş; künyedeki AC gücü">{gucTr(s.kunye.ac_kw)}<span className="birim">künye</span></span> : <span className="bos">—</span>}</td>
              <td>{s.sinif ? <SinifHucresi sinif={s.sinif} /> : <span className="bos">—</span>}</td>
              <td className="plat-kunye">{s.kunye ? <KunyeHucresi k={s.kunye} /> : <span className="rozet rozet-notr" title="santral_kunye satırı yok (göç öncesi santral)">künye yok</span>}</td>
              <td>{s.tz}</td>
              <td>{s.segment ? <span title={SEGMENTLER.find((x) => x.deger === s.segment)?.etiket ?? s.segment}>{segmentKisa(s.segment)}</span> : <span className="rozet rozet-uyari" title="Segment seçilmeden KÜPST ve DSG hesaplanamaz; müşteri Santralim › Santral ayarları'ndan seçer">seçilmedi</span>}
                {s.uevcb && <div className="kunye-not kod-duz">{s.uevcb}</div>}</td>
              <td className="plat-zaman-sar"><Zaman s={s.son_scada} sar /></td><td className="plat-zaman-sar"><Zaman s={s.son_kosu} sar /></td>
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
    <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal santral">
      <thead><tr><th scope="col">E-posta</th>{firmaGoster && <th scope="col">Müşteri</th>}<th scope="col">Rol</th><th scope="col">Durum</th><th scope="col">2FA</th><th scope="col">Son giriş</th><th scope="col">İşlem</th></tr></thead>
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
      <Hata m={hata} /><Bildirim m={mesaj} />
      {sir && <TekSeferlik baslik={sir.baslik} deger={sir.deger} />}
      <Kart baslik="Sonuçlar" alt={liste ? `${sayiTr(liste.length)} kullanıcı; e-posta ya da firma adıyla süzün` : undefined}>
        {/* 26.10 görsel uyum: süzgeç formu kartın içinde (müşteri panelinde form hep kart içinde; Sistem/İş kayıtları ile aynı kalıp) */}
        <form className="form-izgara" style={{ maxWidth: 560, marginTop: 0, marginBottom: 14 }} onSubmit={(e) => { e.preventDefault(); void ara(q); }}>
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
          <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal santral">
            <thead><tr><th scope="col">E-posta</th><th scope="col">Kaynak</th><th scope="col" className="esnek">Santral / talep</th><th scope="col" className="sayi">Kurulu güç<span className="birim">kWp</span></th><th scope="col">Tarih</th><th scope="col">Durum</th><th scope="col">İşlem</th></tr></thead>
            {/* v2.609 (F6-D): kaynak sütunu müşteri paneli taleplerini vitrin formundan ayırır */}
            <tbody>{liste.map((b) => (<tr key={b.id}><td className="ad">{b.eposta}</td>
              <td>{b.kaynak && b.kaynak !== "vitrin" ? <span className="rozet rozet-notr">{b.kaynak_etiketi ?? b.kaynak}</span> : <span className="soluk">vitrin</span>}</td>
              <td className="esnek">{b.santral_adi ?? <span className="bos">—</span>}</td>
              <td className="sayi">{b.kurulu_guc_kwp != null ? gucTr(b.kurulu_guc_kwp) : <span className="bos">—</span>}</td><td><Zaman s={b.created_at} /></td>
              <td>{b.okundu ? <span className="rozet rozet-notr">okundu</span> : <span className="rozet rozet-uyari">yeni</span>}</td>
              <td>{!b.okundu && <button className="dugme kucuk" onClick={() => yonetim.basvuruOkundu(b.id).then(yenile).catch((e) => setHata(mesajCikar(e)))}>Okundu işaretle</button>}</td></tr>))}</tbody>
          </table></div>)}
      </Kart>
    </Sayfa>
  );
}

// ---------------- Denetim izi ----------------
/** Denetim tablosu (Solargis teknik tablosu; müşteri «Denetim kaydı» ile aynı dil): beş sütun, sabit sütun planı (1440 px'te kesilme yok).
 *  Hiçbir alan düşmez: kapsam ve eylem kodu işlem adının, IP aktörün, nesne türü ve kimliği müşterinin altında; ayrıntı tek özet satırı +
 *  çok alanlı kayıtta açılır Ek I anahtar–değer listesi. `sabit`: uzun listede başlık satırı kendi kaydırma kabında sabit kalır. */
function DenetimTablosu({ kayitlar, sabit = false }: { kayitlar: DenetimKaydi[]; sabit?: boolean }) {
  return (
    <div className={`grafik-kaydir dk-tablo plat-dk${sabit ? " tablo-sabit" : ""}`}><table className="veri">
      <thead><tr><th scope="col">Zaman</th><th scope="col">İşlem</th><th scope="col">Aktör</th><th scope="col">Müşteri</th><th scope="col">Ayrıntı</th></tr></thead>
      <tbody>{kayitlar.map((k) => <DenetimSatiri key={k.id} k={k} />)}</tbody>
    </table></div>
  );
}
function DenetimSatiri({ k }: { k: DenetimKaydi }) {
  const ad = eylemAdi(k.eylem); const { ozet, kalan, toplam } = denetimOzet(k.ayrinti);
  return (
    <tr>
      <td className="dk-zaman"><Zaman s={k.zaman} sar /></td>
      <td>
        <span className="dk-islem">{ad}</span>
        <span className="dk-kod">{k.kapsam === "musteri" ? "müşteri" : k.kapsam}{ad !== k.eylem && <> · <span className="kod-duz">{k.eylem}</span></>}</span>
      </td>
      <td>
        {k.aktor_eposta ?? (k.aktor_id ? <span title={k.aktor_id}>{k.aktor_id.slice(0, 8)}</span> : "—")}
        {k.ip && <span className="dk-kod">IP {k.ip}</span>}
      </td>
      <td>
        {k.kiraci_ad ?? (k.tenant_id ? <span title={k.tenant_id}>{k.tenant_id.slice(0, 8)}</span> : "—")}
        {k.nesne_tur && <span className="dk-kod">{k.nesne_tur}{k.nesne_id && <> · <span title={k.nesne_id}>{k.nesne_id.slice(0, 8)}</span></>}</span>}
      </td>
      <td className="dk-ayrinti-hucre">
        {toplam === 0 ? <span className="soluk">—</span> : (
          <span className="dk-ozet">{ozet.map(([alan, deger], i) => <span key={alan}>{i > 0 && <i> · </i>}<b>{alanAdi(alan)}:</b> {deger}</span>)}</span>)}
        {kalan.length > 0 && (
          <details className="dk-ayrinti"><summary>Ayrıntı ({sayiTr(toplam)} alan)</summary>
            <dl className="dk-liste">{kalan.map(([alan, deger]) => <Fragment key={alan}><dt>{alanAdi(alan)}</dt><dd>{deger}</dd></Fragment>)}</dl>
          </details>)}
      </td>
    </tr>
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
        <form className="form-izgara" style={{ maxWidth: 820, marginTop: 0, marginBottom: 14 }} onSubmit={(e) => { e.preventDefault(); void getir(); }}>
          <label className="girdi-etiket">Kapsam<Secici className="girdi" value={kapsam} onChange={(e) => setKapsam(e.target.value)}><option value="">tümü</option><option value="platform">platform</option><option value="musteri">müşteri</option></Secici></label>
          <label className="girdi-etiket">Eylem<Secici className="girdi" value={eylem} onChange={(e) => setEylem(e.target.value)}>
          <option value="">tümü</option>{Object.entries(SOZLUK.eylem).map(([kod, ad]) => <option key={kod} value={kod}>{ad}</option>)}</Secici></label>
          <label className="girdi-etiket">Müşteri<Secici className="girdi" value={tenant} onChange={(e) => setTenant(e.target.value)}>
            <option value="">tümü</option>{kiracilar.map((k) => <option key={k.id} value={k.id}>{k.ad}</option>)}</Secici></label>
          <button className="dugme" type="submit">Süz</button>
        </form>
        {!liste ? <SayfaIskeleti kpi={0} kart={1} /> : liste.length === 0 ? <Bos bas="Süzgece uyan kayıt yok." /> : (<>
          <DenetimTablosu kayitlar={liste} sabit />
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
      <Hata m={hata} /><Bildirim m={mesaj} />
      {onay && (
        <Kart className="plat-onay" baslik="Yeniden doğrulama" alt={onay.baslik}>
          <form className="form-izgara" style={{ maxWidth: 640 }} onSubmit={(e) => { e.preventDefault(); const o = onay; setOnay(null); void dene(() => o.gonder({ sifre: oSifre, kod: oKod }), o.mesaj); }}>
            <label className="girdi-etiket">Parolanız<input className="girdi" type="password" autoComplete="current-password" value={oSifre} onChange={(e) => setOSifre(e.target.value)} required autoFocus /></label>
            <label className="girdi-etiket">Doğrulama kodu<input className="girdi" inputMode="numeric" autoComplete="one-time-code" value={oKod} onChange={(e) => setOKod(e.target.value)} required /></label>
            <div className="dugme-sira"><button className="dugme dugme-ana" type="submit">Onayla</button><button className="dugme" type="button" onClick={() => setOnay(null)}>Vazgeç</button></div>
          </form>
        </Kart>)}
      {gecici && <TekSeferlik baslik={`${gecici.email} için geçici parola`} deger={gecici.parola} not="Yalnız bu ekranda görünür; operatör ilk girişte parolasını değiştirir ve 2FA kurar." />}
      <Kart baslik="Personel">
        {!liste ? <SayfaIskeleti kpi={0} kart={1} /> : (
          <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal santral">
            <thead><tr><th scope="col">E-posta</th><th scope="col">Rol</th><th scope="col">Durum</th><th scope="col">2FA</th><th scope="col">Son giriş</th><th scope="col">İşlem</th></tr></thead>
            <tbody>{liste.map((o) => (<tr key={o.id}><td className="ad">{o.email}{o.id === ben?.id && <span className="rozet rozet-notr" style={{ marginLeft: 8 }}>siz</span>}</td>
              <td><Secici className="girdi kucuk" aria-label={`${o.email} rolü`} value={o.rol} disabled={o.id === ben?.id} onChange={(e) => { const rol = e.target.value;
                if (rol === "sahip") onayla(`${o.email} sahip yapılacak`, (d) => yonetim.operatorGuncelle(o.id, { rol, ...d }), "Rol güncellendi.");
                else void dene(() => yonetim.operatorGuncelle(o.id, { rol }), "Rol güncellendi."); }}><option value="operator">Operatör</option><option value="sahip">Sahip</option></Secici></td>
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
          <label className="girdi-etiket">Rol<Secici className="girdi" value={rol} onChange={(e) => setRol(e.target.value)}><option value="operator">Operatör</option><option value="sahip">Sahip</option></Secici></label>
          <button className="dugme dugme-ana" type="submit">Ekle</button>
        </form>
        {rol === "sahip" && <p className="plat-dipnot">Sahip eklerken parolanız ve doğrulama kodunuz yeniden sorulur.</p>}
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
        <Hata m={hata} /><Bildirim m={mesaj} />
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
    return <Kart baslik="İki adımlı doğrulama" alt="Platformda zorunludur"><p className="plat-not plat-not--uyari">Kapalı: bu durumda panel açılmamalıydı; çıkıp yeniden girin.</p></Kart>;
  }
  const kalanRozet = kalan === null ? null
    : kalan === 0 ? <span className="rozet rozet-uyari">kurtarma kodu kalmadı</span>
    : kalan <= 2 ? <span className="rozet rozet-uyari">{kalan} kurtarma kodu kaldı</span>
    : <span className="rozet rozet-ok">{kalan} kurtarma kodu</span>;
  return (
    <Kart baslik="İki adımlı doğrulama" alt="Açık; kurtarma kodları doğrulayıcıya erişemediğinizde girişi açar" sag={kalanRozet}>
      {kurtarmaOturumu && <p className="plat-not plat-not--uyari"><b>Bu oturumu kurtarma koduyla açtınız.</b> Doğrulayıcıyı yeniden kurmanız önerilir; bu oturumda kod yenileme ve sahip açma gibi hassas işlemler kapalıdır.</p>}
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
          <div className="form-tam dugme-sira">
            <button className="dugme" type="submit" disabled={bekliyor}>{bekliyor ? "Üretiliyor…" : "Yeni kodları üret"}</button>
            <button className="dugme" type="button" onClick={kapat} disabled={bekliyor}>Vazgeç</button>
          </div>
          <p className="plat-dipnot form-tam">Mevcut kodların tümü geçersiz olur; yeni 10 kod bir kez gösterilir.</p>
        </form>
      ) : (
        <form className="form-izgara" style={{ maxWidth: 640 }} onSubmit={(e) => { e.preventDefault(); void yenidenKur(); }}>
          {!kurtarmaOturumu && (<>
            <label className="girdi-etiket">Parolanız<input className="girdi" type="password" autoComplete="current-password" value={sifre} onChange={(e) => setSifre(e.target.value)} required autoFocus /></label>
            <label className="girdi-etiket">Uygulamadaki 6 haneli kod<input className="girdi" inputMode="numeric" autoComplete="one-time-code" value={kod} onChange={(e) => setKod(e.target.value)} required /></label>
          </>)}
          <div className="form-tam dugme-sira">
            <button className="dugme dugme-tehlike" type="submit" disabled={bekliyor}>{bekliyor ? "Sıfırlanıyor…" : "Doğrulayıcıyı yeniden kur"}</button>
            <button className="dugme" type="button" onClick={kapat} disabled={bekliyor}>Vazgeç</button>
          </div>
          <p className="plat-dipnot form-tam">Mevcut doğrulayıcı ve tüm kurtarma kodları silinir, açık oturumlar kapanır. Parolanızla yeniden girince yeni anahtar ve kodlar bir kez gösterilir.</p>
        </form>
      )}
      <Hata m={hata} />
    </Kart>
  );
}
