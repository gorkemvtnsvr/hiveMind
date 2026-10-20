// Hive Mind paneli: çekirdek (canvas), ekip kartları, onay kartı, sohbet akışı, bas-konuş ve sesli cevap.
// Mantıksal durum köprüden gelir gelmez değişir; çekirdek animasyonu yalnızca süstür.
"use strict";

const PARAM = new URLSearchParams(location.search);
const DEMO = PARAM.get("demo") === "1";
// Gömülü kip: Ajan Ofisi'nin ana paneli (iframe). Köprü çağrıları ve gezinme üst pencereye postMessage ile gider;
// aynı dosyalar bağımsız Hive Mind penceresinde (panel.py) de çalışır (TEK KAYNAK).
const GOMULU = PARAM.get("gomulu") === "1" && window.parent !== window;
if (GOMULU) document.body.classList.add("gomulu");
const GOMULU_CAGRILAR = ["kapi_durum", "kapi_ac", "pano", "gonder", "onayla", "vazgec", "yeni", "akis",
  "ses_durum", "ses_basla", "ses_bitir", "ses_iptal"];
const GOMULU_ZAMAN_ASIMI = 130000;   // ms: ses_bitir birkaç saniye sürer; köprü düşerse arayüz takılı kalmasın
const bekleyenCagrilar = new Map();
let cagriNo = 0;
let sahneler = new Set();            // Ajan Ofisi'nde sahnesi olan ekipler (üst pencere bildirir)
const HAREKET_AZ = matchMedia("(prefers-reduced-motion: reduce)").matches;
const PANO_ARALIK = 30000;        // ms: pano 30 sn'de bir (0 token)
const DALGA_SURESI = 1800;        // ms: cevap gelince çekirdekte yayılan dalga
const BASILI_TUT = 450;           // ms: bundan uzun basılırsa bas-konuş (bırakınca biter), kısaysa tıkla-başlat/tıkla-bitir
const MIK_IPUCU = "Basılı tut ya da tıkla, bitince bırak ya da tekrar tıkla · Ctrl+Boşluk · Esc iptal";

// Ekip renkleri (Ajan Ofisi'ndeki ip renkleri) ve rozetler; yeni ekip gelirse varsayılan bal sarısı
const EKIP_RENK = { orumcek: "#e0394f", demir: "#62f0ff", mansion: "#b77cff" };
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
};
const ROZET = { mansion: { "sef": "PX", "analist": "JG", "trend-izci": "ST", "yazar": "MY", "gorsel-yonetmen": "GA",
  "video-senarist": "DP", "yayin-planlayici": "NC", "elestirmen": "WO" } };
const OLAY_ADI = { basladi: "başladı", bitti: "bitirdi", hata: "hata verdi", panel_dusunuyor: "panelde düşünüyor",
  panel_cevapladi: "panelde cevapladı", panel_acildi: "panel açıldı", toplantida: "toplantıda",
  toplanti_basladi: "toplantı başladı", toplanti_bitti: "toplantı bitti", zirh_giydi: "zırh giydi",
  yonlendirdi: "yönlendirdi", dinliyor: "dinliyor" };
const DURUM_ADI = { calisiyor: "Çalışıyor", bosta: "Boşta", sessiz: "Sessiz", olay_yok: "Olay yok" };
const FAZ_ADI = { kilitli: "Kilitli", bosta: "Beklemede", dinliyor: "Dinliyor", yaziya: "Yazıya döküyor",
  dusunuyor: "Düşünüyor", konusuyor: "Konuşuyor" };

const $ = id => document.getElementById(id);
const el = (etiket, sinif, metin) => {
  const e = document.createElement(etiket);
  if (sinif) e.className = sinif;
  if (metin !== undefined) e.textContent = metin;
  return e;
};
const saatSimdi = () => new Date().toTimeString().slice(0, 5);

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

// ---------------------------------------------------------------- çekirdek (canvas)
const tuval = $("cekirdek");
const c = tuval.getContext("2d");
const dalgalar = [];
const parcaciklar = Array.from({ length: 7 }, (_, i) => ({ u: i / 7, h: 0.11 + (i % 3) * 0.05 }));
let olcu = { g: 0, y: 0, o: 1 };
let enerji = 0.3;                 // düşünürken yükselir, yumuşak geçiş
let seviye = 0, seviyeHedef = 0;  // mikrofonun gerçek ses seviyesi (Python akımı, 0..1)
let nabiz = 0;                    // konuşurken kelime sınırlarında 1'e sıçrar, söner
let organikZaman = 0;             // organik zarın kendi saati: faza göre hızlanır, sıçramaz

function boyutla() {
  const r = tuval.getBoundingClientRect(), o = window.devicePixelRatio || 1;
  olcu = { g: r.width, y: r.height, o };
  tuval.width = Math.round(r.width * o); tuval.height = Math.round(r.height * o);
  if (HAREKET_AZ) ciz(performance.now());
}
new ResizeObserver(boyutla).observe(tuval);

function altigen(cx, cy, r, aci) {
  c.beginPath();
  for (let i = 0; i < 6; i++) {
    const a = aci + i * Math.PI / 3;
    const x = cx + r * Math.cos(a), y = cy + r * Math.sin(a);
    i ? c.lineTo(x, y) : c.moveTo(x, y);
  }
  c.closePath();
}
// altıgen çevresinde u (0..1) konumundaki nokta
function altigenNokta(cx, cy, r, aci, u) {
  const k = ((u % 1) + 1) % 1 * 6, i = Math.floor(k), f = k - i;
  const a1 = aci + i * Math.PI / 3, a2 = aci + (i + 1) * Math.PI / 3;
  return [cx + r * (Math.cos(a1) + (Math.cos(a2) - Math.cos(a1)) * f), cy + r * (Math.sin(a1) + (Math.sin(a2) - Math.sin(a1)) * f)];
}
// organik zar: üç sinüsün toplamıyla kıvrılan kapalı eğri (sesle genliği büyür)
function zar(cx, cy, r0, genlik, t, kayma) {
  c.beginPath();
  const N = 96;
  for (let i = 0; i <= N; i++) {
    const a = i / N * Math.PI * 2;
    const d = 0.5 * Math.sin(3 * a + t * 1.3 + kayma) + 0.3 * Math.sin(5 * a - t * 1.9 + kayma * 2)
      + 0.2 * Math.sin(8 * a + t * 2.7 - kayma);
    const r = r0 * (1 + genlik * d);
    const x = cx + r * Math.cos(a), y = cy + r * Math.sin(a);
    i ? c.lineTo(x, y) : c.moveTo(x, y);
  }
  c.closePath();
}

let sonKare = 0;
function ciz(simdi) {
  const { g, y, o } = olcu;
  if (!g) return;
  const dt = Math.min(0.1, (simdi - (sonKare || simdi)) / 1000);
  sonKare = simdi;
  c.setTransform(o, 0, 0, o, 0, 0);
  c.clearRect(0, 0, g, y);
  const t = simdi / 1000;
  const cx = g / 2, cy = y / 2 - 8, R = Math.min(g, y) * 0.3;
  const kilit = faz === "kilitli";
  const dusunuyor = faz === "dusunuyor" || faz === "yaziya";
  const dinliyor = faz === "dinliyor";
  const konusuyor = faz === "konusuyor";

  // ses girdileri: seviye hızlı yükselir, yavaş iner; nabız üstel söner
  seviye += (seviyeHedef - seviye) * (seviyeHedef > seviye ? 0.35 : 0.08);
  nabiz *= Math.exp(-dt * 5);
  // kelime sınırları arasında da canlı kalsın: konuşurken hece ritminde hafif salınım
  const hece = konusma.suruyor && !HAREKET_AZ ? 0.18 * (0.5 + 0.5 * Math.sin(t * 13)) * (0.5 + 0.5 * Math.sin(t * 3.1)) : 0;
  const ses = dinliyor ? seviye : konusuyor ? Math.min(1, nabiz + hece) : 0;

  const hedef = dusunuyor ? 1 : konusuyor ? 0.65 : dinliyor ? 0.45 + 0.5 * seviye : kilit ? 0.05 : 0.3;
  enerji += (hedef - enerji) * (HAREKET_AZ ? 1 : 0.06);
  // nefes: beklerken ~5 sn, düşünürken ~0.9 sn
  const periyot = dusunuyor ? 0.9 : 5;
  const nefes = HAREKET_AZ ? 0.6 : 0.5 + 0.5 * Math.sin(2 * Math.PI * t / periyot);
  const renk = kilit ? "140,150,168" : "255,181,71";
  organikZaman += dt * (dusunuyor ? 2.4 : dinliyor ? 1.2 + 2 * seviye : konusuyor ? 1.4 + ses : 0.35);

  // arka ışıma
  const isik = c.createRadialGradient(cx, cy, 0, cx, cy, R * 2.1);
  isik.addColorStop(0, `rgba(${renk},${0.05 + 0.12 * enerji + 0.06 * nefes + 0.12 * ses})`);
  isik.addColorStop(1, `rgba(${renk},0)`);
  c.fillStyle = isik; c.fillRect(0, 0, g, y);

  // dış kadran: 72 çentik, yavaş döner; ses gelince çentikler uzar
  const donus = HAREKET_AZ ? 0 : t * (dusunuyor ? 0.5 : 0.04);
  c.save(); c.translate(cx, cy); c.rotate(donus);
  for (let i = 0; i < 72; i++) {
    const a = i * Math.PI / 36, uzun = i % 6 === 0;
    const titresim = ses ? ses * (0.5 + 0.5 * Math.sin(i * 1.7 + t * 9)) : 0;
    const r1 = R * 1.32, r2 = R * ((uzun ? 1.42 : 1.37) + 0.12 * titresim);
    c.strokeStyle = `rgba(${renk},${(uzun ? 0.32 : 0.12) + 0.4 * titresim})`;
    c.lineWidth = uzun ? 1.5 : 1;
    c.beginPath(); c.moveTo(r1 * Math.cos(a), r1 * Math.sin(a)); c.lineTo(r2 * Math.cos(a), r2 * Math.sin(a)); c.stroke();
  }
  c.restore();

  // orta halka: altı parçalı altıgen, ters yöne döner; düşünürken hızlanır ve parçalar sırayla yanar
  const aciH = HAREKET_AZ ? 0 : -t * (dusunuyor ? 0.9 : 0.06);
  for (let i = 0; i < 6; i++) {
    const p1 = altigenNokta(cx, cy, R, aciH, i / 6 + 0.012), p2 = altigenNokta(cx, cy, R, aciH, (i + 1) / 6 - 0.012);
    const sira = dusunuyor && !HAREKET_AZ ? Math.max(0, Math.cos((t * 4 - i) * Math.PI / 3)) : 0;
    c.strokeStyle = `rgba(${renk},${0.22 + 0.25 * enerji + 0.5 * sira})`;
    c.lineWidth = 2 + 2 * sira;
    c.beginPath(); c.moveTo(...p1); c.lineTo(...p2); c.stroke();
  }
  // iç ince altıgen
  altigen(cx, cy, R * 0.72, -aciH * 0.5 + Math.PI / 6);
  c.strokeStyle = `rgba(${renk},${0.12 + 0.1 * enerji})`; c.lineWidth = 1; c.stroke();

  // düşünürken çevrede koşan kıvılcımlar
  if (dusunuyor && !HAREKET_AZ) {
    for (const p of parcaciklar) {
      p.u += p.h * dt;
      for (let k = 0; k < 6; k++) {
        const [x, y2] = altigenNokta(cx, cy, R, aciH, p.u - k * 0.008);
        c.fillStyle = `rgba(255,226,168,${0.9 - k * 0.15})`;
        c.beginPath(); c.arc(x, y2, 2.4 - k * 0.3, 0, Math.PI * 2); c.fill();
      }
    }
  }

  // konuşma dalgaları: çekirdekten yayılan altıgenler
  for (let i = dalgalar.length - 1; i >= 0; i--) {
    const p = (simdi - dalgalar[i]) / 1400;
    if (p >= 1) { dalgalar.splice(i, 1); continue; }
    if (p < 0) continue;
    altigen(cx, cy, R * (0.3 + 1.25 * p), Math.PI / 6);
    c.strokeStyle = `rgba(255,226,168,${(1 - p) * 0.75})`; c.lineWidth = 2.5 * (1 - p) + 0.5; c.stroke();
  }

  // organik zar: peteğin arkasında; beklerken neredeyse durgun, sesle dalgalanır
  if (!kilit) {
    const genlik = HAREKET_AZ ? 0.02 : (dusunuyor ? 0.05 : 0.025) + 0.3 * ses;
    const r0 = R * (0.56 + 0.05 * nefes + 0.1 * ses);
    for (let k = 0; k < 2; k++) {
      zar(cx, cy, r0 * (1 - k * 0.12), genlik * (1 + k * 0.6), organikZaman, k * 2.1);
      if (k === 0) {
        const dolgu = c.createRadialGradient(cx, cy, r0 * 0.3, cx, cy, r0 * 1.2);
        dolgu.addColorStop(0, `rgba(${renk},${0.10 + 0.18 * ses})`);
        dolgu.addColorStop(1, `rgba(${renk},0)`);
        c.fillStyle = dolgu; c.fill();
      }
      c.strokeStyle = `rgba(255,214,150,${(k ? 0.18 : 0.35) + 0.4 * ses})`;
      c.lineWidth = k ? 1 : 1.4; c.stroke();
    }
  }

  // çekirdek: yedi gözlü petek, nefes alır, sesle büyür
  const olcek = 1 + (dusunuyor ? 0.09 : 0.05) * nefes + 0.16 * ses;
  const hucre = R * 0.17 * olcek;
  const komsu = hucre * Math.sqrt(3) * (1.04 + 0.08 * ses);
  const merkezler = [[0, 0]];
  for (let i = 0; i < 6; i++) merkezler.push([komsu * Math.cos(i * Math.PI / 3 + Math.PI / 6), komsu * Math.sin(i * Math.PI / 3 + Math.PI / 6)]);
  merkezler.forEach(([dx, dy], i) => {
    const titres = dusunuyor && !HAREKET_AZ ? 0.5 + 0.5 * Math.sin(t * 9 + i * 1.7) : Math.max(nefes, ses);
    const dolgu = kilit ? 0.10 : (i === 0 ? 0.55 : 0.18) + (i === 0 ? 0.35 : 0.3) * titres * (0.4 + enerji);
    altigen(cx + dx, cy + dy, hucre * 0.94, 0);
    c.fillStyle = `rgba(${renk},${Math.min(1, dolgu)})`; c.fill();
    c.strokeStyle = `rgba(${renk},${kilit ? 0.3 : 0.75})`; c.lineWidth = 1.2; c.stroke();
  });
  // merkez parıltı
  const parilti = c.createRadialGradient(cx, cy, 0, cx, cy, hucre * 1.6);
  parilti.addColorStop(0, `rgba(255,236,200,${kilit ? 0.08 : Math.min(0.9, 0.35 + 0.35 * nefes * (0.4 + enerji) + 0.3 * ses)})`);
  parilti.addColorStop(1, "rgba(255,236,200,0)");
  c.fillStyle = parilti; c.beginPath(); c.arc(cx, cy, hucre * 1.6, 0, Math.PI * 2); c.fill();
}

let sonCizim = 0;
function dongu(simdi) {
  fazGuncelle();
  // beklerken ve kilitliyken ~30 kare/sn yeter (işlemciyi yormasın); sesli ve düşünürken tam hız
  const sakin = (faz === "bosta" || faz === "kilitli") && !dalgalar.length;
  if (!sakin || simdi - sonCizim > 32) { ciz(simdi); sonCizim = simdi; }
  requestAnimationFrame(dongu);
}

// ---------------------------------------------------------------- ekip kartları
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

function kartCiz(e) {
  let k = kartlar[e.anahtar];
  if (!k) {
    const kok = el("article", "ekip");
    kok.style.setProperty("--vurgu", EKIP_RENK[e.anahtar] || "var(--bal)");
    const sahne = el("div", "ekip-sahne");
    const bilgi = el("div", "ekip-bilgi");
    bilgi.append(el("h3"), el("p", "durum"), el("p", "sayi"), el("p", "son"));
    kok.append(sahne, bilgi);
    if (GOMULU) {   // Ajan Ofisi: kart o ekibin ofis sahnesini açar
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
  const ajan = son && son.ajan && son.ajan !== "?" ? son.ajan : null;
  const calisiyor = e.durum === "calisiyor";
  k.kok.dataset.durum = e.durum;
  k.kok.querySelector("h3").textContent = e.ad;
  k.kok.querySelector(".durum").replaceChildren(el("i", "nokta"), document.createTextNode(
    DURUM_ADI[e.durum] + (calisiyor && ajan ? ` · ${ajanAdi(e.anahtar, ajan)}` : "")));
  k.kok.querySelector(".sayi").replaceChildren(el("b", "", String(e.bugun_olay)), document.createTextNode("olay bugün"));
  const sonP = k.kok.querySelector(".son");
  if (son) {
    const saat = son.zaman ? (son.zaman.slice(0, 10) === bugunISO() ? son.zaman.slice(11, 16)
      : son.zaman.slice(8, 10) + "." + son.zaman.slice(5, 7)) : "-";
    // pano şemaya uymayan adı "?" yapar (ör. alt çizgili olaylar): o zaman yalnız ajan ve saat
    const olay = son.olay && son.olay !== "?" ? OLAY_ADI[son.olay] || String(son.olay).replace(/[_-]/g, " ") : "";
    sonP.textContent = `${saat} · ${ajan ? ajanAdi(e.anahtar, ajan) : "bilinmeyen ajan"}${olay ? " " + olay : ""}`;
  } else sonP.textContent = "henüz olay yok";
  k.kok.setAttribute("aria-label", `${e.ad}: ${DURUM_ADI[e.durum]}, bugün ${e.bugun_olay} olay`
    + (GOMULU && sahneler.has(e.anahtar) ? ". Ofis sahnesini aç." : ""));
  if (GOMULU) kartGezinmesi(k.kok, e.anahtar);

  // sahne: yalnız son olayın ajanı; çalışıyorsa kareler döner
  if (k.ajan === ajan && k.calisiyor === calisiyor) return;
  clearInterval(k.zamanlayici); k.zamanlayici = null;
  k.ajan = ajan; k.calisiyor = calisiyor;
  if (!ajan) { k.sahne.replaceChildren(el("span", "bos-sahne", "boş")); return; }
  const liste = ajanKareleri(e.anahtar, ajan);
  if (liste.length) {
    const img = el("img", "ajan");
    img.alt = ajanAdi(e.anahtar, ajan);
    img.src = liste[0];
    k.sahne.replaceChildren(img);
    if (calisiyor && !HAREKET_AZ && liste.length > 1) {
      let i = 0;
      k.zamanlayici = setInterval(() => { i = (i + 1) % liste.length; img.src = liste[i]; }, 150);
    }
  } else {
    const r = el("div", "rozet", rozetYazisi(e.anahtar, ajan));
    r.title = ajanAdi(e.anahtar, ajan);
    k.sahne.replaceChildren(r);
  }
}

const ekipAdlari = {};
async function panoYenile() {
  const p = await cagir("pano");
  const saat = $("panoSaat");
  if (p.kilitli) return;
  if (p.hata || !Array.isArray(p.ekipler)) { saat.textContent = p.hata || "Pano okunamadı"; saat.classList.add("hata"); return; }
  saat.classList.remove("hata");
  saat.textContent = `Pano ${p.zaman}`;
  p.ekipler.forEach(e => { ekipAdlari[e.anahtar] = e.ad; kartCiz(e); });
}

// ---------------------------------------------------------------- onay kartı
let oneriAnahtar = null;
function oneriCiz(oneri, is, sure) {
  const kap = $("oneriler");
  const anahtar = oneri ? `${oneri.ekip}|${oneri.istek}|${is || ""}` : `bos|${is === "onay"}`;
  if (anahtar === oneriAnahtar) {
    const not = kap.querySelector(".not");
    if (not && oneri && is === "onay") not.textContent = `${oneri.ekip_ad} şefi çalışıyor · ${sure} sn`;
    return;
  }
  oneriAnahtar = anahtar;
  if (!oneri) {
    const bos = el("div", "oneri-bos");
    bos.append(el("b", "", "Bekleyen onay yok."),
      document.createTextNode("Hive Mind bir şefe sormak isterse öneri burada durur; sen onaylamadan hiçbir şef çalışmaz."));
    kap.replaceChildren(bos);
    return;
  }
  const kart = el("article", "oneri" + (is === "onay" ? " calisiyor" : ""));
  kart.style.setProperty("--vurgu", EKIP_RENK[oneri.ekip] || "var(--bal)");
  const h = el("h3");
  h.append(el("span", "", oneri.ekip_ad), document.createTextNode(" şefine sor"));
  const dugmeler = el("div", "dugmeler");
  const onay = el("button", "dugme bal", "Onayla"), vaz = el("button", "dugme", "Vazgeç");
  onay.type = vaz.type = "button";
  onay.disabled = vaz.disabled = !!is;
  onay.addEventListener("click", async () => {
    onay.disabled = vaz.disabled = true;
    sus();
    const s = await cagir("onayla");
    if (s.hata) hataGoster(s.hata); else { isVar = "onay"; fazGuncelle(); }   // mantıksal durum hemen
    yokla();
  });
  vaz.addEventListener("click", async () => {
    onay.disabled = vaz.disabled = true;
    const s = await cagir("vazgec");
    if (s.hata) hataGoster(s.hata);
    yokla();
  });
  dugmeler.append(onay, vaz);
  kart.append(el("p", "etiket", "Şef önerisi"), h, el("blockquote", "", oneri.istek), dugmeler,
    el("p", "not", is === "onay" ? `${oneri.ekip_ad} şefi çalışıyor · ${sure} sn`
      : is ? "Hive Mind meşgul; bitince onaylayabilirsin." : "Onaylarsan şef çalışır; uzun sürebilir."));
  kap.replaceChildren(kart);
}

// ---------------------------------------------------------------- sohbet akışı
let ofset = 0, bekleyenSatir = null, ilkAkis = true;
function mesajCiz(m) {
  const li = el("li", `mesaj ${m.kim === "gorkem" ? "gorkem" : "hive"}${m.kademe === "hata" ? " hata" : ""}`);
  const ust = el("div", "ust-bilgi");
  if (m.kim === "gorkem") ust.append(el("span", "", m.zaman));
  else {
    const sinif = { kod: "kod", opus: "opus", sef: "sef", hata: "hata" }[m.kademe] || "kod";
    const etiket = el("span", `kademe ${sinif}`, m.etiket || m.kademe || "?");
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
    el("div", "", "Yaz ya da mikrofona basıp konuş. \"durum\" sorusu koddan cevaplanır, token harcamaz."));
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

// ---------------------------------------------------------------- sesli cevap (Windows'un yerleşik konuşma motoru)
// WebView2'nin speechSynthesis'i Windows'un yerel seslerini kullanır (bu bilgisayarda Microsoft Tolga, tr-TR).
// Okunan sesin seviyesine erişilemez; çekirdek kelime sınırı olaylarıyla nabız atar.
const sesVar = "speechSynthesis" in window;
function sesIpucu(metinIpucu) { $("sesIpucu").textContent = metinIpucu || ""; }
function sesSec() {
  if (!sesVar) { sesIpucu("Bu pencerede konuşma motoru yok."); return; }
  const liste = speechSynthesis.getVoices();
  if (!liste.length) return;
  konusma.ses = liste.find(v => /^tr/i.test(v.lang) && v.localService) || liste.find(v => /^tr/i.test(v.lang))
    || liste.find(v => v.default) || liste[0];
  sesIpucu(/^tr/i.test(konusma.ses.lang) ? "" : "Türkçe ses yüklü değil; mevcut sesle okunuyor.");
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
// Uzun metin tek seferde verilirse Chromium yarıda kesebiliyor: cümlelere bölünür (~220 karakter)
function parcala(m) {
  const cumleler = m.split(/(?<=[.!?…:;])\s+|\n+/).filter(s => s.trim());
  const sonuc = [];
  for (const s of cumleler) {
    const son = sonuc[sonuc.length - 1];
    if (son && son.length + s.length < 220) sonuc[sonuc.length - 1] = son + " " + s; else sonuc.push(s);
  }
  return sonuc;
}
function sus() {
  konusma.nesil++;
  if (sesVar) speechSynthesis.cancel();
  konusma.suruyor = false;
  fazGuncelle();
}
function oku(m) {
  if (!konusma.acik || !sesVar) return;
  sus();
  const parcalar = parcala(okunacakMetin(m));
  if (!parcalar.length) return;
  const nesil = konusma.nesil;
  let kalan = parcalar.length;
  konusma.suruyor = true; fazGuncelle();
  const bitti = () => { if (nesil === konusma.nesil) { konusma.suruyor = false; fazGuncelle(); } };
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
// an: bosta (varsayılan) | dusunuyor | onay | konusuyor | mik | kapi | sahne (gömülü). Gerçek veri yok.
function demoKopru() {
  const an = PARAM.get("an") || "bosta";
  const simdi = new Date(), iso = d => `${bugunISO()}T${d}`;
  const calisan = an !== "bosta";
  const ekipler = [
    { anahtar: "orumcek", ad: "Örümcek Ofisi", bugun_olay: 34, durum: calisan ? "calisiyor" : "bosta",
      son_olay: { zaman: iso(calisan ? "11:41:02" : "11:09:18"), ajan: calisan ? "posta-analist" : "kalite-kontrolcu",
        olay: calisan ? "basladi" : "bitti" } },
    { anahtar: "demir", ad: "Demir Atölye", bugun_olay: an === "onay" ? 3 : 0, durum: an === "onay" ? "calisiyor" : "sessiz",
      son_olay: an === "onay" ? { zaman: iso("11:42:10"), ajan: "sef", olay: "basladi" }
        : { zaman: "2026-10-16T15:12:55", ajan: "sef", olay: "panel_cevapladi" } },
    { anahtar: "mansion", ad: "X Konağı", bugun_olay: 0, durum: "olay_yok", son_olay: null },
  ];
  const mesajlar = an === "bosta" || an === "kapi" ? [] : [
    { kim: "gorkem", metin: "Ekipler ne durumda?", kademe: "", etiket: "", zaman: "11:38" },
    { kim: "hive", metin: "Örümcek Ofisi: bugün 34 olay, son 11:09 · çalışıyor\nDemir Atölye: bugün 0 olay, son - · sessiz\nX Konağı: bugün 0 olay, son - · henüz olay yok",
      kademe: "kod", etiket: "kod", zaman: "11:38" },
    { kim: "gorkem", metin: "Demir Atölye'de kol projesinde hangi motor seçilmişti?", kademe: "", etiket: "", zaman: "11:40" },
    ...(an === "onay" || an === "konusuyor" ? [{ kim: "hive", metin: "Karar tahtasında motor seçimi yok; yalnız 'servo ile başla' maddesi var. Ayrıntı için atölye şefine sormam gerekiyor. Öneriyi sağda onayına bıraktım.",
      kademe: "opus", etiket: "Hive Mind", zaman: "11:41" }] : []),
    ...(an === "konusuyor" ? [{ kim: "hive", metin: "[demir şefi] Örnek cevap: ilk prototip için servo, tork yetmezse step motor ve dişli ikinci seçenek.",
      kademe: "sef", etiket: "Demir Atölye şefi", zaman: "11:44" }] : []),
  ];
  const oneri = an === "onay" ? { ekip: "demir", ekip_ad: "Demir Atölye",
    istek: "Kol projesinde hangi motor seçildi ve gerekçesi neydi? Kısa özet ver." } : null;
  let kayit = false;
  return {
    kapi_durum: async () => ({ acik: an !== "kapi", kurulu: true, kilitli: false, kilit_dk: 0, kalan_hak: 3 }),
    kapi_ac: async () => ({ acik: true, kurulu: true, kilitli: false, kalan_hak: 3, sonuc: "acildi" }),
    pano: async () => ({ ekipler, zaman: simdi.toTimeString().slice(0, 8) }),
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
