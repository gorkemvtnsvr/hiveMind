"""Hive Mind ortak yardımcıları: yollar, olay günlüğü, araçsız/salt-okur claude çağrısı, metin süzme."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
AGENTWORK = KOK.parent / "agentWork"
VERI = KOK / "veri"
ISTEMLER = KOK / "istemler"
ZAMAN_ASIMI = 600   # bir claude oturumunun en uzun süresi (sn)
# defter.py içe aktarılınca kendini buraya bağlar. Geç içe aktarma kullanılmaz: panel çekirdeği yükledikten sonra
# modülleri sys.modules'tan çıkarır (hive_kopru.cekirdek_yukle), fonksiyon içinde "import defter" orada bulunamaz.
IZ_YAZICI = None

GORUNMEZ = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁦-⁩﻿]")


def temizle(metin: object, sinir: int) -> str:
    """Görünmez/denetim karakterlerini atar, uzunluğu sınırlar. Veri olarak taşınacak her metin buradan geçer."""
    return GORUNMEZ.sub("", str(metin or ""))[:sinir]


def olay_yaz(ajan: str, olay: str) -> None:
    dizin = VERI / "olaylar"
    dizin.mkdir(parents=True, exist_ok=True)
    simdi = datetime.now()
    with (dizin / f"{simdi.date().isoformat()}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"zaman": simdi.isoformat(timespec="seconds"), "ajan": ajan, "olay": olay},
                           ensure_ascii=False) + "\n")


def istem_oku(ad: str) -> str:
    return (ISTEMLER / ad).read_text(encoding="utf-8")


def claude_calistir(girdi: str, *, model: str, cwd: Path, araclar: str = "", izin: str = "",
                    sistem: str | None = None, ek_istem: str | None = None, ayar: str | None = None,
                    devam: str | None = None, yasak: str = "", mcp: Path | None = None,
                    kaynaklar: str = "project,local", butce: float | None = None, kim: str = "") -> dict:
    """Metin stdin'den gider (kabuk kaçışı yok). araclar="" → hiç yerleşik araç yok.
    MCP: yalnız `mcp` ile verilen yapılandırma yüklenir (--strict-mcp-config); verilmezse hiç MCP yok.
    kaynaklar: yüklenecek ayar kaynakları. Kullanıcı ayarı (~/.claude/settings.json) hiçbir zaman yüklenmez: oradaki
    izin kuralları bizim --allowedTools/--disallowedTools listemizin önüne geçebilir (adewaskar jarvis dersi).
    butce: tek çalışmanın dolar üst sınırı. kim: verilirse çalışma görev defterine iz olarak yazılır."""
    komut = [shutil.which("claude") or "claude", "-p", "--output-format", "json", "--model", model,
             "--strict-mcp-config", "--tools", araclar, "--setting-sources", kaynaklar]
    if butce:
        komut += ["--max-budget-usd", f"{butce:g}"]
    if mcp:
        komut += ["--mcp-config", str(mcp)]
    if ayar:
        komut += ["--settings", ayar]
    if izin:
        komut += ["--allowedTools", izin]
    if yasak:
        komut += ["--disallowedTools", yasak]
    if sistem:
        komut += ["--system-prompt", sistem]
    if ek_istem:
        komut += ["--append-system-prompt", ek_istem]
    if devam:
        komut += ["--resume", devam]
    try:
        sonuc = subprocess.run(komut, input=girdi, capture_output=True, text=True, encoding="utf-8", cwd=cwd,
                               timeout=ZAMAN_ASIMI,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                               | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        cikti = json.loads(sonuc.stdout)
        cikti = cikti if isinstance(cikti, dict) else {"is_error": True, "result": "çıktı nesne değil"}
    except subprocess.TimeoutExpired:
        cikti = {"is_error": True, "result": "zaman aşımı"}
    except (ValueError, OSError) as hata:
        cikti = {"is_error": True, "result": f"çıktı okunamadı ({type(hata).__name__})"}
    if kim and IZ_YAZICI is not None:
        IZ_YAZICI(kim, cikti, model)
    return cikti
