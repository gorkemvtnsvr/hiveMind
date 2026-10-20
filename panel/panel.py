"""Hive Mind paneli: Görkem'in Hive Mind'la konuştuğu masaüstü penceresi (pywebview + yerel HTML).

  python panel/panel.py            → pencere açılır (önce parola)
  panel/arayuz/index.html?demo=1  → tarayıcıda örnek verilerle (geliştirme, köprü yok)

Kapı: Ajan Ofisi Şef paneliyle AYNI doğrulama (agentWork/betikler/telegram_kapi.py: parola_dogru, sifre_dene, kilitli;
3 yanlışta 1 saat kilit). Parola özeti yalnız o modülün kendi fonksiyonunca okunur; bu dosya hiçbir sır dosyasına
dokunmaz. Yanlış sayacı ve kilit Hive Mind'ın kendi alanında (veri/panel_kapi.json) durur; Ajan Ofisi paneli
kilitliyse bu panel de kilitli sayılır (o dosya yalnız okunur).

Ses (Görkem 2026-10-20): bas-konuş, Ajan Ofisi Şef panelinin AYNI Ses sınıfıyla (sounddevice + yerel faster-whisper,
kayıt bellekte, diske yazılmaz). Mikrofon yalnız düğmeyle açılır; uyandırma kelimesi ve sürekli dinleme yok.
Sesli cevap arayüzde, WebView2'nin speechSynthesis'i ile (Windows'un yerel sesi; ek paket yok).

Köprü JS'e şunları açar: kapı, pano (0 token), mesaj gönder, şef önerisini onayla/vazgeç, oturumu sıfırla, ses kaydı.
Dosya yolu ya da komut dışarıdan alınmaz. Uzun çağrılar (hive.mesaj, hive.onayla) iş parçacığında koşar;
arayüz akis() ile yoklar. Ağa açık port yok: pencere yerel dosyayı açar.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
import types
from datetime import datetime
from pathlib import Path

import webview

PANEL = Path(__file__).resolve().parent
KOK = PANEL.parent
sys.path.insert(0, str(KOK / "betikler"))

import hive  # noqa: E402  (çekirdek; dokunulmaz)
import pano_topla  # noqa: E402
from araclar_mcp import BEKLEYEN  # noqa: E402
from ortak import AGENTWORK, VERI, olay_yaz, temizle  # noqa: E402

KAPI_DOSYASI = VERI / "panel_kapi.json"                              # yalnız yanlış sayacı ve kilit
OFIS_KAPISI = AGENTWORK / "veri" / "ofis" / "panel_kapi.json"         # Ajan Ofisi paneli (salt okunur)
CALISMA_OLAYLARI = {"basladi", "panel_dusunuyor", "toplanti_basladi", "toplantida"}
CALISMA_TAZELIK = 60 * 60     # "basladi" bu kadar eskiyse çalışıyor sayılmaz (Ajan Ofisi'ndeki SESSIZ_SINIR)
GECMIS_SINIRI = 200           # bellekte tutulan sohbet mesajı
EN_UZUN_MESAJ = hive.MESAJ_SINIR


# --- Ajan Ofisi modülleri: aynı parola doğrulaması ve aynı yerel Whisper -------------------------------------
def _sef_paneli_modulu() -> types.ModuleType:
    """agentWork/ofis/sef_paneli.py'yi (ve onun içe aktardığı betikler/telegram_kapi.py'yi) yükler.
    İkisi de `from ortak import ...` yapar; Hive Mind'ın da `ortak` adlı modülü olduğundan ve agentWork'ün ortak.py'si
    .env'i süreç ortamına yüklediğinden, içe aktarma süresince yerine yalnız yolları taşıyan bir saplama konur.
    Böylece .env hiç yüklenmez; parola özetini yalnız telegram_kapi'nin kendi parola_dogru() fonksiyonu okur.
    sef_paneli'nin sys.path'e eklediği agentWork/betikler yükleme sonrası çıkarılır (Hive modülleri karışmasın)."""
    saplama = types.ModuleType("ortak")
    saplama.SIRLAR = AGENTWORK / "secrets"
    saplama.VERI = AGENTWORK / "veri"
    saplama.ortam = lambda ad, varsayilan=None: varsayilan     # kapı ve ses fonksiyonları ortam değişkeni kullanmaz
    saplama.olay_yaz = lambda *a, **k: None                    # agentWork'ün olay günlüğüne yazılmaz
    onceki_yol = list(sys.path)
    onceki = sys.modules.get("ortak")
    sys.modules["ortak"] = saplama
    try:
        tanim = importlib.util.spec_from_file_location("agentwork_sef_paneli", AGENTWORK / "ofis" / "sef_paneli.py")
        modul = importlib.util.module_from_spec(tanim)
        tanim.loader.exec_module(modul)
    finally:
        sys.path[:] = onceki_yol
        if onceki is not None:
            sys.modules["ortak"] = onceki
        else:
            sys.modules.pop("ortak", None)
    return modul


_sef_paneli = _sef_paneli_modulu()
kapi = _sef_paneli.kapi        # agentWork/betikler/telegram_kapi.py
Ses = _sef_paneli.Ses          # bas-konuş: sounddevice + yerel faster-whisper (Türkçe)


def _json_oku(yol: Path) -> dict:
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
        return veri if isinstance(veri, dict) else {}
    except (OSError, ValueError):
        return {}


def _json_yaz(yol: Path, veri: dict) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_suffix(".tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, yol)


class Kapi:
    """Açılışta bir kez parola (Ajan Ofisi sef_paneli.Kapi ile aynı davranış). Oturum bellekte; sayaç ve kilit diskte,
    uygulamayı yeniden açmak kilidi kaldırmaz."""

    def __init__(self) -> None:
        self.acik = False

    @staticmethod
    def _kilit_bitisi() -> float:
        """Kendi kilidimiz ya da Ajan Ofisi panelinin kilidi: hangisi daha geç biterse (acil kilit süresizdir)."""
        bitis = 0.0
        for d in (_json_oku(KAPI_DOSYASI), _json_oku(OFIS_KAPISI)):
            if kapi.kilitli(d):
                bitis = max(bitis, float("inf") if d.get("acil_kilit") else float(d.get("kilit_bitis", 0)))
        return bitis

    def durum(self) -> dict:
        d = _json_oku(KAPI_DOSYASI)
        bitis = self._kilit_bitisi()
        kilitli = bitis > time.time()
        kilit_dk = 0
        if kilitli:
            kilit_dk = 999 if bitis == float("inf") else max(0, int((bitis - time.time()) / 60) + 1)
        return {"acik": self.acik, "kurulu": kapi.parola_kurulu(), "kilitli": kilitli, "kilit_dk": kilit_dk,
                "kalan_hak": kapi.YANLIS_SINIRI - int(d.get("yanlis", 0))}

    def ac(self, parola: str) -> dict:
        if self.acik:
            return self.durum()
        if self._kilit_bitisi() > time.time():
            return {**self.durum(), "sonuc": "kilitli"}
        d = _json_oku(KAPI_DOSYASI)
        sonuc = kapi.sifre_dene(d, str(parola or "")[:200])
        for alan in ("oturum", "son_hareket", "bekleyen"):   # panelin oturumu bellekte; dosyada yalnız sayaç ve kilit
            d.pop(alan, None)
        _json_yaz(KAPI_DOSYASI, d)
        if sonuc == "acildi":
            self.acik = True
            olay_yaz("panel", "acildi")
        else:
            olay_yaz("panel", "yanlis_sifre" if sonuc == "yanlis" else "kapi_kilitlendi")
        return {**self.durum(), "sonuc": sonuc}


# --- pano (0 token) ----------------------------------------------------------------------------------------
class _GizliSurec:
    """pano_topla'nın git çağrısı pythonw altında her yenilemede konsol penceresi açmasın (modül değişmeden)."""

    def __getattr__(self, ad):
        return getattr(subprocess, ad)

    @staticmethod
    def run(*a, **k):
        k.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return subprocess.run(*a, **k)


pano_topla.subprocess = _GizliSurec()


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


# --- köprü -------------------------------------------------------------------------------------------------
class Kopru:
    """JavaScript'in çağırabildiği tek nesne (pywebview js_api). Alt çizgili alanlar JS'e açılmaz."""

    def __init__(self) -> None:
        self._kapi = Kapi()
        self._ses = Ses()
        self._ses.olay = lambda _ajan, olay, *a, **k: olay_yaz("hive", olay)   # "dinliyor" Hive günlüğüne
        self._kilit = threading.Lock()
        self._mesajlar: list[dict] = []
        self._is: str | None = None          # "mesaj" | "onay" | None
        self._is_basladi = 0.0
        self._oneri: dict | None = None
        self._ekip_adlari: dict[str, str] = {}
        try:
            self._oneri = hive.bekleyen_oneri()   # önceki oturumdan kalan öneri kartı
        except Exception:  # noqa: BLE001 — bozuk kayıt paneli açmayı engellemesin
            self._oneri = None

    # kapı
    def kapi_durum(self) -> dict:
        return self._kapi.durum()

    def kapi_ac(self, parola: str) -> dict:
        sonuc = self._kapi.ac(parola)
        if sonuc.get("acik"):
            self._ses.hazirla()   # Whisper (~500 MB bellek) yalnız kapı açılınca, arka planda yüklenir
        return sonuc

    def _kapali(self) -> dict | None:
        return None if self._kapi.acik else {"hata": "Panel kilitli.", "kilitli": True}

    # ses: bas-konuş (Ajan Ofisi Şef paneliyle aynı Ses sınıfı). Mikrofon yalnız düğmeyle açılır.
    def ses_durum(self) -> dict:
        return self._kapali() or self._ses.durum()

    def ses_basla(self) -> dict:
        return self._kapali() or self._ses.basla()

    def ses_bitir(self) -> dict:
        """Kaydı kapatır ve yazıya döker (birkaç saniye sürer; pywebview bunu ayrı iş parçacığında çağırır)."""
        return self._kapali() or self._ses.bitir()

    def ses_iptal(self) -> dict:
        return self._kapali() or self._ses.iptal()

    # pano
    def pano(self) -> dict:
        if self._kapali():
            return self._kapali()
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
        if self._kapali():
            return self._kapali()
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
        if self._kapali():
            return self._kapali()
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
        if self._kapali():
            return self._kapali()
        with self._kilit:
            if self._is == "onay":
                return {"hata": "Şef zaten çalışıyor."}
            self._oneri = None
        BEKLEYEN.unlink(missing_ok=True)
        self._ekle("gorkem", "Şef önerisinden vazgeçildi.")
        return {"tamam": True}

    def yeni(self) -> dict:
        """hive.py --yeni ile aynı: oturum sıfırlanır; ekrandaki akış da temizlenir."""
        if self._kapali():
            return self._kapali()
        with self._kilit:
            if self._is:
                return {"hata": "Hive Mind çalışırken oturum sıfırlanamaz."}
            hive.OTURUM.unlink(missing_ok=True)
            self._mesajlar.clear()
        return {"tamam": True}

    def akis(self, ofset: int = 0) -> dict:
        if self._kapali():
            return self._kapali()
        with self._kilit:
            try:
                ofset = max(0, min(int(ofset or 0), len(self._mesajlar)))
            except (TypeError, ValueError):
                ofset = 0
            oneri = self._oneri
            return {"mesajlar": self._mesajlar[ofset:], "toplam": len(self._mesajlar), "is": self._is,
                    "sure": int(time.time() - self._is_basladi) if self._is else 0,
                    "oneri": {**oneri, "ekip_ad": self._ekip_adlari.get(oneri["ekip"], oneri["ekip"])} if oneri else None}


def _windows_kimligi() -> None:
    """Görev çubuğu pencereyi pythonw olarak değil "Hive Mind" olarak gruplasın."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Gorkem.HiveMind")
        except (AttributeError, OSError):
            pass


def main() -> int:
    _windows_kimligi()
    kopru = Kopru()
    pencere = webview.create_window("Hive Mind", str(PANEL / "arayuz" / "index.html"), js_api=kopru,
                                    width=1400, height=860, min_size=(980, 640), background_color="#07090d")
    pencere.events.closed += lambda: kopru._ses.iptal()   # pencere kapanınca mikrofon açık kalmasın
    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
