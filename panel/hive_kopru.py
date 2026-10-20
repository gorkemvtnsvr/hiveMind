"""Hive Mind köprü çekirdeği: sohbet akışı, şef önerisi kartı ve pano (0 token). TEK KAYNAK, iki giriş noktası:

  panel/panel.py            → bağımsız Hive Mind penceresi (kendi kapısı; hive_paneli.cmd)
  agentWork/ofis/ofis.py    → Ajan Ofisi'nin ana paneli (Ajan Ofisi'nin kapısı; arayüz bu klasörün arayuz/'u)

Kapı bu modülde değil: HiveSohbeti'ne `kapali` çağrısı verilir; kapı kapalıyken hiçbir yöntem çekirdeğe dokunmaz.
Çekirdek (betikler/hive.py ve yardımcıları) `ortak` adlı bir modülle gelir. Ajan Ofisi'nin de aynı adlı (ve .env'i
süreç ortamına yükleyen) bir `ortak` modülü olduğundan içe aktarma yalıtılır (cekirdek_yukle): ev sahibinin
modülleri bir kenara alınır, çekirdek yüklenir, sonra ev sahibininkiler geri konur ve sys.path eski haline döner.
Dosya yolu ya da komut dışarıdan alınmaz. Uzun çağrılar (hive.mesaj, hive.onayla) iş parçacığında koşar.
"""
from __future__ import annotations

import importlib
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
CEKIRDEK_ADLARI = ("ortak", "hive", "pano_topla", "araclar_mcp", "baglam", "dagit")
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
            cekirdek = types.SimpleNamespace(hive=hive, pano_topla=sys.modules["pano_topla"],
                                             araclar_mcp=sys.modules["araclar_mcp"], ortak=sys.modules["ortak"])
        finally:
            sys.path[:] = onceki_yol
            for ad in CEKIRDEK_ADLARI:
                sys.modules.pop(ad, None)
            sys.modules.update(saklanan)
    return cekirdek


_c = cekirdek_yukle()
hive = _c.hive
pano_topla = _c.pano_topla
BEKLEYEN = _c.araclar_mcp.BEKLEYEN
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


def ortam_suzgeci_kur(ortam: Callable[[], dict]) -> None:
    """Ajan Ofisi çağırır: hive.mesaj ve şef dağıtımının açtığı claude süreçleri bu ortamla koşar."""
    _c.ortak.subprocess = _Surec(ortam)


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
    return {"ekipler": ekipler, "zaman": datetime.now().strftime("%H:%M:%S")}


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

    def _kapi(self) -> dict | None:
        engel = self._kapali()
        if engel is None and not self._oneri_okundu:
            self._oneri_okundu = True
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
        return ozet

    # sohbet
    def _ekle(self, kim: str, metin: str, kademe: str = "", ekip: str = "") -> None:
        etiket = {"kod": "kod", "opus": "Hive Mind", "hata": "hata"}.get(kademe, "")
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
            with self._kilit:
                self._oneri = None   # hive.mesaj önceki öneriyi siler: kart da kalkar

        def calis():
            try:
                sonuc = hive.mesaj(metin)
                self._ekle("hive", str(sonuc.get("cevap") or ""), str(sonuc.get("kademe") or ""))
                with self._kilit:
                    self._oneri = sonuc.get("sef_onerisi") or None
            except Exception as hata:  # noqa: BLE001 — iş parçacığı sessizce ölmesin
                self._ekle("hive", f"Hata: {type(hata).__name__}", "hata")
            finally:
                self._bitir()

        return self._baslat("mesaj", calis, once)

    def onayla(self) -> dict:
        if self._kapi():
            return self._kapi()
        with self._kilit:
            oneri = self._oneri
        if not oneri:
            return {"hata": "Bekleyen öneri yok."}

        def once():
            self._ekle("gorkem", f"Onaylandı: {self._ekip_adlari.get(oneri['ekip'], oneri['ekip'])} şefine sor.")

        def calis():
            try:
                sonuc = hive.onayla()
                self._ekle("hive", str(sonuc.get("cevap") or ""), str(sonuc.get("kademe") or ""), oneri["ekip"])
            except Exception as hata:  # noqa: BLE001
                self._ekle("hive", f"Hata: {type(hata).__name__}", "hata")
            finally:
                with self._kilit:
                    self._oneri = None
                self._bitir()

        return self._baslat("onay", calis, once)

    def vazgec(self) -> dict:
        if self._kapi():
            return self._kapi()
        with self._kilit:
            if self._is == "onay":
                return {"hata": "Şef zaten çalışıyor."}
            self._oneri = None
        BEKLEYEN.unlink(missing_ok=True)
        self._ekle("gorkem", "Şef önerisinden vazgeçildi.")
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
