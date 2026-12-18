/** Üyelik ve sözleşmeler alanı («Kim, ne zamandan beri, hangi şartla?»): zaman çizelgesi + onay rozetleri (karar düğmeleri: onay/ret yalnız yönetici, geri çekme açan için — sunucu doğrular),
 *  sözleşme özeti (yalnız izinli roller), ticari hesap hazırlığı (n / m), değişiklik geçmişi. Formlar çekmecede. */
import { useState } from "react";
import { api } from "../../../api/client";
import type { OnayDurumu, PortfoyUyelikT, UyelikParca } from "../../../api/types";
import type { OnayKarari } from "../../../api/client";
import { DOGRULAMA_AD, HAZIRLIK_DURUM_AD, SOZLESME_TUR_AD, SORUMLU_AD, anahtarAd, gunKisa, gunUzun, parcaEtiketi, zamanKisa, type TurSinifi } from "../../../lib/portfoyMetin";
import { yuzdeTr } from "../../../lib/bicim";
import { sayiTr } from "../parcalar";
import { AlanIskeleti, Bolum, Bos, Etiket, Hap, Hata, Hucre, OnayHapi, Yuzey, sol, type Yuk } from "./ortak";
import { UyelikZamani, type ZamanSatiri } from "./grafik/UyelikZamani";

const ISKELET = [{ baslik: "Üyelikler", satir: 5 }, { baslik: "Sözleşme ve hazırlık", satir: 6 }, { baslik: "Değişiklik geçmişi", satir: 2 }];
export type CekmeceTuru = "uyelik" | "sozlesme" | "portfoy";
type Props = { u: Yuk<PortfoyUyelikT>; tur: TurSinifi; yazabilir: boolean; yonetici: boolean; santralSayisi: number | null; bugun: string; portfoyId: string; onCekmece: (t: CekmeceTuru, acanId: string) => void; onYenile: () => void };

function hataMetni(e: unknown): string { const m = e instanceof Error ? e.message : String(e); return /403/.test(m) ? "Bu işlem için yetkiniz yok; onay ve ret yöneticinin, geri çekme kaydı açanındır." : /409/.test(m) ? "Kayıt artık onay beklemiyor." : m.replace(/^\d{3}\s*/, "") || "İşlem yapılamadı."; }

export function UyelikSozlesme({ u, tur, yazabilir, yonetici, santralSayisi, bugun, portfoyId, onCekmece, onYenile }: Props) {
  const [mesaj, setMesaj] = useState<string | null>(null);
  if (u === undefined) return <AlanIskeleti santral={santralSayisi} bolumler={ISKELET} />;
  if (u === null) return <Hata baslik="Üyelik alanı alınamadı" metin="Bağlantı kurulamadı ya da yanıt gelmedi; sayfayı yenileyin." />;
  if (u.durum !== "ok") return <Yuzey><Bos baslik="Üyelikler okunamadı" rol="status"><p>{u.not ?? "Portföy bulunamadı."}</p></Bos></Yuzey>;
  const yil = Number(bugun.slice(0, 4)); const bas = `${yil}-01-01`, bit = `${yil + 1}-03-31`;
  const satirlar: ZamanSatiri[] = u.uyelikler.map((s) => { const son = [...s.parcalar].filter((p) => p.bu_portfoy).sort((a, b) => a.bas.localeCompare(b.bas)).at(-1); const e = son ? parcaEtiketi(son.durum, son.dogrulama) : null;
    const digerler = [...new Set(s.parcalar.filter((p) => !p.bu_portfoy).map((p) => p.portfoy_ad))];   // 06.12 K-6: başka portföy adı çubukta değil satır başlığında
    return { anahtar: s.plant_id, ad: s.santral ?? s.plant_id.slice(0, 8), alt: `${s.katilimci ?? "katılımcı kodu yok"}; ${son ? `${gunKisa(son.bas)}'den, ${e!.ad.toLocaleLowerCase("tr-TR")}` : "bu portföyde parça yok"}${digerler.length ? `; ayrıca: ${digerler.join(", ")}` : ""}`, aciklama: e?.ad ?? "",
      parcalar: s.parcalar.map((p) => { const et = parcaEtiketi(p.durum, p.dogrulama); return { bas: p.bas, bit: p.bit, sinif: et.sinif, etiket: `${p.portfoy_ad}: ${et.ad}`, diger: p.bu_portfoy ? null : p.portfoy_ad }; }) }; });
  const bekleyen = u.uyelikler.flatMap((s) => s.parcalar.filter((p) => p.bu_portfoy && p.durum === "bekliyor").map((p) => ({ s, p })));
  const karar = (p: UyelikParca, k: OnayKarari) => { if (!p.uyelik_id) return; setMesaj(null); api.uyelikKarar(portfoyId, p.uyelik_id, { karar: k }).then(() => { setMesaj(k === "onaylandi" ? "Üyelik onaylandı; etkilenen dönemler yeniden hesaplanır." : k === "reddedildi" ? "Üyelik reddedildi." : "Kayıt geri çekildi."); onYenile(); }, (e) => setMesaj(hataMetni(e))); };
  const soz = u.sozlesme; const haz = u.hazirlik.filter((h) => h.durum !== "uygulanmaz"); const tamam = haz.filter((h) => h.durum === "tamam").length;
  const paylar = soz?.parametreler_json?.paylar ?? null;
  const sozKarar = (k: OnayKarari) => { if (!soz) return; setMesaj(null); api.sozlesmeKarar(soz.id, { karar: k }).then(() => { setMesaj("Sözleşme kararı kaydedildi."); onYenile(); }, (e) => setMesaj(hataMetni(e))); };
  return (
    <div className="pf-akis">
      {mesaj && <p className="pf-serit" role="status"><span className="pf-serit-ad">Kayıt</span><span>{mesaj}</span></p>}
      <Bolum baslik="Üyelikler" alt={`${sayiTr(u.uyelikler.length)} santral`} id="pf-uyelikler" sag={yazabilir ? <button type="button" id="pf-uyelik-ekle-bas" className="dugme" onClick={() => onCekmece("uyelik", "pf-uyelik-ekle-bas")}>Üyelik ekle ya da kapat</button> : undefined}>
        <Yuzey><Hucre>
          <div className="pf-ic-bas"><h3>Üyelik zaman çizelgesi</h3><span className="pf-alt">{yil} – Mart {yil + 1}; kayıtlar silinmez, bitiş tarihiyle kapanır</span></div>
          <UyelikZamani satirlar={satirlar} bas={bas} bit={bit} bugun={bugun} id="pf-zaman" />
          {bekleyen.length > 0 && <div>
            <Etiket>Onay bekleyen kayıtlar</Etiket>
            <ul className="not-listesi">{bekleyen.map(({ s, p }) => <li key={p.uyelik_id ?? s.plant_id} style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              <OnayHapi d={p.durum} /><span><b style={{ fontWeight: 600 }}>{s.santral}</b>, {gunUzun(p.bas)}'den{p.bit ? ` ${gunUzun(p.bit)}'e` : ""}; {p.dogrulama ? DOGRULAMA_AD[p.dogrulama].toLocaleLowerCase("tr-TR") : "beyan"}</span>
              {yazabilir && <span className="pf-dugme-sira">{yonetici && <><button type="button" className="dugme" onClick={() => karar(p, "onaylandi")}>Onayla</button><button type="button" className="dugme" onClick={() => karar(p, "reddedildi")}>Reddet</button></>}<button type="button" className="dugme" onClick={() => karar(p, "geri_cekildi")}>Geri çek</button></span>}
            </li>)}</ul>
            <p className="pf-not">Onay ve ret yöneticinin; kaydı açan yönetici kendi kaydını onaylayamaz. Geri çekme yalnız kaydı açana aittir.</p>
          </div>}
        </Hucre></Yuzey>
      </Bolum>
      <Bolum baslik={tur === "analitik" ? "Portföy tanımı" : "Sözleşme ve hazırlık"} id="pf-sozlesme">
        <Yuzey izgara>
          {tur === "analitik" ? <Hucre span={12}><Bos baslik="Analitik portföyde sözleşme kaydı gerekmez"><p>Portföy yalnız izleme ve toplu tahmin için kullanılır. DSG ya da toplayıcı ilişkisi varsa ayrı bir portföy olarak tanımlayın.</p>{yazabilir && <button type="button" id="pf-yeni-portfoy" className="dugme" onClick={() => onCekmece("portfoy", "pf-yeni-portfoy")}>Yeni portföy tanımla</button>}</Bos></Hucre>
          : <Hucre span={7}>
            <div className="pf-ic-bas"><h3>Sözleşme</h3><span className="pf-alt">{soz ? SOZLESME_TUR_AD[soz.tur] ?? soz.tur : tur === "dsg" ? "DSG üyelik ve maliyet paylaşım sözleşmesi" : "Toplayıcı hizmet sözleşmesi"}</span></div>
            {!u.sozlesme_gorunur ? <p className="pf-not">Sözleşme ayrıntısı editör ve yönetici rollerine açıktır; dağılım etiketi Netleşme ve maliyet bölümünde görünür.</p>
            : !soz ? <Bos baslik="Kayıtlı sözleşme yok"><p>Dağılım varsayımsal anahtarla gösterilir; sözleşme eklenince sözleşmeye dayalı sayılır.</p></Bos>
            : <dl className="pf-kunye">
              <dt>Durum</dt><dd><span className="pf-dugme-sira"><OnayHapi d={soz.onay_durumu ?? null} /><Hap sinif={soz.dogrulama === "dogrulandi" ? "dogrulandi" : soz.dogrulama === "belgeli" ? "hesaplanan" : "beyan"}>{DOGRULAMA_AD[soz.dogrulama] ?? soz.dogrulama}</Hap></span></dd>
              <dt>Taraflar</dt><dd>{[soz.taraf_a_ad, soz.taraf_b_ad].filter(Boolean).join(" ↔ ") || "—"}</dd>
              <dt>Geçerlilik</dt><dd>{gunUzun(soz.gecerli_bas)} – {soz.gecerli_bit ? gunUzun(soz.gecerli_bit) : "süresiz"}</dd>
              <dt>Dağıtım anahtarı</dt><dd>{anahtarAd(soz.dagitim_yontemi)}{paylar && <span className="pf-not">{Object.entries(paylar).map(([k, v]) => `${u.uyelikler.find((x) => x.plant_id === k)?.santral ?? k} ${yuzdeTr(v * 100, 1)}`).join(", ")}</span>}</dd>
              <dt>Dengesizlik sorumlusu</dt><dd>{soz.dengesizlik_sorumlusu ? SORUMLU_AD[soz.dengesizlik_sorumlusu] ?? soz.dengesizlik_sorumlusu : "—"}</dd>
              {soz.parametreler_json?.ucret_tl_mwh != null && <><dt>{tur === "dsg" ? "Yönetim ücreti" : "Hizmet bedeli"}</dt><dd>{sayiTr(soz.parametreler_json.ucret_tl_mwh, 2)} TL/MWh</dd></>}
              <dt>Belge</dt><dd>{soz.belge_adi ? <span className="kimlik">{soz.belge_adi}</span> : "Yüklenmedi"}<span className="pf-not">{soz.belge_sha256 ? `özet ${soz.belge_sha256.slice(0, 12)}…; içerik PVQuant'ta okunmaz` : "belge yalnız özetle saklanır"}</span></dd>
            </dl>}
            {u.sozlesme_gorunur && yazabilir && <div className="pf-dugme-sira">
              {yonetici && <button type="button" id="pf-sozlesme-ekle" className="dugme" onClick={() => onCekmece("sozlesme", "pf-sozlesme-ekle")}>{soz ? "Yeni sözleşme kaydı" : "Sözleşme ekle"}</button>}
              {soz?.onay_durumu === "bekliyor" && <>{yonetici && <><button type="button" className="dugme" onClick={() => sozKarar("onaylandi")}>Sözleşmeyi onayla</button><button type="button" className="dugme" onClick={() => sozKarar("reddedildi")}>Reddet</button></>}<button type="button" className="dugme" onClick={() => sozKarar("geri_cekildi")}>Geri çek</button></>}
            </div>}
          </Hucre>}
          {tur !== "analitik" && <Hucre span={5}>
            <Etiket>Ticari hesap hazırlığı</Etiket>
            <div className="pf-kpi2">{sayiTr(tamam)} / {sayiTr(haz.length)}</div>
            <div className="pf-ilerleme" role="progressbar" aria-valuenow={tamam} aria-valuemin={0} aria-valuemax={haz.length} aria-label="Hazırlık"><i style={{ width: `${haz.length ? (tamam / haz.length) * 100 : 0}%` }} /></div>
            <div>{haz.map((h) => <div key={h.kod} className={`pf-kontrol ${h.durum}`}><span className="pf-im" aria-hidden="true" /><span className="pf-t">{h.ad}<small>{h.aciklama ?? HAZIRLIK_DURUM_AD[h.durum]}</small></span><span className="gorsel-gizli">{HAZIRLIK_DURUM_AD[h.durum]}</span></div>)}</div>
          </Hucre>}
        </Yuzey>
      </Bolum>
      <Bolum baslik="Değişiklik geçmişi" id="pf-gecmis">
        <Yuzey><details className="pf-ayrinti"><summary>Denetim izi<span className="pf-not">her kayıt izine yazılır</span><span className="pf-sag">{sayiTr(u.gecmis.length)} kayıt</span></summary>
          <div className="pf-ic">{u.gecmis.length === 0 ? <p className="pf-not">Bu portföy için kayıt yok.</p> : <div className="grafik-kaydir"><table className="veri pf-tablo yigin"><thead><tr><th style={sol}>Zaman</th><th style={sol}>Kişi</th><th style={sol}>Eylem</th><th style={sol}>Kayıt</th></tr></thead>
            <tbody>{u.gecmis.map((g) => <tr key={g.id}><td style={sol}>{zamanKisa(g.zaman)}</td><td style={sol} data-etiket="Kişi">{g.aktor_eposta ?? "sistem"}</td><td style={sol} data-etiket="Eylem">{g.eylem.replace(/_/g, " ")}</td><td style={sol} data-etiket="Kayıt">{g.nesne_tur.replace(/_/g, " ")}{ayrintiOzeti(g.ayrinti)}</td></tr>)}</tbody></table></div>}</div></details></Yuzey>
      </Bolum>
    </div>);
}
function ayrintiOzeti(a: Record<string, unknown> | null): string {
  if (!a) return "";
  const d = a.onay_durumu ?? a.karar; const s = typeof a.santral === "string" ? a.santral : null;
  return [s, typeof d === "string" ? (({ bekliyor: "onay bekliyor", onaylandi: "onaylandı", reddedildi: "reddedildi", geri_cekildi: "geri çekildi" } as Record<OnayDurumu | string, string>)[d] ?? d) : null].filter(Boolean).map((x) => `; ${x}`).join("");
}
