# Bulut bağlayıcı fikstürleri (17.12.2026, §51)
| Dosya | Tür | Kaynak | Gerçek hesapla doğrulandı mı |
|---|---|---|---|
| fusionsolar_getKpiStationHour.json | **arşiv (belge örneği kopyası)** | Huawei NBI belgesi örnek yükleri (`~/Desktop/scada-markalari/huawei-fusionsolar/veri/pyhfs_getKpiStationHour.json`) | HAYIR |
| solis_stationDay_sentetik.json | **sentetik, şema-türevli** | SolisCloud Platform API Document V2.0 alan adları (time ms, produceEnergy kümülatif kWh, power kW) | HAYIR |
| sungrow_minuteData_sentetik.json | **sentetik, şema-türevli** | mcp-isolarcloud openapi.json (ps_id, time_stamp, p83022 Wh kümülatif, p83033 W); belge örnekleri yalnız psHourPointsValue («--» kalıbı oradan) | HAYIR |
| solaredge_energy_sentetik.json | **sentetik, şema-türevli** | SE monitoring API v2 energy (timeUnit/unit/values); arşivde API yanıt örneği YOK | HAYIR |
| growatt_plantPower_sentetik.json | **sentetik, şema-türevli** | Growatt OpenAPI plant/power (time/power); arşivde API yanıt örneği YOK; birim varsayımı doğrulanmadı | HAYIR |
Sentetik fikstür **ayrıştırıcı sözleşmesini** sınar (alan eşleme, zaman damgası, birim dönüşümü, eksik/geçersiz değer, hata yolu); **gerçek hesap doğrulaması değildir**
(MUSTERI-ALIM-KILAVUZU §3: «uygulamada destekleniyor; gerçek hesapla henüz doğrulanmadı» etiketi korunur). Kimlik bilgisi içermez; dış istek yapılmaz.
