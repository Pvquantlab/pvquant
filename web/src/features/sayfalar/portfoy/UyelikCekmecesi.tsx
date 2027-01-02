/** Sağ çekmece (role=dialog, aria-modal): üyelik ekle / kapat, sözleşme ekle, yeni portföy. Odak tuzağı (Tab/Shift+Tab döner), Escape kapatır, kapanınca odak açan düğmeye döner.
 *  Yazma yalnız kullanıcı «Kaydet» deyince (api.*); PVQuant hiçbir yere bildirmez. Doğrulama iletisi alanın altında (aria-invalid). */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../../../api/client";
import type { PortfoyKisa, PortfoyUyelikSatiri } from "../../../api/types";
import { TUR_ACIKLAMA, TUR_AD, anahtarAd, gunUzun, type TurSinifi } from "../../../lib/portfoyMetin";
import type { CekmeceTuru } from "./UyelikSozlesme";
import { Secici } from "../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

type Props = { tur: CekmeceTuru; portfoy: PortfoyKisa | null; portfoyTuru: TurSinifi; uyelikler: PortfoyUyelikSatiri[]; onKapat: () => void; onBitti: () => void };
const BASLIK: Record<CekmeceTuru, string> = { uyelik: "Üyelik ekle ya da kapat", sozlesme: "Sözleşme ekle", portfoy: "Yeni portföy tanımla" };
const bugunIso = () => new Date().toISOString().slice(0, 10);
const sonrakiAyBasi = () => { const d = new Date(); return `${d.getFullYear() + (d.getMonth() === 11 ? 1 : 0)}-${String(((d.getMonth() + 1) % 12) + 1).padStart(2, "0")}-01`; };
function hataMetni(e: unknown): string { const m = e instanceof Error ? e.message : String(e); return /403/.test(m) ? "Bu işlem için yetkiniz yok." : /409/.test(m) ? "Aynı santral aynı tarihte başka bir portföyde; önce o üyelik ay sonunda kapanmalı." : m.replace(/^\d{3}\s*/, "") || "İşlem yapılamadı."; }

export function UyelikCekmecesi({ tur, portfoy, portfoyTuru, uyelikler, onKapat, onBitti }: Props) {
  const kap = useRef<HTMLElement>(null);
  useEffect(() => {
    const ilk = kap.current?.querySelector<HTMLElement>("select, input, textarea, button"); ilk?.focus();
    const tus = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onKapat(); return; }
      if (e.key !== "Tab" || !kap.current) return;
      const f = [...kap.current.querySelectorAll<HTMLElement>('a[href], button, select, input, textarea, [tabindex]:not([tabindex="-1"])')].filter((x) => !(x as HTMLButtonElement).disabled);
      if (!f.length) return;
      if (e.shiftKey && document.activeElement === f[0]) { f[f.length - 1].focus(); e.preventDefault(); }
      else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { f[0].focus(); e.preventDefault(); }
    };
    document.addEventListener("keydown", tus); return () => document.removeEventListener("keydown", tus);
  }, [onKapat]);
  const [durum, setDurum] = useState<string | null>(null); const [mesgul, setMesgul] = useState(false);
  const bitir = (metin: string) => { setDurum(metin); setMesgul(false); onBitti(); };
  const hata = (e: unknown) => { setDurum(hataMetni(e)); setMesgul(false); };
  return (
    <div className="pf-cekmece-kap">
      <div className="pf-perde" onClick={onKapat} aria-hidden="true" />
      <aside ref={kap} className="pf-cekmece" role="dialog" aria-modal="true" aria-labelledby="pf-cekmece-baslik">
        <div className="pf-cekmece-bas"><h2 id="pf-cekmece-baslik">{BASLIK[tur]}</h2><button type="button" className="pf-ikon-dugme" onClick={onKapat} aria-label="Kapat">✕</button></div>
        {tur === "uyelik" && portfoy && <UyelikFormu portfoy={portfoy} portfoyTuru={portfoyTuru} uyelikler={uyelikler} mesgul={mesgul} setMesgul={setMesgul} bitir={bitir} hata={hata} durum={durum} onKapat={onKapat} />}
        {tur === "sozlesme" && portfoy && <SozlesmeFormu portfoy={portfoy} portfoyTuru={portfoyTuru} uyelikler={uyelikler} mesgul={mesgul} setMesgul={setMesgul} bitir={bitir} hata={hata} durum={durum} onKapat={onKapat} />}
        {tur === "portfoy" && <PortfoyFormu mesgul={mesgul} setMesgul={setMesgul} bitir={bitir} hata={hata} durum={durum} onKapat={onKapat} />}
      </aside>
    </div>);
}
type FormOrtak = { mesgul: boolean; setMesgul: (v: boolean) => void; bitir: (m: string) => void; hata: (e: unknown) => void; durum: string | null; onKapat: () => void };
function Ayak({ durum, mesgul, onKapat, onKaydet, kaydetEtiket = "Kaydet", pasif }: { durum: string | null; mesgul: boolean; onKapat: () => void; onKaydet: () => void; kaydetEtiket?: string; pasif?: boolean }) {
  return (<>
    {durum && <p className={/yetki|olamaz|olmalı|yapılamadı|kapanmalı|girin/.test(durum) ? "pf-hata-not" : "pf-not"} role="status">{durum}</p>}
    <div className="pf-cekmece-ayak"><button type="button" className="dugme" onClick={onKapat}>Vazgeç</button><button type="button" className="dugme dugme-ana" disabled={mesgul || pasif} onClick={onKaydet}>{mesgul ? "Kaydediliyor…" : kaydetEtiket}</button></div>
  </>);
}
function Alan({ etiket, children, hata, id }: { etiket: string; children: ReactNode; hata?: string | null; id?: string }) {
  return <label className="girdi-etiket">{etiket}{children}{hata && <span id={id} className="pf-hata-not" role="alert">{hata}</span>}</label>;
}

function UyelikFormu({ portfoy, portfoyTuru, uyelikler, mesgul, setMesgul, bitir, hata, durum, onKapat }: { portfoy: PortfoyKisa; portfoyTuru: TurSinifi; uyelikler: PortfoyUyelikSatiri[] } & FormOrtak) {
  const [santraller, setSantraller] = useState<{ id: string; ad: string }[]>([]);
  useEffect(() => { api.portfoy().then((p) => { if (p) setSantraller(p.santraller.map((s) => ({ id: s.id, ad: s.ad }))); }).catch(() => {}); }, []);
  const [islem, setIslem] = useState<"yeni" | "kapat">("yeni"); const [plant, setPlant] = useState(""); const [bas, setBas] = useState(sonrakiAyBasi()); const [dogrulama, setDogrulama] = useState("beyan"); const [belge, setBelge] = useState("");
  const [uyelikId, setUyelikId] = useState(""); const [bit, setBit] = useState(sonrakiAyBasi()); const [birlikte, setBirlikte] = useState(portfoyTuru === "dsg"); const [neden, setNeden] = useState("");
  const acik = uyelikler.flatMap((s) => s.parcalar.filter((p) => p.bu_portfoy && !p.bit && p.uyelik_id && p.durum !== "reddedildi" && p.durum !== "geri_cekildi").map((p) => ({ id: p.uyelik_id!, ad: `${s.santral ?? s.plant_id}, ${gunUzun(p.bas)}'den` })));
  const mevzuat = portfoyTuru !== "analitik";
  const ayBasi = (t: string) => t.endsWith("-01");
  const basHata = islem === "yeni" && mevzuat && bas && !ayBasi(bas) ? "Üyelik fatura dönemi başında geçerli olur; bir ayın 1'ini seçin." : null;
  const bitHata = islem === "kapat" && mevzuat && bit && !ayBasi(bit) ? "Bitiş hariç sınırdır ve bir ayın 1'i olmalı (ör. 31 Aralık sonunda kapanış için 1 Ocak)." : null;
  const gecmis = (islem === "yeni" ? bas : bit) < bugunIso();
  const kaydet = () => {
    setMesgul(true);
    if (islem === "yeni") api.uyelikEkle(portfoy.id, { plant_id: plant, gecerli_bas: bas, dogrulama, belge_adi: belge || null, notlar: neden || null }).then(() => bitir(mevzuat ? "Üyelik kaydedildi; farklı bir yönetici onaylayana kadar hesapta beyan sayılır." : "Üyelik eklendi."), hata);
    else api.uyelikKapat(portfoy.id, uyelikId, { gecerli_bit: bit, birlikte, neden: neden || null }).then(() => bitir("Üyelik kapatıldı; kayıt silinmez, bitiş tarihiyle kapanır."), hata);
  };
  return (<>
    <div className="pf-cekmece-ic">
      <Alan etiket="İşlem"><Secici className="girdi" value={islem} onChange={(e) => setIslem(e.target.value as "yeni" | "kapat")}><option value="yeni">Yeni üyelik</option><option value="kapat" disabled={acik.length === 0}>Üyeliği kapat</option></Secici></Alan>
      {islem === "yeni" ? <>
        <Alan etiket="Santral"><Secici className="girdi" value={plant} onChange={(e) => setPlant(e.target.value)}><option value="">seçiniz</option>{santraller.map((s) => <option key={s.id} value={s.id}>{s.ad}{uyelikler.some((u) => u.plant_id === s.id && u.etkin) ? " (üye)" : ""}</option>)}</Secici></Alan>
        <Alan etiket="Başlangıç" hata={basHata} id="pf-bas-hata"><input className="girdi" type="date" value={bas} aria-invalid={!!basHata} aria-describedby={basHata ? "pf-bas-hata" : undefined} onChange={(e) => setBas(e.target.value)} /></Alan>
        <Alan etiket="Kanıt"><Secici className="girdi" value={dogrulama} onChange={(e) => setDogrulama(e.target.value)}><option value="beyan">Beyan</option><option value="belgeli">Belge yüklendi</option><option value="dogrulandi">Belge doğrulandı</option></Secici></Alan>
        {dogrulama !== "beyan" && <Alan etiket="Belge adı"><input className="girdi" value={belge} onChange={(e) => setBelge(e.target.value)} placeholder="üyelik belgesi" /></Alan>}
      </> : <>
        <Alan etiket="Kapatılacak üyelik"><Secici className="girdi" value={uyelikId} onChange={(e) => setUyelikId(e.target.value)}><option value="">seçiniz</option>{acik.map((a) => <option key={a.id} value={a.id}>{a.ad}</option>)}</Secici></Alan>
        <Alan etiket="Bitiş (hariç sınır)" hata={bitHata} id="pf-bit-hata"><input className="girdi" type="date" value={bit} aria-invalid={!!bitHata} aria-describedby={bitHata ? "pf-bit-hata" : undefined} onChange={(e) => setBit(e.target.value)} /></Alan>
        {portfoyTuru === "dsg" && <label className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}><input type="checkbox" checked={birlikte} onChange={(e) => setBirlikte(e.target.checked)} /> Aynı katılımcının santrallerini birlikte kapat (DSG üyeliği katılımcı bazındadır)</label>}
      </>}
      {mevzuat && gecmis && <Alan etiket="Düzeltme nedeni (geçmiş tarihli kayıtta zorunlu)"><input className="girdi" value={neden} onChange={(e) => setNeden(e.target.value)} placeholder="ör. EPİAŞ kaydı 1 Eylül'den geçerli" /></Alan>}
      <p className="pf-not">{mevzuat ? "Kayıt silinmez; bitiş tarihiyle kapanır. Üyelik ayın 1'inden geçerli olur; aynı santral aynı tarihte iki DSG'de ya da hem DSG'de hem toplayıcı portföyünde olamaz. Farklı bir yönetici onaylayana kadar hesapta beyan sayılır." : "Analitik portföyde değişiklik hemen geçerlidir; onay ve ay başı kuralı yoktur."}</p>
    </div>
    <Ayak durum={durum} mesgul={mesgul} onKapat={onKapat} onKaydet={kaydet} pasif={islem === "yeni" ? !plant || !bas || !!basHata || (dogrulama !== "beyan" && !belge) || (mevzuat && gecmis && !neden) : !uyelikId || !bit || !!bitHata || (mevzuat && gecmis && !neden)} />
  </>);
}

function SozlesmeFormu({ portfoy, portfoyTuru, uyelikler, mesgul, setMesgul, bitir, hata, durum, onKapat }: { portfoy: PortfoyKisa; portfoyTuru: TurSinifi; uyelikler: PortfoyUyelikSatiri[] } & FormOrtak) {
  const [tur, setTur] = useState(portfoyTuru === "dsg" ? "dsg_uyelik" : "toplayici"); const [bas, setBas] = useState(sonrakiAyBasi()); const [yontem, setYontem] = useState(portfoyTuru === "dsg" ? "sabit_pay" : "sapma"); const [dogrulama, setDogrulama] = useState("beyan"); const [belge, setBelge] = useState("");
  const [ucret, setUcret] = useState(""); const [paylar, setPaylar] = useState<Record<string, string>>({});
  const etkin = uyelikler.filter((u) => u.etkin);
  const toplam = etkin.reduce((t, u) => t + (Number((paylar[u.plant_id] ?? "").replace(",", ".")) || 0), 0);
  const payHata = yontem === "sabit_pay" && etkin.length > 0 && Math.abs(toplam - 100) > 0.01 ? `Paylar toplamı %100 olmalı (şimdi %${toplam.toLocaleString("tr-TR", { maximumFractionDigits: 1 })}).` : null;
  const kaydet = () => {
    setMesgul(true);
    const prm: Record<string, unknown> = {}; if (yontem === "sabit_pay") prm.paylar = Object.fromEntries(etkin.map((u) => [u.plant_id, (Number((paylar[u.plant_id] ?? "0").replace(",", ".")) || 0) / 100]));
    const uc = Number(ucret.replace(",", ".")); if (ucret && Number.isFinite(uc)) prm.ucret_tl_mwh = uc;
    api.sozlesmeEkle({ tur, gecerli_bas: bas, portfoy_id: portfoy.id, dagitim_yontemi: yontem, parametreler: prm, dogrulama, belge_adi: belge || null, dengesizlik_sorumlusu: portfoyTuru === "dsg" ? "dsg" : "toplayici" }).then(() => bitir("Sözleşme kaydedildi; farklı bir yönetici onaylayana kadar dağılım varsayımsal görünür."), hata);
  };
  return (<>
    <div className="pf-cekmece-ic">
      <Alan etiket="Tür"><Secici className="girdi" value={tur} onChange={(e) => setTur(e.target.value)}><option value="dsg_uyelik">DSG üyelik ve maliyet paylaşımı</option><option value="toplayici">Toplayıcı hizmet sözleşmesi</option><option value="satis">Satış sözleşmesi</option></Secici></Alan>
      <Alan etiket="Başlangıç"><input className="girdi" type="date" value={bas} onChange={(e) => setBas(e.target.value)} /></Alan>
      <Alan etiket="Dağıtım anahtarı"><Secici className="girdi" value={yontem} onChange={(e) => setYontem(e.target.value)}>{["sabit_pay", "sapma", "uretim", "esit"].map((k) => <option key={k} value={k}>{anahtarAd(k)}</option>)}</Secici></Alan>
      {yontem === "sabit_pay" && <div className="pf-iki-sutun">{etkin.map((u) => <Alan key={u.plant_id} etiket={`${u.santral ?? u.plant_id} payı (%)`}><input className="girdi" inputMode="decimal" value={paylar[u.plant_id] ?? ""} aria-invalid={!!payHata} onChange={(e) => setPaylar({ ...paylar, [u.plant_id]: e.target.value })} /></Alan>)}{payHata && <p className="pf-hata-not" role="alert" style={{ gridColumn: "1 / -1" }}>{payHata}</p>}</div>}
      <Alan etiket={`${portfoyTuru === "dsg" ? "Yönetim ücreti" : "Hizmet bedeli"} (TL/MWh)`}><input className="girdi" inputMode="decimal" value={ucret} onChange={(e) => setUcret(e.target.value)} placeholder="ör. 1,50" /></Alan>
      <Alan etiket="Kanıt"><Secici className="girdi" value={dogrulama} onChange={(e) => setDogrulama(e.target.value)}><option value="beyan">Beyan</option><option value="belgeli">Belge yüklendi</option><option value="dogrulandi">Belge doğrulandı</option></Secici></Alan>
      {dogrulama !== "beyan" && <Alan etiket="Belge adı"><input className="girdi" value={belge} onChange={(e) => setBelge(e.target.value)} placeholder="sözleşme dosyası" /></Alan>}
      <p className="pf-not">Belge doğrulanana kadar dağılım «Varsayımsal maliyet dağılımı» olarak gösterilir. Yalnız yönetici kaydedebilir; onay farklı bir yöneticiden gelir.</p>
    </div>
    <Ayak durum={durum} mesgul={mesgul} onKapat={onKapat} onKaydet={kaydet} pasif={!bas || !!payHata || (dogrulama !== "beyan" && !belge)} />
  </>);
}

function PortfoyFormu({ mesgul, setMesgul, bitir, hata, durum, onKapat }: FormOrtak) {
  const [ad, setAd] = useState(""); const [tur, setTur] = useState<TurSinifi>("dsg"); const [bas, setBas] = useState(sonrakiAyBasi()); const [dsgKodu, setDsgKodu] = useState("");
  const kaydet = () => { setMesgul(true); api.portfoyEkle({ ad, tur: tur === "analitik" ? "isletme" : tur, gecerli_bas: bas, dsg: tur === "dsg" ? { dsg_kodu: dsgKodu } : null }).then(() => bitir("Portföy tanımlandı; üyelikleri ekleyebilirsiniz."), hata); };
  return (<>
    <div className="pf-cekmece-ic">
      <Alan etiket="Portföy adı"><input className="girdi" value={ad} onChange={(e) => setAd(e.target.value)} placeholder="ör. Orta Anadolu DSG" /></Alan>
      <fieldset className="pf-tur-secim"><legend>Tür</legend>
        {(["dsg", "toplayici", "analitik"] as TurSinifi[]).map((t) => <label key={t}><input type="radio" name="pf-tur" checked={tur === t} onChange={() => setTur(t)} /><span><b>{TUR_AD[t]}</b><small>{TUR_ACIKLAMA[t]}</small></span></label>)}
      </fieldset>
      <Alan etiket="Başlangıç"><input className="girdi" type="date" value={bas} onChange={(e) => setBas(e.target.value)} /></Alan>
      {tur === "dsg" && <Alan etiket="DSG kodu"><input className="girdi" value={dsgKodu} onChange={(e) => setDsgKodu(e.target.value)} placeholder="EPİAŞ DSG kodu" /></Alan>}
      <p className="pf-not">Tür, hangi hesapların uygulanacağını belirler: netleşme yalnız DSG ve toplayıcıda vardır.</p>
    </div>
    <Ayak durum={durum} mesgul={mesgul} onKapat={onKapat} onKaydet={kaydet} kaydetEtiket="Tanımla" pasif={!ad || !bas || (tur === "dsg" && !dsgKodu)} />
  </>);
}
