"""MKT01 (24.12.2026) — pazarlama sayfasındaki «tarihli rakam» sabitleri koddan sayılabilir kalır.

Sayfa (web/src/features/vitrin/rakamlar.ts) alarm kuralı ve mevzuat kural sicili adetlerini sabit olarak taşır; bu test sabitleri
kaynağına karşı bekçiler — kod değişip sayfa güncellenmezse kırılır. Test adedi sabitleri burada sınanmaz (bir test kendi takımının
toplamını sayamaz); onlar teslim raporundaki koşu çıktısıyla belgelenir. Rol sözlüğü de arayüz ile sunucu arasında aynı olmalıdır."""
import re
from pathlib import Path

import pytest

from pvquant.ext.turkiye import kural_sicili
from pvquant.services import alarm_service, basvuru_service

VITRIN = Path(__file__).resolve().parents[1] / "web" / "src" / "features" / "vitrin"

pytestmark = pytest.mark.skipif(not VITRIN.is_dir(), reason="arayüz kaynağı bu ortamda yok (yalnız arka uç kopyası)")


def _sabit(ad: str) -> int:
    m = re.search(rf"^export const {ad} = (\d+);", (VITRIN / "rakamlar.ts").read_text(encoding="utf-8"), re.M)
    assert m, f"rakamlar.ts içinde {ad} bulunamadı"
    return int(m.group(1))


def test_alarm_kurali_adetleri_kodla_ayni():
    assert _sabit("ALARM_SECILEBILIR") == len(alarm_service.EK_KURALLAR)
    assert _sabit("ALARM_VARSAYILAN") == len(alarm_service.KURAL_ETIKET) - len(alarm_service.EK_KURALLAR) == 2


def test_kural_sicili_adedi_kodla_ayni():
    assert _sabit("KURAL_SICILI_KAYDI") == len(kural_sicili.SICIL)
    # sayfadaki «1 Ocak 2027 kuralları dâhil» sözünün dayanağı: DSG eşiği kaydı 1.1.2027'den %4,9
    dsg = [k for k in kural_sicili.SICIL if k.kural_id == "dsg.esik" and k.yururluk_bas.isoformat() == "2027-01-01"]
    assert len(dsg) == 1 and dsg[0].deger == 0.049


def test_rol_sozlugu_arayuzle_ayni():
    kaynak = (VITRIN / "basvuruAlan.ts").read_text(encoding="utf-8")
    m = re.search(r"export const ROLLER = \[(.*?)\] as const;", kaynak, re.S)
    assert m, "basvuruAlan.ts içinde ROLLER bulunamadı"
    assert dict(re.findall(r'\["([a-z_]+)", "([^"]+)"\]', m.group(1))) == basvuru_service.ROLLER
