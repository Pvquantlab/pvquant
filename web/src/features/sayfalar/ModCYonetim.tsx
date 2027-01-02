/** T5-I (21.12.2026) — Mod C yönetimi: veri kabı. Kalibrasyon sayfasının sonunda, YALNIZ yönetici oturumunda görünür.
 *  · Yönetici olmayan oturumda istek ATILMAZ ve bölüm çizilmez (sunucu ayrıca reddeder: yetki sunucudadır, burası yalnız görünürlük).
 *  · Santral ya da oturum değişince eldeki yanıt silinir; yanıtın santrali seçili santral değilse gösterilmez (hesap değişiminde eski veri kalmaz).
 *  · Bu bileşen hiçbir şey YAZMAZ: üç çağrı da GET'tir; düğmeler yeniden okur ya da eldeki özeti indirir. */
import { useCallback, useEffect, useRef, useState } from "react";
import { api, hataDurumu, ornekKip, oturumDegisince, rolum } from "../../api/client";
import type { ModCDonusProvasi, ModCOnKontrol, ModCYonetim as ModCYonetimVerisi } from "../../api/types";
import { ekranDurumu, ozetDosyasi, yanitGecerli, type IstekDurumu } from "../../lib/modCYonetim";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { ModCYonetimGorunum, type CalismaDurumu } from "./modc/Gorunum";

type Calisma<T> = { durum: CalismaDurumu; veri: T | null; zaman: string | null };
const BOS = { durum: "yok" as const, veri: null, zaman: null };

export function ModCYonetim({ plantId }: { plantId: string }) {
  const ds = useDamgaSurumu();
  const [oturum, setOturum] = useState(0);            // oturum değişince artar → rol yeniden okunur, veri yeniden istenir
  const [deneme, setDeneme] = useState(0);
  const [d, setD] = useState<ModCYonetimVerisi | null>(null);
  const [istek, setIstek] = useState<IstekDurumu>({ tur: "bekliyor" });
  const [onKontrol, setOnKontrol] = useState<Calisma<ModCOnKontrol>>(BOS);
  const [prova, setProva] = useState<Calisma<ModCDonusProvasi>>(BOS);
  const baglam = useRef(0);                           // santral / oturum bağlamı: eski bağlamın yanıtı yeni ekrana yazılmaz
  const rol = rolum();
  const yonetici = rol === "admin";

  useEffect(() => oturumDegisince(() => setOturum((x) => x + 1)), []);
  useEffect(() => {
    const benim = ++baglam.current;
    setD(null); setOnKontrol(BOS); setProva(BOS); setIstek({ tur: "bekliyor" });
    if (!yonetici || ornekKip) return;
    api.modCYonetim(plantId).then(
      (v) => { if (benim !== baglam.current) return; if (yanitGecerli(v, plantId)) { setD(v); setIstek({ tur: "tamam" }); } else setIstek({ tur: "hata" }); },
      (e) => { if (benim === baglam.current) setIstek({ tur: "hata", durum: hataDurumu(e) }); });
  }, [plantId, yonetici, oturum, deneme, ds]);

  const onKontrolCalistir = useCallback(() => {
    const benim = baglam.current;
    setOnKontrol((o) => ({ ...o, durum: "calisiyor" }));
    api.modCOnKontrol(plantId).then(
      (v) => { if (benim !== baglam.current) return; setOnKontrol(yanitGecerli(v, plantId) ? { durum: "tamam", veri: v!.on_kontrol, zaman: v!.zaman } : { durum: "hata", veri: null, zaman: null }); },
      () => { if (benim === baglam.current) setOnKontrol({ durum: "hata", veri: null, zaman: null }); });
  }, [plantId]);
  const provaCalistir = useCallback(() => {
    const benim = baglam.current;
    setProva((o) => ({ ...o, durum: "calisiyor" }));
    api.modCDonusProvasi(plantId).then(
      (v) => { if (benim !== baglam.current) return; setProva(yanitGecerli(v, plantId) ? { durum: "tamam", veri: v!.donus_provasi, zaman: v!.zaman } : { durum: "hata", veri: null, zaman: null }); },
      () => { if (benim === baglam.current) setProva({ durum: "hata", veri: null, zaman: null }); });
  }, [plantId]);
  const ozetIndir = useCallback(() => {
    if (!d) return;
    const { ad, icerik } = ozetDosyasi(d);
    const url = URL.createObjectURL(new Blob([icerik], { type: "text/plain;charset=utf-8" }));
    const a = document.createElement("a"); a.href = url; a.download = ad; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, [d]);

  return <ModCYonetimGorunum ekran={ekranDurumu(rol, ornekKip, istek, yanitGecerli(d, plantId))} d={yanitGecerli(d, plantId) ? d : null}
    onKontrol={onKontrol} prova={prova} onKontrolCalistir={onKontrolCalistir} provaCalistir={provaCalistir}
    yenidenDene={() => setDeneme((x) => x + 1)} ozetIndir={ozetIndir} />;
}
