/** Faz 2 UX (02.12.2026) — Abonelik değeri: model durumu (kayıtlardan; etkinleştirme talimatı değil), kabul penceresi zaman çizgisi, başabaş (senaryo) girdi doğrulamalı.
 *  Rakamlı iddia yok: tasarruf/MAE/yüzde basılmaz; «Kanıt yok». Formül basabasHesap (değişmedi). */
import { useEffect, useState } from "react";
import { api, bellekten } from "../../../api/client";
import type { FinansalEtki as FinansalEtkiT, KalibrasyonOzeti } from "../../../api/types";
import { KABUL_PENCERESI, MODEL_SEKMESI, basabasGirdi, basabasHesap, modelDurumu } from "../../../lib/finansMercek";
import { tlTam } from "../../../lib/finansMetin";
import { gunYaz } from "../../../lib/bicim";
import { Kart, sayiTr } from "../parcalar";
import { KART, Nitelik } from "./ortak";

const ABONELIK_ANAHTAR = (p: string) => `pvq_fem_abonelik_${p}`;

export function AbonelikDegeri({ plantId, o }: { plantId: string; o: FinansalEtkiT | null | undefined }) {
  const [servis, setServis] = useState(() => bellekten.servisModu(plantId));
  const [kalib, setKalib] = useState<KalibrasyonOzeti | null | undefined>(() => bellekten.kalibrasyon(plantId));
  const [bedelMetin, setBedelMetin] = useState<string>(() => { try { return localStorage.getItem(ABONELIK_ANAHTAR(plantId)) ?? ""; } catch { return ""; } });
  const [birimMetin, setBirimMetin] = useState<string>("");
  useEffect(() => {
    let canli = true;
    if (!servis || servis.plant_id !== plantId) api.tahmin(plantId, "24h").then(() => { if (canli) setServis(bellekten.servisModu(plantId)); }, () => { /* iddia yok */ });
    if (kalib === undefined) api.kalibrasyon(plantId).then((k) => { if (canli) setKalib(k); }, () => { if (canli) setKalib(null); });
    return () => { canli = false; };
  }, [plantId, servis, kalib]);
  const simdi = Date.now(); const d = modelDurumu(servis, kalib, plantId, simdi);
  const bas = Date.parse(KABUL_PENCERESI.bas), bit = Date.parse(KABUL_PENCERESI.bit);
  const ilerleme = Math.max(0, Math.min(1, (simdi - bas) / (bit - bas + 86_400_000)));
  const varsayilanBirim = o?.basabas?.kayip_mwh_basina_tl ?? null;
  const bedelG = basabasGirdi(bedelMetin); const birimG = basabasGirdi(birimMetin);
  const birim = birimMetin.trim() === "" ? varsayilanBirim : birimG.deger;
  const bb = basabasHesap(bedelG.deger, birim);
  const bedelYaz = (v: string) => { setBedelMetin(v); const g = basabasGirdi(v); try { if (g.deger == null) localStorage.removeItem(ABONELIK_ANAHTAR(plantId)); else localStorage.setItem(ABONELIK_ANAHTAR(plantId), v); } catch { /* özel pencere */ } };
  const donem = o?.donem?.etiket ?? "seçili dönem";
  return (
    <div className="akis fem-akis">
      <section className="bolum fem-yuzey">
        <div className="fem-izgara">
          <div className="fem-hucre s6">
            <span className="fem-etiket">PVQuant kendini karşılıyor mu?</span>
            <p className="fem-deger"><span className="fem-deger-yok">{MODEL_SEKMESI.durum}</span></p>
            <p className="fem-ozet-cumle">{MODEL_SEKMESI.metin}</p>
            <div className="fem-zaman-cizgisi" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(ilerleme * 100)} aria-label="Kabul penceresi"><i style={{ width: `${ilerleme * 100}%` }} /></div>
            <p className="fem-not">Kabul penceresi {gunYaz(KABUL_PENCERESI.bas)} – {gunYaz(KABUL_PENCERESI.bit)}; {KABUL_PENCERESI.durum}. Aralık protokolü boyunca tahmin, kalibrasyon ve gölge ayarı değişmez.</p>
          </div>
          <div className="fem-hucre s6">
            <div className="fem-etiket">{KART.durum.baslik}</div>
            <dl className="kunye fem-kunye">
              <div><dt>Servis edilen tahmin</dt><dd>{d.servis}{d.servisEski ? <span className="kunye-not">tahmin yanıtı eski; güncel yayın için Tahminler sayfası</span> : null}</dd></div>
              <div><dt>Kalibrasyon</dt><dd>{d.kalibrasyon}{d.kalibYasGun != null ? <span className="kunye-not">{sayiTr(d.kalibYasGun)} gün önce{kalib?.tarih ? ` (${gunYaz(kalib.tarih)})` : ""}</span> : null}</dd></div>
              <div><dt>Gölge kıyası</dt><dd>{d.golge}</dd></div>
              <div><dt>Finansal A/B/C kıyası</dt><dd><span className="kunye-durum eksik">{d.ab}</span><span className="kunye-not">aynı santral-saat, aynı fiyat ve yön serisiyle mod başına uzlaştırma farkı ölçülmeden sayı basılmaz</span></dd></div>
            </dl>
            <details className="katla fem-katla"><summary><span className="katla-ad">Ayrıntı</span></summary><ul className="not-listesi">{MODEL_SEKMESI.madde.map((m) => <li key={m}>{m}</li>)}</ul></details>
          </div>
        </div>
      </section>
      <section className="bolum">
        <Kart baslik={KART.basabas.baslik} alt={`${KART.basabas.alt} Dönem: ${donem}.`}>
          <div className="fem-form-izgara">
            <label className="girdi-etiket"><span>Abonelik bedeli (TL, dönem başına)</span>
              <input className="girdi mono" type="text" inputMode="decimal" value={bedelMetin} onChange={(e) => bedelYaz(e.target.value)} placeholder="örnek: 15.000" aria-invalid={bedelG.hata != null} aria-describedby="fem-bb-bedel-not" />
              <span id="fem-bb-bedel-not" className={`fem-hata-not${bedelG.hata ? "" : " gorsel-gizli"}`} aria-live="polite">{bedelG.hata ?? ""}</span></label>
            <label className="girdi-etiket"><span>Birim maliyet (TL/MWh)</span>
              <input className="girdi mono" type="text" inputMode="decimal" value={birimMetin} onChange={(e) => setBirimMetin(e.target.value)} placeholder={varsayilanBirim != null ? `${sayiTr(varsayilanBirim, 2)} (varsayılan)` : "varsayılan yok"} aria-invalid={birimG.hata != null} aria-describedby="fem-bb-birim-not" />
              <span id="fem-bb-birim-not" className={`fem-hata-not${birimG.hata ? "" : " gorsel-gizli"}`} aria-live="polite">{birimG.hata ?? ""}</span></label>
          </div>
          <p className="fem-not">{o?.basabas ? <>{o.basabas.not} <Nitelik n={o.basabas.nitelik} kucuk />{o.basabas.kapsam_saat != null && o.basabas.beklenen_saat ? ` Kapsam ${sayiTr(o.basabas.kapsam_saat)} / ${sayiTr(o.basabas.beklenen_saat)} saat.` : ""}</> : o === undefined ? "Dönem hesabı yükleniyor; birim maliyet varsayılanı bekleniyor." : "Bu kayıtta birim maliyet varsayılanı yok; değeri siz girin."}</p>
          <dl className="fem-olcutler">
            <div><dt>Gerekli kayıp azalması</dt><dd>{bb.gerekli_tl == null ? <span className="kunye-durum eksik">bedel girilmedi</span> : `${tlTam(bb.gerekli_tl)} TL`}<small>abonelik bedeline eşit</small></dd></div>
            <div><dt>MWh karşılığı</dt><dd>{bb.yaklasik_mwh == null ? <span className="kunye-durum eksik">{bb.gerekli_tl == null ? "—" : "birim maliyet yok"}</span> : `≈ ${sayiTr(bb.yaklasik_mwh, 1)} MWh`}<small>bedel ÷ birim maliyet; matematiksel karşılık, kazanım değil</small></dd></div>
          </dl>
        </Kart>
      </section>
    </div>);
}
