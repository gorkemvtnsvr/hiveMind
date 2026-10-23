# ultron notları

Biçim: YYYY-AA-GG | ne yapıldı | ders/not

2026-10-23 | robotmcp/ros-mcp-server (476591a) taraması: paket RED (kural 5'in dört şartı yok); 17 RED, 13 ŞARTLI, 16 KABUL, 36 taranmadı | MCP readOnlyHint/destructiveHint ipucudur, kanıt değildir; "salt okur" işaretli araç diske yazabiliyor.
2026-10-23 | aynı tarama | Zaman aşımında iptal etmeyen, finally'de sıfır komut göndermeyen hareket aracı "hata" dönse de robot hareket eder; zaman aşımı ve hata yolu ayrıca okunur. Kritik üç iddia Hive Mind'da doğrulandı (topics.py:713-715, launch_rosbridge.launch.py:34, actions.py:417-428).
2026-10-23 | maliyet | Opus·high tek MCP sunucusu için ~234 bin token; tarama kapsamı aday klasörle daraltılır.
