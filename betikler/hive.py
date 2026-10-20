"""Hive Mind sohbeti: Görkem'in mesajını kademeli cevaplar (taslak: "Kademeli cevap").

  1. Kod     : durum/pano soruları → panodan, 0 token.
  2. Opus    : yerleşik aracı yok; yalnız Hive Mind MCP araçları (araclar_mcp.py). Ayna her mesajdan önce kodla
               yenilenir (baglam.ayna_yenile); Opus gerekirse okur.
  3. Şef     : Opus sef_sor aracıyla önerir, öneri BEKLER; şef yalnız Görkem onaylayınca (`--onayla`) dagit.py
               ile açılır.
Oturum 30 dk hareketsizlikte sıfırlanır.

  python betikler/hive.py "mesaj"   ·   python betikler/hive.py --onayla   ·   python betikler/hive.py --yeni
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from araclar_mcp import BEKLEYEN
from baglam import ayna_yenile
from dagit import ISTEK_SINIR, arastir_calistir, ekip_bul, sef_calistir
from ortak import KOK, VERI, claude_calistir, istem_oku, olay_yaz, temizle
from pano_topla import pano_kur

MODEL = "opus"
OTURUM = VERI / "oturum.json"
OTURUM_OMRU = 30 * 60
MESAJ_SINIR = 4000
ARAC_IZNI = ",".join(f"mcp__hive__{a}" for a in ("ayna_listele", "ayna_oku", "sef_sor", "arastir", "gorev_ekle",
                                                  "takvim_oner", "not_al"))
DURUM_DESENI = re.compile(r"^\s*(/durum|durum|pano|ne durumda(yız)?|ekipler ne durumda)\s*[?.!]*\s*$", re.I)


def _oku(yol) -> dict:
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
        return veri if isinstance(veri, dict) else {}
    except (OSError, ValueError):
        return {}


def _yaz(yol, veri: dict) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_suffix(".tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, yol)


def pano_metni() -> str:
    satirlar = []
    for e in pano_kur()["ekipler"]:
        son = e["olaylar"]["son_olay"]
        uyari = {"sessiz": "sessiz", "hic_olay_yok": "henüz olay yok"}
        durum = ", ".join(uyari.get(u, u) for u in e["uyarilar"]) or "çalışıyor"
        satirlar.append(f"{e['ad']}: bugün {e['olaylar']['bugun_olay']} olay, "
                        f"son {son['zaman'][11:16] if son else '-'} · {durum}")
    return "\n".join(satirlar)


def mcp_ayari() -> Path:
    """Yalnız Hive Mind MCP sunucusunu tanımlayan yapılandırma (mutlak yollarla, her çağrıda yeniden)."""
    yol = VERI / "mcp.json"
    _yaz(yol, {"mcpServers": {"hive": {"command": sys.executable,
                                       "args": [str(KOK / "betikler" / "araclar_mcp.py")]}}})
    return yol


def bekleyen_oneri() -> dict | None:
    """sef_sor aracının bıraktığı öneriyi doğrular; kayıtlı olmayan ekip ya da bozuk kayıt silinir."""
    oneri = _oku(BEKLEYEN)
    if not oneri:
        return None
    if not isinstance(oneri.get("istek"), str):
        BEKLEYEN.unlink(missing_ok=True)
        return None
    if oneri.get("tur") == "arastir":
        return {"tur": "arastir", "ekip": "web", "istek": temizle(oneri["istek"], ISTEK_SINIR)}
    if ekip_bul(str(oneri.get("ekip") or "")) is None:
        BEKLEYEN.unlink(missing_ok=True)
        return None
    return {"tur": "sef", "ekip": oneri["ekip"], "istek": temizle(oneri["istek"], ISTEK_SINIR)}


def mesaj(metin: str) -> dict:
    """Bir mesajı işler. Dönüş: {"cevap", "kademe", "sef_onerisi"}."""
    metin = temizle(metin, MESAJ_SINIR).strip()
    if DURUM_DESENI.match(metin):
        return {"cevap": pano_metni(), "kademe": "kod", "sef_onerisi": None}

    ayna_yenile()
    onceki = bekleyen_oneri()
    BEKLEYEN.unlink(missing_ok=True)   # öneri yalnız bu mesajın cevabına ait olur
    if onceki:
        ne = "web araştırması önerisi" if onceki["tur"] == "arastir" else f"{onceki['ekip']} şefine bekleyen öneri"
        metin += f"\n\n(Sistem notu: {ne} onaylanmadan düştü; gerekirse yeniden öner.)"
    oturum = _oku(OTURUM)
    son = oturum.get("son")
    taze = isinstance(son, (int, float)) and time.time() - son < OTURUM_OMRU
    devam = oturum.get("kimlik") if taze and isinstance(oturum.get("kimlik"), str) else None
    olay_yaz("hive", "basladi")
    sonuc = claude_calistir(f"Görkem: {metin}", model=MODEL, cwd=KOK, sistem=istem_oku("hive.md"), devam=devam,
                            mcp=mcp_ayari(), izin=ARAC_IZNI)
    if sonuc.get("is_error"):
        olay_yaz("hive", "hata")
        return {"cevap": f"Hata: {temizle(sonuc.get('result'), 200)}", "kademe": "hata", "sef_onerisi": None}
    _yaz(OTURUM, {"kimlik": sonuc.get("session_id"), "son": time.time()})
    olay_yaz("hive", "bitti")
    return {"cevap": str(sonuc.get("result", "")).strip(), "kademe": "opus", "sef_onerisi": bekleyen_oneri()}


def onayla() -> dict:
    """Bekleyen şef önerisini çalıştırır (Görkem onayı). Öneri tek kullanımlık."""
    oneri = bekleyen_oneri()
    BEKLEYEN.unlink(missing_ok=True)
    if not oneri:
        return {"cevap": "Bekleyen şef önerisi yok.", "kademe": "kod", "sef_onerisi": None}
    if oneri["tur"] == "arastir":
        ozet = arastir_calistir(oneri["istek"])
        satirlar = [f"[web araştırması] {ozet['ozet']}"]
        return {"cevap": "\n".join(satirlar), "kademe": "arastir", "sef_onerisi": None}
    ozet = sef_calistir(oneri["ekip"], oneri["istek"])
    satirlar = [f"[{oneri['ekip']} şefi] {ozet['ozet']}"]
    satirlar += [f"Onay bekliyor: {o}" for o in ozet["onay_bekleyen"]]
    return {"cevap": "\n".join(satirlar), "kademe": "sef", "sef_onerisi": None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("metin", nargs="?")
    ap.add_argument("--onayla", action="store_true", help="bekleyen şef önerisini çalıştır")
    ap.add_argument("--yeni", action="store_true", help="oturumu sıfırla")
    ap.add_argument("--json", action="store_true", help="metni stdin'den al, sonucu JSON yaz (Telegram köprüsü)")
    a = ap.parse_args()
    if a.yeni:
        OTURUM.unlink(missing_ok=True)
        print("Oturum sıfırlandı.")
        return 0
    if a.json:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        sonuc = onayla() if a.onayla else mesaj(sys.stdin.read())
        print(json.dumps(sonuc, ensure_ascii=False))
        return 0
    sonuc = onayla() if a.onayla else mesaj(a.metin or "")
    print(sonuc["cevap"])
    if sonuc["sef_onerisi"]:
        o = sonuc["sef_onerisi"]
        print(f"\nÖneri: {o['ekip']} şefine sor → \"{o['istek']}\" (onay: --onayla)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
