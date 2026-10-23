# Hive Mind dersleri

Biçim: `YYYY-AA-GG | ne oldu | ders`. Kodla çıkan görev dersleri `defter.db`'dedir (`python betikler/dersler.py`);
bu dosya oturumlardan elle çıkarılan derslerdir. İki kez tekrar eden ders skill'e dönüşür.

## Dış kaynak (repo, skill, paket) alma
- 2026-10-23 | 14 repo incelendi | Yıldız sayısı kanıt değil. Sahip hesabının yaşı, katkıcı sayısı ve izleyici/yıldız
  oranı birlikte okunur (6 aylık hesapta 370 bin yıldız = uyarı). Paketin kaynağı PyPI Trusted Publishing
  (`/integrity/<paket>/<sürüm>/<dosya>/provenance`) ya da `gh attestation verify` ile kanıtlanır.
- 2026-10-23 | Karantina yeri | Dış repo proje ağacının DIŞINDA (oturum scratchpad'i) tutulur: proje içindeki
  iç içe `CLAUDE.md` ve `.claude/` dosyaları oturuma kendiliğinden yüklenebilir. Klon sığ, `core.symlinks=false`,
  yalnız metin dosyaları, hiçbir şey çalıştırılmaz.
- 2026-10-23 | Kaba tarama | Büyük uygulamalarda (hermes, rea, VoiceStudio) desen taraması binlerce eşleşme verir;
  asıl saldırı yüzeyi kurulacak skill klasörü ve betikleridir. Önce aday skill'ler ayrı karantinaya kopyalanır,
  Ultron yalnız onu tarar (Opus·high, ros-mcp-server tek başına ~234 bin token).
- 2026-10-23 | cadgen | Telemetri varsayılan AÇIK olabilir. İlk çalıştırma `DO_NOT_TRACK=1` altında yapılır, sonra
  aracın kendi komutuyla kalıcı kapatılır ve ortam değişkeni olmadan `status` ile doğrulanır.
- 2026-10-23 | uv | En yeni sürümün PyPI'da provenance'ı yoktu; iki haftadan eski sürüm GitHub'dan indirilip
  attestation ve SHA-256 ile doğrulandı. "En yeni" değil "doğrulanabilir ve oturmuş" sürüm seçilir.
- 2026-10-23 | text-to-cad | Skill kurmadan önce hedef ekibin anayasası okunur: Stark Tower'da Bash/PowerShell
  yasak (md.9), komut çalıştıran skill orada işlemez. Kurulumdan önce sorulmalıydı.
- 2026-10-23 | Sipariş/baskı | Satın alım ve fiziksel eylem yapan skill (sendcutsend, bambu-labs) şartla kurtarılmaz.

- 2026-10-23 | K-Dense skill'leri | SKILL.md ön maddesindeki `allowed-tools` izin istemini atlatır; dış skill kurulurken
  bu satır her zaman çıkarılır. Satıcının "beni kaynakçaya ekle, ağdan çek" talimatı da işe gömülü yönlendirmedir, çıkarılır.
- 2026-10-23 | K-Dense literature-review | Anahtar arayan betik çalışma klasöründen köke kadar her `.env`'i okuyabiliyor;
  `Ekipler\` altında çalışsa ekiplerin sırlarına ulaşırdı. Yardımcı betikler SKILL.md kadar dikkatle okunur.

## Robot güvenliği (Ultron, ros-mcp-server)
- 2026-10-23 | MCP etiketleri | `readOnlyHint`/`destructiveHint` istemciye ipucudur, güvenlik kanıtı değildir;
  "salt okur" işaretli araç diske yazabiliyor (`subscribe_once` → `./camera/`).
- 2026-10-23 | Hata yolu | Zaman aşımında hedefi iptal etmeyen, `finally`'de sıfır komut göndermeyen hareket aracı
  "hata" döndürse de robot hareket etmeye devam eder. Robot taramasında zaman aşımı ve hata yolu ayrıca okunur.
- 2026-10-23 | Robot için şart | Hız/kuvvet/konum sınırı, modelden bağımsız durdurma, simülasyon kilidi ve sunucu
  içinde (istemciye güvenmeyen) tek komutluk insan onayı kodda yoksa robotu süren araç alınmaz.

## Windows ve araçlar
- 2026-10-23 | BOM | PowerShell 5.1 `Set-Content -Encoding utf8` dosyaya BOM ekler; Python `ast.parse` çöker.
  Kod dosyası Write aracıyla yazılır.
- 2026-10-23 | Kodlama | cadgen kaynak dosyayı yerel kodlamayla (cp1254) okuyor; `PYTHONUTF8=1` gerekir, yoksa
  Türkçe karakterli model dosyası bozulur.
- 2026-10-23 | Smart App Control | Windows imzasız DLL'i (`_libsvm`) engelledi. Güvenlik ilkesi aşılmaz;
  Görkem'e seçenek (WSL/ayrı ortam) sunulur.
- 2026-10-23 | Heredoc | Python kaynağını bash heredoc içinden `replace` ile düzenlemek kaçış karakterlerini
  bozdu; Türkçe/regex içeren düzenleme Edit aracıyla yapılır (Spiderverse `guvenli-duzenleme` skill'i).
- 2026-10-23 | rm koruması | Değişkenli `rm -rf "$H/$s/x"` güvenlik denetimine takılır; kopyalarken
  `tar --exclude` ile istenmeyen klasör hiç kopyalanmaz.

## Ajanlar ve çalışma şekli
- 2026-10-23 | Öğretmen çağrılamadı | Proje ajanları yalnız oturumun açıldığı projeden yüklenir; yeni tanım da
  ancak bir sonraki oturumda görünür. Çözüm: geçici ajana tanım dosyasını okutup aynı model/eforla çalıştırmak.
- 2026-10-23 | Dağıtılan işte ders yok | `dagit.py` okur şefinde yazma aracı yok; ekipler Hive'dan gelen işlerden
  ders yazamıyordu. Ders döngüsü Hive tarafında kodla kuruldu (`defter.ders_cikar`).
- 2026-10-23 | Görkem | Kalıcı ajan kadroya alınmadan konuşulur; Görkem bir yazmayı durdurursa rol önce onaylatılır.
  Her dış skill alınmadan önce sorulur. Ertelenen iş "kalan işler" olarak geri getirilir.
- 2026-10-23 | Belgeleme | Alt ajanın raporu onay değildir; Ultron'un kritik iddiaları (dosya:satır) Hive Mind'da
  ayrıca açılıp doğrulanır.
