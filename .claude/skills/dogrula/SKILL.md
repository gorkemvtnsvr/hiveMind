---
name: dogrula
description: "Bitti", "düzeldi", "testler geçiyor", "çalışıyor", "kuruldu" demeden ve commit atmadan ÖNCE kullan. Kanıt iddiadan önce gelir: doğrulama komutu bu mesajda çalıştırılmadıysa başarı iddiası yazılmaz. Alt ajan raporları da ayrıca doğrulanır.
---

# Kanıt olmadan "bitti" yok

Kaynak: obra/superpowers `verification-before-completion` (MIT) ve Spiderverse `calisiyor-dogrula` dersleri
birleştirilerek Türkçe yazıldı (2026-10-23).

## Kapı (her başarı iddiasından önce)
1. **Belirle:** bu iddiayı hangi komut ya da gözlem kanıtlar?
2. **Çalıştır:** tamamını, şimdi (önceki çalıştırma sayılmaz).
3. **Oku:** çıktının tamamını ve çıkış kodunu; hata sayısını say.
4. **Karar:** çıktı iddiayı destekliyorsa iddiayı kanıtıyla yaz; desteklemiyorsa gerçek durumu yaz.

| İddia | Kanıt | Yetmez |
|---|---|---|
| Testler geçiyor | test çıktısı: 0 hata | önceki çalıştırma, "geçmeli" |
| Hata düzeldi | asıl belirti yeniden denendi, yok | kod değişti, düzeldi varsayıldı |
| Çalışıyor / kuruldu | sistemde iki kez bakıldı (aşağıda) | belge, ilk başarılı başlangıç |
| Arayüz düzgün | ekran görüntüsü alındı ve bakıldı | kod doğru görünüyor |
| Alt ajan bitirdi | fark (diff) ya da dosya:satır açıldı | ajanın "başarılı" raporu |

## Süreç, zamanlanmış görev, dinleyici için
- Belgeye değil sisteme bak (`Get-ScheduledTask`, süreç listesi, kayıt dosyası, `LastTaskResult`).
- İki kez bak: başlattıktan hemen sonra ve asıl iş yolunu tetikledikten sonra. Nabız tek başına yetmez.

## Dur işaretleri
"Olmalı", "muhtemelen", "görünüşe göre"; doğrulamadan "Tamam!", "Mükemmel!"; kısmi kontrolle yetinmek;
doğrulamadan commit/push.

## Raporda
"Başlattım" ile "başlattım ve X sonra hâlâ çalışıyor" ayrı cümlelerdir. Doğrulanmayanı "doğrulanmadı" diye yaz.
Komut çalıştırılamayan ekipte (Stark Tower) doğrulama komutunu Görkem'e öner ve "doğrulanmadı" de.
