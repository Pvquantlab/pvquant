/** P6 6.8 — toplayıcı ile santral sahibi arasındaki erişim izinleri. Üyelik tek başına okuma hakkı vermez; izin amaç, alan ve süreyle sınırlıdır ve sahibin
 *  yöneticisi onaylar. PVQuant içindeki izin, kurum sistemindeki kayıttan ayrıdır. Bu ekran kurum şifresi istemez. */
import { useEffect, useState } from "react";
import { api } from "../../../../api/client";
import { p6 } from "../../../../api/p6";
import { daraltmaGovdesi, gecmisSatiri, gunYaz, IZIN_SINIF, izinEylemleri, KURUM_KAYDI_AD, yazabilirMi, type Izin, type IzinGecmisi } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Yuzey } from "../ortak";
import { Alan, Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import type { P6Ortak } from "./P6Alani";
import { Secici } from "../../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

const ALAN_AD: Record<string, string> = { olcum: "Gerçekleşen üretim (saatlik)", tahmin: "Üretim tahmini (saatlik)", kunye: "Santral bilgileri (kurulu güç, saat dilimi)" };
const alanlar = (i: Izin): string => i.alanlar.map((a) => ALAN_AD[a] ?? a).join(", ");

/** `is` çağırandan gelir: işlem sonrası liste yenilenirken tablo yeniden kurulur; sonuç iletisi tabloyla birlikte kaybolmasın diye durum dışarıda tutulur. */
function IzinTablosu({ izinler, taraf, rol, santraller, onDegisti, is }: { izinler: Izin[]; taraf: "talep_eden" | "sahip"; rol: string; santraller: { id: string; ad: string }[]; onDegisti: () => void; is: ReturnType<typeof useIslem> }) {
  const [kaynak, setKaynak] = useState<Record<string, string>>({});
  const [acik, setAcik] = useState<{ id: string; tur: "daralt" | "kurum" | "gecmis" } | null>(null);
  const [dar, setDar] = useState<{ alanlar: string[]; bitis: string }>({ alanlar: [], bitis: "" }); const [kurum, setKurum] = useState({ deger: "", not: "" });
  const [gecmis, setGecmis] = useState<IzinGecmisi | "yukleniyor" | "alinamadi" | null>(null);
  const ac = (i: Izin, tur: "daralt" | "kurum" | "gecmis") => {
    if (acik?.id === i.id && acik.tur === tur) { setAcik(null); return; }
    setAcik({ id: i.id, tur });
    if (tur === "daralt") setDar({ alanlar: [...i.alanlar], bitis: i.gecerli_bit });
    if (tur === "kurum") setKurum({ deger: "", not: "" });
    if (tur === "gecmis") { setGecmis("yukleniyor"); p6.erisimGecmis(i.id).then((g) => setGecmis(g), () => setGecmis("alinamadi")); }
  };
  const daralt = (i: Izin) => is.calistir(async () => { const g = daraltmaGovdesi(i, dar.alanlar, dar.bitis); if (!g) return "Değişiklik yok."; await p6.erisimDaralt(i.id, g); setAcik(null); onDegisti();
    return "İzin daraltıldı. Çıkarılan alan ya da öne çekilen bitiş bu andan itibaren geçerlidir; genişletmek için yeni talep gerekir."; });
  const kurumYaz = (i: Izin) => is.calistir(async () => { await p6.erisimKurumKaydi(i.id, kurum.deger, kurum.not.trim() || null); setAcik(null); onDegisti();
    return "Kurum kaydı beyanı kaydedildi. Bu bir beyandır; PVQuant kurum sistemini görmez ve doğrulamaz."; });
  const yap = (i: Izin, e: string) => is.calistir(async () => {
    if (e === "onayla") { await p6.erisimKarar(i.id, { karar: "onaylandi", kaynak_plant_id: kaynak[i.id] }); onDegisti(); return "İzin onaylandı. Okuma yalnız seçilen alanlar ve süre içinde yapılır; her okuma kayda geçer."; }
    if (e === "reddet") { await p6.erisimKarar(i.id, { karar: "reddedildi" }); onDegisti(); return "Talep reddedildi."; }
    if (e === "geri_cek") { await p6.erisimGeriCek(i.id); onDegisti(); return "Talep geri çekildi."; }
    await p6.erisimIptal(i.id); onDegisti(); return "İzin iptal edildi. Bu andan sonra veri, dosya ve saklanan sonuç yolları kapalıdır.";
  });
  return (
    <div className="grafik-kaydir"><table className="veri pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>{taraf === "sahip" ? "Talep eden" : "Santral"}</th><th style={{ textAlign: "left" }}>Amaç ve alanlar</th><th style={{ textAlign: "left" }}>Geçerlilik</th><th style={{ textAlign: "left" }}>Durum</th><th style={{ textAlign: "left" }}>İşlem</th></tr></thead>
      <tbody>{izinler.map((i) => { const eylem = izinEylemleri(i, taraf, rol);
        return [<tr key={i.id}>
          <td style={{ textAlign: "left", whiteSpace: "normal" }}>{taraf === "sahip" ? `${i.hedef_kurulus_adi ?? "kuruluş"}; ${i.hedef_portfoy_adi ?? "portföy"}` : (i.santral_tanimi ?? "santral")}{taraf === "talep_eden" && i.kaynak_iletisim_maske ? <span className="hucre-alt">{i.kaynak_iletisim_maske}</span> : null}</td>
          <td style={{ textAlign: "left", whiteSpace: "normal" }}>{i.amac}<span className="hucre-alt">{alanlar(i)}</span></td>
          <td style={{ textAlign: "left" }}>{gunYaz(i.gecerli_bas)} – {gunYaz(i.gecerli_bit)}</td>
          <td style={{ textAlign: "left", whiteSpace: "normal" }}><Hap sinif={IZIN_SINIF[i.etkin_durum] ?? "eksik"}>{i.durum_ad}</Hap>{i.kurum_kaydi_ad ? <span className="hucre-alt">{i.kurum_kaydi_ad}</span> : null}</td>
          <td style={{ textAlign: "left" }}>{eylem.length === 0 ? <span className="pf-alt">yok</span> : <span className="pf-dugme-sira">
            {eylem.includes("onayla") && <><Secici className="girdi kucuk" aria-label="Verisi paylaşılacak santral" value={kaynak[i.id] ?? ""} onChange={(e) => setKaynak({ ...kaynak, [i.id]: e.target.value })}><option value="">santral seçin</option>{santraller.map((s) => <option key={s.id} value={s.id}>{s.ad}</option>)}</Secici>
              <button type="button" className="dugme" disabled={is.mesgul || !kaynak[i.id]} title={kaynak[i.id] ? undefined : "Önce verisi paylaşılacak santrali seçin"} onClick={() => yap(i, "onayla")}>Onayla</button></>}
            {eylem.includes("reddet") && <button type="button" className="dugme" disabled={is.mesgul} onClick={() => yap(i, "reddet")}>Reddet</button>}
            {eylem.includes("geri_cek") && <button type="button" className="dugme" disabled={is.mesgul} onClick={() => yap(i, "geri_cek")}>Geri çek</button>}
            {eylem.includes("daralt") && <button type="button" className="dugme" aria-expanded={acik?.id === i.id && acik.tur === "daralt"} disabled={is.mesgul} onClick={() => ac(i, "daralt")}>Daralt</button>}
            {eylem.includes("kurum_kaydi") && <button type="button" className="dugme" aria-expanded={acik?.id === i.id && acik.tur === "kurum"} disabled={is.mesgul} onClick={() => ac(i, "kurum")}>Kurum kaydı</button>}
            {eylem.includes("iptal") && <button type="button" className="dugme dugme-tehlike" disabled={is.mesgul} onClick={() => yap(i, "iptal")}>İptal et</button>}</span>}
            <button type="button" className="dugme" aria-expanded={acik?.id === i.id && acik.tur === "gecmis"} onClick={() => ac(i, "gecmis")}>Geçmiş</button></td></tr>,
          acik?.id === i.id ? <tr key={`${i.id}-ek`}><td colSpan={5} style={{ textAlign: "left", whiteSpace: "normal" }}>
            {acik.tur === "daralt" && <div className="form-izgara" role="group" aria-label="İzni daralt">
              <div className="onay-grubu">{i.alanlar.map((a) => <label key={a} className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <input type="checkbox" checked={dar.alanlar.includes(a)} onChange={(e) => setDar({ ...dar, alanlar: e.target.checked ? [...dar.alanlar, a] : dar.alanlar.filter((x) => x !== a) })} /> {ALAN_AD[a] ?? "Veri alanı"}</label>)}</div>
              <label className="girdi-etiket" htmlFor={`p6-dar-bit-${i.id}`}><span>Yeni bitiş (hariç; en geç {gunYaz(i.gecerli_bit)})</span><input id={`p6-dar-bit-${i.id}`} className="girdi" type="date" max={i.gecerli_bit} value={dar.bitis} onChange={(e) => setDar({ ...dar, bitis: e.target.value })} /></label>
              <button type="button" className="dugme" disabled={is.mesgul || !daraltmaGovdesi(i, dar.alanlar, dar.bitis)} onClick={() => daralt(i)}>Daraltmayı kaydet</button>
              <p className="pf-not">Daraltma yalnız alan çıkarır ya da bitişi öne çeker. Alan eklemek ya da süreyi uzatmak için karşı tarafın yeni talebi gerekir.</p></div>}
            {acik.tur === "kurum" && <div className="form-izgara" role="group" aria-label="Kurum kaydı beyanı">
              <label className="girdi-etiket" htmlFor={`p6-kurum-${i.id}`}><span>Kurum sistemindeki yetki kaydı</span>
                <Secici id={`p6-kurum-${i.id}`} className="girdi" value={kurum.deger} onChange={(e) => setKurum({ ...kurum, deger: e.target.value })}><option value="">seçiniz</option>{Object.entries(KURUM_KAYDI_AD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Secici></label>
              <label className="girdi-etiket" htmlFor={`p6-kurum-not-${i.id}`}><span>Açıklama</span><input id={`p6-kurum-not-${i.id}`} className="girdi" value={kurum.not} onChange={(e) => setKurum({ ...kurum, not: e.target.value })} /></label>
              <button type="button" className="dugme" disabled={is.mesgul || !kurum.deger} onClick={() => kurumYaz(i)}>Beyanı kaydet</button>
              <p className="pf-not">Bu, kurum sistemindeki kayda ilişkin beyanınızdır; PVQuant içindeki izinden ayrıdır ve veri okuma hakkını değiştirmez.</p></div>}
            {acik.tur === "gecmis" && (gecmis === "yukleniyor" ? <p className="pf-not" aria-busy="true">Geçmiş hazırlanıyor.</p> : gecmis === "alinamadi" || gecmis === null ? <p className="pf-not" role="alert">Geçmiş alınamadı; yetkiniz olmayabilir ya da bağlantı kesildi.</p>
              : gecmis.kayitlar.length === 0 ? <p className="pf-not">Bu izin için kayıt yok.</p> : <ul className="not-listesi">{gecmis.kayitlar.map((k, n) => <li key={`${n}-${k.zaman}`}>{gecmisSatiri(k)}</li>)}</ul>)}
          </td></tr> : null]; })}</tbody></table></div>);
}

/** Kuruluşa gelen talepler portföye bağlı değildir: santral sahibinin portföyü olmayabilir. `yalnizVarsa` ile portföysüz sayfada yalnız talep varken çizilir. */
export function GelenTalepler({ rol, yalnizVarsa = false }: { rol: string; yalnizVarsa?: boolean }) {
  const [gelen, gelenYenile] = useP6(() => p6.erisimGelen(), []);
  const [santraller, setSantraller] = useState<{ id: string; ad: string }[]>([]);
  useEffect(() => { let acik = true; api.santraller().then((l) => { if (acik) setSantraller(l.map((s) => ({ id: s.id, ad: s.name }))); }, () => undefined); return () => { acik = false; }; }, []);
  const is = useIslem(); const [goruldu, setGoruldu] = useState(false);
  useEffect(() => { if (gelen.durum === "hazir" && gelen.veri.izinler.length > 0) setGoruldu(true); }, [gelen]);
  if (yalnizVarsa && !goruldu) return null;   // bir kez talep görüldüyse yenileme sırasında bölüm kaybolmaz
  return (
    <Bolum baslik="Kuruluşunuza gelen talepler" alt="Santrallerinizin verisini okumak isteyenler" id="p6-erisim-gelen">
      <KayitSeridi kayit={is.kayit} />
      <Kap yuk={gelen} ad="Gelen talepler">{(g) => g.izinler.length === 0
        ? <Yuzey><Bos baslik="Gelen talep yok" rol="status"><p>{g.not}</p></Bos></Yuzey>
        : <Yuzey><Hucre><IzinTablosu izinler={g.izinler} taraf="sahip" rol={rol} santraller={santraller} onDegisti={gelenYenile} is={is} /><p className="pf-not">{g.not}</p></Hucre></Yuzey>}</Kap>
    </Bolum>);
}

export function Erisim({ portfoyId, rol, durum, bugun }: P6Ortak) {
  const [giden, gidenYenile] = useP6(() => p6.erisimGiden(portfoyId), [portfoyId]);
  const [uyeler, setUyeler] = useState<{ id: string; ad: string }[]>([]);
  useEffect(() => { let acik = true;
    api.portfoyUyelik(portfoyId).then((u) => { if (acik && u && u.durum === "ok") setUyeler(u.uyelikler.map((x) => ({ id: x.plant_id, ad: x.santral ?? x.plant_id.slice(0, 8) }))); }, () => undefined);
    return () => { acik = false; }; }, [portfoyId]);
  const is = useIslem(); const isTablo = useIslem(); const yazar = yazabilirMi(rol);
  const [f, setF] = useState({ hedef: "", eposta: "", tanim: "", amac: "", bas: bugun, bit: "", olcum: true, tahmin: true, kunye: false });
  const eksik = !f.hedef || !f.eposta || !f.tanim || !f.amac || !f.bas || !f.bit || !(f.olcum || f.tahmin || f.kunye);
  const talep = () => is.calistir(async () => { await p6.erisimTalep(portfoyId, { hedef_plant_id: f.hedef, kaynak_eposta: f.eposta.trim(), santral_tanimi: f.tanim.trim(), amac: f.amac.trim(), gecerli_bas: f.bas, gecerli_bit: f.bit,
      alanlar: [f.olcum ? "olcum" : "", f.tahmin ? "tahmin" : "", f.kunye ? "kunye" : ""].filter(Boolean) });
    gidenYenile(); setF({ ...f, eposta: "", tanim: "", amac: "" }); return "Talep kaydedildi. Santral sahibinin yöneticisi onaylayana kadar hiçbir veri okunmaz."; });
  return (<>
    {!durum.kuruluslar_arasi && <p className="pf-serit" role="note"><span className="pf-serit-ad">Kapalı</span><span>Kuruluşlar arası erişim bu kurulumda kapalı; talep açılamaz ve onaylı izinle de başka kuruluşun verisi okunmaz.</span></p>}
    <Bolum baslik="Bu portföyün izin talepleri" alt="Başka kuruluşun santrali için yapılan talepler" id="p6-erisim-giden">
      <KayitSeridi kayit={isTablo.kayit} />
      <Kap yuk={giden} ad="İzin talepleri">{(g) => <>
        {g.izinler.length === 0 ? <Yuzey><Bos baslik="Bu portföy için izin talebi yok" rol="status"><p>{g.not}</p></Bos></Yuzey>
          : <Yuzey><Hucre><IzinTablosu izinler={g.izinler} taraf="talep_eden" rol={rol} santraller={[]} onDegisti={gidenYenile} is={isTablo} /><p className="pf-not">{g.not}</p></Hucre></Yuzey>}
        {yazar && durum.kuruluslar_arasi && <Yuzey><Hucre>
          <div className="pf-ic-bas"><h3>Yeni izin talebi</h3><span className="pf-alt">En çok {g.azami_gun} gün; süre dolunca izin kendiliğinden biter</span></div>
          <KayitSeridi kayit={is.kayit} />
          <div className="form-izgara">
            <Alan etiket="Portföydeki üye kaydı" id="p6-er-hedef"><Secici id="p6-er-hedef" className="girdi" value={f.hedef} onChange={(e) => setF({ ...f, hedef: e.target.value })}><option value="">seçiniz</option>{uyeler.map((u) => <option key={u.id} value={u.id}>{u.ad}</option>)}</Secici></Alan>
            <Alan etiket="Santral sahibinin yönetici e-postası" id="p6-er-eposta"><input id="p6-er-eposta" className="girdi" type="email" autoComplete="off" value={f.eposta} onChange={(e) => setF({ ...f, eposta: e.target.value })} /></Alan>
            <Alan etiket="Santral tanımı" id="p6-er-tanim"><input id="p6-er-tanim" className="girdi" value={f.tanim} onChange={(e) => setF({ ...f, tanim: e.target.value })} placeholder="sahibin tanıyacağı ad" /></Alan>
            <Alan etiket="Amaç" id="p6-er-amac"><input id="p6-er-amac" className="girdi" value={f.amac} onChange={(e) => setF({ ...f, amac: e.target.value })} placeholder="ör. günlük program ve aylık rapor" /></Alan>
            <Alan etiket="Başlangıç" id="p6-er-bas"><input id="p6-er-bas" className="girdi" type="date" value={f.bas} onChange={(e) => setF({ ...f, bas: e.target.value })} /></Alan>
            <Alan etiket="Bitiş (hariç)" id="p6-er-bit"><input id="p6-er-bit" className="girdi" type="date" value={f.bit} onChange={(e) => setF({ ...f, bit: e.target.value })} /></Alan>
            <div className="onay-grubu">{(["olcum", "tahmin", "kunye"] as const).map((a) => <label key={a} className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}><input type="checkbox" checked={f[a]} onChange={(e) => setF({ ...f, [a]: e.target.checked })} /> {ALAN_AD[a]}</label>)}</div>
            <button type="button" className="dugme" disabled={eksik || is.mesgul} onClick={talep}>Talep gönder</button>
          </div>
        </Hucre></Yuzey>}
      </>}</Kap>
    </Bolum>
    <GelenTalepler rol={rol} />
  </>);
}
