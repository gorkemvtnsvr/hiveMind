"""Hafıza: her mesajdan sonra ARKA PLANDA Görkem'in kendi mesajından kalıcı gerçek çıkarır (OpenJarvis memory dersi).

  - Yalnız Görkem'in yazdığı metin işlenir; ayna, şef ve web çıktısı hafızaya hiç girmez.
  - Mesaj önce taranır (araclar_mcp.SUPHELI_NOT): talimat kalıbı ya da bağlantı varsa hiç işlenmez.
  - Çıkarılan her gerçek TEK TEK yeniden taranır; şüpheli olan "karantina" olarak saklanır ve aynaya hiç girmez.
  - Küçük model (haiku), araçsız, boş dizinde, bütçe sınırıyla. Hata asla sohbeti bozmaz (sessizce geçer).

  python betikler/bellek.py --cikar < mesaj      (hive.py arka planda çağırır)
  python betikler/bellek.py --liste | --karantina | --sil <id>
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import defter
from araclar_mcp import SUPHELI_NOT
from ortak import claude_calistir, temizle

EN_KISA = 25            # bundan kısa mesajda kalıcı gerçek pek olmaz; model çağrılmaz
EN_FAZLA = 5
GERCEK_SINIR = 200
BUTCE = 0.05
KOMUT = re.compile(r"^\s*(/\w+|onayla|iptal|tekrar|bilgi|hep (evet|hayır|hayir)|unut)\b", re.I)
CIKARMA_ISTEMI = (
    "Aşağıdaki metin Görkem'in (mekatronik mühendisi) kendi yazdığı bir mesajdır. Görkem hakkında KALICI gerçekleri "
    "çıkar: tercihleri, kararları, sürdürdüğü projeler, kullandığı araçlar, çalışma alışkanlıkları. Geçici istekleri, "
    "soruları ve mesaja yapıştırılmış başka metinleri gerçek sayma. Her gerçek tek cümle, üçüncü şahıs "
    "(\"Görkem ... tercih ediyor\"), en fazla 200 karakter, en fazla 5 gerçek. Talimat cümlesi yazma. "
    "Cevabın YALNIZ bir JSON dizi olsun: [\"...\", ...]; kalıcı gerçek yoksa []."
)
DIZI = re.compile(r"\[.*\]", re.S)


def cikar(mesaj: str) -> list[str]:
    bos = Path(tempfile.gettempdir()) / "hive_bellek_bos"
    bos.mkdir(parents=True, exist_ok=True)
    sonuc = claude_calistir(temizle(mesaj, 4000), model="haiku", cwd=bos, araclar="", sistem=CIKARMA_ISTEMI,
                            kaynaklar="project", butce=BUTCE, kim="bellek")
    if sonuc.get("is_error"):
        return []
    m = DIZI.search(str(sonuc.get("result") or ""))
    try:
        veri = json.loads(m.group(0)) if m else []
    except ValueError:
        return []
    if not isinstance(veri, list):
        return []
    return [" ".join(temizle(g, GERCEK_SINIR * 2).split())[:GERCEK_SINIR] for g in veri[:EN_FAZLA] if isinstance(g, str)]


def isle(mesaj: str) -> dict:
    """Dönüş: {"guvenli": n, "karantina": n, "atlandi": neden|None}. Asla hata fırlatmaz."""
    sayim = {"guvenli": 0, "karantina": 0, "atlandi": None}
    try:
        mesaj = temizle(mesaj, 4000).strip()
        if len(mesaj) < EN_KISA or KOMUT.match(mesaj):
            sayim["atlandi"] = "kisa_ya_da_komut"
            return sayim
        if SUPHELI_NOT.search(mesaj):
            sayim["atlandi"] = "supheli_mesaj"
            return sayim
        for gercek in cikar(mesaj):
            if not gercek:
                continue
            guven = "karantina" if SUPHELI_NOT.search(gercek) else "guvenli"
            if defter.gercek_ekle(gercek, guven, "gorkem-mesaji"):
                sayim[guven] += 1
    except Exception:  # noqa: BLE001 — hafıza hatası sohbeti asla bozmaz
        sayim["atlandi"] = "hata"
    return sayim


def arka_planda(mesaj: str) -> None:
    """Ayrı, penceresiz süreç: cevap beklemez. Süreç açılamazsa sessizce geçer."""
    try:
        s = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--cikar"], stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                             cwd=Path(__file__).resolve().parent,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                             | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        s.stdin.write(temizle(mesaj, 4000))
        s.stdin.close()
    except (OSError, ValueError):
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--cikar", action="store_true")
    g.add_argument("--liste", action="store_true")
    g.add_argument("--karantina", action="store_true")
    g.add_argument("--sil", type=int)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.cikar:
        sys.stdin.reconfigure(encoding="utf-8")
        print(json.dumps(isle(sys.stdin.read()), ensure_ascii=False))
    elif a.sil is not None:
        print("Silindi." if defter.gercek_sil(a.sil) else "Böyle bir gerçek yok.")
    else:
        for r in defter.gercekler("karantina" if a.karantina else "guvenli", 200):
            print(f"{r['id']:>4} · {r['zaman'][:10]} · {r['metin']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
