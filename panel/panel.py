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
Sohbet, öneri ve pano hive_kopru.py'dedir: Ajan Ofisi (agentWork/ofis/ofis.py) aynı modülü ve aynı arayuz/'u kullanır
(Görkem 2026-10-20: Ajan Ofisi'nin ana paneli Hive Mind). Dosya yolu ya da komut dışarıdan alınmaz. Uzun çağrılar
(hive.mesaj, hive.onayla) iş parçacığında koşar; arayüz akis() ile yoklar. Ağa açık port yok: pywebview yerel dosyayı
yalnız 127.0.0.1'den sunar.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
import types
from pathlib import Path

import webview

PANEL = Path(__file__).resolve().parent
sys.path.insert(0, str(PANEL))

# sohbet, öneri kartı, pano: Ajan Ofisi ile ORTAK çekirdek
from hive_kopru import AGENTWORK, VERI, HiveSohbeti, calisiyor_mu, olay_yaz, pano_ozeti  # noqa: E402,F401

KAPI_DOSYASI = VERI / "panel_kapi.json"                              # yalnız yanlış sayacı ve kilit
OFIS_KAPISI = AGENTWORK / "veri" / "ofis" / "panel_kapi.json"         # Ajan Ofisi paneli (salt okunur)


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


# --- köprü -------------------------------------------------------------------------------------------------
class Kopru:
    """JavaScript'in çağırabildiği tek nesne (pywebview js_api). Alt çizgili alanlar JS'e açılmaz.
    Sohbet, öneri ve pano hive_kopru.HiveSohbeti'nde (Ajan Ofisi de aynısını kullanır); burada kapı ve ses."""

    def __init__(self) -> None:
        self._kapi = Kapi()
        self._ses = Ses()
        self._ses.olay = lambda _ajan, olay, *a, **k: olay_yaz("hive", olay)   # "dinliyor" Hive günlüğüne
        self._sohbet = HiveSohbeti(self._kapali)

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

    # pano ve sohbet: ortak çekirdek
    def pano(self) -> dict:
        return self._sohbet.pano()

    def gonder(self, metin: str) -> dict:
        return self._sohbet.gonder(metin)

    def onayla(self, kimlik=None) -> dict:
        return self._sohbet.onayla(kimlik)

    def vazgec(self, kimlik=None) -> dict:
        return self._sohbet.vazgec(kimlik)

    def yeni(self) -> dict:
        return self._sohbet.yeni()

    def akis(self, ofset: int = 0) -> dict:
        return self._sohbet.akis(ofset)

    def seslendir(self, metin: str) -> dict:
        return self._sohbet.seslendir(metin)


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
