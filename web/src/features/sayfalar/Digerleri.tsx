import { Fragment, startTransition, useEffect, useMemo, useRef, useState } from "react";
import { donemEtiket, raporDonemSecenekleri, raporOncekiAy } from "../../lib/donem";
import { isDurumu } from "../../lib/sozluk";
import { gunlereGrupla, grupOzeti } from "../../lib/isler";   // P-1 (24.11): gün bloğu gruplama
import { useDamgaSurumu } from "../../shell/damgaOlay";
import type { EChartsOption } from "echarts";
import { EChart } from "../../lib/EChart";
import { useTema } from "../../lib/useTema";
import { raporDegerEkseni, raporEksenYazisi, raporIpucu, raporTabanEkseni, seriRengi } from "../../grafik/rapor";
import { api, bellekten, ayniysaEskisi, rolum, RaporDenetimHata, type DenetimBulgusu, EslemeHatasi, type EslemeVerisi,
         type ScadaOnizleme, type ScadaKayit,
         type KosuSatiri , CihazBazliHatasi} from "../../api/client";
import type { KalibrasyonOzeti, Kayma, Hijyen, EpiasUretim, KayipAgaci, GucMatrisi, Isler, SaatProfili, KayipAyrisimi } from "../../api/types";
import { Cipler, GrafikIskeleti, Kart, Sayfa, Kpi, KpiIskeleti, MetinIskeleti, SatirlarIskeleti, sayiTr, YerTutucu, Katla } from "./parcalar";
import { yuzdeTr } from "../../lib/bicim";   // 16.11: yüzde işaret sırası tek kural (−%8,4)
import { PIYASA_TZ, yerelParca } from "../../lib/takvim";   // T4.5-C (F-16)
import { kararAyrintilari, kararSatirlari } from "../../lib/yuklemeKarari";   // T4.5-B (D06-03): yeniden yükleme kararı dökümü
import { ModCYonetim } from "./ModCYonetim";   // T5-I: Mod C yönetimi (salt okunur)
import { ModulNotu } from "./Abonelik";   // v2.609 (Faz 6 F6-D): kapalı özellik notu (uyarı kipi)
import { Meta } from "../../lib/Meta";
import { SAPMA_ETIKETI, SAPMA_NOTU } from "../../lib/modEtiketi";   // YH-008 (26.12.2026): kart adı Santralim'le aynı sabitten
import { JsonOnizleme } from "./JsonOnizleme";   // v2.351: JSON panel içi önizleme
import type { RaporJson, RaporDonemVeri, RaporGonderim } from "../../api/types";
import { Secici } from "../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

function SablonDugmeleri({ plantId }: { plantId: string }) {
  const [hata, setHata] = useState<string | null>(null);
  const indir = (ad: "kapasite-testi" | "fatura" | "kullanilabilirlik" | "beklenen-gerceklesen" | "bagimsiz-dogrulama" | "finansal-etki") => { setHata(null); api.raporSablonIndir(plantId, ad).catch((e) => setHata(String((e as Error).message ?? e))); };
  return (
    <>
      {/* 24.10 sekizinci tur: dört düğme indirme EYLEMİ olarak netleşti — grup etiketi + indirme ikonu + «… şablonunu
          indir» erişilebilir ad; onClick/api.raporSablonIndir ve şablon adları aynen */}
      <div className="dugme-sira">
        {([["kapasite-testi", "Kapasite testi"], ["fatura", "Tahmini fatura ve dengesizlik özeti (son ay, simülasyon)"],
           ["kullanilabilirlik", "Kullanılabilirlik (30 gün)"], ["beklenen-gerceklesen", "Beklenen – gerçekleşen (aylık)"],
           ["bagimsiz-dogrulama", "Bağımsız tahmin doğrulama (30 gün)"], ["finansal-etki", "Finansal etki (son tam ay)"]] as const).map(([ad, etiket]) => (
          <button key={ad} className="dugme dugme-indir" onClick={() => indir(ad)} aria-label={`${etiket} şablonunu indir`}>
            <svg aria-hidden="true" width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M7 2v7m0 0L4.5 6.5M7 9l2.5-2.5M2.5 11.5h9" /></svg>
            {etiket}
          </button>))}
      </div>
      {hata && <p className="t-ikincil" style={{ color: "var(--uyari-metin)", margin: "8px 0 0" }}>{hata}</p>}
      <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>
        Kapasite testi ölçülen düzlem ışınımı gerektirir; tahmini fatura özeti santral ayarlarındaki tarifeyi ve uzlaştırma kalemi yeniden hesabını kullanır (EPİAŞ uzlaştırması değildir); kullanılabilirlik raporu otomatik arıza tespitine dayanır. Bağımsız tahmin doğrulama raporu, yayımlandığı anda kaydedilmiş tahminleri uygun ölçümle saat saat karşılaştırır ve yeniden üretim kimliği taşır. Finansal etki raporu, son tam ay için Finansal etki sayfasıyla aynı hesabı taşır; resmî uzlaştırma belgesi değildir.
      </p>
    </>
  );
}

/** 23.10 altıncı tur — sunum yardımcıları: ISO gün dizgisi («2020-06-17») Türkçe kısa tarihe; bugüne gün farkı
 *  (yalnız «eski pencere» rozeti için; sayı API'den gelen tarihten türer, hesap yok). Geçersiz dizgi aynen döner. */
function tarihTr(iso: string): string {
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("tr-TR", { day: "numeric", month: "short", year: "numeric" });
}
function gunFarki(iso: string): number {
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return Number.isNaN(d.getTime()) ? 0 : Math.max(0, Math.floor((Date.now() - d.getTime()) / 86_400_000));
}

/** v2.283 (Tablo 3.3 satır 5) — modül davranışı: güç matrisi kalıbıyla ışınım/sıcaklık verimi ve iklim-özgü verim oranı. */
function GucMatrisiKarti({ plantId, ilkVeri }: { plantId: string; ilkVeri: GucMatrisi | null | undefined }) {
  // v2.327: ilk veri ebeveynden gelir; "Hesapla/Yenile" kartın kendi işi olarak kalır.
  // 24.10: ebeveyn artık tek kapı beklemiyor — ilk veri SONRADAN gelebilir (undefined = yolda → yer tutucu), gelince izlenir.
  const [g, setG] = useState<GucMatrisi | null | undefined>(ilkVeri);
  useEffect(() => { setG(ilkVeri); }, [ilkVeri]);
  const [mesaj, setMesaj] = useState<string | null>(null);
  const hesapla = () => { setMesaj("Hesaplanıyor (tipik yıl, ~10 s)…"); api.gucMatrisiHesapla(plantId).then((r) => { setG(r); setMesaj(null); }).catch((e) => setMesaj(String((e as Error).message ?? e))); };
  return (
    <Kart baslik="Panel verimi" alt="Işınım ve sıcaklığa göre güç tablosu" sag={<span style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
      {g?.durum === "ok" && <span className="cip"><Meta items={[`tipik yıl ${g.yil}`, `iklim-özgü verim oranı ${yuzdeTr((g.cser ?? 0) * 100, 1)}`]} /></span>}
      <button className="dugme kucuk" onClick={hesapla}>{g?.durum === "ok" ? "Yenile" : "Hesapla"}</button></span>}>
      {/* 23.10 altıncı tur: boş durum iki kademe (.bos-durum); tablo dar + sans tabular (.veri.sayisal.dar) — 7 sütun
          1840 px'e yayılmıyor; sentetik kaynak başlıkta rozetle söylenir (ölçüm sanılmasın); kaynak/not iki ayrı cümle. */}
      {g === undefined ? <SatirlarIskeleti satir={4} /> : !g || g.durum !== "ok" ? (
        <div className="bos-durum">
          <div className="bos-bas">{mesaj ?? "Henüz hesaplanmadı"}</div>
          {!mesaj && <p>«Hesapla» panelin ışınım ve sıcaklığa göre verimini tipik yıl iklimiyle değerlendirir.</p>}
        </div>
      ) : (
        <>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12, alignItems: "center" }}>
            {/^sentetik/i.test(g.kaynak ?? "") && <span className="rozet rozet-notr" title="Motorun verim eğrisinden hesaplanır; saha ölçümü değildir">model hesabı, ölçüm değil</span>}
            <span className="cip">düşük ışınım (200 W/m²) verim kaybı {yuzdeTr(g.dusuk_isinim_kayip_pct ?? 0, 1)}</span>
            <span className="cip">sıcak hücre (50 °C) kaybı {yuzdeTr(g.sicaklik_50_kayip_pct ?? 0, 1)}</span>
            <span className="cip"><Meta items={[`tipik yıl DC ${sayiTr(g.e_dc_kwh_kwp ?? 0, 0)} kWh/kWp`, `düzlem ${sayiTr(g.h_poa_kwh_m2 ?? 0, 0)} kWh/m²`]} /></span>
          </div>
          <div className="grafik-kaydir">
            <table className="veri sayisal dar">
              <thead><tr><th style={{ textAlign: "left" }}>Işınım (W/m²)</th>{(g.tablo ?? []).map((r) => <th key={r.g_wm2}>{sayiTr(r.g_wm2)}</th>)}</tr></thead>
              <tbody>
                <tr><td style={{ textAlign: "left" }}>Verim oranı, hücre 25 °C</td>{(g.tablo ?? []).map((r) => <td key={r.g_wm2}>{yuzdeTr(r.verim_25_pct, 1)}</td>)}</tr>
                <tr><td style={{ textAlign: "left" }}>Verim oranı, hücre 50 °C</td>{(g.tablo ?? []).map((r) => <td key={r.g_wm2}>{yuzdeTr(r.verim_50_pct, 1)}</td>)}</tr>
              </tbody>
            </table>
          </div>
          <details className="aciklama">
            <summary>Kaynak ve yöntem</summary>
            <p><b>Kaynak:</b> {g.kaynak}.</p>
            <p>{g.not}</p>
          </details>
        </>
      )}
    </Kart>
  );
}

/** v2.281 (Tablo 3.3 satır 4) — kayıp ağacı: tipik yıl ışınımından şebekeye adım adım; her satır kaynağını söyler. */
function KayipAgaciKarti({ plantId, ilkVeri }: { plantId: string; ilkVeri: KayipAgaci | null | undefined }) {
  // v2.327: ilk veri ebeveynden (bkz. GucMatrisiKarti notu); 24.10: sonradan gelebilir, izlenir.
  const [k, setK] = useState<KayipAgaci | null | undefined>(ilkVeri);
  useEffect(() => { setK(ilkVeri); }, [ilkVeri]);
  const [mesaj, setMesaj] = useState<string | null>(null);
  const hesapla = () => { setMesaj("Hesaplanıyor (tipik yıl ışınımı, ~10 s)…"); api.kayipAgaciHesapla(plantId).then((r) => { setK(r); setMesaj(null); }).catch((e) => setMesaj(String((e as Error).message ?? e))); };
  return (
    <Kart baslik="Kayıp zinciri" alt="Yatay ışınımdan şebekeye, adım adım; tipik yıl ışınımı (uzun dönem arşivi) ve tipik varsayılanlarla hesaplanır, gerçekleşen üretim değildir — her satır kaynağını söyler" sag={<span style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
      {k?.durum === "ok" && <span className="cip"><Meta items={[`tipik yıl ${k.yil}`, `PR ${yuzdeTr((k.pr ?? 0) * 100, 0)}`, `${sayiTr(k.ozgul_kwh_kwp ?? 0, 0)} kWh/kWp`]} /></span>}
      <button className="dugme kucuk" onClick={hesapla}>{k?.durum === "ok" ? "Yenile" : "Hesapla"}</button></span>}>
      {/* 23.10 altıncı tur: boş durum iki kademe — başlık satırı + «Hesapla» yönlendirmesi */}
      {k === undefined ? <SatirlarIskeleti satir={10} /> : !k || k.durum !== "ok" ? (
        <div className="bos-durum">
          <div className="bos-bas">{mesaj ?? "Henüz hesaplanmadı"}</div>
          {!mesaj && <p>«Hesapla» tipik yıl ışınımından şebekeye adım adım kayıp zincirini üretir; her satır kaynağını söyler.</p>}
        </div>
       ) : (
        <>
          <div className="grafik-kaydir">
            <table className="veri dar">
              <thead><tr><th style={{ textAlign: "left" }}>Adım</th><th>Giren (MWh)</th><th>Kayıp (%)</th><th>Çıkan (MWh)</th><th style={{ textAlign: "left" }}>Kaynak</th></tr></thead>
              <tbody className="mono">
                {(k.satirlar ?? []).map((r) => (
                  <tr key={r.adim}><td style={{ textAlign: "left", fontFamily: "var(--font)" }}>{r.etiket}</td><td>{sayiTr(r.giren_kwh / 1000, 0)}</td>
                    {/* v2.311: renk BÜYÜKLÜKLE tetikleniyordu (kayıp > %3 kırmızı,
                        kazanç yeşil). "Sıcaklık %4,5" normal yaz fizigi iken kırmızı
                        yanıyor, "%-13,8" düzleme aktarma kazancı yeşil yanıyordu.
                        Anayasa: kırmızı/amber YALNIZ durum bildirir. Büyüklük sırası
                        zaten okunuyor — sütun sağa dayalı, mono ve tabular-nums. */}
                    <td>{r.kayip_pct === 0 ? "—" : yuzdeTr(r.kayip_pct, 1)}</td>
                    <td>{sayiTr(r.cikan_kwh / 1000, 0)}</td><td style={{ textAlign: "left", fontFamily: "var(--font)", color: "var(--soluk)" }}>{r.kaynak}</td></tr>))}
              </tbody>
            </table>
          </div>
          <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>
            Yatay ışınım {sayiTr(k.ghi_kwh_m2 ?? 0, 0)} → düzlem {sayiTr(k.poa_kwh_m2 ?? 0, 0)} kWh/m²; nominal {sayiTr((k.nominal_dc_kwh ?? 0) / 1000, 0)} MWh → şebeke {sayiTr((k.sebeke_kwh ?? 0) / 1000, 0)} MWh.
            "Varsayılan" satırlar sektör tipik değerleridir (gölge, uyumsuzluk, kablo, evirici); ölçümle değişmez. {mesaj ?? ""}
          </p>
        </>
      )}
    </Kart>
  );
}

/** v2.278 (Tablo 3.1 satır 7) — SCADA yüklenmeyen lisanslı santralda EPİAŞ gerçekleşen üretimi gerçekleşen kaynağı olur. */
function EpiasUretimKarti({ plantId }: { plantId: string }) {
  const [d, setD] = useState<EpiasUretim | null | undefined>(undefined);
  const [kimlik, setKimlik] = useState<string>("");
  const [mesaj, setMesaj] = useState<string | null>(null);
  useEffect(() => { let acik = true; api.epiasUretim(plantId).then((r) => { if (!acik) return; setD(r); setKimlik(r?.epias_santral_id ? String(r.epias_santral_id) : ""); }).catch(() => { if (acik) setD(null); }); return () => { acik = false; }; }, [plantId]);   // 16.11: yarış koruması
  const kaydet = () => {
    setMesaj(null);
    api.epiasUretimAyarla(plantId, kimlik ? Number(kimlik) : null).then((r) => { setD(r); setMesaj("Kaydedildi. Gece işlemi son 7 günü alır; SCADA ölçümü olan saatlere dokunmaz."); })
      .catch((e) => setMesaj(String((e as Error).message ?? e)));
  };
  if (d === undefined) return null;
  return (
    <Kart baslik="Gerçekleşen üretim kaynağı" alt="Piyasa şeffaflık akışı" sag={<span className="cip">{d?.uygun ? "hazır" : "devre dışı"}</span>}
          style={{ maxWidth: 1240 }}>
      {d === null ? <p className="soluk" style={{ margin: 0 }}>Örnek kip.</p> : (
        <>
          <p className="t-ikincil" style={{ margin: "0 0 8px" }}>
            SCADA dosyası yüklenmeyen lisanslı santralda gerçekleşen üretim, EPİAŞ Şeffaflık Platformu'ndan saatlik olarak alınır ve
            karne, alarm ve dengesizlik hesapları bunu kullanır. Yüklenen SCADA her zaman önceliklidir.
          </p>
          <div className="ayar-kontrol">
            <label className="girdi-etiket">Santralin şeffaflık numarası
              <input className="girdi mono" style={{ width: 130 }} value={kimlik} onChange={(e) => setKimlik(e.target.value)} placeholder="örn. 1234" inputMode="numeric" /></label>
            <button className="dugme" onClick={kaydet}>Kaydet</button>
            <span className="ayar-durum">{d.uygun ? `${sayiTr(d.n_saat)} saat yazıldı${d.son ? ` (son ${new Date(d.son).toLocaleDateString("tr-TR")})` : ""}` : d.neden}</span>
          </div>
          {mesaj && <p className={`ayar-durum ${mesaj.startsWith("Kayded") ? "ok" : ""}`} style={{ margin: "8px 0 0" }}>{mesaj}</p>}
        </>
      )}
    </Kart>
  );
}

export function VeriYukleme({ plantId, santralimeGit, tahminlereGit }:
  { plantId: string; santralimeGit?: () => void;
    tahminlereGit?: () => void }) {
  // v2.88: "Kalibre tahmine gec" canlandi — dosya sec -> /scada/preview ->
  // onizleme (format + esleme + ham satirlar). Onay dugmesi v2.89'a kadar
  // bilerek pasif (olu dugme degil: sirasi acikca yazili).
  const dosyaRef = useRef<HTMLInputElement>(null);
  const [yukleniyor, setYukleniyor] = useState(false);
  const [dosyaAdi, setDosyaAdi] = useState<string | null>(null);
  const [on, setOn] = useState<ScadaOnizleme | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  // v2.89: onay zinciri — dosya elde tutulur (API durumsuz, kayda yeniden gider)
  const [dosya, setDosya] = useState<File | null>(null);
  const [kayitta, setKayitta] = useState(false);
  const [kayitHata, setKayitHata] = useState<string | null>(null);
  const [karne, setKarne] = useState<ScadaKayit | null>(null);
  // v2.91: sihirbaz — otomatik esleme dusunce kullanici karar verir
  const [sihirbaz, setSihirbaz] = useState<EslemeVerisi | null>(null);
  const [secimler, setSecimler] = useState<Record<string, string>>({});
  // v2.93: hizli yol — kosu tetikleme durumu
  const [kosuyor, setKosuyor] = useState(false);
  const [kosuHata, setKosuHata] = useState<string | null>(null);

  // v2.363: cihaz/invertör bazlı dosya — fren mesajı + Topla/Ortala seçimi
  const [cihaz, setCihaz] = useState<CihazBazliHatasi["veri"] | null>(null);
  const sec = async (d: File) => {
    setYukleniyor(true); setHata(null); setOn(null); setDosyaAdi(d.name);
    setKarne(null); setKayitHata(null); setDosya(d);
    setSihirbaz(null); setSecimler({}); setCihaz(null);
    try { setOn(await api.scadaOnizleme(plantId, d)); }
    catch (e) {
      if (e instanceof EslemeHatasi) setSihirbaz(e.veri);   // v2.91
      else setHata(e instanceof Error ? e.message : String(e));
    }
    finally { setYukleniyor(false); }
  };

  const ALAN_ADI: Record<string, string> = {
    timestamp: "Zaman damgası", power: "Güç", energy: "Enerji",
    poa_irradiance: "POA ışınımı", temp_ambient: "Ortam sıcaklığı",
    temp_module: "Modül sıcaklığı", wind_speed: "Rüzgâr hızı", ghi: "GHI",
  };
  const onayla = async () => {
    if (!dosya || !on) return;
    setKayitta(true); setKayitHata(null);
    try {
      setKarne(await api.scadaYukle(plantId, dosya, on.onerilen_tz));
      setOn(null);   // onizleme gorevini tamamladi — yerini karne alir
    } catch (e) {
      if (e instanceof CihazBazliHatasi) setCihaz(e.veri);   // v2.363
      else setKayitHata(e instanceof Error ? e.message : String(e));
    }
    finally { setKayitta(false); }
  };
  // v2.363: kullanıcı birleşimi seçti — aynı dosya, aynı kararlar + politika
  const cihazlaYukle = async (tekrar: "sum" | "mean") => {
    if (!dosya) return;
    setKayitta(true); setKayitHata(null);
    try {
      const secildi = Object.keys(secimler).length ? secimler : undefined;
      setKarne(await api.scadaYukle(plantId, dosya,
        on?.onerilen_tz ?? null, secildi, tekrar));
      setOn(null); setSihirbaz(null); setCihaz(null);
    } catch (e) { setKayitHata(e instanceof Error ? e.message : String(e)); }
    finally { setKayitta(false); }
  };

  const sihirbazYukle = async () => {
    if (!dosya) return;
    setKayitta(true); setKayitHata(null);
    try {
      // tz null: santral kaydi sunucuda konusur (onizleme yok ki onersin)
      setKarne(await api.scadaYukle(plantId, dosya, null, secimler));
      setSihirbaz(null);
    } catch (e) {
      if (e instanceof CihazBazliHatasi) setCihaz(e.veri);   // v2.363
      else setKayitHata(e instanceof Error ? e.message : String(e));
    }
    finally { setKayitta(false); }
  };
  const sihirbazGecerli = !!secimler.timestamp &&
    (!!secimler.power || !!secimler.energy);

  const hizliKos = async () => {
    // v2.93: Streamlit'teki tek satirin SPA hali — kosu biter bitmez
    // Tahminler'e gecilir (sonuc orada, soz degil kanit).
    setKosuyor(true); setKosuHata(null);
    try {
      await api.tahminKos(plantId);
      // 16.10: Tahminler'e geçiş artık «geçiş» — sayfa parçası inerken bu ekran kalır; düğme yeniden açılırsa
      // ikinci bir 10-20 sn'lik koşu tetiklenebilirdi. Geçiş varsa düğme «üretiliyor»da kalır; sıfırlama aynı geçiş
      // şeridinde — sayfa değişirse bileşen zaten sökülür, geçiş başka bir seçimle ezilirse düğme yeniden açılır.
      if (tahminlereGit) { tahminlereGit(); startTransition(() => setKosuyor(false)); return; }
    }
    catch (e) { setKosuHata(e instanceof Error ? e.message : String(e)); }
    setKosuyor(false);
  };

  const BAYRAK_ADI: Record<string, string> = {
    valid: "Geçerli", negative_power: "Negatif güç",
    night_production: "Gece üretimi", over_capacity: "Kapasite üstü",
    frozen_value: "Donmuş değer", duplicate_time: "Tekrarlanan zaman",
    dst_ambiguous: "Yaz saati belirsizliği", unparseable: "Okunamayan",
    eksik: "Boş saat",   // T4.5-B (D06-04): boş güç hücresi artık «okunamayan» değil
  };

  const eslemeler = on
    ? Object.keys(ALAN_ADI)
        .map((k) => ({ k,
          kolon: (on.mapping as unknown as Record<string, string | null>)[k],
          guven: on.mapping.confidence[k] }))
        .filter((x) => x.kolon)
    : [];

  const yol = (ad: string, bant: string, alt: string, maddeler: string[], onerilen = false) => (
    <Kart baslik={ad} className="yol-kart" sag={onerilen ? <span className="rozet rozet-ok">Önerilen</span> : undefined}>   {/* T2: satır içi stiller → .yol-* sınıfları; eylem alta sabit */}
      <div className={"yol-bant" + (onerilen ? " onerilen" : "")}>{bant}</div>
      <div className="yol-alt">{alt}</div>
      <ul className="yol-maddeler">
        {maddeler.map((m) => <li key={m}>{m}</li>)}
      </ul>
      <div className="yol-eylem">
        {onerilen ? (
          <button className="dugme dugme-ana" disabled={yukleniyor} onClick={() => dosyaRef.current?.click()}>
            {yukleniyor ? "Dosya okunuyor…" : "Kalibre tahmine geç"}
          </button>
        ) : (
          /* v2.93: hizli yol canlandi — uret_ve_kaydet HTTP'den. */
          <button className="dugme" disabled={kosuyor || yukleniyor} onClick={hizliKos}>
            {kosuyor ? "Tahmin hazırlanıyor… 10–20 sn" : "Hızlı tahminle devam et"}
          </button>
        )}
      </div>
    </Kart>
  );

  const sr = (a: string, b: string) =>
    <tr key={a}><td>{a}</td><td className="mono">{b}</td></tr>;

  return (
    <Sayfa baslik="Veri yükleme"
      alt="Tahmin yolunuzu seçin; SCADA veriniz varsa kalibre tahmine geçin.">
      <input ref={dosyaRef} type="file" hidden
        accept=".csv,.tsv,.txt,.xlsx,.xls"
        onChange={(e) => { const d = e.target.files?.[0];
                           if (d) sec(d); e.target.value = ""; }} />
      {/* 23.10: karar/form kartları 1240 px'e kadar (okunur satır), veri tabloları tam genişlik — tek yerleşim kuralı */}
      <div className="yol-izgara">
        {/* K4 (18.12.2026, §70 F5): eski yıllık sapma bantları (yüzde aralıkları) kanıtsızdı (arşivde yıllık holdout ölçümü yok) → kaldırıldı; test/panel/iddia-metni pini.
            Her cümle uygulamayla doğrulandı: hızlı tahmin veri istemez (uret_ve_kaydet), 02:00 UTC gece yayını + gün içi (kılavuz §6), kalibreyse kalibre
            model yoksa fizik (forecast_service); kalibrasyon kapısı calib_service.mod_b_kapisi: ≥100 temizlenmiş gündüz saati + örneklem dışı holdout
            ≥72 sa / ≥10 gün + tavanlar; kapıdan geçmezse kayıt yazılmaz, mevcut model korunur; aylık otomatik yenileme (aylik_kalibrasyon);
            ilerleme Santralim › Hava verisi kaynakları › Kalibrasyon penceresi (n/100). */}
        {yol("Hızlı tahmin", "Hemen başlayın", "üretim verisi yüklemeden",
          ["Santral özellikleri ve profesyonel meteoroloji verisiyle saatlik üretim tahmini, saniyeler içinde",
           "Her gece yeniden yayımlanır; gün içinde güncellenir",
           "Kalibre edilmiş santralde kalibre model, yoksa fiziksel model kullanılır"])}
        {yol("Kalibre tahmin", "Santralinize uyarlayın", "geçmiş üretim verinizle kalibrasyon",
          ["Model santralinizin geçmiş üretimine uyarlanır; ölçümleriniz güncel kaldıkça (son 60 gün) her ay otomatik yenilenir",
           "Kalibrasyon kapısı: en az 100 temizlenmiş gündüz saati ve örneklem dışı doğrulama (en az 72 saat, 10 gün); geçilmezse mevcut model korunur",
           "Daha uzun geçmiş (farklı mevsimler) kalibrasyonu güçlendirir; panel yönü bilinmiyorsa varsayılan kullanılır"], true)}
      </div>
      <p className="t-ikincil" style={{ color: "var(--ikincil)", maxWidth: 900, margin: "12px 0 0", lineHeight: 1.65 }}>
        Tahminlerimizin başarısını kendi santralinizin gerçekleşen üretimiyle ölçün: Doğruluk sayfası her gece günün tahminini ölçümle karşılaştırır,
        sonuç gizlenmez ve düzeltilmez. Kalibrasyon ilerlemesi Santralim › Hava verisi kaynakları kartında görünür.
      </p>

      {kosuHata && (
        <p className="t-ikincil" style={{ color: "var(--ikincil)", maxWidth: 900, margin: "14px 0 0", lineHeight: 1.65 }}>{kosuHata}</p>
      )}

      {hata && (
        <div style={{ maxWidth: 900, marginTop: 14 }}>
          <Kart baslik="Dosya okunamadı">
            <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: 0, lineHeight: 1.65 }}>{hata}</p>
            <button className="dugme" style={{ marginTop: 14 }}
              onClick={() => { setHata(null); setDosyaAdi(null); }}>
              Başka dosya dene
            </button>
          </Kart>
        </div>
      )}

      {sihirbaz && (
        <div style={{ maxWidth: 900, marginTop: 14, display: "grid", gap: 14 }}>
          <Kart baslik="Kolonları elle eşleyin"
            sag={<span className="rozet mono">{dosyaAdi}</span>}>
            <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: "0 0 14px", lineHeight: 1.65 }}>
              Otomatik eşleme bu dosyada tutmadı; hangi kolonun hangi alana
              denk geldiğini siz söyleyin. Zorunlu: Zaman damgası ve Güç
              (ya da Enerji); gerisi isteğe bağlı.
            </p>
            <table className="veri">
              <thead><tr><th>Alan</th><th>Dosyadaki kolon</th></tr></thead>
              <tbody>
                {Object.entries(ALAN_ADI).map(([k, ad]) => (
                  <tr key={k}>
                    <td>{ad}</td>
                    <td>
                      <Secici value={secimler[k] ?? ""}
                        style={{ width: "100%", padding: "6px 8px",
                                 font: "inherit" }}
                        onChange={(e) => setSecimler((s) => {
                          const y = { ...s };
                          if (e.target.value) y[k] = e.target.value;
                          else delete y[k];
                          return y;
                        })}>
                        <option value="">—</option>
                        {sihirbaz.columns.map((c) => (
                          <option key={c} value={c}>{c}</option>
                        ))}
                      </Secici>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Kart>
          <Kart baslik="Örnek satırlar — ham görünüm">
            <div style={{ overflowX: "auto" }}>
              <table className="veri">
                <thead><tr>
                  {sihirbaz.sample_rows.columns.map((c) => <th key={c}>{c}</th>)}
                </tr></thead>
                <tbody className="mono">
                  {sihirbaz.sample_rows.rows.map((r, i) => (
                    <tr key={i}>{r.map((h, j) => <td key={j}>{h ?? "—"}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Kart>
          <Kart baslik="Onay">
            <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: 0, lineHeight: 1.65 }}>
              Saat dilimi santral kaydından alınacak. Şüpheli satırlar
              silinmez, bayraklanır.
            </p>
            <div style={{ display: "flex", gap: 10, marginTop: 14 }}>
              <button className="dugme dugme-ana"
                disabled={kayitta || !sihirbazGecerli}
                title={sihirbazGecerli ? undefined
                  : "Zaman damgası + Güç (veya Enerji) seçilmeli"}
                onClick={sihirbazYukle}>
                {kayitta ? "Yükleniyor…" : "Bu eşlemeyle yükle"}
              </button>
              <button className="dugme" disabled={kayitta}
                onClick={() => { setSihirbaz(null); setDosyaAdi(null);
                                 setDosya(null); }}>
                Vazgeç
              </button>
            </div>
            {kayitHata && (
              <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: "12px 0 0", lineHeight: 1.65 }}>{kayitHata}</p>
            )}
          </Kart>
        </div>
      )}

      {/* v2.363: cihaz/invertör bazlı dosya — fren artık 500 değil, seçim.
          25 Eyl canlı (Kaggle 22 invertör): mesaj sunucuda kusursuzdu ama
          müşteri yalnız "500 /v1/…/scada" görüyordu. */}
      {cihaz && dosya && (
        <Kart baslik="Bu dosya cihaz bazlı görünüyor"
          sag={<span className="cip mono">{`damga başına ~${sayiTr(cihaz.oran, 1)} satır`}</span>}>
          <p className="t-govde" style={{ margin: "0 0 6px", lineHeight: 1.7 }}>{cihaz.mesaj}</p>
          <p className="soluk t-ikincil" style={{ margin: "0 0 12px", lineHeight: 1.65 }}>
            Aynı andaki satırlar tek santral serisine indirgenecek. <b>Santral toplamı</b> güç ve
            enerjiyi toplar (cihazlar → santral; önerilen), sıcaklık gibi ölçümleri ortalar.
            <b> Ortalama</b> her kolonu ortalar; yalnız satırlar aynı ölçümün kopyalarıysa doğrudur.
          </p>
          {/* v2.373 (E6): önerilen rozet sunucudan — kopya mükerrerde 'sum'
              değerleri katlar, doğru öneri 'Ortalama'. */}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className={cihaz.oneri === "mean" ? "dugme" : "dugme dugme-ana"} disabled={kayitta}
              onClick={() => cihazlaYukle("sum")}>
              {kayitta ? "Yükleniyor…" : cihaz.oneri === "mean" ? "Santral toplamı" : "Santral toplamı (önerilen)"}
            </button>
            <button className={cihaz.oneri === "mean" ? "dugme dugme-ana" : "dugme"} disabled={kayitta}
              onClick={() => cihazlaYukle("mean")}>
              {cihaz.oneri === "mean" ? "Ortalama (önerilen)" : "Ortalama"}</button>
            <button className="dugme" disabled={kayitta}
              onClick={() => { setCihaz(null); setOn(null); setSihirbaz(null);
                               setDosyaAdi(null); setDosya(null); }}>Vazgeç</button>
          </div>
          {kayitHata && (
            <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: "12px 0 0", lineHeight: 1.65 }}>{kayitHata}</p>
          )}
        </Kart>
      )}

      {on && (
        <div style={{ maxWidth: 900, marginTop: 14, display: "grid", gap: 14 }}>
          <Kart baslik="Dosya nasıl okundu"
            sag={<span className="rozet mono">{dosyaAdi}</span>}>
            <table className="veri"><tbody>
              {sr("Başlık satırı", (on.file_format.header_row + 1) + ". satır")}
              {sr("Ayraç", on.file_format.delimiter === ";" ? "; (noktalı virgül)"
                  : on.file_format.delimiter === "," ? ", (virgül)"
                  : on.file_format.delimiter)}
              {sr("Ondalık işareti", on.file_format.decimal)}
              {sr("Kodlama", on.file_format.encoding)}
              {sr("Algılama güveni", "%" + Math.round(on.file_format.confidence * 100))}
              {on.matched_template ? sr("Eşleşen şablon", on.matched_template) : null}
            </tbody></table>
            {on.notes.length > 0 && (
              <ul className="not-listesi" style={{ color: "var(--soluk)", marginTop: 12 }}>
                {on.notes.map((n) => <li key={n}>{n}</li>)}
              </ul>
            )}
          </Kart>

          {/* T4.5-B (D06-03): onaydan ÖNCE kayıtlı veriyle karşılaştırma — sunucu yazmadan hesaplar; boş/okunamayan/eksik alan kayıtlı değeri silmez */}
          {(on.karar || on.karar_notu) && (
            <Kart baslik="Kayıtlı veriyle karşılaştırma">
              {on.karar ? (
                <>
                  <table className="veri"><tbody>
                    {kararSatirlari(on.karar, false).map(([a, b]) => sr(a, sayiTr(b)))}
                  </tbody></table>
                  {kararAyrintilari(on.karar).length > 0 && (
                    <ul className="not-listesi" style={{ color: "var(--soluk)", marginTop: 12 }}>
                      {kararAyrintilari(on.karar).map((n) => <li key={n}>{n}</li>)}
                    </ul>
                  )}
                </>
              ) : (
                <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: 0, lineHeight: 1.65 }}>{on.karar_notu}</p>
              )}
            </Kart>
          )}

          <Kart baslik="Kolon eşlemesi">
            <table className="veri">
              <thead><tr><th>Alan</th><th>Dosyadaki kolon</th><th>Güven</th></tr></thead>
              <tbody>
                {eslemeler.map((x) => (
                  <tr key={x.k}>
                    <td>{ALAN_ADI[x.k]}</td>
                    <td className="mono">{x.kolon}</td>
                    <td className="mono">
                      {x.guven !== undefined ? "%" + Math.round(x.guven * 100) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {on.unmapped_columns.length > 0 && (
              <p className="t-ikincil" style={{ color: "var(--soluk)", margin: "12px 0 0" }}>
                Eşlenmeyen kolonlar (yok sayılacak):{" "}
                <span className="mono">{on.unmapped_columns.join(", ")}</span>
              </p>
            )}
          </Kart>

          <Kart baslik="Örnek satırlar — ham görünüm">
            <div style={{ overflowX: "auto" }}>
              <table className="veri">
                <thead><tr>
                  {on.sample_rows.columns.map((c) => <th key={c}>{c}</th>)}
                </tr></thead>
                <tbody className="mono">
                  {on.sample_rows.rows.map((r, i) => (
                    <tr key={i}>{r.map((h, j) =>
                      <td key={j}>{h ?? "—"}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="t-ikincil" style={{ color: "var(--soluk)", margin: "12px 0 0" }}>
              Değerler dosyadan olduğu gibi; dönüştürme onaydan sonra yapılır.
            </p>
          </Kart>

          <Kart baslik="Onay">
            <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: 0, lineHeight: 1.65 }}>
              Saat dilimi <span className="mono">{on.onerilen_tz}</span> (santral
              kaydından) ile yüklenecek. Şüpheli satırlar silinmez, bayraklanır.
            </p>
            <div style={{ display: "flex", gap: 10, marginTop: 14 }}>
              <button className="dugme dugme-ana" disabled={kayitta}
                onClick={onayla}>
                {kayitta ? "Yükleniyor…" : "Onayla ve yükle"}
              </button>
              <button className="dugme" disabled={kayitta}
                onClick={() => { setOn(null); setDosyaAdi(null); setDosya(null); }}>
                Vazgeç
              </button>
            </div>
            {kayitHata && (
              <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: "12px 0 0", lineHeight: 1.65 }}>{kayitHata}</p>
            )}
          </Kart>
        </div>
      )}

      {karne && (
        <div style={{ maxWidth: 900, marginTop: 14, display: "grid", gap: 14 }}>
          <Kart baslik="Yükleme tamamlandı — veri kalitesi özeti"
            sag={<span className="rozet rozet-ok">
              {sayiTr(karne.n_satir)} satır kaydedildi</span>}>
            <table className="veri"><tbody>
              {sr("Okunan satır", sayiTr(karne.report.n_rows_read))}
              {sr("Geçerli satır", sayiTr(karne.report.n_rows_valid))}
              {sr("Kapsam (UTC)",
                (karne.report.coverage_start?.slice(0, 16) ?? "—") + "  →  " +
                (karne.report.coverage_end?.slice(0, 16) ?? "—"))}
              {sr("Boşluk", sayiTr(karne.report.gap_hours) + " saat")}
            </tbody></table>
            {Object.keys(karne.report.flag_counts).some((k) => k !== "valid") && (
              <>
                <table className="veri" style={{ marginTop: 14 }}>
                  <thead><tr><th>İşaret</th><th>Satır</th></tr></thead>
                  <tbody>
                    {Object.entries(karne.report.flag_counts)
                      .filter(([k]) => k !== "valid")
                      .map(([k, v]) => (
                        <tr key={k}>
                          <td>{BAYRAK_ADI[k] ?? k}</td>
                          <td className="mono">{sayiTr(v)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
                <p className="t-ikincil" style={{ color: "var(--soluk)", margin: "12px 0 0" }}>
                  İşaretli satırlar kalibrasyona girmez ama silinmez; kayıtta izlenebilir.
                </p>
              </>
            )}
            {karne.report.warnings.length > 0 && (
              <ul className="not-listesi" style={{ color: "var(--soluk)", marginTop: 12 }}>
                {karne.report.warnings.map((u) => <li key={u}>{u}</li>)}
              </ul>
            )}
          </Kart>
          {/* T4.5-B (D06-03): uygulanan karar — kaç saat eklendi, değişti, aynı kaldı, korundu, alınmadı */}
          {karne.karar && (
            <Kart baslik="Kayıtlı veriyle karşılaştırma">
              <table className="veri"><tbody>
                {kararSatirlari(karne.karar, true).map(([a, b]) => sr(a, sayiTr(b)))}
              </tbody></table>
              {kararAyrintilari(karne.karar).length > 0 && (
                <ul className="not-listesi" style={{ color: "var(--soluk)", marginTop: 12 }}>
                  {kararAyrintilari(karne.karar).map((n) => <li key={n}>{n}</li>)}
                </ul>
              )}
            </Kart>
          )}
          <Kart baslik="Sırada ne var">
            <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: 0, lineHeight: 1.65 }}>
              Model bu veriyle gece yeniden değerlendirilir; doğruluk karneniz
              oradan büyür. Santralim sayfasındaki "Son veri yüklemesi" güncellendi.
            </p>
            <div style={{ display: "flex", gap: 10, marginTop: 14 }}>
              {santralimeGit && (
                <button className="dugme dugme-ana" onClick={santralimeGit}>
                  Santralim'e git
                </button>
              )}
              <button className="dugme"
                onClick={() => { setKarne(null); setDosyaAdi(null); setDosya(null); }}>
                Yeni dosya yükle
              </button>
            </div>
          </Kart>
        </div>
      )}

      <p className="t-ikincil" style={{ color: "var(--soluk)", marginTop: 16, maxWidth: 900 }}>
        Veriniz azsa endişelenmeyin: hızlı tahminle hemen başlayın; ölçüm biriktikçe kalibre tahmine geçin.
        Veri henüz kalibrasyon kapısını geçmiyorsa tahmin fiziksel modelle sürer, kalibrasyon kapı geçilince otomatik devreye girer.
      </p>
      <EpiasUretimKarti plantId={plantId} />
      <GeceIsleriKarti />
      <VerinizSizindirKarti plantId={plantId} />
    </Sayfa>
  );
}

/** 04.11 v2.532: sistematik saatleri bitişik aralıklara toplar — «10–14 saatlerinde ortalama +420 kW fazla tahmin». */
function sistematikCumlesi(sp: SaatProfili): string {
  const gruplar: { bas: string; son: string; yon: "fazla" | "eksik"; toplam: number; adet: number }[] = [];
  const sira = sp.saatler;
  for (const x of sp.sistematik) {
    const i = sira.indexOf(x.saat); const son = gruplar[gruplar.length - 1];
    if (son && son.yon === x.yon && sira.indexOf(son.son) === i - 1) { son.son = x.saat; son.toplam += x.ort_hata_kw; son.adet += 1; }
    else gruplar.push({ bas: x.saat, son: x.saat, yon: x.yon, toplam: x.ort_hata_kw, adet: 1 });
  }
  const aralik = (g: typeof gruplar[number]) => `${g.bas.split("–")[0]}–${g.son.split("–")[1]}`;
  return gruplar.map((g) => `${aralik(g)} saatlerinde ortalama ${g.toplam / g.adet >= 0 ? "+" : "−"}${sayiTr(Math.abs(g.toplam / g.adet), 0)} kW ${g.yon} tahmin`).join("; ") + " (sistematik).";
}


/** İpucu yalnız gözlenen örüntüye göre: 10–16 arasında fazla tahmin → AC sınırı/kırpma; 05–10 arasında eksik tahmin → sis/gölgeleme. */
function sistematikIpucu(sp: SaatProfili): string {
  const saat = (x: string) => Number(x.split("–")[0]);
  const ogleFazla = sp.sistematik.some((x) => x.yon === "fazla" && saat(x.saat) >= 10 && saat(x.saat) < 16);
  const sabahEksik = sp.sistematik.some((x) => x.yon === "eksik" && saat(x.saat) < 10);
  const p: string[] = [];
  if (ogleFazla) p.push("Öğle saatlerinde sürekli fazla tahmin çoğu zaman AC sınırı ya da kırpma ayarına işaret eder; Santral ayarlarındaki AC sınırını kontrol edin.");
  if (sabahEksik) p.push("Sabah saatlerinde sürekli eksik tahmin yerel sis ya da gölgelemeye işaret eder.");
  return p.length ? " " + p.join(" ") : "";
}


export function Kalibrasyon({ plantId }: { plantId: string }) {
  const ds = useDamgaSurumu();   // 26.10 eşzamanlama
  // 24.10 açık tema geçiş turu — BEŞ İSTEK BAĞIMSIZ, BAYAT-ÖNCE (Portföy kalıbı). v2.327'nin tek kapısı KPI'ları en yavaş
  // isteğe (hava verisi tutarlılığı, hijyen) bekletiyordu. Şimdi kalibrasyon özeti gelir gelmez başlık + KPI'lar + sonuç
  // kartları; hijyen/kayma/kayıp zinciri/güç matrisi kartları kendi yanıtlarını boyutlu yer tutucuyla bekler. Bellekte son
  // özet varsa sayfa onunla anında çizilir. undefined = yolda, null = yok/alınamadı. Hesaplar ve metinler aynı.
  type Durum = "bekliyor" | "tamam" | "hata";
  const [k, setK] = useState<KalibrasyonOzeti | null | undefined>(() => bellekten.kalibrasyon(plantId));
  const [kD, setKD] = useState<Durum>("bekliyor");
  // 18.11 Kalibrasyon (Grup 1): altı teşhis yanıtı da BAYAT-ÖNCE (santral geçişinde bellekte olan anında, ağdan tazelenir); sayfa .akis
  // bölüm ritminde (kartlar 0 px bitişikti), sayfaya özel iskelet; kart başlıkları sayfa başlığını («Kalibrasyon») yinelemez.
  const [ky, setKy] = useState<Kayma | null | undefined>(() => bellekten.kayma(plantId));   // v2.253
  const [hj, setHj] = useState<Hijyen | null | undefined>(() => bellekten.hijyen(plantId));  // v2.254
  const [ka, setKa] = useState<KayipAgaci | null | undefined>(() => bellekten.kayipAgaci(plantId));
  const [gm, setGm] = useState<GucMatrisi | null | undefined>(() => bellekten.gucMatrisi(plantId));
  const [sp, setSp] = useState<SaatProfili | null | undefined>(() => bellekten.saatProfili(plantId));   // 04.11 v2.532: saat profili (Doğruluk'taki saat × gün haritasının yerine)
  const [kyp, setKyp] = useState<KayipAyrisimi | null | undefined>(() => bellekten.kayipAyrisimi(plantId));   // 04.11 v2.533 (P8a): gerçekleşen kayıp ayrışımı
  useEffect(() => {
    let acik = true;
    setK(bellekten.kalibrasyon(plantId)); setKD("bekliyor");
    setHj(bellekten.hijyen(plantId)); setKy(bellekten.kayma(plantId)); setKa(bellekten.kayipAgaci(plantId));
    setGm(bellekten.gucMatrisi(plantId)); setSp(bellekten.saatProfili(plantId)); setKyp(bellekten.kayipAyrisimi(plantId));   // 18.11 bayat-önce
    api.kalibrasyon(plantId).then((v) => { if (acik) { setK((e) => ayniysaEskisi(e, v)); setKD("tamam"); } }, () => { if (acik) { setK((e) => e ?? null); setKD("hata"); } });
    api.hijyen(plantId).then((v) => { if (acik) setHj((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setHj(null); });
    api.kayma(plantId).then((v) => { if (acik) setKy((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setKy(null); });
    api.kayipAgaci(plantId).then((v) => { if (acik) setKa((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setKa(null); });
    api.gucMatrisi(plantId).then((v) => { if (acik) setGm((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setGm(null); });
    api.saatProfili(plantId).then((v) => { if (acik) setSp((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setSp(null); });
    api.kayipAyrisimi(plantId).then((v) => { if (acik) setKyp((e) => ayniysaEskisi(e, v)); }, () => { if (acik) setKyp(null); });
    return () => { acik = false; };
  }, [plantId, ds]);   // 26.10 eşzamanlama
  const yuklendi = k !== undefined || kD !== "bekliyor";
  const tazeleniyor = yuklendi && kD === "bekliyor";
  const sr = (a: string, b: string) => <tr key={a}><td>{a}</td><td className="mono">{b}</td></tr>;
  const yzd = (v: number | null) => v === null ? "\u2014" : yuzdeTr(v, 1);
  const iyilesme = k && k.mape_once && k.mape_sonra
    ? Math.round((1 - k.mape_sonra / k.mape_once) * 100) : null;
  const AY = ["Oca","Şub","Mar","Nis","May","Haz","Tem","Ağu","Eyl","Eki","Kas","Ara"];
  const { n, oku } = useTema();
  // 04.11 v2.532: saate göre ortalama işaretli sapma — yatay çubuk; sıfır çizgisi, sağ fazla / sol eksik tahmin. Tek renk (sapma tahminin
  // ürünü: tahmin mavisi); yön rakamla ve ipucuyla söylenir, renk tek başına konuşmaz.
  const profilOption = useMemo<EChartsOption | null>(() => {
    if (!sp || !sp.profil.length) return null;
    // Solargis PDF standardı (26.12.2026): eksen, ızgara ve ipucu ortak rapor kurucusundan (grafik/rapor.ts); sapma çubuğu tahmin mavisi, sıfır çizgisi koyu taban
    const saatler = sp.profil.map((x) => x.saat);
    const degerler = sp.profil.map((x) => x.ort_hata_kw);
    // G3-B (UAT video U-6, 21.11): ±100 tabanı küçük santralde (sapma ±1 kW) çubukları görünmez ediyordu → eksen ucu veriden: |en büyük|×1,2'nin
    // 1-2-5 basamağına yuvarlanmış üstü (±1,2 → ±2; ±640 → ±1.000), taban ±1; 10 altında bir ondalık
    const enb = Math.max(1, Math.max(...degerler.map((v) => Math.abs(v ?? 0))) * 1.2);
    const us = Math.pow(10, Math.floor(Math.log10(enb))); const kat = enb / us;
    const tepe = (kat <= 1 ? 1 : kat <= 2 ? 2 : kat <= 5 ? 5 : 10) * us;
    return {
      animation: false, grid: { left: 64, right: 24, top: 8, bottom: 30 },
      tooltip: { ...raporIpucu(oku),
        formatter: (p0: unknown) => { const q = p0 as { dataIndex: number }; const x = sp.profil[q.dataIndex];
          return x.ort_hata_kw == null ? `${x.saat}: veri yok` : `${x.saat}: ${x.ort_hata_kw >= 0 ? "+" : ""}${sayiTr(x.ort_hata_kw, tepe < 10 ? 1 : 0)} kW (${x.ort_hata_kw >= 0 ? "fazla" : "eksik"} tahmin), ${sayiTr(x.n)} gün`; } },
      xAxis: { type: "value", min: -tepe, max: tepe, interval: tepe / 2, ...raporDegerEkseni(oku, true), axisLabel: { ...raporEksenYazisi(oku, true), formatter: (v: number) => `${v > 0 ? "+" : ""}${sayiTr(v, tepe < 10 ? 1 : 0)}` },
        name: "ort. sapma (kW) · sağ fazla, sol eksik tahmin", nameLocation: "middle", nameGap: 22 },
      yAxis: { type: "category", data: saatler, inverse: true, axisTick: { show: false }, axisLine: { show: false }, axisLabel: raporEksenYazisi(oku, true) },
      series: [{ type: "bar", data: degerler, barWidth: "58%", itemStyle: { color: seriRengi(oku, "tahmin") },
        markLine: { silent: true, symbol: "none", lineStyle: { color: oku("--chart-baseline"), width: 1, type: "solid" }, label: { show: false }, data: [{ xAxis: 0 }] } }],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sp, n]);
  const selale = useMemo(() => {
    const yap = (once: number | null, sonra: number | null, _birim: string): EChartsOption | null => {
      if (once === null || sonra === null) return null;
      const o = Math.abs(once), so = Math.abs(sonra);
      const d = so - o;
      const iyi = d < 0;
      // Solargis PDF standardı (26.12.2026): toplam sütunlar arduvaz (PDF kayıp diyagramının nötr sütunu), değişim iyileşmede tahmin mavisi, kayıpta kritik kırmızı (kart çipi ve açıklama «mavi: iyileşme, kızıl: kayıp» der)
      const veri = oku("--font");
      const toplamRengi = seriRengi(oku, "sinir");
      const et = (v: number) => yuzdeTr(v, 1);
      return {
        grid: { left: 44, right: 10, top: 30, bottom: 26 }, animation: false,
        xAxis: { type: "category", data: ["Fiziksel", "Kalibrasyon", "Kalibre"], ...raporTabanEkseni(oku) },
        yAxis: { type: "value", ...raporDegerEkseni(oku),
          min: +(Math.min(o, so) * 0.9).toFixed(1),
          max: +(Math.max(o, so) * 1.12).toFixed(1),
          axisLabel: { ...raporEksenYazisi(oku),
                       formatter: (v: number) => yuzdeTr(v, 1) } },
        series: [
          { type: "bar", stack: "s", barMaxWidth: 44, silent: true,
            itemStyle: { color: "transparent" },
            data: [0, Math.min(o, so), 0] },
          { type: "bar", stack: "s", barMaxWidth: 44,
            label: { show: true, position: "top", fontFamily: veri,
              fontSize: 13, fontWeight: 600, color: oku("--metin"),
              formatter: (pr: { dataIndex: number }) =>
                [et(o), `${d >= 0 ? "+" : ""}${sayiTr(d, 1)} puan`, et(so)][pr.dataIndex] },
            data: [
              { value: o, itemStyle: { color: toplamRengi } },
              { value: Math.abs(d), itemStyle: { color: iyi ? seriRengi(oku, "tahmin") : seriRengi(oku, "kritik") } },
              { value: so, itemStyle: { color: toplamRengi } },
            ] },
        ],
      };
    };
    return {
      mape: yap(k?.mape_once ?? null, k?.mape_sonra ?? null, "MAPE"),
      sapma: yap(k?.sapma_once ?? null, k?.sapma_sonra ?? null, "sapma"),
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [k, n]);
  const trTarih = (iso: string | null) => {
    if (!iso) return "\u2014";
    const d = new Date(iso);
    return `${d.getDate()} ${AY[d.getMonth()]} ${d.getFullYear()}`;
  };
  if (!yuklendi) return kalibrasyonCercevesi(<KayipAgaciKarti plantId={plantId} ilkVeri={ka} />, <GucMatrisiKarti plantId={plantId} ilkVeri={gm} />);   // 18.11 yükleme düzeltmesi: aynı <Sayfa> kökü; tipik yıl kartları aynı öğe
  return (
    <Sayfa baslik="Kalibrasyon"
      alt="Model santralinizin kendi verisiyle uyarlanır; sonucunu bu sayfada görürsünüz."
      sag={<span style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
        {(tazeleniyor || kD === "hata") && <span className="cip">{tazeleniyor ? "güncelleniyor" : "güncellenemedi"}</span>}
        {/* 23.10 altıncı tur: pasif düğmenin nedeni yalnız title'da (üzerine gelince) kalmıyor — altında açık yazı;
            davranış aynı (disabled). Satır içi opacity/cursor .dugme:disabled kuralıyla zaten sağlanıyor. */}
        <button className="dugme" disabled
          title="Kalibrasyon, ölçüm güncel kaldıkça (son 60 gün) her ay otomatik yenilenir ve kapıyı geçerse devreye girer; elle yeniden kalibrasyon henüz panelde değil">Yeniden kalibre et</button>
        <span className="soluk t-etiket" style={{ textAlign: "right" }}>ölçüm güncel kaldıkça her ay otomatik yenilenir; elle yenileme henüz panelde değil</span>
      </span>}>
      <div className="akis">
      <section className="bolum">
      <div className="ozet-bas">Sonuç<span className="sag">kalibre model, fiziksel modele karşı</span></div>
      {yuklendi && !k && (
        <Kart baslik="Aktif kalibrasyon yok">
          <div className="bos-durum">
            <div className="bos-bas">Bu santral için aktif bir kalibrasyon kaydı yok.</div>
            <p>SCADA verisi yükleyip kalibre tahmine geçtiğinizde bu sayfa kendiliğinden dolar; kalibrasyon, ölçümleriniz güncel kaldıkça her ay otomatik yenilenir (kabul kapısını geçmezse mevcut model korunur).</p>
          </div>
        </Kart>
      )}
      {k && (<>
      {k.uyarilar.length > 0 && (
        <div className="t-ikincil" style={{ background: "var(--uyari-zemin)", border: "1px solid var(--uyari)", borderRadius: "var(--rk)", padding: "12px 16px", marginBottom: 14, color: "var(--metin)" }}>
          <b>Kalibrasyon uyarısı</b>
          <ul className="not-listesi" style={{ marginTop: 4 }}>{k.uyarilar.map((u) => <li key={u}>{u}</li>)}</ul>
        </div>
      )}
      <div className="ızgara satir-3">
        <Kpi etiket={`Kalibrasyon uyum hatası (örneklem içi MAPE), Mod ${k.mode}`} deger={yzd(k.mape_sonra)}
             alt="uydurma dönemiyle aynı saatler; gelecek doğruluğu değil — tahmin doğruluğu Doğruluk sayfasındaki WMAPE'dir" />   {/* Faz 0 P0-04 (20.11) */}
        <Kpi etiket="Kronolojik holdout (son %20) MAPE" deger={k.mape_holdout == null ? "\u2014" : yzd(k.mape_holdout)}
             alt={k.mape_holdout == null ? (k.holdout_not ?? "bu kayıtta holdout ölçümü yok; sonraki kalibrasyonda hesaplanır") : `örneklem dışı: ilk %80 ile uydurulan modelin son dilimdeki ${sayiTr(k.holdout_saat ?? 0)} geçerli gündüz saatindeki hatası (ölçülen ışınımla); üretim parametreleri tüm pencereden`} />   {/* Faz 0 P0-04 (C4-1) */}
        <Kpi etiket="Fiziksel model, aynı dönem" deger={yzd(k.mape_once)}
             alt="karşılaştırma tabanı" />
        <Kpi etiket="İyileşme" deger={iyilesme === null ? "\u2014" : `%${iyilesme}`}
             ton={iyilesme !== null && iyilesme < 0 ? "uyari" : undefined}
             alt={iyilesme === null ? "\u2014"
               : iyilesme > 0 ? "kalibrasyon kazancı"
               : "Saatlik hata kazancı yok; sapma düzeltmesi için Mod C etkin"} />
      </div>
      <div className="ızgara" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)" }}>
        <Kart baslik="Katsayılar ve dönem">   {/* 18.11: «Kalibrasyon sonuçları» sayfa başlığını yineliyordu; içerik katsayı, anahtar ve tarih */}
          <table className="veri"><tbody>
            {sr("Sistem verim katsayısı", k.eta_bos === null ? "\u2014" : sayiTr(k.eta_bos, 3))}
            {sr("Çift yüzlü panel kazancı", k.bg === null ? "\u2014" : sayiTr(k.bg, 3))}
            {sr("Geçerli saat", k.gecerli_saat === null ? "\u2014" : sayiTr(k.gecerli_saat))}
            {/* v2.255: fizik terimleri — yöntem adı değil, açık/kapalı dili */}
            {sr("Geliş açısı düzeltmesi", k.fizik_terimleri ? (k.fizik_terimleri.iam === "none" ? "kapalı" : "açık") : "\u2014")}
            {sr("Spektral düzeltme", k.fizik_terimleri ? (k.fizik_terimleri.spektral === "none" ? "kapalı" : "açık") : "\u2014")}
            {sr("Gök açıklığı referansı", k.fizik_terimleri ? (k.fizik_terimleri.kt_referans === "ineichen" ? "açık gök modeli" : "atmosfer üstü") : "\u2014")}
            {sr("Kirlenme modeli", k.fizik_terimleri ? (k.fizik_terimleri.kirlenme && k.fizik_terimleri.kirlenme !== "none" ? "açık" : "kapalı") : "\u2014")}
            {sr("Kar örtüsü modeli", k.fizik_terimleri ? (k.fizik_terimleri.kar && k.fizik_terimleri.kar !== "none" ? "açık" : "kapalı") : "\u2014")}
            {sr("Kalibrasyon tarihi", trTarih(k.tarih))}
          </tbody></table>
        </Kart>
        <Kart baslik={SAPMA_ETIKETI} alt={SAPMA_NOTU}>
          <div style={{ display: "flex", alignItems: "baseline", gap: 14 }}>
            <span className="sayi-buyuk" style={{ fontSize: 22, color: "var(--soluk)" }}>{yzd(k.sapma_once)}</span>
            <span style={{ color: "var(--soluk)" }}>{"\u2192"}</span>
            <span className="sayi-buyuk" style={{ fontSize: 30 }}>{yzd(k.sapma_sonra)}</span>
          </div>
          <p className="t-ikincil" style={{ color: "var(--soluk)", margin: "14px 0 0" }}>
            Fiziksel model → kalibre model. Bu değer kalibrasyon dönemindeki sistematik sapmadır;
            saatlik tahmin doğruluğu Doğruluk sayfasında ölçülür.
          </p>
        </Kart>
      </div>
      {(selale.mape || selale.sapma) && (
        <Kart baslik="Etkisi" alt="Fiziksel modelden kalibre modele"
          sag={<span className="cip"><Meta items={["mavi: iyileşme", "kızıl: kayıp", "eksen kırpılmış"]} /></span>}>
          <div className="ızgara" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)" }}>
            {selale.mape && (
              <div>
                <p className="t-ikincil" style={{ fontWeight: 600, color: "var(--metin)", margin: "0 0 4px" }}>Saatlik hata — MAPE</p>
                <EChart option={selale.mape} height={210}
                  ariaLabel="Fiziksel modelden kalibre modele MAPE değişimi" />
              </div>
            )}
            {selale.sapma && (
              <div>
                <p className="t-ikincil" style={{ fontWeight: 600, color: "var(--metin)", margin: "0 0 4px" }}>Enerji sapması — mutlak %</p>
                <EChart option={selale.sapma} height={210}
                  ariaLabel="Fiziksel modelden kalibre modele mutlak enerji sapması" />
              </div>
            )}
          </div>
          <p className="t-ikincil" style={{ color: "var(--soluk)", margin: "12px 0 0" }}>
            Orta basamak kalibrasyonun katkısıdır: aşağı inen mavi basamak iyileşmeyi,
            yukarı çıkan kızıl basamak kaybı gösterir.
          </p>
        </Kart>
      )}
      </>)}
      </section>
      <section className="bolum">
      <div className="ozet-bas">Veri kalitesi<span className="sag">kırpma, kısıt ve kayıp ayrışımı</span></div>
      {/* v2.254 (Dalga 3.9): kırpma (AC tavanı) ve şebeke kısıntısı — ölçüm silinmez, bayraklanır;
          kısıntı karne ve kalibrasyon dışı, kırpma yalnız kalibrasyon dışı. */}
      <Kart baslik="Veri temizliği" alt="AC sınırında kırpma ve şebeke kısıtı"
        sag={<span style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
          {/* 23.10 altıncı tur: pencere bitişi TR tarihle; 60 günden eski pencere rozetle söylenir (tarih aynen API'den) */}
          <span className="cip">{hj ? <Meta items={[`son ${sayiTr(hj.pencere_gun)} ölçüm günü`, hj.son_olcum && `bitiş ${tarihTr(hj.son_olcum)}`, `${sayiTr(hj.saat)} saat`]} /> : hj === undefined ? "hesaplanıyor" : "alınamadı"}</span>
          {hj?.son_olcum && gunFarki(hj.son_olcum) > 60 && <span className="rozet rozet-uyari" title="Ölçüm penceresi bugünden uzak; yeni SCADA yüklenince yenilenir">{sayiTr(gunFarki(hj.son_olcum))} gün önce bitti</span>}
        </span>}>
        {hj ? (
          <>
            <div className="ızgara satir-3" style={{ gap: 12 }}>
              <div className="kpi"><div className="kpi-et">AC sınırında kırpılan</div>
                <div className="kpi-dg">{sayiTr(hj.kirpma_saat)} <small>saat</small></div>
                <div className="kpi-br">{sayiTr(hj.kirpma_gun)} gün; değerlendirmede sayılır, kalibrasyona girmez</div></div>
              <div className="kpi"><div className="kpi-et">Şebeke kısıtı</div>
                <div className="kpi-dg">{hj.kisinti_aranabildi ? <>{sayiTr(hj.kisinti_saat)} <small>saat</small></> : "—"}</div>
                <div className="kpi-br">{hj.kisinti_aranabildi ? `${sayiTr(hj.kisinti_gun)} gün; değerlendirme ve kalibrasyon dışı` : "aranmadı; beklenen üretim tahmini olmadan kısıt ayırt edilemez"}</div></div>
              <div className="kpi"><div className="kpi-et">Kısıt olmasaydı</div>
                <div className="kpi-dg">{hj.kisinti_aranabildi ? <>+{sayiTr(hj.kisinti_kayip_kwh / 1000, 2)} <small>MWh</small></> : "—"}</div>
                <div className="kpi-br">{hj.kisinti_aranabildi ? "kısıt saatlerinde beklenen − gerçekleşen" : "hesaplanmadı; kısıt aranmayınca kayıp da yok"}</div></div>
            </div>
            <details className="aciklama">
              <summary>Kırpma ve kısıt nasıl ayrılır</summary>
              <p>
                Kırpma: üretimin AC sınırına dayandığı saatlerdir; gerçek üretimdir ve tahmin de bu sınırı bilir, ancak
                sınırlanmış güç panel fiziğini yansıtmadığından kalibrasyon bu saatleri kullanmaz. Kısıt: beklenenin çok
                altında ve düz seyreden bloklardır; şebeke kısıtının izidir, bulut düşüşü düz olmaz. Her gece yeniden
                değerlendirilir; hiçbir ölçüm silinmez. {hj.beklenen_kapsama != null && `Beklenen üretim saatlerin ${yuzdeTr(hj.beklenen_kapsama * 100, 0)}'inde vardı.`}
              </p>
            </details>
          </>
        ) : hj === undefined ? HJ_ISK : <p className="soluk" style={{ margin: 0 }}>Veri temizliği özeti şu anda alınamadı.</p>}
      </Kart>
      {/* 04.11 v2.533 (P8a, IH-087): gerçekleşen kayıp ayrışımı — nedene göre saat / kWh / TL; beklenen hava tahmini girdili fizik modeli,
          TL satış fiyatıyla gelir kaybı tahmini; her satır KPI'dan dışlanıp dışlanmadığını söyler */}
      <Kart baslik="Gerçekleşen kayıp ayrışımı" alt="Beklenen ile gerçekleşen arasındaki açık, nedene göre; son 30 ölçüm günü"
        sag={kyp?.durum === "ok" ? <Cipler items={[`${sayiTr(kyp.mumkun_saat ?? 0)} saat`, kyp.son_olcum && `bitiş ${tarihTr(kyp.son_olcum)}`, kyp.epi != null && `EPI ${yuzdeTr(kyp.epi * 100, 1)}`, kyp.fiyat?.etiket]} />   /* G3-C (U-12): 3+ bilgi ayrı haplar */
          : <span className="cip">{kyp === undefined ? "hesaplanıyor" : kyp?.durum === "yetersiz" ? "üretim mümkün saat yetersiz" : kyp ? "veri yok" : "alınamadı"}</span>}>
        {/* v2.608 (Faz 5 F5-E) aşamalı açılım: başlık çipi EPI ve kapsamı söyler; tablo katlı */}
        {kyp === undefined ? <MetinIskeleti satir={2} /> : kyp?.durum === "ok" && kyp.satirlar ? (
          <Katla ozet="Nedene göre kayıp tablosu" not="EPI, nedeni bilinen kayıp ve TL karşılığı">
              <div className="ızgara satir-3" style={{ gap: 12 }}>
                <div className="kpi"><div className="kpi-et">Enerji performans indeksi (EPI)</div>
                  <div className="kpi-dg">{kyp.epi != null ? <>{yuzdeTr(kyp.epi * 100, 1)}</> : "—"}</div>
                  <div className="kpi-br">gerçekleşen {sayiTr((kyp.uretim_kwh ?? 0) / 1000, 1)} MWh / beklenen {sayiTr((kyp.beklenen_kwh ?? 0) / 1000, 1)} MWh</div></div>
                <div className="kpi"><div className="kpi-et">Nedeni bilinen kayıp</div>
                  <div className="kpi-dg">{sayiTr((kyp.toplam_kayip_kwh ?? 0) / 1000, 1)} <small>MWh</small></div>
                  <div className="kpi-br">talimat, bakım, kesinti, kısıt ve arıza saatleri; kırpma kWh'si hesaplanmaz</div></div>
                <div className="kpi"><div className="kpi-et">TL karşılığı</div>
                  <div className="kpi-dg">{kyp.fiyat?.kaynak === "yok" ? "—" : <>{sayiTr((kyp.toplam_kayip_tl ?? 0) / 1000, 1)} <small>bin TL</small></>}</div>
                  <div className="kpi-br">{kyp.fiyat?.etiket ?? "fiyat yok"}{(kyp.fiyat?.senaryo_saat ?? 0) > 0 ? `; ${sayiTr(kyp.fiyat?.senaryo_saat ?? 0)} saat senaryo fiyatı` : ""}; gelir kaybı tahmini, fatura kalemi değil</div></div>
              </div>
              <div className="grafik-kaydir" style={{ marginTop: 12 }}>
                <table className="veri">
                  <thead><tr><th>Neden</th><th>Kaynak</th><th>Saat</th><th>Kayıp (kWh)</th><th>Kayıp (TL)</th><th>KPI'dan dışlanır</th></tr></thead>
                  <tbody>
                    {kyp.satirlar.map((r) => (
                      <tr key={r.neden}><td>{r.etiket}{r.not ? <span className="soluk t-etiket" style={{ display: "block" }}>{r.not}</span> : null}</td><td className="soluk">{r.kaynak}</td>
                        <td className="mono">{sayiTr(r.saat)}</td><td className="mono">{r.kayip_kwh != null ? sayiTr(r.kayip_kwh, 0) : "—"}</td><td className="mono">{r.kayip_tl != null ? sayiTr(r.kayip_tl, 0) : "—"}</td>
                        <td>{r.kpi_disi == null ? "—" : r.kpi_disi ? "evet" : "hayır"}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>{kyp.not}</p>
          </Katla>
        ) : (
            <p className="soluk" style={{ margin: 0 }}>{kyp?.durum === "yetersiz" ? "Üretim mümkün saat sayısı henüz yetersiz (en az 24 saat)." : kyp ? "Beklenen ve gerçekleşen çifti birikmedi; ölçüm yüklemeleri sürdükçe dolar." : "Kayıp ayrışımı şu anda alınamadı."}</p>
          )}
      </Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Teşhis<span className="sag">hava verisi ve saate göre sapma</span></div>
      {/* v2.253 (Dalga 2.8b): eğitim/servis kayması — kalibrasyon arşiv meteosuyla, tahmin servisi tahmin
          meteosuyla çalışır; aynı saatlerde dağılım/sapma farkı bant sapmasının olası adresidir. */}
      <Kart baslik="Hava verisi tutarlılığı" alt="Kalibrasyon ve tahmin aynı veriyi mi görüyor?"
        sag={<span className="cip">{ky ? <Meta items={[`${sayiTr(ky.n_saat)} saat`, ky.hukum]} /> : ky === undefined ? "hesaplanıyor" : "alınamadı"}</span>}>
        {/* v2.608 (Faz 5 F5-E) aşamalı açılım: hüküm başlık çipinde; girdi tablosu katlı, kayma varsa açık başlar */}
        {ky === undefined ? <MetinIskeleti satir={2} /> : ky && ky.ozellikler.length > 0 ? (
          <Katla ozet="Girdi karşılaştırması" not={ky?.hukum === "KAYMA" ? "kayma var; tablo açık" : "dağılım farkı ve sapma, girdi başına"} acik={ky?.hukum === "KAYMA"}>
              <div className="grafik-kaydir">
                <table className="veri">
                  <thead><tr><th>Girdi</th><th>Saat</th><th>Dağılım farkı (PSI)</th><th>KS</th><th>Tahmin − kalibrasyon</th><th>Hüküm</th></tr></thead>
                  <tbody className="mono">
                    {ky.ozellikler.map((o) => (
                      <tr key={o.ad}><td>{o.etiket}</td><td>{sayiTr(o.n)}</td><td>{sayiTr(o.psi, 3)}</td><td>{sayiTr(o.ks, 3)}</td>
                        <td>{sayiTr(o.sapma, 2)}{o.sapma_pct != null ? ` (${yuzdeTr(o.sapma_pct, 1)})` : ""}</td>
                        <td style={{ color: o.hukum === "KAYMA" ? "var(--uyari-metin)" : o.hukum === "dikkat" ? "var(--soluk)" : "var(--basari-metin)" }}>{o.hukum}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <details className="aciklama">
                <summary>Veri kaynakları ve eşikler</summary>
                <p>
                  Kalibrasyon verisi: {ky.kaynak.egitim}; tahmin verisi: {ky.kaynak.servis}. {ky.kaynak.not}. PSI &lt; 0,10 uyumlu, 0,10–0,25 dikkat, &gt; 0,25 kayma.
                  Kayma varsa tahmin aralığındaki sapmanın nedeni büyük olasılıkla buradadır; bu kart yalnız ölçer, düzeltme yapmaz.
                </p>
              </details>
          </Katla>
        ) : (
            /* 23.10 altıncı tur: boş durum iki kademe — kısa başlık + API'nin nedeni aynen */
            <div className="bos-durum">
              <div className="bos-bas">{ky ? "Karşılaştırma henüz yapılamadı" : "Karşılaştırma şu anda alınamadı"}</div>
              <p>{ky ? (ky.not ? ky.not : "Ortak saat yetersiz; en az 48 saat gerekir.") : "Sunucu yanıt vermedi; sayfayı yenileyin."}</p>
            </div>
          )}
      </Kart>
      {/* 04.11 v2.532: Doğruluk'taki saat × gün hata haritası kaldırıldı — müşteri için karar üretmiyordu, 720 hücre bir çubuk grafiğin
          söylediğini söylüyordu. Haritanın tek işe yarar bilgisi (saate göre sistematik sapma) kalibrasyonun teşhis girdisi olarak burada. */}
      <Kart baslik="Saate göre ortalama sapma" alt="Tahmin − gerçekleşen, son 30 ölçüm günü; sistematik sapma kalibrasyonun ilk hedefidir"
        sag={<span className="cip" title={sp ? `saat dilimi ${sp.tz}` : undefined}>{sp ? <Meta items={[sp.gun_sayisi ? `${sayiTr(sp.gun_sayisi)} gün` : "veri yok", sp.ilk_gun && sp.son_gun && `${tarihTr(sp.ilk_gun)} – ${tarihTr(sp.son_gun)}`, "0–24 saat ufku"]} /> : sp === undefined ? "hesaplanıyor" : "alınamadı"}</span>}>
        {sp === undefined ? SP_ISK : sp && sp.gun_sayisi > 0 && profilOption ? (
          <>
            <EChart option={profilOption} height={300} ariaLabel="Saate göre ortalama tahmin sapması, yatay çubuk" />
            <p className="t-ikincil" style={{ margin: "10px 0 0" }}>
              {sp.sistematik.length
                ? <>{sistematikCumlesi(sp)} Kalibrasyon bu saatleri hedefler.{sistematikIpucu(sp)}</>
                : <>Hiçbir saatte sistematik sapma yok (ölçüt: ortalama sapma kurulu gücün %5'i olan {sayiTr(sp.esik_kw, 0)} kW'ı aşan ve en az 5 gün gözlenen saat).</>}
            </p>
          </>
        ) : (
          <p className="soluk" style={{ margin: 0 }}>{sp ? "Henüz karşılaştırılabilir tahmin–gerçekleşen çifti birikmedi; ölçüm yüklemeleri sürdükçe dolar." : "Saat profili şu anda alınamadı."}</p>
        )}
      </Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Tipik yıl<span className="sag">kayıp zinciri ve panel verimi</span></div>
      <KayipAgaciKarti plantId={plantId} ilkVeri={ka} />
      <GucMatrisiKarti plantId={plantId} ilkVeri={gm} />
      </section>
      <ModCYonetim plantId={plantId} />   {/* T5-I: yalnız yönetici; yalnız görüntüleme (yönetici olmayan oturumda çizilmez, istek atılmaz) */}
      </div>
    </Sayfa>
  );
}


/** 18.11 (Grup 1) → 18.11 yükleme düzeltmesi — Kalibrasyon yükleme çerçevesi: dört bölüm gerçek başlık ve kart adlarıyla anında; katsayı tablosu
 *  gerçek satır etiketleriyle, KPI'lar gerçek etiketleriyle, grafikler gerçek yükseklikte boş alan (ÖLÇÜLDÜ 1440: önce 673 → 3.434 px, ayrı bileşen
 *  kökü; kartlar 463/463/389/300/146/146/473/574/300 px). Düz işlev: içerikle aynı <Sayfa> kökü; tipik yıl kartları iki durumda aynı öğe. */
const KATSAYI_ETIKET = ["Sistem verim katsayısı", "Çift yüzlü panel kazancı", "Geçerli saat", "Geliş açısı düzeltmesi", "Spektral düzeltme", "Gök açıklığı referansı", "Kirlenme modeli", "Kar örtüsü modeli", "Kalibrasyon tarihi"] as const;
const HJ_ISK = (
  <div className="ızgara satir-3" style={{ gap: 12 }}>
    <KpiIskeleti etiket="AC sınırında kırpılan" alt={1} />
    <KpiIskeleti etiket="Şebeke kısıtı" alt={1} />
    <KpiIskeleti etiket="Kısıt olmasaydı" alt={1} />
  </div>);
const SP_ISK = <><GrafikIskeleti yukseklik={300} /><div style={{ marginTop: 10 }}><MetinIskeleti satir={1} /></div></>;
function kalibrasyonCercevesi(kayipAgaci: React.ReactNode, gucMatrisi: React.ReactNode) {
  return (
    <Sayfa baslik="Kalibrasyon" alt="Model santralinizin kendi verisiyle uyarlanır; sonucunu bu sayfada görürsünüz.">
      <div className="akis">
      <section className="bolum">
      <div className="ozet-bas">Sonuç<span className="sag">kalibre model, fiziksel modele karşı</span></div>
      <div className="ızgara satir-3">
        <KpiIskeleti etiket="Kalibrasyon uyum hatası (örneklem içi MAPE)" alt={1} />
        <KpiIskeleti etiket="Fiziksel model, aynı dönem" alt={1} />
        <KpiIskeleti etiket="İyileşme" alt={1} />
      </div>
      <div className="ızgara" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)" }}>
        <Kart baslik="Katsayılar ve dönem">
          <table className="veri iskelet-tablo" aria-hidden="true"><tbody>{KATSAYI_ETIKET.map((a) => <tr key={a}><td>{a}</td><td><span className="iskelet-alan iskelet-cubuk" style={{ width: 64 }} /></td></tr>)}</tbody></table>
        </Kart>
        <Kart baslik={SAPMA_ETIKETI} alt={SAPMA_NOTU}>
          <div style={{ display: "flex", alignItems: "baseline", gap: 14 }} aria-hidden="true"><span className="iskelet-alan iskelet-cubuk" style={{ width: 64, height: 24 }} /><span style={{ color: "var(--soluk)" }}>{"\u2192"}</span><span className="iskelet-alan iskelet-cubuk" style={{ width: 84, height: 32 }} /></div>
          <div style={{ marginTop: 14 }}><MetinIskeleti satir={2} /></div>
        </Kart>
      </div>
      <Kart baslik="Etkisi" alt="Fiziksel modelden kalibre modele">
        <div className="ızgara" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)" }}><GrafikIskeleti yukseklik={210} /><GrafikIskeleti yukseklik={210} /></div>
      </Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Veri kalitesi<span className="sag">kırpma, kısıt ve kayıp ayrışımı</span></div>
      <Kart baslik="Veri temizliği" alt="AC sınırında kırpma ve şebeke kısıtı" sag={<span className="cip">hesaplanıyor</span>}>{HJ_ISK}</Kart>
      <Kart baslik="Gerçekleşen kayıp ayrışımı" alt="Beklenen ile gerçekleşen arasındaki açık, nedene göre; son 30 ölçüm günü" sag={<span className="cip">hesaplanıyor</span>}><MetinIskeleti satir={2} /></Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Teşhis<span className="sag">hava verisi ve saate göre sapma</span></div>
      <Kart baslik="Hava verisi tutarlılığı" alt="Kalibrasyon ve tahmin aynı veriyi mi görüyor?" sag={<span className="cip">hesaplanıyor</span>}><MetinIskeleti satir={2} /></Kart>
      <Kart baslik="Saate göre ortalama sapma" alt="Tahmin − gerçekleşen, son 30 ölçüm günü; sistematik sapma kalibrasyonun ilk hedefidir">{SP_ISK}</Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Tipik yıl<span className="sag">kayıp zinciri ve panel verimi</span></div>
      {kayipAgaci}
      {gucMatrisi}
      </section>
      <span className="gorsel-gizli" role="status" aria-live="polite">Kalibrasyon yükleniyor…</span>
      </div>
    </Sayfa>
  );
}


/** v2.525 (raporlama; IH-096/105/107, B14/B17) — Dönem raporu: ay / çeyrek / yıl seçici, geçmiş dönem yeniden üretilebilir; önizleme (özet)
 *  ve HTML indirme. Zamanlanmış gönderim: ayın gününde önceki ayın raporu alıcılara e-posta (SMTP yoksa dürüstçe söylenir). */
const GONDERIM_DURUM: Record<string, string> = { gonderildi: "gönderildi", gonderim_hatasi: "gönderilemedi (e-posta)", rapor_hatasi: "rapor üretilemedi", posta_yapilandirilmadi: "e-posta sunucusu yapılandırılmadı", alici_yok: "alıcı yok" };
const VERI_DURUMU: Record<string, { etiket: string; sinif: string }> = { tam: { etiket: "tam veri", sinif: "rozet-ok" }, kismi: { etiket: "kısmi veri", sinif: "rozet-dikkat" }, yok: { etiket: "veri yok", sinif: "rozet-notr" } };
const zamanTr = (iso: string) => { const p = yerelParca(new Date(iso), PIYASA_TZ); const iki = (x: number) => String(x).padStart(2, "0"); return `${iki(p.d)}.${iki(p.m)}.${p.y} ${iki(p.saat)}:${iki(p.dakika)}`; };   // panelin diğer tarihleriyle aynı biçim (gg.aa.yyyy ss:dd)

function DonemRaporuKarti({ plantId }: { plantId: string }) {
  const santralTz = bellekten.santralTz(plantId);
  const [donem, setDonem] = useState(() => raporOncekiAy(new Date(), santralTz));
  const [v, setV] = useState<RaporDonemVeri | null>(null);
  const [mesgul, setMesgul] = useState<"onizle" | "indir" | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  const secenekler = useMemo(() => raporDonemSecenekleri(new Date(), santralTz), [santralTz]);
  const dene = async (ne: "onizle" | "indir") => {
    setHata(null); setMesgul(ne);
    try { if (ne === "onizle") setV(await api.raporDonem(plantId, donem)); else await api.raporDonemIndir(plantId, donem); }
    catch (e) { setHata(String((e as Error).message ?? e)); } finally { setMesgul(null); }
  };
  const oz = v?.ozet; const yuzde = (p: number | null | undefined) => yuzdeTr(p, 1, true);   // 16.11: ortak kural
  return (
    <Kart baslik="Dönem raporu" alt="Ay, çeyrek ya da yıl seçin; geçmiş her dönem yeniden üretilebilir. İçerik: üretim ve gün başı beklentisi, olay kaydı, olay kaydına göre kullanılabilirlik, ölçülen ışınım varsa performans oranı ile ölçülen havayla beklenen üretim ve EPI, ay döneminde uzlaştırma kalemleri (yeniden hesap) ve yüklü EPİAŞ bildirimi."
      sag={<span className="dugme-sira kart-arac">
        <Secici className="girdi" value={donem} onChange={(e) => { setDonem(e.target.value); setV(null); }} aria-label="Dönem">
          {secenekler.map((s) => <option key={s.kod} value={s.kod}>{s.etiket}</option>)}</Secici>
        <button className="dugme" disabled={mesgul !== null} onClick={() => dene("onizle")}>{mesgul === "onizle" ? "Hazırlanıyor…" : "Önizle"}</button>
        <button className="dugme" disabled={mesgul !== null} onClick={() => dene("indir")}>{mesgul === "indir" ? "Hazırlanıyor…" : "HTML indir"}</button></span>}>
      {hata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>{hata}</p>}
      {v && oz && (
        <>
          <p className="t-ikincil" style={{ margin: "0 0 10px", lineHeight: 1.5 }}>
            <span className={`rozet rozet-kucuk ${VERI_DURUMU[oz.veri_durumu]?.sinif ?? "rozet-notr"}`} style={{ marginRight: 8 }}>{VERI_DURUMU[oz.veri_durumu]?.etiket ?? oz.veri_durumu}</span>
            <span className="soluk">{oz.veri_durumu_metni} Üretim zamanı {zamanTr(v.uretim_zamani)}; «HTML indir» aynı veriden o anda yeniden üretilir.</span>
          </p>
          <div className="ızgara satir-4" style={{ marginBottom: 12 }}>
            {/* T4.5-Ek (21.12.2026): karşılaştırılan üretim/beklenen yalnız ortak ve TAM günlerden; bütün dönem toplamı altta ayrı; kısmi günler sayılır */}
            <Kpi etiket={`Üretim, karşılaştırılan günler (${v.donem.etiket})`} deger={oz.karsilastirma?.uretim_kwh != null ? sayiTr(oz.karsilastirma.uretim_kwh / 1000, 1) : "—"} birim={oz.karsilastirma?.uretim_kwh != null ? "MWh" : undefined}
              alt={oz.uretim_kwh != null ? `bütün dönem ${sayiTr(oz.uretim_kwh / 1000, 1)} MWh; ${sayiTr(oz.saat)} / ${sayiTr(oz.beklenen_saat)} saat veri (${yuzdeTr(oz.kapsam_pct ?? 0, 0)})` : "dönemde SCADA ölçümü yok"} />
            <Kpi etiket="Beklenti, karşılaştırılan günler (gün başı P50)" deger={oz.karsilastirma?.beklenen_kwh != null ? sayiTr(oz.karsilastirma.beklenen_kwh / 1000, 1) : "—"} birim={oz.karsilastirma?.beklenen_kwh != null ? "MWh" : undefined}
              alt={oz.beklenen_kwh == null ? "arşivde gün başı tahmini yok" : oz.sapma_pct != null ? `sapma ${yuzde(oz.sapma_pct)}; ${sayiTr(oz.ortak_gun)} karşılaştırılan gün${(oz.kismi_gun ?? 0) > 0 ? `, ${sayiTr(oz.kismi_gun ?? 0)} kısmi gün karşılaştırma dışı` : ""}; bütün dönem ${sayiTr(oz.beklenen_kwh / 1000, 1)} MWh` : `karşılaştırılabilir tam gün yok${(oz.kismi_gun ?? 0) > 0 ? ` (${sayiTr(oz.kismi_gun ?? 0)} kısmi gün)` : ""}; bütün dönem ${sayiTr(oz.beklenen_kwh / 1000, 1)} MWh`} />
            <Kpi etiket="Kullanılabilirlik (olay kaydı)" deger={v.kullanilabilirlik ? yuzdeTr(v.kullanilabilirlik.oran * 100, 1) : "—"} alt={v.kullanilabilirlik ? `${sayiTr(oz.olay)} olay, ${sayiTr(oz.ariza)} arıza/hasar; ${sayiTr(v.kullanilabilirlik.ariza_esdeger_saat, 1)} eşdeğer saat` : "olay kaydı yok"} />
            <Kpi etiket="Performans oranı (temel)" deger={v.pr ? sayiTr(v.pr.pr, 3) : "—"} alt={v.pr ? `${sayiTr(v.pr.gun)} gün ölçülen ışınımla; sıcaklık düzeltmesiz` : "ölçülen düzlem ışınımı yok"} />
            {/* v2.542 (P8b-2): dönemin ölçülen havayla beklenen üretimi — raporda ayrı bölüm; burada yalnız EPI */}
            <Kpi etiket="EPI (ölçülen hava)" deger={v.performans?.durum === "ok" && v.performans.epi != null ? yuzdeTr(v.performans.epi * 100, 1) : "—"}
              alt={v.performans?.durum === "ok" ? `gerçekleşen / beklenen; ${v.performans.referans ?? ""}${v.performans.isinim?.durum === "ok" && v.performans.isinim.yil != null ? `; ışınım endeksi ${sayiTr(v.performans.isinim.yil, 2)}` : ""}` : (v.performans?.not ?? "beklenen üretim hesaplanamadı")} />
          </div>
          {v.uzlastirma?.satirlar && v.uzlastirma.satirlar.length > 0 && (
            <div className="grafik-kaydir" style={{ marginBottom: 8 }}><table className="veri">
              <thead><tr><th style={{ textAlign: "left" }}>Uzlaştırma kalemi (yeniden hesap)</th><th>PVQuant alacak (TL)</th><th>PVQuant borç (TL)</th><th>EPİAŞ alacak (TL)</th><th>EPİAŞ borç (TL)</th></tr></thead>
              <tbody>{v.uzlastirma.satirlar.map((r) => <tr key={r.kalem}><td style={{ textAlign: "left" }}>{r.kalem}</td>
                <td className="mono">{r.pvquant_alacak_tl != null ? sayiTr(r.pvquant_alacak_tl, 2) : "—"}</td><td className="mono">{r.pvquant_borc_tl != null ? sayiTr(r.pvquant_borc_tl, 2) : "—"}</td>
                <td className="mono">{r.epias_alacak_tl != null ? sayiTr(r.epias_alacak_tl, 2) : "—"}</td><td className="mono">{r.epias_borc_tl != null ? sayiTr(r.epias_borc_tl, 2) : "—"}</td></tr>)}</tbody>
            </table>
            <p className="soluk t-ikincil" style={{ margin: "6px 0 0" }}>{v.uzlastirma.guvenilirlik}{v.uzlastirma.nedenler?.length ? `: ${v.uzlastirma.nedenler.join("; ")}` : ""}{v.uzlastirma.bildirim ? `. EPİAŞ bildirimi: ${v.uzlastirma.bildirim.surum}.` : ". EPİAŞ bildirimi yüklenmedi (Mutabakat)."}</p></div>)}
          <p className="soluk t-ikincil" style={{ margin: 0 }}>{v.notlar.join(" ")} Tam rapor (günlük tablo, olay listesi, notlar) «HTML indir» ile.</p>
        </>)}
      {!v && !hata && <p className="soluk t-ikincil" style={{ margin: 0 }}>Önizleme için dönem seçip «Önizle»ye basın; dosya «HTML indir» ile iner.</p>}
    </Kart>
  );
}

function GonderimKarti({ plantId }: { plantId: string }) {
  const [g, setG] = useState<RaporGonderim | null | undefined>(undefined);
  const [aktif, setAktif] = useState(false); const [gun, setGun] = useState("3"); const [alicilar, setAlicilar] = useState("");
  const [durum, setDurum] = useState<{ metin: string; ton: "ok" | "hata" } | null>(null); const [mesgul, setMesgul] = useState(false);
  const ds = useDamgaSurumu();
  useEffect(() => { let acik = true; api.raporGonderim(plantId).then((r) => { if (!acik) return; setG(r); setAktif(r.aktif); setGun(String(r.gun)); setAlicilar(r.alicilar.join(", ")); }, () => { if (acik) setG(null); }); return () => { acik = false; }; }, [plantId, ds]);   // 16.11: yarış koruması
  const kaydet = () => {
    const n = Number(gun); if (!Number.isInteger(n) || n < 1 || n > 28) { setDurum({ metin: "Gün 1–28 arasında olmalı.", ton: "hata" }); return; }
    const al = alicilar.split(/[,;\s]+/).map((x) => x.trim()).filter(Boolean);
    setDurum(null); setMesgul(true);
    api.raporGonderimAyarla(plantId, { aktif, gun: n, alicilar: al }).then((r) => { setG(r); setDurum({ metin: "Kaydedildi.", ton: "ok" }); }).catch((e) => setDurum({ metin: String((e as Error).message ?? e), ton: "hata" })).finally(() => setMesgul(false));
  };
  const simdi = () => { setDurum(null); setMesgul(true);
    api.raporGonderimDene(plantId).then((r) => { setDurum({ metin: `${r.etiket}: ${GONDERIM_DURUM[r.durum] ?? r.durum} (${sayiTr(r.alici)} alıcı).`, ton: r.durum === "gonderildi" ? "ok" : "hata" }); return api.raporGonderim(plantId).then(setG); })
      .catch((e) => setDurum({ metin: String((e as Error).message ?? e), ton: "hata" })).finally(() => setMesgul(false)); };
  if (g === undefined) return <Kart baslik="Zamanlanmış gönderim"><YerTutucu yukseklik={250} /></Kart>;   // G2 O-1 (P-7): QA ölçümü dolu kart 353 px (iskelet kartı 238) → içerik ~250; 80 px iskelet alt kartları kaydırıyordu
  if (g === null) return <Kart baslik="Zamanlanmış gönderim"><p className="soluk" style={{ margin: 0 }}>Ayar alınamadı.</p></Kart>;
  return (
    <Kart baslik="Zamanlanmış gönderim" alt="Her ay seçtiğiniz günde önceki ayın dönem raporu e-postayla gönderilir. Alıcı girilmezse alarm alıcıları kullanılır."
      sag={<span className={`rozet rozet-kucuk ${g.aktif ? "rozet-ok" : "rozet-notr"}`}>{g.aktif ? `açık · ayın ${sayiTr(g.gun)}. günü` : "kapalı"}</span>}>
      <div className="form-izgara">
        <label className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}><input type="checkbox" checked={aktif} onChange={(e) => setAktif(e.target.checked)} /> Aylık gönderim açık</label>
        <label className="girdi-etiket">Ayın günü (1–28)<input className="girdi" inputMode="numeric" value={gun} onChange={(e) => setGun(e.target.value.replace(/[^0-9]/g, ""))} /></label>
        <label className="girdi-etiket form-tam">Alıcılar (virgülle; boşsa alarm alıcıları{g.varsayilan_alicilar.length ? `: ${g.varsayilan_alicilar.join(", ")}` : ""})
          <input className="girdi" value={alicilar} onChange={(e) => setAlicilar(e.target.value)} placeholder="ornek@sirket.com, mali@sirket.com" /></label>
        <div className="form-tam dugme-sira"><button className="dugme" disabled={mesgul} onClick={kaydet}>Kaydet</button>
          <button className="dugme" disabled={mesgul} onClick={simdi} title="Son tam ayın raporunu alıcılara şimdi gönderir">Şimdi gönder ({donemEtiket(raporOncekiAy(new Date(), bellekten.santralTz(plantId)))})</button>
          {durum && <span className={`ayar-durum ${durum.ton}`}>{durum.metin}</span>}</div>
      </div>
      <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>
        {g.son_gonderim ? `Son gönderim: ${g.son_donem ? donemEtiket(g.son_donem) + " raporu, " : ""}${zamanTr(g.son_gonderim)} — ${GONDERIM_DURUM[g.son_durum ?? ""] ?? g.son_durum ?? ""}.` : "Henüz gönderim yok."}
        {!g.posta_yapilandirildi ? " E-posta sunucusu bu kurulumda yapılandırılmadı; ayar saklanır, gönderim yapılmaz." : ""}
      </p>
    </Kart>
  );
}
export function Raporlar({ plantId }: { plantId: string }) {
  // v2.94: Hazirla canlandi — tek uretim kapisi HTTP'den; gecmis kosular
  // sabit ornek degil, forecast_runs'tan gercek liste.
  const [kosular, setKosular] = useState<KosuSatiri[]>([]);
  const [uretilen, setUretilen] = useState<string | null>(null);
  const [hata, setHata] = useState<string | null>(null);

  const ds = useDamgaSurumu();   // 26.10 eşzamanlama
  useEffect(() => {
    let acik = true;   // 16.11: yarış koruması — santral değişiminde eski koşu listesi yeninin üstüne yazılmaz
    api.kosular(plantId).then((v) => { if (acik) setKosular(v); }).catch(() => {});
    return () => { acik = false; };
  }, [plantId, ds]);

  const MODEL_AD: Record<string, string> = {
    hybrid_residual: "Hibrit", barhdadi_bennis: "Fizik",
    backtest: "Geriye dönük",
  };
  // 02.11 inceleme: «Mod C» çıplak kodu müşteri yüzünde açıklanır (forecast_service: A = fizik, B = kalibre fizik, C = fizik + öğrenilmiş düzeltme); kod fare ipucunda kalır
  const MOD_AD: Record<string, string> = { A: "A — fizik (kalibresiz)", B: "B — kalibre fizik", C: "C — fizik + öğrenilmiş düzeltme" };
  const tarihTr = (iso: string) => {
    const d = new Date(iso);
    const iki = (x: number) => String(x).padStart(2, "0");
    return iki(d.getDate()) + "." + iki(d.getMonth() + 1) + "." +
           d.getFullYear() + " " + iki(d.getHours()) + ":" + iki(d.getMinutes());
  };

  const [bulgular, setBulgular] = useState<DenetimBulgusu[] | null>(null);
  // v2.154: hata, basılan düğmenin KARTINDA görünür — eski hâli her hatayı
  // format ızgarasının altına düşürüyordu (pdf16 hatası düğmeden kopuktu).
  const [hataFmt, setHataFmt] = useState<"pdf" | "pdf16" | "xlsx" | "json" | null>(null);
  // v2.351: JSON önizleme — indirme ham kalır, okunur görünüm panelde açılır
  const [onizleme, setOnizleme] = useState<RaporJson | null>(null);
  const onizle = async () => {
    setUretilen("json-onizle"); setHata(null); setHataFmt(null);
    try { setOnizleme(await api.raporJson(plantId)); }
    catch (e) { setHataFmt("json"); setHata(e instanceof Error ? e.message : String(e)); }
    finally { setUretilen(null); }
  };
  const hazirla = async (fmt: "pdf" | "pdf16" | "xlsx" | "json") => {
    setUretilen(fmt); setHata(null); setBulgular(null); setHataFmt(null);
    try { await api.raporIndir(plantId, fmt); }
    catch (e) {
      // v2.147 (Adim 4): denetim bulgulari artik logda degil ekranda —
      // kapi neyi neden durdurdu, beklenen/bulunan degerleriyle gorunur.
      setHataFmt(fmt);
      if (e instanceof RaporDenetimHata) { setHata(e.message); setBulgular(e.bulgular); }
      else setHata(e instanceof Error ? e.message : String(e));
    }
    finally { setUretilen(null); }
  };
  const hataSatiri = (
    <p className="t-ikincil" style={{ color: "var(--ikincil)", margin: "12px 0 0", lineHeight: 1.65 }}>{hata}</p>
  );

  const kartlar: [string, "pdf" | "xlsx" | "json", string][] = [
    // v2.344: yönetici özeti artık 16 sayfalık motorun seçkisi (eski
    // reportlab PDF'i emekli) — karne verisi yoksa karne sayfası düşer.
    // v2.351: kurumsal ton (kullanıcı geri bildirimi) — sürüm numarası ve şema
    // jargonu kartta yok; her kart tek cümlede ne işe yaradığını söyler.
    // Teknik ayrıntı (şema sürümü, sözleşme ucu) dosyanın kendi künyesindedir.
    ["PDF", "pdf", "Yönetici özeti: dönem beklentisi, tahmin aralığı, doğruluk karnesi ve kalibrasyon sonucu tek belgede."],
    ["Excel", "xlsx", "Çalışma dosyası: saatlik seri, günlük özet, doğruluk karnesi, performans ve santral bilgileri; formüller kaynağını gösterir."],
    ["JSON", "json", "Sistem entegrasyonu: saatlik ve günlük tahmin, tahmin aralığı ve doğruluk özeti; sürümlü, belgelenmiş veri yapısı."],
  ];
  return (
    <Sayfa baslik="Raporlar"
      alt="Tahmin bölümleri tahmin arşivinden üretilir (tahminler güncellenmez, yenisi eklenir); üretim, olay, uzlaştırma ve kalibrasyon bölümleri ilgili kayıtlardan o anda alınır. Her rapor dönemini, veri kapsamını ve üretim zamanını taşır.">
      <ModulNotu kod="rapor_gelismis" />
      <DonemRaporuKarti plantId={plantId} />
      <div style={{ height: 14 }} />
      <GonderimKarti plantId={plantId} />
      <div style={{ height: 14 }} />
      <Kart baslik="16 sayfalık müşteri raporu">
        <div className="t-ikincil" style={{ color: "var(--ikincil)", lineHeight: 1.6 }}>
          Kapaktan eklere tam rapor: doğruluk karnesi, hata dağılımı,
          kalibrasyon, veri kalitesi, iklim beklentisi ve tahmin yöntemi özeti.
          A4, 16 sayfa, PDF.
        </div>
        <button className="dugme" disabled={uretilen !== null}
          onClick={() => hazirla("pdf16")}
          style={{ width: "100%", marginTop: 14 }}>
          {uretilen === "pdf16" ? "Hazırlanıyor…" : "Hazırla"}
        </button>
        {hata && hataFmt === "pdf16" && hataSatiri}
        {bulgular && (
          <div style={{ marginTop: 12 }}>
            {bulgular.map((b, i) => (
              <div key={i} style={{
                borderLeft: `3px solid ${b.seviye === "hata" ? "var(--uyari)" : "var(--soluk)"}`,
                padding: "6px 10px", margin: "6px 0", fontSize: 13.5,
                background: "var(--yuzey)", lineHeight: 1.5 }}>
                <b>{b.kod}</b>: {b.mesaj}
                {b.beklenen && <div style={{ color: "var(--ikincil)" }}>
                  beklenen: {b.beklenen}{b.bulunan ? `; bulunan: ${b.bulunan}` : ""}</div>}
              </div>
            ))}
          </div>
        )}
      </Kart>
      <div className="ızgara satir-3" style={{ margin: "14px 0 14px" }}>
        {kartlar.map(([ad, fmt, alt]) => (
          <Kart key={ad} baslik={ad} style={{ display: "flex", flexDirection: "column" }}>
            <div className="t-ikincil" style={{ color: "var(--ikincil)", flex: "1 1 auto" }}>{alt}</div>
            <button className="dugme" disabled={uretilen !== null} aria-label={`${ad}: hazırla ve indir`}
              onClick={() => hazirla(fmt)}
              style={{ width: "100%", marginTop: 14 }}>
              {uretilen === fmt ? "Hazırlanıyor…" : "Hazırla"}
            </button>
            {fmt === "json" && (
              <button className="dugme" disabled={uretilen !== null} onClick={onizle}
                style={{ width: "100%", marginTop: 8 }}>
                {uretilen === "json-onizle" ? "Yükleniyor…" : "Önizle"}
              </button>
            )}
            {hata && hataFmt === fmt && hataSatiri}
          </Kart>
        ))}
      </div>
      {onizleme && (
        <Kart baslik="JSON önizleme" style={{ marginBottom: 14 }}>
          <JsonOnizleme veri={onizleme} onKapat={() => setOnizleme(null)} />
        </Kart>
      )}
      <Kart baslik="Tahmin geçmişi">
        {kosular.length === 0 ? (
          <p className="t-ikincil" style={{ color: "var(--soluk)", margin: 0, lineHeight: 1.65 }}>
            Henüz tahmin yok; ilk tahminle bu tablo dolar.
          </p>
        ) : (
          <table className="veri">
            <thead><tr><th>Tahmin tarihi</th><th>Tahmin modu</th><th>Model</th><th>Bant yöntemi</th></tr></thead>
            <tbody>
              {kosular.map((r) => (
                <tr key={r.run_at}>
                  <td className="mono">{tarihTr(r.run_at)}</td>
                  <td title={`Mod ${r.mode}`}>{MOD_AD[r.mode] ?? `Mod ${r.mode}`}</td>
                  <td>{MODEL_AD[r.model] ?? "Model"}</td>
                  {/* G2-04 (16.12): yalnız gerçekten uygulanan katman yazılır; eski koşularda alan yoksa tire */}
                  <td className="t-ikincil" title={r.bant_yontemi ?? undefined}>{r.bant_yontemi ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Kart>
      {/* v2.281 (Tablo 3.5 satır 4): şablon raporlar — kısa, tek amaçlı HTML belgeler */}
      <Kart baslik="Şablon raporlar">
        <SablonDugmeleri plantId={plantId} />
      </Kart>
    </Sayfa>
  );
}


/** v2.298 — giriş ekranındaki söz burada ödenir: yüklenen ham seri geri alınır, istenirse silinir. */
function VerinizSizindirKarti({ plantId }: { plantId: string }) {
  const [b1, setB1] = useState(""); const [b2, setB2] = useState("");
  const [mesaj, setMesaj] = useState<string | null>(null); const [hata, setHata] = useState<string | null>(null);
  const [onay, setOnay] = useState(false); const [mesgul, setMesgul] = useState(false);
  const dene = async (fn: () => Promise<void>) => {
    setMesaj(null); setHata(null); setMesgul(true);
    try { await fn(); } catch (e) { setHata(String((e as Error).message ?? e)); } finally { setMesgul(false); }
  };
  return (
    <Kart baslik="Veriniz sizindir" sag={<span className="cip"><Meta items={["dışa aktarma her role açık", "silme yalnız yönetici"]} /></span>}>
      <p className="soluk t-ikincil" style={{ margin: "0 0 10px", maxWidth: 900 }}>
        Yüklediğiniz ham veriyi istediğiniz an CSV olarak geri alabilirsiniz; istenirse bir tarih aralığı
        kalıcı olarak silinir. Silme ham veriyi kaldırır; geçmiş doğruluk sonuçları değişmez,
        kalibrasyon bir sonraki hesaplamada kalan veriyle yenilenir.
      </p>
      {hata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>{hata}</p>}
      {mesaj && <p className="ayar-durum ok" style={{ margin: "0 0 8px" }}>{mesaj}</p>}
      <div className="ayar-kontrol" style={{ flexWrap: "wrap" }}>
        <label className="girdi-etiket">Başlangıç (isteğe bağlı)
          <input className="girdi" type="date" value={b1} onChange={(e) => { setB1(e.target.value); setOnay(false); }} /></label>
        <label className="girdi-etiket">Bitiş (isteğe bağlı)
          <input className="girdi" type="date" value={b2} onChange={(e) => { setB2(e.target.value); setOnay(false); }} /></label>
        <button className="dugme" disabled={mesgul}
                onClick={() => dene(async () => { await api.scadaDisa(plantId, b1 || undefined, b2 || undefined); setMesaj("CSV indirildi."); })}>
          CSV olarak dışa aktar</button>
        {rolum() === "admin" && (b1 && b2 ? (
          !onay ? (
            <button className="dugme" disabled={mesgul} style={{ color: "var(--uyari-metin)" }}
                    onClick={() => setOnay(true)}>Aralığı sil…</button>
          ) : (
            <button className="dugme" disabled={mesgul} style={{ color: "var(--uyari-metin)", fontWeight: 600 }}
                    onClick={() => dene(async () => {
                      const r = await api.scadaSil(plantId, b1, b2); setOnay(false);
                      setMesaj(`${sayiTr(r.silinen_satir)} satır kalıcı olarak silindi.`);
                    })}>Eminim, {b1} – {b2} aralığını kalıcı sil</button>
          )
        ) : (
          <span className="soluk t-ikincil">silmek için iki tarih de gerekli</span>
        ))}
      </div>
    </Kart>
  );
}


/** v2.301 — gece işlerinin görünürlüğü: "dün gece ne oldu?" panelden yanıtlanır.
 *  Hata ayrıntısı bilerek yok (yalnız günlükte); hüküm tamam/düştü. */
function GeceIsleriKarti() {
  const [j, setJ] = useState<Isler | null>(null);
  const [tumu, setTumu] = useState(false);   // P-1 (24.11): «tümünü göster» → en çok 300 kayıt, gün bloğuna göre; varsayılan son 14 (eski davranış)
  const ds = useDamgaSurumu();   // 26.10 eşzamanlama: yeni iş kaydı damgayı değiştirir
  useEffect(() => { let acik = true; api.isler(tumu ? 300 : undefined).then((v) => { if (acik) setJ(v); }).catch(() => {}); return () => { acik = false; }; }, [ds, tumu]);   // 16.11: yarış koruması (hızlı damga değişimi)
  if (!j) return null;
  const saat = (t: string) => new Date(t).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  const gruplar = gunlereGrupla(tumu ? j.isler : j.isler.slice(0, 14));   // P-1: gün başlıkları; sıra sunucudan (zamana göre azalan)
  return (
    <Kart baslik="Otomatik gece işlemleri" sag={<span className="cip"><Meta items={[`son ${sayiTr(j.pencere_saat)} saat`, tumu ? `${sayiTr(j.isler.length)} kayıt` : "son 14 kayıt"]} /></span>}>
      {/* v2.359: "santral yok / ilk gece" bilgi tonudur — turuncu yalnız gerçek bayatlıkta */}
      {j.not && (j.seviye === "bilgi"
        ? <p className="soluk t-ikincil" style={{ margin: "0 0 10px" }}>{j.not}</p>
        : <p className="ayar-durum hata" style={{ margin: "0 0 10px" }}>{j.not}</p>)}
      {j.isler.length === 0 ? (
        <p className="soluk t-ikincil" style={{ margin: 0 }}>Bu dönemde kayıtlı işlem yok.</p>
      ) : (
        <div className="grafik-kaydir"><table className="veri">
          <thead><tr><th style={{ textAlign: "left" }}>İşlem</th><th style={{ textAlign: "left" }}>Zaman</th><th>Süre</th><th>Durum</th></tr></thead>
          <tbody>{gruplar.map((g) => (
            <Fragment key={g.gun}>
              <tr><td colSpan={4} style={{ textAlign: "left", paddingTop: 10 }}>
                <strong>{g.etiket}</strong> <span className="soluk t-ikincil" style={{ color: g.atlandi || g.basarisiz ? "var(--uyari-metin)" : undefined }}>{grupOzeti(g)}</span>
              </td></tr>
              {g.satirlar.map((x, i) => (
                <tr key={`${g.gun}-${i}`}>
                  <td style={{ textAlign: "left" }}>{x.is}</td>
                  <td className="mono" style={{ textAlign: "left" }}>{saat(x.zaman)}</td>
                  <td className="mono">{x.sure_sn == null ? "—" : x.sure_sn >= 60 ? `${sayiTr(x.sure_sn / 60, 1)} dk` : `${sayiTr(x.sure_sn, 1)} sn`}</td>
                  <td style={{ color: x.tamam ? undefined : "var(--uyari-metin)", fontWeight: x.tamam ? undefined : 600 }}>{isDurumu(x.tamam, x.durum)}</td>
                </tr>))}
            </Fragment>))}</tbody>
        </table></div>
      )}
      {j.isler.length > 0 && (
        <button className="dugme" type="button" style={{ marginTop: 8 }} onClick={() => setTumu((v) => !v)}>
          {tumu ? "Son 14 kaydı göster" : "Tümünü göster (son 48 saat, en çok 300 kayıt)"}
        </button>
      )}
      <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>
        Hava verisi indirme, tahmin, doğruluk değerlendirmesi ve kalibrasyon her gece otomatik çalışır; başarısız işlem burada işaretlenir; ayrıntısını PVQuant ekibi izler.
      </p>
    </Kart>
  );
}
