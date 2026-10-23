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

- 2026-10-23 | superpowers | "Çok token yiyor" şikâyeti using-superpowers + SessionStart hook'u + her cevaptan önce skill
  çağırma kuralından gelir; tek skill yalnız tetiklenince yüklenir. Yöntem (metin) skill'leri kopyalanmaz, kendi
  kurallarımızla Türkçe ve kısa yeniden yazılır (~2,5 bin → ~700 token, yabancı talimat riski yok, MIT kaynak notu).
  Değeri betiğinde olan skill (primer-design, DOE üreteçleri) kopyalanıp kodla ayıklanır ve yasak desen taramasıyla
  sıfır sonuç doğrulanır; sabitlenen sürümün PyPI'da varlığı kontrol edilir.
- 2026-10-23 | Skill adları | Görkem kısa ad ister: `hata-ayikla`, `plan-yaz`, `dogrula`, `elestirel-oku`, `literatur-tara`.

## Robot güvenliği (Ultron, ros-mcp-server)
- 2026-10-23 | MCP etiketleri | `readOnlyHint`/`destructiveHint` istemciye ipucudur, güvenlik kanıtı değildir;
  "salt okur" işaretli araç diske yazabiliyor (`subscribe_once` → `./camera/`).
- 2026-10-23 | Hata yolu | Zaman aşımında hedefi iptal etmeyen, `finally`'de sıfır komut göndermeyen hareket aracı
  "hata" döndürse de robot hareket etmeye devam eder. Robot taramasında zaman aşımı ve hata yolu ayrıca okunur.
- 2026-10-23 | Robot için şart | Hız/kuvvet/konum sınırı, modelden bağımsız durdurma, simülasyon kilidi ve sunucu
  içinde (istemciye güvenmeyen) tek komutluk insan onayı kodda yoksa robotu süren araç alınmaz.

## Panel
- 2026-10-23 | Ultron/Vision görünmedi | Sprite listesine eklemek yetmez: panel yalnız panodaki ekipleri çizer. Yeni bir
  görsel için veri yolu (kanca → olay → pano → köprü → panel) baştan sona kurulur ve ekran görüntüsüyle doğrulanır.
- 2026-10-23 | Paralel ajan | Kartı son olaydan sürmek paralel çalışmada yanlış söner; açık iş sayısı
  (taze "basladi" − "bitti") kullanılır, bayat başlangıç zaman sınırıyla düşer.
- 2026-10-23 | Sahne ve metin | Kartta gösterilen yüz ile "son olay" metnindeki ajan ayrı değişkendir; tek değişken
  "bilinmeyen ajan" hatası üretti. Demo kipinde iki durum da (boşta/çalışıyor) görüntülenir.
- 2026-10-23 | Başsız Edge | `msedge --headless --screenshot` arka planda döner, dosya hemen yoktur:
  `Start-Process -Wait` ve ayrı `--user-data-dir` ile çalıştırılır.
- 2026-10-23 | Kanca ve ajan tipi | SubagentStart kancası ajanı türünden tanır; tanımı okutulmuş general-purpose ajan
  kayda geçmez. Yeni ajan tanımları ve `.claude/settings.json` kancaları ancak yeni oturumda yüklenir.

- 2026-10-23 | Claude Code animasyonu | "Çalışırken bir şey görmek istiyorum" isteği mod ile yapılır: `ui.render` +
  `component: 'Spinner'` motorun "Sauteing…" satırının yerine çizer (`canli-yildiz`, dev-mods). Kare sayacı
  `$.clock.every` ile yalnız ana turda döner, `turn.complete`'te durur, 30 dk üst sınırı var. Mod adı `claude-` ile
  başlayamaz; tip sözleşmesi yalnız tip dışa aktarır; araç kancasına `.catch` konur. tsc kurmak yerine
  `claude plugin validate` + `claude plugin test` (3/3) yeterli oldu. Bedeli: motorun token sayacı satırdan düşer.

## Bağlam ve token
- 2026-10-23 | /context | Oturumun %24'ü (~245 bin token) dosya okumaktan geldi. Bilinen dosyada `offset/limit` ya da
  Grep; büyük dosya (yüzlerce satırlık SKILL.md, betik) baştan sona yalnız güvenlik taramasında okunur, o da Ultron'da.
- 2026-10-23 | Uzun yollu grep | Scratchpad'in mutlak yolunu basan `grep -rn` çıktısı ~10 bin token yaktı (her satır
  aynı 140 karakterlik yol). Önce `cd`, sonra göreli yol; ya da `-l`/`-c`.
- 2026-10-23 | Alt ajan raporları | Ultron'un tam dosya tablosu ana bağlama ~10 bin token taşıdı. Dönüşte özet + RED/ŞARTLI
  satırları istenir; tam tablo ayrı dosyaya (çağıran yazar) gider.

## Ekiplere aktarılacak dersler (Hive Mind ekip dosyasına yazmaz; şef/Görkem taşır)
- **Stark Tower:** Yeni skill'ler `.claude/skills/` altında (text-to-cad, hata-ayikla, plan-yaz, dogrula, bilim
  skill'leri); kaynakları `KAYNAK-*.md`. Betik isteyenler (cad, dfm, primer-design...) md.9 komut yasağı yüzünden
  çalışmaz; şef doğrulama komutunu Görkem'e önerir. CAD model dosyası UTF-8 BOM'suz yazılır, `PYTHONUTF8=1`.
  Robot süren araç için dört şart (sınır, durdurma, simülasyon, insan onayı) kodda yoksa alınmaz.
- **Spiderverse:** `calisiyor-dogrula` ile superpowers `verification-before-completion` birleşik hali Hive'da `dogrula`;
  istenirse Spiderverse'e de taşınabilir. Dış skill'de `allowed-tools` satırı ve satıcı atıf talimatı çıkarılır.
- **Tüm ekipler:** Dış repo/skill Ultron taramasından ve Görkem onayından geçmeden kurulmaz; yıldız sayısı kanıt değil.

## Gün sonu
- 2026-10-23 | Gün kapanışı | Özet `notlar/gunluk/<tarih>.md`'ye, yarım işler hafızadaki `kalan-isler`'e, ekip dersleri
  bu dosyaya "aktarılacak" diye yazılır; ekip klasörüne yalnız Görkem'in açık isteğiyle dokunulur.
- 2026-10-23 | Dev-mods | `~/.claude/dev-mods/<oturum>/` bu oturuma bağlıdır; mod repoda `modlar/` altında yedeklenir,
  yeni oturumda `claude --plugin-dir modlar/canli-yildiz` ile yüklenir.
- 2026-10-23 | Görkem'in örneği | "Animasyon" denince tek satırlık yıldız değil, `example.png` gibi bir sahne
  isteniyordu; görsel istekte önce örnek görsel var mı diye sorulur/aranır. Karakterler ekip temalı (Marvel).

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
