"""B02 (23.12.2026) — kalibrasyon bütünlük bekçisi. SAF: veritabanı yok; servislerin kullanacağı tek SQL parçasını ve üç kilidi verir.

`calibrations` satırında İKİ AYRI kapı vardır ve birbirine karıştırılmamalıdır:

  • Mod B KABUL kapısı → `quality_json.kapi.gecti`. Kalibrasyonun kendisinin sınavıdır (asgari veri, örneklem dışı hata tavanı, şampiyonla kıyas).
    Geçmeyen kalibrasyon hiç yazılmaz; `calib_service.kalibre_et` kaydı yalnız bu kapıdan sonra `active=true` ekler.
  • Hibrit (Mod C) kapısı → `gate_json.gecti`. Fiziğin üstüne eğitilen aday artık modelinin sınavıdır; kalibrasyon yazıldıktan SONRA, bilgi için kaydedilir.

Bu yüzden `active=true ∧ gate_json.gecti=false` (ya da `gate_json` boş) OLAĞAN durumdur: Mod B kalibrasyonu geçerlidir ve servis edilir, yalnız hibrit adayı
kabul görmemiştir (ya da hiç denenmemiştir). Bütünlük ihlali şunlardır ve bu modülün kilitleri bunları kapatır:

  1. Kabul kapısını geçtiği KAYITLI olmayan bir kalibrasyonun `active=true` yazılması            → `aktiflestirme_kilidi`
  2. Hibrit kapısını geçmemiş bir kaydın `mode='C'` olarak damgalanması                         → `mod_c_damga_kilidi`
  3. Kabul kapısı açıkça `false` olan aktif bir satırın (elle SQL, geri yükleme, başka bir hata) servis edilmesi → `SERVIS_KOSULU_SQL` / `servis_edilebilir`

`quality_json.kapi` taşımayan ESKİ kayıtlar (kapı kaydı sonradan eklendi) okunabilir kalır: kilit yalnız AÇIKÇA `false` olanı dışarıda bırakır.
Tahmin fiziğine, kalibrasyon hesabına ve Mod C servis kararına (mod_c_bekcisi) dokunmaz."""
from __future__ import annotations

import json


class KalibrasyonBekciHatasi(RuntimeError):
    """Bütünlük kilidi: kayıt yazılmaz. İleti günlüğe ve çağırana gider; sessiz düşüş yoktur."""


def _sozluk(v) -> dict | None:
    if isinstance(v, dict):
        return v
    if isinstance(v, (str, bytes)) and v:
        try:
            d = json.loads(v)
        except (ValueError, TypeError):
            return None
        return d if isinstance(d, dict) else None
    return None


def kabul_kapisi(quality_json) -> bool | None:
    """Mod B kabul kapısının KAYITLI sonucu: True / False; kapı kaydı yoksa (eski kayıt) ya da okunamıyorsa None."""
    k = (_sozluk(quality_json) or {}).get("kapi")
    g = k.get("gecti") if isinstance(k, dict) else None
    return g if isinstance(g, bool) else None


def hibrit_kapisi_gecti(gate_json) -> bool:
    """Hibrit (Mod C) kapısı: yalnız açıkça `gecti=true` ise True. Boş, eksik, `false` ya da okunamayan kayıt → False."""
    return (_sozluk(gate_json) or {}).get("gecti") is True


def aktiflestirme_kilidi(kapi_kaydi) -> None:
    """YAZMA kilidi (1). Yeni kalibrasyon yalnız kabul kapısı kaydı açıkça `gecti=true` ise aktif yazılır. Yeni yazımda kapı kaydı ZORUNLUDUR
    (eksik kayıt da reddedilir; eski kayıtlara gösterilen hoşgörü yalnız okuma içindir)."""
    if not isinstance(kapi_kaydi, dict) or kapi_kaydi.get("gecti") is not True:
        sebep = (kapi_kaydi or {}).get("sebep") if isinstance(kapi_kaydi, dict) else None
        raise KalibrasyonBekciHatasi("kalibrasyon aktif yazılmadı: Mod B kabul kapısını geçtiği kayıtlı değil" + (f" ({sebep})" if sebep else ""))


def mod_c_damga_kilidi(gate) -> None:
    """YAZMA kilidi (2). Kalibrasyon kaydı yalnız hibrit kapısı açıkça `gecti=true` ise `mode='C'` damgalanır."""
    if not hibrit_kapisi_gecti(gate):
        raise KalibrasyonBekciHatasi("kalibrasyon mode 'C' damgalanmadı: hibrit kapısını geçtiği kayıtlı değil")


# OKUMA kilidi (3): «aktif kalibrasyon» sorgularına eklenen koşul. Kapı kaydı olmayan eski satır geçer; kapısı açıkça false olan aktif satır geçmez.
SERVIS_KOSULU_SQL = "COALESCE(quality_json->'kapi'->>'gecti', 'true') <> 'false'"


def servis_edilebilir(quality_json) -> bool:
    """`SERVIS_KOSULU_SQL` ile AYNI kural (SAF karşılığı; eşdeğerliği testle sabittir)."""
    k = (_sozluk(quality_json) or {}).get("kapi")
    g = k.get("gecti") if isinstance(k, dict) else None
    return not (g is False or g == "false")      # SQL metin karşılaştırması JSON false ile "false" metnini ayırmaz; ikisi de dışarıda
