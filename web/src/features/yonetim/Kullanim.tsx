import { useEffect, useState } from "react";
import { yonetim, zamanTr, type KullanimOzet, type KullanimKiraci, type KullanimToplam, type KullanimGunler, type Plan } from "../../api/yonetim";
import { Kart, Sayfa, SayfaIskeleti, sayiTr } from "../sayfalar/parcalar";
import { Meta } from "../../lib/Meta";
import { Secici } from "../../ui/Secici";   // 26.12.2026: platformda yerel select kalmadı (aynı onChange sözleşmesi)
import { ParametreTablosu } from "../../ui/ParametreTablosu";
import { Bos, GeriBag, Hata, KotaRozet, LimitRozet } from "./ortak";   // v2.609 (F6-B): kota rozeti uçtan
import { mesajCikar } from "./yardimci";

/** 25.10 Faz 4 — KULLANIM: müşteri başına aylık sayımlar. dis_api / webhook sayaçtan (kullanim_sayac), rapor / koşu / SCADA saati /
 *  yükleme mevcut tablolardan türetilir; hepsi uçtan, arayüz toplar ve gösterir. Plan limiti yok (Faz 5): yalnız ölçüm.
 *  26.12.2026 (Solargis PDF standardı): ay seçimi ui/Secici; sayım sütunları sağa hizalı, toplam satırı dolgulu, uzun tablo sabit başlıklı;
 *  müşteri detayındaki özet Ek I parametre tablosu. Sayfada grafik yoktur (yalnız sayım tabloları). */

const KULLANIM_SUTUNLAR: { k: keyof KullanimToplam; ad: string; birim?: string }[] = [
  { k: "dis_api", ad: "Dış API", birim: "istek" }, { k: "webhook", ad: "Webhook", birim: "teslim" }, { k: "rapor", ad: "Rapor" },
  { k: "kosu", ad: "Tahmin koşusu" }, { k: "scada_saat", ad: "SCADA", birim: "saat" }, { k: "yukleme", ad: "Yükleme" },
  // v2.516 (#6): uzlaştırma katmanı kullanılıyor mu — öneri sürümü (aynı içerik yeni sürüm açmaz) ve müşterinin yüklediği beyan dosyası
  { k: "kgup", ad: "KGÜP", birim: "sürüm" }, { k: "kgup_bildirilen", ad: "Bildirilen KGÜP", birim: "dosya" }];
const BOS: KullanimToplam = { dis_api: 0, webhook: 0, webhook_hata: 0, rapor: 0, kosu: 0, scada_saat: 0, yukleme: 0, kgup: 0, kgup_bildirilen: 0 };
const topla = (a: KullanimToplam, b: KullanimToplam): KullanimToplam =>
  ({ dis_api: a.dis_api + b.dis_api, webhook: a.webhook + b.webhook, webhook_hata: a.webhook_hata + b.webhook_hata, rapor: a.rapor + b.rapor,
     kosu: a.kosu + b.kosu, scada_saat: a.scada_saat + b.scada_saat, yukleme: a.yukleme + b.yukleme,
     kgup: (a.kgup ?? 0) + (b.kgup ?? 0), kgup_bildirilen: (a.kgup_bildirilen ?? 0) + (b.kgup_bildirilen ?? 0) });
/** Son 6 ay 'YYYY-MM' (bu ay önce) */
function aylar(n = 6): string[] {
  const s = new Date(); const out: string[] = [];
  for (let i = 0; i < n; i++) { const d = new Date(Date.UTC(s.getUTCFullYear(), s.getUTCMonth() - i, 1)); out.push(d.toISOString().slice(0, 7)); }
  return out;
}
const ayAdi = (ay: string) => new Date(Date.UTC(Number(ay.slice(0, 4)), Number(ay.slice(5, 7)) - 1, 1)).toLocaleDateString("tr-TR", { month: "long", year: "numeric", timeZone: "UTC" });
/** Sayı; sıfır soluk «0» (gerçek sayım; «—» yalnız eksik değer içindir), webhook hücresi hata sayısını rozetle söyler */
function Hucre({ k, t, plan, kotalar }: { k: keyof KullanimToplam; t: KullanimToplam; plan?: Plan; kotalar?: KullanimKiraci["kotalar"] }) {
  // v2.609 (F6-B): aylık kota hükmü uçtan (kotalar); eski plan rozeti yalnız kotalar yoksa (toplam satırı, günlük kırılım)
  if (kotalar && k === "dis_api") return <KotaRozet k={kotalar.aylik_dis_api} />;
  if (kotalar && k === "rapor") return <KotaRozet k={kotalar.aylik_rapor} />;
  if (kotalar && k === "scada_saat") return <KotaRozet k={kotalar.aylik_isleme_saat} />;
  // 26.10 Faz 5: aylık limitli iki tür rozetle (uyarı kipi); plan bilinmiyorsa düz sayı
  if (plan && k === "dis_api") return <LimitRozet kullanim={t.dis_api} limit={plan.aylik_dis_api_limit} />;
  if (plan && k === "rapor") return <LimitRozet kullanim={t.rapor} limit={plan.aylik_rapor_limit} />;
  const n = t[k] === 0 ? <span className="bos">0</span> : sayiTr(t[k]);
  if (k === "webhook") return <>{n}{t.webhook_hata > 0 && <span className="rozet rozet-uyari" style={{ marginLeft: 6 }}>{sayiTr(t.webhook_hata)} hata</span>}</>;
  return <>{n}</>;
}

export function Kullanim() {
  const [ay, setAy] = useState(aylar()[0]);
  const [o, setO] = useState<KullanimOzet | null>(null); const [hata, setHata] = useState<string | null>(null);
  const [secili, setSecili] = useState<KullanimKiraci | null>(null);
  const [planlar, setPlanlar] = useState<Record<string, Plan>>({});
  useEffect(() => { yonetim.planlar().then((r) => setPlanlar(Object.fromEntries(r.planlar.map((p) => [p.ad, p])))).catch(() => {}); }, []);
  useEffect(() => { setO(null); setHata(null); yonetim.kullanim(ay).then(setO).catch((e) => setHata(mesajCikar(e))); }, [ay]);
  if (secili) return <KullanimDetay kiraci={secili} ay={ay} geri={() => setSecili(null)} />;
  const toplam = o ? o.kiracilar.reduce((a, k) => topla(a, k.bu_ay), BOS) : BOS;
  const onceki = o ? o.kiracilar.reduce((a, k) => topla(a, k.onceki_ay), BOS) : BOS;
  return (
    <Sayfa baslik="Kullanım" alt="Müşteri başına aylık sayımlar; dış API ve webhook sayaçtan; rapor, koşu, SCADA, yükleme ve KGÜP sürümleri kayıtlardan. Kotalar uyarı kipinde: rozet plan ya da sözleşme limitine göre, kısıt yok."
      sag={<label className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>Ay
        <Secici className="girdi kucuk" value={ay} onChange={(e) => setAy(e.target.value)}>{aylar().map((a) => <option key={a} value={a}>{ayAdi(a)}</option>)}</Secici></label>}>
      <Hata m={hata} />
      <Kart baslik={ayAdi(ay)} alt={o ? `${sayiTr(o.kiracilar.length)} müşteri; satır günlük kırılımı açar; parantez içi önceki ay (${ayAdi(o.onceki_ay)}); etkin anahtar, webhook ve son API kullanımı müşteri adının altında` : undefined}>
        {!o ? <SayfaIskeleti kpi={0} kart={1} /> : o.kiracilar.length === 0 ? <Bos bas="Müşteri yok." /> : (
          <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal santral plat-birim-alt">
            <thead><tr><th scope="col">Müşteri</th><th scope="col">Plan</th>{KULLANIM_SUTUNLAR.map((c) => <th key={c.k} scope="col" className="sayi">{c.ad}{c.birim && <span className="birim">{c.birim}</span>}</th>)}<th aria-hidden="true"></th></tr></thead>
            <tbody>
              {o.kiracilar.map((k) => (
                <tr key={k.id} className="satir-tikla" tabIndex={0} onClick={() => setSecili(k)} onKeyDown={(e) => { if (e.key === "Enter") setSecili(k); }}>
                  {/* v2.516 (#6): anahtar/webhook ve son API kullanımı adın altında künye — iki yeni KGÜP sütunu 1440 px'te kaydırma açmasın */}
                  <td className="ad">{k.ad}{k.durum !== "active" && <span className="rozet rozet-uyari" style={{ marginLeft: 8 }}>askıda</span>}
                    <div className="kunye-not" style={{ fontWeight: 400 }}>{sayiTr(k.etkin_anahtar)} anahtar{k.etkin_webhook > 0 ? ` · ${sayiTr(k.etkin_webhook)} webhook` : ""}</div>
                    <div className="kunye-not" style={{ fontWeight: 400 }}>son API {k.son_api_kullanim ? zamanTr(k.son_api_kullanim) : "yok"}</div></td>
                  {/* v2.609 (F6-B): plan hücresi = plan + abonelik durumu + anlık kotalar (santral, kullanıcı, portföy, güç) — hükümler uçtan */}
                  <td style={{ whiteSpace: "normal", minWidth: 150 }}>{k.plan}{k.abonelik_durum && k.abonelik_durum !== "aktif" && k.abonelik_durum !== k.plan && <span className="soluk"> · {k.abonelik_etiketi.toLocaleLowerCase("tr")}</span>}   {/* «pilot · pilot» yinelenmez */}
                    {k.kotalar && <div className="kunye-not" style={{ fontWeight: 400, display: "grid", gap: 2 }}>
                      <span>santral <KotaRozet k={k.kotalar.santral} /></span><span>kullanıcı <KotaRozet k={k.kotalar.kullanici} /></span>
                      <span>portföy <KotaRozet k={k.kotalar.portfoy} /></span><span>güç MW <KotaRozet k={k.kotalar.ac_mw} /></span></div>}</td>
                  {KULLANIM_SUTUNLAR.map((c) => <td key={c.k} className="sayi"><Hucre k={c.k} t={k.bu_ay} plan={planlar[k.plan]} kotalar={k.kotalar} /><span className="hucre-alt soluk t-kucuk" style={{ display: "block" }}>({sayiTr(k.onceki_ay[c.k])})</span></td>)}
                  <td className="sayi"><svg className="satir-ok" width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M7 4l6 6-6 6"/></svg></td>
                </tr>))}
              <tr className="toplam"><td className="ad">Toplam</td><td></td>{KULLANIM_SUTUNLAR.map((c) => <td key={c.k} className="sayi"><Hucre k={c.k} t={toplam} /><span className="hucre-alt soluk t-kucuk" style={{ display: "block", fontWeight: 400 }}>({sayiTr(onceki[c.k])})</span></td>)}<td></td></tr>
            </tbody>
          </table></div>)}
      </Kart>
    </Sayfa>
  );
}

function KullanimDetay({ kiraci, ay, geri }: { kiraci: KullanimKiraci; ay: string; geri: () => void }) {
  const [g, setG] = useState<KullanimGunler | null>(null); const [hata, setHata] = useState<string | null>(null);
  useEffect(() => { yonetim.kullanimGunler(kiraci.id, ay).then(setG).catch((e) => setHata(mesajCikar(e))); }, [kiraci.id, ay]);
  return (
    <Sayfa baslik={kiraci.ad} alt={`${ayAdi(ay)} günlük kullanım; ${kiraci.plan} planı`} sag={<span className="cip"><Meta items={[`${sayiTr(kiraci.etkin_anahtar)} etkin anahtar`, `${sayiTr(kiraci.etkin_webhook)} webhook`]} /></span>}>
      <GeriBag ad="Kullanım" onClick={geri} />
      <Hata m={hata} />
      <Kart baslik="Günlük kırılım" alt="yalnız kaydı olan günler; SCADA saati veri gününe göre, diğerleri işlem gününe göre (UTC)">
        {!g ? <SayfaIskeleti kpi={0} kart={1} /> : g.gunler.length === 0 ? <Bos bas="Bu ay kayıt yok." /> : (
          <div className="grafik-kaydir tablo-sabit"><table className="veri sayisal santral plat-birim-alt">
            <thead><tr><th scope="col">Gün</th>{KULLANIM_SUTUNLAR.map((c) => <th key={c.k} scope="col" className="sayi">{c.ad}{c.birim && <span className="birim">{c.birim}</span>}</th>)}</tr></thead>
            <tbody>{g.gunler.map((d) => (<tr key={d.gun}><td className="ad">{new Date(d.gun + "T00:00:00Z").toLocaleDateString("tr-TR", { timeZone: "UTC" })}</td>
              {KULLANIM_SUTUNLAR.map((c) => <td key={c.k} className="sayi"><Hucre k={c.k} t={d} /></td>)}</tr>))}</tbody>
          </table></div>)}
      </Kart>
    </Sayfa>
  );
}

/** Müşteri detayında «Bu ay kullanım» kartı: günlük kırılımın toplamı (aynı uç). */
export function KullanimKarti({ tenantId }: { tenantId: string }) {
  const [g, setG] = useState<KullanimGunler | null | "hata">(null);
  useEffect(() => { yonetim.kullanimGunler(tenantId).then(setG).catch(() => setG("hata")); }, [tenantId]);
  const t = g && g !== "hata" ? g.gunler.reduce((a, d) => topla(a, d), BOS) : BOS;
  return (
    <Kart baslik="Bu ay kullanım" alt={g && g !== "hata" ? `${ayAdi(g.ay)}; ayrıntı Kullanım sayfasında` : undefined}>
      {g === null ? <SayfaIskeleti kpi={0} kart={1} /> : g === "hata" ? <Bos bas="Kullanım verisi alınamadı." /> : (
        <div className="ui"><ParametreTablosu aria-label="Bu ayın kullanım sayımları" satirlar={KULLANIM_SUTUNLAR.map((c) => ({ kod: c.k, ad: `${c.ad}${c.birim ? ` (${c.birim})` : ""}`, deger: <Hucre k={c.k} t={t} /> }))} /></div>)}
    </Kart>
  );
}
