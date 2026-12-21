/** T5-I (21.12.2026) — Mod C yönetimi: SAF görünüm (durum ve geri çağırımlar dışarıdan gelir; ağ ve oturum bilgisi burada yok).
 *  Yalnız gösterir: bu dosyada Mod C'yi açan, onay yazan ya da anahtar değiştiren hiçbir denetim yoktur. Düğmeler yalnız YENİDEN OKUR
 *  (ön kontrol, dönüş provası) ya da eldeki özeti dosyaya indirir. Bileşen dili mevcut kalıplardır: Kart, dl.kunye, table.veri.sayisal,
 *  rozet, .bos-durum, iskelet parçaları — yeni renk, yazı tipi ya da sınıf eklenmez. */
import type { ModCDonusProvasi, ModCOnKontrol, ModCYonetim } from "../../../api/types";
import { zamanTr } from "../../../lib/bicim";
import { BASLIK, BASLIK_NOTU, DURUM_METNI, durumSatirlari, kanitOzeti, maliyetNotu, metrikTablolari, onKontrolGorunumu, provaGorunumu,
         type EkranDurumu, type Satir } from "../../../lib/modCYonetim";
import { Kart, Katla, KunyeIskeleti, TabloIskeleti, type IskeletSutun } from "../parcalar";

export type CalismaDurumu = "yok" | "calisiyor" | "tamam" | "hata";
export type GorunumProps = {
  ekran: EkranDurumu;
  d: ModCYonetim | null;
  /** «Ön kontrolü çalıştır» sonucu: yoksa ana yanıtın ön kontrolü gösterilir */
  onKontrol: { durum: CalismaDurumu; veri: ModCOnKontrol | null; zaman: string | null };
  prova: { durum: CalismaDurumu; veri: ModCDonusProvasi | null; zaman: string | null };
  onKontrolCalistir: () => void;
  provaCalistir: () => void;
  yenidenDene: () => void;
  ozetIndir: () => void;
};

const SOL = { textAlign: "left" as const };
const DURUM_ETIKET = ["Müşteriye sunulan tahmin", "Geri dönüş gerekçesi", "Paralel tahmin (gölge)", "Son ölçüm", "Hibrit model", "Kalibrasyon bağı", "Santral onayı", "Genel anahtar", "Tahmin anındaki ön hüküm"] as const;
const KANIT_ETIKET = ["Eşleşmiş farklı gün", "Eksik gün", "Yinelenen kayıt", "Paralel tahminde eksik mod"] as const;
const METRIK_SUTUN: readonly IskeletSutun[] = [{ ad: "Mod", sol: true, tur: "metin" }, { ad: "Hata (WMAPE)" }, { ad: "Sapma" }, { ad: "Mod B'ye göre" }, { ad: "Aralık içinde kalan" },
  { ad: "Aralık genişliği" }, { ad: "Dengesizlik maliyeti" }, { ad: "Mod B'ye göre fark" }];
const ADIM_SUTUN: readonly IskeletSutun[] = [{ ad: "Adım", sol: true, tur: "metin" }, { ad: "Durum", sol: true, tur: "rozet" }, { ad: "Değer", sol: true, tur: "metin" }, { ad: "Açıklama", sol: true, tur: "metin" }];

function Kunye({ satirlar }: { satirlar: Satir[] }) {
  return (
    <dl className="kunye">
      {satirlar.map((s) => (
        <div key={s.etiket}>
          <dt>{s.etiket}</dt>
          <dd className={s.uyari ? "kunye-uyari" : undefined}>{s.deger}{s.not && <span className="kunye-not">{s.not}</span>}</dd>
        </div>))}
    </dl>);
}

function Cerceve({ children }: { children: React.ReactNode }) {
  return (
    <section className="bolum" aria-label={BASLIK}>
      <div className="ozet-bas">{BASLIK}<span className="sag">{BASLIK_NOTU}</span></div>
      {children}
    </section>);
}

function calismaNotu(c: { durum: CalismaDurumu; zaman: string | null }, tz: string, ad: string): string | null {
  if (c.durum === "calisiyor") return `${ad} yeniden okunuyor…`;
  if (c.durum === "hata") return `${ad} şu anda yeniden okunamadı; aşağıdaki sonuç sayfa açılırken okunan sonuçtur. Hiçbir ayar değişmedi.`;
  if (c.durum === "tamam" && c.zaman) return `Son çalıştırma: ${zamanTr(c.zaman, tz)}. Hiçbir kayıt yazılmadı.`;
  return null;
}

export function ModCYonetimGorunum({ ekran, d, onKontrol, prova, onKontrolCalistir, provaCalistir, yenidenDene, ozetIndir }: GorunumProps) {
  if (ekran === "gizli") return null;   // yönetici olmayan oturum: bölüm çizilmez, istek atılmaz
  if (ekran === "yukleniyor") return (
    <Cerceve>
      <div role="status" aria-live="polite"><span className="gorsel-gizli">Mod C yönetimi yükleniyor…</span></div>
      <Kart baslik="Sunulan tahmin ve model durumu"><KunyeIskeleti etiketler={DURUM_ETIKET} /></Kart>
      <Kart baslik="Kanıt" alt="Tamamlanmış son 30 gün"><KunyeIskeleti etiketler={KANIT_ETIKET} /></Kart>
      <Kart baslik="Mod A, B ve C ölçümleri" alt="Aynı ortak saatlerde"><TabloIskeleti sutunlar={METRIK_SUTUN} satir={3} /></Kart>
      <Kart baslik="Aktivasyon ön kontrolü" alt="Yalnız okur; izin vermez"><TabloIskeleti sutunlar={ADIM_SUTUN} satir={8} /></Kart>
    </Cerceve>);
  if (ekran !== "hazir" || !d) {
    const m = DURUM_METNI[ekran === "hazir" ? "hata" : ekran];
    return (
      <Cerceve>
        <Kart baslik={BASLIK}>
          <div className="bos-durum">
            <div className="bos-bas">{m.bas}</div>
            <p>{m.metin}</p>
          </div>
          {ekran === "hata" && <div className="dugme-sira" style={{ marginTop: 12 }}><button type="button" className="dugme kucuk" onClick={yenidenDene}>Yeniden dene</button></div>}
        </Kart>
      </Cerceve>);
  }
  const tz = d.santral.saat_dilimi || "Europe/Istanbul";
  const kanit = kanitOzeti(d);
  const tablolar = metrikTablolari(d);
  const ok = onKontrolGorunumu(onKontrol.veri ?? d.on_kontrol);
  const pr = provaGorunumu(prova.veri ?? d.donus_provasi);
  const okNot = calismaNotu(onKontrol, tz, "Ön kontrol");
  const prNot = calismaNotu(prova, tz, "Prova");
  const tablo = (t: (typeof tablolar)[number]) => t.durum !== "var" ? (
    <div className="bos-durum"><div className="bos-bas">{t.baslik}: ölçüm yok</div><p>{t.neden}</p></div>
  ) : (
    <div className="grafik-kaydir">
      <table className="veri sayisal">
        <caption className="gorsel-gizli">{t.baslik}: Mod A, B ve C ölçümleri; {t.alt}</caption>
        <thead><tr>{METRIK_SUTUN.map((k) => <th key={k.ad} scope="col" style={k.sol ? SOL : undefined}>{k.ad}</th>)}</tr></thead>
        <tbody>
          {t.satirlar.map((s) => (
            <tr key={s.mod}>
              <td>{s.ad}</td>
              <td>{s.hata}</td><td>{s.sapma}</td><td>{s.fark}</td><td>{s.kapsama}</td><td>{s.genislik}</td><td>{s.maliyet}</td><td>{s.maliyetFark}</td>
            </tr>))}
        </tbody>
      </table>
    </div>);
  return (
    <Cerceve>
      <Kart baslik="Sunulan tahmin ve model durumu" alt={`${d.santral.ad ?? "Santral"} · okuma ${zamanTr(d.zaman, tz)}`}
        sag={<button type="button" className="dugme kucuk dugme-indir" onClick={ozetIndir} title="Bu sayfadaki değerlendirmenin düz metin özeti; hiçbir ayarı değiştirmez">Değerlendirme özetini indir</button>}>
        <Kunye satirlar={durumSatirlari(d)} />
        <p className="aciklama">{d.aktivasyon.not}</p>
      </Kart>

      <Kart baslik="Kanıt" alt={`Tamamlanmış son ${d.kanit.pencere.gun} gün · ${kanit.pencere}`}
        sag={<span className={`rozet ${kanit.yeterli ? "rozet-ok" : "rozet-uyari"}`}>{kanit.sayac} gün</span>}>
        {kanit.bos ? (
          <div className="bos-durum">
            <div className="bos-bas">Bu dönemde eşleşmiş kanıt yok</div>
            <p>{kanit.neden ?? "Üç modun da tahmini ve ölçümü olan gündüz saati bulunamadı."} Kanıt olmadan ön şartlar karşılanmış sayılmaz.</p>
          </div>
        ) : <Kunye satirlar={kanit.satirlar} />}
        {!kanit.bos && kanit.neden && <p className="aciklama">{kanit.neden}.</p>}
      </Kart>

      <Kart baslik="Mod A, B ve C ölçümleri" alt={tablolar[0]?.alt ? `Aynı ortak saatlerde · ${tablolar[0].baslik.toLocaleLowerCase("tr-TR")} · ${tablolar[0].alt}` : "Aynı ortak saatlerde"}>
        {tablolar.length === 0 ? (
          <div className="bos-durum">
            <div className="bos-bas">Ölçüm yok</div>
            <p>{d.metrikler.neden ?? "Üç modun ortak ölçülmüş saati yok."} Ölçülmemiş sonuç başarı sayılmaz.</p>
          </div>
        ) : (<>
          {tablo(tablolar[0])}
          {tablolar.slice(1).map((t) => <Katla key={t.kova} ozet={t.baslik} not={t.alt ?? "ölçüm yok"}>{tablo(t)}</Katla>)}
          <p className="aciklama">Sapma tahmin eksi gerçekleşendir. {d.metrikler.uyari ?? ""} {maliyetNotu(d)}</p>
        </>)}
      </Kart>

      <Kart baslik="Aktivasyon ön kontrolü" alt="Yalnız okur; izin vermez"
        sag={<span className="dugme-sira kart-arac"><span className={`rozet ${ok.rozet.sinif}`}>{ok.rozet.metin}</span>
          <button type="button" className="dugme kucuk" onClick={onKontrolCalistir} disabled={onKontrol.durum === "calisiyor"}>Ön kontrolü çalıştır</button></span>}>
        {okNot && <p className="aciklama" role="status" aria-live="polite" style={{ marginTop: 0, marginBottom: 10 }}>{okNot}</p>}
        <div className="grafik-kaydir">
          <table className="veri">
            <thead><tr>{ADIM_SUTUN.map((k) => <th key={k.ad} scope="col" style={SOL}>{k.ad}</th>)}</tr></thead>
            <tbody>
              {ok.adimlar.map((a) => (
                <tr key={a.kod}>
                  <td>{a.ad}</td>
                  <td style={SOL}><span className={`rozet rozet-kucuk ${a.rozet.sinif}`}>{a.rozet.metin}</span></td>
                  <td style={SOL} className="mono">{a.deger}</td>
                  <td style={SOL}>{a.aciklama}</td>
                </tr>))}
            </tbody>
          </table>
        </div>
        <p className="aciklama">{ok.not} {ok.izinNotu}</p>
        <Katla ozet="Üç ayrı karar" not="ön kontrol, tahmin anındaki karar, sahibin onayı"><Kunye satirlar={ok.ayrim} /></Katla>
      </Kart>

      <Kart baslik="B'ye dönüş provası" alt="Varsayımsaldır; hiçbir kayıt yazılmaz"
        sag={<button type="button" className="dugme kucuk" onClick={provaCalistir} disabled={prova.durum === "calisiyor"}>Provayı çalıştır</button>}>
        {prNot && <p className="aciklama" role="status" aria-live="polite" style={{ marginTop: 0, marginBottom: 10 }}>{prNot}</p>}
        <div className="grafik-kaydir">
          <table className="veri">
            <thead><tr><th scope="col" style={SOL}>Şu olursa</th><th scope="col" style={SOL}>Bir sonraki tahmin</th><th scope="col" style={SOL}>Kaydedilecek gerekçe</th></tr></thead>
            <tbody>
              {pr.satirlar.map((y) => (
                <tr key={y.kod}>
                  <td style={{ whiteSpace: "normal" }}>{y.ad}<span className="kunye-not">{y.aciklama}</span></td>
                  <td style={SOL}>{y.sonuc}</td>
                  <td style={SOL}>{y.gerekce}</td>
                </tr>))}
            </tbody>
          </table>
        </div>
        <Kunye satirlar={[pr.hazir]} />
        <p className="aciklama">{pr.ozet} {pr.not}</p>
      </Kart>
    </Cerceve>);
}
