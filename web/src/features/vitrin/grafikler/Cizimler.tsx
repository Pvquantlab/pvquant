import { Fragment, type ReactNode } from "react";
import { TUVAL_H, TUVAL_W, noktaYolu, sikistir, yOran } from "./olcek";
import type { OynatmaDurumu } from "./oynatma";
import type { ProgramModeli, SapmaModeli, TahminModeli } from "./gorunum";

/** Üç görünümün SVG katmanları. Hepsi durumsuzdur: model (bir kez hesaplanmış yollar) + oynatma durumu → çizim.
 *  Tuval kutuya gerilir (preserveAspectRatio="none"); çizgi kalınlığı sabittir, nokta imleri sıfır uzunluklu yuvarlak uçlu
 *  çizgidir (gerilse de tam daire). Her karede değişen yalnız birkaç niteliktir: kırpma genişliği, opaklık, uç noktası,
 *  akan çizginin son (bölünmüş) parçası.
 *  Boş kare yok: her görünüm tam günün serisini kısık tonda («zemin») her karede çizer; akış onun üstünde parlak katmanı
 *  açar, etkin saat ve canlı değerler tam günün üzerinde gezer. Zemin yalnız görünüm değişirken (perde) söner.
 *  Satır içi stil yok; renkler vitrin.css'teki tuval jetonlarından gelir (mavi = tahmin ailesi, amber = yalnız gerçekleşen). */
const KIRPMA_PAYI = 24;
const ondalik = (v: number) => Math.round(v * 100) / 100;
/** Kısık tam gün katmanının tonu: henüz taranmamış saatler okunur ama geri planda kalır. */
const ZEMIN_TONU = 0.4;
const zemin = (d: OynatmaDurumu) => ondalik(ZEMIN_TONU * d.zemin);

function Kirpma({ kimlik, ilerleme }: { kimlik: string; ilerleme: number }) {
  return <clipPath id={kimlik}><rect x={0} y={-KIRPMA_PAYI} width={ondalik(ilerleme * TUVAL_W)} height={TUVAL_H + 2 * KIRPMA_PAYI} /></clipPath>;
}

/** Nokta imi: isteğe bağlı nabız halkası + çekirdek. */
function Nokta({ x, y, ton, nabiz }: { x: number; y: number; ton: string; nabiz?: number }) {
  const d = noktaYolu(x, y);
  return (
    <>
      {nabiz !== undefined && <path className={`vt-hale vt-hale--${ton}`} d={d} strokeWidth={ondalik(11 + 15 * nabiz)} strokeOpacity={ondalik(0.42 * (1 - nabiz))} />}
      <path className={`vt-nokta vt-nokta--${ton}`} d={d} />
    </>
  );
}

const dikey = (x: number) => `M${ondalik(x)},0 V${TUVAL_H}`;
/** Etkin saat vurgusunun opaklığı: seri katmanıyla birlikte söner; akışın başında belirir, sonunda söner ve odak
 *  saatinde yeniden belirir (motorun `vurgu` değeri) — bant bir saatten uzak bir saate tek karede sıçramaz. */
const vurgu = (d: OynatmaDurumu) => ondalik(d.opaklik * d.vurgu);
const Svg = ({ children }: { children: ReactNode }) => (
  <svg className="vt-cizim__svg" viewBox={`0 0 ${TUVAL_W} ${TUVAL_H}`} preserveAspectRatio="none" aria-hidden="true" focusable="false">{children}</svg>
);

/** Saatlik tahmin ve aralık: «Şimdi»nin solunda gerçekleşen (amber), sağında tahmin ve açılan aralık (mavi). */
export function TahminCizim({ model, durum, kimlik }: { model: TahminModeli; durum: OynatmaDurumu; kimlik: string }) {
  const { ilerleme, opaklik, imlec, nabiz } = durum;
  const gunBoyu = TUVAL_W / model.gunAdlari.length;
  const simdiDegeri = model.degerler[model.simdi];
  const simdiGorunur = ilerleme * TUVAL_W >= model.simdiX;
  // akışın ucu iki kenarda (gece) yumuşakça belirir ve söner: döngü başında ve sonunda nokta tek karede yanıp sönmez
  const ucOpaklik = durum.evre === "akis" && durum.oynuyor && imlec === null ? sikistir(Math.min(ilerleme, 1 - ilerleme) * 40) * opaklik : 0;
  const uc = ucOpaklik > 0 ? model.uc(ilerleme) : null;
  const secili = imlec === null ? null : model.degerler[imlec];
  // çizgiler uçta BİTER (kesik yol): kırpma yalnız dolgu katmanlarını keser, dik eğride ucun ötesine çizgi sızmaz
  const cizgi = model.kesik(ilerleme);
  const canli = durum.hareket && durum.oynuyor ? nabiz : undefined;
  return (
    <Svg>
      <defs>
        <linearGradient id={`${kimlik}-isik`} x1="0" y1="0" x2="0" y2="1">
          <stop className="vt-isik__ust" offset="0" /><stop className="vt-isik__alt" offset="1" />
        </linearGradient>
        <Kirpma kimlik={`${kimlik}-kirp`} ilerleme={ilerleme} />
      </defs>
      <rect className="vt-gelecek" x={ondalik(model.simdiX)} y={0} width={ondalik(TUVAL_W - model.simdiX)} height={TUVAL_H} />
      {model.gunAdlari.slice(1).map((ad, i) => <path key={ad} className="vt-ayrac" d={dikey((i + 1) * gunBoyu)} />)}
      <g className="vt-zemin" opacity={zemin(durum)}>
        <path className="vt-iz vt-iz--bant" d={model.yollar.bant} />
        <path className="vt-iz vt-iz--tahmin" d={model.yollar.tahmin} />
        <path className="vt-iz vt-iz--gercek" d={model.yollar.gercek} />
      </g>
      <g clipPath={`url(#${kimlik}-kirp)`} opacity={ondalik(opaklik)}>
        <path className="vt-iz vt-iz--isik" d={model.yollar.gercekAlan} fill={`url(#${kimlik}-isik)`} />
        <path className="vt-iz vt-iz--bant" d={model.yollar.bant} />
        {cizgi.tahmin && <path className="vt-iz vt-iz--tahmin" d={cizgi.tahmin} />}
        {cizgi.gercek && <path className="vt-iz vt-iz--gercek" d={cizgi.gercek} />}
      </g>
      <path className="vt-simdi-cizgi" d={dikey(model.simdiX)} />
      {simdiGorunur && simdiDegeri.gercek !== null && (
        <g opacity={ondalik(opaklik)}><Nokta x={model.simdiX} y={yOran(simdiDegeri.gercek)} ton="simdi" nabiz={uc === null && imlec === null ? canli : undefined} /></g>
      )}
      {uc && <g opacity={ondalik(ucOpaklik)}><Nokta x={uc.x} y={uc.y} ton={uc.ton} nabiz={canli} /></g>}
      {secili && imlec !== null && (
        <>
          <path className="vt-imlec" d={dikey(model.x(imlec))} />
          {imlec > model.simdi && <Nokta x={model.x(imlec)} y={yOran(secili.iyimser)} ton="bant" />}
          {imlec > model.simdi && <Nokta x={model.x(imlec)} y={yOran(secili.kotumser)} ton="bant" />}
          {imlec >= model.simdi && <Nokta x={model.x(imlec)} y={yOran(secili.tahmin)} ton="tahmin" />}
          {imlec <= model.simdi && secili.gercek !== null && <Nokta x={model.x(imlec)} y={yOran(secili.gercek)} ton="gercek" />}
        </>
      )}
    </Svg>
  );
}

/** Üretim programı: saatlik aralık bandının içinde saatlik program basamakları; EAK sınırı ince yatay çizgi. */
export function ProgramCizim({ model, durum, aktif, kimlik }: { model: ProgramModeli; durum: OynatmaDurumu; aktif: number; kimlik: string }) {
  const [x0, x1] = model.dilim(aktif);
  const s = model.saatler[aktif];
  const boyandi = durum.ilerleme * TUVAL_W >= x1 - 0.5;
  return (
    <Svg>
      <defs><Kirpma kimlik={`${kimlik}-kirp`} ilerleme={durum.ilerleme} /></defs>
      <rect className="vt-aktif" x={ondalik(x0)} y={0} width={ondalik(x1 - x0)} height={TUVAL_H} opacity={vurgu(durum)} />
      <path className="vt-sinir" d={`M0,${ondalik(model.eakY)} H${TUVAL_W}`} />
      <g className="vt-zemin" opacity={zemin(durum)}>
        <path className="vt-iz vt-iz--bant" d={model.yollar.bant} />
        <path className="vt-iz vt-iz--tahmin vt-iz--basamak" d={model.yollar.program} />
      </g>
      <g clipPath={`url(#${kimlik}-kirp)`} opacity={ondalik(durum.opaklik)}>
        <path className="vt-iz vt-iz--bant" d={model.yollar.bant} />
        <path className="vt-iz vt-iz--tahmin vt-iz--basamak" d={model.yollar.program} />
      </g>
      {boyandi && s.program > 0 && (
        <g opacity={vurgu(durum)}>
          <path className="vt-iz vt-iz--kenar" d={`M${ondalik(x0)},${ondalik(yOran(s.iyimser))} H${ondalik(x1)} M${ondalik(x0)},${ondalik(yOran(s.kotumser))} H${ondalik(x1)}`} />
          <path className="vt-iz vt-iz--secili" d={`M${ondalik(x0)},${ondalik(yOran(s.program))} H${ondalik(x1)}`} />
        </g>
      )}
    </Svg>
  );
}

/** Program ve gerçekleşen: her saat bir sütun (gerçekleşen), sütunun üstünde o saatin yatay program çizgisi.
 *  Dikey bağlantı çizgisi YOK — hiçbir çizgi üst üste binmez. Fark yalnız belirgin olduğu saatlerde çizilir: eksik
 *  üretimde sütun tepesi ile program çizgisi arası gümüş, fazla üretimde çizginin üstünde kalan kısım parlak amber.
 *  Büyüme TEK harekettir: saatin sütunu, fark parçası, program çizgisi ve etkin çerçevesi aynı oranla tabandan yükselir.
 *  Bu yüzden her karede program çizgisi sütunun tam üstündedir (havada asılı çizgi yok), eksik üretim parçası çizginin
 *  altında, fazla üretim parçası çizginin üstündedir; oranlar büyüme boyunca korunur. */
export function SapmaCizim({ model, durum, aktif }: { model: SapmaModeli; durum: OynatmaDurumu; aktif: number }) {
  const [a0, a1] = model.dilim(aktif);
  const secili = model.saatler[aktif];
  const seciliDolum = model.dolum(aktif, durum.ilerleme);
  const sutunlar = (oran: (i: number) => number, Sar: typeof Fragment | "g" = "g") => model.saatler.map((s, i) => {
    const dolum = oran(i);
    if (dolum <= 0 || (s.program <= 0 && s.gercek <= 0)) return null;
    const [x, w] = model.sutun(i).map(ondalik);
    const [d0, d1] = model.dilim(i);
    const govde = Math.min(s.program, s.gercek) * dolum, ust = Math.max(s.program, s.gercek) * dolum;
    return (
      <Sar key={s.saat}>
        {govde > 0 && <rect className="vt-sutun" x={x} y={ondalik(yOran(govde))} width={w} height={ondalik(govde * TUVAL_H)} />}
        {s.yon !== "esit" && <rect className={`vt-sutun vt-sutun--${s.yon}`} x={x} y={ondalik(yOran(ust))} width={w} height={ondalik((ust - govde) * TUVAL_H)} />}
        {s.program > 0 && <path className="vt-hedef" d={`M${ondalik(d0 + (x - d0) / 2)},${ondalik(yOran(s.program * dolum))} H${ondalik(d1 - (x - d0) / 2)}`} />}
      </Sar>
    );
  });
  return (
    <Svg>
      <rect className="vt-aktif" x={ondalik(a0)} y={0} width={ondalik(a1 - a0)} height={TUVAL_H} opacity={vurgu(durum)} />
      <g className="vt-zemin" opacity={zemin(durum)}>{sutunlar(() => 1, Fragment)}</g>
      <g opacity={ondalik(durum.opaklik)}>
        {sutunlar((i) => model.dolum(i, durum.ilerleme))}
        {secili.yon !== "esit" && seciliDolum > 0 && (
          <path className="vt-fark-cerceve" opacity={ondalik(durum.vurgu)} d={(() => {
            const [x, w] = model.sutun(aktif);
            const y0 = yOran(Math.max(secili.program, secili.gercek) * seciliDolum), y1 = yOran(Math.min(secili.program, secili.gercek) * seciliDolum);
            return `M${ondalik(x)},${ondalik(y0)} H${ondalik(x + w)} V${ondalik(y1)} H${ondalik(x)} Z`;
          })()} />
        )}
      </g>
    </Svg>
  );
}
