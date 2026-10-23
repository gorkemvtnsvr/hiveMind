"""Günlük otomasyonlar: Windows Görev Zamanlayıcı'daki ekip görevleri (schtasks, salt okuma, 0 token).

Panelin "Günlük otomasyonlar" listesi buradan beslenir. Yalnız KLASORLER altındaki görevler okunur; komut satırı,
çalıştıran kullanıcı gibi alanlar taşınmaz (yalnız ad, sonraki/son çalışma ve sonuç kodu).
schtasks /v CSV sütunları yerelden bağımsız sıradadır: 1 ad, 2 sonraki, 3 durum, 5 son çalışma, 6 son sonuç.
"""
from __future__ import annotations

import csv
import io
import subprocess
import time
from datetime import datetime

KLASORLER = {"\\agentWork\\": "orumcek", "\\hiveMind\\": "hive"}
ONBELLEK_SURE = 60
TARIH_BICIMLERI = ("%d.%m.%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S")
_onbellek: dict = {"zaman": 0.0, "liste": []}


def _tarih(metin: str) -> datetime | None:
    for bicim in TARIH_BICIMLERI:
        try:
            return datetime.strptime(metin.strip(), bicim)
        except ValueError:
            continue
    return None


def ayristir(csv_metni: str, simdi: datetime | None = None) -> list[dict]:
    simdi = simdi or datetime.now()
    gorevler: dict[str, dict] = {}
    for satir in csv.reader(io.StringIO(csv_metni)):
        if len(satir) < 7 or satir[1] == "TaskName":
            continue
        klasor = next((k for k in KLASORLER if satir[1].startswith(k)), None)
        if klasor is None or satir[1] in gorevler:     # aynı görevin birden fazla tetikleyicisi: ilki yeter
            continue
        sonraki, son = _tarih(satir[2]), _tarih(satir[5])
        if son and son.year < 2001:   # hiç çalışmamış görev: Windows 30.11.1999 yer tutucusu yazar
            son = None
        saat = (sonraki or son)
        if saat is None:
            continue
        calisiyor = satir[3].strip().lower() in ("running", "çalışıyor")
        durum = "calisiyor" if calisiyor else "gecti" if son and son.date() == simdi.date() else "bekliyor"
        gorevler[satir[1]] = {"ad": satir[1][len(klasor):][:60], "ekip": KLASORLER[klasor],
                              "saat": saat.strftime("%H:%M"), "sonraki": sonraki.isoformat() if sonraki else None,
                              "son": son.isoformat() if son else None,
                              "basarili": satir[6].strip() in ("0", "0x0") if son else None, "durum": durum}
    return sorted(gorevler.values(), key=lambda g: g["saat"])


def otomasyonlar() -> list[dict]:
    if time.time() - _onbellek["zaman"] < ONBELLEK_SURE:
        return _onbellek["liste"]
    try:
        s = subprocess.run(["schtasks", "/query", "/fo", "csv", "/v"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        liste = ayristir(s.stdout)
    except (OSError, subprocess.SubprocessError):
        liste = []
    _onbellek.update(zaman=time.time(), liste=liste)
    return liste


if __name__ == "__main__":
    import json
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(otomasyonlar(), ensure_ascii=False, indent=1))
