"""Hive Mind sohbeti: Görkem'in mesajını kademeli cevaplar (taslak: "Kademeli cevap").

  1. Kod     : durum/pano soruları ve defter komutları (görevler, onayla N, iptal N, tekrar N, bilgi N: ...,
               hep evet N, hep hayır N, politikalar, maliyet) → 0 token.
  2. Opus    : yerleşik aracı yok; yalnız Hive Mind MCP araçları (araclar_mcp.py). Ayna her mesajdan önce kodla
               yenilenir. Şef kartları (ayarlar/emirler.json) sistem istemine eklenir.
  3. Şef     : Opus emir_ver/sef_sor/arastir ile PLAN önerir; plan görev defterinde onay_bekliyor durur. Görkem
               onaylayınca (`--onayla [N]`, panel, Telegram /onayla) yurut.py planı çalıştırır.
               Öğrenilen onay: yalnız salt okur işlere "hep evet" / "hep hayır" verilebilir; eylem işleri her seferinde
               ayrıca onay ister.
Her Opus cevabından sonra Görkem'in mesajından kalıcı gerçekler arka planda çıkarılır (bellek.py).
Oturum 30 dk hareketsizlikte sıfırlanır.

  python betikler/hive.py "mesaj"   ·   python betikler/hive.py --onayla [N]   ·   python betikler/hive.py --yeni
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import bellek
import defter
import dersler
import emirler
import yurut
from araclar_mcp import gorev_durumu
from baglam import ayna_yenile
from ortak import KOK, VERI, claude_calistir, istem_oku, olay_yaz, temizle
from pano_topla import pano_kur

MODEL = "opus"
OTURUM = VERI / "oturum.json"
OTURUM_OMRU = 30 * 60
MESAJ_SINIR = 4000
HIVE_BUTCE = 3.0
ARAC_IZNI = ",".join(f"mcp__hive__{a}" for a in ("ayna_listele", "ayna_oku", "sef_sor", "arastir", "emir_ver",
                                                  "gorev_durumu", "hafiza_ara", "gorev_ekle", "takvim_oner", "not_al"))
DURUM_DESENI = re.compile(r"^\s*(/durum|durum|pano|ne durumda(yız)?|ekipler ne durumda)\s*[?.!]*\s*$", re.I)
KOMUTLAR = [
    ("gorevler", re.compile(r"^\s*/?(görevler|gorevler|defter)\s*[?.!]*\s*$", re.I)),
    ("onayla", re.compile(r"^\s*/?onayla(?:\s+#?(\d+))?\s*$", re.I)),
    ("iptal", re.compile(r"^\s*/?(?:iptal|vazgeç|vazgec)(?:\s+#?(\d+))?\s*$", re.I)),
    ("tekrar", re.compile(r"^\s*/?tekrar\s+#?(\d+)\s*$", re.I)),
    ("bilgi", re.compile(r"^\s*/?bilgi\s+#?(\d+)\s*[:\-]\s*(.+)$", re.I | re.S)),
    ("hep", re.compile(r"^\s*/?hep\s+(evet|hayır|hayir)\s+#?(\d+)\s*$", re.I)),
    ("politikalar", re.compile(r"^\s*/?politikalar\s*$", re.I)),
    ("politika_sil", re.compile(r"^\s*/?politika\s+sil\s+([a-z]+)/([a-z_]+)\s*$", re.I)),
    ("maliyet", re.compile(r"^\s*/?(maliyet|harcama)\s*[?.!]*\s*$", re.I)),
    ("hafiza", re.compile(r"^\s*/?(hafıza|hafiza|bellek)\s*[?.!]*\s*$", re.I)),
    ("dersler", re.compile(r"^\s*/?(dersler|ders)\s*[?.!]*\s*$", re.I)),
    ("unut", re.compile(r"^\s*/?unut\s+#?(\d+)\s*$", re.I)),
]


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


def _cevap(metin: str, kademe: str = "kod", oneri: dict | None = None, ekip: str = "") -> dict:
    return {"cevap": metin, "kademe": kademe, "sef_onerisi": oneri, "ekip": ekip}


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


def sistem_istemi() -> str:
    return f"{istem_oku('hive.md')}\n\nŞEF KARTLARI (emir_ver için iş türleri ve alanları):\n{emirler.kartlar()}"


# ---------------------------------------------------------------- öneri (onay kartı) biçimi
def oneri_bilgisi(p: dict, sema: dict | None = None) -> dict:
    """Panel, Telegram ve CLI için tek biçim. Eski alanlar (tur, ekip, istek) korunur."""
    sema = emirler.yukle() if sema is None else sema
    bekleyen = [g for g in p["gorevler"] if g["durum"] == "onay_bekliyor"]
    ilk = bekleyen[0] if bekleyen else p["gorevler"][0]
    if len(p["gorevler"]) == 1 and ilk["ekip"] == "web":
        tur, istek = "arastir", ilk["alanlar"].get("konu", "")
    elif len(p["gorevler"]) == 1 and ilk["is_turu"] == "soru":
        tur, istek = "sef", ilk["alanlar"].get("istek", "")
    else:
        tur, istek = "plan", f"{p['ozet']} ({len(p['gorevler'])} adım)"
    adimlar = [{"id": g["id"], "adim": g["adim"], "ekip": g["ekip"],
                "ekip_ad": (sema.get(g["ekip"]) or {}).get("ad", g["ekip"]), "is_turu": g["is_turu"],
                "yetki": g["yetki"], "alanlar": g["alanlar"], "bagimli": g["bagimli"], "durum": g["durum"]}
               for g in p["gorevler"]]
    return {"tur": tur, "ekip": ilk["ekip"], "istek": temizle(istek, 400), "id": p["id"], "ozet": p["ozet"],
            "adimlar": adimlar, "eylem": any(g["yetki"] == "eylem" for g in p["gorevler"])}


def bekleyen_oneri() -> dict | None:
    """En yeni onay bekleyen plan (onay kartında gösterilen); yoksa None."""
    planlar = defter.bekleyen_planlar()
    if not planlar:
        return None
    oneri = oneri_bilgisi(planlar[0])
    oneri["bekleyen_sayisi"] = len(planlar)
    return oneri


# ---------------------------------------------------------------- onay, yürütme, politika
def _yurut_metni(plan_id: int, baslik: str) -> dict:
    p = yurut.plan_yurut(plan_id)
    tek = len(p["gorevler"]) == 1
    kademe = "arastir" if tek and p["gorevler"][0]["ekip"] == "web" else "sef"
    return _cevap(f"{baslik}\n{yurut.plan_metni(p)}", kademe, ekip=p["gorevler"][0]["ekip"])


def onayla(kimlik: int | None = None, kanal: str = "cli") -> dict:
    """Bekleyen planı (verilmezse en yenisini) onaylar ve çalıştırır. Onay kimliğini yalnız defter üretir."""
    planlar = defter.bekleyen_planlar()
    hedef = next((p for p in planlar if p["id"] == kimlik), None) if kimlik else (planlar[0] if planlar else None)
    if hedef is None:
        return _cevap("Bekleyen öneri yok." if not kimlik else f"#{kimlik} onay bekleyen bir plan değil.")
    onay = defter.plan_onayla(hedef["id"], kanal)
    olay_yaz("hive", "onaylandi")
    return _yurut_metni(hedef["id"], f"Plan #{hedef['id']} onaylandı ({onay}).")


def _politika_uygula(plan_id: int) -> dict | None:
    """Yeni plan tamamen salt okur ve her adımı "hep evet" ise kendiliğinden onaylanır; bir adımı "hep hayır" ise
    sessizce iptal edilir. Eylem adımı olan plan her zaman Görkem'i bekler."""
    p = defter.plan(plan_id)
    if not p or any(g["yetki"] != "okur" for g in p["gorevler"]):
        return None
    kararlar = [defter.politika(g["ekip"], g["is_turu"]) for g in p["gorevler"]]
    if "hayir" in kararlar:
        defter.plan_iptal(plan_id, "hep hayır politikası")
        return {"durum": "iptal", "metin": f"Plan #{plan_id} \"hep hayır\" politikasıyla atlandı."}
    if all(k == "evet" for k in kararlar):
        onay = defter.plan_onayla(plan_id, "politika")
        cevap = _yurut_metni(plan_id, f"Plan #{plan_id} \"hep evet\" politikasıyla onaylandı ({onay}).")
        return {"durum": "calisti", "metin": cevap["cevap"], "ekip": cevap["ekip"]}
    return None


def _komut(ad: str, m: re.Match) -> dict:
    if ad == "gorevler":
        return _cevap(gorev_durumu({}))
    if ad == "onayla":
        return onayla(int(m.group(1)) if m.group(1) else None, "sohbet")
    if ad == "iptal":
        planlar = defter.bekleyen_planlar()
        hedef = int(m.group(1)) if m.group(1) else (planlar[0]["id"] if planlar else None)
        if hedef is None:
            return _cevap("Bekleyen öneri yok.")
        try:
            sayi = defter.plan_iptal(hedef, "Görkem iptal etti")
        except ValueError:
            return _cevap(f"#{hedef} diye bir plan yok.")
        return _cevap(f"Plan #{hedef}: {sayi} adım iptal edildi." if sayi else f"Plan #{hedef}'de iptal edilecek adım yok.")
    if ad in ("tekrar", "bilgi"):
        gorev_id = int(m.group(1))
        beklenen = "hata" if ad == "tekrar" else "bilgi_gerekli"
        g = next((g for p in defter.son_planlar(50) for g in p["gorevler"] if g["id"] == gorev_id), None)
        if g is None or g["durum"] != beklenen:
            return _cevap(f"Görev {gorev_id} {'hata' if ad == 'tekrar' else 'bilgi gerekli'} durumunda değil.")
        ek = temizle(m.group(2), 500).strip() if ad == "bilgi" else None
        defter.gecis(gorev_id, "gonderildi", ek_bilgi=ek)
        return _yurut_metni(g["plan_id"], f"Görev {gorev_id} yeniden gönderildi.")
    if ad == "hep":
        karar = "evet" if m.group(1).lower() == "evet" else "hayir"
        p = defter.plan(int(m.group(2)))
        if p is None:
            return _cevap(f"#{m.group(2)} diye bir plan yok.")
        okur = {(g["ekip"], g["is_turu"]) for g in p["gorevler"] if g["yetki"] == "okur"}
        eylem = sorted({f"{g['ekip']}/{g['is_turu']}" for g in p["gorevler"] if g["yetki"] != "okur"})
        for ekip, is_turu in okur:
            defter.politika_yaz(ekip, is_turu, karar)
        satirlar = [f"\"hep {'evet' if karar == 'evet' else 'hayır'}\": {', '.join(sorted(f'{e}/{i}' for e, i in okur))}"
                    if okur else "Bu planda salt okur iş yok; politika yazılmadı."]
        if eylem:
            satirlar.append(f"Eylem işleri ({', '.join(eylem)}) her seferinde onay ister; politika verilmez.")
        if any(g["durum"] == "onay_bekliyor" for g in p["gorevler"]) and not eylem:
            uygula = _politika_uygula(p["id"])
            if uygula:
                satirlar.append(uygula["metin"])
        return _cevap("\n".join(satirlar))
    if ad == "politikalar":
        pol = defter.politikalar()
        return _cevap("\n".join(f"{k}: hep {'evet' if v == 'evet' else 'hayır'}" for k, v in sorted(pol.items()))
                      or "Kayıtlı politika yok. Bir planı \"hep evet N\" ile işaretleyebilirsin (yalnız salt okur işler).")
    if ad == "politika_sil":
        defter.politika_yaz(m.group(1).lower(), m.group(2).lower(), None)
        return _cevap(f"{m.group(1).lower()}/{m.group(2).lower()} politikası silindi.")
    if ad == "maliyet":
        o = defter.olcum(7)
        satirlar = [f"Bugün: {o['bugun']['cagri']} çağrı, ${o['bugun']['maliyet']:.2f}, {o['bugun']['hata']} hata.",
                    f"Son 7 gün: ${sum(o['seri']):.2f}."]
        satirlar += [f"- {k['kim']}: {k['cagri']} çağrı, ${k['maliyet']:.2f}, {k['hata']} hata" for k in o["kisiler"][:6]]
        return _cevap("\n".join(satirlar))
    if ad == "hafiza":
        guvenli, karantina = defter.gercekler("guvenli", 30), defter.gercekler("karantina", 200)
        satirlar = [f"{g['id']}. {g['metin']}" for g in guvenli] or ["Konuşmalardan çıkarılmış gerçek yok."]
        if karantina:
            satirlar.append(f"(Karantinada {len(karantina)} şüpheli gerçek var; modele gösterilmez. "
                            "Görmek için: python betikler/bellek.py --karantina)")
        satirlar.append("Silmek için: \"unut N\".")
        return _cevap("\n".join(satirlar))
    if ad == "dersler":
        return _cevap(dersler.ozet_metni())
    if ad == "unut":
        return _cevap("Silindi." if defter.gercek_sil(int(m.group(1))) else f"{m.group(1)} numaralı gerçek yok.")
    raise AssertionError(ad)


# ---------------------------------------------------------------- mesaj
def mesaj(metin: str) -> dict:
    """Bir mesajı işler. Dönüş: {"cevap", "kademe", "sef_onerisi", "ekip"}."""
    metin = temizle(metin, MESAJ_SINIR).strip()
    if DURUM_DESENI.match(metin):
        return _cevap(pano_metni())
    defter.bayat_temizle()
    for ad, desen in KOMUTLAR:
        m = desen.match(metin)
        if m:
            return _komut(ad, m)

    ayna_yenile()
    bekleyen = defter.bekleyen_planlar()
    girdi = f"Görkem: {metin}"
    if bekleyen:
        girdi += ("\n\n(Sistem notu: onay bekleyen planlar: "
                  + ", ".join(f"#{p['id']} {temizle(p['ozet'], 60)}" for p in bekleyen[:5])
                  + ". Görkem onaylamadıkça çalışmazlar; aynısını yeniden önerme.)")
    oturum = _oku(OTURUM)
    son = oturum.get("son")
    taze = isinstance(son, (int, float)) and time.time() - son < OTURUM_OMRU
    devam = oturum.get("kimlik") if taze and isinstance(oturum.get("kimlik"), str) else None
    onceki_en_buyuk = defter.en_buyuk_plan_id()
    olay_yaz("hive", "basladi")
    sonuc = claude_calistir(girdi, model=MODEL, cwd=KOK, sistem=sistem_istemi(), devam=devam,
                            mcp=mcp_ayari(), izin=ARAC_IZNI, kaynaklar="project", butce=HIVE_BUTCE, kim="hive")
    if sonuc.get("is_error"):
        olay_yaz("hive", "hata")
        return _cevap(f"Hata: {temizle(sonuc.get('result') or sonuc.get('subtype'), 200)}", "hata")
    _yaz(OTURUM, {"kimlik": sonuc.get("session_id"), "son": time.time()})
    olay_yaz("hive", "bitti")
    bellek.arka_planda(metin)
    cevap = str(sonuc.get("result", "")).strip()
    oneri = None
    yeni = [p for p in defter.bekleyen_planlar() if p["id"] > onceki_en_buyuk]
    if yeni:
        uygula = _politika_uygula(yeni[0]["id"])
        if uygula is None:
            oneri = oneri_bilgisi(yeni[0])
        else:
            cevap += f"\n\n{uygula['metin']}"
    return _cevap(cevap, "opus", oneri)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("metin", nargs="?")
    ap.add_argument("--onayla", nargs="?", const=0, type=int, metavar="N",
                    help="bekleyen planı onayla ve çalıştır (N yoksa en yenisi)")
    ap.add_argument("--yeni", action="store_true", help="oturumu sıfırla")
    ap.add_argument("--json", action="store_true", help="metni stdin'den al, sonucu JSON yaz (Telegram köprüsü)")
    a = ap.parse_args()
    if a.yeni:
        OTURUM.unlink(missing_ok=True)
        print("Oturum sıfırlandı.")
        return 0
    sys.stdout.reconfigure(encoding="utf-8")
    kanal = "telegram" if a.json else "cli"
    if a.json:
        sys.stdin.reconfigure(encoding="utf-8")
        sonuc = onayla(a.onayla or None, kanal) if a.onayla is not None else mesaj(sys.stdin.read())
        print(json.dumps(sonuc, ensure_ascii=False))
        return 0
    sonuc = onayla(a.onayla or None, kanal) if a.onayla is not None else mesaj(a.metin or "")
    print(sonuc["cevap"])
    o = sonuc["sef_onerisi"]
    if o:
        print(f"\nÖneri #{o['id']}: {o['istek']}")
        for adim in o["adimlar"]:
            bag = f" ← {', '.join(adim['bagimli'])}" if adim["bagimli"] else ""
            print(f"  {adim['adim']}. {adim['ekip_ad']} · {adim['is_turu']} ({adim['yetki']}){bag}: "
                  f"{json.dumps(adim['alanlar'], ensure_ascii=False)}")
        print(f"Onay: python betikler/hive.py --onayla {o['id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
