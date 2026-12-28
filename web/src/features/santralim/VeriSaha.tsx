/** Faz 1 (25.12.2026) — «Veri ve Saha Bağlantısı» sekmesi: özet şeridi + numaralı kartlar, tek sütun, rapor dili.
 *  Bu dosya yalnız ÇİZER ve kullanıcı eylemini geri bildirir: durum, API çağrıları ve yarış korumaları Santralim.tsx'te kalır.
 *  Sözlükler ve saf hesaplar veriSahaHesap.ts'te. Faz 2 Adım 3 (25.12.2026): rozet, düğme, girdi, onay kutusu, tablo, kart, açıklama kutusu ve
 *  açılır liste ortak bileşenlerdir (src/ui); kök öğe "ui" sınıfıyla rapor yüzeyi olur. Stil içe aktarılmaz (Node'da çizilebilir): ortak stil
 *  ui/ui.css (panel kabuğuyla iner), sekmeye özel yerleşim veriSaha.css (Santralim.tsx içe aktarır). Görünen her sayı ve metin sunucu yanıtından
 *  gelir; örnek veri ve sahte anahtar yoktur. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { BulutKimlikDurum, BulutKimlikSonuc, EdgeToplayici, EdgeToplayiciYeni, GolgeGorunum, OlayAdaylari, PilotDurum, PilotHazirlik, PilotKapi, Sensor, Sensorler, VeriYoluOzet, VeriYoluSinama } from "../../api/types";
import { yuzdeTr } from "../../lib/bicim";
import { IZLEYICI_IPUCU, IZLEYICI_NOTU } from "../../lib/rol";   // YH-033
import { sayiTr, YerTutucu } from "../sayfalar/parcalar";
import { Acilir } from "../../ui/Acilir";
import { Bilgi } from "../../ui/Bilgi";
import { Dugme } from "../../ui/Dugme";
import { Alan, Girdi } from "../../ui/Girdi";
import { Kart } from "../../ui/Kart";
import { OnayKutusu } from "../../ui/OnayKutusu";
import { Cip, Rozet, type RozetTonu } from "../../ui/Rozet";
import { Tablo, TabloEtiketi } from "../../ui/Tablo";
import { HEDEF_FORMU_BOS, KAYNAK_ETIKET, KOD_SARTI_DURUMU, KUNYE_ROZET, KUNYE_SECENEK, OLCUMLER, OLCUM_SECENEKLERI, PILOT_DURUM, PILOT_GUVEN, SENSOR_DURUM, SENSOR_TURLERI, SINAMA_ETIKET, SINIR_SECENEK,
  adayBosMetni, anKisa, buyukBas, eskiAlanMi, gunKisa, hedefDugmeleri, kunyeDegeri, kunyeIslemi, kunyeKaynagi, kunyeSayimi, ozetSeridi, protokolKurallari, sartGruplari, sartMetni, tarihTr, tekilNot, yolDurumu,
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
const ton = (t: OzetTon): RozetTonu | undefined => (t === "notr" ? undefined : t);
const utcKisa = (iso: string) => iso.slice(5, 16).replace("T", " ");

// ---------------------------------------------------------------- küçük parçalar
const OkSimgesi = () => <svg className="ui-ok" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5 10.5 8 6 12.5" /></svg>;

function OzetSeridiCiz({ hucreler, onGit }: { hucreler: OzetHucresi[]; onGit: (kod: OzetHucresi["kod"]) => void }) {
  return (
    <nav className="vs-ozet" aria-label="Bölümlere git">
      {hucreler.map((h) => (
        <button key={h.kod} type="button" className="vs-ozet-hucre" onClick={() => onGit(h.kod)}>
          <span className="vs-ozet-ad">{h.ad}</span>
          <span className="vs-ozet-deger">{h.deger}{h.rozet && <Rozet ton={ton(h.rozet.ton)}>{h.rozet.metin}</Rozet>}</span>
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
    <Kart id={KART.kaynak} no={no} vurgulu={vurgu} baslik="Veri kaynakları ve bağlantı durumu"
      bilgi={<Bilgi etiket="Bu kart hakkında" baslik="Bu kart hakkında">
        <p>Santralınızın üretim verilerinin hangi kaynaklardan alındığını, ne zaman güncellendiğini ve yeni bağlantılar için gereken bilgileri buradan takip edersiniz.</p>
        <p>{vy?.bulut?.hesap_durumu ? `Bu santralın bulut hesabında çekiş başarılı; ${vy.bulut.hesap_durumu.birim_dogrulandi ? "birim doğrulandı" : "birim doğrulaması bekliyor"}. Diğer protokol ve bulut bağlantıları` : "Protokol ve bulut bağlantıları"} gerçek cihaz ya da hesapla henüz doğrulanmadı; sınanabilenler ve düzenli çekişi açılabilenler gereksinim panelinde işaretlidir.</p>
      </Bilgi>}
      sag={vy?.baglanti_durumu ? <Cip>hedef: {vy.hedef?.kisa ?? "seçilmedi"} · {vy.baglanti_durumu.etiket}</Cip> : null}>
      <div className="ui-govde vs-defter-bolum">
        <TabloEtiketi no={`${no}.1`} ad="Veri kaynakları defteri" ek="kaynak, son paket, gecikme ve sağlık">
          {vy && <Bilgi etiket="«Bağlantı», «veri» ve «son ölçüm» ne demek" baslik="Bağlantı, veri ve son ölçüm">
            <dl>
              <div><dt>«Bağlantı»</dt><dd>Son sorgunun sonucudur.</dd></div>
              <div><dt>«Veri»</dt><dd>Son gelen verinin yaşıdır (bağlantı kaynaklarında güncel = {sayiTr(vy.taze_saat)} saat içinde). Dosya kaynakları yüklediğiniz güne kadar veri taşır, yükleme ritmi sizindir; {sayiTr(vy.dosya_eski_gun ?? 30)} günden eski yükleme uyarı alır.</dd></div>
              <div><dt>«Son ölçüm»</dt><dd>Verinin kendi zaman damgasıdır.</dd></div>
            </dl>
          </Bilgi>}
          <span className="ui-araclar">
            <a className="ui-dugme kucuk" href={`#veri/${plantId}`}>Veri yükleme</a>
            <a className="ui-dugme kucuk" href={`#sayac/${plantId}`}>Sayaç</a>
            <a className="ui-dugme kucuk" href={`#mutabakat/${plantId}`}>Uzlaştırma</a>
          </span>
        </TabloEtiketi>
        {p.defterTablosu}   {/* etkin kaynakların tek gösterimi: dosya adı, santral kimliği, bağlantı ve son sorgu sonucu satırın alt satırlarında (08.11 inceleme II: bağlantı sağlığı ≠ veri tazeliği) */}
        {vy && vy.etkin.length === 0 && <p className="ui-ipucu">Henüz veri gelmedi: SCADA dosyası yükleyin ya da lisanslı tesiste EPİAŞ Şeffaflık santral kimliğini girin.</p>}
        <div className="ui-dipnot vs-satir">
          <span>Geçerli ölçüm {sayiTr(p.islenenSaat)} saat · şüpheli {sayiTr(p.anomaliSaat)} saat</span>
          <Bilgi etiket="Geçerli ve şüpheli saat ne demek" baslik="Geçerli ve şüpheli saat"><p>Geçerli: kalite bayrağı geçerli olan saatler. Şüpheli: işaretlenen saatler geçerli sayıma girmez; hiçbir satır silinmez.</p></Bilgi>
          {sinama && sinama !== "bekliyor" && <Rozet ton={sinama.durum === "ok" ? "ok" : "uyari"} role="status">son sınama: {SINAMA_ETIKET[sinama.durum] ?? sinama.durum}</Rozet>}
        </div>
      </div>
      {vy && (
        <>
          <div className="ui-govde vs-iki ui-ayrac">   {/* 09.11 inceleme III (faz 6): yeni bağlantı ve gereksinimleri yan yana; mevcut kaynaklar yukarıdaki defterde */}
            <fieldset className="rol-alan" disabled={!yazabilir}>
              <div className="ui-bolum-ad">Yeni veri bağlantısı</div>
              {!yazabilir && <p className="ui-ipucu">İzleyici rolü: bağlantı ayarları salt okunur.</p>}
              <div className="vs-form">
                <Alan className="g6">Hedeflenen veri kaynağı
                  <Acilir value={vyf.tur} aria-label="Hedeflenen veri kaynağı"
                    secenekler={[{ deger: "", etiket: "Hedef bağlantı seçilmedi" }, ...[...vy.yollar.filter((y) => y.durum === "mevcut"), ...vy.yollar.filter((y) => y.durum !== "mevcut")].map((y) => ({ deger: y.tur, etiket: y.kisa, grup: y.durum === "mevcut" ? "Kullanıma hazır" : "Kurulum gerektiren protokoller" }))]}
                    onChange={(t) => { setVyf({ ...vyf, tur: t }); if (t === "iec104" && (!vyb.port || vyb.port === "502")) setVyb({ ...vyb, port: "2404" }); else if (t === "modbus_sunspec" && (!vyb.port || vyb.port === "2404")) setVyb({ ...vyb, port: "502" }); }} />   {/* v2.547: protokole göre varsayılan port */}
                </Alan>
                {baglanti && (vyf.tur !== "inverter_bulut_api" || !sg) && <Alan className="g4">{vyf.tur === "inverter_bulut_api" ? "Sağlayıcı adı (yalnız santral ayarına ve denetim izine yazılır)" : vyf.tur === "iec104" ? "SCADA / kayıt cihazı (isteğe bağlı)" : "Cihaz / sistem (isteğe bağlı)"}
                  <Girdi maxLength={64} placeholder={vyf.tur === "inverter_bulut_api" ? "ör. Deye Cloud" : vyf.tur === "iec104" ? "ör. Inavitas, SmartLogger3000" : "ör. SMA, Huawei SUN2000"} value={vyf.saglayici} onChange={(e) => setVyf({ ...vyf, saglayici: e.target.value })} /></Alan>}
                {baglanti && vyf.tur !== "inverter_bulut_api" && <Alan className="g2"><span>Veri aralığı <span className="ui-birim">[dakika]</span></span>
                  <Girdi inputMode="numeric" placeholder="15" value={vyf.periyot} onChange={(e) => setVyf({ ...vyf, periyot: e.target.value.replace(/[^0-9]/g, "") })} /></Alan>}
                {(vyf.tur === "modbus_sunspec" || vyf.tur === "iec104") && <>   {/* v2.545/v2.547: Modbus TCP / SunSpec ya da IEC 104 hedefi — yalnız okuma / ulaşılabilirlik sınaması için; parola yok */}
                  <Alan className="g4">{vyf.tur === "iec104" ? "İstasyon adresi (IP ya da ad)" : "Cihaz adresi (IP ya da ad)"}
                    <Girdi maxLength={253} placeholder="ör. 10.8.0.12" value={vyb.host} onChange={(e) => setVyb({ ...vyb, host: e.target.value })} /></Alan>
                  <Alan className="g2">Port
                    <Girdi inputMode="numeric" placeholder={vyf.tur === "iec104" ? "2404" : "502"} value={vyb.port} onChange={(e) => setVyb({ ...vyb, port: e.target.value.replace(/[^0-9]/g, "") })} /></Alan>
                  {vyf.tur === "iec104" && <Alan className="g2" title="IEC 104 ortak adres (CA); istasyonun ASDU adresi. k/w/t ve adres boyları varsayılan (12/8/30/15/10/20; CA 2, IOA 3, COT 2)">Ortak adres (CA)
                    <Girdi inputMode="numeric" placeholder="1" value={vyb.ca} onChange={(e) => setVyb({ ...vyb, ca: e.target.value.replace(/[^0-9]/g, "") })} /></Alan>}   {/* v2.554 (S4) */}
                  {vyf.tur === "modbus_sunspec" && vy.profiller && <Alan className="g4" title="Cihazın kayıt haritası: SunSpec modelleri otomatik keşfedilir; üretici haritaları herkese açık belgeden yazıldı, gerçek cihazla doğrulanmadı">Kayıt haritası
                    <Acilir value={vyb.profil} aria-label="Kayıt haritası" secenekler={vy.profiller.map((x) => ({ deger: x.kod, etiket: x.ad }))}
                      onChange={(kod) => { const pr = vy.profiller?.find((x) => x.kod === kod); setVyb({ ...vyb, profil: kod, birim: pr && vyb.birim === "1" && pr.birim_varsayilan !== 1 ? String(pr.birim_varsayilan) : vyb.birim }); }} /></Alan>}   {/* v2.552 (S2) */}
                  {vyf.tur === "modbus_sunspec" && <Alan className="g2">Birim kimliği
                    <Girdi inputMode="numeric" value={vyb.birim} onChange={(e) => setVyb({ ...vyb, birim: e.target.value.replace(/[^0-9]/g, "") })} /></Alan>}
                  {vyf.tur === "modbus_sunspec" && <Alan className="g4" title="Aynı kayıt cihazı (aynı adres ve port) arkasındaki diğer inverterlerin birim kimlikleri; virgülle, en çok 32. Her cihaz ayrı örneklenir; saatlik toplam cihazların toplamıdır.">Ek cihazlar (birim kimlikleri)
                    <Girdi placeholder="2, 3, 4" value={vyb.cihazlar} onChange={(e) => setVyb({ ...vyb, cihazlar: e.target.value.replace(/[^0-9,;\s]/g, "") })} /></Alan>}   {/* v2.558 (V3) */}
                  <Alan className="g2" title="Cihazın yanıt süresi sınırı; varsayılan 5 sn. Bazı kayıt cihazları (ör. Fronius Datamanager) 10 sn ve üstünü önerir."><span>Zaman aşımı (isteğe bağlı) <span className="ui-birim">[sn]</span></span>
                    <Girdi inputMode="numeric" placeholder="5" value={vyb.zaman} onChange={(e) => setVyb({ ...vyb, zaman: e.target.value.replace(/[^0-9]/g, "") })} /></Alan>   {/* v2.549 (D3) */}
                </>}
                {vyf.tur === "inverter_bulut_api" && vy.bulut && <>   {/* v2.547: bulut sağlayıcısı + kimlik — kimlik yalnız sınama isteğinde gider, kaydedilmez */}
                  <Alan className="g4">Bulut sağlayıcısı
                    <Acilir value={sg ? vyf.saglayici : "diger"} aria-label="Bulut sağlayıcısı"
                      secenekler={[...vy.bulut.saglayicilar.map((x) => ({ deger: x.kod, etiket: `${x.ad}${x.durum === "kapandi" ? " — devre dışı" : ""}`, pasif: x.durum === "kapandi" })), { deger: "diger", etiket: "Diğer (bağlantı yok)" }]}   // v2.548 H1: kapanan API seçilemez
                      onChange={(deger) => { const kod = deger === "diger" ? "" : deger; setVyf({ ...vyf, saglayici: kod }); setBulutKimlik({}); setBkDegistir(false); const yeni = vy.bulut?.saglayicilar.find((x) => x.kod === kod); setBulutBolge(yeni?.varsayilan_bolge ?? yeni?.bolgeler?.[0] ?? "intl"); }} /></Alan>
                  {sg && sg.durum !== "kapandi" && (() => {   // v2.562: kimlik alanları ve bölgeler sağlayıcı sicilinden
                    const bolgeler = sg.bolgeler && sg.bolgeler.length ? sg.bolgeler : (sg.kod === "fusionsolar" ? vy.bulut.bolgeler : []);
                    const gizli = !bkDegistir && kimlikKayitli;
                    const hd = vy.bulut.hesap_durumu && vy.bulut.hesap_durumu.saglayici === sg.kod ? vy.bulut.hesap_durumu : null;
                    return <>
                      {!gizli && bolgeler.length > 0 && <Alan className="g2">Bölge sunucusu
                        <Acilir value={bolgeler.includes(bulutBolge) ? bulutBolge : (sg.varsayilan_bolge ?? bolgeler[0])} aria-label="Bulut bölgesi" secenekler={bolgeler.map((b) => ({ deger: b, etiket: b }))} onChange={setBulutBolge} /></Alan>}
                      {!gizli && sg.elle_giris !== false && !(sg.oauth && bk?.oauth?.uygulamalar?.[sg.kod]?.yapilandirildi) && sg.kimlik_alanlari.map((a) => <Alan key={a} className="g3" title={`${sg.kimlik_etiketleri?.[a] ?? a}: sınamada gönderilir, yalnız aşağıdaki onayla şifreli saklanır`}>{sg.kimlik_etiketleri?.[a] ?? a}
                        <Girdi type={(sg.gizli_alanlar ?? []).includes(a) ? "password" : "text"} autoComplete={(sg.gizli_alanlar ?? []).includes(a) ? "new-password" : "off"} value={bulutKimlik[a] ?? ""} onChange={(e) => setBulutKimlik({ ...bulutKimlik, [a]: e.target.value })} /></Alan>)}
                      <p className="ui-ipucu g6">{buyukBas(hd?.etiket ?? sg.durum_etiketi ?? "")}.{gizli ? "" : ` ${sg.not}`}</p>   {/* 10.11 inceleme II: çekiş başarılıysa hesabın kendi durumu; kimlik kayıtlıyken «kimlik nasıl alınır» notu gizli */}
                    </>;
                  })()}
                  {sg && sg.durum === "kapandi" && <p className="ui-ipucu g6">{buyukBas(sg.durum_etiketi ?? "")}. {sg.not}</p>}   {/* v2.548 H1: kapanan sağlayıcı — kimlik alanı yok */}
                </>}
                {vyf.tur === "modbus_sunspec" && vyb.profil !== "sunspec" && (() => { const pr = vy.profiller?.find((x) => x.kod === vyb.profil); return pr ? <p className="ui-ipucu g6">{pr.aciklama} Belge: {pr.belge}. Ölçüm sınırı: {pr.sinir === "plant_gross_ac" ? "santral toplamı" : "inverter çıkışı"}. {pr.dogrulama}.</p> : null; })()}
                {baglanti && <OnayKutusu className="g6" title="Tesis sahibi olarak PVQuant'ın bu kaynaktan yalnızca veri okumasını onaylıyorum; yazma ya da kumanda yok" checked={vyf.onay} onChange={(e) => setVyf({ ...vyf, onay: e.target.checked, cekis: e.target.checked ? vyf.cekis : false })}> yalnızca veri okunmasını onaylıyorum</OnayKutusu>}
                {vyf.tur === "iec104" && vyf.onay && <label className="ui-onay g6" title="İkinci bir istemcinin STARTDT'si bazı istasyonlarda mevcut SCADA oturumunu düşürebilir. Bu kutu işaretli değilken sınama yalnız TCP bağlantısı açar; işaretliyse STARTDT gönderilir (komut ve veri okuma yine yok).">   {/* v2.548 H2 */}
                  <input type="checkbox" checked={vyf.startdt} onChange={(e) => setVyf({ ...vyf, startdt: e.target.checked })} /> istasyonda PVQuant için ayrı istemci yuvası tanımlandı; STARTDT gönderilmesini onaylıyorum</label>}
                {((vyf.tur === "modbus_sunspec" && vyf.onay) || (vyf.tur === "iec104" && vyf.onay && vyf.startdt)) && <label className="ui-onay g6" title={vyf.tur === "iec104" ? "İstasyona düzenli aralıkla genel sorgulama gönderilir (yalnız tip 100), nokta tablosuyla eşlenen alanlar örnek olarak saklanır; tam saatler üretim serisine yazılır. Nokta tablosu yüklü değilse çekiş açılmaz." : "Cihazdan düzenli aralıkla (veri aralığı, varsayılan 15 dk) yalnız okuma örnekleri alınır ve tamamlanan saatler üretim serisine yazılır; var olan dosya/EPİAŞ saatleri korunur. Bağlantı sınaması bunu başlatmaz."}>   {/* v2.546 (P4b-2), v2.554 (S4) */}
                  <input type="checkbox" checked={vyf.cekis} onChange={(e) => setVyf({ ...vyf, cekis: e.target.checked })} /> düzenli veri çekişini başlat{vyf.tur === "iec104" && !(vy.beyan?.nokta_tablosu?.length) ? <span className="ui-ipucu"> (önce nokta tablosu yükleyin)</span> : null}</label>}
                {vyf.tur === "iec104" && vy.beyan?.tur === "iec104" && <Alan className="g6" title="CSV: ioa, alan, carpan[, ad][, tip]. Alanlar: guc_w, enerji_wh, dc_guc_w, durum_kodu, isinim_wm2, sicaklik_c, frekans_hz. Üretici dışa aktarımı önce bu kolonlara indirgenir.">Nokta tablosu (CSV)
                  <Girdi className="dosya" type="file" accept=".csv,text/csv" onChange={(e) => vyNoktaYukle(e.target.files?.[0] ?? null)} />
                  <span className="ui-ipucu">{noktaMesaj ?? (vy.beyan?.nokta_tablosu?.length ? `${sayiTr(vy.beyan.nokta_tablosu.length)} IOA yüklü` : "yüklü değil")}</span></Alan>}   {/* v2.554 (S4) */}
                {vyf.tur === "inverter_bulut_api" && sg && sg.durum !== "kapandi" && vy.beyan?.tur === "inverter_bulut_api" && vy.beyan.salt_okuma_onayi && bk && !bkDegistir && kimlikKayitli && <div className="vs-satir g6">{bkDurumSatiri}</div>}   {/* 10.11 inceleme II: kimlik kayıtlı — alanlar kapalı; son işlem mesajı görünür kalır */}
                {vyf.tur === "inverter_bulut_api" && sg && sg.durum !== "kapandi" && vy.beyan?.tur === "inverter_bulut_api" && vy.beyan.salt_okuma_onayi && bk && (bkDegistir || !kimlikKayitli) && <>   {/* v2.556 (K1): şifreli saklama onayı + sına ve kaydet */}
                  <OnayKutusu className="g6" title={!bk.kasa.var ? "Bu kurulumda şifreli saklama anahtarı tanımlı değil; yalnız sınama yapılabilir" : "Kimlik bilgisi sunucuda şifreli saklanır (kayıt başına veri anahtarı; ana anahtar veritabanının dışında), yalnız düzenli çekişte çözülür, bu ekranda ve denetim izinde görünmez; dilediğiniz an silebilirsiniz"} checked={bkOnay} disabled={!bk.kasa.var} onChange={(e) => setBkOnay(e.target.checked)}> {bk.onay_metinleri.sifreli_saklama}</OnayKutusu>
                  {!bk.kasa.var && <p className="ui-ipucu g6">Şifreli saklama bu kurulumda kapalı (ana anahtar tanımlı değil); kimlik kaydedilemez, yalnız sınanabilir.</p>}
                  {bkSonuc && bkSonuc !== "bekliyor" && bkSonuc.santraller && bkSonuc.santraller.length > 1 && <Alan className="g4" title="Hesapta birden çok santral var; bu PVQuant santralına karşılık geleni seçin">Sağlayıcıdaki santral
                    <Acilir value={bkSantral} aria-label="Sağlayıcıdaki santral" onChange={setBkSantral}
                      secenekler={[{ deger: "", etiket: "seçin" }, ...bkSonuc.santraller.map((x) => ({ deger: x.kimlik, etiket: `${x.ad ?? x.kimlik}${x.kapasite_kwp ? ` · ${sayiTr(x.kapasite_kwp)} kWp` : ""}` }))]} /></Alan>}
                  {(() => { const uyg = sg.oauth ? bk.oauth?.uygulamalar?.[sg.kod] : undefined; const oauthAcik = !!(sg.oauth && uyg?.yapilandirildi); return <>   {/* v2.564: sahip onayı yolu — platform uygulaması yapılandırılmışsa elle kimlik yerine sağlayıcı sayfasında onay */}
                    {sg.oauth && !oauthAcik && <p className="ui-ipucu g6">Sahip onayı yolu bu kurulumda kapalı: platform uygulaması tanımlı değil.{sg.elle_giris !== false ? " Kimlik bilgisi elle girilebilir." : " Bu bağlantı yalnız sahip onayıyla kurulur."}</p>}
                    <div className="vs-satir g6">
                      {oauthAcik ? <Dugme disabled={bkOAuth === "yönlendiriliyor…" || !bkOnay || !bk.kasa.var} title="Sağlayıcının kendi sayfasına gidersiniz ve PVQuant'a yalnızca okuma yetkisi verirsiniz; dönen belirteçler sunucuda şifreli saklanır. Bağlantı 15 dakika geçerlidir ve bir kez kullanılır." onClick={() => bkOAuthBaslat(sg.kod)}>{bkOAuth === "yönlendiriliyor…" ? "Yönlendiriliyor…" : "Sahip onayına git (sağlayıcı sayfası)"}</Dugme>
                      : sg.elle_giris === false ? null : <Dugme disabled={bkSonuc === "bekliyor" || !bkOnay || !bk.kasa.var || !sg.kimlik_alanlari.every((a) => bulutKimlik[a])} title="Girilen kimlikle giriş yapılır ve santral listesi okunur; sınama geçerse kimlik şifreli kaydedilir. Düzenli çekiş ayrı adımla açılır." onClick={bkKaydet}>{bkSonuc === "bekliyor" ? "Sınanıyor…" : "Sına ve şifreli kaydet"}</Dugme>}
                      {bkDurumSatiri}
                    </div>
                  </>; })()}
                </>}
              </div>
              {(() => {
                const dg = hedefDugmeleri({ vy, vyf, vyb, sinaniyor: sinama === "bekliyor", kimlikDolu: (sg?.kimlik_alanlari ?? []).every((a) => bulutKimlik[a]), kimlikKayitli, kimlikDegistir: bkDegistir });
                return (
                  <div className="vs-dugme-sira vs-eylem">
                    <Dugme ana disabled={dg.kaydet.pasif} title={dg.kaydet.ipucu || undefined} onClick={() => vyKaydet(false)}>Ayarları kaydet</Dugme>
                    <Dugme disabled={dg.sina.pasif} title={dg.sina.ipucu} onClick={dg.sina.eylem === "bulut" ? vyBulutSina : vySina}>{dg.sina.etiket}</Dugme>
                    {dg.kaldir.gorunur && <Dugme onClick={() => (vy.beyan ? vyKaydet(true) : setVyf({ ...HEDEF_FORMU_BOS }))}>Seçimi kaldır</Dugme>}
                    {vyMesaj && <span className={`ui-durum${vyMesaj.startsWith("Kaydedildi") ? "" : " hata"}`} role="status">{vyMesaj}</span>}
                  </div>);
              })()}
              {vy.beyan?.tur === "inverter_bulut_api" && bk && bk.kayitlar.length > 0 && (   /* v2.556/v2.557 (K1/K2): kayıtlı kimlik, çekiş, birim doğrulama, ham saatler */
                <div className="vs-kimlikler">
                  {bk.kayitlar.map((k) => (
                    <div key={k.saglayici} className="vs-satir">
                      <Rozet ton="ok">kimlik şifreli kayıtlı</Rozet>
                      <span>{k.saglayici_adi} · hesap {k.etiket}{k.bolge ? ` · ${k.bolge}` : ""}{k.dis_kimlik ? ` · sağlayıcı santralı ${k.dis_kimlik}` : ""}</span>
                      {!k.dis_kimlik && <Alan title="Sahip onayı birden çok santral kapsıyor; bu PVQuant santralına karşılık geleni seçin. Seçilmeden çekiş yapılmaz.">Sağlayıcıdaki santral   {/* v2.564: ertelenmiş seçim */}
                        <Acilir value="" aria-label="Sağlayıcıdaki santral (seçim bekliyor)" onChange={(deger) => { if (deger) bkSantralSec(k.saglayici, deger); }}
                          secenekler={[{ deger: "", etiket: "seçin" }, ...(bk.oauth?.son?.saglayici === k.saglayici ? bk.oauth.son.santraller : []).map((x) => ({ deger: x.kimlik, etiket: `${x.ad ?? x.kimlik}${x.kapasite_kwp ? ` · ${sayiTr(x.kapasite_kwp)} kWp` : ""}` }))]} /></Alan>}
                      <Rozet ton={k.son_durum === "ok" ? "ok" : k.son_durum ? "uyari" : undefined} title={k.son_hata ?? undefined}>{k.son_durum ? `${k.son_durum_etiketi}${k.son_cekis ? ` · ${anKisa(k.son_cekis)}` : ""}` : k.cekis_acik ? "çekiş açık, ilk tur bekleniyor" : "düzenli çekiş kapalı"}</Rozet>
                      <span className="ui-ipucu">bugün {sayiTr(k.kota_sayac)}/{sayiTr(bk.saglayici_alanlari?.[k.saglayici]?.gunluk_tavan ?? bk.gunluk_tavan)} çağrı</span>
                      <Dugme kucuk title="Saatte bir çağrı; aynı hesaptaki santrallar tek çağrıda; yerel 01:00'de dünkü saatler tamamlanır" onClick={() => bkAyarla(k.saglayici, { cekis_acik: !k.cekis_acik })}>{k.cekis_acik ? "Düzenli çekişi durdur" : "Düzenli çekişi başlat"}</Dugme>
                      <OnayKutusu title={k.birim_kanit?.belge_uyumlu ? `${k.birim_kanit.metin} ${bk.saglayici_alanlari?.[k.saglayici]?.birim_notu ?? bk.birim_notu}` : (k.birim_kanit?.metin ?? "Önce portalın saatlik dışa aktarımını yükleyip birim kıyası yapın; kanıt olmadan işaretlenemez")} checked={k.birim_dogrulandi} disabled={!k.birim_dogrulandi && !k.birim_kanit?.belge_uyumlu} onChange={(e) => bkAyarla(k.saglayici, { birim_dogrulandi: e.target.checked })}> birim doğrulandı (saatler kaynak kıyasına yazılsın)</OnayKutusu>   {/* v2.565: yalnız kanıtla */}
                      {k.saglayici === vyf.saglayici && <Dugme kucuk aria-expanded={bkDegistir} title="Yeni kimlik bilgisini girip sınar ve kaydedersiniz. Kayıtlı kimlik, yenisi kaydedilene kadar kullanılmaya devam eder." onClick={() => { setBkDegistir(!bkDegistir); setBulutKimlik({}); setBkOnay(false); }}>{bkDegistir ? "Değiştirmekten vazgeç" : "Kimliği değiştir"}</Dugme>}   {/* 10.11 inceleme II */}
                      <Dugme kucuk onClick={() => bkSil(k.saglayici)}>Kimliği sil</Dugme>
                      <Alan title="Sağlayıcı portalının kendi saatlik üretim dışa aktarımı (CSV: zaman, kwh; yalnız tam saatler). Çekilen ham saatlerle aynı saatlerde birim/anlam kıyası yapılır; dosya saklanmaz, yalnız özet kalır.">Portal dışa aktarımıyla birim kıyası (CSV)
                        <Girdi className="dosya" type="file" accept=".csv,text/csv" disabled={!k.son_cekis && !bk.ham_son.some((x) => x.saglayici === k.saglayici)} onChange={(e) => { bkKiyas(k.saglayici, e.target.files?.[0] ?? null); e.target.value = ""; }} /></Alan>
                      {!k.son_cekis && !bk.ham_son.some((x) => x.saglayici === k.saglayici) && <span className="ui-ipucu">Kıyas için önce düzenli çekişi başlatın; ham saat çekilmeden kıyas yapılamaz.</span>}
                      {bkKiyasMesaj && bkKiyasMesaj.sg === k.saglayici && <span className={`ui-durum${bkKiyasMesaj.metin.startsWith("kıyas") ? " notr" : " hata"}`}>{bkKiyasMesaj.metin}</span>}
                      {k.birim_kanit && <div className="vs-tam">
                        <p className="ui-ipucu"><Rozet ton={k.birim_kanit.belge_uyumlu ? "ok" : k.birim_kanit.sonuc === "yetersiz" ? undefined : "uyari"}>{k.birim_kanit.belge_uyumlu ? "belge yorumu uyumlu" : k.birim_kanit.sonuc === "yetersiz" ? "kıyas için yetersiz saat" : k.birim_kanit.sonuc === "belgeyle_celisiyor" ? "belge yorumuyla çelişiyor" : "uyumsuz"}</Rozet>
                          {" "}{k.birim_kanit.metin}{k.birim_kanit.zaman ? ` (${anKisa(k.birim_kanit.zaman)}${k.birim_kanit.dosya ? `, ${k.birim_kanit.dosya}` : ""})` : ""}</p>
                        {k.birim_kanit.alanlar.length > 0 && <div className="ui-kaydir"><Tablo>
                          <thead><tr><th>Alan</th><th>En iyi yorum</th><th className="sayi">Ortak saat</th><th className="sayi">Üretimli saat</th><th className="sayi">Toleransta</th><th>Sonuç</th></tr></thead>
                          <tbody>{k.birim_kanit.alanlar.map((a) => <tr key={a.alan}><td>{a.etiket ?? a.alan}</td><td>{a.hipotez_etiketi}</td><td className="sayi">{sayiTr(a.n_ortak)}</td><td className="sayi">{a.n_uretimli == null ? "—" : sayiTr(a.n_uretimli)}</td><td className="sayi" title={a.sonuc === "yetersiz" ? "Üretimli saat sayısı karar için yetersiz; oran gösterilmez" : undefined}>{a.oran == null || a.sonuc === "yetersiz" ? "—" : yuzdeTr(a.oran * 100, 1)}</td><td>{a.sonuc === "uyumlu" ? "uyumlu" : a.sonuc === "yetersiz" ? "yetersiz" : "uyumsuz"}</td></tr>)}</tbody>
                        </Tablo></div>}
                      </div>}
                    </div>))}
                  {bk.ham_son.length > 0 ? (() => {
                    const sgk = bk.ham_son[0].saglayici; const al = bk.saglayici_alanlari?.[sgk]?.alanlar ?? bk.alanlar; const sut = Object.keys(al).filter((a) => a !== "enerji_kwh_belge").slice(0, 3);
                    return (
                      <div>
                        <TabloEtiketi no={`${no}.2`} ad="Son çekilen ham saatler" />
                        <div className="ui-kaydir"><Tablo>
                          <thead><tr><th>Saat <span className="ui-birim">[UTC]</span></th>{sut.map((a) => <th key={a} className="sayi">{al[a]?.etiket ?? a}{al[a] ? <span className="ui-birim"> [{al[a].birim}]</span> : null}</th>)}<th className="sayi">Belgeye göre <span className="ui-birim">[kWh]</span></th><th>Alındı</th></tr></thead>
                          <tbody>{bk.ham_son.slice(0, 8).map((x) => <tr key={x.ts_utc}><td>{utcKisa(x.ts_utc)}</td>{sut.map((a) => <td key={a} className="sayi">{x.alanlar[a] == null ? "—" : typeof x.alanlar[a] === "number" ? sayiTr(x.alanlar[a] as number, a === "radiation_intensity" ? 2 : 1) : String(x.alanlar[a])}</td>)}<td className="sayi">{typeof x.alanlar.enerji_kwh_belge === "number" ? sayiTr(x.alanlar.enerji_kwh_belge, 1) : "—"}</td><td>{anKisa(x.alinma)}</td></tr>)}</tbody>
                        </Tablo></div>
                        <p className="ui-dipnot">{bk.saglayici_alanlari?.[sgk]?.birim_notu ?? bk.birim_notu}</p>
                      </div>);
                  })() : <p className="ui-ipucu">Henüz saatlik veri çekilmedi. {bk.not}</p>}
                </div>)}
              {vy.asamalar && vy.asamalar.length > 0 && (   /* 08.11 inceleme (faz 3): aşamalar ayrı — seçildi ≠ ayar ≠ sınama ≠ veri akışı */
                <div className="ui-rozetler vs-asamalar">
                  {vy.asamalar.map((a) => <Rozet key={a.kod} ton={a.tamam ? "ok" : undefined} title={a.zaman ? `${a.etiket} · ${gunKisa(a.zaman)}` : a.etiket}>{a.tamam ? "✓ " : "○ "}{a.etiket}</Rozet>)}
                </div>)}
              {!sinama && vy.beyan?.son_sinama && (
                <p className="ui-ipucu vs-sinama">Son bağlantı sınaması {gunKisa(vy.beyan.son_sinama.zaman)}: {vy.beyan.son_sinama.durum === "ok" ? `${(vy.beyan.son_sinama.ozet as { yontem?: string } | null | undefined)?.yontem === "tcp" ? "TCP bağlantısı açıldı" : "başarılı"} — ${(vy.beyan.son_sinama.ozet as { uretici?: string | null; model?: string | null; santral_sayisi?: number; startdt_con?: boolean } | null | undefined)?.santral_sayisi != null ? `${sayiTr((vy.beyan.son_sinama.ozet as { santral_sayisi: number }).santral_sayisi)} santral okundu` : (vy.beyan.son_sinama.ozet as { yontem?: string } | null | undefined)?.yontem === "tcp" ? "TCP bağlantısı kuruldu (STARTDT gönderilmedi)" : (vy.beyan.son_sinama.ozet as { startdt_con?: boolean | null } | null | undefined)?.startdt_con ? "IEC 104 STARTDT onayı" : `${(vy.beyan.son_sinama.ozet as { uretici?: string | null } | null | undefined)?.uretici ?? ""} ${(vy.beyan.son_sinama.ozet as { model?: string | null } | null | undefined)?.model ?? ""}`}`.trim() : `${SINAMA_ETIKET[vy.beyan.son_sinama.durum] ?? vy.beyan.son_sinama.durum}${vy.beyan.son_sinama.aciklama ? ` — ${vy.beyan.son_sinama.aciklama}` : ""}`}. Sınama {vy.beyan.tur === "inverter_bulut_api" ? "hesaba" : "cihaza"} erişildiğini gösterir; düzenli veri çekişini kendiliğinden başlatmaz.</p>)}
              {sinama && sinama !== "bekliyor" && (
                <p className="vs-sinama">
                  <Rozet ton={sinama.durum === "ok" && sinama.ozet?.yontem === "tcp" ? undefined : sinama.durum === "ok" ? "ok" : sinama.durum === "kismi" ? undefined : "uyari"}>{sinama.durum === "ok" && sinama.ozet?.yontem === "tcp" ? "TCP bağlantısı açıldı" : SINAMA_ETIKET[sinama.durum] ?? sinama.durum}</Rozet>{" "}
                  {sinama.durum === "ok" && sinama.ozet && sinama.ozet.santral_sayisi != null ? <>{sayiTr(sinama.ozet.santral_sayisi)} santral okundu{sinama.ozet.ilk_santral ? ` · ilk: ${sinama.ozet.ilk_santral}` : ""}{sinama.ozet.ilk_kapasite_kwp != null ? ` (${sayiTr(sinama.ozet.ilk_kapasite_kwp, 0)} kWp)` : ""}{sinama.ozet.saat_dilimi ? ` · saat dilimi ${sinama.ozet.saat_dilimi}` : ""}</>
                    : sinama.durum === "ok" && sinama.ozet && sinama.ozet.yontem === "tcp" ? <>TCP bağlantısı kuruldu; STARTDT gönderilmedi, istasyonun 104 konuştuğu kanıtlanmadı{sinama.hedef?.ag ? <span className="ui-ipucu"> · {sinama.hedef.ag}</span> : null}</>   /* v2.548 H2 */
                    : sinama.ozet && sinama.ozet.yontem === "gi" ? <>genel sorgulama: {sayiTr(sinama.ozet.nokta_sayisi ?? 0)} nokta, {sayiTr(sinama.ozet.eslesen ?? 0)} alan eşlendi{sinama.ozet.guc_kw != null ? ` · güç ${sayiTr(sinama.ozet.guc_kw, 1)} kW` : ""}{sinama.ozet.enerji_mwh != null ? ` · sayaç ${sayiTr(sinama.ozet.enerji_mwh, 1)} MWh` : ""}{sinama.ozet.gelmeyen_ioa?.length ? ` · gelmeyen IOA: ${sinama.ozet.gelmeyen_ioa.slice(0, 5).join(", ")}` : ""}{sinama.hedef?.ag ? <span className="ui-ipucu"> · {sinama.hedef.ag}</span> : null}</>   /* v2.554 (S4) */
                    : sinama.durum === "ok" && sinama.ozet && sinama.ozet.startdt_con ? <>istasyon IEC 104 konuşuyor (STARTDT onayı alındı){sinama.hedef?.ag ? <span className="ui-ipucu"> · {sinama.hedef.ag}</span> : null}</>
                    : sinama.durum === "ok" && sinama.ozet ? <>{sinama.ozet.uretici ?? "—"} {sinama.ozet.model ?? ""}{sinama.ozet.seri_no ? ` · seri ${sinama.ozet.seri_no}` : ""} · {sinama.ozet.guc_kw != null ? `anlık ${sayiTr(sinama.ozet.guc_kw, 1)} kW` : "güç okunamadı"}{sinama.ozet.enerji_mwh != null ? ` · sayaç ${sayiTr(sinama.ozet.enerji_mwh, 1)} MWh` : ""} · durum {sinama.ozet.durum ?? "—"}{sinama.ozet.olaylar?.length ? ` · olay: ${sinama.ozet.olaylar.join(", ")}` : ""}{sinama.ozet.profil ? ` · harita ${sinama.ozet.profil}` : ""}{sinama.ozet.enerji_yolu === "yok" ? " · kümülatif enerji yok (entegrasyon)" : ""}{sinama.hedef?.ag ? <span className="ui-ipucu"> · {sinama.hedef.ag}</span> : null}</> : <span className="ui-ipucu">{sinama.aciklama}</span>}
                  {sinama.not && <span className="ui-ipucu"> · {sinama.not}</span>}
                </p>)}
              {vyf.tur === "inverter_bulut_api" && vy.bulut && !sg && (
                <p className="ui-ipucu vs-sinama">Bu sağlayıcı için bağlantı yok: {vy.bulut.diger_etiketi ?? "kaydederseniz yalnız santral ayarına ve denetim izine yazılır; talep listesi ya da bildirim yoktur"}. Desteklenen sağlayıcılar (hiçbiri gerçek hesapla henüz doğrulanmadı): {vy.bulut.saglayicilar.filter((x) => x.durum !== "kapandi").map((x) => x.ad).join(", ")}. Devre dışı: {vy.bulut.saglayicilar.filter((x) => x.durum === "kapandi").map((x) => x.ad).join(", ") || "—"}. {vy.bulut.henuz_yok_etiketi ?? "Planlanan"}: {vy.bulut.henuz_yok.join(", ")}.</p>)}
            </fieldset>
            <div className="vs-yigin">
              <div>
                <div className="ui-bolum-ad">Bağlantı gereksinimleri</div>
                <div className="vs-rehber" aria-live="polite">
                  {h ? (() => { const y = h.yetenekler; const durum = yolDurumu(vy, h); return <>
                    <h4>{h.etiket}</h4>
                    <div className="ui-rozetler">
                      <Rozet sar ton={durum.ok ? "ok" : undefined}>{durum.etiket}</Rozet><Rozet>{h.tur_etiketi}</Rozet>
                      {y && <>   {/* yetenek matrisi: sınama türü, veri okuma, düzenli çekiş, doğrulama — kod ne yapıyorsa o */}
                        <Rozet sar>{y.sinama_etiketi}</Rozet>
                        <Rozet ton={y.veri_okuma ? "ok" : undefined}>{y.veri_okuma ? "veri okuma var" : "veri okuma yok"}</Rozet>
                        <Rozet ton={y.duzenli_cekis ? "ok" : undefined}>{y.duzenli_cekis ? "düzenli çekiş var" : "düzenli çekiş yok"}</Rozet>
                        {h.tur === "inverter_bulut_api" && vy.bulut?.hesap_durumu ? <Rozet sar ton={vy.bulut.hesap_durumu.birim_dogrulandi ? "ok" : undefined}>{vy.bulut.hesap_durumu.etiket}</Rozet>   /* 10.11 inceleme II: bu hesabın durumu, tür etiketinin yerine */
                        : <Rozet sar ton={y.dogrulama === "canli" ? "ok" : y.dogrulama === "sahte" ? "uyari" : undefined}>{y.dogrulama_etiketi}</Rozet>}
                      </>}
                    </div>
                    <div className="ui-ipucu">{h.durum === "mevcut" ? "Bu kaynak uygulamada çalışır; gerekenler:" : "Bağlantı için sizden istenecekler:"}</div>
                    <ul>{h.gerekenler.map((g, i) => <li key={i}>{g}</li>)}</ul>
                    {y?.yapilandirma && <p className="vs-yap">Yapılandırma: {y.yapilandirma}. {tekilNot(vy.not, y.ozet)}</p>}
                  </>; })() : <p className="ui-ipucu">Bir hedef seçin: yalnız o kaynağın gereksinimleri burada görünür.</p>}
                </div>
              </div>
            </div>
          </div>
          <div className="ui-govde vs-alt">
            <details className="ui-cekmece">
              <summary><OkSimgesi />Tüm protokol kuralları</summary>
              {(() => { const kural = protokolKurallari(vy.not, vy.bulut?.saglayicilar.find((x) => x.durum === "kapandi" && x.kod.startsWith("solaredge"))?.not); return (
              <div className="ui-cekmece-ic vs-kurallar">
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
      {!vy && <div className="ui-govde">{!vy && (vyDurum === "bekliyor" ? <YerTutucu yukseklik={120} /> : <p className="soluk" style={{ margin: 0 }} role="status">Veri kaynağı bilgisi şu anda alınamadı.</p>)}</div>}   {/* G1-C (B5-2): yükleniyor ≠ hata */}
    </Kart>);
}

// ---------------------------------------------------------------- Kart 2: kaynak kıyası ve cihaz durumu
function KiyasKarti({ no, vurgu, p }: { no: number; vurgu: boolean; p: VeriSahaOzellik }) {
  const { golge, adaylar, golgeSinirEtkin, setGolgeSinir, beyanSiniri } = p;
  return (
    <Kart id={KART.kiyas} no={no} vurgulu={vurgu} baslik="Kaynak kıyası ve cihaz durumu"
      bilgi={<Bilgi etiket="Kıyasın kapsamı" baslik="Kıyasın kapsamı"><p>Canlı okumalardan türetilen saatlerin üretim serisiyle yan yana görünümü; cihaz durumundan olay adayları. Tahmin ve doğruluk bu görünümü kullanmaz.</p>{golge && <p>{golge.not}</p>}</Bilgi>}
      sag={<Alan className="yatay">Ölçüm sınırı
        <Acilir value={golgeSinirEtkin} aria-label="Kaynak kıyası ölçüm sınırı" onChange={setGolgeSinir} secenekler={SINIR_SECENEKLERI} style={{ width: 190 }} className="kisa" /></Alan>}>   {/* v2.641 (02A-B10): eskiden hep inverter_ac; IEC 104 kullanıcısı boş tablo görüyordu */}
      <div className="ui-govde">
        {!golge ? <YerTutucu yukseklik={64} />
        : golge.saatler.length === 0 && !(adaylar && adaylar.adaylar.length > 0) ? <>
          <p className="vs-bos-satir">Son 7 günde «{golge.sinir_etiketi}» sınırında canlı okumadan türetilmiş saat yok{golge.sinir !== beyanSiniri ? "; beyan edilen sınır farklı, seçimi kontrol edin" : ""}. Modbus / SunSpec ya da IEC 104 çekişi açıldığında saatler burada üretim serisiyle karşılaştırılır.</p>
          {golge.uyari ? <p className="ui-dipnot"><Rozet ton="uyari" sar>{golge.uyari}</Rozet></p> : null}
        </> : (
          <div className="vs-yigin">
            <div className="vs-olcutler">
              <div className="vs-olcut"><b>{sayiTr(golge.ozet.n_saat)}</b><span>saat</span></div>
              <div className="vs-olcut"><b>{sayiTr(golge.ozet.n_tam)}</b><span>tam saat ölçümü</span></div>
              <div className={`vs-olcut${golge.ozet.n_kismi ? " dikkat" : ""}`}><b>{sayiTr(golge.ozet.n_kismi)}</b><span>kısmi saat (üretim serisine yazılmadı)</span></div>
              <div className={`vs-olcut${golge.ozet.n_fark_05kwh ? " dikkat" : ""}`}><b>{sayiTr(golge.ozet.n_fark_05kwh)}</b><span>saatte fark &gt; 0,5 kWh</span></div>
            </div>
            {golge.uyari ? <p className="ui-dipnot"><Rozet ton="uyari" sar>{golge.uyari}</Rozet></p> : null}
            {golge.saatler.length === 0 && <p className="ui-ipucu">Son 7 günde «{golge.sinir_etiketi}» sınırında canlı okumadan türetilmiş saat yok{golge.sinir !== beyanSiniri ? "; beyan edilen sınır farklı, seçimi kontrol edin" : ""}.</p>}
            {adaylar ? (
              <div>
                <TabloEtiketi no={`${no}.1`} ad="Cihaz durumundan olay adayları" ek={`son ${sayiTr(adaylar.pencere_saat)} saat · ${sayiTr(adaylar.n_ornek)} örnek`} />
                {adaylar.adaylar.length === 0 ? <p className="ui-ipucu">{adayBosMetni(adaylar.n_ornek)}</p> : (
                  <div className="ui-kaydir"><Tablo>
                    <thead><tr><th>Tür</th><th>Cihaz</th><th>Başlangıç → bitiş <span className="ui-birim">[UTC]</span></th><th className="sayi">Süre <span className="ui-birim">[dk]</span></th><th>Ayrıntı</th><th>Olay kaydı</th></tr></thead>
                    <tbody>{adaylar.adaylar.slice(0, 10).map((a, i) => (
                      <tr key={i}><td><Rozet ton={a.tur === "ariza" ? "uyari" : undefined}>{a.tur_etiketi}</Rozet></td><td>{a.cihaz_id}</td><td>{utcKisa(a.bas)}{a.bit ? ` → ${a.bit.slice(11, 16)}` : " → sürüyor"}</td><td className="sayi">{sayiTr(a.sure_dk, 0)}</td>
                        <td>{[a.tur === "kisit" && a.kisma_yuzde_ort != null ? `kısma ort. ${yuzdeTr(a.kisma_yuzde_ort, 0)} (en çok ${yuzdeTr(a.kisma_yuzde_maks ?? a.kisma_yuzde_ort, 0)})` : "", a.kodlar.join(", ")].filter(Boolean).join(" · ") || "—"}</td>
                        <td>{a.kayitli ? "olay kaydıyla çakışıyor" : "kayıt yok (Olay kaydı sayfasından ekleyebilirsiniz)"}</td></tr>))}</tbody>
                  </Tablo></div>)}
                <p className="ui-dipnot">{adaylar.not}</p>
              </div>) : null}
            {golge.saatler.length > 0 && (
              <details className="ui-cekmece">   {/* G3-C (O-11/U-10): 24 satırlık tablo varsayılan kapalı */}
                <summary><OkSimgesi />Saatlik kıyas tablosu <span className="ui-say">{`son ${sayiTr(Math.min(24, golge.saatler.length))} saat; özet yukarıda`}</span></summary>
                <div className="ui-cekmece-ic">
                  <TabloEtiketi no={`${no}.2`} ad="Saatlik kıyas: seçilen kaynak ve üretim serisi" />
                  <div className="ui-kaydir"><Tablo className="vs-taban-hiza">
                    <thead><tr><th>Saat <span className="ui-birim">[UTC]</span></th><th>Seçilen kaynak</th><th>Nitelik</th><th className="sayi">Enerji <span className="ui-birim">[kWh]</span></th><th className="sayi">Üretim serisi <span className="ui-birim">[kWh]</span></th><th className="sayi">Fark <span className="ui-birim">[kWh]</span></th><th>Neden</th></tr></thead>
                    <tbody>{golge.saatler.slice(-24).reverse().map((x) => (
                      <tr key={x.ts_utc}>
                        <td>{utcKisa(x.ts_utc)}</td>
                        <td>{x.secilen ? `${KAYNAK_ETIKET[x.secilen.kaynak] ?? x.secilen.kaynak}${x.secilen.cihaz_id && x.secilen.cihaz_id !== "santral" ? ` · ${x.secilen.cihaz_id}` : ""}${x.alternatif_sayisi ? ` (+${x.alternatif_sayisi})` : ""}` : "—"}</td>
                        <td>{x.secilen ? <Rozet ton={x.secilen.tamlik === "measured_complete" ? "ok" : "uyari"}>{x.secilen.tamlik_etiketi ?? x.secilen.tamlik}{x.secilen.yontem ? ` · ${x.secilen.yontem}` : ""}{x.secilen.revizyon && x.secilen.revizyon > 1 ? ` · r${x.secilen.revizyon}` : ""}</Rozet> : "—"}</td>
                        <td className="sayi">{x.secilen?.energy_kwh != null ? sayiTr(x.secilen.energy_kwh, 1) : "—"}</td>
                        {/* satırın kendi kaynağı korunur: sayı üst satırda sağa hizalı (ondalıklar alt alta), kaynağı altında küçük ve soluk */}
                        <td className="sayi">{x.mevcut?.energy_kwh != null ? <>{sayiTr(x.mevcut.energy_kwh, 1)}{x.mevcut.kaynak && <span className="vs-seri-kaynak">{KAYNAK_ETIKET[x.mevcut.kaynak] ?? x.mevcut.kaynak}</span>}</> : "—"}</td>
                        <td className="sayi">{x.fark_kwh != null ? sayiTr(x.fark_kwh, 1) : "—"}</td>
                        <td>{x.neden ?? ""}</td>
                      </tr>))}</tbody>
                  </Tablo></div>
                </div>
              </details>)}
          </div>)}
      </div>
    </Kart>);
}

// ---------------------------------------------------------------- Kart 3: pilot hazırlığı — santral bilgileri ve devreye alma
function KunyeKarti({ no, vurgu, p }: { no: number; vurgu: boolean; p: VeriSahaOzellik }) {
  const { pilotHaz, pilotGirdi, setPilotGirdi, pilotOnayDurum, pilotOnayla, tarihliBilgiyeGit, yazabilir } = p;   // YH-033: Kart 3 de izleyicide pasif
  const [acikSatir, setAcikSatir] = useState<string | null>(null);
  const mesgul = pilotOnayDurum === "kaydediliyor…";
  const sayim = pilotHaz ? kunyeSayimi(pilotHaz.kunye.alanlar) : null;
  return (
    <Kart id={KART.kunye} no={no} vurgulu={vurgu} baslik="Santral bilgileri ve onay durumu"
      bilgi={<Bilgi etiket="Onay kuralları ve alan kaynakları" baslik="Onay kuralları ve alan kaynakları" genis>
        <p>Santral bilgilerinin onay durumu ve ölçüm serisinde şüpheli devreye alma / kapasite değişikliği imzası.</p>
        <p>Onay alan bazında ve girilen değere bağlıdır; değer değişirse onay eskir. Yalnız bilgi; veri ve kalibrasyon değişmez.</p>
        <p>{pilotHaz ? `${pilotHaz.kunye.kabul_satiri}. ` : ""}Eksik ve varsayılan alanlar onaylanamaz: önce gerçek değer girilir. AC sınırı ve ölçüm sınırı tarihli santral bilgilerinden gelir.</p>
        {pilotHaz && <dl>
          {Object.entries(pilotHaz.kunye.alanlar).map(([ad, a]) => <div key={ad}><dt>{a.etiket}<span className="k"> · {kunyeKaynagi(a)}</span></dt><dd>{a.not ?? PILOT_DURUM[a.durum]}</dd></div>)}   {/* §63 ek: teknik kaynak hiçbir kullanıcı niteliğinde sunulmaz; yalnız eskiAlanMi mantığında */}
          <div><dt>Devreye alma / kapasite<span className="k"> · ölçüm serisi taraması</span></dt><dd>{pilotHaz.rampa.not ?? "Ölçüm serisinde şüpheli devreye alma rampası ya da kalıcı kapasite basamağı aranır. Yalnız tavsiye: otomatik uygulanmaz."}</dd></div>
        </dl>}
      </Bilgi>}
      sag={<>{pilotOnayDurum && <span className={`ui-durum${/kaydedilemedi/.test(pilotOnayDurum) ? " hata" : mesgul ? " notr" : ""}`} role="status">{pilotOnayDurum}</span>}
        {sayim && <Rozet ton={sayim.onayli === sayim.toplam ? "ok" : undefined}>{sayim.onayli === sayim.toplam ? "santral bilgileri tam ve onaylı" : `${sayim.onayli} / ${sayim.toplam} onaylı · ${sayim.ozet}`}</Rozet>}</>}>
      {pilotHaz === undefined ? <div className="ui-govde"><YerTutucu yukseklik={120} /></div> : pilotHaz == null ? <div className="ui-govde"><p className="kunye-not">Pilot hazırlık bilgisi bu kez okunamadı.</p></div> : (
        <>
          {!yazabilir && <div className="ui-govde"><p className="ui-ipucu">{IZLEYICI_NOTU}</p></div>}
          <div className="ui-kaydir">
            <Tablo className="kart-ici vs-kunye-tablo">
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
                        {a.celiski && a.celiski.length > 0 && <div className="ui-ipucu">Farklı tarih de kayıtlı: {a.celiski.map(tarihTr).join(", ")}</div>}</td>
                      <td><Rozet ton={ton(rozet.ton)} title={PILOT_DURUM[a.durum]}>{rozet.etiket}</Rozet></td>
                      <td><div className="vs-islem">
                        {islem === "duzenle" ? <Dugme kucuk aria-expanded={acik} disabled={!yazabilir} title={yazabilir ? undefined : IZLEYICI_IPUCU} onClick={() => setAcikSatir(acik ? null : ad)}>{a.deger == null ? "Değer gir" : "Düzenle"}</Dugme>
                        : islem === "onayla" ? <Dugme kucuk disabled={mesgul || !yazabilir} title={yazabilir ? undefined : IZLEYICI_IPUCU} onClick={() => pilotOnayla(ad)}>Doğru, onayla</Dugme>
                        : islem === "tarihli" ? <button type="button" className="ui-baglanti" onClick={tarihliBilgiyeGit}>Tarihli santral bilgilerinden gir →</button>
                        : <span className="ui-ipucu">onaylandı</span>}
                      </div></td>
                    </tr>,
                    acik ? (
                      <tr key={`${ad}-duzen`} className="vs-duzen"><td colSpan={4}><div className="vs-duzen-ic">
                        <Alan>{a.etiket}
                          {KUNYE_SECENEK[ad]
                            ? <Acilir value={girdi} aria-label={a.etiket} onChange={(v) => setPilotGirdi({ ...pilotGirdi, [ad]: v })} secenekler={[{ deger: "", etiket: KUNYE_SECENEK[ad].bos }, ...KUNYE_SECENEK[ad].secenekler.map(([deger, etiket]) => ({ deger, etiket }))]} />
                            : <Girdi type="date" value={girdi || (eskiKayit ? String(a.deger) : "")} onChange={(e) => setPilotGirdi({ ...pilotGirdi, [ad]: e.target.value })} />}
                        </Alan>
                        <Dugme ana disabled={mesgul || !(girdi || eskiKayit)} onClick={() => pilotOnayla(ad, girdi || String(a.deger))}>{eskiKayit && !girdi ? "Eski kaydı tarihli bilgiye taşı ve onayla" : "Kaydet ve onayla"}</Dugme>
                        <Dugme onClick={() => setAcikSatir(null)}>Vazgeç</Dugme>
                        {a.not && <span className="vs-duzen-not">{a.not}</span>}
                      </div></td></tr>) : null,
                  ];
                })}
                <tr className="vs-bilgi-satir">
                  <td className="vs-kunye-alan">Devreye alma / kapasite</td>
                  <td><div className="vs-kunye-deger"><span className="k">{pilotHaz.rampa.mesaj ?? (pilotHaz.rampa.durum === "temiz" ? "Şüpheli rampa ya da kapasite basamağı görülmedi" : "—")}</span></div>
                    {pilotHaz.rampa.onerilen_pencere_bas && <div className="ui-ipucu">Önerilen kalibrasyon penceresi başlangıcı: <b>{tarihTr(pilotHaz.rampa.onerilen_pencere_bas)}</b> (tavsiye; otomatik uygulanmaz)</div>}</td>
                  <td>{pilotHaz.rampa.durum === "temiz" ? <Rozet ton="ok">İmza yok</Rozet>
                    : pilotHaz.rampa.durum === "yetersiz_veri" ? <Rozet>Yetersiz veri</Rozet>
                    : pilotHaz.rampa.durum === "hata" ? <Rozet ton="uyari">Okunamadı</Rozet>
                    : <Rozet ton="uyari" sar>{pilotHaz.rampa.durum === "rampa" ? "Şüpheli devreye alma rampası" : "Kapasite basamağı"}{pilotHaz.rampa.guven ? ` · güven ${PILOT_GUVEN[pilotHaz.rampa.guven]}` : ""}</Rozet>}</td>
                  <td><span className="ui-ipucu">tarama sonucu; işlem gerekmez</span></td>
                </tr>
              </tbody>
            </Tablo>
          </div>
        </>)}
    </Kart>);
}

// ---------------------------------------------------------------- Kart 4: sensörler ve kalibrasyon
function SensorKarti({ no, vurgu, p }: { no: number; vurgu: boolean; p: VeriSahaOzellik }) {
  const { yazabilir, sens, sf, setSf, sensMesaj, sensKaydet, vadeGecti } = p;
  return (
    <Kart id={KART.sensor} no={no} vurgulu={vurgu} baslik="Sensörler ve kalibrasyon"
      bilgi={<Bilgi etiket="Sensör beyanı ve IEC 61724-1 notu" baslik="Sensör beyanı">
        <p>Işınım, modül sıcaklığı ve hava sensörlerinin beyanı. Kalibrasyon vadesi son kalibrasyon tarihi ve periyottan türetilir; vadesi geçen sensör için alarm kuralı seçilebilir.</p>
        <p>{sens?.not ?? "IEC 61724-1:2021 izleme sınıfları A ve B. Kalibrasyon periyodu üreticinin ya da izleme sınıfının şartına göre girilir; varsayılan 24 ay beyandır."}</p>
      </Bilgi>}
      sag={<>{vadeGecti && <Rozet ton="uyari">vadesi geçen sensör var</Rozet>}
        {sens ? <Cip>{sayiTr(sens.sensorler.length)} sensör · {sens.isinim.duzlem ? (sens.isinim.duzlem === "poa" ? "düzlem-içi ışınım" : "yatay ışınım") : "ışınım sensörü yok"}</Cip> : null}</>}>
      <fieldset className="rol-alan" disabled={!yazabilir}>
        {sens && sens.sensorler.length > 0 && (
          <div className="ui-kaydir">
            <Tablo className="kart-ici">
              <thead><tr><th>Tür</th><th>Ölçüm</th><th>Marka / model</th><th>Sınıf</th><th>Son kalibrasyon</th><th>Vade</th><th>Durum</th><th><span className="ui-gizli">İşlem</span></th></tr></thead>
              <tbody>{sens.sensorler.map((s, i) => (<tr key={`${s.tur}-${s.olcum}-${i}`}>
                <td>{sens.turler[s.tur] ?? s.tur}</td><td>{sens.olcumler[s.olcum] ?? s.olcum}</td>
                <td>{s.marka_model ?? "—"}{s.seri_no ? <span className="ui-ipucu"> · {s.seri_no}</span> : null}</td>
                <td>{s.sinif ?? "—"}</td>
                <td>{s.kalibrasyon_tarihi ? `${gunKisa(s.kalibrasyon_tarihi)} (${sayiTr(s.kalibrasyon_periyodu_ay ?? 24)} ay)` : "tarih yok"}</td>
                <td>{s.vade ? gunKisa(s.vade) : "—"}</td>
                <td><Rozet ton={s.durum === "gecti" ? "uyari" : s.durum === "uygun" ? "ok" : undefined}>{SENSOR_DURUM[s.durum ?? "tarih_yok"]}{s.kalan_gun != null && s.durum !== "gecti" ? ` (${sayiTr(s.kalan_gun)} gün)` : ""}</Rozet></td>
                <td><Dugme kucuk title="Bu sensörü envanterden kaldır" onClick={() => sensKaydet(sens.sensorler.filter((_, j) => j !== i))}>Kaldır</Dugme></td>
              </tr>))}</tbody>
            </Tablo>
          </div>)}
        {sens && sens.sensorler.length === 0 && <p className="vs-bos">Sensör beyan edilmedi. Performans oranı ve beklenen üretim ölçülen düzlem-içi ışınımı kullanır; ölçümün kaynağını ve kalibrasyonunu aşağıdan beyan edin.</p>}
        <div className="vs-sensor-ekle">   {/* envanter tablosu ile ekleme formu iki ayrı bölge: ince çizgi, alt başlık, kenardan kenara nötr şerit */}
        <div className="vs-alt-baslik">Yeni sensör ekle</div>
        <div className="vs-sensor-form">
          <Alan className="s3">Tür
            <Acilir value={sf.tur} aria-label="Sensör türü" secenekler={Object.entries(sens?.turler ?? SENSOR_TURLERI).map(([deger, etiket]) => ({ deger, etiket }))} onChange={(tur) => setSf({ ...sf, tur, olcum: OLCUM_SECENEKLERI[tur]?.[0] ?? sf.olcum })} /></Alan>
          <Alan className="s3">Ölçüm
            <Acilir value={sf.olcum} aria-label="Sensör ölçümü" secenekler={(OLCUM_SECENEKLERI[sf.tur] ?? Object.keys(OLCUMLER)).map((k) => ({ deger: k, etiket: (sens?.olcumler ?? OLCUMLER)[k] ?? k }))} onChange={(olcum) => setSf({ ...sf, olcum })} /></Alan>
          <Alan className="s3">Marka / model
            <Girdi maxLength={80} placeholder="ör. SMP10" value={sf.marka_model} onChange={(e) => setSf({ ...sf, marka_model: e.target.value })} /></Alan>
          <Alan className="s3">Seri no
            <Girdi maxLength={40} value={sf.seri_no} onChange={(e) => setSf({ ...sf, seri_no: e.target.value })} /></Alan>
          <Alan className="s2" title="IEC 61724-1:2021 izleme sınıfı; 2017 baskısındaki C sınıfı kaldırıldı">Sınıf
            <Acilir value={sf.sinif} aria-label="IEC 61724-1 sınıfı" secenekler={[{ deger: "", etiket: "beyan yok" }, ...(sens?.siniflar ?? ["A", "B"]).map((k) => ({ deger: k, etiket: k }))]} onChange={(sinif) => setSf({ ...sf, sinif })} /></Alan>
          <Alan className="s3">Son kalibrasyon
            <Girdi className={sf.kalibrasyon_tarihi ? undefined : "tarih-bos"} type="date" value={sf.kalibrasyon_tarihi} onChange={(e) => setSf({ ...sf, kalibrasyon_tarihi: e.target.value })} /></Alan>
          <Alan className="s2"><span>Periyot <span className="ui-birim">[ay]</span></span>
            <Girdi inputMode="numeric" maxLength={3} value={sf.periyot} onChange={(e) => setSf({ ...sf, periyot: e.target.value.replace(/[^0-9]/g, "") })} /></Alan>
          <div className="vs-ekle">
            {sensMesaj && <span className={`ui-durum${sensMesaj.startsWith("Kaydedildi") ? "" : " hata"}`} role="status">{sensMesaj}</span>}
            <Dugme ana onClick={() => sensKaydet([...(sens?.sensorler ?? []), { tur: sf.tur, olcum: sf.olcum, marka_model: sf.marka_model || null, seri_no: sf.seri_no || null, sinif: sf.sinif || null,
              kalibrasyon_tarihi: sf.kalibrasyon_tarihi || null, kalibrasyon_periyodu_ay: sf.periyot ? Number(sf.periyot) : 24 }])}>+ Sensör ekle</Dugme>
          </div>
        </div>
        </div>
      </fieldset>
    </Kart>);
}

// ---------------------------------------------------------------- Kart 5: sahaya bağlantı ön şartları ve saha toplayıcısı
function SartSatiri({ k, beyan, setBeyan, pilotKapi }: { k: PilotKapi; beyan: { kod: string; not: string } | null; setBeyan: (b: { kod: string; not: string } | null) => void; pilotKapi: VeriSahaOzellik["pilotKapi"] }) {
  const kod = k.kaynak === "kod", yaziliyor = beyan?.kod === k.kod;
  return (
    <li className="vs-sart">
      {kod ? <Rozet ton="ok" className="vs-sart-isaret">sistem</Rozet>
        : <input type="checkbox" id={`vs-sart-${k.kod}`} checked={k.tamam || yaziliyor} aria-describedby={`vs-sart-${k.kod}-acik`}
            onChange={(e) => { if (e.target.checked) setBeyan({ kod: k.kod, not: "" }); else { setBeyan(null); if (k.tamam) pilotKapi(k.kod, false, null); } }} />}
      {kod ? <span className="vs-sart-ad"><b>{k.kod}</b>{k.ad}</span> : <label className="vs-sart-ad" htmlFor={`vs-sart-${k.kod}`}><b>{k.kod}</b>{k.ad}</label>}
      <Rozet sar ton={kod || k.tamam ? "ok" : undefined}>{kod ? KOD_SARTI_DURUMU : `${k.durum_etiketi}${k.zaman ? ` · ${gunKisa(k.zaman)}` : ""}`}</Rozet>
      <p className="vs-sart-acik" id={`vs-sart-${k.kod}-acik`}>{sartMetni(k)}</p>
      {k.kaynak === "saha" && k.not && <p className="vs-sart-beyan">Beyan notu: {k.not}</p>}   {/* QA İ-2: saha beyan notu görünür (kendi alt satırında); kod şartının teknik notu «denetim izi» kutusunda */}
      {yaziliyor && beyan && (
        <div className="vs-sart-not">
          <Girdi maxLength={300} autoFocus placeholder="Beyan notu (isteğe bağlı): izin belgesi, tarih, kişi" aria-label={`${k.kod} beyan notu`} value={beyan.not} onChange={(e) => setBeyan({ kod: k.kod, not: e.target.value })}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); pilotKapi(k.kod, true, beyan.not.trim() || null); setBeyan(null); } }} />
          <Dugme kucuk ana onClick={() => { pilotKapi(k.kod, true, beyan.not.trim() || null); setBeyan(null); }}>Beyanı kaydet</Dugme>
          <Dugme kucuk onClick={() => setBeyan(null)}>Vazgeç</Dugme>
          <span className="ui-ipucu">Beyan sorumluluğu adlandırır; sahadaki gerçeği kanıtlamaz.</span>
        </div>)}
    </li>);
}

function SahaKarti({ no, vurgu, acik, onAcKapa, p }: { no: number; vurgu: boolean; acik: boolean; onAcKapa: () => void; p: VeriSahaOzellik }) {
  const { yazabilir, pilot, pilotHata, edge, edgeYeni, edgeYeniKapat, refSinirEtkin, setRefSinir, refSaatSonu, setRefSaatSonu, refMesaj, pilotKapi, pilotRef, edgeOlustur, edgeIptal } = p;
  const [beyan, setBeyan] = useState<{ kod: string; not: string } | null>(null);
  const [kopya, setKopya] = useState<string | null>(null);
  const [uzerinde, setUzerinde] = useState(false);
  const baslik = "Sahaya bağlantı ön şartları ve saha veri toplayıcısı";
  if (!pilot) return pilotHata ? (
    <Kart id={KART.saha} no={no} vurgulu={vurgu} baslik={baslik}>
      <div className="ui-govde"><p className="ui-durum hata">Ön şartlar ya da saha veri toplayıcısı okunamadı: {pilotHata}. Sayfayı yenileyin; sürerse destek.</p></div>
    </Kart>) : null;
  const g = sartGruplari(pilot.kapilar); const tamam = g.saha.filter((k) => k.tamam).length;
  const etkin = (edge?.toplayicilar ?? []).filter((t) => t.durum === "etkin").length;
  const r = pilot.referans_sonuc;
  return (
    <Kart id={KART.saha} no={no} vurgulu={vurgu} baslik={baslik} className={acik ? "acik" : "kapali"} etiket={<Rozet>İleri kurulum</Rozet>}
      bilgi={<Bilgi etiket="Ön şartlar nasıl kapanır" baslik="Ön şartlar nasıl kapanır">
        <p>Sahaya bağlanmadan önce tamamlanması gereken ön şartlar, referans dışa aktarımıyla kıyas ve saha veri toplayıcısı kimlikleri. Beyanlar sorumluluğu adlandırır; sahadaki gerçeği kanıtlamaz.</p>
        <p>Saha şartlarını siz tarihli beyanınızla kapatırsınız; işaretlerken beyan notu girilebilir (izin belgesi, tarih, kişi). Kod şartlarını PVQuant kendi sınamalarıyla kapatır; bunlar gerçek cihazda doğrulanmış sayılmaz.</p>
      </Bilgi>}
      sag={<>
        <Cip ton={tamam === g.saha.length && g.saha.length > 0 ? "ok" : undefined}>{tamam} / {g.saha.length} saha ön şartı</Cip>
        <Cip ton={r?.sonuc === "uyumlu" ? "ok" : undefined}>{r ? `referans kıyası: ${r.sonuc}` : "Referans CSV yok"}</Cip>
        <Cip ton={etkin ? "ok" : undefined}>{etkin ? `${etkin} etkin saha veri toplayıcısı` : "Tanımlı saha veri toplayıcısı yok"}</Cip>
        <Dugme kucuk className="vs-ac-kapa" aria-expanded={acik} aria-controls="vs-saha-govde" onClick={onAcKapa}><span>{acik ? "Gizle" : "Kurulumu aç"}</span><OkSimgesi /></Dugme>
      </>}>
      {acik && (
        <div id="vs-saha-govde">
          <div className="ui-govde">
            <div className="vs-ilerleme-satir">
              <span className="vs-ilerleme-yazi">{tamam} / {g.saha.length} saha ön şartı tamamlandı</span>
              <div className={`vs-ilerleme${tamam === g.saha.length && g.saha.length > 0 ? " tam" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={g.saha.length} aria-valuenow={tamam} aria-label="Tamamlanan saha ön şartı"><i style={{ width: `${g.saha.length ? (tamam / g.saha.length) * 100 : 0}%` }} /></div>
              <Rozet sar ton={pilot.sahaya_hazir ? "ok" : "uyari"}>{pilot.sahaya_hazir ? "Ön şartlar tamam: sahaya bağlantı başlatılabilir" : `açık ön şart: ${pilot.p0_acik.join(", ")}`}</Rozet>
            </div>
            <fieldset className="rol-alan" disabled={!yazabilir}>
              <ul className="vs-sartlar">{g.saha.map((k) => <SartSatiri key={k.kod} k={k} beyan={beyan} setBeyan={setBeyan} pilotKapi={pilotKapi} />)}</ul>
            </fieldset>
            <div className="vs-yigin vs-ic-cekmeceler">
              <details className="ui-cekmece">
                <summary><OkSimgesi />Sistem / kod doğrulamaları
                  <Bilgi etiket="Sistem / kod doğrulamalarının denetim izi" baslik="Sistem / kod doğrulamaları: denetim izi">
                    <p>Bu şartları PVQuant kendi yazılım testleriyle kapatır. Bu, gerçek cihazda doğrulamanın yerini tutmaz: şartlar sahadaki cihazla henüz sınanmadı.</p>
                    <dl>{g.kod.map((k) => <div key={k.kod}><dt>{k.kod} · {k.ad}</dt><dd>{[k.aciklama, k.not].filter(Boolean).join(" — ")}</dd></div>)}</dl>
                  </Bilgi>
                  <span className="ui-say">{g.kod.length ? `${g.kod[0].kod}–${g.kod[g.kod.length - 1].kod} · ` : ""}{KOD_SARTI_DURUMU}</span></summary>
                <div className="ui-cekmece-ic"><ul className="vs-sartlar">{g.kod.map((k) => <SartSatiri key={k.kod} k={k} beyan={null} setBeyan={setBeyan} pilotKapi={pilotKapi} />)}</ul></div>
              </details>
              {g.marka.length > 0 && (
                <details className="ui-cekmece">
                  <summary><OkSimgesi />Markaya özgü bağlantılar (isteğe bağlı) <span className="ui-say">{g.marka[0].kod}–{g.marka[g.marka.length - 1].kod} · {g.marka.filter((k) => k.tamam).length}/{g.marka.length} kapalı · ön şart değil</span></summary>
                  <div className="ui-cekmece-ic"><fieldset className="rol-alan" disabled={!yazabilir}><ul className="vs-sartlar">{g.marka.map((k) => <SartSatiri key={k.kod} k={k} beyan={beyan} setBeyan={setBeyan} pilotKapi={pilotKapi} />)}</ul></fieldset></div>
                </details>)}
            </div>
            <p className="ui-dipnot" title={pilot.not}>Sahaya bağlantı, listedeki ön şartlar tamamlanmadan başlatılmaz. Kod şartlarını PVQuant kendi sınamalarıyla, saha şartlarını siz beyanınızla kapatırsınız.</p>   {/* G3-C QA İ-1: sunucunun teknik notu (test adları) yalnız ipucunda */}
          </div>
          <div className="ui-govde vs-iki-esit vs-ileri-alt">
            <div className="vs-alt-panel">
              <div className="vs-alt-bas"><h3>Referans dışa aktarımı (CSV)</h3>
                <Bilgi etiket="Referans kıyası nasıl yapılır" baslik="Referans kıyası">
                  <p>Aynı cihazın, aynı ölçüm sınırında saatlik referans dışa aktarımı (CSV: zaman, kWh). Yalnız kaynak kıyasındaki tam saatler kıyaslanır; ham dosya saklanmaz.</p>
                  <p>Bazı portal dışa aktarımlarında zaman damgası saatin SONUNU gösterir (10:00 satırı 09:00–10:00 üretimidir). «Damga saat sonunu gösteriyor» işaretlenirse damgalar 1 saat geri alınır.</p>
                </Bilgi></div>
              <fieldset className="rol-alan" disabled={!yazabilir}>
                <label className={`vs-birak${uzerinde ? " uzerinde" : ""}`}
                  onDragOver={(e) => { e.preventDefault(); if (yazabilir) setUzerinde(true); }} onDragLeave={() => setUzerinde(false)}
                  onDrop={(e) => { e.preventDefault(); setUzerinde(false); if (yazabilir) pilotRef(e.dataTransfer.files?.[0] ?? null); }}>
                  <input className="ui-gizli" type="file" accept=".csv,text/csv" onChange={(e) => { pilotRef(e.target.files?.[0] ?? null); e.target.value = ""; }} />
                  <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 10.5V3M5 5.6 8 2.6l3 3M3 10.5v2.2h10v-2.2" /></svg>
                  <span><b>CSV dosyasını sürükleyin ya da seçin</b><span>sütunlar: zaman (saat dilimli), kWh · yalnız tam ölçülmüş saatler kıyaslanır</span></span>
                </label>
                <div className="vs-form vs-ref-form">
                  <Alan className="g3">Ölçüm sınırı
                    <Acilir value={refSinirEtkin} aria-label="Referans ölçüm sınırı" onChange={setRefSinir} secenekler={SINIR_SECENEKLERI} /></Alan>
                  <div className="vs-onay-sira g3">{/* onay kutusu ve açıklaması (taban koddaki ipucu metni) aynı satırda; ⓘ etiketin dışında: tıklaması kutuyu değiştirmez */}
                    <OnayKutusu checked={refSaatSonu} onChange={(e) => setRefSaatSonu(e.target.checked)}> damga saat sonunu gösteriyor</OnayKutusu>
                    <Bilgi etiket="Saat sonu damgası ne demek" baslik="Saat sonu damgası"><p>Bazı portal dışa aktarımlarında zaman damgası saatin sonunu gösterir (10:00 satırı 09:00–10:00 üretimidir). İşaretlerseniz damgalar 1 saat geri alınır.</p></Bilgi>
                  </div>
                </div>
              </fieldset>
              {refMesaj && <span className={`ui-durum${/^(Kıyaslanamadı|Kaydedilemedi)/.test(refMesaj) ? " hata" : " notr"}`} role="status">{refMesaj}</span>}
              {r && <>
                <p className="vs-ref-sonuc"><Rozet ton={r.sonuc === "uyumlu" ? "ok" : r.sonuc === "uyumsuz" ? "uyari" : undefined}>referans kıyası: {r.sonuc}</Rozet> {r.metin} <span className="ui-ipucu">· {sayiTr(r.n_referans)} referans saati, {sayiTr(r.n_ortak)} ortak tam saat, kaynak kıyasında olmayan {sayiTr(r.n_golge_yok)}, kısmi/tahmini dışı {sayiTr(r.n_golge_kismi_disi)}{r.mape_pct != null ? `, ortalama mutlak sapma ${yuzdeTr(r.mape_pct, 1)}` : ""}, en büyük fark {sayiTr(r.maks_mutlak_fark_kwh, 1)} kWh{r.n_atlanan ? `, ${sayiTr(r.n_atlanan)} satır atlandı` : ""}{r.zaman ? ` · ${gunKisa(r.zaman)}` : ""}</span>
                  {r.uyarilar && r.uyarilar.length > 0 && <Rozet ton="uyari" title={r.uyarilar.join(" · ")}> uyarı {sayiTr(r.uyarilar.length)}</Rozet>}</p>
                {r.uyarilar && r.uyarilar.length > 0 && <ul className="ui-ipucu vs-liste">{r.uyarilar.map((u, i) => <li key={i}>{u}</li>)}</ul>}</>}   {/* v2.640: atlanan satır, çift damga, UTC varsayımı görünür; liste paragraf DIŞINDA (DOM iç içelik) */}
            </div>
            {edge && (
              <div className="vs-alt-panel">
                <div className="vs-alt-bas"><h3>Saha veri toplayıcısı</h3>
                  <Bilgi etiket="Saha veri toplayıcısı ve anahtar güvenliği" baslik="Saha veri toplayıcısı ve anahtar"><p>Sahadaki inverteri yalnızca okuyup PVQuant'a gönderen saha bilgisayarı; anahtar tek santrala bağlıdır ve bir kez gösterilir.</p><p>{edge.not}</p></Bilgi>
                  <Cip ton={etkin ? "ok" : undefined}>{etkin ? `${etkin} etkin saha veri toplayıcısı` : "Tanımlı saha veri toplayıcısı yok"}</Cip></div>
                <fieldset className="rol-alan" disabled={!yazabilir}>
                  {edge.toplayicilar.length === 0 ? <p className="ui-ipucu">Tanımlı saha veri toplayıcısı yok.</p> : (
                    <ul className="vs-toplayici">
                      {edge.toplayicilar.map((t) => <li key={t.id}><Rozet ton={t.durum === "etkin" ? "ok" : undefined}>{t.durum}</Rozet> {t.ad} <span className="ui-ipucu">· önek {t.prefix} · {t.son_gorulme ? `son veri ${anKisa(t.son_gorulme)} (sıra ${t.son_sira ?? 0})` : "henüz veri gelmedi"}</span>{t.durum === "etkin" && <Dugme kucuk onClick={() => edgeIptal(t.id)}>İptal et</Dugme>}</li>)}
                    </ul>)}
                  {edgeYeni && (
                    <div className="vs-anahtar" role="status">
                      <span><b>Yeni anahtar: yalnız şimdi görünür.</b> Sahada anahtar dosyasına yazın.</span>
                      <code>{edgeYeni.anahtar}</code>
                      <div className="vs-dugme-sira">
                        <Dugme kucuk onClick={() => { void navigator.clipboard?.writeText(edgeYeni.anahtar).then(() => setKopya("Kopyalandı."), () => setKopya("Kopyalanamadı; anahtarı seçip elle kopyalayın.")); }}>Kopyala</Dugme>
                        <Dugme kucuk onClick={() => { setKopya(null); edgeYeniKapat(); }}>Anahtarı sakladım, kapat</Dugme>
                        {kopya && <span className="ui-ipucu">{kopya}</span>}
                      </div>
                    </div>)}
                  <Dugme ana onClick={edgeOlustur}>Saha veri toplayıcısı anahtarı üret</Dugme>
                </fieldset>
                <p className="ui-ipucu">Sunucu saha veri toplayıcısına komut göndermez; yalnızca okunan veriyi alır. İptal edilen anahtarla gelen veri reddedilir.</p>
              </div>)}
          </div>
        </div>)}
    </Kart>);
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
    <div className="ui vs">
      <OzetSeridiCiz hucreler={ozetSeridi({ vy: p.vy, vyDurum: p.vyDurum, pilotHaz: p.pilotHaz, sens: p.sens, pilot: p.pilot, edge: p.edge })} onGit={kartaGit} />
      <KaynakKarti no={++no} vurgu={vurgu === KART.kaynak} p={p} />
      {p.golge !== null && <KiyasKarti no={++no} vurgu={vurgu === KART.kiyas} p={p} />}   {/* v2.550 (D5) + v2.555 (V2): örnek kipte ve uç yokken gizli */}
      <KunyeKarti no={++no} vurgu={vurgu === KART.kunye} p={p} />
      <SensorKarti no={++no} vurgu={vurgu === KART.sensor} p={p} />
      {(p.pilot || p.pilotHata) && <SahaKarti no={++no} vurgu={vurgu === KART.saha} acik={sahaAcik} onAcKapa={() => setSahaAcik(!sahaAcik)} p={p} />}   {/* v2.560 (Aşama 4) + v2.561 (Aşama 6): örnek kipte ve uç yokken gizli; okunamadıysa kart gizlenmez */}
    </div>);
}
