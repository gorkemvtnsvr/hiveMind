"""Delegasyon ölçümü (TaskBench dersi): Hive Mind doğru ekibe, doğru iş türüyle, doğru sırayla mı iş veriyor?

  python betikler/olc.py                 → setin özeti (model çağrısı yok)
  python betikler/olc.py --calistir      → her örnek için bir Opus çağrısı (HIVE_OLCUM=1: plan deftere yazılmaz,
                                           hiçbir şef çalışmaz); düğüm F1, bağ F1 ve "delege et/etme" doğruluğu
  python betikler/olc.py --uret 5        → Back-Instruct: açık iş türlerinden rastgele plan grafı örneklenir, Sonnet'e
                                           o plana uyan Türkçe istek yazdırılır, sete eklenir (Görkem gözden geçirir)

Sistem istemi ya da şef kartı değiştiğinde --calistir ile ölç; iyileşme hisle değil sayıyla kabul edilir.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import Counter
from datetime import date

import emirler
from araclar_mcp import OLCUM_ARACLARI, OLCUM_PLANI
from ortak import KOK, VERI, claude_calistir, temizle

SET = KOK / "testler" / "delegasyon_seti.json"
URET_ISTEMI = (
    "Görkem (mekatronik mühendisi) üst yapay zekâsına Türkçe kısa bir istek yazacak. Aşağıdaki iş planını gerektiren, "
    "doğal ve tek mesajlık bir istek yaz. Planı ve iş türü adlarını aynen tekrar etme. YALNIZ isteği yaz."
)


def f1(tahmin: list, beklenen: list) -> float:
    """Çoklu küme F1; ikisi de boşsa 1."""
    if not tahmin and not beklenen:
        return 1.0
    ortak = sum((Counter(tahmin) & Counter(beklenen)).values())
    if not ortak:
        return 0.0
    kesinlik, duyarlilik = ortak / len(tahmin), ortak / len(beklenen)
    return 2 * kesinlik * duyarlilik / (kesinlik + duyarlilik)


def plan_grafi(plan: dict | None) -> tuple[list[str], list[tuple[str, str]]]:
    if not plan:
        return [], []
    etiket = {a["id"]: f"{a['ekip']}/{a['is_turu']}" for a in plan["adimlar"]}
    return list(etiket.values()), [(etiket[b], etiket[a["id"]]) for a in plan["adimlar"] for b in a["bagimli"]
                                   if b in etiket]


def puanla(tahmin: dict | None, beklenen: dict | None) -> dict:
    dugum, bag = plan_grafi(tahmin)
    b_dugum = beklenen["adimlar"] if beklenen else []
    b_bag = [tuple(k) for k in beklenen["baglar"]] if beklenen else []
    return {"karar": (tahmin is None) == (beklenen is None), "dugum_f1": f1(dugum, b_dugum), "bag_f1": f1(bag, b_bag)}


def tek_olcum(istek: str) -> dict | None:
    import hive   # geç içe aktarma: yalnız --calistir'da gerekir
    OLCUM_PLANI.unlink(missing_ok=True)
    OLCUM_ARACLARI.unlink(missing_ok=True)
    os.environ["HIVE_OLCUM"] = "1"   # MCP sunucusu bu ortamı devralır: plan deftere, araç dünyaya dokunmaz
    try:
        claude_calistir(f"Görkem: {istek}", model=hive.MODEL, cwd=KOK, sistem=hive.sistem_istemi(),
                        mcp=hive.mcp_ayari(), izin=hive.ARAC_IZNI, kaynaklar="project", butce=hive.HIVE_BUTCE,
                        kim="olcum")
    finally:
        os.environ.pop("HIVE_OLCUM", None)
    try:
        return json.loads(OLCUM_PLANI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def calistir(ornekler: list[dict]) -> dict:
    sonuclar = []
    for o in ornekler:
        tahmin = tek_olcum(o["istek"])
        p = puanla(tahmin, o["beklenen"])
        sonuclar.append({"istek": o["istek"], **p, "tahmin": plan_grafi(tahmin)[0]})
        print(f"{'✓' if p['karar'] and p['dugum_f1'] == 1 else '✗'} düğüm {p['dugum_f1']:.2f} bağ {p['bag_f1']:.2f} · "
              f"{temizle(o['istek'], 70)} → {', '.join(sonuclar[-1]['tahmin']) or 'delege etmedi'}", flush=True)
    n = len(sonuclar) or 1
    ozet = {"tarih": date.today().isoformat(), "ornek": len(sonuclar),
            "karar_dogrulugu": round(sum(s["karar"] for s in sonuclar) / n, 3),
            "dugum_f1": round(sum(s["dugum_f1"] for s in sonuclar) / n, 3),
            "bag_f1": round(sum(s["bag_f1"] for s in sonuclar) / n, 3), "sonuclar": sonuclar}
    yol = VERI / "olcum" / f"{ozet['tarih']}.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    return ozet


def ornek_grafi(sema: dict, rnd: random.Random) -> dict:
    """Açık iş türlerinden 1-3 düğümlü zincir ya da paralel graf örnekler (Back-Instruct'ın ilk adımı)."""
    isler = [(e, i) for e, ekip in sema.items() for i, t in ekip["isler"].items() if t.get("acik")]
    secilen = rnd.sample(isler, k=min(len(isler), rnd.choice([1, 1, 2, 2, 3])))
    zincir = rnd.random() < 0.5
    adimlar = [{"id": f"a{k + 1}", "ekip": e, "is_turu": i, "bagimli": [f"a{k}"] if zincir and k else []}
               for k, (e, i) in enumerate(secilen)]
    return {"adimlar": adimlar}


def uret(n: int, sema: dict, tohum: int | None = None) -> list[dict]:
    rnd = random.Random(tohum)
    yeni = []
    for _ in range(n):
        graf = ornek_grafi(sema, rnd)
        tarif = "\n".join(f"- {a['id']}: {sema[a['ekip']]['ad']} · {sema[a['ekip']]['isler'][a['is_turu']]['aciklama']}"
                          + (f" (önce {', '.join(a['bagimli'])} bitmeli, onun çıktısını kullanır)" if a["bagimli"] else "")
                          for a in graf["adimlar"])
        s = claude_calistir(tarif, model="sonnet", cwd=VERI, araclar="", sistem=URET_ISTEMI, kaynaklar="project",
                            butce=0.2, kim="olcum-uret")
        istek = " ".join(temizle(s.get("result"), 400).split())
        if s.get("is_error") or not istek:
            continue
        dugum, bag = plan_grafi(graf)
        yeni.append({"istek": istek, "beklenen": {"adimlar": dugum, "baglar": [list(k) for k in bag]}, "uretildi": True})
    return yeni


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--calistir", action="store_true")
    ap.add_argument("--uret", type=int, default=0)
    ap.add_argument("--sinir", type=int, default=0, help="yalnız ilk N örnek")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    veri = json.loads(SET.read_text(encoding="utf-8"))
    ornekler = veri["ornekler"][:a.sinir or None]
    if a.uret:
        yeni = uret(a.uret, emirler.yukle())
        veri["ornekler"] += yeni
        SET.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(yeni)} örnek eklendi (uretildi=true). Gözden geçir: {SET}")
        return 0
    if not a.calistir:
        delege = sum(1 for o in ornekler if o["beklenen"])
        print(f"{len(ornekler)} örnek: {delege} delege, {len(ornekler) - delege} kendin cevapla. "
              f"Ölçmek için --calistir (yaklaşık {len(ornekler)} Opus çağrısı).")
        return 0
    ozet = calistir(ornekler)
    print(f"\nKarar doğruluğu {ozet['karar_dogrulugu']:.2f} · düğüm F1 {ozet['dugum_f1']:.2f} · bağ F1 {ozet['bag_f1']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
