---
name: plan-yaz
description: Birden çok dosyaya dokunan ya da birkaç adım sürecek bir işe başlamadan ÖNCE kullan (yeni özellik, betik, ekip kurulumu, büyük düzeltme). Her adımı tek eylem ve kontrol edilebilir sonuç olan kısa bir plan çıkarır; Görkem onaylamadan büyük yapı değişikliğine geçilmez.
---

# Uygulama planı yazma

Kaynak: obra/superpowers `writing-plans` (MIT) yönteminden Türkçe ve kısaltılarak yazıldı (2026-10-23).

## Önce kapsam
- İş tek cümlede anlatılamıyorsa bölünür. Görkem'in istemediği kapsam plana girmez; belirsiz nokta tahmin edilmez,
  "Görkem'e sorulacak" diye yazılır.
- Var olan düzen izlenir (dosya düzeni, adlandırma, Türkçe). Büyük yapı değişikliği önce önerilir.

## Plan başlığı
```
# <İş adı>
Hedef: <tek cümle>
Yaklaşım: <2-3 cümle>
Dokunulacak dosyalar: <yol listesi; ekip klasörüyse Görkem onayı notu>
Kısıtlar: <anayasa maddeleri, bütçe, araç yasakları>
```

## Adımlar
- Her adım **tek eylem + kontrol edilebilir sonuç**: "testi yaz", "çalıştır, kırmızı gör", "en küçük kodu yaz",
  "çalıştır, yeşil gör", "commit".
- Her adımda tam dosya yolu ve (kod adımıysa) fonksiyon adı/imzası; doğrulama adımında komut ve beklenen çıktı.
  "Uygun şekilde düzenle" gibi belirsiz adım olmaz.
- Bir adım önceki adımın çıktısına dayanıyorsa hangi çıktıya dayandığı yazılır.
- Plan en fazla ~10 ana adım; daha uzunsa iş bölünür.

## Bitirmeden kendini denetle
1. İstenen her şeyin karşılığı olan bir adım var mı?
2. Her adımın doğrulaması var mı?
3. Anayasaya (mail, silme, paylaşım, satın alım, sırlar, ekip klasörleri) dokunan adım Görkem onayına bağlı mı?
4. Geri alınamaz adım (silme, push, dış servise gönderme) işaretlendi mi?

Plan sohbette gösterilir; dosyaya yalnız Görkem isterse yazılır.
