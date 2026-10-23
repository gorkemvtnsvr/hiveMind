"""Claude Code kancası (0 token): Ultron ya da Vision başlayınca/bitince veri/olaylar/<tarih>.jsonl'e satır ekler.

.claude/settings.json → hooks.SubagentStart / SubagentStop. Paneldeki Hive Mind kartı bu satırlardan canlanır
(pano_topla.hive_ozeti). Stark Tower'ın olay_kancasi.py deseni; yalnız ajan türü ve olay adı yazılır, içerik okunmaz.
Diğer alt ajanlar (general-purpose, Explore...) yazılmaz. Ne olursa olsun 0 ile çıkar: kanca hatası işi durdurmaz.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

OLAYLAR = Path(__file__).resolve().parent.parent / "veri" / "olaylar"
OLAY = {"SubagentStart": "basladi", "SubagentStop": "bitti"}
AJANLAR = {"ultron", "vision"}


def satir_uret(veri: dict, simdi: datetime | None = None) -> dict | None:
    olay = OLAY.get(str(veri.get("hook_event_name", "")))
    ajan = str(veri.get("agent_type") or veri.get("subagent_type") or "").lower()
    if not olay or ajan not in AJANLAR:
        return None
    return {"zaman": (simdi or datetime.now()).isoformat(timespec="seconds"), "ajan": ajan, "olay": olay}


def main() -> int:
    try:
        satir = satir_uret(json.loads(sys.stdin.read().lstrip("﻿") or "{}"))   # PowerShell boruları BOM ekleyebilir
        if satir:
            OLAYLAR.mkdir(parents=True, exist_ok=True)
            with open(OLAYLAR / f"{satir['zaman'][:10]}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(satir, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 — kanca asla oturumu bozmamalı
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
