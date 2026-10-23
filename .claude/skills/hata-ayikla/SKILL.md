---
name: hata-ayikla
description: Bir hata, başarısız test, beklenmeyen davranış ya da "çalışmıyor" durumunda düzeltme önermeden ÖNCE kullan. Özellikle acele varken, "hızlı bir yama" cazipken ya da bir düzeltme zaten tutmadıysa. Belirtiyi değil kök nedeni bulur.
---

# Kök neden olmadan düzeltme yok

Kaynak: obra/superpowers `systematic-debugging` (MIT) yönteminden Türkçe ve kısaltılarak yazıldı (2026-10-23).

## Dört aşama (sırayla; atlanmaz)
1. **Araştır.** Hata mesajını ve yığın izini sonuna kadar oku. Hatayı her seferinde yeniden üret; üretemiyorsan
   önce bunu çöz. Son değişikliklere bak (`git diff`, son commit). Çok parçalı sistemde her sınıra (betik → süreç →
   dosya → panel) kanıt koy: ne girdi, ne çıktı. Veriyi kaynağından hataya kadar geriye izle.
2. **Karşılaştır.** Aynı işi yapan çalışan bir örnek bul (kod tabanında, belgede). Çalışan ile bozuk arasındaki
   her farkı listele; "önemsiz" fark varsayma.
3. **Tek hipotez.** "X yüzünden, çünkü Y" diye tek cümle yaz. En küçük değişiklikle test et; aynı anda iki şey
   değiştirme. Tutmadıysa ilk değişikliği geri al, yeni hipotez kur.
4. **Düzelt.** Önce hatayı gösteren testi yaz (kırmızı), sonra kök nedeni tek değişiklikle düzelt (yeşil), sonra
   düzeltmeyi geri alıp testin yine kırmızı olduğunu gör. **3 düzeltme tutmadıysa dur:** sorun mimaride olabilir;
   Görkem'e sor.

## Dur işaretleri (görürsen 1. aşamaya dön)
- "Şimdilik hızlı bir yama, sonra bakarız." · "X'i değiştirip deneyelim." · "Muhtemelen X'tir."
- Veri akışını izlemeden çözüm listesi yazmak. · Birden çok değişikliği birlikte denemek.
- Her düzeltmenin başka yerde yeni bir sorun çıkarması.
- Görkem "tahmin etme", "gerçekten oluyor mu?", "takıldık mı?" diyorsa yöntem yanlıştır.

## Bu sistemde
- Kanıt sistemden gelir, belgeden değil (`dogrula` skill'i).
- Windows yolu, regex ya da Türkçe içeren düzeltme kabukla değil Edit aracıyla yapılır.
- Komut çalıştırılamayan ekipte (Stark Tower, anayasa md.9) hipotezi ve doğrulama komutunu Görkem'e öner;
  kendin çalıştırmış gibi yazma.
- Hata, ortam değişkeni ya da `.env` içeriği loglanarak ayıklanmaz; sırlar çıktıya yazılmaz.
