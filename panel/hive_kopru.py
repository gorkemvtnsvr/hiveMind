"""Hive Mind köprü çekirdeği: sohbet akışı, plan onay kartı ve pano (0 token). TEK KAYNAK, iki giriş noktası:

  panel/panel.py            → bağımsız Hive Mind penceresi (kendi kapısı; hive_paneli.cmd)
  agentWork/ofis/ofis.py    → Ajan Ofisi'nin ana paneli (Ajan Ofisi'nin kapısı; arayüz bu klasörün arayuz/'u)

Kapı bu modülde değil: HiveSohbeti'ne `kapali` çağrısı verilir; kapı kapalıyken hiçbir yöntem çekirdeğe dokunmaz.
Çekirdek (betikler/hive.py ve yardımcıları) `ortak` adlı bir modülle gelir. Ajan Ofisi'nin de aynı adlı (ve .env'i
süreç ortamına yükleyen) bir `ortak` modülü olduğundan içe aktarma yalıtılır (cekirdek_yukle): ev sahibinin
modülleri bir kenara alınır, çekirdek yüklenir, sonra ev sahibininkiler geri konur ve sys.path eski haline döner.
Dosya yolu ya da komut dışarıdan alınmaz. Uzun çağrılar (hive.mesaj, hive.onayla) iş parçacığında koşar.
Ajan Ofisi yalnız sabit bir çağrı listesini aktarır (ofis.js HIVE_CAGRILARI) ve onayla/vazgec'e argüman vermez:
argümansız onay en yeni bekleyen planı onaylar; panoya eklenen alanlar (otomasyonlar, görevler, ölçüm) yeni çağrı
gerektirmez.
"""
from __future__ import annotations

import base64
import importlib
import io
import wave
import subprocess
import sys
import threading
import time
import types
from datetime import datetime
from pathlib import Path
from typing import Callable

PANEL = Path(__file__).resolve().parent
KOK = PANEL.parent
ARAYUZ = PANEL / "arayuz"
CEKIRDEK_ADLARI = ("ortak", "hive", "pano_topla", "araclar_mcp", "baglam", "dagit", "defter", "emirler", "hatalar",
                   "yurut", "bellek", "otomasyon")
CALISMA_OLAYLARI = {"basladi", "panel_dusunuyor", "toplanti_basladi", "toplantida"}
CALISMA_TAZELIK = 60 * 60     # "basladi" bu kadar eskiyse çalışıyor sayılmaz (Ajan Ofisi'ndeki SESSIZ_SINIR)
GECMIS_SINIRI = 200           # bellekte tutulan sohbet mesajı

_yukleme_kilidi = threading.Lock()


def cekirdek_yukle() -> types.SimpleNamespace:
    """betikler/ altındaki çekirdeği ev sahibinin aynı adlı modüllerine karışmadan yükler."""
    with _yukleme_kilidi:
        onceki_yol = list(sys.path)
        saklanan = {ad: sys.modules.pop(ad) for ad in CEKIRDEK_ADLARI if ad in sys.modules}
        sys.path.insert(0, str(KOK / "betikler"))
        try:
            hive = importlib.import_module("hive")
            otomasyon = importlib.import_module("otomasyon")
            cekirdek = types.SimpleNamespace(hive=hive, pano_topla=sys.modules["pano_topla"], otomasyon=otomasyon,
                                             defter=sys.modules["defter"], ortak=sys.modules["ortak"],
                                             yurut=sys.modules["yurut"])
        finally:
            sys.path[:] = onceki_yol
            for ad in CEKIRDEK_ADLARI:
                sys.modules.pop(ad, None)
            sys.modules.update(saklanan)
    return cekirdek


_c = cekirdek_yukle()
hive = _c.hive
pano_topla = _c.pano_topla
defter, otomasyon = _c.defter, _c.otomasyon
AGENTWORK, VERI = _c.ortak.AGENTWORK, _c.ortak.VERI
olay_yaz, temizle = _c.ortak.olay_yaz, _c.ortak.temizle
EN_UZUN_MESAJ = hive.MESAJ_SINIR


class _Surec:
    """Çekirdeğin alt süreçleri konsol penceresi açmasın (pythonw); ortam süzgeci verildiyse claude oturumları
    yalnız süzülmüş ortamla açılır (Ajan Ofisi .env'i süreç ortamına yüklüyor; bağımsız panel yüklemiyor)."""

    def __init__(self, ortam: Callable[[], dict] | None = None) -> None:
        self._ortam = ortam

    def __getattr__(self, ad):
        return getattr(subprocess, ad)

    def run(self, *a, **k):
        k.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if self._ortam is not None and "env" not in k:
            k["env"] = self._ortam()
        return subprocess.run(*a, **k)


pano_topla.subprocess = _Surec()
otomasyon.subprocess = _Surec()


def ortam_suzgeci_kur(ortam: Callable[[], dict]) -> None:
    """Ajan Ofisi çağırır: hive.mesaj ve şef dağıtımının açtığı claude süreçleri bu ortamla koşar."""
    _c.ortak.subprocess = _Surec(ortam)


class PiperSes:
    """Sesli cevap: Piper (yerel, çevrimdışı, Türkçe; Görkem 2026-10-22). Metin bilgisayardan çıkmaz.
    Arayüz cevabı cümlelere böler, her cümle için bunu çağırır ve sıradakini çalarken bir sonrakini ister.
    Model veri/ses/ altında (gitignore). Yoksa ya da Piper kurulu değilse {hata, yedek: True}: arayüz Windows sesine düşer."""

    MODEL = KOK / "veri" / "ses" / "tr_TR-dfki-medium.onnx"
    CUMLE_SINIRI = 400

    def __init__(self) -> None:
        self._kilit = threading.Lock()
        self._ses = None
        self._hata = ""

    def hazirla(self) -> None:
        """Modeli arka planda yükler (onnxruntime ~1-2 sn); ilk cümle beklemesin."""
        threading.Thread(target=self._yukle, daemon=True).start()

    def _yukle(self):
        with self._kilit:
            if self._ses is None and not self._hata:
                try:
                    from piper import PiperVoice
                    self._ses = PiperVoice.load(str(self.MODEL))
                except Exception as hata:  # noqa: BLE001 — kurulu değil ya da model yok: arayüz yedeğe düşer
                    self._hata = f"Piper açılamadı ({type(hata).__name__})"
            return self._ses

    def seslendir(self, metin: str) -> dict:
        metin = " ".join(temizle(metin, self.CUMLE_SINIRI * 2).split())[:self.CUMLE_SINIRI]
        if not metin:
            return {"hata": "Boş metin."}
        ses = self._yukle()
        if ses is None:
            return {"hata": self._hata, "yedek": True}
        tampon = io.BytesIO()
        try:
            with self._kilit, wave.open(tampon, "wb") as wav:
                ses.synthesize_wav(metin, wav)
        except Exception as hata:  # noqa: BLE001
            return {"hata": f"Seslendirilemedi ({type(hata).__name__})", "yedek": True}
        return {"ses": "data:audio/wav;base64," + base64.b64encode(tampon.getvalue()).decode("ascii")}


def calisiyor_mu(son: dict | None, simdi: datetime | None = None) -> bool:
    """Son olay bir iş başlangıcıysa ve tazeyse ekip şu an çalışıyor sayılır."""
    if not son or son.get("olay") not in CALISMA_OLAYLARI or not son.get("zaman"):
        return False
    try:
        an = datetime.fromisoformat(son["zaman"])
    except ValueError:
        return False
    return 0 <= ((simdi or datetime.now()) - an).total_seconds() < CALISMA_TAZELIK


def pano_ozeti() -> dict:
    """Arayüzün ihtiyaç duyduğu alanlar; pano_kur zaten şemayla süzüyor (serbest metin yok)."""
    ekipler = []
    for e in pano_topla.pano_kur()["ekipler"]:
        son = e["olaylar"]["son_olay"]
        if calisiyor_mu(son):
            durum = "calisiyor"
        elif "hic_olay_yok" in e["uyarilar"]:
            durum = "olay_yok"
        elif "sessiz" in e["uyarilar"]:
            durum = "sessiz"
        else:
            durum = "bosta"
        ekipler.append({"anahtar": e["anahtar"], "ad": e["ad"], "bugun_olay": e["olaylar"]["bugun_olay"],
                        "son_olay": son, "durum": durum})
    h = pano_topla.hive_ozeti(datetime.now().date())
    hive_karti = {"bugun_olay": h["bugun_olay"], "son_olay": h["son_olay"], "calisan": h["calisan"],
                  "durum": "calisiyor" if h["calisan"] else "bosta"}
    return {"ekipler": ekipler, "hive": hive_karti, "zaman": datetime.now().strftime("%H:%M:%S")}


def gorev_ozeti(sinir: int = 8) -> list[dict]:
    """Son planlar, arayüz için: adım başına ekip, iş türü, durum ve kısa sonuç (temizlenmiş)."""
    planlar = []
    for p in defter.son_planlar(sinir):
        planlar.append({"id": p["id"], "ozet": temizle(p["ozet"], 120), "zaman": p["olusturma"][11:16],
                        "tarih": p["olusturma"][:10], "durum": defter.plan_durumu(p), "onay": p.get("onay") or "",
                        "adimlar": [{"id": g["id"], "ekip": g["ekip"], "is_turu": g["is_turu"], "durum": g["durum"],
                                     "yetki": g["yetki"], "ozet": temizle((g["sonuc"] or {}).get("ozet"), 220)}
                                    for g in p["gorevler"]]})
    return planlar


def canli_ozet() -> dict:
    """Panonun yanında: otomasyonlar (schtasks) ve görevler (defter). Hepsi kod, 0 token. Harcama panelde gösterilmez
    (Görkem 2026-10-22); sohbette "maliyet" komutu ve veri/ayna/olcum.md'de durur."""
    return {"otomasyonlar": otomasyon.otomasyonlar(), "gorevler": gorev_ozeti(), "politikalar": defter.politikalar()}


class HiveSohbeti:
    """Panelin sohbet durumu. `kapali()` None dönmüyorsa (kapı kapalı) her yöntem onu döner, çekirdeğe dokunmaz.
    Önceki oturumdan kalan öneri kartı ilk açık çağrıda okunur (kapı açılmadan Hive verisi okunmaz)."""

    def __init__(self, kapali: Callable[[], dict | None]) -> None:
        self._kapali = kapali
        self._kilit = threading.Lock()
        self._mesajlar: list[dict] = []
        self._is: str | None = None          # "mesaj" | "onay" | None
        self._is_basladi = 0.0
        self._oneri: dict | None = None
        self._oneri_okundu = False
        self._ekip_adlari: dict[str, str] = {}
        self._piper = PiperSes()

    def _kapi(self) -> dict | None:
        engel = self._kapali()
        if engel is None and not self._oneri_okundu:
            self._oneri_okundu = True
            self._piper.hazirla()   # kapı açılınca ses modeli arka planda yüklenir
            try:
                self._oneri = hive.bekleyen_oneri()
            except Exception:  # noqa: BLE001 — bozuk kayıt paneli açmayı engellemesin
                self._oneri = None
        return engel

    # pano
    def pano(self) -> dict:
        if self._kapi():
            return self._kapi()
        try:
            ozet = pano_ozeti()
        except Exception as hata:  # noqa: BLE001
            return {"hata": f"Pano okunamadı ({type(hata).__name__})."}
        self._ekip_adlari = {e["anahtar"]: e["ad"] for e in ozet["ekipler"]}
        try:
            ozet.update(canli_ozet())
        except Exception:  # noqa: BLE001 — defter/zamanlayıcı okunamazsa pano yine gelsin
            pass
        return ozet

    # sohbet
    def _ekle(self, kim: str, metin: str, kademe: str = "", ekip: str = "") -> None:
        etiket = {"kod": "kod", "opus": "Hive Mind", "hata": "hata", "arastir": "Web araştırması"}.get(kademe, "")
        if kademe == "sef":
            etiket = f"{self._ekip_adlari.get(ekip, ekip)} şefi"
        with self._kilit:
            self._mesajlar.append({"kim": kim, "metin": metin, "kademe": kademe, "etiket": etiket,
                                   "zaman": datetime.now().strftime("%H:%M")})
            del self._mesajlar[:-GECMIS_SINIRI]

    def _baslat(self, tur: str, is_, once=None) -> dict:
        """Tek iş kuralı: hive.mesaj ve hive.onayla aynı oturum/öneri dosyalarını paylaşır, aynı anda koşmaz.
        `once` (Görkem'in mesajı) iş başlamadan akışa düşer: arayüz modeli beklemeden günceller."""
        with self._kilit:
            if self._is:
                return {"hata": "Hive Mind şu an başka bir işte."}
            self._is, self._is_basladi = tur, time.time()
        if once:
            once()
        threading.Thread(target=is_, daemon=True).start()
        return {"tamam": True}

    def _bitir(self) -> None:
        with self._kilit:
            self._is = None

    def gonder(self, metin: str) -> dict:
        if self._kapi():
            return self._kapi()
        metin = temizle(metin, EN_UZUN_MESAJ).strip()
        if not metin:
            return {"hata": "Boş mesaj."}

        def once():
            self._ekle("gorkem", metin)

        def calis():
            try:
                sonuc = hive.mesaj(metin)
                self._ekle("hive", str(sonuc.get("cevap") or ""), str(sonuc.get("kademe") or ""),
                           str(sonuc.get("ekip") or ""))
                yeni = sonuc.get("sef_onerisi") or hive.bekleyen_oneri()   # onay bekleyen planlar silinmez
                with self._kilit:
                    self._oneri = yeni
            except Exception as hata:  # noqa: BLE001 — iş parçacığı sessizce ölmesin
                self._ekle("hive", f"Hata: {type(hata).__name__}", "hata")
            finally:
                self._bitir()

        return self._baslat("mesaj", calis, once)

    def _hedef(self, kimlik) -> dict | None:
        """Kart ya da görev listesindeki plan: kimlik verilmezse karttaki (en yeni bekleyen)."""
        with self._kilit:
            oneri = self._oneri
        try:
            kimlik = int(kimlik) if kimlik not in (None, "") else None
        except (TypeError, ValueError):
            return None
        if kimlik is None or (oneri and oneri.get("id") == kimlik):
            return oneri
        p = defter.plan(kimlik)
        if p is None or not any(g["durum"] == "onay_bekliyor" for g in p["gorevler"]):
            return None
        return hive.oneri_bilgisi(p)

    def onayla(self, kimlik=None) -> dict:
        if self._kapi():
            return self._kapi()
        oneri = self._hedef(kimlik)
        if not oneri:
            return {"hata": "Bekleyen öneri yok."}
        ad = self._ekip_adlari.get(oneri["ekip"], oneri["ekip"])

        def once():
            ne = f"{ad} şefine sor" if oneri.get("tur") == "sef" else \
                "web araştırması" if oneri.get("tur") == "arastir" else f"{len(oneri.get('adimlar') or [])} adımlı plan"
            self._ekle("gorkem", f"Onaylandı: #{oneri.get('id', '')} {ne}.")

        def calis():
            try:
                sonuc = hive.onayla(oneri.get("id"), "panel")
                self._ekle("hive", str(sonuc.get("cevap") or ""), str(sonuc.get("kademe") or ""),
                           str(sonuc.get("ekip") or oneri["ekip"]))
            except Exception as hata:  # noqa: BLE001
                self._ekle("hive", f"Hata: {type(hata).__name__}", "hata")
            finally:
                try:
                    yeni = hive.bekleyen_oneri()
                except Exception:  # noqa: BLE001
                    yeni = None
                with self._kilit:
                    self._oneri = yeni
                self._bitir()

        return self._baslat("onay", calis, once)

    def vazgec(self, kimlik=None) -> dict:
        if self._kapi():
            return self._kapi()
        with self._kilit:
            if self._is == "onay":
                return {"hata": "Şef zaten çalışıyor."}
        oneri = self._hedef(kimlik)
        if not oneri:
            return {"hata": "Bekleyen öneri yok."}
        try:
            defter.plan_iptal(oneri["id"], "Görkem vazgeçti")
        except ValueError:
            pass
        yeni = hive.bekleyen_oneri()
        with self._kilit:
            self._oneri = yeni
        self._ekle("gorkem", f"#{oneri['id']} önerisinden vazgeçildi.")
        return {"tamam": True}

    def yeni(self) -> dict:
        """hive.py --yeni ile aynı: oturum sıfırlanır; ekrandaki akış da temizlenir."""
        if self._kapi():
            return self._kapi()
        with self._kilit:
            if self._is:
                return {"hata": "Hive Mind çalışırken oturum sıfırlanamaz."}
            hive.OTURUM.unlink(missing_ok=True)
            self._mesajlar.clear()
        return {"tamam": True}

    def seslendir(self, metin: str) -> dict:
        """Tek cümle → WAV data-URL (Piper). Kapı kapalıyken çalışmaz."""
        if self._kapi():
            return self._kapi()
        return self._piper.seslendir(str(metin or ""))

    def akis(self, ofset: int = 0) -> dict:
        if self._kapi():
            return self._kapi()
        with self._kilit:
            try:
                ofset = max(0, min(int(ofset or 0), len(self._mesajlar)))
            except (TypeError, ValueError):
                ofset = 0
            oneri = self._oneri
            return {"mesajlar": self._mesajlar[ofset:], "toplam": len(self._mesajlar), "is": self._is,
                    "sure": int(time.time() - self._is_basladi) if self._is else 0,
                    "oneri": {**oneri, "ekip_ad": self._ekip_adlari.get(oneri["ekip"], oneri["ekip"])} if oneri else None}
