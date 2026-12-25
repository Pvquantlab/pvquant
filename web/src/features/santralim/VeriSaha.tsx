/** Faz 1 (25.12.2026) — «Veri ve Saha Bağlantısı» sekmesi: özet şeridi + numaralı kartlar, tek sütun, rapor dili.
 *  Bu dosya yalnız ÇİZER ve kullanıcı eylemini geri bildirir: durum, API çağrıları ve yarış korumaları Santralim.tsx'te kalır.
 *  Sözlükler ve saf hesaplar veriSahaHesap.ts'te; seçim kutuları Acilir.tsx. Stil içe aktarılmaz (Node'da çizilebilir): sekmeye özel
 *  stil veriSaha.css'tedir, Santralim.tsx içe aktarır. Görünen her sayı ve metin sunucu yanıtından gelir; örnek veri ve sahte anahtar yoktur. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import type { BulutKimlikDurum, BulutKimlikSonuc, EdgeToplayici, EdgeToplayiciYeni, GolgeGorunum, OlayAdaylari, PilotDurum, PilotHazirlik, PilotKapi, Sensor, Sensorler, VeriYoluOzet, VeriYoluSinama } from "../../api/types";
import { yuzdeTr } from "../../lib/bicim";
import { sayiTr, YerTutucu } from "../sayfalar/parcalar";
import { Acilir } from "./Acilir";
import { HEDEF_FORMU_BOS, KAYNAK_ETIKET, KOD_SARTI_DURUMU, KUNYE_ROZET, KUNYE_SECENEK, OLCUMLER, OLCUM_SECENEKLERI, PILOT_DURUM, PILOT_GUVEN, SENSOR_DURUM, SENSOR_TURLERI, SINAMA_ETIKET, SINIR_SECENEK,
  anKisa, buyukBas, eskiAlanMi, gunKisa, hedefDugmeleri, kunyeDegeri, kunyeIslemi, kunyeKaynagi, kunyeSayimi, ozetSeridi, protokolKurallari, sartGruplari, sartMetni, tarihTr, tekilNot, yolDurumu,
  type AcilirSecenek, type BaglantiFormu, type HedefFormu, type OzetHucresi, type OzetTon, type SensorForm } from "./veriSahaHesap";

export interface VeriSahaOzellik {
  plantId: string; yazabilir: boolean;
  /** sağlık özeti: geçerli ve şüpheli saat sayıları */
  islenenSaat: number; anomaliSaat: number;
  /** <VeriDefteri …/> — Santralim.tsx'te kurulur (yükleniyor / hata durumlarıyla) */
  defterTablosu: ReactNode;
  // Kart 1 — veri kaynakları ve hedef bağlantı
  vy: VeriYoluOzet | null; vyDurum: "bekliyor" | "tamam" | "hata";
  vyf: HedefFormu; setVyf: (f: HedefFormu) => void; vyb: BaglantiFormu; setVyb: (b: BaglantiFormu) => void;
  vyMesaj: string | null; sinama: VeriYoluSinama | null | "bekliyor"; noktaMesaj: string | null;
  vyKaydet: (sil?: boolean) => void; vySina: () => void; vyBulutSina: () => void; vyNoktaYukle: (dosya: File | null) => void;
  bk: BulutKimlikDurum | null; bkOnay: boolean; setBkOnay: (v: boolean) => void; bkDegistir: boolean; setBkDegistir: (v: boolean) => void;
  bkSantral: string; setBkSantral: (v: string) => void; bkSonuc: BulutKimlikSonuc | "bekliyor" | null; bkOAuth: string | null; bkKiyasMesaj: { sg: string; metin: string } | null;
  bulutKimlik: Record<string, string>; setBulutKimlik: (k: Record<string, string>) => void; bulutBolge: string; setBulutBolge: (b: string) => void;
  bkKaydet: () => void; bkOAuthBaslat: (sg: string) => void; bkAyarla: (sg: string, g: { cekis_acik?: boolean; birim_dogrulandi?: boolean }) => void;
  bkKiyas: (sg: string, dosya: File | null) => void; bkSil: (sg: string) => void; bkSantralSec: (sg: string, disKimlik: string) => void; bkDurumSatiri: ReactNode;
  // Kart 2 — kaynak kıyası
  golge: GolgeGorunum | null | undefined; adaylar: OlayAdaylari | null | undefined; golgeSinirEtkin: string; setGolgeSinir: (s: string) => void; beyanSiniri: string;
  // Kart 3 — santral künyesi
  pilotHaz: PilotHazirlik | null | undefined; pilotGirdi: Record<string, string>; setPilotGirdi: (g: Record<string, string>) => void; pilotOnayDurum: string | null;
  pilotOnayla: (alan: string, deger?: string) => void; tarihliBilgiyeGit: () => void;
  // Kart 4 — sensörler
  sens: Sensorler | null; sf: SensorForm; setSf: (f: SensorForm) => void; sensMesaj: string | null; sensKaydet: (liste: Sensor[]) => void; vadeGecti: boolean;
  // Kart 5 — saha ön şartları, referans kıyası, saha toplayıcısı
  pilot: PilotDurum | null; pilotHata: string | null; edge: { toplayicilar: EdgeToplayici[]; not: string } | null; edgeYeni: EdgeToplayiciYeni | null; edgeYeniKapat: () => void;
  refSinirEtkin: string; setRefSinir: (s: string) => void; refSaatSonu: boolean; setRefSaatSonu: (v: boolean) => void; refMesaj: string | null;
  pilotKapi: (kod: string, tamam: boolean, aciklama: string | null) => void; pilotRef: (dosya: File | null) => void; edgeOlustur: () => void; edgeIptal: (id: string) => void;
}

const SINIR_SECENEKLERI: AcilirSecenek[] = SINIR_SECENEK.map(([deger, etiket]) => ({ deger, etiket }));   // kaynak kıyası ve referans kıyası aynı liste
const KART = { kaynak: "vs-kart-kaynak", kiyas: "vs-kart-kiyas", kunye: "vs-kart-kunye", sensor: "vs-kart-sensor", saha: "vs-kart-saha" } as const;
const ton = (t: OzetTon) => (t === "notr" ? "" : ` ${t}`);
const utcKisa = (iso: string) => iso.slice(5, 16).replace("T", " ");

// ---------------------------------------------------------------- küçük parçalar
const OkSimgesi = () => <svg className="vs-ok" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5 10.5 8 6 12.5" /></svg>;

/** ⓘ düğmesi ve açıklama kutusu. Kutu gövdeye bağlanır; dışarı tıklama, Esc, kaydırma ve boyut değişimi kapatır. */
export function VsBilgi({ etiket, baslik, genis = false, children }: { etiket: string; baslik: string; genis?: boolean; children: ReactNode }) {
  const [acik, setAcik] = useState(false); const [konum, setKonum] = useState<{ left: number; top: number } | null>(null);
  const dugme = useRef<HTMLButtonElement>(null); const kutu = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!acik) { setKonum(null); return; }
    const b = dugme.current, k = kutu.current; if (!b || !k) return;
    const r = b.getBoundingClientRect(), g = k.offsetWidth, y = k.offsetHeight;
    const ust = r.bottom + 8 + y > window.innerHeight - 12 && r.top - 8 - y > 12 ? r.top - 8 - y : r.bottom + 8;
    setKonum({ left: Math.max(12, Math.min(r.left - 8, document.documentElement.clientWidth - g - 12)), top: Math.max(12, Math.min(ust, window.innerHeight - y - 12)) });
    const kapat = () => setAcik(false);
    const disari = (e: MouseEvent) => { const t = e.target as Node; if (!b.contains(t) && !k.contains(t)) kapat(); };
    const tus = (e: KeyboardEvent) => { if (e.key === "Escape") { kapat(); b.focus(); } };
    document.addEventListener("mousedown", disari); document.addEventListener("keydown", tus); window.addEventListener("scroll", kapat, { passive: true }); window.addEventListener("resize", kapat);
    return () => { document.removeEventListener("mousedown", disari); document.removeEventListener("keydown", tus); window.removeEventListener("scroll", kapat); window.removeEventListener("resize", kapat); };
  }, [acik]);
  return (
    <>
      <button ref={dugme} type="button" className="vs-bilgi" aria-label={etiket} aria-expanded={acik} onClick={(e) => { e.preventDefault(); setAcik(!acik); }}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.3" /><path d="M8 7.2v3.6" /><circle cx="8" cy="5" r=".5" className="nokta" /></svg>
      </button>
      {acik && createPortal(<div ref={kutu} className={`vs-kutu${genis ? " genis" : ""}`} role="dialog" aria-label={baslik} style={konum ?? { left: 0, top: 0, visibility: "hidden" }}><h3>{baslik}</h3>{children}</div>, document.body)}
    </>);
}

function VsKart({ id, no, baslik, bilgi, etiket, sag, vurgu, sinif, children }: { id: string; no: number; baslik: string; bilgi?: ReactNode; etiket?: ReactNode; sag?: ReactNode; vurgu: boolean; sinif?: string; children: ReactNode }) {
  return (
    <section className={`vs-kart${vurgu ? " vurgulu" : ""}${sinif ? ` ${sinif}` : ""}`} id={id} aria-labelledby={`${id}-baslik`}>
      <div className="vs-kart-bas"><h2 id={`${id}-baslik`}><span className="vs-no">{no}</span>{baslik}</h2>{etiket}{bilgi}{sag && <div className="vs-sag">{sag}</div>}</div>
      {children}
    </section>);
}

function TabloEtiketi({ no, ad, ek, children }: { no: string; ad: string; ek?: string; children?: ReactNode }) {
  return <div className="vs-tablo-etiket"><b>Tablo {no}</b><span>{ad}</span>{ek && <span className="ek">{ek}</span>}{children}</div>;
}

function OzetSeridiCiz({ hucreler, onGit }: { hucreler: OzetHucresi[]; onGit: (kod: OzetHucresi["kod"]) => void }) {
  return (
    <nav className="vs-ozet" aria-label="Bölümlere git">
      {hucreler.map((h) => (
        <button key={h.kod} type="button" className="vs-ozet-hucre" onClick={() => onGit(h.kod)}>
          <span className="vs-ozet-ad">{h.ad}</span>
          <span className="vs-ozet-deger">{h.deger}{h.rozet && <span className={`vs-rozet${ton(h.rozet.ton)}`}>{h.rozet.metin}</span>}</span>
          <span className="vs-ozet-alt">{h.alt}</span>
        </button>))}
    </nav>);
}

// ---------------------------------------------------------------- Kart 1: veri kaynakları ve bağlantı durumu
function KaynakKarti({ no, vurgu, p }: { no: number; vurgu: boolean; p: VeriSahaOzellik }) {
  const { plantId, yazabilir, vy, vyDurum, vyf, setVyf, vyb, setVyb, vyMesaj, sinama, noktaMesaj, vyKaydet, vySina, vyBulutSina, vyNoktaYukle, bk, bkOnay, setBkOnay, bkDegistir, setBkDegistir, bkSantral, setBkSantral,
    bkSonuc, bkOAuth, bkKiyasMesaj, bulutKimlik, setBulutKimlik, bulutBolge, setBulutBolge, bkKaydet, bkOAuthBaslat, bkAyarla, bkKiyas, bkSil, bkSantralSec, bkDurumSatiri } = p;
  const sg = vy?.bulut?.saglayicilar.find((x) => x.kod === vyf.saglayici);
  const h = vy ? (vy.yollar.find((y) => y.tur === vyf.tur) ?? vy.hedef) : null;
  const baglanti = !!vyf.tur && vy?.yollar.find((y) => y.tur === vyf.tur)?.yon !== "dosya";   // 08.11 inceleme (faz 4): dosya kaynağında sağlayıcı/aralık/onay alanları anlamsız — yalnız bağlantı kaynaklarında
  const kimlikKayitli = !!bk?.kayitlar.some((k) => k.saglayici === vyf.saglayici);
  return (
    <VsKart id={KART.kaynak} no={no} vurgu={vurgu} baslik="Veri kaynakları ve bağlantı durumu"
      bilgi={<VsBilgi etiket="Bu kart hakkında" baslik="Bu kart hakkında">
        <p>Santralınızın üretim verilerinin hangi kaynaklardan alındığını, ne zaman güncellendiğini ve yeni bağlantılar için gereken bilgileri buradan takip edersiniz.</p>
        <p>{vy?.bulut?.hesap_durumu ? `Bu santralın bulut hesabında çekiş başarılı; ${vy.bulut.hesap_durumu.birim_dogrulandi ? "birim doğrulandı" : "birim doğrulaması bekliyor"}. Diğer protokol ve bulut bağlantıları` : "Protokol ve bulut bağlantıları"} gerçek cihaz ya da hesapla henüz doğrulanmadı; sınanabilenler ve düzenli çekişi açılabilenler gereksinim panelinde işaretlidir.</p>
      </VsBilgi>}
      sag={vy?.baglanti_durumu ? <span className="vs-cip">hedef: {vy.hedef?.kisa ?? "seçilmedi"} · {vy.baglanti_durumu.etiket}</span> : null}>
      <div className="vs-govde vs-defter-bolum">
        <TabloEtiketi no={`${no}.1`} ad="Veri kaynakları defteri" ek="kaynak, son paket, gecikme ve sağlık">
          {vy && <VsBilgi etiket="«Bağlantı», «veri» ve «son ölçüm» ne demek" baslik="Bağlantı, veri ve son ölçüm">
            <dl>
              <div><dt>«Bağlantı»</dt><dd>Son sorgunun sonucudur.</dd></div>
              <div><dt>«Veri»</dt><dd>Son gelen verinin yaşıdır (bağlantı kaynaklarında güncel = {sayiTr(vy.taze_saat)} saat içinde). Dosya kaynakları yüklediğiniz güne kadar veri taşır, yükleme ritmi sizindir; {sayiTr(vy.dosya_eski_gun ?? 30)} günden eski yükleme uyarı alır.</dd></div>
              <div><dt>«Son ölçüm»</dt><dd>Verinin kendi zaman damgasıdır.</dd></div>
            </dl>
          </VsBilgi>}
          <span className="vs-araclar">
            <a className="vs-dugme kucuk" href={`#veri/${plantId}`}>Veri yükleme</a>
            <a className="vs-dugme kucuk" href={`#sayac/${plantId}`}>Sayaç</a>
            <a className="vs-dugme kucuk" href={`#mutabakat/${plantId}`}>Uzlaştırma</a>
          </span>
        </TabloEtiketi>
        {p.defterTablosu}   {/* etkin kaynakların tek gösterimi: dosya adı, santral kimliği, bağlantı ve son sorgu sonucu satırın alt satırlarında (08.11 inceleme II: bağlantı sağlığı ≠ veri tazeliği) */}
        {vy && vy.etkin.length === 0 && <p className="vs-ipucu">Henüz veri gelmedi: SCADA dosyası yükleyin ya da lisanslı tesiste EPİAŞ Şeffaflık santral kimliğini girin.</p>}
        <div className="vs-dipnot vs-satir">
          <span>Geçerli ölçüm {sayiTr(p.islenenSaat)} saat · şüpheli {sayiTr(p.anomaliSaat)} saat</span>
          <VsBilgi etiket="Geçerli ve şüpheli saat ne demek" baslik="Geçerli ve şüpheli saat"><p>Geçerli: kalite bayrağı geçerli olan saatler. Şüpheli: işaretlenen saatler geçerli sayıma girmez; hiçbir satır silinmez.</p></VsBilgi>
          {sinama && sinama !== "bekliyor" && <span className={`vs-rozet ${sinama.durum === "ok" ? "ok" : "uyari"}`} role="status">son sınama: {SINAMA_ETIKET[sinama.durum] ?? sinama.durum}</span>}
        </div>
      </div>
      {vy && (
        <>
          <div className="vs-govde vs-iki vs-ayrac">   {/* 09.11 inceleme III (faz 6): yeni bağlantı ve gereksinimleri yan yana; mevcut kaynaklar yukarıdaki defterde */}
            <fieldset className="rol-alan" disabled={!yazabilir}>
              <div className="vs-bolum-ad">Yeni veri bağlantısı</div>
              {!yazabilir && <p className="vs-ipucu">İzleyici rolü: bağlantı ayarları salt okunur.</p>}
              <div className="vs-form">
                <label className="vs-alan g6">Hedeflenen veri kaynağı
                  <Acilir value={vyf.tur} aria-label="Hedeflenen veri kaynağı"
                    secenekler={[{ deger: "", etiket: "Hedef bağlantı seçilmedi" }, ...[...vy.yollar.filter((y) => y.durum === "mevcut"), ...vy.yollar.filter((y) => y.durum !== "mevcut")].map((y) => ({ deger: y.tur, etiket: y.kisa, grup: y.durum === "mevcut" ? "Kullanıma hazır" : "Kurulum gerektiren protokoller" }))]}
                    onChange={(t) => { setVyf({ ...vyf, tur: t }); if (t === "iec104" && (!vyb.port || vyb.port === "502")) setVyb({ ...vyb, port: "2404" }); else if (t === "modbus_sunspec" && (!vyb.port || vyb.port === "2404")) setVyb({ ...vyb, port: "502" }); }} />   {/* v2.547: protokole göre varsayılan port */}
                </label>
                {baglanti && (vyf.tur !== "inverter_bulut_api" || !sg) && <label className="vs-alan g4">{vyf.tur === "inverter_bulut_api" ? "Sağlayıcı adı (yalnız santral ayarına ve denetim izine yazılır)" : vyf.tur === "iec104" ? "SCADA / kayıt cihazı (isteğe bağlı)" : "Cihaz / sistem (isteğe bağlı)"}
                  <input className="vs-girdi" maxLength={64} placeholder={vyf.tur === "inverter_bulut_api" ? "ör. Deye Cloud" : vyf.tur === "iec104" ? "ör. Inavitas, SmartLogger3000" : "ör. SMA, Huawei SUN2000"} value={vyf.saglayici} onChange={(e) => setVyf({ ...vyf, saglayici: e.target.value })} /></label>}
                {baglanti && vyf.tur !== "inverter_bulut_api" && <label className="vs-alan g2"><span>Veri aralığı <span className="vs-birim">[dakika]</span></span>
                  <input className="vs-girdi" inputMode="numeric" placeholder="15" value={vyf.periyot} onChange={(e) => setVyf({ ...vyf, periyot: e.target.value.replace(/[^0-9]/g, "") })} /></label>}
                {(vyf.tur === "modbus_sunspec" || vyf.tur === "iec104") && <>   {/* v2.545/v2.547: Modbus TCP / SunSpec ya da IEC 104 hedefi — yalnız okuma / ulaşılabilirlik sınaması için; parola yok */}
                  <label className="vs-alan g4">{vyf.tur === "iec104" ? "İstasyon adresi (IP ya da ad)" : "Cihaz adresi (IP ya da ad)"}
                    <input className="vs-girdi" maxLength={253} placeholder="ör. 10.8.0.12" value={vyb.host} onChange={(e) => setVyb({ ...vyb, host: e.target.value })} /></label>
                  <label className="vs-alan g2">Port
                    <input className="vs-girdi" inputMode="numeric" placeholder={vyf.tur === "iec104" ? "2404" : "502"} value={vyb.port} onChange={(e) => setVyb({ ...vyb, port: e.target.value.replace(/[^0-9]/g, "") })} /></label>
                  {vyf.tur === "iec104" && <label className="vs-alan g2" title="IEC 104 ortak adres (CA); istasyonun ASDU adresi. k/w/t ve adres boyları varsayılan (12/8/30/15/10/20; CA 2, IOA 3, COT 2)">Ortak adres (CA)
                    <input className="vs-girdi" inputMode="numeric" placeholder="1" value={vyb.ca} onChange={(e) => setVyb({ ...vyb, ca: e.target.value.replace(/[^0-9]/g, "") })} /></label>}   {/* v2.554 (S4) */}
                  {vyf.tur === "modbus_sunspec" && vy.profiller && <label className="vs-alan g4" title="Cihazın kayıt haritası: SunSpec modelleri otomatik keşfedilir; üretici haritaları herkese açık belgeden yazıldı, gerçek cihazla doğrulanmadı">Kayıt haritası
                    <Acilir value={vyb.profil} aria-label="Kayıt haritası" secenekler={vy.profiller.map((x) => ({ deger: x.kod, etiket: x.ad }))}
                      onChange={(kod) => { const pr = vy.profiller?.find((x) => x.kod === kod); setVyb({ ...vyb, profil: kod, birim: pr && vyb.birim === "1" && pr.birim_varsayilan !== 1 ? String(pr.birim_varsayilan) : vyb.birim }); }} /></label>}   {/* v2.552 (S2) */}
                  {vyf.tur === "modbus_sunspec" && <label className="vs-alan g2">Birim kimliği
                    <input className="vs-girdi" inputMode="numeric" value={vyb.birim} onChange={(e) => setVyb({ ...vyb, birim: e.target.value.replace(/[^0-9]/g, "") })} /></label>}
                  {vyf.tur === "modbus_sunspec" && <label className="vs-alan g4" title="Aynı kayıt cihazı (aynı adres ve port) arkasındaki diğer inverterlerin birim kimlikleri; virgülle, en çok 32. Her cihaz ayrı örneklenir; saatlik toplam cihazların toplamıdır.">Ek cihazlar (birim kimlikleri)
                    <input className="vs-girdi" placeholder="2, 3, 4" value={vyb.cihazlar} onChange={(e) => setVyb({ ...vyb, cihazlar: e.target.value.replace(/[^0-9,;\s]/g, "") })} /></label>}   {/* v2.558 (V3) */}
                  <label className="vs-alan g2" title="Cihazın yanıt süresi sınırı; varsayılan 5 sn. Bazı kayıt cihazları (ör. Fronius Datamanager) 10 sn ve üstünü önerir."><span>Zaman aşımı (isteğe bağlı) <span className="vs-birim">[sn]</span></span>
                    <input className="vs-girdi" inputMode="numeric" placeholder="5" value={vyb.zaman} onChange={(e) => setVyb({ ...vyb, zaman: e.target.value.replace(/[^0-9]/g, "") })} /></label>   {/* v2.549 (D3) */}
                </>}
                {vyf.tur === "inverter_bulut_api" && vy.bulut && <>   {/* v2.547: bulut sağlayıcısı + kimlik — kimlik yalnız sınama isteğinde gider, kaydedilmez */}
                  <label className="vs-alan g4">Bulut sağlayıcısı
                    <Acilir value={sg ? vyf.saglayici : "diger"} aria-label="Bulut sağlayıcısı"
                      secenekler={[...vy.bulut.saglayicilar.map((x) => ({ deger: x.kod, etiket: `${x.ad}${x.durum === "kapandi" ? " — devre dışı" : ""}`, pasif: x.durum === "kapandi" })), { deger: "diger", etiket: "Diğer (bağlantı yok)" }]}   // v2.548 H1: kapanan API seçilemez
                      onChange={(deger) => { const kod = deger === "diger" ? "" : deger; setVyf({ ...vyf, saglayici: kod }); setBulutKimlik({}); setBkDegistir(false); const yeni = vy.bulut?.saglayicilar.find((x) => x.kod === kod); setBulutBolge(yeni?.varsayilan_bolge ?? yeni?.bolgeler?.[0] ?? "intl"); }} /></label>
                  {sg && sg.durum !== "kapandi" && (() => {   // v2.562: kimlik alanları ve bölgeler sağlayıcı sicilinden
                    const bolgeler = sg.bolgeler && sg.bolgeler.length ? sg.bolgeler : (sg.kod === "fusionsolar" ? vy.bulut.bolgeler : []);
                    const gizli = !bkDegistir && kimlikKayitli;
                    const hd = vy.bulut.hesap_durumu && vy.bulut.hesap_durumu.saglayici === sg.kod ? vy.bulut.hesap_durumu : null;
                    return <>
                      {!gizli && bolgeler.length > 0 && <label className="vs-alan g2">Bölge sunucusu
                        <Acilir value={bolgeler.includes(bulutBolge) ? bulutBolge : (sg.varsayilan_bolge ?? bolgeler[0])} aria-label="Bulut bölgesi" secenekler={bolgeler.map((b) => ({ deger: b, etiket: b }))} onChange={setBulutBolge} /></label>}
                      {!gizli && sg.elle_giris !== false && !(sg.oauth && bk?.oauth?.uygulamalar?.[sg.kod]?.yapilandirildi) && sg.kimlik_alanlari.map((a) => <label key={a} className="vs-alan g3" title={`${sg.kimlik_etiketleri?.[a] ?? a}: sınamada gönderilir, yalnız aşağıdaki onayla şifreli saklanır`}>{sg.kimlik_etiketleri?.[a] ?? a}
                        <input className="vs-girdi" type={(sg.gizli_alanlar ?? []).includes(a) ? "password" : "text"} autoComplete={(sg.gizli_alanlar ?? []).includes(a) ? "new-password" : "off"} value={bulutKimlik[a] ?? ""} onChange={(e) => setBulutKimlik({ ...bulutKimlik, [a]: e.target.value })} /></label>)}
                      <p className="vs-ipucu g6">{buyukBas(hd?.etiket ?? sg.durum_etiketi ?? "")}.{gizli ? "" : ` ${sg.not}`}</p>   {/* 10.11 inceleme II: çekiş başarılıysa hesabın kendi durumu; kimlik kayıtlıyken «kimlik nasıl alınır» notu gizli */}
                    </>;
                  })()}
                  {sg && sg.durum === "kapandi" && <p className="vs-ipucu g6">{buyukBas(sg.durum_etiketi ?? "")}. {sg.not}</p>}   {/* v2.548 H1: kapanan sağlayıcı — kimlik alanı yok */}
                </>}
                {vyf.tur === "modbus_sunspec" && vyb.profil !== "sunspec" && (() => { const pr = vy.profiller?.find((x) => x.kod === vyb.profil); return pr ? <p className="vs-ipucu g6">{pr.aciklama} Belge: {pr.belge}. Ölçüm sınırı: {pr.sinir === "plant_gross_ac" ? "santral toplamı" : "inverter çıkışı"}. {pr.dogrulama}.</p> : null; })()}
                {baglanti && <label className="vs-onay g6" title="Tesis sahibi olarak PVQuant'ın bu kaynaktan yalnızca veri okumasını onaylıyorum; yazma ya da kumanda yok">
                  <input type="checkbox" checked={vyf.onay} onChange={(e) => setVyf({ ...vyf, onay: e.target.checked, cekis: e.target.checked ? vyf.cekis : false })} /> yalnızca veri okunmasını onaylıyorum</label>}
                {vyf.tur === "iec104" && vyf.onay && <label className="vs-onay g6" title="İkinci bir istemcinin STARTDT'si bazı istasyonlarda mevcut SCADA oturumunu düşürebilir. Bu kutu işaretli değilken sınama yalnız TCP bağlantısı açar; işaretliyse STARTDT gönderilir (komut ve veri okuma yine yok).">   {/* v2.548 H2 */}
                  <input type="checkbox" checked={vyf.startdt} onChange={(e) => setVyf({ ...vyf, startdt: e.target.checked })} /> istasyonda PVQuant için ayrı istemci yuvası tanımlandı; STARTDT gönderilmesini onaylıyorum</label>}
                {((vyf.tur === "modbus_sunspec" && vyf.onay) || (vyf.tur === "iec104" && vyf.onay && vyf.startdt)) && <label className="vs-onay g6" title={vyf.tur === "iec104" ? "İstasyona düzenli aralıkla genel sorgulama gönderilir (yalnız tip 100), nokta tablosuyla eşlenen alanlar örnek olarak saklanır; tam saatler üretim serisine yazılır. Nokta tablosu yüklü değilse çekiş açılmaz." : "Cihazdan düzenli aralıkla (veri aralığı, varsayılan 15 dk) yalnız okuma örnekleri alınır ve tamamlanan saatler üretim serisine yazılır; var olan dosya/EPİAŞ saatleri korunur. Bağlantı sınaması bunu başlatmaz."}>   {/* v2.546 (P4b-2), v2.554 (S4) */}
                  <input type="checkbox" checked={vyf.cekis} onChange={(e) => setVyf({ ...vyf, cekis: e.target.checked })} /> düzenli veri çekişini başlat{vyf.tur === "iec104" && !(vy.beyan?.nokta_tablosu?.length) ? <span className="vs-ipucu"> (önce nokta tablosu yükleyin)</span> : null}</label>}
                {vyf.tur === "iec104" && vy.beyan?.tur === "iec104" && <label className="vs-alan g6" title="CSV: ioa, alan, carpan[, ad][, tip]. Alanlar: guc_w, enerji_wh, dc_guc_w, durum_kodu, isinim_wm2, sicaklik_c, frekans_hz. Üretici dışa aktarımı önce bu kolonlara indirgenir.">Nokta tablosu (CSV)
                  <input className="vs-girdi dosya" type="file" accept=".csv,text/csv" onChange={(e) => vyNoktaYukle(e.target.files?.[0] ?? null)} />
                  <span className="vs-ipucu">{noktaMesaj ?? (vy.beyan?.nokta_tablosu?.length ? `${sayiTr(vy.beyan.nokta_tablosu.length)} IOA yüklü` : "yüklü değil")}</span></label>}   {/* v2.554 (S4) */}
                {vyf.tur === "inverter_bulut_api" && sg && sg.durum !== "kapandi" && vy.beyan?.tur === "inverter_bulut_api" && vy.beyan.salt_okuma_onayi && bk && !bkDegistir && kimlikKayitli && <div className="vs-satir g6">{bkDurumSatiri}</div>}   {/* 10.11 inceleme II: kimlik kayıtlı — alanlar kapalı; son işlem mesajı görünür kalır */}
                {vyf.tur === "inverter_bulut_api" && sg && sg.durum !== "kapandi" && vy.beyan?.tur === "inverter_bulut_api" && vy.beyan.salt_okuma_onayi && bk && (bkDegistir || !kimlikKayitli) && <>   {/* v2.556 (K1): şifreli saklama onayı + sına ve kaydet */}
                  <label className="vs-onay g6" title={!bk.kasa.var ? "Bu kurulumda şifreli saklama anahtarı tanımlı değil; yalnız sınama yapılabilir" : "Kimlik bilgisi sunucuda şifreli saklanır (kayıt başına veri anahtarı; ana anahtar veritabanının dışında), yalnız düzenli çekişte çözülür, bu ekranda ve denetim izinde görünmez; dilediğiniz an silebilirsiniz"}>
                    <input type="checkbox" checked={bkOnay} disabled={!bk.kasa.var} onChange={(e) => setBkOnay(e.target.checked)} /> {bk.onay_metinleri.sifreli_saklama}</label>
                  {!bk.kasa.var && <p className="vs-ipucu g6">Şifreli saklama bu kurulumda kapalı (ana anahtar tanımlı değil); kimlik kaydedilemez, yalnız sınanabilir.</p>}
                  {bkSonuc && bkSonuc !== "bekliyor" && bkSonuc.santraller && bkSonuc.santraller.length > 1 && <label className="vs-alan g4" title="Hesapta birden çok santral var; bu PVQuant santralına karşılık geleni seçin">Sağlayıcıdaki santral
                    <Acilir value={bkSantral} aria-label="Sağlayıcıdaki santral" onChange={setBkSantral}
                      secenekler={[{ deger: "", etiket: "seçin" }, ...bkSonuc.santraller.map((x) => ({ deger: x.kimlik, etiket: `${x.ad ?? x.kimlik}${x.kapasite_kwp ? ` · ${sayiTr(x.kapasite_kwp)} kWp` : ""}` }))]} /></label>}
                  {(() => { const uyg = sg.oauth ? bk.oauth?.uygulamalar?.[sg.kod] : undefined; const oauthAcik = !!(sg.oauth && uyg?.yapilandirildi); return <>   {/* v2.564: sahip onayı yolu — platform uygulaması yapılandırılmışsa elle kimlik yerine sağlayıcı sayfasında onay */}
                    {sg.oauth && !oauthAcik && <p className="vs-ipucu g6">Sahip onayı yolu bu kurulumda kapalı: platform uygulaması tanımlı değil.{sg.elle_giris !== false ? " Kimlik bilgisi elle girilebilir." : " Bu bağlantı yalnız sahip onayıyla kurulur."}</p>}
                    <div className="vs-satir g6">
                      {oauthAcik ? <button type="button" className="vs-dugme" disabled={bkOAuth === "yönlendiriliyor…" || !bkOnay || !bk.kasa.var} title="Sağlayıcının kendi sayfasına gidersiniz ve PVQuant'a yalnızca okuma yetkisi verirsiniz; dönen belirteçler sunucuda şifreli saklanır. Bağlantı 15 dakika geçerlidir ve bir kez kullanılır." onClick={() => bkOAuthBaslat(sg.kod)}>{bkOAuth === "yönlendiriliyor…" ? "Yönlendiriliyor…" : "Sahip onayına git (sağlayıcı sayfası)"}</button>
                      : sg.elle_giris === false ? null : <button type="button" className="vs-dugme" disabled={bkSonuc === "bekliyor" || !bkOnay || !bk.kasa.var || !sg.kimlik_alanlari.every((a) => bulutKimlik[a])} title="Girilen kimlikle giriş yapılır ve santral listesi okunur; sınama geçerse kimlik şifreli kaydedilir. Düzenli çekiş ayrı adımla açılır." onClick={bkKaydet}>{bkSonuc === "bekliyor" ? "Sınanıyor…" : "Sına ve şifreli kaydet"}</button>}
                      {bkDurumSatiri}
                    </div>
                  </>; })()}
                </>}
              </div>
              {(() => {
                const dg = hedefDugmeleri({ vy, vyf, vyb, sinaniyor: sinama === "bekliyor", kimlikDolu: (sg?.kimlik_alanlari ?? []).every((a) => bulutKimlik[a]), kimlikKayitli, kimlikDegistir: bkDegistir });
                return (
                  <div className="vs-dugme-sira vs-eylem">
                    <button type="button" className="vs-dugme ana" disabled={dg.kaydet.pasif} title={dg.kaydet.ipucu || undefined} onClick={() => vyKaydet(false)}>Ayarları kaydet</button>
                    <button type="button" className="vs-dugme" disabled={dg.sina.pasif} title={dg.sina.ipucu} onClick={dg.sina.eylem === "bulut" ? vyBulutSina : vySina}>{dg.sina.etiket}</button>
                    {dg.kaldir.gorunur && <button type="button" className="vs-dugme" onClick={() => (vy.beyan ? vyKaydet(true) : setVyf({ ...HEDEF_FORMU_BOS }))}>Seçimi kaldır</button>}
                    {vyMesaj && <span className={`vs-durum${vyMesaj.startsWith("Kaydedildi") ? "" : " hata"}`} role="status">{vyMesaj}</span>}
                  </div>);
              })()}
              {vy.beyan?.tur === "inverter_bulut_api" && bk && bk.kayitlar.length > 0 && (   /* v2.556/v2.557 (K1/K2): kayıtlı kimlik, çekiş, birim doğrulama, ham saatler */
                <div className="vs-kimlikler">
                  {bk.kayitlar.map((k) => (
                    <div key={k.saglayici} className="vs-satir">
                      <span className="vs-rozet ok">kimlik şifreli kayıtlı</span>
                      <span>{k.saglayici_adi} · hesap {k.etiket}{k.bolge ? ` · ${k.bolge}` : ""}{k.dis_kimlik ? ` · sağlayıcı santralı ${k.dis_kimlik}` : ""}</span>
                      {!k.dis_kimlik && <label className="vs-alan" title="Sahip onayı birden çok santral kapsıyor; bu PVQuant santralına karşılık geleni seçin. Seçilmeden çekiş yapılmaz.">Sağlayıcıdaki santral   {/* v2.564: ertelenmiş seçim */}
                        <Acilir value="" aria-label="Sağlayıcıdaki santral (seçim bekliyor)" onChange={(deger) => { if (deger) bkSantralSec(k.saglayici, deger); }}
                          secenekler={[{ deger: "", etiket: "seçin" }, ...(bk.oauth?.son?.saglayici === k.saglayici ? bk.oauth.son.santraller : []).map((x) => ({ deger: x.kimlik, etiket: `${x.ad ?? x.kimlik}${x.kapasite_kwp ? ` · ${sayiTr(x.kapasite_kwp)} kWp` : ""}` }))]} /></label>}
                      <span className={`vs-rozet${k.son_durum === "ok" ? " ok" : k.son_durum ? " uyari" : ""}`} title={k.son_hata ?? undefined}>{k.son_durum ? `${k.son_durum_etiketi}${k.son_cekis ? ` · ${anKisa(k.son_cekis)}` : ""}` : k.cekis_acik ? "çekiş açık, ilk tur bekleniyor" : "düzenli çekiş kapalı"}</span>
                      <span className="vs-ipucu">bugün {sayiTr(k.kota_sayac)}/{sayiTr(bk.saglayici_alanlari?.[k.saglayici]?.gunluk_tavan ?? bk.gunluk_tavan)} çağrı</span>
                      <button type="button" className="vs-dugme kucuk" title="Saatte bir çağrı; aynı hesaptaki santrallar tek çağrıda; yerel 01:00'de dünkü saatler tamamlanır" onClick={() => bkAyarla(k.saglayici, { cekis_acik: !k.cekis_acik })}>{k.cekis_acik ? "Düzenli çekişi durdur" : "Düzenli çekişi başlat"}</button>
                      <label className="vs-onay" title={k.birim_kanit?.belge_uyumlu ? `${k.birim_kanit.metin} ${bk.saglayici_alanlari?.[k.saglayici]?.birim_notu ?? bk.birim_notu}` : (k.birim_kanit?.metin ?? "Önce portalın saatlik dışa aktarımını yükleyip birim kıyası yapın; kanıt olmadan işaretlenemez")}>
                        <input type="checkbox" checked={k.birim_dogrulandi} disabled={!k.birim_dogrulandi && !k.birim_kanit?.belge_uyumlu} onChange={(e) => bkAyarla(k.saglayici, { birim_dogrulandi: e.target.checked })} /> birim doğrulandı (saatler kaynak kıyasına yazılsın)</label>   {/* v2.565: yalnız kanıtla */}
                      {k.saglayici === vyf.saglayici && <button type="button" className="vs-dugme kucuk" aria-expanded={bkDegistir} title="Yeni kimlik bilgisini girip sınar ve kaydedersiniz. Kayıtlı kimlik, yenisi kaydedilene kadar kullanılmaya devam eder." onClick={() => { setBkDegistir(!bkDegistir); setBulutKimlik({}); setBkOnay(false); }}>{bkDegistir ? "Değiştirmekten vazgeç" : "Kimliği değiştir"}</button>}   {/* 10.11 inceleme II */}
                      <button type="button" className="vs-dugme kucuk" onClick={() => bkSil(k.saglayici)}>Kimliği sil</button>
                      <label className="vs-alan" title="Sağlayıcı portalının kendi saatlik üretim dışa aktarımı (CSV: zaman, kwh; yalnız tam saatler). Çekilen ham saatlerle aynı saatlerde birim/anlam kıyası yapılır; dosya saklanmaz, yalnız özet kalır.">Portal dışa aktarımıyla birim kıyası (CSV)
                        <input className="vs-girdi dosya" type="file" accept=".csv,text/csv" disabled={!k.son_cekis && !bk.ham_son.some((x) => x.saglayici === k.saglayici)} onChange={(e) => { bkKiyas(k.saglayici, e.target.files?.[0] ?? null); e.target.value = ""; }} /></label>
                      {!k.son_cekis && !bk.ham_son.some((x) => x.saglayici === k.saglayici) && <span className="vs-ipucu">Kıyas için önce düzenli çekişi başlatın; ham saat çekilmeden kıyas yapılamaz.</span>}
                      {bkKiyasMesaj && bkKiyasMesaj.sg === k.saglayici && <span className={`vs-durum${bkKiyasMesaj.metin.startsWith("kıyas") ? " notr" : " hata"}`}>{bkKiyasMesaj.metin}</span>}
                      {k.birim_kanit && <div className="vs-tam">
                        <p className="vs-ipucu"><span className={`vs-rozet${k.birim_kanit.belge_uyumlu ? " ok" : k.birim_kanit.sonuc === "yetersiz" ? "" : " uyari"}`}>{k.birim_kanit.belge_uyumlu ? "belge yorumu uyumlu" : k.birim_kanit.sonuc === "yetersiz" ? "kıyas için yetersiz saat" : k.birim_kanit.sonuc === "belgeyle_celisiyor" ? "belge yorumuyla çelişiyor" : "uyumsuz"}</span>
                          {" "}{k.birim_kanit.metin}{k.birim_kanit.zaman ? ` (${anKisa(k.birim_kanit.zaman)}${k.birim_kanit.dosya ? `, ${k.birim_kanit.dosya}` : ""})` : ""}</p>
                        {k.birim_kanit.alanlar.length > 0 && <div className="vs-kaydir"><table className="vs-tablo">
                          <thead><tr><th>Alan</th><th>En iyi yorum</th><th className="sayi">Ortak saat</th><th className="sayi">Üretimli saat</th><th className="sayi">Toleransta</th><th>Sonuç</th></tr></thead>
                          <tbody>{k.birim_kanit.alanlar.map((a) => <tr key={a.alan}><td>{a.etiket ?? a.alan}</td><td>{a.hipotez_etiketi}</td><td className="sayi">{sayiTr(a.n_ortak)}</td><td className="sayi">{a.n_uretimli == null ? "—" : sayiTr(a.n_uretimli)}</td><td className="sayi" title={a.sonuc === "yetersiz" ? "Üretimli saat sayısı karar için yetersiz; oran gösterilmez" : undefined}>{a.oran == null || a.sonuc === "yetersiz" ? "—" : yuzdeTr(a.oran * 100, 1)}</td><td>{a.sonuc === "uyumlu" ? "uyumlu" : a.sonuc === "yetersiz" ? "yetersiz" : "uyumsuz"}</td></tr>)}</tbody>
                        </table></div>}
                      </div>}
                    </div>))}
                  {bk.ham_son.length > 0 ? (() => {
                    const sgk = bk.ham_son[0].saglayici; const al = bk.saglayici_alanlari?.[sgk]?.alanlar ?? bk.alanlar; const sut = Object.keys(al).filter((a) => a !== "enerji_kwh_belge").slice(0, 3);
                    return (
                      <div>
                        <TabloEtiketi no={`${no}.2`} ad="Son çekilen ham saatler" />
                        <div className="vs-kaydir"><table className="vs-tablo">
                          <thead><tr><th>Saat <span className="vs-birim">[UTC]</span></th>{sut.map((a) => <th key={a} className="sayi">{al[a]?.etiket ?? a}{al[a] ? <span className="vs-birim"> [{al[a].birim}]</span> : null}</th>)}<th className="sayi">Belgeye göre <span className="vs-birim">[kWh]</span></th><th>Alındı</th></tr></thead>
                          <tbody>{bk.ham_son.slice(0, 8).map((x) => <tr key={x.ts_utc}><td>{utcKisa(x.ts_utc)}</td>{sut.map((a) => <td key={a} className="sayi">{x.alanlar[a] == null ? "—" : typeof x.alanlar[a] === "number" ? sayiTr(x.alanlar[a] as number, a === "radiation_intensity" ? 2 : 1) : String(x.alanlar[a])}</td>)}<td className="sayi">{typeof x.alanlar.enerji_kwh_belge === "number" ? sayiTr(x.alanlar.enerji_kwh_belge, 1) : "—"}</td><td>{anKisa(x.alinma)}</td></tr>)}</tbody>
                        </table></div>
                        <p className="vs-dipnot">{bk.saglayici_alanlari?.[sgk]?.birim_notu ?? bk.birim_notu}</p>
                      </div>);
                  })() : <p className="vs-ipucu">Henüz saatlik veri çekilmedi. {bk.not}</p>}
                </div>)}
              {vy.asamalar && vy.asamalar.length > 0 && (   /* 08.11 inceleme (faz 3): aşamalar ayrı — seçildi ≠ ayar ≠ sınama ≠ veri akışı */
                <div className="vs-rozetler vs-asamalar">
                  {vy.asamalar.map((a) => <span key={a.kod} className={`vs-rozet${a.tamam ? " ok" : ""}`} title={a.zaman ? `${a.etiket} · ${gunKisa(a.zaman)}` : a.etiket}>{a.tamam ? "✓ " : "○ "}{a.etiket}</span>)}
                </div>)}
              {!sinama && vy.beyan?.son_sinama && (
                <p className="vs-ipucu vs-sinama">Son bağlantı sınaması {gunKisa(vy.beyan.son_sinama.zaman)}: {vy.beyan.son_sinama.durum === "ok" ? `${(vy.beyan.son_sinama.ozet as { yontem?: string } | null | undefined)?.yontem === "tcp" ? "TCP bağlantısı açıldı" : "başarılı"} — ${(vy.beyan.son_sinama.ozet as { uretici?: string | null; model?: string | null; santral_sayisi?: number; startdt_con?: boolean } | null | undefined)?.santral_sayisi != null ? `${sayiTr((vy.beyan.son_sinama.ozet as { santral_sayisi: number }).santral_sayisi)} santral okundu` : (vy.beyan.son_sinama.ozet as { yontem?: string } | null | undefined)?.yontem === "tcp" ? "TCP bağlantısı kuruldu (STARTDT gönderilmedi)" : (vy.beyan.son_sinama.ozet as { startdt_con?: boolean | null } | null | undefined)?.startdt_con ? "IEC 104 STARTDT onayı" : `${(vy.beyan.son_sinama.ozet as { uretici?: string | null } | null | undefined)?.uretici ?? ""} ${(vy.beyan.son_sinama.ozet as { model?: string | null } | null | undefined)?.model ?? ""}`}`.trim() : `${SINAMA_ETIKET[vy.beyan.son_sinama.durum] ?? vy.beyan.son_sinama.durum}${vy.beyan.son_sinama.aciklama ? ` — ${vy.beyan.son_sinama.aciklama}` : ""}`}. Sınama {vy.beyan.tur === "inverter_bulut_api" ? "hesaba" : "cihaza"} erişildiğini gösterir; düzenli veri çekişini kendiliğinden başlatmaz.</p>)}
              {sinama && sinama !== "bekliyor" && (
                <p className="vs-sinama">
                  <span className={`vs-rozet${sinama.durum === "ok" && sinama.ozet?.yontem === "tcp" ? "" : sinama.durum === "ok" ? " ok" : sinama.durum === "kismi" ? "" : " uyari"}`}>{sinama.durum === "ok" && sinama.ozet?.yontem === "tcp" ? "TCP bağlantısı açıldı" : SINAMA_ETIKET[sinama.durum] ?? sinama.durum}</span>{" "}
                  {sinama.durum === "ok" && sinama.ozet && sinama.ozet.santral_sayisi != null ? <>{sayiTr(sinama.ozet.santral_sayisi)} santral okundu{sinama.ozet.ilk_santral ? ` · ilk: ${sinama.ozet.ilk_santral}` : ""}{sinama.ozet.ilk_kapasite_kwp != null ? ` (${sayiTr(sinama.ozet.ilk_kapasite_kwp, 0)} kWp)` : ""}{sinama.ozet.saat_dilimi ? ` · saat dilimi ${sinama.ozet.saat_dilimi}` : ""}</>
                    : sinama.durum === "ok" && sinama.ozet && sinama.ozet.yontem === "tcp" ? <>TCP bağlantısı kuruldu; STARTDT gönderilmedi, istasyonun 104 konuştuğu kanıtlanmadı{sinama.hedef?.ag ? <span className="vs-ipucu"> · {sinama.hedef.ag}</span> : null}</>   /* v2.548 H2 */
                    : sinama.ozet && sinama.ozet.yontem === "gi" ? <>genel sorgulama: {sayiTr(sinama.ozet.nokta_sayisi ?? 0)} nokta, {sayiTr(sinama.ozet.eslesen ?? 0)} alan eşlendi{sinama.ozet.guc_kw != null ? ` · güç ${sayiTr(sinama.ozet.guc_kw, 1)} kW` : ""}{sinama.ozet.enerji_mwh != null ? ` · sayaç ${sayiTr(sinama.ozet.enerji_mwh, 1)} MWh` : ""}{sinama.ozet.gelmeyen_ioa?.length ? ` · gelmeyen IOA: ${sinama.ozet.gelmeyen_ioa.slice(0, 5).join(", ")}` : ""}{sinama.hedef?.ag ? <span className="vs-ipucu"> · {sinama.hedef.ag}</span> : null}</>   /* v2.554 (S4) */
                    : sinama.durum === "ok" && sinama.ozet && sinama.ozet.startdt_con ? <>istasyon IEC 104 konuşuyor (STARTDT onayı alındı){sinama.hedef?.ag ? <span className="vs-ipucu"> · {sinama.hedef.ag}</span> : null}</>
                    : sinama.durum === "ok" && sinama.ozet ? <>{sinama.ozet.uretici ?? "—"} {sinama.ozet.model ?? ""}{sinama.ozet.seri_no ? ` · seri ${sinama.ozet.seri_no}` : ""} · {sinama.ozet.guc_kw != null ? `anlık ${sayiTr(sinama.ozet.guc_kw, 1)} kW` : "güç okunamadı"}{sinama.ozet.enerji_mwh != null ? ` · sayaç ${sayiTr(sinama.ozet.enerji_mwh, 1)} MWh` : ""} · durum {sinama.ozet.durum ?? "—"}{sinama.ozet.olaylar?.length ? ` · olay: ${sinama.ozet.olaylar.join(", ")}` : ""}{sinama.ozet.profil ? ` · harita ${sinama.ozet.profil}` : ""}{sinama.ozet.enerji_yolu === "yok" ? " · kümülatif enerji yok (entegrasyon)" : ""}{sinama.hedef?.ag ? <span className="vs-ipucu"> · {sinama.hedef.ag}</span> : null}</> : <span className="vs-ipucu">{sinama.aciklama}</span>}
                  {sinama.not && <span className="vs-ipucu"> · {sinama.not}</span>}
                </p>)}
              {vyf.tur === "inverter_bulut_api" && vy.bulut && !sg && (
                <p className="vs-ipucu vs-sinama">Bu sağlayıcı için bağlantı yok: {vy.bulut.diger_etiketi ?? "kaydederseniz yalnız santral ayarına ve denetim izine yazılır; talep listesi ya da bildirim yoktur"}. Desteklenen sağlayıcılar (hiçbiri gerçek hesapla henüz doğrulanmadı): {vy.bulut.saglayicilar.filter((x) => x.durum !== "kapandi").map((x) => x.ad).join(", ")}. Devre dışı: {vy.bulut.saglayicilar.filter((x) => x.durum === "kapandi").map((x) => x.ad).join(", ") || "—"}. {vy.bulut.henuz_yok_etiketi ?? "Planlanan"}: {vy.bulut.henuz_yok.join(", ")}.</p>)}
            </fieldset>
            <div className="vs-yigin">
              <div>
                <div className="vs-bolum-ad">Bağlantı gereksinimleri</div>
                <div className="vs-rehber" aria-live="polite">
                  {h ? (() => { const y = h.yetenekler; const durum = yolDurumu(vy, h); return <>
                    <h4>{h.etiket}</h4>
                    <div className="vs-rozetler">
                      <span className={`vs-rozet sar${durum.ok ? " ok" : ""}`}>{durum.etiket}</span><span className="vs-rozet">{h.tur_etiketi}</span>
                      {y && <>   {/* yetenek matrisi: sınama türü, veri okuma, düzenli çekiş, doğrulama — kod ne yapıyorsa o */}
                        <span className="vs-rozet sar">{y.sinama_etiketi}</span>
                        <span className={`vs-rozet${y.veri_okuma ? " ok" : ""}`}>{y.veri_okuma ? "veri okuma var" : "veri okuma yok"}</span>
                        <span className={`vs-rozet${y.duzenli_cekis ? " ok" : ""}`}>{y.duzenli_cekis ? "düzenli çekiş var" : "düzenli çekiş yok"}</span>
                        {h.tur === "inverter_bulut_api" && vy.bulut?.hesap_durumu ? <span className={`vs-rozet sar${vy.bulut.hesap_durumu.birim_dogrulandi ? " ok" : ""}`}>{vy.bulut.hesap_durumu.etiket}</span>   /* 10.11 inceleme II: bu hesabın durumu, tür etiketinin yerine */
                        : <span className={`vs-rozet sar${y.dogrulama === "canli" ? " ok" : y.dogrulama === "sahte" ? " uyari" : ""}`}>{y.dogrulama_etiketi}</span>}
                      </>}
                    </div>
                    <div className="vs-ipucu">{h.durum === "mevcut" ? "Bu kaynak uygulamada çalışır; gerekenler:" : "Bağlantı için sizden istenecekler:"}</div>
                    <ul>{h.gerekenler.map((g, i) => <li key={i}>{g}</li>)}</ul>
                    {y?.yapilandirma && <p className="vs-yap">Yapılandırma: {y.yapilandirma}. {tekilNot(vy.not, y.ozet)}</p>}
                  </>; })() : <p className="vs-ipucu">Bir hedef seçin: yalnız o kaynağın gereksinimleri burada görünür.</p>}
                </div>
              </div>
            </div>
          </div>
          <div className="vs-govde vs-alt">
            <details className="vs-cekmece">
              <summary><OkSimgesi />Tüm protokol kuralları</summary>
              {(() => { const kural = protokolKurallari(vy.not, vy.bulut?.saglayicilar.find((x) => x.durum === "kapandi" && x.kod.startsWith("solaredge"))?.not); return (
              <div className="vs-cekmece-ic vs-kurallar">
                <div><h5>Genel kurallar</h5><ul>{kural.maddeler.map((c, i) => <li key={i}>{c}</li>)}</ul></div>
                <div className="vs-yigin">
                  <div><h5>Yalnızca okuma onayı</h5><p>Bağlantı kaynaklarında tesis sahibi şunu onaylar: «PVQuant'ın bu kaynaktan yalnızca veri okumasını onaylıyorum; yazma ya da kumanda yok.» Onay verilmeden sınama ve veri çekişi açılmaz.</p></div>
                  {kural.kapanan && <div><h5>{kural.kapanan.baslik}</h5><p>{kural.kapanan.metin}</p></div>}   {/* kapanan bağlantının uyarısı yalnız burada: genel maddelerde ve seçili kaynağın notunda yinelenmez */}
                  {h && <div><h5>Seçili kaynak: {h.kisa}</h5><p>{tekilNot(vy.not, h.not)}</p></div>}
                </div>
              </div>); })()}
            </details>
          </div>
        </>)}
      {!vy && <div className="vs-govde">{!vy && (vyDurum === "bekliyor" ? <YerTutucu yukseklik={120} /> : <p className="soluk" style={{ margin: 0 }} role="status">Veri kaynağı bilgisi şu anda alınamadı.</p>)}</div>}   {/* G1-C (B5-2): yükleniyor ≠ hata */}
    </VsKart>);
}

// ---------------------------------------------------------------- Kart 2: kaynak kıyası ve cihaz durumu
function KiyasKarti({ no, vurgu, p }: { no: number; vurgu: boolean; p: VeriSahaOzellik }) {
  const { golge, adaylar, golgeSinirEtkin, setGolgeSinir, beyanSiniri } = p;
  return (
    <VsKart id={KART.kiyas} no={no} vurgu={vurgu} baslik="Kaynak kıyası ve cihaz durumu"
      bilgi={<VsBilgi etiket="Kıyasın kapsamı" baslik="Kıyasın kapsamı"><p>Canlı okumalardan türetilen saatlerin üretim serisiyle yan yana görünümü; cihaz durumundan olay adayları. Tahmin ve doğruluk bu görünümü kullanmaz.</p>{golge && <p>{golge.not}</p>}</VsBilgi>}
      sag={<label className="vs-alan yatay">Ölçüm sınırı
        <Acilir value={golgeSinirEtkin} aria-label="Kaynak kıyası ölçüm sınırı" onChange={setGolgeSinir} secenekler={SINIR_SECENEKLERI} style={{ width: 190 }} className="kisa" /></label>}>   {/* v2.641 (02A-B10): eskiden hep inverter_ac; IEC 104 kullanıcısı boş tablo görüyordu */}
      <div className="vs-govde">
        {!golge ? <YerTutucu yukseklik={64} />
        : golge.saatler.length === 0 && !(adaylar && adaylar.adaylar.length > 0) ? <>
          <p className="vs-bos-satir">Son 7 günde «{golge.sinir_etiketi}» sınırında canlı okumadan türetilmiş saat yok{golge.sinir !== beyanSiniri ? "; beyan edilen sınır farklı, seçimi kontrol edin" : ""}. Modbus / SunSpec ya da IEC 104 çekişi açıldığında saatler burada üretim serisiyle karşılaştırılır.</p>
          {golge.uyari ? <p className="vs-dipnot"><span className="vs-rozet uyari sar">{golge.uyari}</span></p> : null}
        </> : (
          <div className="vs-yigin">
            <div className="vs-olcutler">
              <div className="vs-olcut"><b>{sayiTr(golge.ozet.n_saat)}</b><span>saat</span></div>
              <div className="vs-olcut"><b>{sayiTr(golge.ozet.n_tam)}</b><span>tam saat ölçümü</span></div>
              <div className={`vs-olcut${golge.ozet.n_kismi ? " dikkat" : ""}`}><b>{sayiTr(golge.ozet.n_kismi)}</b><span>kısmi saat (üretim serisine yazılmadı)</span></div>
              <div className={`vs-olcut${golge.ozet.n_fark_05kwh ? " dikkat" : ""}`}><b>{sayiTr(golge.ozet.n_fark_05kwh)}</b><span>saatte fark &gt; 0,5 kWh</span></div>
            </div>
            {golge.uyari ? <p className="vs-dipnot"><span className="vs-rozet uyari sar">{golge.uyari}</span></p> : null}
            {golge.saatler.length === 0 && <p className="vs-ipucu">Son 7 günde «{golge.sinir_etiketi}» sınırında canlı okumadan türetilmiş saat yok{golge.sinir !== beyanSiniri ? "; beyan edilen sınır farklı, seçimi kontrol edin" : ""}.</p>}
            {adaylar ? (
              <div>
                <TabloEtiketi no={`${no}.1`} ad="Cihaz durumundan olay adayları" ek={`son ${sayiTr(adaylar.pencere_saat)} saat · ${sayiTr(adaylar.n_ornek)} örnek`} />
                {adaylar.adaylar.length === 0 ? <p className="vs-ipucu">Aday yok: cihaz durumu arıza ya da alarm biti taşımıyor, örnekleme boşluğu yok.</p> : (
                  <div className="vs-kaydir"><table className="vs-tablo">
                    <thead><tr><th>Tür</th><th>Cihaz</th><th>Başlangıç → bitiş <span className="vs-birim">[UTC]</span></th><th className="sayi">Süre <span className="vs-birim">[dk]</span></th><th>Ayrıntı</th><th>Olay kaydı</th></tr></thead>
                    <tbody>{adaylar.adaylar.slice(0, 10).map((a, i) => (
                      <tr key={i}><td><span className={`vs-rozet${a.tur === "ariza" ? " uyari" : ""}`}>{a.tur_etiketi}</span></td><td>{a.cihaz_id}</td><td>{utcKisa(a.bas)}{a.bit ? ` → ${a.bit.slice(11, 16)}` : " → sürüyor"}</td><td className="sayi">{sayiTr(a.sure_dk, 0)}</td>
                        <td>{[a.tur === "kisit" && a.kisma_yuzde_ort != null ? `kısma ort. ${yuzdeTr(a.kisma_yuzde_ort, 0)} (en çok ${yuzdeTr(a.kisma_yuzde_maks ?? a.kisma_yuzde_ort, 0)})` : "", a.kodlar.join(", ")].filter(Boolean).join(" · ") || "—"}</td>
                        <td>{a.kayitli ? "olay kaydıyla çakışıyor" : "kayıt yok (Olay kaydı sayfasından ekleyebilirsiniz)"}</td></tr>))}</tbody>
                  </table></div>)}
                <p className="vs-dipnot">{adaylar.not}</p>
              </div>) : null}
            {golge.saatler.length > 0 && (
              <details className="vs-cekmece">   {/* G3-C (O-11/U-10): 24 satırlık tablo varsayılan kapalı */}
                <summary><OkSimgesi />Saatlik kıyas tablosu <span className="vs-say">{`son ${sayiTr(Math.min(24, golge.saatler.length))} saat; özet yukarıda`}</span></summary>
                <div className="vs-cekmece-ic">
                  <TabloEtiketi no={`${no}.2`} ad="Saatlik kıyas: seçilen kaynak ve üretim serisi" />
                  <div className="vs-kaydir"><table className="vs-tablo vs-taban-hiza">
                    <thead><tr><th>Saat <span className="vs-birim">[UTC]</span></th><th>Seçilen kaynak</th><th>Nitelik</th><th className="sayi">Enerji <span className="vs-birim">[kWh]</span></th><th className="sayi">Üretim serisi <span className="vs-birim">[kWh]</span></th><th className="sayi">Fark <span className="vs-birim">[kWh]</span></th><th>Neden</th></tr></thead>
                    <tbody>{golge.saatler.slice(-24).reverse().map((x) => (
                      <tr key={x.ts_utc}>
                        <td>{utcKisa(x.ts_utc)}</td>
                        <td>{x.secilen ? `${KAYNAK_ETIKET[x.secilen.kaynak] ?? x.secilen.kaynak}${x.secilen.cihaz_id && x.secilen.cihaz_id !== "santral" ? ` · ${x.secilen.cihaz_id}` : ""}${x.alternatif_sayisi ? ` (+${x.alternatif_sayisi})` : ""}` : "—"}</td>
                        <td>{x.secilen ? <span className={`vs-rozet ${x.secilen.tamlik === "measured_complete" ? "ok" : "uyari"}`}>{x.secilen.tamlik_etiketi ?? x.secilen.tamlik}{x.secilen.yontem ? ` · ${x.secilen.yontem}` : ""}{x.secilen.revizyon && x.secilen.revizyon > 1 ? ` · r${x.secilen.revizyon}` : ""}</span> : "—"}</td>
                        <td className="sayi">{x.secilen?.energy_kwh != null ? sayiTr(x.secilen.energy_kwh, 1) : "—"}</td>
                        {/* satırın kendi kaynağı korunur: sayı üst satırda sağa hizalı (ondalıklar alt alta), kaynağı altında küçük ve soluk */}
                        <td className="sayi">{x.mevcut?.energy_kwh != null ? <>{sayiTr(x.mevcut.energy_kwh, 1)}{x.mevcut.kaynak && <span className="vs-seri-kaynak">{KAYNAK_ETIKET[x.mevcut.kaynak] ?? x.mevcut.kaynak}</span>}</> : "—"}</td>
                        <td className="sayi">{x.fark_kwh != null ? sayiTr(x.fark_kwh, 1) : "—"}</td>
                        <td>{x.neden ?? ""}</td>
                      </tr>))}</tbody>
                  </table></div>
                </div>
              </details>)}
          </div>)}
      </div>
    </VsKart>);
}

// ---------------------------------------------------------------- Kart 3: pilot hazırlığı — santral bilgileri ve devreye alma
function KunyeKarti({ no, vurgu, p }: { no: number; vurgu: boolean; p: VeriSahaOzellik }) {
  const { pilotHaz, pilotGirdi, setPilotGirdi, pilotOnayDurum, pilotOnayla, tarihliBilgiyeGit } = p;
  const [acikSatir, setAcikSatir] = useState<string | null>(null);
  const mesgul = pilotOnayDurum === "kaydediliyor…";
  const sayim = pilotHaz ? kunyeSayimi(pilotHaz.kunye.alanlar) : null;
  return (
    <VsKart id={KART.kunye} no={no} vurgu={vurgu} baslik="Pilot hazırlığı: santral bilgileri ve devreye alma"
      bilgi={<VsBilgi etiket="Onay kuralları ve alan kaynakları" baslik="Onay kuralları ve alan kaynakları" genis>
        <p>Santral bilgilerinin onay durumu ve ölçüm serisinde şüpheli devreye alma / kapasite değişikliği imzası.</p>
        <p>Onay alan bazında ve girilen değere bağlıdır; değer değişirse onay eskir. Yalnız bilgi; veri ve kalibrasyon değişmez.</p>
        <p>{pilotHaz ? `${pilotHaz.kunye.kabul_satiri}. ` : ""}Eksik ve varsayılan alanlar onaylanamaz: önce gerçek değer girilir. AC sınırı ve ölçüm sınırı tarihli santral bilgilerinden gelir.</p>
        {pilotHaz && <dl>
          {Object.entries(pilotHaz.kunye.alanlar).map(([ad, a]) => <div key={ad}><dt>{a.etiket}<span className="k"> · {kunyeKaynagi(a)}</span></dt><dd>{a.not ?? PILOT_DURUM[a.durum]}</dd></div>)}   {/* §63 ek: teknik kaynak hiçbir kullanıcı niteliğinde sunulmaz; yalnız eskiAlanMi mantığında */}
          <div><dt>Devreye alma / kapasite<span className="k"> · ölçüm serisi taraması</span></dt><dd>{pilotHaz.rampa.not ?? "Ölçüm serisinde şüpheli devreye alma rampası ya da kalıcı kapasite basamağı aranır. Yalnız tavsiye: otomatik uygulanmaz."}</dd></div>
        </dl>}
      </VsBilgi>}
      sag={<>{pilotOnayDurum && <span className={`vs-durum${/kaydedilemedi/.test(pilotOnayDurum) ? " hata" : mesgul ? " notr" : ""}`} role="status">{pilotOnayDurum}</span>}
        {sayim && <span className={`vs-rozet${sayim.onayli === sayim.toplam ? " ok" : ""}`}>{sayim.onayli === sayim.toplam ? "santral bilgileri tam ve onaylı" : `${sayim.onayli} / ${sayim.toplam} onaylı · ${sayim.ozet}`}</span>}</>}>
      {pilotHaz === undefined ? <div className="vs-govde"><YerTutucu yukseklik={120} /></div> : pilotHaz == null ? <div className="vs-govde"><p className="kunye-not">Pilot hazırlık bilgisi bu kez okunamadı.</p></div> : (
        <>
          <div className="vs-kaydir">
            <table className="vs-tablo kart-ici vs-kunye-tablo">
              <colgroup><col className="vs-sut-ad" /><col /><col className="vs-sut-durum" /><col className="vs-sut-islem" /></colgroup>
              <thead><tr><th>Parametre</th><th>Değer ve Kaynak</th><th>Durum</th><th>İşlem</th></tr></thead>
              <tbody>
                {Object.entries(pilotHaz.kunye.alanlar).map(([ad, a]) => {
                  const islem = kunyeIslemi(ad, a), deger = kunyeDegeri(a), rozet = KUNYE_ROZET[a.durum], acik = islem === "duzenle" && acikSatir === ad;
                  const girdi = pilotGirdi[ad] ?? "";
                  const eskiKayit = ad === "devreye_alma_tarihi" && eskiAlanMi(a);
                  return [
                    <tr key={ad}>
                      <td className="vs-kunye-alan">{a.etiket}</td>
                      <td><div className="vs-kunye-deger"><span className={`d${deger == null ? " yok" : ""}`}>{deger ?? "Girilmemiş"}</span><span className="k">· {kunyeKaynagi(a)}</span></div>
                        {a.celiski && a.celiski.length > 0 && <div className="vs-ipucu">Farklı tarih de kayıtlı: {a.celiski.map(tarihTr).join(", ")}</div>}</td>
                      <td><span className={`vs-rozet${ton(rozet.ton)}`} title={PILOT_DURUM[a.durum]}>{rozet.etiket}</span></td>
                      <td><div className="vs-islem">
                        {islem === "duzenle" ? <button type="button" className="vs-dugme kucuk" aria-expanded={acik} onClick={() => setAcikSatir(acik ? null : ad)}>{a.deger == null ? "Değer gir" : "Düzenle"}</button>
                        : islem === "onayla" ? <button type="button" className="vs-dugme kucuk" disabled={mesgul} onClick={() => pilotOnayla(ad)}>Doğru, onayla</button>
                        : islem === "tarihli" ? <button type="button" className="vs-baglanti" onClick={tarihliBilgiyeGit}>Tarihli santral bilgilerinden gir →</button>
                        : <span className="vs-ipucu">onaylandı</span>}
                      </div></td>
                    </tr>,
                    acik ? (
                      <tr key={`${ad}-duzen`} className="vs-duzen"><td colSpan={4}><div className="vs-duzen-ic">
                        <label className="vs-alan">{a.etiket}
                          {KUNYE_SECENEK[ad]
                            ? <Acilir value={girdi} aria-label={a.etiket} onChange={(v) => setPilotGirdi({ ...pilotGirdi, [ad]: v })} secenekler={[{ deger: "", etiket: KUNYE_SECENEK[ad].bos }, ...KUNYE_SECENEK[ad].secenekler.map(([deger, etiket]) => ({ deger, etiket }))]} />
                            : <input className="vs-girdi" type="date" value={girdi || (eskiKayit ? String(a.deger) : "")} onChange={(e) => setPilotGirdi({ ...pilotGirdi, [ad]: e.target.value })} />}
                        </label>
                        <button type="button" className="vs-dugme ana" disabled={mesgul || !(girdi || eskiKayit)} onClick={() => pilotOnayla(ad, girdi || String(a.deger))}>{eskiKayit && !girdi ? "Eski kaydı tarihli bilgiye taşı ve onayla" : "Kaydet ve onayla"}</button>
                        <button type="button" className="vs-dugme" onClick={() => setAcikSatir(null)}>Vazgeç</button>
                        {a.not && <span className="vs-duzen-not">{a.not}</span>}
                      </div></td></tr>) : null,
                  ];
                })}
                <tr className="vs-bilgi-satir">
                  <td className="vs-kunye-alan">Devreye alma / kapasite</td>
                  <td><div className="vs-kunye-deger"><span className="k">{pilotHaz.rampa.mesaj ?? (pilotHaz.rampa.durum === "temiz" ? "Şüpheli rampa ya da kapasite basamağı görülmedi" : "—")}</span></div>
                    {pilotHaz.rampa.onerilen_pencere_bas && <div className="vs-ipucu">Önerilen kalibrasyon penceresi başlangıcı: <b>{tarihTr(pilotHaz.rampa.onerilen_pencere_bas)}</b> (tavsiye; otomatik uygulanmaz)</div>}</td>
                  <td>{pilotHaz.rampa.durum === "temiz" ? <span className="vs-rozet ok">İmza yok</span>
                    : pilotHaz.rampa.durum === "yetersiz_veri" ? <span className="vs-rozet">Yetersiz veri</span>
                    : pilotHaz.rampa.durum === "hata" ? <span className="vs-rozet uyari">Okunamadı</span>
                    : <span className="vs-rozet uyari sar">{pilotHaz.rampa.durum === "rampa" ? "Şüpheli devreye alma rampası" : "Kapasite basamağı"}{pilotHaz.rampa.guven ? ` · güven ${PILOT_GUVEN[pilotHaz.rampa.guven]}` : ""}</span>}</td>
                  <td><span className="vs-ipucu">tarama sonucu; işlem gerekmez</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </>)}
    </VsKart>);
}

// ---------------------------------------------------------------- Kart 4: sensörler ve kalibrasyon
function SensorKarti({ no, vurgu, p }: { no: number; vurgu: boolean; p: VeriSahaOzellik }) {
  const { yazabilir, sens, sf, setSf, sensMesaj, sensKaydet, vadeGecti } = p;
  return (
    <VsKart id={KART.sensor} no={no} vurgu={vurgu} baslik="Sensörler ve kalibrasyon"
      bilgi={<VsBilgi etiket="Sensör beyanı ve IEC 61724-1 notu" baslik="Sensör beyanı">
        <p>Işınım, modül sıcaklığı ve hava sensörlerinin beyanı. Kalibrasyon vadesi son kalibrasyon tarihi ve periyottan türetilir; vadesi geçen sensör için alarm kuralı seçilebilir.</p>
        <p>{sens?.not ?? "IEC 61724-1:2021 izleme sınıfları A ve B. Kalibrasyon periyodu üreticinin ya da izleme sınıfının şartına göre girilir; varsayılan 24 ay beyandır."}</p>
      </VsBilgi>}
      sag={<>{vadeGecti && <span className="vs-rozet uyari">vadesi geçen sensör var</span>}
        {sens ? <span className="vs-cip">{sayiTr(sens.sensorler.length)} sensör · {sens.isinim.duzlem ? (sens.isinim.duzlem === "poa" ? "düzlem-içi ışınım" : "yatay ışınım") : "ışınım sensörü yok"}</span> : null}</>}>
      <fieldset className="rol-alan" disabled={!yazabilir}>
        {sens && sens.sensorler.length > 0 && (
          <div className="vs-kaydir">
            <table className="vs-tablo kart-ici">
              <thead><tr><th>Tür</th><th>Ölçüm</th><th>Marka / model</th><th>Sınıf</th><th>Son kalibrasyon</th><th>Vade</th><th>Durum</th><th><span className="vs-gizli">İşlem</span></th></tr></thead>
              <tbody>{sens.sensorler.map((s, i) => (<tr key={`${s.tur}-${s.olcum}-${i}`}>
                <td>{sens.turler[s.tur] ?? s.tur}</td><td>{sens.olcumler[s.olcum] ?? s.olcum}</td>
                <td>{s.marka_model ?? "—"}{s.seri_no ? <span className="vs-ipucu"> · {s.seri_no}</span> : null}</td>
                <td>{s.sinif ?? "—"}</td>
                <td>{s.kalibrasyon_tarihi ? `${gunKisa(s.kalibrasyon_tarihi)} (${sayiTr(s.kalibrasyon_periyodu_ay ?? 24)} ay)` : "tarih yok"}</td>
                <td>{s.vade ? gunKisa(s.vade) : "—"}</td>
                <td><span className={`vs-rozet${s.durum === "gecti" ? " uyari" : s.durum === "uygun" ? " ok" : ""}`}>{SENSOR_DURUM[s.durum ?? "tarih_yok"]}{s.kalan_gun != null && s.durum !== "gecti" ? ` (${sayiTr(s.kalan_gun)} gün)` : ""}</span></td>
                <td><button type="button" className="vs-dugme kucuk" title="Bu sensörü envanterden kaldır" onClick={() => sensKaydet(sens.sensorler.filter((_, j) => j !== i))}>Kaldır</button></td>
              </tr>))}</tbody>
            </table>
          </div>)}
        {sens && sens.sensorler.length === 0 && <p className="vs-bos">Sensör beyan edilmedi. Performans oranı ve beklenen üretim ölçülen düzlem-içi ışınımı kullanır; ölçümün kaynağını ve kalibrasyonunu aşağıdan beyan edin.</p>}
        <div className="vs-sensor-ekle">   {/* envanter tablosu ile ekleme formu iki ayrı bölge: ince çizgi, alt başlık, kenardan kenara nötr şerit */}
        <div className="vs-alt-baslik">Yeni sensör ekle</div>
        <div className="vs-sensor-form">
          <label className="vs-alan s3">Tür
            <Acilir value={sf.tur} aria-label="Sensör türü" secenekler={Object.entries(sens?.turler ?? SENSOR_TURLERI).map(([deger, etiket]) => ({ deger, etiket }))} onChange={(tur) => setSf({ ...sf, tur, olcum: OLCUM_SECENEKLERI[tur]?.[0] ?? sf.olcum })} /></label>
          <label className="vs-alan s3">Ölçüm
            <Acilir value={sf.olcum} aria-label="Sensör ölçümü" secenekler={(OLCUM_SECENEKLERI[sf.tur] ?? Object.keys(OLCUMLER)).map((k) => ({ deger: k, etiket: (sens?.olcumler ?? OLCUMLER)[k] ?? k }))} onChange={(olcum) => setSf({ ...sf, olcum })} /></label>
          <label className="vs-alan s3">Marka / model
            <input className="vs-girdi" maxLength={80} placeholder="ör. SMP10" value={sf.marka_model} onChange={(e) => setSf({ ...sf, marka_model: e.target.value })} /></label>
          <label className="vs-alan s3">Seri no
            <input className="vs-girdi" maxLength={40} value={sf.seri_no} onChange={(e) => setSf({ ...sf, seri_no: e.target.value })} /></label>
          <label className="vs-alan s2" title="IEC 61724-1:2021 izleme sınıfı; 2017 baskısındaki C sınıfı kaldırıldı">Sınıf
            <Acilir value={sf.sinif} aria-label="IEC 61724-1 sınıfı" secenekler={[{ deger: "", etiket: "beyan yok" }, ...(sens?.siniflar ?? ["A", "B"]).map((k) => ({ deger: k, etiket: k }))]} onChange={(sinif) => setSf({ ...sf, sinif })} /></label>
          <label className="vs-alan s3">Son kalibrasyon
            <input className={`vs-girdi${sf.kalibrasyon_tarihi ? "" : " tarih-bos"}`} type="date" value={sf.kalibrasyon_tarihi} onChange={(e) => setSf({ ...sf, kalibrasyon_tarihi: e.target.value })} /></label>
          <label className="vs-alan s2"><span>Periyot <span className="vs-birim">[ay]</span></span>
            <input className="vs-girdi" inputMode="numeric" maxLength={3} value={sf.periyot} onChange={(e) => setSf({ ...sf, periyot: e.target.value.replace(/[^0-9]/g, "") })} /></label>
          <div className="vs-ekle">
            {sensMesaj && <span className={`vs-durum${sensMesaj.startsWith("Kaydedildi") ? "" : " hata"}`} role="status">{sensMesaj}</span>}
            <button type="button" className="vs-dugme ana" onClick={() => sensKaydet([...(sens?.sensorler ?? []), { tur: sf.tur, olcum: sf.olcum, marka_model: sf.marka_model || null, seri_no: sf.seri_no || null, sinif: sf.sinif || null,
              kalibrasyon_tarihi: sf.kalibrasyon_tarihi || null, kalibrasyon_periyodu_ay: sf.periyot ? Number(sf.periyot) : 24 }])}>+ Sensör ekle</button>
          </div>
        </div>
        </div>
      </fieldset>
    </VsKart>);
}

// ---------------------------------------------------------------- Kart 5: sahaya bağlantı ön şartları ve saha toplayıcısı
function SartSatiri({ k, beyan, setBeyan, pilotKapi }: { k: PilotKapi; beyan: { kod: string; not: string } | null; setBeyan: (b: { kod: string; not: string } | null) => void; pilotKapi: VeriSahaOzellik["pilotKapi"] }) {
  const kod = k.kaynak === "kod", yaziliyor = beyan?.kod === k.kod;
  return (
    <li className="vs-sart">
      {kod ? <span className="vs-rozet ok vs-sart-isaret">sistem</span>
        : <input type="checkbox" id={`vs-sart-${k.kod}`} checked={k.tamam || yaziliyor} aria-describedby={`vs-sart-${k.kod}-acik`}
            onChange={(e) => { if (e.target.checked) setBeyan({ kod: k.kod, not: "" }); else { setBeyan(null); if (k.tamam) pilotKapi(k.kod, false, null); } }} />}
      {kod ? <span className="vs-sart-ad"><b>{k.kod}</b>{k.ad}</span> : <label className="vs-sart-ad" htmlFor={`vs-sart-${k.kod}`}><b>{k.kod}</b>{k.ad}</label>}
      <span className={`vs-rozet sar${kod || k.tamam ? " ok" : ""}`}>{kod ? KOD_SARTI_DURUMU : `${k.durum_etiketi}${k.zaman ? ` · ${gunKisa(k.zaman)}` : ""}`}</span>
      <p className="vs-sart-acik" id={`vs-sart-${k.kod}-acik`}>{sartMetni(k)}</p>
      {k.kaynak === "saha" && k.not && <p className="vs-sart-beyan">Beyan notu: {k.not}</p>}   {/* QA İ-2: saha beyan notu görünür (kendi alt satırında); kod şartının teknik notu «denetim izi» kutusunda */}
      {yaziliyor && beyan && (
        <div className="vs-sart-not">
          <input className="vs-girdi" maxLength={300} autoFocus placeholder="Beyan notu (isteğe bağlı): izin belgesi, tarih, kişi" aria-label={`${k.kod} beyan notu`} value={beyan.not} onChange={(e) => setBeyan({ kod: k.kod, not: e.target.value })}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); pilotKapi(k.kod, true, beyan.not.trim() || null); setBeyan(null); } }} />
          <button type="button" className="vs-dugme kucuk ana" onClick={() => { pilotKapi(k.kod, true, beyan.not.trim() || null); setBeyan(null); }}>Beyanı kaydet</button>
          <button type="button" className="vs-dugme kucuk" onClick={() => setBeyan(null)}>Vazgeç</button>
          <span className="vs-ipucu">Beyan sorumluluğu adlandırır; sahadaki gerçeği kanıtlamaz.</span>
        </div>)}
    </li>);
}

function SahaKarti({ no, vurgu, acik, onAcKapa, p }: { no: number; vurgu: boolean; acik: boolean; onAcKapa: () => void; p: VeriSahaOzellik }) {
  const { yazabilir, pilot, pilotHata, edge, edgeYeni, edgeYeniKapat, refSinirEtkin, setRefSinir, refSaatSonu, setRefSaatSonu, refMesaj, pilotKapi, pilotRef, edgeOlustur, edgeIptal } = p;
  const [beyan, setBeyan] = useState<{ kod: string; not: string } | null>(null);
  const [kopya, setKopya] = useState<string | null>(null);
  const [uzerinde, setUzerinde] = useState(false);
  const baslik = "Sahaya bağlantı ön şartları ve saha toplayıcısı";
  if (!pilot) return pilotHata ? (
    <VsKart id={KART.saha} no={no} vurgu={vurgu} baslik={baslik}>
      <div className="vs-govde"><p className="vs-durum hata">Ön şartlar ya da saha toplayıcısı okunamadı: {pilotHata}. Sayfayı yenileyin; sürerse destek.</p></div>
    </VsKart>) : null;
  const g = sartGruplari(pilot.kapilar); const tamam = g.saha.filter((k) => k.tamam).length;
  const etkin = (edge?.toplayicilar ?? []).filter((t) => t.durum === "etkin").length;
  const r = pilot.referans_sonuc;
  return (
    <VsKart id={KART.saha} no={no} vurgu={vurgu} baslik={baslik} sinif={acik ? "acik" : "kapali"} etiket={<span className="vs-rozet">İleri kurulum</span>}
      bilgi={<VsBilgi etiket="Ön şartlar nasıl kapanır" baslik="Ön şartlar nasıl kapanır">
        <p>Sahaya bağlanmadan önce tamamlanması gereken ön şartlar, referans dışa aktarımıyla kıyas ve saha toplayıcısı kimlikleri. Beyanlar sorumluluğu adlandırır; sahadaki gerçeği kanıtlamaz.</p>
        <p>Saha şartlarını siz tarihli beyanınızla kapatırsınız; işaretlerken beyan notu girilebilir (izin belgesi, tarih, kişi). Kod şartlarını PVQuant kendi sınamalarıyla kapatır; bunlar gerçek cihazda doğrulanmış sayılmaz.</p>
      </VsBilgi>}
      sag={<>
        <span className={`vs-cip${tamam === g.saha.length && g.saha.length > 0 ? " ok" : ""}`}>{tamam} / {g.saha.length} saha ön şartı</span>
        <span className={`vs-cip${r?.sonuc === "uyumlu" ? " ok" : ""}`}>{r ? `referans kıyası: ${r.sonuc}` : "Referans CSV yok"}</span>
        <span className={`vs-cip${etkin ? " ok" : ""}`}>{etkin ? `${etkin} etkin toplayıcı` : "Tanımlı toplayıcı yok"}</span>
        <button type="button" className="vs-dugme kucuk vs-ac-kapa" aria-expanded={acik} aria-controls="vs-saha-govde" onClick={onAcKapa}><span>{acik ? "Gizle" : "Kurulumu aç"}</span><OkSimgesi /></button>
      </>}>
      {acik && (
        <div id="vs-saha-govde">
          <div className="vs-govde">
            <div className="vs-ilerleme-satir">
              <span className="vs-ilerleme-yazi">{tamam} / {g.saha.length} saha ön şartı tamamlandı</span>
              <div className={`vs-ilerleme${tamam === g.saha.length && g.saha.length > 0 ? " tam" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={g.saha.length} aria-valuenow={tamam} aria-label="Tamamlanan saha ön şartı"><i style={{ width: `${g.saha.length ? (tamam / g.saha.length) * 100 : 0}%` }} /></div>
              <span className={`vs-rozet sar ${pilot.sahaya_hazir ? "ok" : "uyari"}`}>{pilot.sahaya_hazir ? "Ön şartlar tamam: sahaya bağlantı başlatılabilir" : `açık ön şart: ${pilot.p0_acik.join(", ")}`}</span>
            </div>
            <fieldset className="rol-alan" disabled={!yazabilir}>
              <ul className="vs-sartlar">{g.saha.map((k) => <SartSatiri key={k.kod} k={k} beyan={beyan} setBeyan={setBeyan} pilotKapi={pilotKapi} />)}</ul>
            </fieldset>
            <div className="vs-yigin vs-ic-cekmeceler">
              <details className="vs-cekmece">
                <summary><OkSimgesi />Sistem / kod doğrulamaları
                  <VsBilgi etiket="Sistem / kod doğrulamalarının denetim izi" baslik="Sistem / kod doğrulamaları: denetim izi">
                    <p>Bu şartları PVQuant kendi yazılım testleriyle kapatır. Bu, gerçek cihazda doğrulamanın yerini tutmaz: şartlar sahadaki cihazla henüz sınanmadı.</p>
                    <dl>{g.kod.map((k) => <div key={k.kod}><dt>{k.kod} · {k.ad}</dt><dd>{[k.aciklama, k.not].filter(Boolean).join(" — ")}</dd></div>)}</dl>
                  </VsBilgi>
                  <span className="vs-say">{g.kod.length ? `${g.kod[0].kod}–${g.kod[g.kod.length - 1].kod} · ` : ""}{KOD_SARTI_DURUMU}</span></summary>
                <div className="vs-cekmece-ic"><ul className="vs-sartlar">{g.kod.map((k) => <SartSatiri key={k.kod} k={k} beyan={null} setBeyan={setBeyan} pilotKapi={pilotKapi} />)}</ul></div>
              </details>
              {g.marka.length > 0 && (
                <details className="vs-cekmece">
                  <summary><OkSimgesi />Markaya özgü bağlantılar (isteğe bağlı) <span className="vs-say">{g.marka[0].kod}–{g.marka[g.marka.length - 1].kod} · {g.marka.filter((k) => k.tamam).length}/{g.marka.length} kapalı · ön şart değil</span></summary>
                  <div className="vs-cekmece-ic"><fieldset className="rol-alan" disabled={!yazabilir}><ul className="vs-sartlar">{g.marka.map((k) => <SartSatiri key={k.kod} k={k} beyan={beyan} setBeyan={setBeyan} pilotKapi={pilotKapi} />)}</ul></fieldset></div>
                </details>)}
            </div>
            <p className="vs-dipnot" title={pilot.not}>Sahaya bağlantı, listedeki ön şartlar tamamlanmadan başlatılmaz. Kod şartlarını PVQuant kendi sınamalarıyla, saha şartlarını siz beyanınızla kapatırsınız.</p>   {/* G3-C QA İ-1: sunucunun teknik notu (test adları) yalnız ipucunda */}
          </div>
          <div className="vs-govde vs-iki-esit vs-ileri-alt">
            <div className="vs-alt-panel">
              <div className="vs-alt-bas"><h3>Referans dışa aktarımı (CSV)</h3>
                <VsBilgi etiket="Referans kıyası nasıl yapılır" baslik="Referans kıyası">
                  <p>Aynı cihazın, aynı ölçüm sınırında saatlik referans dışa aktarımı (CSV: zaman, kWh). Yalnız kaynak kıyasındaki tam saatler kıyaslanır; ham dosya saklanmaz.</p>
                  <p>Bazı portal dışa aktarımlarında zaman damgası saatin SONUNU gösterir (10:00 satırı 09:00–10:00 üretimidir). «Damga saat sonunu gösteriyor» işaretlenirse damgalar 1 saat geri alınır.</p>
                </VsBilgi></div>
              <fieldset className="rol-alan" disabled={!yazabilir}>
                <label className={`vs-birak${uzerinde ? " uzerinde" : ""}`}
                  onDragOver={(e) => { e.preventDefault(); if (yazabilir) setUzerinde(true); }} onDragLeave={() => setUzerinde(false)}
                  onDrop={(e) => { e.preventDefault(); setUzerinde(false); if (yazabilir) pilotRef(e.dataTransfer.files?.[0] ?? null); }}>
                  <input className="vs-gizli" type="file" accept=".csv,text/csv" onChange={(e) => { pilotRef(e.target.files?.[0] ?? null); e.target.value = ""; }} />
                  <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 10.5V3M5 5.6 8 2.6l3 3M3 10.5v2.2h10v-2.2" /></svg>
                  <span><b>CSV dosyasını sürükleyin ya da seçin</b><span>sütunlar: zaman (saat dilimli), kWh · yalnız tam ölçülmüş saatler kıyaslanır</span></span>
                </label>
                <div className="vs-form vs-ref-form">
                  <label className="vs-alan g3">Ölçüm sınırı
                    <Acilir value={refSinirEtkin} aria-label="Referans ölçüm sınırı" onChange={setRefSinir} secenekler={SINIR_SECENEKLERI} /></label>
                  <div className="vs-onay-sira g3">{/* onay kutusu ve açıklaması (taban koddaki ipucu metni) aynı satırda; ⓘ etiketin dışında: tıklaması kutuyu değiştirmez */}
                    <label className="vs-onay"><input type="checkbox" checked={refSaatSonu} onChange={(e) => setRefSaatSonu(e.target.checked)} /> damga saat sonunu gösteriyor</label>
                    <VsBilgi etiket="Saat sonu damgası ne demek" baslik="Saat sonu damgası"><p>Bazı portal dışa aktarımlarında zaman damgası saatin sonunu gösterir (10:00 satırı 09:00–10:00 üretimidir). İşaretlerseniz damgalar 1 saat geri alınır.</p></VsBilgi>
                  </div>
                </div>
              </fieldset>
              {refMesaj && <span className={`vs-durum${/^(Kıyaslanamadı|Kaydedilemedi)/.test(refMesaj) ? " hata" : " notr"}`} role="status">{refMesaj}</span>}
              {r && <>
                <p className="vs-ref-sonuc"><span className={`vs-rozet${r.sonuc === "uyumlu" ? " ok" : r.sonuc === "uyumsuz" ? " uyari" : ""}`}>referans kıyası: {r.sonuc}</span> {r.metin} <span className="vs-ipucu">· {sayiTr(r.n_referans)} referans saati, {sayiTr(r.n_ortak)} ortak tam saat, kaynak kıyasında olmayan {sayiTr(r.n_golge_yok)}, kısmi/tahmini dışı {sayiTr(r.n_golge_kismi_disi)}{r.mape_pct != null ? `, ortalama mutlak sapma ${yuzdeTr(r.mape_pct, 1)}` : ""}, en büyük fark {sayiTr(r.maks_mutlak_fark_kwh, 1)} kWh{r.n_atlanan ? `, ${sayiTr(r.n_atlanan)} satır atlandı` : ""}{r.zaman ? ` · ${gunKisa(r.zaman)}` : ""}</span>
                  {r.uyarilar && r.uyarilar.length > 0 && <span className="vs-rozet uyari" title={r.uyarilar.join(" · ")}> uyarı {sayiTr(r.uyarilar.length)}</span>}</p>
                {r.uyarilar && r.uyarilar.length > 0 && <ul className="vs-ipucu vs-liste">{r.uyarilar.map((u, i) => <li key={i}>{u}</li>)}</ul>}</>}   {/* v2.640: atlanan satır, çift damga, UTC varsayımı görünür; liste paragraf DIŞINDA (DOM iç içelik) */}
            </div>
            {edge && (
              <div className="vs-alt-panel">
                <div className="vs-alt-bas"><h3>Saha toplayıcısı</h3>
                  <VsBilgi etiket="Saha toplayıcısı ve anahtar güvenliği" baslik="Saha toplayıcısı ve anahtar"><p>Sahadaki inverteri yalnızca okuyup PVQuant'a gönderen saha bilgisayarı; anahtar tek santrala bağlıdır ve bir kez gösterilir.</p><p>{edge.not}</p></VsBilgi>
                  <span className={`vs-cip${etkin ? " ok" : ""}`}>{etkin ? `${etkin} etkin toplayıcı` : "Tanımlı toplayıcı yok"}</span></div>
                <fieldset className="rol-alan" disabled={!yazabilir}>
                  {edge.toplayicilar.length === 0 ? <p className="vs-ipucu">Tanımlı toplayıcı yok.</p> : (
                    <ul className="vs-toplayici">
                      {edge.toplayicilar.map((t) => <li key={t.id}><span className={`vs-rozet${t.durum === "etkin" ? " ok" : ""}`}>{t.durum}</span> {t.ad} <span className="vs-ipucu">· önek {t.prefix} · {t.son_gorulme ? `son veri ${anKisa(t.son_gorulme)} (sıra ${t.son_sira ?? 0})` : "henüz veri gelmedi"}</span>{t.durum === "etkin" && <button type="button" className="vs-dugme kucuk" onClick={() => edgeIptal(t.id)}>İptal et</button>}</li>)}
                    </ul>)}
                  {edgeYeni && (
                    <div className="vs-anahtar" role="status">
                      <span><b>Yeni anahtar: yalnız şimdi görünür.</b> Sahada anahtar dosyasına yazın.</span>
                      <code>{edgeYeni.anahtar}</code>
                      <div className="vs-dugme-sira">
                        <button type="button" className="vs-dugme kucuk" onClick={() => { void navigator.clipboard?.writeText(edgeYeni.anahtar).then(() => setKopya("Kopyalandı."), () => setKopya("Kopyalanamadı; anahtarı seçip elle kopyalayın.")); }}>Kopyala</button>
                        <button type="button" className="vs-dugme kucuk" onClick={() => { setKopya(null); edgeYeniKapat(); }}>Anahtarı sakladım, kapat</button>
                        {kopya && <span className="vs-ipucu">{kopya}</span>}
                      </div>
                    </div>)}
                  <button type="button" className="vs-dugme ana" onClick={edgeOlustur}>Toplayıcı anahtarı üret</button>
                </fieldset>
                <p className="vs-ipucu">Sunucu toplayıcıya komut göndermez; yalnızca okunan veriyi alır. İptal edilen anahtarla gelen veri reddedilir.</p>
              </div>)}
          </div>
        </div>)}
    </VsKart>);
}

// ---------------------------------------------------------------- sekme
/** Kart 2 yalnız kaynak kıyası ucu yanıt verdiğinde, Kart 5 yalnız ön şart ucu yanıt verdiğinde (ya da hata döndüğünde) çizilir; kartlar görünenlere göre numaralanır. */
export function VeriSahaSekmesi(p: VeriSahaOzellik) {
  const [sahaAcik, setSahaAcik] = useState(false);
  const [vurgu, setVurgu] = useState<string | null>(null);
  const zamanlayici = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(zamanlayici.current), []);
  const kartaGit = (kod: OzetHucresi["kod"]) => {
    if (kod === "saha") setSahaAcik(true);
    const id = KART[kod];
    window.setTimeout(() => {   // Kart 5 açıldıktan sonraki çizimde kaydır
      document.getElementById(id)?.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      setVurgu(id); window.clearTimeout(zamanlayici.current); zamanlayici.current = window.setTimeout(() => setVurgu(null), 1200);
    }, 0);
  };
  let no = 0;
  return (
    <div className="vs">
      <OzetSeridiCiz hucreler={ozetSeridi({ vy: p.vy, vyDurum: p.vyDurum, pilotHaz: p.pilotHaz, sens: p.sens, pilot: p.pilot, edge: p.edge })} onGit={kartaGit} />
      <KaynakKarti no={++no} vurgu={vurgu === KART.kaynak} p={p} />
      {p.golge !== null && <KiyasKarti no={++no} vurgu={vurgu === KART.kiyas} p={p} />}   {/* v2.550 (D5) + v2.555 (V2): örnek kipte ve uç yokken gizli */}
      <KunyeKarti no={++no} vurgu={vurgu === KART.kunye} p={p} />
      <SensorKarti no={++no} vurgu={vurgu === KART.sensor} p={p} />
      {(p.pilot || p.pilotHata) && <SahaKarti no={++no} vurgu={vurgu === KART.saha} acik={sahaAcik} onAcKapa={() => setSahaAcik(!sahaAcik)} p={p} />}   {/* v2.560 (Aşama 4) + v2.561 (Aşama 6): örnek kipte ve uç yokken gizli; okunamadıysa kart gizlenmez */}
    </div>);
}
