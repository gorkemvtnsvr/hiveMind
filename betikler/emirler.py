"""Emir şeması: ayarlar/emirler.json'u okur, emir adımlarını ve planları KODLA doğrular.

Model planlar, kod doğrular (HuggingGPT fix_dep dersi): bağımlılıklar modelin beyanına bırakılmaz; ekip, iş türü,
alanlar, adım sayısı ve döngü burada denetlenir. Uymayan plan ValueError ile modele geri döner, kayda girmez.

Veri sızıntısı kuralı (OpenJarvis taint dersi): ÖZEL kaynaklı adımın (Spiderverse: mail ve takvimden türemiş olabilir)
çıktısı, ağa çıkabilen bir adıma (web araştırması ya da WebSearch/WebFetch aracı olan şef) doğrudan ya da dolaylı
akamaz. Ağa giden alanlarda e-posta, telefon, IBAN ya da anahtar benzeri metin varsa plan reddedilir.
Şef kartları (EasyTool kalıbı: tek cümle, alanlar, örnek, yetki) sistem istemine buradan eklenir.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ortak import KOK, temizle

AYAR = KOK / "ayarlar" / "emirler.json"
EN_FAZLA_ADIM = 5           # Conductor dersi: büyük plan = büyük hata yüzeyi
ADIM_KIMLIGI = re.compile(r"^[a-z][a-z0-9_]{0,15}$")
CALISTIRICILAR = {"sef_okur", "sef_yazar", "betik", "web"}
YETKILER = {"okur", "eylem"}
OZEL_KAYNAKLAR = {"orumcek"}
AG_ARACLARI = re.compile(r"\bWeb(Search|Fetch)\b")
KISISEL = re.compile(
    r"[\w.+-]+@[\w-]+\.[\w.]+"                                  # e-posta
    r"|(\+90|0)\s?5\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}"            # TR cep telefonu
    r"|\bTR\d{2}[\s\d]{20,30}"                                   # IBAN
    r"|\b(sk|pk|ghp|xox[abp])[-_][A-Za-z0-9_-]{12,}"              # API anahtarı
    r"|\b[A-Fa-f0-9]{32,}\b", re.I)                                # uzun onaltılık sır


def yukle(yol: Path | None = None) -> dict:
    """Ayarı okur ve biçimini denetler; bozuksa boş şema döner (Hive Mind emirsiz çalışır, sohbet bozulmaz)."""
    try:
        veri = json.loads((yol or AYAR).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    ekipler = veri.get("ekipler") if isinstance(veri, dict) else None
    if not isinstance(ekipler, dict):
        return {}
    temiz = {}
    for anahtar, ekip in ekipler.items():
        if not isinstance(ekip, dict) or not isinstance(ekip.get("isler"), dict):
            continue
        isler = {}
        for ad, is_ in ekip["isler"].items():
            if (isinstance(is_, dict) and is_.get("calistirici") in CALISTIRICILAR and is_.get("yetki") in YETKILER
                    and isinstance(is_.get("alanlar"), dict)):
                isler[ad] = is_
        temiz[anahtar] = {**ekip, "isler": isler}
    return temiz


def is_tanimi(ekip: str, is_turu: str, sema: dict | None = None) -> dict | None:
    sema = yukle() if sema is None else sema
    return ((sema.get(ekip) or {}).get("isler") or {}).get(is_turu)


def alanlari_dogrula(tanim: dict, alanlar: object) -> dict:
    """Alanları tanıma göre süzer: bilinmeyen alan reddedilir, metin temizlenir ve sınırlanır, seçim listede olmalı."""
    if not isinstance(alanlar, dict):
        raise ValueError("alanlar bir nesne olmalı")
    tanimli = tanim["alanlar"]
    fazla = sorted(set(alanlar) - set(tanimli))
    if fazla:
        raise ValueError(f"tanımsız alan: {', '.join(temizle(a, 30) for a in fazla[:3])}")
    temiz = {}
    for ad, kural in tanimli.items():
        deger = alanlar.get(ad)
        if deger is None or (isinstance(deger, str) and not deger.strip()):
            if kural.get("zorunlu"):
                raise ValueError(f"eksik alan: {ad}")
            continue
        if kural.get("tip") == "secim":
            if deger not in kural.get("degerler", []):
                raise ValueError(f"{ad} şunlardan biri olmalı: {', '.join(kural.get('degerler', []))}")
            temiz[ad] = deger
            continue
        if not isinstance(deger, str):
            raise ValueError(f"{ad} metin olmalı")
        metin = " ".join(temizle(deger, int(kural.get("sinir", 300)) * 2).split())[:int(kural.get("sinir", 300))]
        if kural.get("desen") and not re.fullmatch(kural["desen"], metin):
            raise ValueError(f"{ad} biçimi geçersiz")
        temiz[ad] = metin
    return temiz


def plan_dogrula(adimlar: object, sema: dict | None = None) -> list[dict]:
    """Adımları doğrular ve bağımlılık sırasına (topolojik) dizer. Dönüş: temiz adım listesi."""
    sema = yukle() if sema is None else sema
    if not isinstance(adimlar, list) or not adimlar:
        raise ValueError("plan en az bir adım içermeli")
    if len(adimlar) > EN_FAZLA_ADIM:
        raise ValueError(f"plan en fazla {EN_FAZLA_ADIM} adım olabilir")
    temiz, kimlikler = [], set()
    for i, adim in enumerate(adimlar, 1):
        if not isinstance(adim, dict):
            raise ValueError(f"{i}. adım nesne değil")
        kimlik = str(adim.get("id") or f"a{i}")
        if not ADIM_KIMLIGI.fullmatch(kimlik) or kimlik in kimlikler:
            raise ValueError(f"{i}. adımın kimliği geçersiz ya da tekrar ediyor")
        kimlikler.add(kimlik)
        ekip, is_turu = str(adim.get("ekip") or ""), str(adim.get("is_turu") or "")
        tanim = is_tanimi(ekip, is_turu, sema)
        if tanim is None:
            raise ValueError(f"{kimlik}: {temizle(ekip, 20)}/{temizle(is_turu, 20)} tanımlı bir iş değil")
        if not tanim.get("acik"):
            raise ValueError(f"{kimlik}: {ekip}/{is_turu} şu an kapalı (Görkem ayarlar/emirler.json'dan açar)")
        bagimli = adim.get("bagimli") or []
        if not isinstance(bagimli, list) or not all(isinstance(b, str) for b in bagimli):
            raise ValueError(f"{kimlik}: bagimli bir kimlik listesi olmalı")
        temiz.append({"id": kimlik, "ekip": ekip, "is_turu": is_turu,
                      "alanlar": alanlari_dogrula(tanim, adim.get("alanlar") or {}), "bagimli": sorted(set(bagimli))})
    for a in temiz:
        bilinmeyen = [b for b in a["bagimli"] if b not in kimlikler or b == a["id"]]
        if bilinmeyen:
            raise ValueError(f"{a['id']}: bilinmeyen ya da kendine bağımlılık: {', '.join(bilinmeyen)}")
    # Kahn: döngü varsa bazı adımlar hiç sıraya giremez
    sirali, kalan = [], {a["id"]: set(a["bagimli"]) for a in temiz}
    while kalan:
        hazir = sorted(k for k, d in kalan.items() if not d)
        if not hazir:
            raise ValueError("planda bağımlılık döngüsü var")
        for k in hazir:
            sirali.append(k)
            del kalan[k]
        for d in kalan.values():
            d.difference_update(hazir)
    sira = {k: i for i, k in enumerate(sirali)}
    sizinti_denetle(temiz, sema)
    return sorted(temiz, key=lambda a: sira[a["id"]])


def aga_cikar(tanim: dict) -> bool:
    return tanim["calistirici"] == "web" or bool(AG_ARACLARI.search(str(tanim.get("araclar") or "")))


def sizinti_denetle(adimlar: list[dict], sema: dict) -> None:
    """Ağa çıkan adımın atalarında özel kaynak olamaz; ağa giden alanlarda kişisel veri olamaz."""
    bag = {a["id"]: a["bagimli"] for a in adimlar}
    ekip = {a["id"]: a["ekip"] for a in adimlar}

    def atalar(k: str, gorulen: set | None = None) -> set:
        gorulen = set() if gorulen is None else gorulen
        for b in bag.get(k, []):
            if b not in gorulen:
                gorulen.add(b)
                atalar(b, gorulen)
        return gorulen

    for a in adimlar:
        if not aga_cikar(is_tanimi(a["ekip"], a["is_turu"], sema)):
            continue
        ozel = sorted(x for x in atalar(a["id"]) if ekip[x] in OZEL_KAYNAKLAR)
        if ozel:
            raise ValueError(f"{a['id']}: ağa çıkan adım özel kaynaklı adımın ({', '.join(ozel)}) çıktısını alamaz "
                             "(mail/takvim verisi dışarı sızmasın); bu adımı bağımsız kur")
        if any(KISISEL.search(str(v)) for v in a["alanlar"].values()):
            raise ValueError(f"{a['id']}: ağa giden alanlarda kişisel veri (e-posta, telefon, IBAN, anahtar) olamaz")


def yetki(adim: dict, sema: dict | None = None) -> str:
    tanim = is_tanimi(adim["ekip"], adim["is_turu"], sema)
    return tanim["yetki"] if tanim else "eylem"


def kartlar(sema: dict | None = None) -> str:
    """Sistem istemine eklenen şef kartları: her açık iş tek satır + alanlar + örnek."""
    sema = yukle() if sema is None else sema
    satirlar = []
    for anahtar, ekip in sema.items():
        satirlar.append(f"[{anahtar}] {ekip.get('ad', anahtar)}: {ekip.get('kart', '')}")
        for ad, is_ in ekip["isler"].items():
            if not is_.get("acik"):
                continue
            alanlar = ", ".join(f"{a}{'' if k.get('zorunlu') else '?'}"
                                + (f"=[{'|'.join(k['degerler'])}]" if k.get("tip") == "secim" else "")
                                for a, k in is_["alanlar"].items()) or "-"
            satirlar.append(f"  - {ad} ({is_['yetki']}): {is_.get('aciklama', '')} Alanlar: {alanlar}. "
                            f"Örnek: {json.dumps(is_.get('ornek', {}), ensure_ascii=False)}")
        kapali = [ad for ad, is_ in ekip["isler"].items() if not is_.get("acik")]
        if kapali:
            satirlar.append(f"  (kapalı: {', '.join(kapali)})")
    return "\n".join(satirlar)
