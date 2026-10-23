"""Plan yürütücü: Görkem'in onayladığı planı KOD çalıştırır (HuggingGPT/Conductor dersi).

  - Bağımlılığı çözülen adımlar paralel koşar (en fazla PARALEL); bağımlı adım yalnız bağımlılıkları "tamam"
    olunca başlar. Bağımlılığı hata/iptal/bilgi_gerekli olan adım iptal edilir.
  - Her adım yalnız kendi bağımlılıklarının özetini görür (Conductor access_list): şefe tüm konuşma gitmez.
  - Hata sınıfı (hatalar.siniflandir): yeniden → geri çekilmeyle tekrar, kalici → dur, sor → bilgi_gerekli.
  - Onay kimliği olmayan plan çalışmaz.
  - betik: Örümcek'in kendi rutin betikleri. Komutlar BURADA sabittir; ayar dosyası komut taşımaz.

  python betikler/yurut.py <plan_id>    (onaylı planı elle sürdürür; normalde hive.py --onayla çağırır)
"""
from __future__ import annotations

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import dagit
import defter
import emirler
from hatalar import BEKLEMELER, DENEME_SINIRI, siniflandir
from ortak import AGENTWORK, olay_yaz, temizle

PARALEL = 3
RUTIN_KILIT_OMRU = 60 * 60   # sabah_rutini.ps1 ile aynı: 60 dk'dan eski kilit ölü sayılır
KAPSAM_YALNIZ = {"posta": "posta", "arastirma": "arastirma", "sosyal": "sosyal"}
SURECSIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


# ---------------------------------------------------------------- betikler (Örümcek'in kodu, sabit komutlar)
def _rutin_calisiyor() -> bool:
    try:
        return time.time() - (AGENTWORK / "veri" / "rutin.kilit").stat().st_mtime < RUTIN_KILIT_OMRU
    except OSError:
        return False


def _sabah_rutini(alanlar: dict) -> dict:
    if _rutin_calisiyor():
        return {"durum": "hata", "ozet": "Sabah rutini zaten çalışıyor; bitince yeniden dene."}
    kapsam = alanlar.get("kapsam", "tam")
    # Ajan Ofisi'nin elle turuyla aynı: tam tur -Zorla, tek ajan -Yalniz <kapsam>
    ek = ["-Yalniz", KAPSAM_YALNIZ[kapsam]] if kapsam in KAPSAM_YALNIZ else ["-Zorla"]
    subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                      "-File", str(AGENTWORK / "betikler" / "sabah_rutini.ps1"), *ek], cwd=AGENTWORK,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=SURECSIZ)
    return {"durum": "tamam", "onay_bekleyen": [],
            "ozet": f"Sabah rutini başlatıldı (kapsam: {kapsam}). Arka planda 20-40 dk sürer; brifing Telegram'a gelir."}


def _toplanti(_: dict) -> dict:
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pythonw if pythonw.exists() else sys.executable), str(AGENTWORK / "betikler" / "toplanti.py"),
                      "--kaynak", "panel"], cwd=AGENTWORK, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=SURECSIZ)
    return {"durum": "tamam", "onay_bekleyen": [],
            "ozet": "Ekip toplantısı hazırlanıyor (arka planda). Sonuç Ajan Ofisi'nin toplantı listesinde görünür."}


BETIKLER = {"sabah_rutini": _sabah_rutini, "toplanti": _toplanti}


# ---------------------------------------------------------------- tek adım
def _calistir(g: dict, tanim: dict, onay: dict, onceki: dict[str, str]) -> tuple[dict, dict | None]:
    tur, alanlar = tanim["calistirici"], g["alanlar"]
    if tur == "sef_okur":
        return dagit.sef_oturumu(g["ekip"], alanlar.get("istek", ""), float(tanim.get("butce_usd") or 2), onceki)
    if tur == "web":
        return dagit.arastir_oturumu(alanlar.get("konu", ""), float(tanim.get("butce_usd") or 1))
    if tur == "sef_yazar":
        return dagit.emir_oturumu(g["ekip"], g["is_turu"], tanim, alanlar, onay, onceki, g.get("ek_bilgi") or "")
    if tur == "betik" and tanim.get("betik") in BETIKLER:
        olay_yaz(f"hive-{tanim['betik']}", "basladi")
        try:
            ozet = BETIKLER[tanim["betik"]](alanlar)
        except OSError as hata:
            return {"is_error": True, "result": f"betik başlatılamadı ({type(hata).__name__})"}, None
        return {"is_error": ozet["durum"] != "tamam", "result": ozet["ozet"]}, ozet
    return {"is_error": True, "subtype": "error_during_execution", "result": "tanımsız çalıştırıcı"}, None


def gorev_yurut(g: dict, onay: dict, onceki: dict[str, str], uyku=None) -> dict:
    tanim = emirler.is_tanimi(g["ekip"], g["is_turu"])
    defter.gecis(g["id"], "calisiyor")
    if tanim is None or not tanim.get("acik"):
        return defter.gecis(g["id"], "hata", hata_sinifi="kalici",
                            sonuc={"durum": "hata", "ozet": "İş türü artık tanımlı ya da açık değil."})
    for deneme in range(1, DENEME_SINIRI + 1):
        sonuc, ozet = _calistir(g, tanim, onay, onceki)
        sinif = siniflandir(sonuc, ozet)
        if sinif is None:
            return defter.gecis(g["id"], "tamam", sonuc=ozet, deneme=deneme)
        if sinif == "sor":
            return defter.gecis(g["id"], "bilgi_gerekli", sonuc=ozet, hata_sinifi="sor", deneme=deneme)
        if sinif == "kalici" or deneme == DENEME_SINIRI:
            neden = (ozet or {}).get("ozet") or temizle(sonuc.get("result") or sonuc.get("subtype"), 200) \
                or "şemaya uymayan cevap"
            return defter.gecis(g["id"], "hata", hata_sinifi=sinif, deneme=deneme,
                                sonuc={"durum": "hata", "ozet": f"{'Kalıcı hata' if sinif == 'kalici' else '3 denemede olmadı'}: {neden}",
                                       "onay_bekleyen": (ozet or {}).get("onay_bekleyen", [])})
        (uyku or time.sleep)(BEKLEMELER[deneme - 1])
    raise AssertionError("ulaşılmaz")


# ---------------------------------------------------------------- plan
def plan_yurut(plan_id: int, uyku=None) -> dict:
    p = defter.plan(plan_id)
    if p is None:
        raise ValueError("plan yok")
    if not p.get("onay"):
        raise ValueError("plan onaylanmamış")
    onay = {"kimlik": p["onay"], "zaman": p["onay_zamani"], "kanal": p["onay_kanali"]}
    olay_yaz("hive-plan", "basladi")
    with ThreadPoolExecutor(max_workers=PARALEL) as havuz:
        while True:
            p = defter.plan(plan_id)
            durum = {g["adim"]: g for g in p["gorevler"]}
            hazir = []
            for g in p["gorevler"]:
                if g["durum"] != "gonderildi":
                    continue
                bagli = [durum[b] for b in g["bagimli"] if b in durum]
                kotu = [b["adim"] for b in bagli if b["durum"] in ("hata", "iptal", "bilgi_gerekli")]
                if kotu:
                    defter.gecis(g["id"], "iptal", sonuc={"durum": "iptal",
                                                          "ozet": f"Bağımlı adım bitmedi: {', '.join(kotu)}."})
                elif all(b["durum"] == "tamam" for b in bagli):
                    onceki = {b["adim"]: (b["sonuc"] or {}).get("ozet", "") for b in bagli}
                    hazir.append((g, onceki))
            if not hazir:
                break
            list(havuz.map(lambda gi: gorev_yurut(gi[0], onay, gi[1], uyku), hazir))
    olay_yaz("hive-plan", "bitti")
    return defter.plan(plan_id)


ETIKET = {"tamam": "tamam", "hata": "hata", "iptal": "iptal", "bilgi_gerekli": "bilgi gerekli",
          "onay_bekliyor": "onay bekliyor", "gonderildi": "sırada", "calisiyor": "çalışıyor"}


def plan_metni(p: dict, sema: dict | None = None) -> str:
    """Görkem'e giden sonuç metni: her adım tek paragraf; bilgi gerekiyorsa nasıl cevaplanacağı."""
    sema = emirler.yukle() if sema is None else sema
    satirlar = []
    for g in p["gorevler"]:
        ad = (sema.get(g["ekip"]) or {}).get("ad", g["ekip"])
        s = g["sonuc"] or {}
        satirlar.append(f"[{ad} · {g['is_turu']}] {ETIKET.get(g['durum'], g['durum'])}: {s.get('ozet', '')}".rstrip(": "))
        satirlar += [f"  Onay bekliyor: {o}" for o in s.get("onay_bekleyen", [])]
        if s.get("dosyalar"):
            satirlar.append(f"  Dosyalar: {', '.join(s['dosyalar'])}")
        if g["durum"] == "bilgi_gerekli":
            satirlar.append(f"  Eksik: {s.get('eksik', '-')} → cevap: \"bilgi {g['id']}: ...\"")
        if g["durum"] == "hata":
            satirlar.append(f"  Tekrar denemek için: \"tekrar {g['id']}\"")
    return "\n".join(satirlar)


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        sys.exit("kullanım: python betikler/yurut.py <plan_id>")
    sys.stdout.reconfigure(encoding="utf-8")
    print(plan_metni(plan_yurut(int(sys.argv[1]))))
