/** K2 Teal — tablo görünümü (direktif §7 Tablo): aynı veri; açılınca YARINA kayar; ardışık gece saatleri (tüm değerler 0) gün başına
 *  birleşir; «Yarın · 24 saat» Kopyala/CSV. Saat = aralık başı [t, t+1). */
import { useEffect, useRef, useState } from "react";
import { EKSI, aralik, bitSaat, enerji, gucSayi, gunKisa, saat, type Birim } from "./saf/bicim";
import type { BugunAyrimi } from "./saf/bugunAyrimi";
import type { Gun } from "./saf/gunModeli";
import type { GunlukGun } from "./saf/gunluk";
import { geceMi, type Satir, type Veri } from "./saf/veriHazirla";

type Props = { v: Veri; gunler: Gun[]; G15: GunlukGun[] | null; b: Birim; tz: string; B: BugunAyrimi | null; yayinMs: number | null; aria: string;
  /** çizim alanı (Santralim «Bugün» = takvim günü): tablo da aynı alanı gösterir (denetim 01.12: grafik dışı satır ve «Yarın» notu yok) */
  alan?: { bas: number; bit: number } | null };

const sifirMi = (s: Satir) => [s.p10, s.p25, s.p50, s.p75, s.p90].every((x) => x == null || x === 0) && (s.olculen == null || s.olculen === 0);
const olcumYok = (s: Satir) => s.olculen == null;

export function TabloGorunumu({ v, gunler: gunlerTum, G15, b, tz, B, yayinMs, aria, alan }: Props) {
  const kap = useRef<HTMLDivElement>(null);
  const gunler = alan ? gunlerTum.map((d) => ({ ...d, satirlar: d.satirlar.filter((s) => s.t >= alan.bas && s.bit <= alan.bit) })).filter((d) => d.satirlar.length) : gunlerTum;
  const [kopya, setKopya] = useState("");
  const bugunGun = gunler.find((d) => d.bugun) ?? null;
  const yarinGun = bugunGun ? gunler.find((d) => d.k === bugunGun.k + 1) ?? null : null;
  const yarinTam = !!yarinGun && !yarinGun.kismi && yarinGun.eksikSaat === 0;
  useEffect(() => {
    const k = kap.current; if (!k) return;
    const yr = k.querySelector<HTMLTableRowElement>("tr[data-yarin]"), th = k.querySelector("thead");
    if (yr) k.scrollTop = yr.offsetTop - (th ? th.clientHeight : 0);
  }, [G15, gunler]);
  const mw = (kw: number | null) => (kw == null ? "–" : gucSayi(kw, b));
  const mwh = (kwh: number | null) => (kwh == null ? "–" : enerji(kwh, b, 0).replace(/ .*$/, ""));
  const yarinMetin = (ayr: string) => {
    if (!yarinGun) return "";
    const f = (kw: number | null) => (kw == null ? "" : gucSayi(kw, b).replace(EKSI, "-"));
    const bas = ["Gün", "Saat (aralık başı, yerel)", `P10 ${b.guc}`, `P25 ${b.guc}`, `P50 ${b.guc}`, `P75 ${b.guc}`, `P90 ${b.guc}`, "Tahmin"];
    return [bas.join(ayr)].concat(yarinGun.satirlar.map((s) => [gunKisa(s.t, tz), aralik(s.t, tz), f(s.p10), f(s.p25), f(s.p50), f(s.p75), f(s.p90), yayinMs != null ? `Güncel koşu ${saat(yayinMs, tz)}` : "Güncel koşu"].join(ayr))).join("\r\n");
  };
  const kopyala = () => {
    const t = yarinMetin("\t"), bitti = () => setKopya("Kopyalandı");
    (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject(new Error("pano yok"))).then(bitti).catch(() => setKopya("Kopyalanamadı"));
  };
  const csv = () => {
    const bl = new Blob(["﻿" + yarinMetin(";")], { type: "text/csv;charset=utf-8" }), a = document.createElement("a");
    a.href = URL.createObjectURL(bl); a.download = `pvquant_yarin_${yarinGun?.gun ?? ""}.csv`; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  const yayin = yayinMs != null ? `Güncel koşu ${saat(yayinMs, tz)}` : "Güncel koşu";
  return <div>
    {yarinGun && <div className="k2-tablo-ust"><b>{yarinTam ? "Yarın · 24 saat" : `Yarın · kısmi (${yarinGun.satirlar.length} sa; pencere yarının tamamını kapsamıyor)`}</b> ({gunKisa(yarinGun.bas, tz)}, güncel koşu)
      {yarinTam && <><button type="button" className="k2-dug" onClick={kopyala}>Kopyala</button><button type="button" className="k2-dug" onClick={csv}>CSV</button><span aria-live="polite">{kopya}</span></>}</div>}
    <p className="k2-tablo-not">{G15 ? `Günlük enerji (${b.enerji}). Σ sütunları saatlik kantillerin toplamıdır (üst sınır yaklaşımı), günlük kantil değildir.` : `Saatlik ortalama güç (${b.guc}). Saat = aralık başı [t, t+1 sa). Ardışık gece saatleri (tüm değerler 0) tek satırda.`}</p>
    <div className="k2-tablo-kap" ref={kap}>
      {G15 ? (
        <table><caption className="k2-gizli">{aria} · günlük enerji tablosu</caption>
          <thead><tr><th>Gün</th><th className="sol">Tahmin</th><th>Σ P10</th><th>Σ P25</th><th>Σ P50</th><th>Σ P75</th><th>Σ P90</th><th>Ölçülen</th><th className="sol">Not</th></tr></thead>
          <tbody>{(() => { let isaret = false; return G15.map((g) => {
            const yarin = !isaret && !g.gecmis && !g.bugun; if (yarin) isaret = true;
            const not = [g.bugun && B ? `bugün: ölçülen ${enerji(B.olculenKwh, b)} + kalan Σ P50 ${enerji(B.kalanKwh, b)} (tahmini, gerçekleşen değil)` : "", !g.bantVar && g.p50 != null ? "bant yok" : "", g.p50 == null ? "değer yok" : "", g.kismi ? `kısmi gün (${g.saatSayisi} sa)` : ""].filter(Boolean).join(", ");
            return <tr key={g.gun} className={yarin ? "yarin-ilk" : ""} data-yarin={yarin ? "1" : undefined}><td>{gunKisa(g.ms, tz)}</td><td className="sol">{g.gecmisTahmin ? "Geçmiş yayın" : "Güncel koşu"}</td>
              <td>{mwh(g.p10)}</td><td>{mwh(g.p25)}</td><td>{mwh(g.p50)}</td><td>{mwh(g.p75)}</td><td>{mwh(g.p90)}</td><td>{mwh(g.gecmis ? g.olculen : null)}</td><td className="sol">{not}</td></tr>; }); })()}</tbody>
        </table>
      ) : (
        <table><caption className="k2-gizli">{aria} · saatlik tablo</caption>
          <thead><tr><th>Gün</th><th>Saat</th><th className="sol">Tahmin</th><th>P10</th><th>P25</th><th>P50</th><th>P75</th><th>P90</th><th>Ölçülen</th><th className="sol">Not</th></tr></thead>
          <tbody>{gunler.flatMap((d) => {
            const ss = d.satirlar, out: React.ReactNode[] = [];
            for (let k = 0; k < ss.length; k++) {
              const s = ss[k], yarinIlk = k === 0 && d === yarinGun;
              if (geceMi(v, s) && sifirMi(s)) {
                let j = k; while (j + 1 < ss.length && geceMi(v, ss[j + 1]) && sifirMi(ss[j + 1])) j++;
                const n = j - k + 1, son = ss[j], grup = ss.slice(k, j + 1), olcVar = grup.some((x) => !olcumYok(x)), olcEksik = grup.some((x) => x.gecmis && olcumYok(x));
                out.push(<tr key={s.i} className={"gece" + (yarinIlk ? " yarin-ilk" : "")} data-yarin={yarinIlk ? "1" : undefined}><td>{gunKisa(s.t, tz)}</td><td>{saat(s.t, tz)}–{bitSaat(son.bit, d.takvimBit, tz)}</td><td className="sol">gece ({n} sa)</td>
                  <td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>{olcVar ? "0" : "–"}</td><td className="sol">{olcVar ? (olcEksik ? "tahmin 0; ölçüm kısmen yok" : "tüm değerler 0") : s.gecmis ? "tahmin 0; ölçüm yok" : "tahmin 0"}</td></tr>);
                k = j; continue;
              }
              const not = [s.olcumBoslugu ? "ölçüm yok" : "", s.p90AcAsimi ? "P90 > AC" : "", s.suruyor ? "şimdi" : "", s.bant === "bozuk" ? "kantil sırası bozuk" : s.bant === "yok" ? "aralık yok" : ""].filter(Boolean).join(", ");
              out.push(<tr key={s.i} className={yarinIlk ? "yarin-ilk" : ""} data-yarin={yarinIlk ? "1" : undefined}><td>{gunKisa(s.t, tz)}</td><td>{aralik(s.t, tz)}</td><td className="sol">{s.gecmis ? "Geçmiş yayın" : yayin}</td>
                <td>{mw(s.p10)}</td><td>{mw(s.p25)}</td><td>{mw(s.p50)}</td><td>{mw(s.p75)}</td><td>{mw(s.p90)}</td><td>{s.olculen != null ? mw(s.olculen) : s.gecmis ? "yok" : "–"}</td><td className="sol">{not}</td></tr>);
            }
            return out;
          })}</tbody>
        </table>
      )}
    </div>
  </div>;
}
