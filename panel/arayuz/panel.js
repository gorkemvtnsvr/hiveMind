// Hive Mind paneli: HUD (saat, sistem durumu, otomasyon çizelgesi), parçacık küresi çekirdeği, adımlı onay kartı,
// görev defteri, ölçüm, sohbet akışı, bas-konuş ve sesli cevap.
// Mantıksal durum köprüden gelir gelmez değişir; çekirdek animasyonu yalnızca süstür.
"use strict";

const PARAM = new URLSearchParams(location.search);
const DEMO = PARAM.get("demo") === "1";
// Gömülü kip: Ajan Ofisi'nin ana paneli (iframe). Köprü çağrıları ve gezinme üst pencereye postMessage ile gider;
// aynı dosyalar bağımsız Hive Mind penceresinde (panel.py) de çalışır (TEK KAYNAK). Ajan Ofisi yalnız aşağıdaki
// çağrıları aktarır ve onayla/vazgec'e argüman geçmez: kart orada her zaman en yeni bekleyen planı onaylar.
const GOMULU = PARAM.get("gomulu") === "1" && window.parent !== window;
if (GOMULU) document.body.classList.add("gomulu");
const GOMULU_CAGRILAR = ["kapi_durum", "kapi_ac", "pano", "gonder", "onayla", "vazgec", "yeni", "akis",
  "ses_durum", "ses_basla", "ses_bitir", "ses_iptal", "seslendir"];
const GOMULU_ZAMAN_ASIMI = 130000;   // ms: ses_bitir birkaç saniye sürer; köprü düşerse arayüz takılı kalmasın
const bekleyenCagrilar = new Map();
let cagriNo = 0;
let sahneler = new Set();            // Ajan Ofisi'nde sahnesi olan ekipler (üst pencere bildirir)
const HAREKET_AZ = matchMedia("(prefers-reduced-motion: reduce)").matches;
const PANO_ARALIK = 30000;        // ms: pano 30 sn'de bir (0 token)
const DALGA_SURESI = 1800;        // ms: cevap gelince çekirdekte yayılan dalga
const BASILI_TUT = 450;           // ms: bundan uzun basılırsa bas-konuş (bırakınca biter), kısaysa tıkla-başlat/tıkla-bitir
const MIK_IPUCU = "Basılı tut ya da tıkla, bitince bırak ya da tekrar tıkla · Ctrl+Boşluk · Esc iptal";

// Ekip renkleri (Ajan Ofisi'ndeki ip renkleri) ve rozetler
const EKIP_RENK = { orumcek: "#ff5d73", demir: "#5ee9ff", mansion: "#b98cff", web: "#3fe0a0", hive: "#f5c451" };
const EKIP_KISA = { orumcek: "Spider", demir: "Stark", mansion: "Mansion", web: "Web", hive: "Hive" };
const AJAN_ADI = {
  orumcek: { "sef": "Şef", "posta-eleyici": "Posta Eleyici", "posta-analist": "Posta Analist",
    "arastirma-izci": "Araştırma İzci", "sosyal-izci": "Sosyal İzci", "tasarruf-denetcisi": "Tasarruf Denetçisi",
    "test-muhendisi": "Test Mühendisi", "kalite-kontrolcu": "Kalite Kontrolcü", "ogretmen": "Öğretmen",
    "arayuz-tasarimcisi": "Arayüz Tasarımcısı", "temizlikci": "Temizlikçi" },
  demir: { "sef": "Atölye Şefi", "proje-izci": "Proje İzci", "arastirmaci": "Araştırmacı",
    "mekanik-donanim": "Mekanik", "elektronik": "Elektronik", "yazilim-yz": "Yazılım & YZ",
    "seytanin-avukati": "Şeytanın Avukatı", "proje-mimari": "Proje Mimarı" },
  mansion: { "sef": "Profesör", "analist": "Jean", "trend-izci": "Storm", "yazar": "Mystique",
    "gorsel-yonetmen": "Gambit", "video-senarist": "Deadpool", "yayin-planlayici": "Nightcrawler",
    "elestirmen": "Wolverine" },
  hive: { "ultron": "Ultron", "vision": "Vision" },
};
// Ekibin olayı yokken satırda duran yüz(ler); verilmezse şef
const BOSTA_YUZ = { mansion: ["video-senarist", "elestirmen"], hive: ["ultron", "vision"] };   // Deadpool + Wolverine
// Hive Mind'ın kendi ajanları (ekip değil, panoda yok): dış kaynak kapısı. Kart koddan çizilir, ofis sahnesi yok.
const HIVE_KART = { anahtar: "hive", ad: "Hive Mind", durum: "bosta", bugun_olay: 0, son_olay: null,
  not: "Ultron & Vision · dış skill kapısı" };
const ROZET = { mansion: { "sef": "PX", "analist": "JG", "trend-izci": "ST", "yazar": "MY", "gorsel-yonetmen": "GA",
  "video-senarist": "DP", "yayin-planlayici": "NC", "elestirmen": "WO" } };
const OLAY_ADI = { basladi: "başladı", bitti: "bitirdi", hata: "hata verdi", panel_dusunuyor: "panelde düşünüyor",
  panel_cevapladi: "panelde cevapladı", panel_acildi: "panel açıldı", toplantida: "toplantıda",
  toplanti_basladi: "toplantı başladı", toplanti_bitti: "toplantı bitti", zirh_giydi: "zırh giydi",
  yonlendirdi: "yönlendirdi", dinliyor: "dinliyor" };
const DURUM_ADI = { calisiyor: "Çalışıyor", bosta: "Hazır", sessiz: "Sessiz", olay_yok: "Olay yok" };
const FAZ_ADI = { kilitli: "Kilitli", bosta: "Hat açık", dinliyor: "Dinliyor", yaziya: "Yazıya döküyor",
  dusunuyor: "Düşünüyor", konusuyor: "Konuşuyor" };
const FAZ_ALT = { kilitli: "Parolayla aç", bosta: "Yaz ya da mikrofona bas", dinliyor: "Bırakınca gönderilir",
  yaziya: "Yerel Whisper", dusunuyor: "Opus · araçlar · defter", konusuyor: "Esc ile sustur" };
const GOREV_ADI = { onay_bekliyor: "onay bekliyor", gonderildi: "sırada", calisiyor: "çalışıyor", tamam: "tamam",
  hata: "hata", iptal: "iptal", bilgi_gerekli: "bilgi gerekli" };
// Zamanlayıcıdaki ASCII görev adlarının okunur hali
const OTOMASYON_ADI = { "Sabah rutini": "Sabah rutini · brifing", "Sabah rutini kontrol": "Rutin kontrolü",
  "Aksam rutini": "Akşam rutini", "Ekip toplantisi": "Ekip toplantısı", "Sabah ozeti": "Hive sabah özeti" };

const $ = id => document.getElementById(id);
const el = (etiket, sinif, metin) => {
  const e = document.createElement(etiket);
  if (sinif) e.className = sinif;
  if (metin !== undefined) e.textContent = metin;
  return e;
};
const saatSimdi = () => new Date().toTimeString().slice(0, 5);
// Büyük harf: İngilizce adlar (ekip adları, Hive Mind) İngilizce kurala göre ("X MANSION"), geri kalanı Türkçe
// ("ŞEFİ"). CSS text-transform lang="tr" altında her "i"yi "İ" yapar; bu yüzden etiketler burada büyütülür.
const INGILIZCE_ADLAR = ["Hive Mind", "Spiderverse", "Stark Tower", "X Mansion"];
function buyukHarf(metin) {
  const adlar = [...new Set([...INGILIZCE_ADLAR, ...Object.values(ekipAdlari)])].filter(a => !/[çğıöşüİ]/i.test(a));
  if (!adlar.length) return String(metin).toLocaleUpperCase("tr");
  const desen = new RegExp(`(${adlar.map(a => a.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "g");
  return String(metin).split(desen).map((p, i) => (i % 2 ? p.toLocaleUpperCase("en") : p.toLocaleUpperCase("tr"))).join("");
}
const ekipKisa = e => EKIP_KISA[e] || e;

// ---------------------------------------------------------------- köprü
let api = null;
function kopruBekle() {
  if (DEMO && !window.pywebview) return Promise.resolve(demoKopru());
  if (GOMULU) return Promise.resolve(gomuluKopru());
  return new Promise(coz => {
    const dene = () => {   // pywebview api nesnesini önce boş kurar, işlevleri sonra ekler
      const a = window.pywebview && window.pywebview.api;
      if (a && typeof a.kapi_durum === "function" && typeof a.akis === "function") { coz(a); return true; }
      return false;
    };
    if (dene()) return;
    window.addEventListener("pywebviewready", dene);
    const zamanlayici = setInterval(() => { if (dene()) clearInterval(zamanlayici); }, 100);
  });
}
async function cagir(ad, ...arg) {
  try { return (await api[ad](...arg)) || {}; } catch (_) { return { hata: "Köprü cevap vermedi." }; }
}

// ---------------------------------------------------------------- saat (üst şerit)
let sonSaniye = -1;
function saatGuncelle() {
  const d = new Date();
  if (d.getSeconds() !== sonSaniye) {
    sonSaniye = d.getSeconds();
    $("saatAna").textContent = d.toTimeString().slice(0, 8);
  }
  if (!HAREKET_AZ) $("saatSn").textContent = "." + String(Math.floor(d.getMilliseconds() / 10)).padStart(2, "0");
}

// ---------------------------------------------------------------- durum bayrakları → faz
// Faz bayraklardan hesaplanır; bayrak değişince faz o an değişir (animasyonu beklemez).
let kilitli = true;
let isVar = null;                 // köprüdeki iş: "mesaj" | "onay" | null
let dalgaBitis = 0;               // konuşma dalgası (sesli cevap kapalıyken de cevap bir an "konuşur")
let faz = "";
let fazSureMetni = "";
const mik = { durum: "yukleniyor", t0: 0, durdurIstegi: false };
const konusma = { acik: true, ses: null, suruyor: false, nesil: 0 };

function fazHesapla() {
  if (kilitli) return "kilitli";
  if (mik.durum === "kayit" || mik.durum === "baslatiyor") return "dinliyor";
  if (mik.durum === "yaziya") return "yaziya";
  if (isVar) return "dusunuyor";
  if (konusma.suruyor || performance.now() < dalgaBitis) return "konusuyor";
  return "bosta";
}
function fazGuncelle() {
  const yeni = fazHesapla();
  if (yeni !== faz) {
    faz = yeni;
    document.body.dataset.faz = yeni;
    $("fazAd").textContent = FAZ_ADI[yeni];
    $("fazAlt").textContent = yeni === "dusunuyor" && isVar === "onay" ? "Şef çalışıyor · plan yürütülüyor" : FAZ_ALT[yeni];
    if (HAREKET_AZ) ciz(performance.now());
  }
  const sure = faz === "dusunuyor" || faz === "dinliyor" ? fazSureMetni : "";
  if ($("fazSure").textContent !== sure) $("fazSure").textContent = sure;
}
function dalgaBaslat() {
  dalgaBitis = performance.now() + DALGA_SURESI;
  if (!HAREKET_AZ) [0, 260, 520].forEach(g => dalgalar.push(performance.now() + g));
  else setTimeout(fazGuncelle, DALGA_SURESI + 20);
  fazGuncelle();
}

// ---------------------------------------------------------------- çekirdek (canvas): parçacık küresi
// Küre içinde hacme yayılmış noktalar Y ekseninde döner, derinliğe göre parlar. Ortada ışık çekirdeği; çevrede
// çentikli halka, iki yay ve ince dış çember. Düşünürken dönüş hızlanır, yaylar koşar; dinlerken mikrofon seviyesiyle,
// konuşurken kelime sınırlarıyla nabız atar; cevap gelince dalga yayılır. Kilitliyken soluk ve neredeyse durgun.
const tuval = $("cekirdek");
const c = tuval.getContext("2d");
const dalgalar = [];
const NOKTA_SAYISI = 640;
const noktalar = (() => {
  const altin = Math.PI * (3 - Math.sqrt(5));
  let tohum = 7;
  const rnd = () => (tohum = (tohum * 16807) % 2147483647) / 2147483647;
  return Array.from({ length: NOKTA_SAYISI }, (_, i) => {
    const y = 1 - (i / (NOKTA_SAYISI - 1)) * 2, r = Math.sqrt(1 - y * y), a = altin * i;
    const derin = 0.28 + 0.72 * Math.cbrt(rnd());          // hacim: içe doğru seyrek
    return { x: Math.cos(a) * r * derin, y: y * derin, z: Math.sin(a) * r * derin, faz: rnd() * 6.28, boy: 0.6 + rnd() * 1.2 };
  });
})();
let olcu = { g: 0, y: 0, o: 1 };
let enerji = 0.3;                 // düşünürken yükselir, yumuşak geçiş
let seviye = 0, seviyeHedef = 0;  // mikrofonun gerçek ses seviyesi (Python akımı, 0..1)
let nabiz = 0;                    // konuşurken kelime sınırlarında 1'e sıçrar, söner
let donusAci = 0, yayAci = 0;

function boyutla() {
  const r = tuval.getBoundingClientRect(), o = window.devicePixelRatio || 1;
  olcu = { g: r.width, y: r.height, o };
  tuval.width = Math.round(r.width * o); tuval.height = Math.round(r.height * o);
  if (HAREKET_AZ) ciz(performance.now());
}
new ResizeObserver(boyutla).observe(tuval);

let sonKare = 0;
function ciz(simdi) {
  const { g, y, o } = olcu;
  if (!g) return;
  const dt = Math.min(0.1, (simdi - (sonKare || simdi)) / 1000);
  sonKare = simdi;
  c.setTransform(o, 0, 0, o, 0, 0);
  c.clearRect(0, 0, g, y);
  const t = simdi / 1000;
  const cx = g / 2, cy = y / 2 - 22, R = Math.min(g * 0.5, y) * 0.32;
  const kilit = faz === "kilitli";
  const dusunuyor = faz === "dusunuyor" || faz === "yaziya";
  const dinliyor = faz === "dinliyor";
  const konusuyor = faz === "konusuyor";

  seviye += (seviyeHedef - seviye) * (seviyeHedef > seviye ? 0.35 : 0.08);
  nabiz *= Math.exp(-dt * 5);
  if (piper.analiz && !piper.ses?.paused) nabiz = Math.max(nabiz, piperSeviye());   // Piper: gerçek ses seviyesi
  const hece = konusma.suruyor && !piper.ses && !HAREKET_AZ ? 0.18 * (0.5 + 0.5 * Math.sin(t * 13)) * (0.5 + 0.5 * Math.sin(t * 3.1)) : 0;
  const ses = dinliyor ? seviye : konusuyor ? Math.min(1, nabiz + hece) : 0;
  const hedef = dusunuyor ? 1 : konusuyor ? 0.65 : dinliyor ? 0.45 + 0.5 * seviye : kilit ? 0.05 : 0.3;
  enerji += (hedef - enerji) * (HAREKET_AZ ? 1 : 0.05);
  const periyot = dusunuyor ? 1.1 : 5;
  const nefes = HAREKET_AZ ? 0.6 : 0.5 + 0.5 * Math.sin(2 * Math.PI * t / periyot);
  const renk = kilit ? "110,135,145" : "94,233,255";
  const acik = kilit ? "150,165,172" : "196,247,255";
  if (!HAREKET_AZ) {
    donusAci += dt * (dusunuyor ? 1.1 : kilit ? 0.03 : 0.16 + 0.6 * ses);
    yayAci += dt * (dusunuyor ? 1.6 : 0.12);
  }

  // arka ışıma
  const isik = c.createRadialGradient(cx, cy, 0, cx, cy, R * 2.4);
  isik.addColorStop(0, `rgba(${renk},${0.06 + 0.1 * enerji + 0.05 * nefes + 0.1 * ses})`);
  isik.addColorStop(1, `rgba(${renk},0)`);
  c.fillStyle = isik; c.fillRect(0, 0, g, y);

  // ince dış çember ve alt yansıma yayı
  c.strokeStyle = `rgba(${renk},${0.1 + 0.05 * enerji})`; c.lineWidth = 1;
  c.beginPath(); c.arc(cx, cy, R * 1.72, 0, Math.PI * 2); c.stroke();
  c.strokeStyle = `rgba(${renk},${0.16 + 0.1 * enerji})`; c.lineWidth = 3;
  c.beginPath(); c.arc(cx, cy, R * 1.72, Math.PI * 0.62, Math.PI * 0.88); c.stroke();

  // çentikli halka: 120 çentik, iki boşluklu; ses gelince uzar
  c.save(); c.translate(cx, cy); c.rotate(HAREKET_AZ ? 0 : -donusAci * 0.25);
  for (let i = 0; i < 120; i++) {
    const u = i / 120;
    if ((u > 0.30 && u < 0.36) || (u > 0.78 && u < 0.82)) continue;
    const a = u * Math.PI * 2, uzun = i % 10 === 0;
    const titresim = ses ? ses * (0.5 + 0.5 * Math.sin(i * 1.3 + t * 10)) : 0;
    const r1 = R * 1.3, r2 = R * ((uzun ? 1.38 : 1.34) + 0.1 * titresim);
    c.strokeStyle = `rgba(${renk},${(uzun ? 0.55 : 0.28) + 0.4 * titresim})`;
    c.lineWidth = uzun ? 1.6 : 1;
    c.beginPath(); c.moveTo(r1 * Math.cos(a), r1 * Math.sin(a)); c.lineTo(r2 * Math.cos(a), r2 * Math.sin(a)); c.stroke();
  }
  c.restore();

  // iki yay: zıt yönde döner; düşünürken hızlanır ve parlar
  for (const [yaricap, bas, boy, yon] of [[1.5, 0, 0.9, 1], [1.5, Math.PI, 0.55, 1], [1.18, 0.4, 1.4, -1]]) {
    const a0 = bas + yon * yayAci;
    c.strokeStyle = `rgba(${renk},${0.18 + 0.4 * enerji})`; c.lineWidth = dusunuyor ? 2 : 1.2;
    c.beginPath(); c.arc(cx, cy, R * yaricap, a0, a0 + boy); c.stroke();
  }

  // parçacık küresi
  const cosA = Math.cos(donusAci), sinA = Math.sin(donusAci), egim = 0.32, cosE = Math.cos(egim), sinE = Math.sin(egim);
  const genlik = HAREKET_AZ ? 0 : (dusunuyor ? 0.05 : 0.02) + 0.22 * ses;
  const olcek = R * (0.96 + 0.04 * nefes + 0.12 * ses);
  for (const p of noktalar) {
    const sal = 1 + genlik * Math.sin(t * 2.2 + p.faz);
    let x = p.x * cosA + p.z * sinA, z = -p.x * sinA + p.z * cosA, yy = p.y;
    const y2 = yy * cosE - z * sinE; z = yy * sinE + z * cosE;
    const derinlik = (z + 1) / 2;   // 0 arka, 1 ön
    const px = cx + x * olcek * sal, py = cy + y2 * olcek * sal;
    const alfa = kilit ? 0.12 + 0.2 * derinlik : 0.3 + 0.7 * derinlik * (0.6 + 0.4 * enerji);
    const boy = p.boy * (0.9 + 1.2 * derinlik);
    c.fillStyle = `rgba(${derinlik > 0.82 ? acik : renk},${alfa})`;
    c.fillRect(px - boy / 2, py - boy / 2, boy, boy);
  }

  // ışık çekirdeği
  const cr = R * (0.2 + 0.05 * nefes + 0.12 * ses + 0.05 * enerji);
  const parilti = c.createRadialGradient(cx, cy, 0, cx, cy, cr * 2.6);
  parilti.addColorStop(0, `rgba(240,253,255,${kilit ? 0.18 : 0.95})`);
  parilti.addColorStop(0.25, `rgba(${acik},${kilit ? 0.12 : 0.6 + 0.3 * ses})`);
  parilti.addColorStop(1, `rgba(${renk},0)`);
  c.fillStyle = parilti; c.beginPath(); c.arc(cx, cy, cr * 2.6, 0, Math.PI * 2); c.fill();

  // konuşma dalgaları: çekirdekten yayılan çemberler
  for (let i = dalgalar.length - 1; i >= 0; i--) {
    const p = (simdi - dalgalar[i]) / 1400;
    if (p >= 1) { dalgalar.splice(i, 1); continue; }
    if (p < 0) continue;
    c.strokeStyle = `rgba(${acik},${(1 - p) * 0.6})`; c.lineWidth = 2 * (1 - p) + 0.5;
    c.beginPath(); c.arc(cx, cy, R * (0.3 + 1.4 * p), 0, Math.PI * 2); c.stroke();
  }
}

let sonCizim = 0;
function dongu(simdi) {
  fazGuncelle();
  saatGuncelle();
  // beklerken ve kilitliyken ~30 kare/sn yeter (işlemciyi yormasın); sesli ve düşünürken tam hız
  const sakin = (faz === "bosta" || faz === "kilitli") && !dalgalar.length;
  if (!sakin || simdi - sonCizim > 32) { ciz(simdi); sonCizim = simdi; }
  requestAnimationFrame(dongu);
}

// ---------------------------------------------------------------- ekip satırları (sistem durumu)
let spriteListe = {};
const kareler = {};            // "ekip/ajan" → [url...]
const kartlar = {};            // anahtar → { kok, sahne, ajan, calisiyor, zamanlayici }

function spriteYukle() {
  spriteListe = window.SPRITE_LISTE && typeof window.SPRITE_LISTE === "object" ? window.SPRITE_LISTE : {};
}
function ajanKareleri(ekip, ajan) {
  const anahtar = `${ekip}/${ajan}`;
  if (!(anahtar in kareler)) {
    const n = (spriteListe[ekip] || {})[ajan] || 0;
    kareler[anahtar] = Array.from({ length: n }, (_, i) => `sprite/${ekip}/${ajan}/${i}.png`);
    kareler[anahtar].forEach(u => { new Image().src = u; });   // önceden yükle: kare değişiminde titreme olmasın
  }
  return kareler[anahtar];
}
function rozetYazisi(ekip, ajan) {
  const r = (ROZET[ekip] || {})[ajan];
  if (r) return r;
  const parca = String(ajan).split("-").filter(Boolean);
  return (parca.length > 1 ? parca[0][0] + parca[1][0] : String(ajan).slice(0, 2)).toUpperCase();
}
const ajanAdi = (ekip, ajan) => (AJAN_ADI[ekip] || {})[ajan] || ajan;
function bugunISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function kartCiz(e, tiklanir = true) {
  let k = kartlar[e.anahtar];
  if (!k) {
    const kok = el("article", "ekip");
    kok.style.setProperty("--vurgu", EKIP_RENK[e.anahtar] || "var(--camgobegi)");
    const sahne = el("div", "ekip-sahne");
    const bilgi = el("div", "ekip-bilgi");
    bilgi.append(el("h3"), el("p", "son"));
    kok.append(sahne, bilgi, el("div", "durum"));
    if (GOMULU && tiklanir) {   // Ajan Ofisi: satır o ekibin ofis sahnesini açar
      kok.dataset.anahtar = e.anahtar;
      kok.addEventListener("click", () => sahneAc(e.anahtar));
      kok.addEventListener("keydown", o => {
        if ((o.key === "Enter" || o.key === " ") && !o.repeat) { o.preventDefault(); sahneAc(e.anahtar); }
      });
    }
    $("ekipler").append(kok);
    k = kartlar[e.anahtar] = { kok, sahne, ajan: undefined, calisiyor: null, zamanlayici: null };
  }
  const son = e.son_olay;
  const sonAjan = son && son.ajan && son.ajan !== "?" ? son.ajan : null;
  const ajan = "sahne_ajan" in e ? e.sahne_ajan : sonAjan;   // sahnede duran; metin her zaman son olayın ajanı
  const calisiyor = e.durum === "calisiyor";
  k.kok.dataset.durum = e.durum;
  k.kok.querySelector("h3").replaceChildren(el("i", "nokta"), document.createTextNode(e.ad));
  k.kok.querySelector(".durum").replaceChildren(document.createTextNode(DURUM_ADI[e.durum]),
    el("b", "", String(e.bugun_olay)));
  k.kok.querySelector(".durum").title = `Bugün ${e.bugun_olay} olay`;
  const sonP = k.kok.querySelector(".son");
  if (son) {
    const saat = son.zaman ? (son.zaman.slice(0, 10) === bugunISO() ? son.zaman.slice(11, 16)
      : son.zaman.slice(8, 10) + "." + son.zaman.slice(5, 7)) : "-";
    // pano şemaya uymayan adı "?" yapar (ör. alt çizgili olaylar): o zaman yalnız ajan ve saat
    const olay = son.olay && son.olay !== "?" ? OLAY_ADI[son.olay] || String(son.olay).replace(/[_-]/g, " ") : "";
    sonP.textContent = `${saat} · ${sonAjan ? ajanAdi(e.anahtar, sonAjan) : "bilinmeyen ajan"}${olay ? " " + olay : ""}`;
  } else sonP.textContent = e.not || "henüz olay yok";
  k.kok.setAttribute("aria-label", `${e.ad}: ${DURUM_ADI[e.durum]}, bugün ${e.bugun_olay} olay`
    + (GOMULU && tiklanir && sahneler.has(e.anahtar) ? ". Ofis sahnesini aç." : ""));
  if (GOMULU && tiklanir) kartGezinmesi(k.kok, e.anahtar);

  // sahne: yalnız son olayın ajanı; çalışıyorsa kareler döner
  if (k.ajan === ajan && k.calisiyor === calisiyor) return;
  clearInterval(k.zamanlayici); k.zamanlayici = null;
  k.ajan = ajan; k.calisiyor = calisiyor;
  // olay yoksa (ya da ajanı bilinmiyorsa) ekibin boşta yüzü durur: X için Deadpool ve Wolverine (Görkem 2026-10-22)
  if (!ajan) {
    const yuzler = (BOSTA_YUZ[e.anahtar] || ["sef"]).filter(a => ajanKareleri(e.anahtar, a).length);
    k.sahne.classList.toggle("ikili", yuzler.length > 1);
    k.sahne.replaceChildren(...(yuzler.length ? yuzler.map(a => {
      const img = el("img", "ajan"); img.alt = ajanAdi(e.anahtar, a); img.src = ajanKareleri(e.anahtar, a)[0]; return img;
    }) : [el("span", "bos-sahne", "—")]));
    return;
  }
  k.sahne.classList.remove("ikili");
  const gosterilen = ajan;
  const liste = ajanKareleri(e.anahtar, gosterilen);
  if (liste.length) {
    const img = el("img", "ajan");
    img.alt = ajanAdi(e.anahtar, gosterilen);
    img.src = liste[0];
    k.sahne.replaceChildren(img);
    if (calisiyor && !HAREKET_AZ && liste.length > 1) {
      let i = 0;
      k.zamanlayici = setInterval(() => { i = (i + 1) % liste.length; img.src = liste[i]; }, 150);
    }
  } else {
    const r = el("div", "rozet", rozetYazisi(e.anahtar, gosterilen));
    r.title = ajanAdi(e.anahtar, gosterilen);
    k.sahne.replaceChildren(r);
  }
}

function olcekYaz(id, deger, toplam) {
  $(id.replace("Cubuk", "Sayi")).textContent = toplam ? `${deger}/${toplam}` : String(deger);
  $(id).style.width = `${toplam ? Math.round(100 * deger / toplam) : Math.min(100, deger * 25)}%`;
}

// ---------------------------------------------------------------- günlük otomasyonlar (Görev Zamanlayıcı)
function otomasyonCiz(liste) {
  const ol = $("otomasyonlar");
  if (!Array.isArray(liste)) return;
  if (!liste.length) { ol.replaceChildren(el("li", "bos-satir", "Zamanlanmış ekip görevi bulunamadı.")); return; }
  const simdi = new Date().toTimeString().slice(0, 5);
  const siradaki = liste.find(g => g.durum === "bekliyor" && g.saat >= simdi) || null;
  ol.replaceChildren(...liste.map(g => {
    const li = el("li");
    li.dataset.durum = g.durum;
    if (g.basarili === false) li.dataset.basarili = "false";
    if (g === siradaki) li.classList.add("siradaki");
    const zaman = el("time", "", g.saat);
    if (g.sonraki) zaman.dateTime = g.sonraki;
    li.title = g.son ? `Son çalışma: ${g.son.replace("T", " ").slice(0, 16)}${g.basarili === false ? " · hata" : ""}` : "";
    li.append(zaman, el("span", "ad", OTOMASYON_ADI[g.ad] || g.ad), el("span", "sahip", ekipKisa(g.ekip)));
    return li;
  }));
}

// ---------------------------------------------------------------- görev defteri
// Eylem düğmeleri sohbet komutu gönderir ("onayla N", "iptal N", "tekrar N"): kod işler, token harcamaz ve
// Ajan Ofisi'nin sabit çağrı listesinde de çalışır.
let gorevAnahtar = "";
function gorevlerCiz(liste) {
  const ol = $("gorevler");
  if (!Array.isArray(liste)) return;
  const anahtar = JSON.stringify(liste) + (isVar || "");
  if (anahtar === gorevAnahtar) return;
  gorevAnahtar = anahtar;
  if (!liste.length) {
    ol.replaceChildren(el("li", "bos-satir", "Henüz plan yok. Hive Mind bir ekibe iş önerdiğinde burada izlenir."));
    return;
  }
  ol.replaceChildren(...liste.map(p => {
    const li = el("li", "gorev");
    const ust = el("div", "ust-satir");
    ust.append(el("b", "", `#${p.id}`), el("span", "ozet", p.ozet), el("span", "", p.tarih === bugunISO() ? p.zaman : p.tarih.slice(5)));
    const cipler = el("div", "cipler");
    for (const a of p.adimlar) {
      const cip = el("span", "cip", `${ekipKisa(a.ekip)} · ${a.is_turu}`);
      cip.dataset.durum = a.durum;
      cip.title = `Görev ${a.id} · ${GOREV_ADI[a.durum] || a.durum}${a.ozet ? "\n" + a.ozet : ""}`;
      cipler.append(cip);
    }
    li.append(ust, cipler);
    const eylemler = el("div", "eylemler");
    const komut = (yazi, metinKomut, sinif = "") => {
      const b = el("button", `dugme kucuk ${sinif}`, yazi);
      b.type = "button"; b.disabled = !!isVar;
      b.addEventListener("click", () => komutGonder(metinKomut));
      eylemler.append(b);
    };
    if (p.durum === "onay_bekliyor") { komut("Onayla", `onayla ${p.id}`, "bal"); komut("İptal", `iptal ${p.id}`); }
    for (const a of p.adimlar) if (a.durum === "hata") komut(`Tekrar ${a.id}`, `tekrar ${a.id}`);
    for (const a of p.adimlar) if (a.durum === "bilgi_gerekli") {
      const b = el("button", "dugme kucuk bal", `Bilgi ver ${a.id}`);
      b.type = "button"; b.disabled = !!isVar;
      b.addEventListener("click", () => { metin.value = `bilgi ${a.id}: `; boyAyarla(); metin.focus(); });
      eylemler.append(b);
    }
    if (eylemler.children.length) li.append(eylemler);
    return li;
  }));
}
async function komutGonder(yazi) {
  if ($("gonder").disabled) return hataGoster("Hive Mind şu an meşgul.");
  sus();
  const s = await cagir("gonder", yazi);
  if (s.hata) return hataGoster(s.hata);
  isVar = "mesaj"; fazSureMetni = "0 sn"; fazGuncelle();
  yokla();
}

const ekipAdlari = {};
let sonPano = null;
async function panoYenile() {
  const p = await cagir("pano");
  const saat = $("panoSaat");
  if (p.kilitli) return;
  if (p.hata || !Array.isArray(p.ekipler)) { saat.textContent = p.hata || "Pano okunamadı"; saat.classList.add("hata"); return; }
  sonPano = p;
  saat.classList.remove("hata");
  saat.textContent = p.zaman;
  p.ekipler.forEach(e => { ekipAdlari[e.anahtar] = e.ad; kartCiz(e); });
  // ekip sayısına ve çubuklara girmez; boştayken iki yüz, çalışırken çalışan ajan (paralelde ilki) döner
  const h = p.hive || {};
  kartCiz({ ...HIVE_KART, ...h, sahne_ajan: h.durum === "calisiyor" ? (h.calisan || [])[0] || null : null }, false);
  const aktif = p.ekipler.filter(e => e.durum === "calisiyor" || e.durum === "bosta").length;
  olcekYaz("ekipCubuk", aktif, p.ekipler.length);
  olcekYaz("calisanCubuk", p.ekipler.filter(e => e.durum === "calisiyor").length, p.ekipler.length);
  const bekleyen = (p.gorevler || []).filter(g => g.durum === "onay_bekliyor").length;
  olcekYaz("bekleyenCubuk", bekleyen, 0);
  $("canliYazi").textContent = aktif === p.ekipler.length ? "Canlı" : "Kısmi";
  otomasyonCiz(p.otomasyonlar);
  gorevlerCiz(p.gorevler);
}

// ---------------------------------------------------------------- onay kartı (en yeni bekleyen plan)
function alanMetni(alanlar) {
  const parca = Object.entries(alanlar || {}).filter(([, v]) => v !== "" && v != null);
  if (!parca.length) return [document.createTextNode("ek alan yok")];
  if (parca.length === 1 && ["istek", "konu", "soru"].includes(parca[0][0])) return [document.createTextNode(String(parca[0][1]))];
  return parca.flatMap(([k, v], i) => [...(i ? [document.createTextNode(" · ")] : []), el("i", "", k + " "), document.createTextNode(String(v))]);
}
let oneriAnahtar = null;
function oneriCiz(oneri, is, sure) {
  const kap = $("oneriler");
  const sayi = oneri && oneri.bekleyen_sayisi > 1 ? oneri.bekleyen_sayisi : 0;
  $("kuyrukSayi").hidden = !sayi;
  $("kuyrukSayi").textContent = sayi ? `${sayi} bekliyor` : "";
  const anahtar = oneri ? `${oneri.id}|${oneri.istek}|${is || ""}` : `bos|${is === "onay"}`;
  if (anahtar === oneriAnahtar) {
    const not = kap.querySelector(".not");
    if (not && oneri && is === "onay") not.textContent = `Plan yürütülüyor · ${sure} sn`;
    return;
  }
  oneriAnahtar = anahtar;
  if (!oneri) {
    const bos = el("div", "oneri-bos");
    bos.append(el("b", "", "Bekleyen onay yok."),
      document.createTextNode("Hive Mind bir ekibe iş vermek isterse plan burada durur. Sen onaylamadan hiçbir şef çalışmaz."));
    kap.replaceChildren(bos);
    return;
  }
  const kart = el("article", "oneri" + (is === "onay" ? " calisiyor" : "") + (oneri.eylem ? " eylem" : ""));
  const h = el("h3");
  const baslik = oneri.tur === "sef" ? `${oneri.ekip_ad} şefine soru` : oneri.tur === "arastir" ? "Web araştırması" : oneri.ozet;
  h.append(el("span", "no", `#${oneri.id ?? ""}`), document.createTextNode(baslik));
  const adimlar = el("ol", "adimlar");
  for (const a of oneri.adimlar || []) {
    const li = el("li");
    li.style.setProperty("--vurgu-ekip", EKIP_RENK[a.ekip] || "var(--camgobegi-acik)");
    const b = el("div", "baslik");
    b.append(el("b", "", a.ekip_ad || a.ekip), document.createTextNode(a.is_turu),
      el("span", `yetki ${a.yetki}`, a.yetki === "eylem" ? "eylem" : "okur"));
    if (a.bagimli && a.bagimli.length) b.append(el("span", "bag", `← ${a.bagimli.join(", ")}`));
    const al = el("div", "alanlar"); al.append(...alanMetni(a.alanlar));
    li.append(b, al);
    adimlar.append(li);
  }
  const dugmeler = el("div", "dugmeler");
  const onay = el("button", "dugme bal", "Onayla"), vaz = el("button", "dugme", "Vazgeç");
  onay.type = vaz.type = "button";
  onay.disabled = vaz.disabled = !!is;
  // Bağımsız pencerede plan kimliği gönderilir; Ajan Ofisi argüman aktarmaz (orada kart = en yeni bekleyen)
  const arg = GOMULU ? [] : [oneri.id];
  onay.addEventListener("click", async () => {
    onay.disabled = vaz.disabled = true;
    sus();
    const s = await cagir("onayla", ...arg);
    if (s.hata) hataGoster(s.hata); else { isVar = "onay"; fazGuncelle(); }   // mantıksal durum hemen
    yokla();
  });
  vaz.addEventListener("click", async () => {
    onay.disabled = vaz.disabled = true;
    const s = await cagir("vazgec", ...arg);
    if (s.hata) hataGoster(s.hata);
    yokla(); panoYenile();
  });
  dugmeler.append(onay, vaz);
  const not = is === "onay" ? `Plan yürütülüyor · ${sure} sn`
    : is ? "Hive Mind meşgul; bitince onaylayabilirsin."
      : oneri.eylem ? "Bu plan dosya yazar ya da betik çalıştırır. Onay kimliği kodla basılır."
        : "Salt okur. \"hep evet " + (oneri.id ?? "N") + "\" yazarsan bu tür işler bir daha sorulmaz.";
  kart.append(el("p", "etiket", oneri.tur === "plan" ? `Plan · ${(oneri.adimlar || []).length} adım` : "Öneri"), h, adimlar,
    dugmeler, el("p", "not", not));
  kap.replaceChildren(kart);
}

// ---------------------------------------------------------------- sohbet akışı
let ofset = 0, bekleyenSatir = null, ilkAkis = true;
function mesajCiz(m) {
  const li = el("li", `mesaj ${m.kim === "gorkem" ? "gorkem" : "hive"}${m.kademe === "hata" ? " hata" : ""}`);
  const ust = el("div", "ust-bilgi");
  if (m.kim === "gorkem") ust.append(el("span", "", m.zaman));
  else {
    const sinif = { kod: "kod", opus: "opus", sef: "sef", arastir: "arastir", hata: "hata" }[m.kademe] || "kod";
    const etiket = el("span", `kademe ${sinif}`, buyukHarf(m.etiket || m.kademe || "?"));
    if (sinif === "sef") {
      const ekip = Object.keys(ekipAdlari).find(a => m.etiket === `${ekipAdlari[a]} şefi`);
      if (ekip && EKIP_RENK[ekip]) etiket.style.setProperty("--vurgu", EKIP_RENK[ekip]);
    }
    ust.append(etiket, el("span", "", m.zaman));
  }
  li.append(ust, el("div", "govde", m.metin));
  return li;
}
function bosAkis() {
  if ($("akis").children.length) return;
  const li = el("li", "bos");
  li.append(el("div", "", "Hive Mind dinlemeye hazır."),
    el("div", "", "Yaz ya da mikrofona basıp konuş. \"durum\", \"görevler\", \"hafıza\", \"onayla N\" koddan cevaplanır, token harcamaz."));
  $("akis").append(li);
}
function asagiKaydir() { const a = $("akis"); a.scrollTop = a.scrollHeight; }

function bekleyenGuncelle(is, sure) {
  const akis = $("akis");
  if (!is) { if (bekleyenSatir) { bekleyenSatir.remove(); bekleyenSatir = null; } return; }
  if (!bekleyenSatir) {
    bekleyenSatir = el("li", "mesaj hive bekliyor");
    bekleyenSatir.append(el("div", "govde"));
  }
  bekleyenSatir.querySelector(".govde").textContent =
    `${is === "onay" ? "Şef çalışıyor" : "Hive Mind düşünüyor"} · ${sure} sn`;
  if (akis.lastChild !== bekleyenSatir) { akis.append(bekleyenSatir); asagiKaydir(); }
}

let yoklamaZamanlayici = null;
async function yokla() {
  clearTimeout(yoklamaZamanlayici);
  const a = await cagir("akis", ofset);
  if (a.kilitli) return;
  if (!a.hata) {
    const akis = $("akis");
    if (a.toplam < ofset) { akis.replaceChildren(); ofset = 0; bekleyenSatir = null; }   // oturum sıfırlandı
    const yeniler = a.mesajlar || [];
    if (yeniler.length) {
      akis.querySelector(".bos")?.remove();
      yeniler.forEach(m => akis.insertBefore(mesajCiz(m), bekleyenSatir && bekleyenSatir.parentNode === akis ? bekleyenSatir : null));
      asagiKaydir();
    }
    ofset = a.toplam;
    const cevaplar = yeniler.filter(m => m.kim === "hive");
    const oncekiIs = isVar;
    isVar = a.is || null;
    fazSureMetni = a.is ? `${a.sure} sn` : fazSureMetni;
    if (cevaplar.length && !ilkAkis) {
      dalgaBaslat();
      const okunacak = cevaplar.filter(m => m.kademe !== "hata").pop();
      if (okunacak) oku(okunacak.metin);
      panoYenile();   // cevap bir ekibi tetiklemiş olabilir
    } else if (oncekiIs && !isVar) panoYenile();
    ilkAkis = false;
    fazGuncelle();
    bekleyenGuncelle(a.is, a.sure);
    oneriCiz(a.oneri, a.is, a.sure);
    $("gonder").disabled = !!a.is;
    $("gonder").textContent = a.is ? "Bekle" : "Gönder";
    $("yeniDugme").disabled = !!a.is;
    bosAkis();
  }
  yoklamaZamanlayici = setTimeout(yokla, isVar ? 500 : 2000);
}

// ---------------------------------------------------------------- yazılı giriş
const metin = $("metin");
function boyAyarla() { metin.style.height = "auto"; metin.style.height = Math.min(metin.scrollHeight, 140) + "px"; }
metin.addEventListener("input", boyAyarla);
metin.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("giris").requestSubmit(); }
});
$("giris").addEventListener("submit", async e => {
  e.preventDefault();
  const yazi = metin.value.trim();
  if (!yazi) return;
  if ($("gonder").disabled) { hataGoster("Hive Mind şu an meşgul; metin kutuda bekliyor."); return; }
  if (yazi === "/yeni") { metin.value = ""; boyAyarla(); return oturumuSifirla(); }
  $("gonder").disabled = true;
  sus();
  const s = await cagir("gonder", yazi);
  if (s.hata) { hataGoster(s.hata); $("gonder").disabled = false; return; }
  metin.value = ""; boyAyarla();
  isVar = "mesaj"; fazSureMetni = "0 sn"; fazGuncelle();   // mantıksal durum hemen değişir
  yokla();
});
async function oturumuSifirla() {
  const s = await cagir("yeni");
  if (s.hata) return hataGoster(s.hata);
  sus();
  $("akis").replaceChildren(); ofset = 0; bekleyenSatir = null;
  bosAkis();
  yokla();
}
$("yeniDugme").addEventListener("click", oturumuSifirla);

function hataGoster(metinHata) {
  const li = mesajCiz({ kim: "hive", kademe: "hata", etiket: "panel", metin: metinHata, zaman: saatSimdi() });
  $("akis").querySelector(".bos")?.remove();
  $("akis").insertBefore(li, bekleyenSatir && bekleyenSatir.parentNode ? bekleyenSatir : null);
  asagiKaydir();
}

// ---------------------------------------------------------------- bas-konuş (Python: sounddevice + yerel Whisper)
const mikDugme = $("mikrofon");
function mikDurum(durum, ipucu) {
  mik.durum = durum;
  mikDugme.dataset.durum = durum;
  mikDugme.dataset.ipucu = ipucu;
  mikDugme.setAttribute("aria-label", "Mikrofon: " + ipucu);
  mikDugme.setAttribute("aria-disabled", String(!["hazir", "kayit", "baslatiyor"].includes(durum)));
  mikDugme.setAttribute("aria-pressed", String(durum === "kayit"));
  if (durum !== "kayit") { seviyeHedef = 0; mikDugme.style.setProperty("--seviye", 0); }
  fazGuncelle();
}
async function modelYokla() {
  const d = await cagir("ses_durum");
  if (d.kilitli) return;
  if (d.hazir) { if (mik.durum === "yukleniyor") mikDurum("hazir", MIK_IPUCU); return; }
  if (d.hata && !d.yukleniyor) { mikDurum("hata", d.hata); return; }
  setTimeout(modelYokla, 1500);
}
async function kayitBasla() {
  if (mik.durum !== "hazir") return;
  sus();
  mik.t0 = performance.now(); mik.durdurIstegi = false;
  mikDurum("baslatiyor", "Mikrofon açılıyor");
  const d = await cagir("ses_basla");
  if (!d.kayit) {
    mikDurum(d.hata && !d.hazir ? "hata" : "hazir", d.hata || MIK_IPUCU);
    hataGoster(d.hata || "Mikrofon açılamadı.");
    return;
  }
  mikDurum("kayit", "Dinliyorum: bırak ya da tekrar tıkla");
  if (mik.durdurIstegi) return kayitBitir();   // açılırken bırakıldı
  seviyeYokla();
}
async function seviyeYokla() {
  if (mik.durum !== "kayit") return;
  const d = await cagir("ses_durum");
  if (mik.durum !== "kayit") return;
  seviyeHedef = Math.max(0, Math.min(1, Number(d.seviye) || 0));
  mikDugme.style.setProperty("--seviye", seviyeHedef.toFixed(3));
  fazSureMetni = `${d.sure || 0} sn`;
  if (d.kayit === false) return kayitBitir();   // 120 sn sınırı: Python akımı kendisi kapattı
  setTimeout(seviyeYokla, 60);
}
async function kayitBitir() {
  if (mik.durum === "baslatiyor") { mik.durdurIstegi = true; return; }
  if (mik.durum !== "kayit") return;
  mikDurum("yaziya", "Yazıya dökülüyor");
  const d = await cagir("ses_bitir");
  mikDurum("hazir", MIK_IPUCU);
  if (d.hata) return hataGoster(d.hata);
  if (!d.metin) return hataGoster("Ses anlaşılamadı.");
  metin.value = d.metin; boyAyarla();
  $("giris").requestSubmit();   // Görkem'in isteği: çevrilen metin gönderilir
}
async function kayitIptal() {
  if (mik.durum !== "kayit" && mik.durum !== "baslatiyor") return;
  await cagir("ses_iptal");
  mikDurum("hazir", MIK_IPUCU);
}
mikDugme.addEventListener("pointerdown", e => {
  if (e.button !== 0) return;
  e.preventDefault();
  mikDugme.setPointerCapture?.(e.pointerId);
  if (mik.durum === "kayit" || mik.durum === "baslatiyor") { mik.durdurIstegi = true; return; }
  kayitBasla();
});
mikDugme.addEventListener("pointerup", () => {
  if (mik.durdurIstegi && mik.durum === "kayit") return kayitBitir();
  if (performance.now() - mik.t0 > BASILI_TUT) kayitBitir();   // basılı tutuldu: bırakınca biter
});
mikDugme.addEventListener("click", e => e.preventDefault());
mikDugme.addEventListener("keydown", e => {
  if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); mikTersle(); }
});
function mikTersle() { if (mik.durum === "kayit" || mik.durum === "baslatiyor") kayitBitir(); else kayitBasla(); }
document.addEventListener("keydown", e => {
  if (kilitli) return;
  if (e.ctrlKey && e.code === "Space" && !e.repeat) { e.preventDefault(); mikTersle(); }
  else if (e.key === "Escape") { if (mik.durum === "kayit" || mik.durum === "baslatiyor") kayitIptal(); else sus(); }
});

// ---------------------------------------------------------------- sesli cevap
// Birincil: Piper (yerel Türkçe ses, Görkem 2026-10-22). Cevap cümlelere bölünür; Python her cümleyi WAV'a çevirir,
// bir cümle çalarken sıradaki istenir (ilk ses hemen gelir). Çekirdek gerçek ses seviyesiyle (AnalyserNode) nabız atar.
// Piper yoksa ya da hata verirse kalan cümleler Windows'un speechSynthesis'iyle okunur (Microsoft Tolga, tr-TR).
// Mikrofona basmak ya da Esc sesi keser (sus).
const sesVar = "speechSynthesis" in window;
const piper = { kullan: true, ses: null, bitir: null, analiz: null, ctx: null, veri: null };
function sesIpucu(metinIpucu) { $("sesIpucu").textContent = metinIpucu || ""; }
function sesSec() {
  if (!sesVar) return;
  const liste = speechSynthesis.getVoices();
  if (!liste.length) return;
  konusma.ses = liste.find(v => /^tr/i.test(v.lang) && v.localService) || liste.find(v => /^tr/i.test(v.lang))
    || liste.find(v => v.default) || liste[0];
}
if (sesVar) { speechSynthesis.addEventListener("voiceschanged", sesSec); sesSec(); }

function okunacakMetin(m) {
  return String(m || "")
    .replace(/```[\s\S]*?```/g, " kod bloğu. ")
    .replace(/https?:\/\/\S+/g, "bağlantı")
    .replace(/[*_`#>|]+/g, "")
    .replace(/^\s*[-•]\s*/gm, "")
    .replace(/\s+\n/g, "\n").trim().slice(0, 3000);
}
// Cümlelere bölünür (~220 karakter): Piper'da ilk ses erken gelir, Chromium uzun metni yarıda kesmez
function parcala(m) {
  const cumleler = m.split(/(?<=[.!?…:;])\s+|\n+/).filter(s => s.trim());
  const sonuc = [];
  for (const s of cumleler) {
    const son = sonuc[sonuc.length - 1];
    if (son && son.length + s.length < 220) sonuc[sonuc.length - 1] = son + " " + s; else sonuc.push(s);
  }
  return sonuc;
}
function piperSeviye() {
  piper.analiz.getByteTimeDomainData(piper.veri);
  let t = 0;
  for (const v of piper.veri) t += ((v - 128) / 128) ** 2;
  return Math.min(1, Math.sqrt(t / piper.veri.length) * 3.2);
}
function piperCal(url, nesil) {
  return new Promise(coz => {
    if (nesil !== konusma.nesil) return coz(false);
    const a = new Audio(url);
    piper.ses = a;
    try {   // seviye ölçümü süstür: AudioContext kurulamazsa ses yine çalar
      piper.ctx = piper.ctx || new AudioContext();
      if (!piper.analiz) {
        piper.analiz = piper.ctx.createAnalyser(); piper.analiz.fftSize = 512;
        piper.veri = new Uint8Array(piper.analiz.fftSize);
        piper.analiz.connect(piper.ctx.destination);
      }
      piper.ctx.createMediaElementSource(a).connect(piper.analiz);
      if (piper.ctx.state === "suspended") piper.ctx.resume();
    } catch (_) { /* seviyesiz çal */ }
    const bitir = ok => { if (piper.ses === a) { piper.ses = null; piper.bitir = null; } coz(ok); };
    piper.bitir = bitir;
    a.onended = () => bitir(true);
    a.onerror = () => bitir(false);
    a.play().catch(e => bitir(e && e.name === "NotAllowedError" ? "izin" : false));
  });
}
// Piper ile okur; okunamayan ilk cümleden itibaren kalanını döndürür (Windows sesine devredilir)
async function piperOku(parcalar, nesil) {
  let istek = cagir("seslendir", parcalar[0]);
  for (let i = 0; i < parcalar.length; i++) {
    const r = await istek;
    if (nesil !== konusma.nesil) return [];
    if (i + 1 < parcalar.length) istek = cagir("seslendir", parcalar[i + 1]);   // çalarken sıradakini hazırla
    if (!r.ses) {
      if (r.hata !== "Boş metin.") piper.kullan = false;   // Piper yok ya da çağrı izinsiz: bundan sonra Windows sesi
      return parcalar.slice(i);
    }
    const sonuc = await piperCal(r.ses, nesil);
    if (sonuc === "izin") { sesIpucu("Sesli cevap için pencereye bir kez tıkla."); return parcalar.slice(i); }   // yalnız bu mesaj
    if (!sonuc) { if (nesil === konusma.nesil) piper.kullan = false; return nesil === konusma.nesil ? parcalar.slice(i) : []; }
  }
  return [];
}
function windowsOku(parcalar, nesil, bitti) {
  if (!sesVar || !parcalar.length) return bitti();
  let kalan = parcalar.length;
  for (const p of parcalar) {
    const u = new SpeechSynthesisUtterance(p);
    if (konusma.ses) u.voice = konusma.ses;
    u.lang = konusma.ses ? konusma.ses.lang : "tr-TR";
    u.rate = 1.05;
    u.onstart = () => { if (nesil === konusma.nesil) nabiz = Math.max(nabiz, 0.7); };
    u.onboundary = () => { if (nesil === konusma.nesil) nabiz = 1; };
    u.onend = () => { if (--kalan <= 0) bitti(); };
    u.onerror = e => {
      if (e.error === "not-allowed") sesIpucu("Sesli cevap için pencereye bir kez tıkla.");
      else if (e.error !== "interrupted" && e.error !== "canceled") sesIpucu("Ses okunamadı (" + e.error + ").");
      bitti();
    };
    speechSynthesis.speak(u);
  }
}
function sus() {
  konusma.nesil++;
  if (sesVar) speechSynthesis.cancel();
  if (piper.ses) { piper.ses.pause(); const b = piper.bitir; if (b) b(false); }   // bekleyen çalma sözü çözülsün
  konusma.suruyor = false;
  fazGuncelle();
}
async function oku(m) {
  if (!konusma.acik) return;
  sus();
  const parcalar = parcala(okunacakMetin(m));
  if (!parcalar.length) return;
  const nesil = konusma.nesil;
  konusma.suruyor = true; fazGuncelle();
  const bitti = () => { if (nesil === konusma.nesil) { konusma.suruyor = false; fazGuncelle(); } };
  const kalan = piper.kullan && typeof api.seslendir === "function" ? await piperOku(parcalar, nesil) : parcalar;
  if (nesil !== konusma.nesil) return;
  if (kalan.length) windowsOku(kalan, nesil, bitti); else bitti();
}
function sesDugmesi(acik) {
  konusma.acik = acik;
  $("sesDugme").setAttribute("aria-pressed", String(acik));
  $("sesDugmeYazi").textContent = acik ? "Sesli cevap açık" : "Sesli cevap kapalı";
  $("sesDugme").setAttribute("aria-label", $("sesDugmeYazi").textContent);   // telefonda yazı gizli, simge kalır
  try { localStorage.setItem("hive_sesli_cevap", acik ? "1" : "0"); } catch (_) { /* özel kip */ }
  if (!acik) sus();
}
$("sesDugme").addEventListener("click", () => sesDugmesi(!konusma.acik));
try { sesDugmesi(localStorage.getItem("hive_sesli_cevap") !== "0"); } catch (_) { sesDugmesi(true); }

// ---------------------------------------------------------------- kapı
function kapiMesaji(d) {
  if (!d.kurulu) return ["Parola kurulmamış. agentWork klasöründe: python betikler/telegram_kapi.py parola", true];
  if (d.kilitli) return [d.kilit_dk >= 999 ? "Acil kilit açık. Yalnız bilgisayardan açılır."
    : `3 yanlış deneme: ${d.kilit_dk} dk kilitli.`, true];
  if (d.sonuc === "yanlis") return [`Yanlış parola. Kalan hak: ${d.kalan_hak}`, false];
  return [d.kalan_hak < 3 ? `Kalan hak: ${d.kalan_hak}` : "", false];
}
function kapiGoster(d) {
  const [mesaj, kapali] = kapiMesaji(d);
  $("kapiMesaj").textContent = mesaj;
  $("kapiMesaj").className = "kapi-mesaj" + (d.sonuc === "yanlis" || kapali ? "" : " bilgi");
  $("parola").disabled = $("kapiDugme").disabled = kapali;
  if (!kapali) $("parola").focus();
}
function kapiAcildi() {
  if (!kilitli) return;   // gömülü kipte kapı Ajan Ofisi'nden de açılabilir: ikinci kez kurulmaz
  $("kapi").hidden = true;
  $("uygulama").removeAttribute("aria-hidden");
  kilitli = false;
  fazGuncelle();
  panoYenile();
  setInterval(panoYenile, PANO_ARALIK);
  yokla();
  modelYokla();
  metin.focus();
}
$("kapiForm").addEventListener("submit", async e => {
  e.preventDefault();
  const parola = $("parola").value;
  if (!parola) return;
  $("kapiDugme").disabled = true;
  const d = await cagir("kapi_ac", parola);
  $("parola").value = "";
  $("kapiDugme").disabled = false;
  if (d.acik) return kapiAcildi();
  kapiGoster(d);
});

// ---------------------------------------------------------------- başlangıç
(async () => {
  fazGuncelle();
  spriteYukle();
  api = await kopruBekle();
  if (!HAREKET_AZ) requestAnimationFrame(dongu); else ciz(performance.now());
  if (GOMULU) gomuluKur();
  const d = await cagir("kapi_durum");
  if (d.acik) kapiAcildi(); else kapiGoster(d);
  if (DEMO) demoSahne();
})();

// ---------------------------------------------------------------- gömülü kip (Ajan Ofisi ana paneli)
// Üst pencere (ofis.js) yalnız adı listesinde olan çağrıları hive_<ad> köprüsüne aktarır; cevap numarayla eşleşir.
// Mesaj yalnız üst pencereden kabul edilir. Kapı Ajan Ofisi'nin kapısıdır (Şef paneliyle aynı oturum).

// Üst pencerenin kökeni: Ajan Ofisi onu iframe adresinde verir (?ust=), yoksa referrer'dan. Mesaj yalnız oraya gider
// ve yalnız oradan (aynı pencere + aynı köken) kabul edilir. file:// demosunda köken opaktır ("file://" ya da "null"):
// yalnız demoda "*" ve yalnız pencere denetimi (demoda köprü ve gerçek veri yok).
const UST_KOKEN = (() => {
  for (const aday of [PARAM.get("ust"), document.referrer]) {
    try { if (aday) return new URL(aday).origin; } catch (_) { /* sıradaki aday */ }
  }
  return null;
})();
const UST_HTTP = typeof UST_KOKEN === "string" && /^https?:\/\//.test(UST_KOKEN);
function ustePostala(veri) {
  const hedef = UST_HTTP ? UST_KOKEN : DEMO ? "*" : null;
  if (hedef) window.parent.postMessage(veri, hedef);
}
function gomuluKopru() {
  const a = {};
  for (const ad of GOMULU_CAGRILAR) {
    a[ad] = (...arg) => new Promise(coz => {
      const no = ++cagriNo;
      const zaman = setTimeout(() => { bekleyenCagrilar.delete(no); coz({ hata: "Köprü cevap vermedi." }); }, GOMULU_ZAMAN_ASIMI);
      bekleyenCagrilar.set(no, s => { clearTimeout(zaman); coz(s); });
      ustePostala({ tur: "cagri", no, ad, arg });
    });
  }
  return a;
}
function sahneAc(anahtar) { if (sahneler.has(anahtar)) ustePostala({ tur: "sahne_ac", ekip: anahtar }); }
function kartGezinmesi(kok, anahtar) {
  const var_ = sahneler.has(anahtar);
  kok.classList.toggle("gidilir", var_);
  if (var_) { kok.tabIndex = 0; kok.setAttribute("role", "button"); kok.title = "Ofis sahnesini aç"; }
  else { kok.removeAttribute("tabindex"); kok.removeAttribute("role"); kok.removeAttribute("title"); }
}
function gomuluKur() {
  $("ofisDugme").hidden = false;
  $("ofisDugme").addEventListener("click", () => ustePostala({ tur: "ofise_don" }));
  document.querySelector(".kapi-alt").textContent = "Ajan Ofisi parolası · Şef paneliyle ortak, bir kez sorulur";
  window.addEventListener("message", async e => {
    if (e.source !== window.parent || (UST_HTTP ? e.origin !== UST_KOKEN : !DEMO)) return;
    if (!e.data || typeof e.data !== "object") return;
    const m = e.data;
    if (m.tur === "cevap") {
      const coz = bekleyenCagrilar.get(m.no);
      if (coz) { bekleyenCagrilar.delete(m.no); coz(m.sonuc && typeof m.sonuc === "object" ? m.sonuc : {}); }
    } else if (m.tur === "sahneler" && Array.isArray(m.liste)) {
      sahneler = new Set(m.liste.map(String));
      for (const [anahtar, k] of Object.entries(kartlar)) kartGezinmesi(k.kok, anahtar);
    } else if (m.tur === "gorunur") {
      // kapı bu arada Şef panelinden açılmış olabilir
      if (kilitli) { const d = await cagir("kapi_durum"); if (d.acik) kapiAcildi(); else kapiGoster(d); }
      else { panoYenile(); metin.focus(); }
    } else if (m.tur === "gizlendi") {
      kayitIptal(); sus();   // ofise geçince mikrofon açık ve ses konuşur kalmasın
    }
  });
  ustePostala({ tur: "hazir" });
}

// ---------------------------------------------------------------- demo (tarayıcıda köprüsüz; ?demo=1&an=...)
// an: bosta (varsayılan) | dusunuyor | onay | plan | konusuyor | mik | kapi | sahne (gömülü). Gerçek veri yok.
function demoKopru() {
  const an = PARAM.get("an") || "bosta";
  const simdi = new Date(), iso = d => `${bugunISO()}T${d}`;
  const calisan = an !== "bosta";
  const ekipler = [
    { anahtar: "orumcek", ad: "Spiderverse", bugun_olay: 34, durum: calisan ? "calisiyor" : "bosta",
      son_olay: { zaman: iso(calisan ? "11:41:02" : "11:09:18"), ajan: calisan ? "posta-analist" : "kalite-kontrolcu",
        olay: calisan ? "basladi" : "bitti" } },
    { anahtar: "demir", ad: "Stark Tower", bugun_olay: an === "onay" ? 3 : 0, durum: an === "onay" ? "calisiyor" : "bosta",
      son_olay: an === "onay" ? { zaman: iso("11:42:10"), ajan: "sef", olay: "basladi" }
        : { zaman: "2026-10-16T15:12:55", ajan: "sef", olay: "panel_cevapladi" } },
    { anahtar: "mansion", ad: "X Mansion", bugun_olay: 0, durum: "olay_yok", son_olay: null },
  ];
  const hive = calisan
    ? { bugun_olay: 3, durum: "calisiyor", calisan: ["ultron"], son_olay: { zaman: iso("11:40:30"), ajan: "ultron", olay: "basladi" } }
    : { bugun_olay: 2, durum: "bosta", calisan: [], son_olay: { zaman: iso("10:05:12"), ajan: "vision", olay: "bitti" } };
  const otomasyonlar = [
    { ad: "Sabah rutini", ekip: "orumcek", saat: "08:00", son: iso("08:00:02"), basarili: true, durum: "gecti" },
    { ad: "Sabah rutini kontrol", ekip: "orumcek", saat: "10:00", son: iso("10:00:01"), basarili: true, durum: "gecti" },
    { ad: "Aksam rutini", ekip: "orumcek", saat: "21:00", son: null, basarili: null, durum: "bekliyor" },
    { ad: "Ekip toplantisi", ekip: "orumcek", saat: "22:30", son: null, basarili: null, durum: "bekliyor" },
  ];
  const planAdimlari = [
    { id: 41, adim: "a1", ekip: "web", ekip_ad: "Web araştırması", is_turu: "arastir", yetki: "okur", bagimli: [],
      alanlar: { konu: "Harmonik redüktörlerin güncel fiyat ve tedarik durumu" }, durum: "onay_bekliyor" },
    { id: 42, adim: "a2", ekip: "demir", ekip_ad: "Stark Tower", is_turu: "tek_uzman", yetki: "eylem", bagimli: ["a1"],
      alanlar: { proje_adi: "robot-kol", uzman: "mekanik-donanim", soru: "Bu bilgiyle redüktör seçimini değerlendir" },
      durum: "onay_bekliyor" },
  ];
  const oneri = an === "onay" ? { tur: "sef", id: 17, ekip: "demir", ekip_ad: "Stark Tower", ozet: "demir şefine soru",
    istek: "Kol projesinde hangi motor seçildi ve gerekçesi neydi?", eylem: false, bekleyen_sayisi: 1,
    adimlar: [{ id: 40, adim: "a1", ekip: "demir", ekip_ad: "Stark Tower", is_turu: "soru", yetki: "okur", bagimli: [],
      alanlar: { istek: "Kol projesinde hangi motor seçildi ve gerekçesi neydi? Kısa özet ver." }, durum: "onay_bekliyor" }] }
    : an === "plan" ? { tur: "plan", id: 18, ekip: "web", ekip_ad: "Web araştırması", ozet: "Redüktör araştır, mekanikçiye değerlendirt",
      istek: "Redüktör araştır, mekanikçiye değerlendirt (2 adım)", eylem: true, bekleyen_sayisi: 2, adimlar: planAdimlari }
      : null;
  const gorevler = [
    ...(oneri ? [{ id: oneri.id, ozet: oneri.ozet, zaman: "11:41", tarih: bugunISO(), durum: "onay_bekliyor",
      adimlar: oneri.adimlar.map(a => ({ id: a.id, ekip: a.ekip, is_turu: a.is_turu, durum: "onay_bekliyor", yetki: a.yetki, ozet: "" })) }] : []),
    { id: 16, ozet: "Aday kol projelerini tara", zaman: "10:12", tarih: bugunISO(), durum: "tamam",
      adimlar: [{ id: 38, ekip: "orumcek", is_turu: "soru", durum: "tamam", yetki: "okur", ozet: "3 proje brifinge girmiş." },
        { id: 39, ekip: "demir", is_turu: "aday_tarama", durum: "tamam", yetki: "eylem", ozet: "adaylar.md'ye 3 aday eklendi." }] },
    { id: 15, ozet: "ROS 2 MoveIt kurulumu", zaman: "09:40", tarih: bugunISO(), durum: "hata",
      adimlar: [{ id: 37, ekip: "web", is_turu: "arastir", durum: "hata", yetki: "okur", ozet: "3 denemede olmadı: 529" }] },
  ];
  const mesajlar = an === "bosta" || an === "kapi" ? [] : [
    { kim: "gorkem", metin: "Ekipler ne durumda?", kademe: "", etiket: "", zaman: "11:38" },
    { kim: "hive", metin: "Spiderverse: bugün 34 olay, son 11:09 · çalışıyor\nStark Tower: bugün 0 olay, son - · sessiz\nX Mansion: bugün 0 olay, son - · henüz olay yok",
      kademe: "kod", etiket: "kod", zaman: "11:38" },
    { kim: "gorkem", metin: an === "plan" ? "Harmonik redüktörlerin güncel durumunu araştır, sonra robot-kol için mekanikçiye seçimi değerlendirt."
      : "Stark Tower'da kol projesinde hangi motor seçilmişti?", kademe: "", etiket: "", zaman: "11:40" },
    ...(an === "onay" || an === "konusuyor" || an === "plan" ? [{ kim: "hive", metin: an === "plan"
      ? "İki adımlı plan kurdum: önce web araştırması, sonra onun bulgusuyla Stark Tower'da mekanik uzmanı. İkinci adım projeler/robot-kol/tartisma/ altına dosya yazar. Onayın sağda."
      : "Karar tahtasında motor seçimi yok; yalnız 'servo ile başla' maddesi var. Ayrıntı için atölye şefine sormam gerekiyor. Öneriyi sağda onayına bıraktım.",
      kademe: "opus", etiket: "Hive Mind", zaman: "11:41" }] : []),
    ...(an === "konusuyor" ? [{ kim: "hive", metin: "Plan #17 onaylandı (O17-3FA9C1).\n[Stark Tower · soru] tamam: İlk prototip için servo, tork yetmezse step motor ve dişli ikinci seçenek.",
      kademe: "sef", etiket: "Stark Tower şefi", zaman: "11:44" }] : []),
  ];
  let kayit = false;
  return {
    kapi_durum: async () => ({ acik: an !== "kapi", kurulu: true, kilitli: false, kilit_dk: 0, kalan_hak: 3 }),
    kapi_ac: async () => ({ acik: true, kurulu: true, kilitli: false, kalan_hak: 3, sonuc: "acildi" }),
    pano: async () => ({ ekipler, hive, zaman: simdi.toTimeString().slice(0, 8), otomasyonlar, gorevler }),
    akis: async o => ({ mesajlar: mesajlar.slice(o), toplam: mesajlar.length,
      is: an === "dusunuyor" ? "mesaj" : null, sure: 7, oneri }),
    gonder: async m => { mesajlar.push({ kim: "gorkem", metin: m, kademe: "", etiket: "", zaman: saatSimdi() }); return { tamam: true }; },
    onayla: async () => ({ hata: "Demo: şef çalıştırılmaz." }),
    vazgec: async () => ({ tamam: true }),
    yeni: async () => { mesajlar.length = 0; return { tamam: true }; },
    ses_durum: async () => ({ hazir: true, yukleniyor: false, hata: "", kayit,
      seviye: kayit ? 0.35 + 0.35 * Math.abs(Math.sin(performance.now() / 170)) : 0, sure: kayit ? 4 : 0 }),
    ses_basla: async () => { kayit = true; return { hazir: true, kayit: true, seviye: 0, sure: 0 }; },
    ses_bitir: async () => { kayit = false; return { metin: "" }; },
    ses_iptal: async () => { kayit = false; return { hazir: true, kayit: false }; },
  };
}
function demoSahne() {
  const an = PARAM.get("an") || "bosta";
  if (an === "mik") setTimeout(() => kayitBasla(), 300);
  if (an === "sahne" && GOMULU) setTimeout(() => sahneAc("demir"), 1500);   // Ajan Ofisi demosu: kart tıklanmış gibi
  if (an === "konusuyor") {   // başsız tarayıcıda ses yok: kelime sınırları taklit edilir
    konusma.suruyor = true; fazGuncelle();
    setInterval(() => { nabiz = 1; }, 260);
  }
}
