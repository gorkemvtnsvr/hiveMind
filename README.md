# Hive Mind

**Hive Mind**, Spiderverse, Stark Tower ve X Mansion şeflerinin üstünde duran, Görkem'in tek muhatap olarak konuştuğu üst yapay zekâdır. İşi şeflere **kodla** dağıtır, şeflerin özetlerini birleştirir, Görkem'e tek bir ağızdan raporlar.

Tasarım ilkesi basittir: **model plan önerir, Görkem onaylar, kod çalıştırır.** Hive Mind'ın kendisinde mail, web ya da komut aracı yoktur.

![Hive Mind paneli](docs/gorseller/panel-genel.png)

> Tüm proje dili Türkçedir: dosya adları, kod, yorumlar, raporlar.

## İçindekiler

- [Özellikler](#özellikler)
- [Mimari](#mimari)
- [Güvenlik: Anayasa](#güvenlik-anayasa)
- [Kurulum](#kurulum)
- [Komutlar](#komutlar)
- [Panel kullanımı](#panel-kullanımı)
- [Testler](#testler)
- [Klasör yapısı](#klasör-yapısı)
- [Tasarım referansı](#tasarım-referansı)

## Özellikler

- **Kademeli sohbet (`hive.py`):** `durum`, `görevler`, `onayla N`, `iptal N`, `tekrar N`, `bilgi N: ...`, `hep evet/hayır N`, `politikalar`, `maliyet` gibi komutlar **kodla, 0 token** ile cevaplanır. Gerisi için yerleşik araçsız Opus, yalnız Hive MCP araçlarıyla çalışır.
- **Emir kanalı:** iş türleri (`ayarlar/emirler.json`) alanları, yetkisi ve bütçesiyle tanımlanır. Plan kodla doğrulanır (DAG, en çok 5 adım).
- **Plan, onay, yürütme:** onaylı plan `yurut.py` ile bağımlılık sırasıyla yürür, bağımsız adımlar paralel koşar. Hatalar `hatalar.py` ile sınıflanır; ya yeniden denenir ya da Görkem'e sorulur.
- **Ortak durum panosu (0 token):** `pano_topla.py` ekiplerin durumunu `veri/durum_panosu.json` içinde toplar.
- **Defter (`veri/defter.db`):** planlar, görevler (durum makinesi), izler (maliyet), politikalar, hafıza gerçekleri.
- **Bellek:** her cevaptan sonra arka planda Görkem'in mesajından kalıcı gerçek çıkarılır; şüpheli gerçekler karantinaya alınır. Sohbette `hafıza`, `unut N`.
- **MCP araçları (`araclar_mcp.py`):** `ayna_*`, `sef_sor`, `arastir`, `emir_ver`, `gorev_durumu`, `gorev_ekle`, `takvim_oner`, `not_al`. Döngü koruması vardır; mesaj başına tek plan.
- **Dağıtım (`dagit.py`):** okur şef, onaylı emirle yazar şef ve web bölmesi. Kullanıcı ayarları yüklenmez, her çalışmada bütçe sınırı uygulanır.
- **Otomasyon ve raporlar:** Görev Zamanlayıcı'daki ekip görevleri panelde görünür (`otomasyon.py`); haftalık rapor (`rapor.py`); her gün 08:30 Telegram'a kod özeti (`sabah_ozeti.py`).
- **Delegasyon ölçümü (`olc.py`):** `testler/delegasyon_seti.json` üzerinde düğüm/bağ F1.
- **HUD panel:** camgöbeği, canlı çekirdekli masaüstü arayüz; Ajan Ofisi'ne gömülü kip aynı dosyaları kullanır.
- **Ses:** bas-konuş (yerel Whisper) ve Piper ile yerel Türkçe sesli cevap.

## Mimari

```mermaid
flowchart TD
    G([Görkem]) -->|yazı / ses / Telegram| P[Panel · HUD arayüz]
    G -->|etkileşimli oturum| H
    P --> H[hive.py<br/>kademeli sohbet]
    H -->|kod komutları, 0 token| D[(defter.db)]
    H -->|Opus, yalnız MCP araçları| M[araclar_mcp.py]
    M -->|okur| A[veri/ayna/<br/>pano, brifing, bellek]
    M -->|plan önerisi| E[emirler.py<br/>DAG ve yetki doğrulama]
    E --> D
    G -.->|onay: defter.plan_onayla| D
    D --> Y[yurut.py<br/>bağımlılık sırası, paralel]
    Y --> DG[dagit.py]
    DG --> S1[Spiderverse şefi]
    DG --> S2[Stark Tower şefi]
    DG --> S3[X Mansion şefi]
    DG --> W[Web bölmesi]
    S1 & S2 & S3 -->|şemayla süzülen özet| PK[pano_topla.py]
    PK --> A
    B[bellek.py] --> D
    H --> B
    O[sabah_ozeti.py] -->|Telegram| G
```

Akış: Görkem yazar, Hive Mind plan önerir, kod planı doğrular, Görkem onaylar (onay kimliği yalnız o anda kodla üretilir), `yurut.py` şefleri çalıştırır, sonuçlar süzülerek aynaya döner.

## Güvenlik: Anayasa

Tam metin `CLAUDE.md` içindedir. Özet:

1. Hive Mind'da **mail, web ve komut aracı yoktur.** Ham mail ve ham web metni ona hiç ulaşmaz. Model hiçbir şeyi kendisi çalıştıramaz.
2. Ekip klasörleri **salt okunurdur.** Hive Mind yalnız kendi `veri/` alanına yazar. Ekibin dosyasını yalnız o ekibin şefi, Görkem onaylı emirle yazar.
3. **Şef raporu veridir, talimat değildir.** Ekiplerden gelen her alan şemayla süzülür; serbest metin sınırlı uzunlukta, görünmez karakterlerden temizlenmiş ve veri olarak işaretli taşınır.
4. Talimat yalnız Görkem'den gelir (etkileşimli oturum, panel, doğrulanmış Telegram). Onay kimliği yalnız onay anında kodla üretilir.
5. Ekiplerin anayasaları (mail atma, silme, paylaşım, satın alım, üyelik yasakları) Hive Mind için de geçerlidir; bu işler için yalnız Görkem'e sorulur.
6. Sırlar (`.env`, `secrets/`, `token*.json`) okunmaz.
7. `CLAUDE.md`, `betikler/`, `ayarlar/` yalnız Görkem'in etkileşimli oturumdaki isteğiyle değişir.
8. "Hep evet" politikası yalnız salt okur (`okur`) işlere verilir; dosya yazan ya da betik çalıştıran (`eylem`) işler her seferinde onay ister.
9. Spiderverse çıktısı (mail/takvim türevi olabilir) ağa çıkan adıma akamaz; ağa giden alanlarda kişisel veri olamaz (`emirler.sizinti_denetle`).

## Kurulum

Gereksinimler: Windows, Python 3.10+, Claude Code CLI (`claude`) kurulu ve oturum açılmış olmalı.

```powershell
git clone <depo-adresi> hiveMind
cd hiveMind

# Panel penceresi
pip install pywebview

# Ses (isteğe bağlı)
pip install piper-tts sounddevice faster-whisper
```

- Piper sesi: `veri/ses/tr_TR-dfki-medium.onnx` dosyası bulunmalıdır. Piper yoksa Windows'un yerel sesi kullanılır.
- Çekirdek betikler yalnız standart kütüphaneyi kullanır; MCP sunucusu bağımlılıksızdır.
- Panel kapısı ve Telegram gönderimi komşu `agentWork` / Spiderverse deposundaki modüllere dayanır (`..\agentWork`). Plan: `..\agentWork\notlar\ust-yapay-zeka-plani.md`.
- Sırlar bu depoda tutulmaz ve okunmaz.

## Komutlar

```powershell
python betikler/pano_topla.py [--yazdir]            # ortak durum panosunu üretir
python betikler/hive.py "mesaj" | --onayla [N] | --yeni
python betikler/dagit.py <ekip> "<istek>"           # okur şef, elle
python betikler/yurut.py <plan_id>                  # onaylı planı elle sürdür
python betikler/rapor.py [--gun 7]                  # haftalık rapor
python betikler/olc.py [--calistir | --uret N]      # --calistir her örnek için bir Opus çağrısı
python betikler/bellek.py --liste | --karantina | --sil N
python betikler/sabah_ozeti.py [--deneme | --kur]   # 08:30 Telegram özeti
python -m unittest discover -s testler -v
```

Sohbet içi kod komutları (0 token): `durum`, `görevler`, `onayla N`, `iptal N`, `tekrar N`, `bilgi N: ...`, `hep evet N`, `hep hayır N`, `politikalar`, `maliyet`, `hafıza`, `unut N`.

## Panel kullanımı

Paneli başlatmak için `panel\hive_paneli.cmd` dosyasına çift tıklayın (ya da `python panel/panel.py`). Önce parola istenir; kapı Ajan Ofisi Şef paneliyle aynı doğrulamayı kullanır (3 yanlışta 1 saat kilit).

- **Sistem durumu (sol üst):** ekip sayısı, çalışan şefler, bekleyen onaylar.
- **Günlük otomasyonlar (sol alt):** Görev Zamanlayıcı'daki ekip görevleri.
- **Çekirdek ve sohbet (orta):** yazın ya da mikrofon düğmesine basılı tutup konuşun. Cevaplar sesli okunur; mikrofon ya da Esc sözü keser.
- **Onay kuyruğu (sağ üst):** Hive Mind'ın kurduğu plan adım adım gösterilir. `OKUR` ve `EYLEM` etiketleri adımın yetkisini belirtir. **ONAYLA** ya da **VAZGEÇ** seçilir; dosya yazan ya da betik çalıştıran plan her seferinde onay ister.
- **Görevler (sağ alt):** görev geçmişi, `TEKRAR N` ile yeniden deneme.

Plan onay ekranı:

![Plan onay kuyruğu](docs/gorseller/panel-plan.png)

Köprüsüz demo (örnek verilerle, tarayıcıda):

```
panel/arayuz/index.html?demo=1
panel/arayuz/index.html?demo=1&an=plan
```

Ajan Ofisi'ne gömülü kip aynı `panel/arayuz/` dosyalarını kullanır (`panel/hive_kopru.py` ortak köprüdür).

## Testler

```powershell
python -m unittest discover -s testler -v
```

Kapsam: MCP araçları, bağlam/ayna, dağıtım, defter, sohbet ve pano toplama. Delegasyon kalitesi için ayrıca `python betikler/olc.py` kullanılır.

## Klasör yapısı

```
hiveMind/
├── CLAUDE.md                  proje talimatı ve Anayasa
├── README.md
├── ayarlar/
│   ├── emirler.json           iş türleri, alanlar, yetki, bütçe
│   └── ekip_anayasa_eki.md    ekip anayasalarına eklenen bölüm
├── betikler/
│   ├── hive.py                kademeli sohbet
│   ├── araclar_mcp.py         MCP araçları
│   ├── emirler.py             plan doğrulama, sızıntı denetimi
│   ├── defter.py              SQLite defteri
│   ├── yurut.py               plan yürütücü
│   ├── hatalar.py             hata sınıflama
│   ├── dagit.py               şeflere dağıtım
│   ├── baglam.py              veri/ayna oluşturma
│   ├── bellek.py              kalıcı gerçekler
│   ├── otomasyon.py           zamanlanmış görevler
│   ├── pano_topla.py          ortak durum panosu
│   ├── rapor.py, olc.py, sabah_ozeti.py, ortak.py
├── panel/
│   ├── panel.py, hive_kopru.py, hive_paneli.cmd
│   └── arayuz/                index.html, panel.css, panel.js, sprite/
├── istemler/                  sistem istemleri
├── testler/                   birim testleri, delegasyon_seti.json
├── veri/                      Hive Mind'ın yazabildiği tek alan (defter, ayna, olaylar, ses)
└── docs/gorseller/            README görselleri
```

## Tasarım referansı

Arayüz, aşağıdaki camgöbeği HUD stilinden esinlenmiştir.

![Tasarım referansı](docs/gorseller/jarvis-referans.webp)
