"""Haftalık rapor (kod, 0 token): izlerden ve görev defterinden Hive Mind'ın kendini ölçmesi (OpenJarvis learning dersi).

  - kim ne kadar harcadı, kaç kez başarısız oldu
  - hangi iş türü en çok hata verdi
  - "hep evet" adayı: elle 3+ kez onaylanmış salt okur iş türü
  - plan şablonu adayı: aynı adım dizisi (ekip/iş türü) 3+ kez önerildiyse

  python betikler/rapor.py [--gun 7]     → veri/rapor/haftalik-<tarih>.md yazar ve ekrana basar
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date, datetime, timedelta

import defter
from ortak import VERI

ADAY_ESIGI = 3


def rapor(gun: int = 7, simdi: datetime | None = None) -> str:
    simdi = simdi or datetime.now()
    o = defter.olcum(gun, simdi)
    bas = (simdi - timedelta(days=gun)).isoformat(timespec="seconds")
    planlar = [p for p in defter.son_planlar(500) if p["olusturma"] >= bas]
    satirlar = [f"# Hive Mind haftalık rapor · {simdi.date().isoformat()} (son {gun} gün)", "",
                f"Toplam maliyet: ${sum(o['seri']):.2f} · plan: {len(planlar)} · görev: {sum(o['gorevler'].values())}", "",
                "## Harcama ve hata (kim)"]
    satirlar += [f"- {k['kim']}: {k['cagri']} çağrı, ${k['maliyet']:.2f}, {k['hata']} hata, ort. "
                 f"{(k['ort_sure_ms'] or 0) / 1000:.0f} sn" for k in o["kisiler"]] or ["- iz yok"]

    gorevler = [g for p in planlar for g in p["gorevler"]]
    hata = Counter(f"{g['ekip']}/{g['is_turu']}" for g in gorevler if g["durum"] == "hata")
    satirlar += ["", "## En çok hata veren iş türleri"]
    satirlar += [f"- {k}: {n}" for k, n in hata.most_common(5)] or ["- yok"]

    elle = Counter(f"{g['ekip']}/{g['is_turu']}" for p in planlar if p.get("onay_kanali") not in (None, "politika")
                   for g in p["gorevler"] if g["yetki"] == "okur")
    politikali = defter.politikalar()
    adaylar = [k for k, n in elle.items() if n >= ADAY_ESIGI and k not in politikali]
    satirlar += ["", "## \"hep evet\" adayları (elle 3+ kez onaylanan salt okur işler)"]
    satirlar += [f"- {k} ({elle[k]} kez)" for k in sorted(adaylar)] or ["- yok"]

    diziler = Counter(" → ".join(f"{g['ekip']}/{g['is_turu']}" for g in p["gorevler"])
                      for p in planlar if len(p["gorevler"]) > 1)
    satirlar += ["", "## Plan şablonu adayları (aynı adım dizisi 3+ kez)"]
    satirlar += [f"- {k} ({n} kez)" for k, n in diziler.most_common() if n >= ADAY_ESIGI] or ["- yok"]
    return "\n".join(satirlar) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gun", type=int, default=7)
    a = ap.parse_args()
    metin = rapor(a.gun)
    yol = VERI / "rapor" / f"haftalik-{date.today().isoformat()}.md"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(metin, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(metin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
