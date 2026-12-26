import { Fragment, useEffect, useState } from "react";
import { api, rolum, bellektenOku } from "../../api/client";
import type { PiyasaDurum, TakimUyesi, ApiAnahtar, Webhook, SantralKisa, DenetimKaydi, KurulusAyarlar } from "../../api/types";
import { Kart, Sayfa, sayiTr, gucTr, SayfaIskeleti } from "./parcalar";
import { Meta } from "../../lib/Meta";
import { AboneliginizKarti, ModulNotu } from "./Abonelik";   // v2.609 (Faz 6 F6-D)
import { alanAdi, denetimOzet } from "../../lib/denetimOzet";   // 26.12.2026: çip duvarı yerine okunur özet + Ek I anahtar–değer listesi (platform AyrintiCipleri kullanmaya devam eder)
import { eylemAdi } from "../../lib/sozluk";   // 16.11: eylem kodu müşteri dilinde, kod yanında (denetlenebilirlik)
import { Secici } from "../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

/** 23.10 sekizinci tur — kapsam tanımlayıcısının kullanıcı dili (değer ve yetki anlamı aynı; bilinmeyen kapsam kodla kalır). */
const KAPSAM_AD: Record<string, string> = { "tahmin:oku": "Tahmin okuma", "kgup:oku": "KGÜP programı okuma",
  "gerceklesen:oku": "Gerçekleşen üretim okuma", "alarm:oku": "Alarm okuma", "rapor:indir": "Dönem raporu indirme", "gerceklesen:yaz": "Üretim dosyası itme (CSV/XLSX)", "santral:yaz": "Santral ayarı yazma",
  "veri_kalitesi:oku": "Veri kalitesi okuma", "portfoy:oku": "Portföy okuma", "finans:oku": "Finansal etki okuma" };   // G3-C (U-20): v2.603 kapsamları ham kodla kalıyordu   // v2.528 (P10): rezerve kapsamlar canlı

/** 26.10 Faz 6 — KURULUŞ: Portföy'den taşınan yönetim kartları (Dış erişim, Hesap ve ekip, Santral arşivi — v2.608 F5-A: Kuruluşlar arası paylaşım kendi sayfasına, Paylasim.tsx —
 *  bileşenler ve mantıkları AYNEN), + müşteri içi denetim izi (yalnız yönetici) + «yöneticiler için 2FA zorunlu» politikası.
 *  Portföy artık yalnız analitik. Yazma kontrolleri rolle (admin/editor) gizli — kural değişmedi. */
export function Kurulus({ santralYenile }: { santralYenile?: () => void }) {
  const [santraller, setSantraller] = useState<{ id: string; ad: string }[]>([]);
  useEffect(() => { api.santraller().then((l: SantralKisa[]) => setSantraller(l.map((s) => ({ id: s.id, ad: s.name })))).catch(() => {}); }, []);
  const yonetici = rolum() === "admin";
  return (
    <Sayfa baslik="Ayarlar" alt="Hesap ve ekip, güvenlik politikası, dış erişim, santral arşivi ve denetim izi. Kuruluşlar arası paylaşım kendi sayfasında (Yönetim › Paylaşım).">
      <AboneliginizKarti />   {/* v2.609 (Faz 6 F6-D) */}
      <HesapVeEkip />
      {yonetici && <Politika />}
      {yonetici && <PiyasaVerisi />}
      {yonetici && <ModulNotu kod="dis_api" />}
      {yonetici && <DisErisim santraller={santraller} />}
      {yonetici && <SantralArsivi santralYenile={santralYenile} />}
      {yonetici && <KurulusDenetim />}
    </Sayfa>
  );
}

/** v2.507 (04 #12, karar gerektirmeyen kısım) — piyasa verisi bağlantısının DURUMU: EPİAŞ kimliği tanımlı mı, kaç saat fiyat ve
 *  sistem yönü var, son fiyat saati. Kimlik sunucu ayarında tutulur; panelden girilmez (sır saklama kararı ayrı). */
function PiyasaVerisi() {
  const [d, setD] = useState<PiyasaDurum | null | undefined>(undefined);
  useEffect(() => { api.piyasaDurum().then(setD).catch(() => setD(null)); }, []);
  const zaman = (t: string | null) => t ? new Date(t).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }) : "—";
  return (
    <Kart baslik="EPİAŞ piyasa verisi bağlantısı" alt="Şeffaflık Platformu'ndan saatlik PTF, SMF ve sistem yönü; uzlaştırma kartları bu veriyle hesaplanır, bağlantı yoksa senaryo fiyatı kullanılır ve ekranda yazılır"
      sag={d ? <span className={`rozet ${d.kimlik ? "rozet-ok" : "rozet-uyari"} rozet-kucuk`}>{d.kimlik ? "kimlik tanımlı" : "kimlik tanımlı değil"}</span> : undefined}>
      {d === undefined ? <SayfaIskeleti kpi={0} kart={1} /> : !d ? <p className="soluk" style={{ margin: 0 }}>Durum alınamadı.</p> : (
        <ul className="tanim-listesi" style={{ marginTop: 0, paddingTop: 0, borderTop: 0 }}>
          <li><b>Saatlik fiyat</b><span>{sayiTr(d.saat)} saat PTF ve SMF</span></li>
          <li><b>Sistem yönü</b><span>{sayiTr(d.yon_saat ?? 0)} saat</span></li>
          <li><b>Son fiyat</b><span>{zaman(d.son_fiyat)}</span></li>
          <li><b>Bağlantı yoksa</b><span>{d.senaryo.ad}: PTF {sayiTr(d.senaryo.ptf, 2)} · SMF {sayiTr(d.senaryo.smf, 2)} TL/MWh; ekranda «senaryo fiyatı» rozeti görünür</span></li>
          <li><b>Kimlik</b><span className="soluk">Sunucu ayarında tutulur; değiştirmek için PVQuant ekibine yazın.</span></li>
        </ul>)}
    </Kart>
  );
}

/** 26.10 Faz 6 (O7) — isteğe bağlı politika; açınca 2FA'sız yöneticiler bir sonraki istekte kurulum ekranına düşer. */
function Politika() {
  const [a, setA] = useState<KurulusAyarlar | null>(null); const [hata, setHata] = useState<string | null>(null);
  useEffect(() => { api.kurulusAyarlar().then(setA).catch((e) => setHata(String((e as Error).message ?? e))); }, []);
  return (
    <Kart baslik="Güvenlik politikası" alt="Yöneticiler için iki adımlı doğrulama; editör ve izleyici etkilenmez">
      {hata && <p role="alert" className="giris-hata" style={{ marginTop: 0 }}>{hata}</p>}
      {!a ? <SayfaIskeleti kpi={0} kart={1} /> : (
        <label className="ayar-onay" style={{ display: "inline-flex", alignItems: "center", gap: 10, cursor: "pointer" }}>
          <input type="checkbox" checked={a.yonetici_2fa_zorunlu}
            onChange={(e) => api.kurulusAyarGuncelle(e.target.checked).then(setA).catch((er) => setHata(String((er as Error).message ?? er)))} />
          <span>Yöneticiler için iki adımlı doğrulama zorunlu
            <span className="soluk t-ikincil" style={{ display: "block" }}>
              {a.yonetici_2fa_zorunlu
                ? (a.iki_adimsiz_yonetici > 0 ? `${sayiTr(a.iki_adimsiz_yonetici)} yönetici henüz kurmadı; bir sonraki girişte kurulum ekranını görür.` : "Tüm yöneticilerde açık.")
                : (a.iki_adimsiz_yonetici > 0 ? `${sayiTr(a.iki_adimsiz_yonetici)} yöneticide 2FA kapalı.` : "Tüm yöneticilerde 2FA zaten açık.")}
            </span></span>
        </label>)}
    </Kart>
  );
}

/** Müşteri içi denetim izi — kendi ekibinizin eylemleri ve platformun bu müşteride yaptıkları.
 *  26.12.2026 (ürün sahibi canlı denetimi): Solargis teknik tablosu — dört sütun (Zaman · İşlem · Kullanıcı · Ayrıntı), sabit başlık satırı,
 *  işlem adı müşteri dilinde ve kod ikincil satırda, ayrıntı tek özet satırı (kısaltma yok) + çok alanlı kayıtta «Ayrıntı» açılır listesi.
 *  Veri aynı uçtan (/v1/kurulus/denetim), hiçbir alan atılmaz. */
function KurulusDenetim() {
  const [liste, setListe] = useState<DenetimKaydi[] | null>(null); const [hata, setHata] = useState<string | null>(null);
  const getir = (onceId?: number) => api.kurulusDenetim(onceId).then((r) => setListe((e) => onceId && e ? [...e, ...r.kayitlar] : r.kayitlar)).catch((e) => setHata(String((e as Error).message ?? e)));
  useEffect(() => { void getir(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const zaman = (t: string) => new Date(t).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" });
  return (
    <Kart baslik="Denetim izi" alt="Girişler, ekip ve ayar değişiklikleri; «platform» satırları PVQuant personelinin bu kuruluşta yaptıklarıdır (görüntüleme dahil)"
      sag={liste ? <span className="cip"><Meta items={[`${sayiTr(liste.length)} kayıt`]} /></span> : undefined}>
      {hata && <p role="alert" className="giris-hata" style={{ marginTop: 0 }}>{hata}</p>}
      {!liste ? <SayfaIskeleti kpi={0} kart={1} /> : liste.length === 0 ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Henüz kayıt yok.</p> : (<>
        <div className="grafik-kaydir tablo-sabit dk-tablo"><table className="veri">
          <thead><tr><th scope="col" style={{ textAlign: "left" }}>Zaman</th><th scope="col" style={{ textAlign: "left" }}>İşlem</th><th scope="col" style={{ textAlign: "left" }}>Kullanıcı</th><th scope="col" style={{ textAlign: "left" }}>Ayrıntı</th></tr></thead>
          <tbody>{liste.map((k) => <DenetimSatiri key={k.id} k={k} zaman={zaman(k.zaman)} />)}</tbody>
        </table></div>
        {liste.length >= 100 && <button className="dugme kucuk" style={{ marginTop: 12 }} onClick={() => getir(liste[liste.length - 1].id)}>Daha eski</button>}
      </>)}
    </Kart>
  );
}

/** Tek denetim satırı: işlem adı (sözlük) + «ekibiniz / platform · kod» ikincil satırı; ayrıntı özeti ve gerekirse tam liste. */
function DenetimSatiri({ k, zaman }: { k: DenetimKaydi; zaman: string }) {
  const ad = eylemAdi(k.eylem); const { ozet, kalan, toplam } = denetimOzet(k.ayrinti);
  return (
    <tr>
      <td className="dk-zaman" style={{ textAlign: "left" }}>{zaman}</td>
      <td style={{ textAlign: "left" }}>
        <span className="dk-islem">{ad}</span>
        <span className="dk-kod">{k.kapsam === "musteri" ? "ekibiniz" : "platform"}{ad !== k.eylem && <> · <span className="kod-duz">{k.eylem}</span></>}</span>
      </td>
      <td style={{ textAlign: "left" }}>{k.aktor_eposta ?? (k.kapsam === "platform" ? "PVQuant" : "—")}</td>
      <td className="dk-ayrinti-hucre" style={{ textAlign: "left" }}>
        {toplam === 0 ? <span className="soluk">—</span> : (
          <span className="dk-ozet">{ozet.map(([ad2, deger], i) => <span key={ad2}>{i > 0 && <i> · </i>}<b>{alanAdi(ad2)}:</b> {deger}</span>)}</span>)}
        {kalan.length > 0 && (
          <details className="dk-ayrinti"><summary>Ayrıntı ({sayiTr(toplam)} alan)</summary>
            <dl className="dk-liste">{kalan.map(([ad2, deger]) => <Fragment key={ad2}><dt>{alanAdi(ad2)}</dt><dd>{deger}</dd></Fragment>)}</dl>
          </details>)}
      </td>
    </tr>
  );
}

/** API ucu çipi — tıklanınca yolu panoya kopyalar (yalnız istemci); geri bildirim çipin içinde ve aria-live ile. */
function UcKopyala({ yol }: { yol: string }) {
  const [durum, setDurum] = useState<"" | "kopyalandı" | "kopyalanamadı">("");
  const bildir = (d: "kopyalandı" | "kopyalanamadı") => { setDurum(d); setTimeout(() => setDurum(""), 1600); };
  // pano API'si reddederse (izin/iframe) eski yol: geçici textarea + execCommand; ikisi de olmazsa dürüst geri bildirim
  const kopyala = async () => {
    try { await navigator.clipboard.writeText(yol); bildir("kopyalandı"); return; } catch { /* aşağıya düş */ }
    try {
      const ta = document.createElement("textarea"); ta.value = yol; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select(); const ok = document.execCommand("copy"); ta.remove(); bildir(ok ? "kopyalandı" : "kopyalanamadı");
    } catch { bildir("kopyalanamadı"); }
  };
  return (
    <button type="button" className={`cip cip-kod uc-kopyala${durum === "kopyalandı" ? " kopyalandi" : ""}`} title="Yolu kopyala" onClick={kopyala}>
      <span>{yol}</span>
      <svg aria-hidden="true" width="13" height="13" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
        <rect x="4.5" y="4.5" width="7.5" height="7.5" rx="1.5" /><path d="M9.5 4.5V3a1.5 1.5 0 0 0-1.5-1.5H3A1.5 1.5 0 0 0 1.5 3v5A1.5 1.5 0 0 0 3 9.5h1.5" />
      </svg>
      <span className="uc-geri" aria-live="polite">{durum}</span>
    </button>
  );
}

/** v2.264 (Dalga 5.16) — Dış erişim: API anahtarları + webhook alıcıları. Yalnız admin görür.
 *  Anahtar ve webhook sırrı YALNIZ üretildiği anda gösterilir; sunucu sırrı geri veremez. */
function DisErisim({ santraller }: { santraller: { id: string; ad: string }[] }) {
  // 24.10: dönüşte bellekteki son listeyle başlar — «Henüz anahtar yok» yanıp sönmesi biter; yenile() tazeler
  const [anahtarlar, setAnahtarlar] = useState<ApiAnahtar[]>(() => bellektenOku<{ anahtarlar: ApiAnahtar[] }>("/v1/api-anahtarlari")?.anahtarlar ?? []);
  const [kapsamlar, setKapsamlar] = useState<string[]>(() => bellektenOku<{ kapsamlar: string[] }>("/v1/api-anahtarlari")?.kapsamlar ?? []);
  const [kapsamAciklama, setKapsamAciklama] = useState<Record<string, string>>(() => bellektenOku<{ kapsam_aciklama?: Record<string, string> }>("/v1/api-anahtarlari")?.kapsam_aciklama ?? {});
  const [webhooklar, setWebhooklar] = useState<Webhook[]>(() => bellektenOku<{ webhooklar: Webhook[] }>("/v1/webhooklar")?.webhooklar ?? []);
  const [ad, setAd] = useState(""); const [secili, setSecili] = useState<string[]>(["tahmin:oku"]);
  const [yeniAnahtar, setYeniAnahtar] = useState<string | null>(null);
  const [url, setUrl] = useState(""); const [whSantral, setWhSantral] = useState<string>("");
  const [yeniSir, setYeniSir] = useState<string | null>(null);
  const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  const yenile = () => {
    api.apiAnahtarlari().then((r) => { setAnahtarlar(r.anahtarlar); setKapsamlar(r.kapsamlar); setKapsamAciklama(r.kapsam_aciklama ?? {}); }).catch((e) => setHata(String(e.message ?? e)));
    api.webhooklar().then((r) => setWebhooklar(r.webhooklar)).catch(() => {});
  };
  useEffect(yenile, []);
  const tarih = (s: string | null) => s ? new Date(s).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }) : "—";
  const dene = async (fn: () => Promise<unknown>) => { setHata(null); setMesaj(null); try { await fn(); yenile(); } catch (e) { setHata(String((e as Error).message ?? e)); } };
  const docs = api.docsAdresi();
  return (
    <Kart baslik="Dış erişim"
          sag={<span style={{ display: "flex", gap: 6 }}><span className="cip">yalnız yönetici</span>
                {docs ? <a className="cip" href={docs} target="_blank" rel="noreferrer">OpenAPI şeması ↗</a> : <span className="cip">örnek kip</span>}</span>}>
      <p className="soluk t-ikincil" style={{ margin: "0 0 14px", maxWidth: "100ch" }}>
        Müşteri sistemleri tahmini <span className="kod">X-API-Key</span> başlığıyla çeker; sabah tahmini üretildikten sonra webhook alıcılarına imzalı bildirim gider.
        Anahtar ve sır yalnız üretildiği anda görünür; sunucu yalnız özetini saklar.
      </p>
      {hata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>{hata}</p>}
      {mesaj && <p className="ayar-durum ok" style={{ margin: "0 0 8px" }}>{mesaj}</p>}
      {/* 23.10 sekizinci tur: iki sütun 28 px oluk; formlar açık ızgara şablonlu (.form-anahtar / .form-webhook): etiketler
          aynı hizada, düğme son sütunda; ≤700 px tek sütun. Kapsam onayları insan diliyle etiket + küçük kod (değer aynı). */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(340px, 100%), 1fr))", gap: "20px 28px" }}>
        <div>
          <div className="etiket-ust">API anahtarları</div>
          {anahtarlar.length === 0 ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Henüz anahtar yok.</p> : (
            <div className="grafik-kaydir"><table className="veri dar">
              <thead><tr><th>Ad</th><th>Önek</th><th>Kapsam</th><th>Son kullanım</th><th>Durum</th><th></th></tr></thead>
              <tbody className="mono">{anahtarlar.map((k) => (
                <tr key={k.id} style={{ opacity: k.iptal ? 0.5 : 1 }}>
                  <td>{k.ad ?? "—"}</td><td>pvq_{k.prefix}…</td><td>{k.kapsamlar.join(", ")}</td><td>{tarih(k.son_kullanim)}</td>
                  <td>{k.iptal ? "iptal" : k.expires_at && new Date(k.expires_at) < new Date() ? "süresi doldu" : "etkin"}</td>
                  <td>{!k.iptal && <button className="dugme kucuk" onClick={() => dene(() => api.apiAnahtarIptal(k.id))}>İptal et</button>}</td>
                </tr>))}</tbody>
            </table></div>
          )}
          {/* 23.10 beşinci tur: form ızgarası — etiket üstte, onay grubu ve düğme kontrol satırıyla hizalı */}
          <form className="form-izgara form-anahtar"
                onSubmit={(e) => { e.preventDefault(); dene(async () => { const r = await api.apiAnahtarUret(ad, secili, null); setYeniAnahtar(r.anahtar); setAd(""); }); }}>
            <label className="girdi-etiket">Anahtar adı
              <input className="girdi" value={ad} onChange={(e) => setAd(e.target.value)} placeholder="ör. ticaret masası" /></label>
            <div className="girdi-etiket">Kapsam
              <div className="onay-grubu">
                {kapsamlar.map((k) => (
                  <label key={k} className="ayar-onay onay-kapsam">
                    <input type="checkbox" checked={secili.includes(k)} onChange={(e) => setSecili(e.target.checked ? [...secili, k] : secili.filter((x) => x !== k))} />
                    <span className="onay-metin" title={kapsamAciklama[k] ?? undefined}><span className="onay-ad">{KAPSAM_AD[k] ?? k}</span><span className="kod">{k}</span></span>
                  </label>))}
              </div>
            </div>
            <button className="dugme" type="submit" disabled={secili.length === 0}>Anahtar üret</button>
          </form>
          {yeniAnahtar && (
            <div style={{ marginTop: 10, padding: 10, border: "1px solid var(--kenar)", borderRadius: "var(--rk)", background: "var(--yuzey2)" }}>
              <div className="t-ikincil" style={{ marginBottom: 4 }}>Yeni anahtar: <strong>bir daha gösterilmez</strong>, şimdi kopyalayın:</div>
              <code className="mono t-kod" style={{ wordBreak: "break-all", userSelect: "all" }}>{yeniAnahtar}</code>
              <div style={{ marginTop: 6 }}><button className="dugme kucuk" onClick={() => { navigator.clipboard?.writeText(yeniAnahtar).then(() => setMesaj("Anahtar panoya kopyalandı.")).catch(() => {}); }}>Kopyala</button>
                <button className="dugme kucuk" style={{ marginLeft: 6 }} onClick={() => setYeniAnahtar(null)}>Kapat</button></div>
            </div>)}
        </div>
        <div>
          <div className="etiket-ust" style={{ marginBottom: 2 }}>Webhook alıcıları</div>
          <p className="soluk t-ikincil" style={{ margin: "0 0 10px" }}>Olaylar: tahmin.yeni ve alarm.yeni. Önceden eklenen alıcılar yalnız tahmin.yeni alır.</p>   {/* G3-C (U-20): eyebrow'da cümle yok */}
          {webhooklar.length === 0 ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Henüz alıcı yok.</p> : (
            <div className="grafik-kaydir"><table className="veri dar">
              <thead><tr><th>Adres</th><th>Santral</th><th>Son gönderim</th><th>Durum</th><th></th></tr></thead>
              <tbody className="mono">{webhooklar.map((w) => (
                <tr key={w.id}>
                  <td style={{ maxWidth: 220, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={w.url}>{w.url}</td>
                  <td>{w.santral ?? "tümü"}</td><td>{tarih(w.son_gonderim)}</td>
                  <td style={{ color: w.son_durum != null && !(w.son_durum >= 200 && w.son_durum < 300) ? "var(--uyari-metin)" : undefined }}>
                    {w.son_durum == null ? "—" : w.son_durum === 0 ? "ulaşılamadı" : `HTTP ${w.son_durum}`}{w.hata_sayisi > 0 ? ` (${sayiTr(w.hata_sayisi)} hata)` : ""}</td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    <button className="dugme kucuk" onClick={() => dene(async () => { const r = await api.webhookDene(w.id); setMesaj(r.ok ? `Deneme ulaştı (HTTP ${r.durum}).` : `Deneme başarısız (${r.durum === 0 ? "ulaşılamadı" : "HTTP " + r.durum}).`); })}>Dene</button>
                    <button className="dugme kucuk" style={{ marginLeft: 4 }} onClick={() => dene(() => api.webhookSil(w.id))}>Sil</button>
                  </td>
                </tr>))}</tbody>
            </table></div>
          )}
          <form className="form-izgara form-webhook"
                onSubmit={(e) => { e.preventDefault(); dene(async () => { const r = await api.webhookEkle(url, whSantral || null); setYeniSir(r.secret); setUrl(""); }); }}>
            <label className="girdi-etiket">Alıcı adresi
              <input className="girdi mono" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…/pvquant-webhook" required /></label>
            <label className="girdi-etiket">Kapsam
              <Secici className="girdi" value={whSantral} onChange={(e) => setWhSantral(e.target.value)}>
                <option value="">tüm santraller</option>
                {santraller.map((s) => <option key={s.id} value={s.id}>{s.ad}</option>)}
              </Secici></label>
            <button className="dugme" type="submit">Alıcı ekle</button>
          </form>
          {yeniSir && (
            <div style={{ marginTop: 10, padding: 10, border: "1px solid var(--kenar)", borderRadius: "var(--rk)" }}>
              <div className="t-ikincil" style={{ marginBottom: 4 }}>İmza sırrı: <strong>bir daha gösterilmez</strong>; alıcı <span className="mono">X-PVQ-Signature</span> başlığını bununla doğrular:</div>
              <code className="mono t-kod" style={{ wordBreak: "break-all", userSelect: "all" }}>{yeniSir}</code>
              <div style={{ marginTop: 6 }}><button className="dugme kucuk" onClick={() => setYeniSir(null)}>Kapat</button></div>
            </div>)}
        </div>
      </div>
      {/* 23.10 sekizinci tur: uç yolları düz paragraf içindeki satır içi kod yerine hap çipleri (.cip-kod — santral
          arşivinin hap düğmeleriyle aynı aile: --kenar çerçeve, 999 köşe, Inter Tight/mono); notlar ayrı ikincil satır.
          Yollar, sınır ve belge yolu aynen; tıklanabilir bağlantı yoktu, eklenmedi. */}
      <div className="uc-listesi">
        <div className="etiket-ust">API uçları</div>
        <div className="uc-sira">
          <UcKopyala yol="/v1/dis/santraller" />
          <UcKopyala yol="/v1/dis/santral/{id}/tahmin" />
          <UcKopyala yol="/v1/dis/santral/{id}/kgup" />
          <UcKopyala yol="/v1/dis/santral/{id}/kgup/surumler" />
          <UcKopyala yol="/v1/dis/santral/{id}/gerceklesen" />
          <UcKopyala yol="/v1/dis/santral/{id}/alarmlar" />
          <UcKopyala yol="/v1/dis/santral/{id}/rapor-donem" />
          <UcKopyala yol="/v1/dis/santral/{id}/ayarlar" />
        </div>
        <ul className="tanim-listesi">
          <li><b>Önbellek</b>tahmin ucu ETag ile 304 döner.</li>
          <li><b>Oran sınırı</b>dakikada 120 istek.</li>
          <li><b>Belge</b><span>başlıktaki OpenAPI şeması; ayrıntılı kılavuz (<span className="kod">dis-api.md</span>) ekibimizden istenir</span></li>   {/* 16.11: depo yolu müşteriye açık değil (canlıda SPA yedeği dönüyor) */}
        </ul>
      </div>
    </Kart>
  );
}




/** v2.299 — hesap ve ekip: parola değişimi herkese, ekip yönetimi yalnız yöneticiye.
 *  Geçici parola API anahtarı kalıbıyla YALNIZ bir kez gösterilir; sunucu özet saklar. */
export function IkiAdimBolumu() {
  // v2.338: kullanıcının kendi 2FA'sı — kur/onayla, kapat, kurtarma yenile.
  const [durum, setDurum] = useState<{ aktif: boolean; kalan_kurtarma: number } | null>(() => bellektenOku<{ aktif: boolean; kalan_kurtarma: number }>("/v1/iki-adim") ?? null);   // 24.10: bayat-önce
  const [kurulum, setKurulum] = useState<{ secret: string; qr_svg: string } | null>(null);
  const [kod, setKod] = useState("");
  const [kurtarma, setKurtarma] = useState<string[] | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  const [mesaj, setMesaj] = useState<string | null>(null);
  const [kapatKod, setKapatKod] = useState(""); const [kapatAcik, setKapatAcik] = useState(false);
  const yenile = () => api.ikiAdimDurum().then(setDurum).catch(() => {});
  useEffect(() => { yenile(); }, []);
  const dene = async (fn: () => Promise<void>) => {
    setHata(null); setMesaj(null);
    try { await fn(); } catch (e) { setHata(String((e as Error).message ?? e)); }
  };
  return (
    <div className="alt-bolum">
      <div className="etiket-ust">İki adımlı doğrulama{" "}
        {durum && <span className={`rozet ${durum.aktif ? "rozet-ok" : ""}`} style={{ marginLeft: 8, letterSpacing: 0, textTransform: "none", ...(durum.aktif ? {} : { background: "var(--yuzey)", color: "var(--soluk)" }) }}>{durum.aktif ? "açık" : "kapalı"}</span>}</div>
      {hata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>{hata}</p>}
      {mesaj && <p className="ayar-durum ok" style={{ margin: "0 0 8px" }}>{mesaj}</p>}

      {kurtarma ? (
        <div style={{ padding: 12, border: "1px solid var(--kenar)", borderRadius: "var(--rk)", background: "var(--yuzey2)" }}>
          <p className="t-ikincil" style={{ margin: "0 0 8px", lineHeight: 1.6 }}>
            <strong>Kurtarma kodları bir daha gösterilmez.</strong> Telefonunuzu
            kaybederseniz her biri bir kez giriş sağlar. Güvenli bir yere kaydedin:</p>
          <div className="mono t-veri" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "4px 16px", userSelect: "all" }}>
            {kurtarma.map((k) => <span key={k}>{k}</span>)}
          </div>
          <button className="dugme kucuk" style={{ marginTop: 10 }}
            onClick={() => { setKurtarma(null); setKod(""); yenile(); }}>Kaydettim, kapat</button>
        </div>
      ) : kurulum ? (
        <div>
          <p className="t-ikincil" style={{ margin: "0 0 10px", lineHeight: 1.6 }}>
            Authenticator uygulamanızla (Google Authenticator, 1Password, Authy…)
            QR'ı okutun ya da anahtarı elle girin, sonra üretilen 6 haneli kodu yazın:</p>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "flex-start" }}>
            <div style={{ width: 160, height: 160, background: "#fff", padding: 8 }}
              dangerouslySetInnerHTML={{ __html: kurulum.qr_svg }} />
            <div>
              <div className="t-ikincil" style={{ color: "var(--soluk)" }}>Elle giriş anahtarı</div>
              <code className="mono t-kod" style={{ userSelect: "all", wordBreak: "break-all" }}>{kurulum.secret}</code>
            </div>
          </div>
          <form className="ayar-kontrol" style={{ marginTop: 10 }} onSubmit={(e) => { e.preventDefault();
            dene(async () => { const r = await api.ikiAdimDogrula(kod); setKurtarma(r.kurtarma_kodlari); setKurulum(null); }); }}>
            <label className="girdi-etiket">Uygulamadaki kod
              <input className="girdi" inputMode="numeric" value={kod} onChange={(e) => setKod(e.target.value)} required /></label>
            <button className="dugme" type="submit">Doğrula ve aç</button>
            <button className="dugme" type="button" onClick={() => { setKurulum(null); setKod(""); }}>Vazgeç</button>
          </form>
        </div>
      ) : durum?.aktif ? (
        <div>
          <p className="t-ikincil" style={{ margin: "0 0 8px" }}>
            Açık. Kalan kurtarma kodu: <strong>{durum.kalan_kurtarma}</strong></p>
          {!kapatAcik ? (
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="dugme kucuk" onClick={() => setKapatAcik(true)}>Kapat</button>
              <button className="dugme kucuk"
                onClick={() => dene(async () => { const r = await api.ikiAdimKurtarmaYenile(
                  prompt("Yenilemek için uygulamadaki 6 haneli kodu ya da bir kurtarma kodunu girin:") || "");
                  setKurtarma(r.kurtarma_kodlari); })}>Kurtarma kodlarını yenile</button>
            </div>
          ) : (
            <form className="ayar-kontrol" onSubmit={(e) => { e.preventDefault();
              dene(async () => { await api.ikiAdimKapat(kapatKod); setKapatAcik(false); setKapatKod("");
                setMesaj("İki adımlı doğrulama kapatıldı."); yenile(); }); }}>
              <label className="girdi-etiket">Kapatmak için kod
                <input className="girdi" value={kapatKod} onChange={(e) => setKapatKod(e.target.value)} required /></label>
              <button className="dugme" type="submit">Kapat</button>
              <button className="dugme" type="button" onClick={() => { setKapatAcik(false); setKapatKod(""); }}>Vazgeç</button>
            </form>
          )}
        </div>
      ) : (
        <div>
          <p className="t-ikincil" style={{ margin: "0 0 8px", color: "var(--ikincil)", lineHeight: 1.6 }}>
            Kapalı. Açtığınızda girişte parolanıza ek olarak authenticator
            uygulamanızdaki 6 haneli kod istenir.</p>
          <button className="dugme" onClick={() => dene(async () => {
            const r = await api.ikiAdimBaslat(); setKurulum({ secret: r.secret, qr_svg: r.qr_svg }); })}>
            İki adımlı doğrulamayı aç</button>
        </div>
      )}
    </div>
  );
}

function HesapVeEkip() {
  const [uyeler, setUyeler] = useState<TakimUyesi[]>(() => bellektenOku<{ uyeler: TakimUyesi[] }>("/v1/takim")?.uyeler ?? []);   // 24.10: bayat-önce
  const [roller, setRoller] = useState<string[]>(() => bellektenOku<{ roller: string[] }>("/v1/takim")?.roller ?? []);
  const [eposta, setEposta] = useState(""); const [rol, setRol] = useState("viewer");
  const [gecici, setGecici] = useState<{ email: string; parola: string } | null>(null);
  const [eski, setEski] = useState(""); const [yeni, setYeni] = useState("");
  const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  const yonetici = rolum() === "admin";
  const yenile = () => { if (yonetici) api.takim().then((r) => { setUyeler(r.uyeler); setRoller(r.roller); }).catch(() => {}); };
  useEffect(yenile, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const dene = async (fn: () => Promise<void>) => {
    setHata(null); setMesaj(null);
    try { await fn(); yenile(); } catch (e) { setHata(String((e as Error).message ?? e)); }
  };
  const tarih = (t: string | null) => t ? new Date(t).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }) : "—";
  return (
    <Kart baslik="Hesap ve ekip" sag={<span className="cip"><Meta items={["parola herkese", "üye yönetimi yalnız yönetici"]} /></span>}>
      {hata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>{hata}</p>}
      {mesaj && <p className="ayar-durum ok" style={{ margin: "0 0 8px" }}>{mesaj}</p>}
      <div className="etiket-ust">Parolamı değiştir</div>
      <form className="form-izgara" onSubmit={(e) => { e.preventDefault();
              dene(async () => { await api.parolaDegistir(eski, yeni); setEski(""); setYeni(""); setMesaj("Parolanız değiştirildi."); }); }}>
        <label className="girdi-etiket">Mevcut parola
          <input className="girdi" type="password" autoComplete="current-password" value={eski} onChange={(e) => setEski(e.target.value)} required /></label>
        <label className="girdi-etiket">Yeni parola (en az 10 karakter)
          <input className="girdi" type="password" autoComplete="new-password" minLength={10} value={yeni} onChange={(e) => setYeni(e.target.value)} required /></label>
        <button className="dugme" type="submit">Değiştir</button>
      </form>
      <IkiAdimBolumu />
      {yonetici && (
        <div className="alt-bolum">
          <div className="etiket-ust">Ekip</div>
          {uyeler.length > 0 && (
            <div className="grafik-kaydir"><table className="veri sayisal">
              <thead><tr><th>E-posta</th><th>Rol</th><th>Son giriş</th><th>Durum</th><th>2FA</th><th></th></tr></thead>
              <tbody>{uyeler.map((u) => (
                <tr key={u.id} style={{ opacity: u.aktif ? 1 : 0.5 }}>
                  <td>{u.email}</td>
                  <td><Secici className="girdi kucuk" value={u.rol}
                        onChange={(e) => dene(async () => { await api.takimGuncelle(u.id, { rol: e.target.value }); setMesaj("Rol güncellendi."); })}>
                        {roller.map((r) => <option key={r} value={r}>{r === "admin" ? "yönetici" : r === "editor" ? "editör" : "izleyici"}</option>)}
                      </Secici></td>
                  <td>{tarih(u.son_giris)}</td>
                  <td>{u.aktif ? <span className="rozet rozet-ok">etkin</span> : <span className="rozet" style={{ background: "var(--yuzey)", color: "var(--soluk)" }}>pasif</span>}</td>
                  {/* v2.339: kilitlenme çıkışı — telefonunu ve kurtarma kodlarını
                      birlikte kaybeden üyenin 2FA'sını yönetici kapatabilir */}
                  <td>{u.iki_adim ? (
                    <span className="islem-onay" style={{ justifyContent: "flex-end" }}>
                      <span className="rozet rozet-ok">açık</span>
                      <button className="dugme kucuk"
                        onClick={() => { if (confirm(`${u.email} için iki adımlı doğrulama kapatılsın mı? Üye girişte yalnız parolasını kullanır ve dilerse yeniden kurar.`))
                          dene(async () => { await api.takimIkiAdimSifirla(u.id); setMesaj("Üyenin iki adımlı doğrulaması kapatıldı."); }); }}>
                        Sıfırla</button>
                    </span>
                  ) : <span className="soluk">kapalı</span>}</td>
                  {/* 23.10: pasifleştirme tehlikeli işlem dilinde (uyarı rengi, dolgu yok); davranış aynı */}
                  <td><button className={`dugme${u.aktif ? " dugme-tehlike" : ""}`} style={{ fontSize: 13 }}
                        onClick={() => dene(async () => { await api.takimGuncelle(u.id, { aktif: !u.aktif }); setMesaj(u.aktif ? "Üye pasifleştirildi; oturum açamaz." : "Üye yeniden etkin."); })}>
                        {u.aktif ? "Pasifleştir" : "Etkinleştir"}</button></td>
                </tr>))}</tbody>
            </table></div>
          )}
          {uyeler.length > 0 && <div className="etiket-ust" style={{ marginTop: 16 }}>Yeni üye</div>}
          <form className="form-izgara" style={{ marginTop: 6 }} onSubmit={(e) => { e.preventDefault();
                  dene(async () => { const r = await api.takimEkle(eposta, rol); setGecici({ email: r.email, parola: r.gecici_parola }); setEposta(""); }); }}>
            <label className="girdi-etiket">E-posta
              <input className="girdi" type="email" value={eposta} onChange={(e) => setEposta(e.target.value)} required /></label>
            <label className="girdi-etiket">Rol
              <Secici className="girdi" value={rol} onChange={(e) => setRol(e.target.value)}>
                <option value="viewer">izleyici</option><option value="editor">editör</option><option value="admin">yönetici</option>
              </Secici></label>
            <button className="dugme" type="submit">Üye ekle</button>
          </form>
          {gecici && (
            <div style={{ marginTop: 10, padding: 10, border: "1px solid var(--kenar)", borderRadius: "var(--rk)", background: "var(--yuzey2)" }}>
              <div className="t-ikincil" style={{ marginBottom: 4 }}>
                <span className="mono">{gecici.email}</span> için geçici parola: <strong>bir daha gösterilmez</strong>, güvenli kanaldan iletin; üye girişte kendi parolasını değiştirsin:</div>
              <code className="mono t-veri" style={{ userSelect: "all" }}>{gecici.parola}</code>
              <div style={{ marginTop: 6 }}><button className="dugme kucuk" onClick={() => setGecici(null)}>Kapat</button></div>
            </div>)}
          <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>
            Pasif üye oturum açamaz; kaydı ve geçmiş atamaları silinmez. Son etkin yönetici düşürülemez.
          </p>
        </div>
      )}
    </Kart>
  );
}


/** v2.303 — santral yaşam döngüsünün öbür ucu: arşivle (v2.54 sözleşmesi: SİLMEZ) ve geri al.
 *  Son etkin santral arşivlenemez — sunucu korur, panel dürüstçe iletir. */
function SantralArsivi({ santralYenile }: { santralYenile?: () => void }) {
  const [arsiv, setArsiv] = useState<{ id: string; name: string; capacity_kwp: number }[]>(() => bellektenOku<{ santraller: { id: string; name: string; capacity_kwp: number }[] }>("/v1/plants-arsiv")?.santraller ?? []);   // 24.10: bayat-önce
  const [etkin, setEtkin] = useState<{ id: string; name: string }[]>(() => (bellektenOku<{ id: string; name: string }[]>("/v1/plants") ?? []).map((x) => ({ id: x.id, name: x.name })));
  const [onayId, setOnayId] = useState<string | null>(null);
  const [hata, setHata] = useState<string | null>(null); const [mesaj, setMesaj] = useState<string | null>(null);
  const yenile = () => {
    api.santralArsivi().then((r) => setArsiv(r.santraller)).catch(() => {});
    api.santraller().then((l) => setEtkin(l.map((x) => ({ id: x.id, name: x.name })))).catch(() => {});
  };
  useEffect(yenile, []);
  const dene = async (fn: () => Promise<void>) => {
    setHata(null); setMesaj(null);
    try { await fn(); yenile(); santralYenile?.(); } catch (e) { setHata(String((e as Error).message ?? e)); }
  };
  if (etkin.length < 2 && arsiv.length === 0) return null;   // tek santral + boş arşiv: kart gereksiz
  return (
    <Kart baslik="Santral arşivi" sag={<span className="cip"><Meta items={["silmez", "veri denetim için durur"]} /></span>}>
      <p className="soluk t-ikincil" style={{ margin: "0 0 10px" }}>
        Arşivlenen santral listelerden ve gece hesaplamalarından çıkarılır; ölçüm, kalibrasyon ve tahmin geçmişi
        yerinde kalır ve geri alınabilir. Son etkin santral arşivlenemez.
      </p>
      {hata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>{hata}</p>}
      {mesaj && <p className="ayar-durum ok" style={{ margin: "0 0 8px" }}>{mesaj}</p>}
      {/* 23.10 sekizinci tur: «Edikli GES — arşivle…» hap düğmeleri → satır listesi: santral adı solda, işlem düğmesi
          sağda; onay aynı satırda tehlikeli işlem dilinde. onClick/api çağrıları aynen. */}
      {/* «Arşivle…» üç noktası kırpma değil onay adımı imasıydı; düğme «Arşivle», onay satır içinde (mekanizma aynı) +
          «Vazgeç» yalnız yerel onay durumunu kapatır. Liste geniş kartta iki sütun (.islem-listesi.cift). */}
      {etkin.length > 1 && (
        <ul className="islem-listesi cift">
          {etkin.map((x) => (
            <li key={x.id}>
              <span className="islem-ad">{x.name}</span>
              {onayId === x.id ? (
                <span className="islem-onay">
                  <button className="dugme kucuk dugme-tehlike" style={{ fontWeight: 600 }}
                          onClick={() => dene(async () => { await api.santralArsivle(x.id); setOnayId(null); setMesaj(`${x.name} arşive alındı.`); })}>
                    Eminim, arşive al</button>
                  <button className="dugme kucuk" onClick={() => setOnayId(null)}>Vazgeç</button>
                </span>
              ) : (
                <button className="dugme kucuk" onClick={() => setOnayId(x.id)}>Arşivle</button>
              )}
            </li>
          ))}
        </ul>
      )}
      {arsiv.length > 0 && (
        <div className="grafik-kaydir" style={{ marginTop: 10 }}><table className="veri">
          <thead><tr><th style={{ textAlign: "left" }}>Arşivdeki santral</th><th>Kurulu güç</th><th></th></tr></thead>
          <tbody>{arsiv.map((x) => (
            <tr key={x.id}>
              <td style={{ textAlign: "left" }}>{x.name}</td>
              <td className="mono">{gucTr(x.capacity_kwp)} kWp</td>
              <td><button className="dugme kucuk"
                    onClick={() => dene(async () => { await api.santralGeriAl(x.id); setMesaj(`${x.name} geri alındı.`); })}>Geri al</button></td>
            </tr>))}</tbody>
        </table></div>
      )}
    </Kart>
  );
}
