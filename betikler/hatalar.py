"""Hata sınıfları (OpenJarvis errors dersi) ve döngü koruması (OpenJarvis LoopGuard dersi).

Her başarısız çalışma üç sınıftan birine girer; yürütücü kararını buna göre verir:
  yeniden : geçici (hız sınırı, aşırı yük, ağ, zaman aşımı) → bekleyip en fazla DENEME_SINIRI kez dene
  kalici  : aynı istek asla başarılı olmaz (yetki, bütçe/tur sınırı, bağlam taşması, şema) → tekrar deneme, raporla
  sor     : şef emin değil ya da bilgi eksik (bilgi_gerekli) → Görkem'e sor
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import deque

DENEME_SINIRI = 3
BEKLEMELER = (5, 20, 60)   # sn: üstel geri çekilme
GECICI = re.compile(r"rate.?limit|\b429\b|\b5(02|03|29)\b|overload|aşırı yük|timeout|timed out|zaman aşımı|"
                    r"ECONNRESET|ETIMEDOUT|network|bağlantı", re.I)
KALICI = re.compile(r"\b40[13]\b|unauthori[sz]ed|forbidden|invalid.{0,12}(api.?key|x-api-key)|authenticat|"
                    r"prompt is too long|context.{0,20}(length|window|limit)|too many tokens|credit balance", re.I)
KALICI_ALTTUR = {"error_max_budget_usd", "error_max_turns", "error_during_execution"}


def siniflandir(sonuc: dict | None, ozet: dict | None = None) -> str | None:
    """sonuc: claude -p JSON çıktısı; ozet: şemadan geçmiş şef özeti (None = şemaya uymadı).
    Dönüş: None (başarı) | 'yeniden' | 'kalici' | 'sor'."""
    sonuc = sonuc or {}
    if ozet and ozet.get("durum") == "bilgi_gerekli":
        return "sor"
    if ozet and ozet.get("durum") in ("tamam", "bilgi_yok"):
        return None
    metin = f"{sonuc.get('result', '')} {sonuc.get('subtype', '')}"
    if sonuc.get("subtype") in KALICI_ALTTUR or KALICI.search(metin):
        return "kalici"
    if GECICI.search(metin):
        return "yeniden"
    if sonuc.get("is_error"):
        return "yeniden"          # bilinmeyen çalışma hatası: bir kez daha denemeye değer
    return "kalici"               # model çalıştı ama şemaya uymadı ya da kendisi "hata" dedi


class DonguKorumasi:
    """Bir Hive Mind oturumunda (tek MCP süreci) dejenere araç döngülerini yakalar.
    - aynı (araç, argüman) özeti AYNI_SINIR kez → reddet
    - araç adı dizisinde A-B-A-B (ya da A-B-C-A-B-C) paslaşması PENCERE içinde → ilk sefer uyar, sonra reddet
    - tek araca toplam ARAC_BUTCESI çağrı"""

    AYNI_SINIR = 3
    PENCERE = 6
    ARAC_BUTCESI = 12

    def __init__(self) -> None:
        self.sayac: dict[str, int] = {}
        self.arac_sayac: dict[str, int] = {}
        self.dizi: deque[str] = deque(maxlen=self.PENCERE * 2)
        self.uyarilan: set[str] = set()

    @staticmethod
    def _ozet(ad: str, girdi: dict) -> str:
        return hashlib.sha256(json.dumps([ad, girdi], sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def denetle(self, ad: str, girdi: dict) -> str | None:
        """Çağrı serbestse None, değilse modele dönecek ret metni."""
        anahtar = self._ozet(ad, girdi)
        self.sayac[anahtar] = self.sayac.get(anahtar, 0) + 1
        self.arac_sayac[ad] = self.arac_sayac.get(ad, 0) + 1
        self.dizi.append(ad)
        if self.sayac[anahtar] >= self.AYNI_SINIR:
            return "döngü: bu araç aynı girdiyle zaten çağrıldı; sonucu kullan ya da Görkem'e durumu söyle"
        if self.arac_sayac[ad] > self.ARAC_BUTCESI:
            return f"döngü: {ad} bu oturumda çok kez çağrıldı; elindekiyle cevap ver"
        dongu = self._paslasma()
        if dongu:
            if dongu in self.uyarilan:
                return f"döngü: {dongu} paslaşması sürüyor; dur ve elindekiyle cevap ver"
            self.uyarilan.add(dongu)
        return None

    def _paslasma(self) -> str | None:
        d = list(self.dizi)[-self.PENCERE:]
        for boy in (2, 3):
            if len(d) >= boy * 2 and len(set(d[-boy:])) == boy and d[-boy:] == d[-2 * boy:-boy]:
                return "-".join(d[-boy:])
        return None
