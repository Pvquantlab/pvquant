/** «Vaat değil, tarihli rakam» bandının sayıları — TEK kaynak; RakamBandi (ve «Neden PVQuant», /yontem#para kartları) buradan okur.
 *  Sayım tarihi, kaynak ve sayım kuralı ana sayfada değil /yontem#yt-sayim kaydında yazar (aynı sabitlerden).
 *  Hepsi depodan sayılır, tarih künyesi taşır ve sürümle elle güncellenir (otomasyon iddia edilmez):
 *   - TEST_MOTOR: `pytest --collect-only` ile toplanan test adedi; TEST_ARAYUZ: `node --test` özetindeki test adedi (bu ağaç);
 *   - ALARM_*: alarm_service (iki varsayılan kural + EK_KURALLAR); KURAL_SICILI_KAYDI: ext/turkiye/kural_sicili.SICIL.
 *  Alarm ve sicil adetlerini tests/test_mkt01_vitrin_rakamlari.py koda karşı bekçiler; test adetleri bekçilenmez (bir test
 *  kendi takımının toplamını sayamaz) — kanıt, teslim raporundaki koşu çıktısıdır. */
export const SAYIM_TARIHI = "31.12.2026";
export const TEST_MOTOR = 4275;
export const TEST_ARAYUZ = 789;
export const ALARM_VARSAYILAN = 2;
export const ALARM_SECILEBILIR = 14;
export const KURAL_SICILI_KAYDI = 71;
