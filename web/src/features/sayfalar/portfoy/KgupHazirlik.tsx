/** Faz 3 tur 2 P7 (04.12.2026) — KGÜP hazırlık bölümü (UI01'den beri başlığı «Portföy KGÜP durumu»): eski Portföy sayfasından (Portfoy.tsx, kaldırıldı) Genel bakış'a taşındı.
 *  Kiracı geneli: /v1/portfoy santral listesi; yalnız program yükümlülüğü olan santraller «hazır/eksik» alır. «Tüm santrallerim» sanal portföyü sunucu tarafında sonra.
 *  Solargis PDF standardı (26.12.2026) — yalnız sunum: kart değil, Genel bakış rapor yaprağının son BÖLÜMÜ (ui/Rapor Bolum). Tablo ortak ui/Tablo (yalnız yatay kural, gri
 *  başlık satırı, son sütun sağa yaslı); satır durumu etiket kutusu değil nokta + sözcük; açıklamalar tablonun altında kutusuz not satırları. Yerleşim: features/genel/genelBakis.css. */
import { useEffect, useState } from "react";
import { api, bellekten } from "../../../api/client";
import type { Portfoy } from "../../../api/types";
import { Meta } from "../../../lib/Meta";
import { sayiTr } from "../parcalar";
import { Durum, type DurumTonu } from "../../../ui/Ozet";
import { Bolum, Dipnot } from "../../../ui/Rapor";
import { Cip } from "../../../ui/Rozet";
import { Tablo } from "../../../ui/Tablo";

const tarih = (iso: string) => new Date(iso).toLocaleString("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export function KgupHazirlik() {
  const [p, setP] = useState<Portfoy | null | undefined>(() => bellekten.portfoy());   // bayat-önce
  useEffect(() => { let acik = true; setP(bellekten.portfoy()); api.portfoy().then((v) => { if (acik) setP(v); }, () => { if (acik) setP((e) => e ?? null); }); return () => { acik = false; }; }, []);
  if (!p || p.santraller.length === 0 || !p.santraller.some((r) => r.program)) return null;
  const t = p.toplam;
  /* UI01 (24.12.2026): başlık «Portföy KGÜP durumu»; liste + etiket yığını yerine sütunlu tablo (satır başına TEK durum). Durum sözcükleri aynen:
     «tahmin hazır» yalnız 15:30 öncesi tahminin varlığıdır — sütun başlığı ve dipnot bunu söyler; seçili santralin «Yarın» bölümü aynı sözcükle başlar. */
  return (
    <Bolum id="gbr-kgup" baslik="Portföy KGÜP durumu" alt="Yarının üretim programı, santral bazında" cizgisiz
      sag={<Cip className="gbr-sayac">{t && t.program_yukumlu != null ? <Meta items={[`${sayiTr(t.program_hazir ?? 0)} / ${sayiTr(t.program_yukumlu)} tahmin hazır`, (t.program_bildirilen ?? 0) > 0 && `${sayiTr(t.program_bildirilen ?? 0)} bildirildi`, (t.program_segment_yok ?? 0) > 0 && `${sayiTr(t.program_segment_yok ?? 0)} santralde segment seçilmedi`]} /> : "—"}</Cip>}
      ayak={<div className="gbr-notlar">
        <Dipnot>EPİAŞ bildirim süresi 14:00–15:30; program, 15:30 kesiminden önce verilmiş son tahminden üretilir.</Dipnot>
        <Dipnot>«Tahmin hazır», 15:30 kesiminden önce verilmiş tahminin bulunduğunu söyler; KGÜP dosyası ve bildirim beyanı ayrıdır. Bildirim beyanı, panele yüklenen ve TPYS'ye bildirildiği beyan edilen dosyadır; TEİAŞ teyidi doğrulanmaz.</Dipnot></div>}>
      <Tablo className="gbr-kgup">
        <thead><tr><th scope="col">Santral</th><th scope="col">Tahmin (15:30 öncesi)</th><th scope="col">Bildirim beyanı</th><th scope="col" className="sayi">Bildirim süresi</th></tr></thead>
        <tbody>
          {p.santraller.map((r) => {
            const pr = r.program; if (!pr) return null;
            const rozet: [DurumTonu, string] = pr.yukumlu === null ? ["notr", "segment seçilmedi"] : pr.yukumlu === false ? ["notr", "program yükümlülüğü yok"]
              : pr.hazir === true ? ["ok", "tahmin hazır"] : pr.hazir === false ? ["dikkat", "15:30 öncesi tahmin yok"] : ["notr", "kontrol edilemedi"];   // G2 Y-4 (21.11): «hazır» = kesim öncesi tahmin var
            const notlar = [pr.hazir && pr.run_at && `tahmin ${tarih(pr.run_at)}`, pr.not && pr.yukumlu === true && pr.hazir !== false && pr.not, pr.yukumlu === false && r.segment && "dengesizliği tedarikçi/toplayıcı portföyü taşır"].filter(Boolean);
            return (
              <tr key={r.id}><th scope="row">{r.ad}</th>
                <td data-et="Tahmin (15:30 öncesi)"><Durum ton={rozet[0]}>{rozet[1]}</Durum>
                  {notlar.length > 0 && <span className="gbr-kgup-not"><Meta items={notlar} className="uzun" /></span>}</td>
                <td data-et="Bildirim beyanı" className={!pr.yukumlu || pr.bildirilen == null ? "gbr-kgup-bos" : undefined}>{!pr.yukumlu || pr.bildirilen == null ? "—" : pr.bildirilen
                  ? <span title="Panele yüklenen, TPYS'ye bildirildiği beyan edilen dosya; TEİAŞ teyidi doğrulanmaz">müşteri beyanı{pr.bildirim_zamani && <span className="gbr-kgup-not">dosya {tarih(pr.bildirim_zamani)}</span>}</span> : "yüklenmedi"}</td>
                <td data-et="Bildirim süresi" className={pr.yukumlu ? "sayi" : "sayi gbr-kgup-bos"}>{pr.yukumlu ? (pr.teslim.durum === "pencere_acik" ? `açık, ${sayiTr(pr.teslim.dakika_kaldi)} dk kaldı` : pr.teslim.durum === "erken" ? "henüz açılmadı" : "kapandı") : "—"}</td>
              </tr>);
          })}
        </tbody>
      </Tablo>
    </Bolum>);
}
