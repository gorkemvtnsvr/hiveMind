"""Sabah özeti (kod, 0 token): Hive Mind her sabah 08:30'da Görkem'e Telegram'dan kısa durum yollar.

  - ekiplerin durumu (pano), bugünün brifingi geldi mi
  - onay bekleyen planlar, dün biten / hata veren / bilgi bekleyen işler (görev defteri)
  - bugün sırada olan otomasyonlar (Görev Zamanlayıcı)
Gönderimi Spiderverse'ün kendi betiği yapar (agentWork/betikler/telegram_bot.py gonder): Hive Mind sır okumaz.
Metin argüman listesiyle gider, kabuk yok. Zamanlama: Görev Zamanlayıcı "\\hiveMind\\Sabah ozeti" (--kur).

  python betikler/sabah_ozeti.py [--deneme] [--kur]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import defter
import emirler
import otomasyon
from ortak import AGENTWORK, olay_yaz, temizle
from pano_topla import pano_kur

GOREV_ADI = "\\hiveMind\\Sabah ozeti"
SAAT = "08:30"
OZET_SINIR = 140
OTOMASYON_ADI = {"Sabah rutini": "Sabah rutini", "Sabah rutini kontrol": "Rutin kontrolü", "Aksam rutini": "Akşam rutini",
                 "Ekip toplantisi": "Ekip toplantısı", "Sabah ozeti": "Hive sabah özeti"}


def _kisa(metin: object) -> str:
    m = " ".join(temizle(metin, OZET_SINIR * 3).split())
    return m if len(m) <= OZET_SINIR else m[:OZET_SINIR - 1] + "…"


def ozet(simdi: datetime | None = None) -> str:
    simdi = simdi or datetime.now()
    bugun, dun = simdi.date(), simdi.date() - timedelta(days=1)
    adlar = {k: v.get("ad", k) for k, v in emirler.yukle().items()}
    satirlar = [f"Hive Mind · sabah özeti {bugun.strftime('%d.%m')}", ""]

    for e in pano_kur(bugun=bugun)["ekipler"]:
        uyari = ", ".join({"sessiz": "sessiz", "hic_olay_yok": "henüz olay yok"}.get(u, u) for u in e["uyarilar"])
        satirlar.append(f"• {e['ad']}: {uyari or 'çalışıyor'}")
    brifing = AGENTWORK / "veri" / "rapor" / f"{bugun.isoformat()}-telegram.md"
    satirlar.append("• Brifing: " + ("geldi" if brifing.exists() else "henüz gelmedi"))

    bekleyen = defter.bekleyen_planlar()
    if bekleyen:
        satirlar += ["", f"Onay bekleyen ({len(bekleyen)}):"]
        satirlar += [f"  #{p['id']} {_kisa(p['ozet'])} → \"onayla {p['id']}\"" for p in bekleyen[:5]]

    dunku = [g for p in defter.son_planlar(60) for g in p["gorevler"]
             if g["guncelleme"][:10] in (dun.isoformat(), bugun.isoformat()) and g["durum"] in ("tamam", "hata", "bilgi_gerekli")]
    if dunku:
        satirlar += ["", "Dün ve bu sabah biten işler:"]
        for g in dunku[:6]:
            s = g["sonuc"] or {}
            ek = f" → \"tekrar {g['id']}\"" if g["durum"] == "hata" else f" → \"bilgi {g['id']}: ...\"" \
                if g["durum"] == "bilgi_gerekli" else ""
            satirlar.append(f"  {adlar.get(g['ekip'], g['ekip'])} · {g['is_turu']}: {g['durum']}. {_kisa(s.get('ozet'))}{ek}")

    sirada = [o for o in otomasyon.otomasyonlar() if o["durum"] == "bekliyor" and o["saat"] > simdi.strftime("%H:%M")
              and o["ad"] != "Sabah ozeti"]
    if sirada:
        satirlar += ["", "Bugün sırada: " + ", ".join(f"{o['saat']} {OTOMASYON_ADI.get(o['ad'], o['ad'])}" for o in sirada)]
    return "\n".join(satirlar)


def gonder(metin: str) -> bool:
    try:
        s = subprocess.run([sys.executable, str(AGENTWORK / "betikler" / "telegram_bot.py"), "gonder", metin],
                           cwd=AGENTWORK / "betikler", capture_output=True, text=True, encoding="utf-8", timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return s.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def kur() -> int:
    """Görev Zamanlayıcı'ya her gün 08:30 (oturum açıkken, penceresiz pythonw) görev ekler; varsa günceller."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    komut = f'"{pythonw if pythonw.exists() else sys.executable}" "{Path(__file__).resolve()}"'
    s = subprocess.run(["schtasks", "/create", "/f", "/tn", GOREV_ADI, "/sc", "daily", "/st", SAAT, "/tr", komut],
                       capture_output=True, text=True, errors="replace")
    print((s.stdout or s.stderr).strip())
    return s.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--deneme", action="store_true", help="göndermeden ekrana yaz")
    ap.add_argument("--kur", action="store_true", help="Görev Zamanlayıcı'ya 08:30 görevini ekle")
    a = ap.parse_args()
    if a.kur:
        return kur()
    metin = ozet()
    if a.deneme:
        sys.stdout.reconfigure(encoding="utf-8")
        print(metin)
        return 0
    tamam = gonder(metin)
    olay_yaz("hive-sabah", "bitti" if tamam else "hata")
    return 0 if tamam else 1


if __name__ == "__main__":
    sys.exit(main())
