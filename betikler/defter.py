"""Görev defteri (SQLite, veri/defter.db): planlar, görevler, izler, onay politikaları, hafıza gerçekleri.

OpenJarvis AgentManager + A2A dersi. Her görev bir durum makinesinden geçer; geçişleri KOD denetler:

  onay_bekliyor → gonderildi → calisiyor → tamam | hata | bilgi_gerekli
        └→ iptal      └→ iptal     └→ gonderildi (yeniden deneme)
  bilgi_gerekli → gonderildi (Görkem bilgi verince) | iptal          hata → gonderildi (Görkem "tekrar") | iptal

Onay kimliği yalnız onay anında kodla üretilir; şef emri bu kimlikle alır. Bilgisayar kapanınca "calisiyor" kalan
görevler açılışta hata (yarim_kaldi) olur. Serbest metin (sonuç özeti) temizlenmiş ve sınırlı saklanır.
"""
from __future__ import annotations

import json
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

import ortak
from ortak import VERI, temizle

DEFTER = VERI / "defter.db"
BAYAT = timedelta(minutes=30)      # bir şef oturumu en fazla ~10 dk; 30 dk "calisiyor" = yarım kalmış
GECISLER = {
    "onay_bekliyor": {"gonderildi", "iptal"},
    "gonderildi": {"calisiyor", "iptal"},
    "calisiyor": {"tamam", "hata", "bilgi_gerekli", "gonderildi"},
    "bilgi_gerekli": {"gonderildi", "iptal"},
    "hata": {"gonderildi", "iptal"},
    "tamam": set(),
    "iptal": set(),
}
BITMIS = {"tamam", "hata", "iptal", "bilgi_gerekli"}
SONUC_SINIR = 4000
_kilit = threading.Lock()

SEMA = """
CREATE TABLE IF NOT EXISTS planlar (
  id INTEGER PRIMARY KEY, ozet TEXT NOT NULL, kaynak TEXT NOT NULL, olusturma TEXT NOT NULL,
  onay TEXT, onay_zamani TEXT, onay_kanali TEXT);
CREATE TABLE IF NOT EXISTS gorevler (
  id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES planlar(id), adim TEXT NOT NULL, ekip TEXT NOT NULL,
  is_turu TEXT NOT NULL, alanlar TEXT NOT NULL, bagimli TEXT NOT NULL, yetki TEXT NOT NULL, durum TEXT NOT NULL,
  sonuc TEXT, hata_sinifi TEXT, deneme INTEGER NOT NULL DEFAULT 0, ek_bilgi TEXT,
  olusturma TEXT NOT NULL, guncelleme TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS izler (
  id INTEGER PRIMARY KEY, zaman TEXT NOT NULL, kim TEXT NOT NULL, model TEXT, sure_ms INTEGER, maliyet REAL,
  tur_sayisi INTEGER, girdi_token INTEGER, cikti_token INTEGER, basari INTEGER NOT NULL, ayrinti TEXT,
  gorev_id INTEGER);
CREATE TABLE IF NOT EXISTS politikalar (
  anahtar TEXT PRIMARY KEY, karar TEXT NOT NULL CHECK (karar IN ('evet', 'hayir')), zaman TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gercekler (
  id INTEGER PRIMARY KEY, metin TEXT NOT NULL UNIQUE, guven TEXT NOT NULL CHECK (guven IN ('guvenli', 'karantina')),
  kaynak TEXT NOT NULL, zaman TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dersler (
  id INTEGER PRIMARY KEY, zaman TEXT NOT NULL, ekip TEXT NOT NULL, is_turu TEXT NOT NULL, tur TEXT NOT NULL,
  metin TEXT NOT NULL, gorev_id INTEGER);
CREATE INDEX IF NOT EXISTS gorev_plan ON gorevler(plan_id);
CREATE INDEX IF NOT EXISTS iz_zaman ON izler(zaman);
"""


def _simdi() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def baglan(yol: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Tek işlemlik bağlantı: başarıda commit, hatada rollback, her durumda kapanır (Windows'ta dosya kilitlenmesin)."""
    yol = yol or DEFTER
    yol.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(yol, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SEMA)
        with db:
            yield db
    finally:
        db.close()


def _gorev(satir: sqlite3.Row) -> dict:
    g = dict(satir)
    g["alanlar"] = json.loads(g["alanlar"])
    g["bagimli"] = json.loads(g["bagimli"])
    g["sonuc"] = json.loads(g["sonuc"]) if g["sonuc"] else None
    return g


# ---------------------------------------------------------------- planlar ve görevler
def plan_ekle(ozet: str, adimlar: list[dict], yetkiler: list[str], kaynak: str = "hive") -> int:
    """Doğrulanmış adımları (emirler.plan_dogrula) onay_bekliyor olarak yazar."""
    an = _simdi()
    with _kilit, baglan() as db:
        plan_id = db.execute("INSERT INTO planlar (ozet, kaynak, olusturma) VALUES (?, ?, ?)",
                             (temizle(ozet, 300), kaynak, an)).lastrowid
        for adim, yetki in zip(adimlar, yetkiler):
            db.execute("INSERT INTO gorevler (plan_id, adim, ekip, is_turu, alanlar, bagimli, yetki, durum, olusturma, "
                       "guncelleme) VALUES (?, ?, ?, ?, ?, ?, ?, 'onay_bekliyor', ?, ?)",
                       (plan_id, adim["id"], adim["ekip"], adim["is_turu"],
                        json.dumps(adim["alanlar"], ensure_ascii=False), json.dumps(adim["bagimli"]), yetki, an, an))
    return plan_id


def plan(plan_id: int) -> dict | None:
    with baglan() as db:
        p = db.execute("SELECT * FROM planlar WHERE id = ?", (plan_id,)).fetchone()
        if p is None:
            return None
        gorevler = [_gorev(s) for s in db.execute("SELECT * FROM gorevler WHERE plan_id = ? ORDER BY id", (plan_id,))]
    return {**dict(p), "gorevler": gorevler}


def plan_durumu(p: dict) -> str:
    """Planın tek kelimelik durumu: görevlerinden türetilir (saklanmaz, çelişemez)."""
    durumlar = {g["durum"] for g in p["gorevler"]}
    for d in ("onay_bekliyor", "calisiyor", "gonderildi", "bilgi_gerekli", "hata"):
        if d in durumlar:
            return d
    return "tamam" if durumlar == {"tamam"} else "iptal" if durumlar <= {"iptal"} else "tamam"


def bekleyen_planlar() -> list[dict]:
    with baglan() as db:
        kimlikler = [s[0] for s in db.execute(
            "SELECT DISTINCT plan_id FROM gorevler WHERE durum = 'onay_bekliyor' ORDER BY plan_id DESC")]
    return [p for p in (plan(k) for k in kimlikler) if p]


def son_planlar(sinir: int = 8) -> list[dict]:
    with baglan() as db:
        kimlikler = [s[0] for s in db.execute("SELECT id FROM planlar ORDER BY id DESC LIMIT ?", (sinir,))]
    return [p for p in (plan(k) for k in kimlikler) if p]


def en_buyuk_plan_id() -> int:
    with baglan() as db:
        return db.execute("SELECT COALESCE(MAX(id), 0) FROM planlar").fetchone()[0]


def gecis(gorev_id: int, yeni: str, **alan) -> dict:
    """Durum makinesi: izin verilmeyen geçiş ValueError. alan: sonuc (dict), hata_sinifi, ek_bilgi, deneme (int)."""
    with _kilit, baglan() as db:
        s = db.execute("SELECT * FROM gorevler WHERE id = ?", (gorev_id,)).fetchone()
        if s is None:
            raise ValueError("görev yok")
        if yeni not in GECISLER[s["durum"]]:
            raise ValueError(f"geçersiz geçiş: {s['durum']} → {yeni}")
        sonuc = alan.get("sonuc")
        db.execute("UPDATE gorevler SET durum = ?, guncelleme = ?, sonuc = COALESCE(?, sonuc), "
                   "hata_sinifi = ?, ek_bilgi = COALESCE(?, ek_bilgi), deneme = COALESCE(?, deneme) WHERE id = ?",
                   (yeni, _simdi(), json.dumps(sonuc, ensure_ascii=False)[:SONUC_SINIR * 2] if sonuc else None,
                    alan.get("hata_sinifi"), temizle(alan["ek_bilgi"], 500) if alan.get("ek_bilgi") else None,
                    alan.get("deneme"), gorev_id))
        g = _gorev(db.execute("SELECT * FROM gorevler WHERE id = ?", (gorev_id,)).fetchone())
        ders = ders_cikar(s["durum"], g)
        if ders:
            db.execute("INSERT INTO dersler (zaman, ekip, is_turu, tur, metin, gorev_id) VALUES (?, ?, ?, ?, ?, ?)",
                       (_simdi(), g["ekip"], g["is_turu"], ders[0], temizle(ders[1], 400), gorev_id))
        return g


# ---------------------------------------------------------------- dersler (kod, 0 token)
def ders_cikar(eski: str, g: dict) -> tuple[str, str] | None:
    """Geçişten ders: (tür, metin) ya da None. Şef metni yalnız veri olarak, kısaltılıp taşınır.
      hata         : adım başarısız oldu (sınıf + neden)
      eksik_bilgi  : şef bilgi istedi; plan bu alanı baştan vermeliydi
      duzeltme     : Görkem eksik bilgiyi verdi (en değerli ders: bir dahaki planda bu baştan yazılmalı)
      red          : Görkem onay beklerken planı iptal etti
      gecici       : iş ancak birden çok denemede oldu"""
    s = g["sonuc"] or {}
    yeni = g["durum"]
    if yeni == "hata":
        return "hata", f"{g['hata_sinifi'] or '-'}: {temizle(s.get('ozet'), 200)}"
    if yeni == "bilgi_gerekli":
        return "eksik_bilgi", temizle(s.get("eksik") or s.get("ozet"), 200)
    if eski == "bilgi_gerekli" and yeni == "gonderildi" and g["ek_bilgi"]:
        return "duzeltme", f"Eksik: {temizle(s.get('eksik'), 150)} → Görkem: {temizle(g['ek_bilgi'], 200)}"
    if eski == "onay_bekliyor" and yeni == "iptal" and s.get("ozet") == "Görkem iptal etti":
        return "red", temizle(json.dumps(g["alanlar"], ensure_ascii=False), 200)
    if yeni == "tamam" and (g["deneme"] or 0) > 1:
        return "gecici", f"{g['deneme']} denemede oldu"
    return None


def dersler(sinir: int = 50, ekip: str | None = None) -> list[dict]:
    with baglan() as db:
        return [dict(s) for s in db.execute(
            "SELECT * FROM dersler WHERE (? IS NULL OR ekip = ?) ORDER BY id DESC LIMIT ?", (ekip, ekip, sinir))]


def plan_onayla(plan_id: int, kanal: str) -> str:
    """Bekleyen bütün adımları gonderildi yapar ve onay kimliğini basar. Kimlik yalnız burada üretilir."""
    p = plan(plan_id)
    if p is None or not any(g["durum"] == "onay_bekliyor" for g in p["gorevler"]):
        raise ValueError("onay bekleyen plan yok")
    onay = f"O{plan_id}-{secrets.token_hex(3).upper()}"
    with _kilit, baglan() as db:
        db.execute("UPDATE planlar SET onay = ?, onay_zamani = ?, onay_kanali = ? WHERE id = ?",
                   (onay, _simdi(), temizle(kanal, 20), plan_id))
    for g in p["gorevler"]:
        if g["durum"] == "onay_bekliyor":
            gecis(g["id"], "gonderildi")
    return onay


def plan_iptal(plan_id: int, neden: str = "") -> int:
    p = plan(plan_id)
    if p is None:
        raise ValueError("plan yok")
    sayi = 0
    for g in p["gorevler"]:
        if "iptal" in GECISLER[g["durum"]] and g["durum"] != "calisiyor":
            gecis(g["id"], "iptal", sonuc={"durum": "iptal", "ozet": temizle(neden, 200) or "İptal edildi."})
            sayi += 1
    return sayi


def bayat_temizle(simdi: datetime | None = None) -> int:
    """Açılışta: süresi aşmış "calisiyor" görevler yarım kalmıştır (bilgisayar kapandı, süreç öldü)."""
    sinir = ((simdi or datetime.now()) - BAYAT).isoformat(timespec="seconds")
    with baglan() as db:
        kimlikler = [s[0] for s in db.execute(
            "SELECT id FROM gorevler WHERE durum = 'calisiyor' AND guncelleme < ?", (sinir,))]
    for k in kimlikler:
        gecis(k, "hata", hata_sinifi="yarim_kaldi",
              sonuc={"durum": "hata", "ozet": "Çalışırken yarım kaldı (süreç kapandı)."})
    return len(kimlikler)


# ---------------------------------------------------------------- izler (trace) ve ölçüm
def iz_yaz(kim: str, sonuc: dict, model: str = "", gorev_id: int | None = None) -> None:
    """claude -p JSON çıktısından süre, maliyet, tur ve token. İz yazımı asla çağıranı düşürmez."""
    try:
        kullanim = sonuc.get("usage") if isinstance(sonuc.get("usage"), dict) else {}
        sayi = lambda d: d if isinstance(d, (int, float)) else None  # noqa: E731
        with _kilit, baglan() as db:
            db.execute("INSERT INTO izler (zaman, kim, model, sure_ms, maliyet, tur_sayisi, girdi_token, cikti_token, "
                       "basari, ayrinti, gorev_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (_simdi(), temizle(kim, 40), temizle(model, 40), sayi(sonuc.get("duration_ms")),
                        sayi(sonuc.get("total_cost_usd")), sayi(sonuc.get("num_turns")),
                        sayi(kullanim.get("input_tokens")), sayi(kullanim.get("output_tokens")),
                        0 if sonuc.get("is_error") else 1, temizle(sonuc.get("subtype"), 40) or None, gorev_id))
    except (sqlite3.Error, OSError, AttributeError):
        pass


ortak.IZ_YAZICI = iz_yaz


def olcum(gun: int = 7, simdi: datetime | None = None) -> dict:
    """Panel ve haftalık rapor: bugünkü ve son N günlük maliyet, çağrı, başarısızlık; günlük maliyet dizisi."""
    simdi = simdi or datetime.now()
    bugun = simdi.date().isoformat()
    bas = (simdi.date() - timedelta(days=gun - 1)).isoformat()
    with baglan() as db:
        gunluk = {s["g"]: s for s in db.execute(
            "SELECT substr(zaman, 1, 10) AS g, COUNT(*) AS cagri, COALESCE(SUM(maliyet), 0) AS maliyet, "
            "SUM(1 - basari) AS hata FROM izler WHERE zaman >= ? GROUP BY g", (bas,))}
        kisiler = [dict(s) for s in db.execute(
            "SELECT kim, COUNT(*) AS cagri, ROUND(COALESCE(SUM(maliyet), 0), 4) AS maliyet, SUM(1 - basari) AS hata, "
            "CAST(AVG(sure_ms) AS INTEGER) AS ort_sure_ms FROM izler WHERE zaman >= ? GROUP BY kim "
            "ORDER BY maliyet DESC", (bas,))]
        gorev = {s["durum"]: s["n"] for s in db.execute(
            "SELECT durum, COUNT(*) AS n FROM gorevler WHERE olusturma >= ? GROUP BY durum", (bas,))}
    gunler = [(simdi.date() - timedelta(days=gun - 1 - i)).isoformat() for i in range(gun)]
    b = gunluk.get(bugun)
    return {"bugun": {"cagri": b["cagri"] if b else 0, "maliyet": round(b["maliyet"], 4) if b else 0.0,
                      "hata": b["hata"] if b else 0},
            "seri": [round(gunluk[g]["maliyet"], 4) if g in gunluk else 0.0 for g in gunler],
            "gunler": gunler, "kisiler": kisiler, "gorevler": gorev}


# ---------------------------------------------------------------- öğrenilen onay politikaları
def politika_yaz(ekip: str, is_turu: str, karar: str | None) -> None:
    """karar: 'evet' | 'hayir' | None (sil). Yalnız okur işlere verilir; bunu çağıran (hive.py) denetler."""
    anahtar = f"{ekip}/{is_turu}"
    with _kilit, baglan() as db:
        if karar is None:
            db.execute("DELETE FROM politikalar WHERE anahtar = ?", (anahtar,))
        else:
            db.execute("INSERT OR REPLACE INTO politikalar (anahtar, karar, zaman) VALUES (?, ?, ?)",
                       (anahtar, karar, _simdi()))


def politika(ekip: str, is_turu: str) -> str | None:
    with baglan() as db:
        s = db.execute("SELECT karar FROM politikalar WHERE anahtar = ?", (f"{ekip}/{is_turu}",)).fetchone()
    return s[0] if s else None


def politikalar() -> dict:
    with baglan() as db:
        return {s["anahtar"]: s["karar"] for s in db.execute("SELECT anahtar, karar FROM politikalar")}


# ---------------------------------------------------------------- hafıza gerçekleri
def gercek_ekle(metin: str, guven: str, kaynak: str) -> bool:
    try:
        with _kilit, baglan() as db:
            db.execute("INSERT INTO gercekler (metin, guven, kaynak, zaman) VALUES (?, ?, ?, ?)",
                       (temizle(metin, 200), guven, temizle(kaynak, 40), _simdi()))
        return True
    except sqlite3.IntegrityError:   # aynı gerçek zaten var
        return False


def gercekler(guven: str = "guvenli", sinir: int = 60) -> list[dict]:
    with baglan() as db:
        return [dict(s) for s in db.execute(
            "SELECT id, metin, zaman FROM gercekler WHERE guven = ? ORDER BY id DESC LIMIT ?", (guven, sinir))]


def ekip_gecmisi(ekip: str, sinir: int = 8) -> list[dict]:
    """Şef başına özet hafıza: o ekibe verilmiş son bitmiş işler (en yeni önce). Ayrı tablo yok; defterden türetilir."""
    with baglan() as db:
        return [_gorev(s) for s in db.execute(
            "SELECT * FROM gorevler WHERE ekip = ? AND durum IN ('tamam', 'hata', 'bilgi_gerekli') "
            "ORDER BY guncelleme DESC LIMIT ?", (ekip, sinir))]


def _kelimeler(metin: str) -> set[str]:
    return {k for k in re.findall(r"\w+", metin.lower().replace("İ", "i").replace("I", "ı")) if len(k) > 2}


def ara(sorgu: str, notlar: str = "", sinir: int = 8) -> list[dict]:
    """Hafızada arama: güvenli gerçekler, Görkem'in notları ve görev sonuçları. Kelime örtüşmesiyle sıralanır;
    Türkçe ekler için kelimenin ilk 5 harfi de eşleşir (motor/motoru). Karantinadaki gerçekler asla dönmez."""
    sorgu_k = _kelimeler(sorgu)
    if not sorgu_k:
        return []
    kokler = {k[:5] for k in sorgu_k}
    adaylar = [{"tur": "gercek", "metin": g["metin"], "zaman": g["zaman"]} for g in gercekler("guvenli", 500)]
    adaylar += [{"tur": "not", "metin": s.strip("- ").strip(), "zaman": ""} for s in notlar.splitlines() if s.strip()]
    with baglan() as db:
        for s in db.execute("SELECT id, ekip, is_turu, alanlar, sonuc, guncelleme FROM gorevler "
                            "WHERE sonuc IS NOT NULL ORDER BY id DESC LIMIT 500"):
            ozet = (json.loads(s["sonuc"]) or {}).get("ozet", "")
            adaylar.append({"tur": f"gorev {s['id']} {s['ekip']}/{s['is_turu']}", "zaman": s["guncelleme"],
                            "metin": f"{' '.join(str(v) for v in json.loads(s['alanlar']).values())} → {ozet}"})
    puanli = []
    for a in adaylar:
        k = _kelimeler(a["metin"])
        puan = len(sorgu_k & k) + 0.5 * len(kokler & {x[:5] for x in k})
        if puan:
            puanli.append((puan, a))
    puanli.sort(key=lambda x: x[1]["zaman"], reverse=True)   # eşit puanda en yeni önce (sıralama kararlı)
    puanli.sort(key=lambda x: -x[0])
    return [a for _, a in puanli[:sinir]]


def gercek_sil(gercek_id: int) -> bool:
    with _kilit, baglan() as db:
        return db.execute("DELETE FROM gercekler WHERE id = ?", (gercek_id,)).rowcount > 0
