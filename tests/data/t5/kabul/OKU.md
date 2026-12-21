# T5 kabul örnekleri (sentetik)

Kaynak: PVQuant T5 görev arşivi `03_Kabul_Verisi/` (21.12.2026). Beş dosya birebir kopyadır; tüm kayıtlar SENTETİKTİR — müşteri verisi,
model üstünlüğü ya da 30 günlük kanıt değildir. Boş hücre bilinmeyen değerdir; nokta ondalık ayırıcıdır.

Sütunlar üretim sözleşmesine `pvquant.services.degerlendirme.sentetik.kabul_satirlari` içinde eşlenir:
`tenant`→`tenant_id`, `plant`→`plant_id`, `etiket=backtest`→`model='backtest'` (geriye dönük damga), üç modun asıl satırları ortak
döngü kimliği (`nwp_kosu_zamani`) alır; aynı hedefin daha geç koşusu (`gec-A`) ayrı NWP yayını olarak temsil edilir (gölge kimliği
santral × mod × model × NWP yayını başına tek koşuya izin verir).
