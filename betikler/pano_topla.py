"""Ortak durum panosu: her ekibin son durumunu koddan çıkarıp tek dosyada birleştirir. 0 token.

Ekipler `..\\agentWork\\ayarlar\\atolyeler.json` kaydından okunur. Ekip klasörleri salt okunur.
Yalnız şema alanları taşınır, serbest metin taşınmaz (anayasa 3):
  - olaylar: veri/olaylar/<tarih>.jsonl → bugünkü olay sayısı, son olayın zamanı/ajanı/türü (ayrinti alanı atılır)
  - karar tahtası: kararlar/tahta.json → tarih, karar sayısı (karar metinleri ekip içinde kalır)
  - git: son commit tarihi
Çıktı: veri/durum_panosu.json (atomik yazım).

  python betikler/pano_topla.py [--yazdir]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
KAYIT = KOK.parent / "agentWork" / "ayarlar" / "atolyeler.json"
CIKTI = KOK / "veri" / "durum_panosu.json"

ANAHTAR_DESENI = re.compile(r"^[a-z]{2,20}$")
KISA_AD = re.compile(r"^[a-z0-9çğıöşü_\-]{1,40}$")   # ajan ve olay adları; uymayan "?" olur
TARIH_DESENI = re.compile(r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}([+-]\d{2}:\d{2}|Z)?)?")
SESSIZ_GUN = 2   # bu kadar gün olay yoksa uyarı


def kisa(deger: object) -> str:
    metin = str(deger or "")
    return metin if KISA_AD.fullmatch(metin) else "?"


def tarih_mi(deger: object) -> str | None:
    """Yalnız gerçek ISO tarih ya da tarih-saat geçer; serbest metin ve takvimde olmayan gün None olur."""
    metin = str(deger or "")
    if not TARIH_DESENI.fullmatch(metin):
        return None
    try:
        datetime.fromisoformat(metin)
    except ValueError:
        return None
    return metin[:19]


def ekipleri_oku(kayit: Path = KAYIT) -> list[dict]:
    """Geçerli ekipler: anahtar deseni tutan ve klasörü var olan kayıtlar."""
    try:
        ham = json.loads(kayit.read_text(encoding="utf-8")).get("atolyeler") or []
    except (OSError, ValueError, AttributeError):
        return []
    ekipler, gorulen = [], set()
    for k in ham if isinstance(ham, list) else []:
        if not isinstance(k, dict):
            continue
        anahtar = str(k.get("anahtar") or "")
        if not ANAHTAR_DESENI.fullmatch(anahtar) or anahtar in gorulen:
            continue
        klasor = (kayit.parent.parent / str(k.get("klasor") or ".")).resolve()
        if not klasor.is_dir():
            continue
        gorulen.add(anahtar)
        ekipler.append({"anahtar": anahtar, "ad": str(k.get("ad") or anahtar)[:40], "klasor": klasor})
    return ekipler


def olay_ozeti(klasor: Path, bugun: date) -> dict:
    dizin = klasor / "veri" / "olaylar"
    dosyalar = sorted(dizin.glob("*.jsonl")) if dizin.is_dir() else []
    ozet = {"bugun_olay": 0, "son_olay": None}
    for dosya in reversed(dosyalar):
        try:
            satirlar = dosya.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        kayitlar = []
        for satir in satirlar:
            try:
                k = json.loads(satir)
            except ValueError:
                continue
            if isinstance(k, dict) and tarih_mi(k.get("zaman")):
                kayitlar.append(k)
        if not kayitlar:
            continue
        if dosya.stem == bugun.isoformat():
            ozet["bugun_olay"] = len(kayitlar)
        son = kayitlar[-1]
        ozet["son_olay"] = {"zaman": tarih_mi(son.get("zaman")), "ajan": kisa(son.get("ajan")),
                            "olay": kisa(son.get("olay"))}
        break
    return ozet


HIVE_AJANLARI = ("ultron", "vision")   # Hive Mind'ın kendi alt ajanları (kanca: betikler/olay_kancasi.py)
ACIK_TAZELIK = timedelta(hours=1)       # bundan eski "basladi" yarım kalmış sayılır (hive_kopru.CALISMA_TAZELIK)


def hive_ozeti(bugun: date, simdi: datetime | None = None, klasor: Path = KOK) -> dict:
    """Ultron ve Vision'ın bugünkü olayları. Paralel çalışmada ilki bitince kart sönmesin diye son olaya değil
    açık iş sayısına bakılır: ajan başına taze "basladi" − "bitti"."""
    simdi = simdi or datetime.now()
    ozet = {"bugun_olay": 0, "son_olay": None, "calisan": []}
    try:
        satirlar = (klasor / "veri" / "olaylar" / f"{bugun.isoformat()}.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return ozet
    acik: dict[str, list[datetime]] = {a: [] for a in HIVE_AJANLARI}
    for satir in satirlar:
        try:
            k = json.loads(satir)
        except ValueError:
            continue
        zaman = tarih_mi(k.get("zaman")) if isinstance(k, dict) else None
        if not zaman or k.get("ajan") not in HIVE_AJANLARI:
            continue
        ozet["bugun_olay"] += 1
        ozet["son_olay"] = {"zaman": zaman, "ajan": k["ajan"], "olay": kisa(k.get("olay"))}
        if k.get("olay") == "basladi":
            acik[k["ajan"]].append(datetime.fromisoformat(zaman))
        elif k.get("olay") == "bitti" and acik[k["ajan"]]:
            acik[k["ajan"]].pop(0)
    ozet["calisan"] = [a for a in HIVE_AJANLARI if any(simdi - t < ACIK_TAZELIK for t in acik[a])]
    return ozet


def tahta_ozeti(klasor: Path) -> dict | None:
    try:
        tahta = json.loads((klasor / "kararlar" / "tahta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(tahta, dict):
        return None
    kararlar = tahta.get("kararlar")
    return {"tarih": tarih_mi(tahta.get("tarih")), "karar_sayisi": len(kararlar) if isinstance(kararlar, list) else 0}


def son_commit(klasor: Path) -> str | None:
    if not (klasor / ".git").exists():
        return None
    try:
        cikti = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(klasor), "log", "-1", "--format=%cI"],
                               capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return tarih_mi(cikti.strip())


def uyarilar(ekip: dict, bugun: date) -> list[str]:
    sonuc = []
    son = ekip["olaylar"]["son_olay"]
    if son is None:
        sonuc.append("hic_olay_yok")
    elif date.fromisoformat(son["zaman"][:10]) < bugun - timedelta(days=SESSIZ_GUN):
        sonuc.append("sessiz")
    return sonuc


def pano_kur(kayit: Path = KAYIT, bugun: date | None = None) -> dict:
    bugun = bugun or date.today()
    ekipler = []
    for e in ekipleri_oku(kayit):
        durum = {"anahtar": e["anahtar"], "ad": e["ad"], "olaylar": olay_ozeti(e["klasor"], bugun),
                 "karar_tahtasi": tahta_ozeti(e["klasor"]), "son_commit": son_commit(e["klasor"])}
        durum["uyarilar"] = uyarilar(durum, bugun)
        ekipler.append(durum)
    return {"olusturuldu": datetime.now().isoformat(timespec="seconds"), "ekipler": ekipler}


def yaz(pano: dict, cikti: Path = CIKTI) -> None:
    cikti.parent.mkdir(parents=True, exist_ok=True)
    gecici = cikti.with_suffix(".tmp")
    gecici.write_text(json.dumps(pano, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, cikti)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--yazdir", action="store_true", help="panoyu ekrana da yaz")
    a = ap.parse_args()
    pano = pano_kur()
    if not pano["ekipler"]:
        print("Ekip bulunamadı: atolyeler.json okunamadı ya da klasörler yok.")
        return 1
    yaz(pano)
    for e in pano["ekipler"]:
        son = e["olaylar"]["son_olay"]
        print(f"{e['ad']}: bugün {e['olaylar']['bugun_olay']} olay · son {son['zaman'] if son else '-'}"
              f" · commit {e['son_commit'] or '-'} · {','.join(e['uyarilar']) or 'tamam'}")
    if a.yazdir:
        print(json.dumps(pano, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
