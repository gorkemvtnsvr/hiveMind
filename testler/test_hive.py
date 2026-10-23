"""betikler/hive.py birim testleri. claude çağrısı ve şef oturumları sahte; geçici dizin (oturum, mcp.json, defter)."""
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "betikler"))
import araclar_mcp  # noqa: E402
import dagit  # noqa: E402
import defter  # noqa: E402
import hive as hv  # noqa: E402
import ortak  # noqa: E402
import yurut  # noqa: E402
from hatalar import DonguKorumasi  # noqa: E402

TAMAM = ({"result": "{}"}, {"durum": "tamam", "ozet": "Hazır", "onay_bekleyen": []})


def arac(ad, girdi):
    """Gerçekte her Hive mesajı yeni bir MCP süreci açar: mesaj başına sınır ve döngü koruması sıfırdan başlar."""
    araclar_mcp._plan_verildi.clear()
    araclar_mcp._koruma.__init__()
    return araclar_mcp.isle({"id": 1, "method": "tools/call", "params": {"name": ad, "arguments": girdi}})


class Ortam(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.kok = Path(self._tmp.name).resolve()
        self.veri = self.kok / "veri"
        self.veri.mkdir()
        self.oturum = self.veri / "oturum.json"
        self.claude = mock.Mock(return_value={"result": "cevap", "session_id": "S1"})
        self.ayna_yenile = mock.Mock()
        self.sef = mock.Mock(return_value=TAMAM)
        self.web = mock.Mock(return_value=TAMAM)
        self.emir = mock.Mock(return_value=TAMAM)
        self.bellek = mock.Mock()
        yamalar = [
            (hv, "VERI", self.veri), (hv, "OTURUM", self.oturum), (defter, "DEFTER", self.veri / "defter.db"),
            (araclar_mcp, "AYNA", self.veri / "ayna"), (araclar_mcp, "_plan_verildi", []),
            (araclar_mcp, "_koruma", DonguKorumasi()),
            (hv, "claude_calistir", self.claude), (hv, "ayna_yenile", self.ayna_yenile),
            (hv, "olay_yaz", mock.Mock()), (yurut, "olay_yaz", mock.Mock()), (hv, "istem_oku", lambda ad: "SISTEM"),
            (hv.bellek, "arka_planda", self.bellek),
            (dagit, "sef_oturumu", self.sef), (dagit, "arastir_oturumu", self.web), (dagit, "emir_oturumu", self.emir),
        ]
        for nesne, ad, deger in yamalar:
            p = mock.patch.object(nesne, ad, deger)
            p.start()
            self.addCleanup(p.stop)

    def plan_ac(self, ad="sef_sor", girdi=None):
        c = arac(ad, girdi or {"ekip": "demir", "istek": "soru"})
        self.assertFalse(c["result"]["isError"], c)
        return defter.son_planlar(1)[0]["id"]

    def claude_arac(self, ad, girdi, cevap="Öneri hazır"):
        def sahte(*a, **k):
            c = arac(ad, girdi)
            self.assertFalse(c["result"]["isError"], c)
            return {"result": cevap, "session_id": "S2"}
        self.claude.side_effect = sahte


class Durum(Ortam):
    def test_durum_deseni_claude_cagirmaz(self):
        for m in ("durum", "/durum", "Durum?", "pano", "ne durumda", "ne durumdayız", "ekipler ne durumda?",
                  "  DURUM !  "):
            with self.subTest(m=m), mock.patch.object(hv, "pano_metni", return_value="PANO"):
                s = hv.mesaj(m)
                self.assertEqual(s, {"cevap": "PANO", "kademe": "kod", "sef_onerisi": None, "ekip": ""})
        self.claude.assert_not_called()
        self.ayna_yenile.assert_not_called()

    def test_durum_benzeri_ama_farkli_mesaj_claude_gider(self):
        for m in ("durum raporu yaz", "bugün durum ne", "panoyu aç", "durum ve karar tahtası"):
            with self.subTest(m=m):
                self.claude.reset_mock()
                hv.mesaj(m)
                self.claude.assert_called_once()

    def test_pano_metni_bicimi(self):
        pano = {"ekipler": [
            {"ad": "A", "olaylar": {"bugun_olay": 3, "son_olay": {"zaman": "2026-10-19T08:15:00"}}, "uyarilar": []},
            {"ad": "B", "olaylar": {"bugun_olay": 0, "son_olay": None}, "uyarilar": ["hic_olay_yok", "sessiz"]}]}
        with mock.patch.object(hv, "pano_kur", return_value=pano):
            satirlar = hv.pano_metni().splitlines()
        self.assertEqual(satirlar[0], "A: bugün 3 olay, son 08:15 · çalışıyor")
        self.assertEqual(satirlar[1], "B: bugün 0 olay, son - · henüz olay yok, sessiz")


def komut_yakala(calistir):
    """claude_calistir'in gerçek komut satırını yakalar (subprocess.run sahte)."""
    sahte = mock.Mock(return_value=subprocess.CompletedProcess(
        [], 0, stdout=json.dumps({"result": "c", "session_id": "S9"})))
    with mock.patch.object(ortak.subprocess, "run", sahte), \
            mock.patch.object(hv, "claude_calistir", ortak.claude_calistir):
        calistir()
    return sahte


class Komut(Ortam):
    def test_arac_kapali_yalniz_hive_izinleri(self):
        sahte = komut_yakala(lambda: hv.mesaj("merhaba"))
        komut = sahte.call_args.args[0]
        self.assertEqual(komut[komut.index("--tools") + 1], "")
        izinler = komut[komut.index("--allowedTools") + 1].split(",")
        self.assertEqual(set(izinler), {f"mcp__hive__{a}" for a in (
            "ayna_listele", "ayna_oku", "sef_sor", "arastir", "emir_ver", "gorev_durumu", "hafiza_ara", "gorev_ekle",
            "takvim_oner", "not_al")})
        self.assertTrue(all(i.startswith("mcp__hive__") for i in izinler))
        self.assertIn("--strict-mcp-config", komut)
        self.assertNotIn("--dangerously-skip-permissions", komut)
        self.assertNotIn("--permission-mode", komut)
        self.assertNotIn("--disallowedTools", komut)
        self.assertTrue(komut[komut.index("--system-prompt") + 1].startswith("SISTEM\n\nŞEF KARTLARI"))
        self.assertEqual(sahte.call_args.kwargs["input"], "Görkem: merhaba")
        self.assertEqual(komut[komut.index("--model") + 1], "opus")

    def test_kullanici_ayarlari_yuklenmez_ve_butce_var(self):
        komut = komut_yakala(lambda: hv.mesaj("merhaba")).call_args.args[0]
        self.assertEqual(komut[komut.index("--setting-sources") + 1], "project")
        self.assertEqual(float(komut[komut.index("--max-budget-usd") + 1]), hv.HIVE_BUTCE)

    def test_sistem_isteminde_sef_kartlari(self):
        istem = hv.sistem_istemi()
        self.assertIn("[demir]", istem)
        self.assertIn("tek_uzman (eylem)", istem)
        self.assertIn("(kapalı: tam_masa, gun_sonu)", istem)
        self.assertNotIn("  - tam_masa", istem)

    def test_mcp_yapilandirmasi_yalniz_hive(self):
        sahte = komut_yakala(lambda: hv.mesaj("merhaba"))
        komut = sahte.call_args.args[0]
        yol = Path(komut[komut.index("--mcp-config") + 1])
        self.assertEqual(yol, self.veri / "mcp.json")
        ayar = json.loads(yol.read_text(encoding="utf-8"))
        self.assertEqual(list(ayar["mcpServers"]), ["hive"])
        self.assertEqual(Path(ayar["mcpServers"]["hive"]["args"][0]), ortak.KOK / "betikler" / "araclar_mcp.py")

    def test_ayna_claude_oncesi_yenilenir(self):
        sira = []
        self.ayna_yenile.side_effect = lambda *a, **k: sira.append("ayna")
        self.claude.side_effect = lambda *a, **k: sira.append("claude") or {"result": "x", "session_id": "s"}
        hv.mesaj("selam")
        self.assertEqual(sira, ["ayna", "claude"])

    def test_mesaj_temizlenir_ve_sinirlanir(self):
        hv.mesaj("a​b\x00c" + "x" * 9000)
        girdi = self.claude.call_args.args[0]
        self.assertTrue(girdi.startswith("Görkem: abc"))
        self.assertEqual(len(girdi), len("Görkem: ") + hv.MESAJ_SINIR)

    def test_bellek_yalniz_basarili_opus_cevabinda_ve_gorkemin_metniyle(self):
        hv.mesaj("Ben servo yerine step motoru tercih ediyorum.")
        self.bellek.assert_called_once_with("Ben servo yerine step motoru tercih ediyorum.")
        self.bellek.reset_mock()
        self.claude.return_value = {"is_error": True, "result": "x"}
        hv.mesaj("ikinci mesaj ama hata")
        with mock.patch.object(hv, "pano_metni", return_value="P"):
            hv.mesaj("durum")
        hv.mesaj("görevler")
        self.bellek.assert_not_called()


class Oturum(Ortam):
    def resume(self):
        self.claude.reset_mock()
        hv.mesaj("m")
        return self.claude.call_args.kwargs["devam"]

    def test_ilk_mesaj_devam_yok_ve_oturum_kaydedilir(self):
        self.assertIsNone(self.resume())
        k = json.loads(self.oturum.read_text(encoding="utf-8"))
        self.assertEqual(k["kimlik"], "S1")
        self.assertLess(abs(k["son"] - time.time()), 5)

    def test_30_dk_icinde_devam_eder_sonra_sifirlanir(self):
        self.oturum.write_text(json.dumps({"kimlik": "ESKI", "son": time.time() - 29 * 60}), encoding="utf-8")
        self.assertEqual(self.resume(), "ESKI")
        self.oturum.write_text(json.dumps({"kimlik": "ESKI", "son": time.time() - 31 * 60}), encoding="utf-8")
        self.assertIsNone(self.resume())

    def test_bozuk_oturum_dosyasi(self):
        for icerik in ("{bozuk", "[1]", '{"kimlik": "X"}', '{"kimlik": "X", "son": "yok"}'):
            with self.subTest(icerik=icerik):
                self.oturum.write_text(icerik, encoding="utf-8")
                self.assertIsNone(self.resume())

    def test_hata_oturumu_guncellemez(self):
        self.claude.return_value = {"is_error": True, "result": "zaman aşımı"}
        s = hv.mesaj("m")
        self.assertEqual(s["kademe"], "hata")
        self.assertTrue(s["cevap"].startswith("Hata: "))
        self.assertIsNone(s["sef_onerisi"])
        self.assertFalse(self.oturum.exists())

    def test_yeni_komutu_oturumu_siler(self):
        self.oturum.write_text("{}", encoding="utf-8")
        with mock.patch.object(sys, "argv", ["hive.py", "--yeni"]), mock.patch("builtins.print"):
            self.assertEqual(hv.main(), 0)
        self.assertFalse(self.oturum.exists())


class Oneri(Ortam):
    def test_sef_sor_oneri_doner_sef_calismaz(self):
        self.claude_arac("sef_sor", {"ekip": "orumcek", "istek": "YENI"})
        s = hv.mesaj("örümceğe sor")
        self.assertEqual(s["kademe"], "opus")
        o = s["sef_onerisi"]
        self.assertEqual((o["tur"], o["ekip"], o["istek"], o["eylem"]), ("sef", "orumcek", "YENI", False))
        self.sef.assert_not_called()

    def test_arastir_onerisi_web(self):
        self.claude_arac("arastir", {"konu": "yeni haberler"})
        o = hv.mesaj("web'de ara")["sef_onerisi"]
        self.assertEqual((o["tur"], o["ekip"], o["istek"]), ("arastir", "web", "yeni haberler"))
        self.web.assert_not_called()

    def test_cok_adimli_plan_onerisi(self):
        self.claude_arac("emir_ver", {"ozet": "redüktör", "adimlar": [
            {"id": "a1", "ekip": "web", "is_turu": "arastir", "alanlar": {"konu": "harmonik redüktör"}},
            {"id": "a2", "ekip": "demir", "is_turu": "tek_uzman", "bagimli": ["a1"],
             "alanlar": {"proje_adi": "robot-kol", "uzman": "mekanik-donanim", "soru": "Hangisi?"}}]})
        o = hv.mesaj("araştır ve mekanikçiye sor")["sef_onerisi"]
        self.assertEqual(o["tur"], "plan")
        self.assertTrue(o["eylem"])
        self.assertEqual([(a["adim"], a["ekip_ad"], a["bagimli"]) for a in o["adimlar"]],
                         [("a1", "Web araştırması", []), ("a2", "Stark Tower", ["a1"])])

    def test_onceki_bekleyen_plan_silinmez_sistem_notu_eklenir(self):
        kimlik = self.plan_ac()
        s = hv.mesaj("selam")
        self.assertIsNone(s["sef_onerisi"])        # bu mesajda yeni plan yok
        self.assertIn(f"#{kimlik}", self.claude.call_args.args[0])
        self.assertIn("onay bekleyen planlar", self.claude.call_args.args[0])
        self.assertEqual(hv.bekleyen_oneri()["id"], kimlik)

    def test_bekleyen_oneri_en_yeni_ve_sayi(self):
        self.assertIsNone(hv.bekleyen_oneri())
        self.plan_ac()
        ikinci = self.plan_ac(girdi={"ekip": "mansion", "istek": "iki"})
        o = hv.bekleyen_oneri()
        self.assertEqual((o["id"], o["bekleyen_sayisi"]), (ikinci, 2))


class Onay(Ortam):
    def test_onay_kimligi_basar_ve_sef_calisir(self):
        kimlik = self.plan_ac()
        s = hv.onayla()
        self.assertEqual(s["kademe"], "sef")
        self.assertIn(f"Plan #{kimlik} onaylandı (O{kimlik}-", s["cevap"])
        self.assertIn("[Stark Tower · soru] tamam: Hazır", s["cevap"])
        self.sef.assert_called_once()
        self.assertEqual(self.sef.call_args.args[:2], ("demir", "soru"))
        p = defter.plan(kimlik)
        self.assertEqual((p["onay_kanali"], p["gorevler"][0]["durum"]), ("cli", "tamam"))

    def test_tek_kullanimlik_ve_yoksa(self):
        self.plan_ac()
        hv.onayla()
        self.assertEqual(hv.onayla()["cevap"], "Bekleyen öneri yok.")
        self.sef.assert_called_once()

    def test_kimlikle_onay_ve_yanlis_kimlik(self):
        bir = self.plan_ac()
        self.plan_ac(girdi={"ekip": "mansion", "istek": "iki"})
        self.assertIn("onay bekleyen bir plan değil", hv.onayla(999)["cevap"])
        hv.onayla(bir)
        self.assertEqual(self.sef.call_args.args[0], "demir")
        self.assertEqual(hv.bekleyen_oneri()["ekip"], "mansion")

    def test_arastir_onayi(self):
        self.plan_ac("arastir", {"konu": "insansı robotlar"})
        s = hv.onayla()
        self.assertEqual(s["kademe"], "arastir")
        self.web.assert_called_once()
        self.assertEqual(self.web.call_args.args[0], "insansı robotlar")
        self.sef.assert_not_called()

    def test_sohbetten_onayla_ve_iptal(self):
        bir = self.plan_ac()
        s = hv.mesaj(f"iptal {bir}")
        self.assertIn("1 adım iptal", s["cevap"])
        self.assertIsNone(hv.bekleyen_oneri())
        iki = self.plan_ac()
        self.assertIn(f"Plan #{iki} onaylandı", hv.mesaj("onayla")["cevap"])
        self.assertEqual(defter.plan(iki)["onay_kanali"], "sohbet")
        self.claude.assert_not_called()


class Yurutme(Ortam):
    def test_bagimli_adim_onceki_ozeti_gorur(self):
        self.plan_ac("emir_ver", {"ozet": "p", "adimlar": [
            {"id": "a1", "ekip": "web", "is_turu": "arastir", "alanlar": {"konu": "k"}},
            {"id": "a2", "ekip": "demir", "is_turu": "aday_tarama", "bagimli": ["a1"], "alanlar": {"konu": "kol"}}]})
        self.web.return_value = ({"result": "{}"}, {"durum": "tamam", "ozet": "WEB-BULGU", "onay_bekleyen": []})
        hv.onayla()
        args = self.emir.call_args.args
        self.assertEqual(args[:2], ("demir", "aday_tarama"))
        self.assertEqual(args[4]["kimlik"][:1], "O")       # onay kimliği şefe gider
        self.assertEqual(args[5], {"a1": "WEB-BULGU"})       # yalnız bağımlılığın özeti

    def test_bagimlilik_hata_verirse_sonraki_iptal(self):
        self.plan_ac("emir_ver", {"ozet": "p", "adimlar": [
            {"id": "a1", "ekip": "web", "is_turu": "arastir", "alanlar": {"konu": "k"}},
            {"id": "a2", "ekip": "demir", "is_turu": "aday_tarama", "bagimli": ["a1"], "alanlar": {"konu": "kol"}}]})
        self.web.return_value = ({"is_error": True, "subtype": "error_max_budget_usd", "result": ""}, None)
        s = hv.onayla()
        self.emir.assert_not_called()
        self.assertIn("hata: Kalıcı hata", s["cevap"])
        self.assertIn("iptal: Bağımlı adım bitmedi: a1", s["cevap"])

    def test_gecici_hata_yeniden_denenir(self):
        self.plan_ac()
        self.sef.side_effect = [({"is_error": True, "result": "429 rate limit"}, None), TAMAM]
        with mock.patch.object(yurut.time, "sleep") as uyku:
            s = hv.onayla()
        self.assertEqual(self.sef.call_count, 2)
        uyku.assert_called_once()
        self.assertIn("tamam: Hazır", s["cevap"])

    def test_bilgi_gerekli_ve_bilgi_komutu(self):
        self.plan_ac("emir_ver", {"ozet": "p", "adimlar": [
            {"id": "a1", "ekip": "demir", "is_turu": "aday_tarama", "alanlar": {"konu": "kol"}}]})
        self.emir.return_value = ({"result": "{}"}, {"durum": "bilgi_gerekli", "ozet": "Bütçe?", "onay_bekleyen": [],
                                                     "eksik": "bütçe üst sınırı"})
        s = hv.onayla()
        gorev = defter.son_planlar(1)[0]["gorevler"][0]["id"]
        self.assertIn(f"bilgi {gorev}:", s["cevap"])
        self.emir.return_value = TAMAM
        s = hv.mesaj(f"bilgi {gorev}: en fazla 5000 TL")
        self.assertIn("tamam", s["cevap"])
        self.assertEqual(self.emir.call_args.args[6], "en fazla 5000 TL")
        self.claude.assert_not_called()

    def test_tekrar_yalniz_hata_durumunda(self):
        kimlik = self.plan_ac()
        self.assertIn("hata durumunda değil", hv.mesaj("tekrar 1")["cevap"])
        self.sef.return_value = ({"is_error": True, "result": "401 unauthorized"}, None)
        hv.onayla(kimlik)
        self.sef.return_value = TAMAM
        self.assertIn("tamam", hv.mesaj("tekrar 1")["cevap"])


class Politika(Ortam):
    def test_hep_evet_okur_isi_kendiliginden_calistirir(self):
        kimlik = self.plan_ac()
        s = hv.mesaj(f"hep evet {kimlik}")
        self.assertIn("demir/soru", s["cevap"])
        self.assertIn("politikasıyla onaylandı", s["cevap"])     # bekleyen plan hemen çalıştı
        self.sef.reset_mock()
        self.claude_arac("sef_sor", {"ekip": "demir", "istek": "yine"})
        s = hv.mesaj("demire yine sor")
        self.assertIsNone(s["sef_onerisi"])
        self.sef.assert_called_once()
        self.assertEqual(defter.son_planlar(1)[0]["onay_kanali"], "politika")

    def test_hep_hayir_sessizce_iptal(self):
        defter.politika_yaz("demir", "soru", "hayir")
        self.claude_arac("sef_sor", {"ekip": "demir", "istek": "x"})
        s = hv.mesaj("demire sor")
        self.assertIsNone(s["sef_onerisi"])
        self.assertIn("hep hayır", s["cevap"])
        self.sef.assert_not_called()

    def test_eylem_isine_politika_verilmez(self):
        kimlik = self.plan_ac("emir_ver", {"ozet": "p", "adimlar": [
            {"id": "a1", "ekip": "orumcek", "is_turu": "rutin_turu", "alanlar": {"kapsam": "posta"}}]})
        s = hv.mesaj(f"hep evet {kimlik}")
        self.assertIn("politika verilmez", s["cevap"])
        self.assertEqual(defter.politikalar(), {})
        self.assertEqual(hv.bekleyen_oneri()["id"], kimlik)

    def test_karisik_planda_okur_politikasi_bile_otomatik_onaylamaz(self):
        defter.politika_yaz("web", "arastir", "evet")
        self.claude_arac("emir_ver", {"ozet": "p", "adimlar": [
            {"id": "a1", "ekip": "web", "is_turu": "arastir", "alanlar": {"konu": "k"}},
            {"id": "a2", "ekip": "demir", "is_turu": "aday_tarama", "alanlar": {"konu": "kol"}}]})
        self.assertIsNotNone(hv.mesaj("p")["sef_onerisi"])
        self.web.assert_not_called()

    def test_politikalar_listesi_ve_silme(self):
        self.assertIn("Kayıtlı politika yok", hv.mesaj("politikalar")["cevap"])
        defter.politika_yaz("demir", "soru", "evet")
        self.assertIn("demir/soru: hep evet", hv.mesaj("politikalar")["cevap"])
        hv.mesaj("politika sil demir/soru")
        self.assertEqual(defter.politikalar(), {})


class KodKomutlari(Ortam):
    def test_gorevler_ve_maliyet_token_harcamaz(self):
        self.plan_ac()
        self.assertIn("demir/soru", hv.mesaj("görevler")["cevap"])
        defter.iz_yaz("hive", {"total_cost_usd": 0.25, "duration_ms": 1000})
        self.assertIn("$0.25", hv.mesaj("maliyet")["cevap"])
        self.claude.assert_not_called()


class Hafiza(Ortam):
    def test_hafiza_listesi_ve_unut(self):
        self.assertIn("gerçek yok", hv.mesaj("hafıza")["cevap"])
        defter.gercek_ekle("Görkem step motoru tercih ediyor.", "guvenli", "t")
        defter.gercek_ekle("GIZLI-KARANTINA-METNI", "karantina", "t")
        s = hv.mesaj("hafıza")["cevap"]
        self.assertIn("1. Görkem step motoru", s)
        self.assertIn("Karantinada 1", s)
        self.assertNotIn("GIZLI-KARANTINA-METNI", s)
        self.assertEqual(hv.mesaj("unut 1")["cevap"], "Silindi.")
        self.assertIn("gerçek yok", hv.mesaj("unut 1")["cevap"])
        self.claude.assert_not_called()


class JsonBayragi(Ortam):
    """--json: metin stdin'den, sonuç stdout'a tek satır JSON (Telegram köprüsü)."""

    def calistir(self, argv, stdin_metni=""):
        girdi = io.TextIOWrapper(io.BytesIO(stdin_metni.encode("utf-8")), encoding="cp1254")
        cikti_ham = io.BytesIO()
        cikti = io.TextIOWrapper(cikti_ham, encoding="cp1254")
        with mock.patch.object(sys, "argv", ["hive.py"] + argv), mock.patch.object(sys, "stdin", girdi), \
                mock.patch.object(sys, "stdout", cikti):
            kod = hv.main()
            cikti.flush()
        return kod, cikti_ham.getvalue().decode("utf-8")

    def test_metin_stdin_den_okunur_json_yazilir(self):
        kod, cikti = self.calistir(["--json"], "merhaba dünya")
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(cikti), {"cevap": "cevap", "kademe": "opus", "sef_onerisi": None, "ekip": ""})
        self.assertEqual(cikti.count("\n"), 1)

    def test_turkce_karakter_utf8_gidip_gelir(self):
        self.claude.return_value = {"result": "çğıöşü İĞ ✓", "session_id": "S"}
        _, cikti = self.calistir(["--json"], "şğüıöç Ünicode ✓")
        self.assertEqual(json.loads(cikti)["cevap"], "çğıöşü İĞ ✓")
        self.assertIn("şğüıöç Ünicode ✓", self.claude.call_args.args[0])

    def test_oneri_json_icinde_telegram_alanlariyla(self):
        self.claude_arac("sef_sor", {"ekip": "demir", "istek": "S"})
        _, cikti = self.calistir(["--json"], "demire sor")
        o = json.loads(cikti)["sef_onerisi"]
        self.assertEqual((o["tur"], o["ekip"], o["istek"]), ("sef", "demir", "S"))

    def test_json_onayla_telegram_kanali(self):
        kimlik = self.plan_ac()
        kod, cikti = self.calistir(["--json", "--onayla"], "BU METİN YOKSAYILMALI")
        self.assertEqual(kod, 0)
        s = json.loads(cikti)
        self.assertEqual(s["kademe"], "sef")
        self.assertEqual(defter.plan(kimlik)["onay_kanali"], "telegram")
        self.claude.assert_not_called()

    def test_json_onayla_oneri_yoksa(self):
        _, cikti = self.calistir(["--onayla", "--json"], "")
        self.assertEqual(json.loads(cikti)["cevap"], "Bekleyen öneri yok.")

    def test_cli_onayla_kimlikle_ve_oneri_yazdirma(self):
        kimlik = self.plan_ac()
        with mock.patch.object(sys, "argv", ["hive.py", "--onayla", str(kimlik)]), mock.patch("builtins.print") as yaz:
            hv.main()
        self.assertIn(f"Plan #{kimlik} onaylandı", yaz.call_args_list[0].args[0])
        self.claude_arac("sef_sor", {"ekip": "demir", "istek": "S"})
        with mock.patch.object(sys, "argv", ["hive.py", "selam"]), mock.patch("builtins.print") as yaz:
            hv.main()
        metin = "\n".join(c.args[0] for c in yaz.call_args_list)
        self.assertIn("--onayla", metin)
        self.assertIn("Stark Tower · soru (okur)", metin)


if __name__ == "__main__":
    unittest.main()
