"""betikler/hive.py birim testleri. claude çağrısı sahte; yalnız geçici dizin (veri/ayna, oturum, mcp.json, öneri)."""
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
import hive as hv  # noqa: E402
import ortak  # noqa: E402


class Ortam(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.kok = Path(self._tmp.name).resolve()
        self.veri = self.kok / "veri"
        self.veri.mkdir()
        self.bekleyen = self.veri / "bekleyen_sef.json"
        self.oturum = self.veri / "oturum.json"
        self.ekipler = [{"anahtar": "demir", "ad": "Demir", "klasor": self.kok},
                        {"anahtar": "orumcek", "ad": "Örümcek", "klasor": self.kok}]
        self.claude = mock.Mock(return_value={"result": "cevap", "session_id": "S1"})
        self.ayna_yenile = mock.Mock()
        yamalar = [
            (hv, "VERI", self.veri), (hv, "OTURUM", self.oturum), (hv, "BEKLEYEN", self.bekleyen),
            (araclar_mcp, "BEKLEYEN", self.bekleyen), (araclar_mcp, "AYNA", self.veri / "ayna"),
            (hv, "claude_calistir", self.claude), (hv, "ayna_yenile", self.ayna_yenile),
            (hv, "olay_yaz", mock.Mock()), (hv, "istem_oku", lambda ad: "SISTEM-ISTEMI"),
            (hv, "ekip_bul", lambda a: next((e for e in self.ekipler if e["anahtar"] == a), None)),
        ]
        for nesne, ad, deger in yamalar:
            p = mock.patch.object(nesne, ad, deger)
            p.start()
            self.addCleanup(p.stop)

    def oneri_yaz(self, **alan):
        self.bekleyen.write_text(json.dumps(alan, ensure_ascii=False), encoding="utf-8")


class Durum(Ortam):
    def test_durum_deseni_claude_cagirmaz(self):
        for m in ("durum", "/durum", "Durum?", "pano", "ne durumda", "ne durumdayız", "ekipler ne durumda?",
                  "  DURUM !  "):
            with self.subTest(m=m), mock.patch.object(hv, "pano_metni", return_value="PANO"):
                s = hv.mesaj(m)
                self.assertEqual(s, {"cevap": "PANO", "kademe": "kod", "sef_onerisi": None})
        self.claude.assert_not_called()
        self.ayna_yenile.assert_not_called()

    def test_durum_benzeri_ama_farkli_mesaj_claude_gider(self):
        for m in ("durum raporu yaz", "bugün durum ne", "panoyu aç", "durum ve karar tahtası"):
            with self.subTest(m=m):
                self.claude.reset_mock()
                hv.mesaj(m)
                self.claude.assert_called_once()

    def test_durum_yolu_oturumu_ve_oneriyi_degistirmez(self):
        self.oneri_yaz(ekip="demir", istek="x")
        with mock.patch.object(hv, "pano_metni", return_value="P"):
            hv.mesaj("durum")
        self.assertTrue(self.bekleyen.exists())
        self.assertFalse(self.oturum.exists())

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
        self.assertEqual(set(izinler), {f"mcp__hive__{a}" for a in ("ayna_listele", "ayna_oku", "sef_sor", "arastir", "gorev_ekle", "takvim_oner", "not_al")})
        self.assertEqual(len(izinler), 7)
        self.assertTrue(all(i.startswith("mcp__hive__") for i in izinler))
        self.assertIn("--strict-mcp-config", komut)
        self.assertNotIn("--dangerously-skip-permissions", komut)
        self.assertNotIn("--permission-mode", komut)
        self.assertNotIn("--disallowedTools", komut)
        self.assertEqual(komut[komut.index("--system-prompt") + 1], "SISTEM-ISTEMI")
        self.assertEqual(sahte.call_args.kwargs["input"], "Görkem: merhaba")
        self.assertEqual(komut[komut.index("--model") + 1], "opus")

    def test_mcp_yapilandirmasi_yalniz_hive(self):
        sahte = komut_yakala(lambda: hv.mesaj("merhaba"))
        komut = sahte.call_args.args[0]
        yol = Path(komut[komut.index("--mcp-config") + 1])
        self.assertEqual(yol, self.veri / "mcp.json")
        ayar = json.loads(yol.read_text(encoding="utf-8"))
        self.assertEqual(list(ayar), ["mcpServers"])
        self.assertEqual(list(ayar["mcpServers"]), ["hive"])
        sunucu = ayar["mcpServers"]["hive"]
        self.assertEqual(sunucu["command"], sys.executable)
        self.assertEqual(Path(sunucu["args"][0]), ortak.KOK / "betikler" / "araclar_mcp.py")
        self.assertTrue(Path(sunucu["args"][0]).is_absolute())
        self.assertEqual(len(sunucu["args"]), 1)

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

    def test_30_dk_icinde_devam_eder(self):
        self.oturum.write_text(json.dumps({"kimlik": "ESKI", "son": time.time() - 29 * 60}), encoding="utf-8")
        self.assertEqual(self.resume(), "ESKI")

    def test_30_dk_sonra_sifirlanir(self):
        self.oturum.write_text(json.dumps({"kimlik": "ESKI", "son": time.time() - 31 * 60}), encoding="utf-8")
        self.assertIsNone(self.resume())
        self.assertEqual(json.loads(self.oturum.read_text(encoding="utf-8"))["kimlik"], "S1")

    def test_bozuk_oturum_dosyasi(self):
        for icerik in ("{bozuk", "[1]", '{"kimlik": "X"}'):
            with self.subTest(icerik=icerik):
                self.oturum.write_text(icerik, encoding="utf-8")
                try:
                    self.assertIsNone(self.resume())
                except TypeError:
                    self.fail(f"bozuk oturum dosyası çökertti: {icerik}")

    def test_oturum_son_alani_dize(self):
        """Bilinen hata: 'son' sayı değilse hive.mesaj TypeError verir."""
        self.oturum.write_text('{"kimlik": "X", "son": "yok"}', encoding="utf-8")
        self.assertIsNone(self.resume())

    def test_komutta_resume_bayragi(self):
        self.oturum.write_text(json.dumps({"kimlik": "ESKI", "son": time.time()}), encoding="utf-8")
        komut = komut_yakala(lambda: hv.mesaj("m")).call_args.args[0]
        self.assertEqual(komut[komut.index("--resume") + 1], "ESKI")
        self.oturum.write_text(json.dumps({"kimlik": "ESKI", "son": time.time() - 3600}), encoding="utf-8")
        self.assertNotIn("--resume", komut_yakala(lambda: hv.mesaj("m")).call_args.args[0])

    def test_hata_oturumu_guncellemez(self):
        self.claude.return_value = {"is_error": True, "result": "zaman aşımı"}
        s = hv.mesaj("m")
        self.assertEqual(s["kademe"], "hata")
        self.assertTrue(s["cevap"].startswith("Hata: "))
        self.assertIsNone(s["sef_onerisi"])
        self.assertFalse(self.oturum.exists())

    def test_yeni_komutu_oturumu_siler(self):
        self.oturum.write_text("{}", encoding="utf-8")
        with mock.patch.object(sys, "argv", ["hive.py", "--yeni"]),                 mock.patch("builtins.print"):
            self.assertEqual(hv.main(), 0)
        self.assertFalse(self.oturum.exists())


class BekleyenOneri(Ortam):
    def test_gecerli_oneri_doner_ve_dosya_kalir(self):
        self.oneri_yaz(ekip="demir", istek="soru")
        self.assertEqual(hv.bekleyen_oneri(), {"tur": "sef", "ekip": "demir", "istek": "soru"})
        self.assertTrue(self.bekleyen.exists())

    def test_kayitsiz_ekip_silinir(self):
        for ekip in ("mansion", "yok", "", None, 5):
            with self.subTest(ekip=ekip):
                self.oneri_yaz(ekip=ekip, istek="soru")
                self.assertIsNone(hv.bekleyen_oneri())
                self.assertFalse(self.bekleyen.exists())

    def test_istek_str_degilse_silinir(self):
        for istek in (None, 5, ["a"]):
            self.oneri_yaz(ekip="demir", istek=istek)
            self.assertIsNone(hv.bekleyen_oneri())
            self.assertFalse(self.bekleyen.exists())

    def test_istek_temizlenir(self):
        self.oneri_yaz(ekip="demir", istek="a​b" + "x" * 1000)
        s = hv.bekleyen_oneri()
        self.assertTrue(s["istek"].startswith("ab"))
        self.assertEqual(len(s["istek"]), hv.ISTEK_SINIR)

    def test_dosya_yok_veya_bos(self):
        self.assertIsNone(hv.bekleyen_oneri())
        self.bekleyen.write_text("{}", encoding="utf-8")
        self.assertIsNone(hv.bekleyen_oneri())

    def test_onceki_mesajdan_kalan_oneri_silinir(self):
        self.oneri_yaz(ekip="demir", istek="ESKI")
        s = hv.mesaj("selam")   # sahte claude sef_sor çağırmıyor
        self.assertIsNone(s["sef_onerisi"])
        self.assertFalse(self.bekleyen.exists())

    def test_dusen_oneri_icin_sistem_notu_eklenir(self):
        self.oneri_yaz(ekip="demir", istek="ESKI")
        hv.mesaj("selam")
        girdi = self.claude.call_args.args[0]
        self.assertTrue(girdi.startswith("Görkem: selam"))
        self.assertIn("Sistem notu", girdi)
        self.assertIn("demir şefine bekleyen öneri onaylanmadan düştü", girdi)
        self.assertFalse(self.bekleyen.exists())

    def test_oneri_yoksa_veya_gecersizse_not_yok(self):
        hv.mesaj("selam")
        self.assertNotIn("Sistem notu", self.claude.call_args.args[0])
        self.oneri_yaz(ekip="yok", istek="x")   # kayıtsız ekip: öneri sayılmaz
        hv.mesaj("selam")
        self.assertNotIn("Sistem notu", self.claude.call_args.args[0])

    def test_durum_yolunda_not_ve_silme_yok(self):
        self.oneri_yaz(ekip="demir", istek="x")
        with mock.patch.object(hv, "pano_metni", return_value="P"):
            hv.mesaj("durum")
        self.claude.assert_not_called()
        self.assertTrue(self.bekleyen.exists())

    def test_yeni_mesajda_sef_sor_aracinin_yazdigi_oneri_doner(self):
        self.oneri_yaz(ekip="demir", istek="ESKI")

        def sahte_claude(*a, **k):
            c = araclar_mcp.isle({"id": 1, "method": "tools/call",
                                  "params": {"name": "sef_sor", "arguments": {"ekip": "orumcek", "istek": "YENI"}}})
            self.assertFalse(c["result"]["isError"])
            return {"result": "Öneri hazır", "session_id": "S2"}

        self.claude.side_effect = sahte_claude
        s = hv.mesaj("örümceğe sor")
        self.assertEqual(s["kademe"], "opus")
        self.assertEqual(s["sef_onerisi"], {"tur": "sef", "ekip": "orumcek", "istek": "YENI"})

    def test_arac_kayitsiz_ekip_yazdiysa_oneri_donmez(self):
        """sef_sor ekip listesi ile hive'ın kayıtlı ekipleri ayrışırsa (örn. mansion kayıtta yok) öneri düşer."""
        def sahte_claude(*a, **k):
            araclar_mcp.isle({"id": 1, "method": "tools/call",
                              "params": {"name": "sef_sor", "arguments": {"ekip": "mansion", "istek": "x"}}})
            return {"result": "c", "session_id": "S"}

        self.claude.side_effect = sahte_claude
        self.assertIsNone(hv.mesaj("m")["sef_onerisi"])
        self.assertFalse(self.bekleyen.exists())


class Onayla(Ortam):
    def test_tek_kullanimlik(self):
        self.oneri_yaz(ekip="demir", istek="soru")
        sef = mock.Mock(return_value={"durum": "tamam", "ozet": "Hazır", "onay_bekleyen": ["A", "B"]})
        with mock.patch.object(hv, "sef_calistir", sef):
            ilk = hv.onayla()
            ikinci = hv.onayla()
        sef.assert_called_once_with("demir", "soru")
        self.assertEqual(ilk["kademe"], "sef")
        self.assertEqual(ilk["cevap"].splitlines(), ["[demir şefi] Hazır", "Onay bekliyor: A", "Onay bekliyor: B"])
        self.assertFalse(self.bekleyen.exists())
        self.assertEqual(ikinci, {"cevap": "Bekleyen şef önerisi yok.", "kademe": "kod", "sef_onerisi": None})

    def test_oneri_yoksa_sef_calismaz(self):
        sef = mock.Mock()
        with mock.patch.object(hv, "sef_calistir", sef):
            self.assertEqual(hv.onayla()["kademe"], "kod")
        sef.assert_not_called()

    def test_sef_hata_verse_da_oneri_tuketilir(self):
        self.oneri_yaz(ekip="demir", istek="soru")
        with mock.patch.object(hv, "sef_calistir",
                               return_value={"durum": "hata", "ozet": "olmadı", "onay_bekleyen": []}):
            self.assertEqual(hv.onayla()["cevap"], "[demir şefi] olmadı")
        self.assertFalse(self.bekleyen.exists())

    def test_kayitsiz_ekip_onaylanmaz_claude_acilmaz(self):
        """onayla bekleyen_oneri ile önceden doğrular: kayıtsız ekip dagit'e ulaşmaz, öneri silinir."""
        import dagit
        self.oneri_yaz(ekip="yok", istek="soru")
        dag_claude = mock.Mock()
        with mock.patch.object(dagit, "claude_calistir", dag_claude),                 mock.patch.object(hv, "sef_calistir") as sef:
            s = hv.onayla()
        dag_claude.assert_not_called()
        sef.assert_not_called()
        self.assertEqual(s["cevap"], "Bekleyen şef önerisi yok.")
        self.assertFalse(self.bekleyen.exists())

    def test_bozuk_oneri_dosyasi_cokertmez(self):
        """Elle bozulmuş öneri (ekip/istek alanı eksik) KeyError ile çökmemeli."""
        self.oneri_yaz(baska=1)
        with mock.patch.object(hv, "sef_calistir", return_value={"durum": "hata", "ozet": "x", "onay_bekleyen": []}):
            try:
                hv.onayla()
            except KeyError:
                self.fail("eksik alanlı öneri dosyası KeyError verdi")

    def test_main_onayla_ve_oneri_yazdirma(self):
        self.oneri_yaz(ekip="demir", istek="soru")
        with mock.patch.object(sys, "argv", ["hive.py", "--onayla"]), \
                mock.patch.object(hv, "sef_calistir", return_value={"durum": "tamam", "ozet": "ok", "onay_bekleyen": []}), \
                mock.patch("builtins.print") as yaz:
            self.assertEqual(hv.main(), 0)
        yaz.assert_called_once_with("[demir şefi] ok")

    def test_main_mesaj_oneriyi_gosterir(self):
        def sahte(*a, **k):
            araclar_mcp.isle({"id": 1, "method": "tools/call",
                              "params": {"name": "sef_sor", "arguments": {"ekip": "demir", "istek": "S"}}})
            return {"result": "C", "session_id": "s"}

        self.claude.side_effect = sahte
        with mock.patch.object(sys, "argv", ["hive.py", "selam"]), mock.patch("builtins.print") as yaz:
            hv.main()
        metinler = [c.args[0] for c in yaz.call_args_list]
        self.assertEqual(metinler[0], "C")
        self.assertIn("--onayla", metinler[1])
        self.assertIn("demir", metinler[1])


class ArastirOnerisi(Ortam):
    """arastir araç önerisi: bekleyen_oneri'de tur/ekip, onayla yolu, onaysız çalışmama."""

    def arastir_yaz(self, istek="konu", **ek):
        self.bekleyen.write_text(json.dumps({"tur": "arastir", "istek": istek, **ek}, ensure_ascii=False),
                                 encoding="utf-8")

    def test_bekleyen_oneri_arastir_ekibi_web(self):
        self.arastir_yaz("insansı robotlar")
        self.assertEqual(hv.bekleyen_oneri(), {"tur": "arastir", "ekip": "web", "istek": "insansı robotlar"})
        self.assertTrue(self.bekleyen.exists())

    def test_arastir_kayitli_ekip_gerektirmez_ve_ekip_iddiasi_ezilir(self):
        for ekip in ("demir", "kayitsiz-ekip"):
            self.arastir_yaz("konu", ekip=ekip)
            self.assertEqual(hv.bekleyen_oneri()["ekip"], "web")

    def test_arastir_istek_dize_degilse_silinir(self):
        for istek in (None, 5, ["a"]):
            self.arastir_yaz(istek)
            self.assertIsNone(hv.bekleyen_oneri())
            self.assertFalse(self.bekleyen.exists())

    def test_arastir_istek_temizlenir_ve_sinirlanir(self):
        self.arastir_yaz("a" + chr(0x200B) + "b" + "x" * 1000)
        s = hv.bekleyen_oneri()
        self.assertTrue(s["istek"].startswith("ab"))
        self.assertEqual(len(s["istek"]), hv.ISTEK_SINIR)

    def test_bilinmeyen_tur_sef_sayilir_kayitsiz_ekip_silinir(self):
        self.oneri_yaz(tur="baska", ekip="demir", istek="x")
        self.assertEqual(hv.bekleyen_oneri(), {"tur": "sef", "ekip": "demir", "istek": "x"})
        self.oneri_yaz(tur="baska", ekip="yok", istek="x")
        self.assertIsNone(hv.bekleyen_oneri())
        self.assertFalse(self.bekleyen.exists())

    def test_turu_olmayan_eski_kayit_sef_sayilir(self):
        self.oneri_yaz(ekip="demir", istek="x")
        self.assertEqual(hv.bekleyen_oneri()["tur"], "sef")

    def test_mesaj_arastir_onerisini_doner_ve_calistirmaz(self):
        def sahte(*a, **k):
            c = araclar_mcp.isle({"id": 1, "method": "tools/call",
                                  "params": {"name": "arastir", "arguments": {"konu": "yeni haberler"}}})
            self.assertFalse(c["result"]["isError"])
            return {"result": "Öneri hazır", "session_id": "S"}

        self.claude.side_effect = sahte
        with mock.patch.object(hv, "arastir_calistir") as ac, mock.patch.object(hv, "sef_calistir") as sc:
            s = hv.mesaj("web'de ara")
        ac.assert_not_called()
        sc.assert_not_called()
        self.assertEqual(self.claude.call_count, 1)
        self.assertEqual(s["sef_onerisi"], {"tur": "arastir", "ekip": "web", "istek": "yeni haberler"})
        self.assertTrue(self.bekleyen.exists())

    def test_onayla_arastir_yalniz_onayda_calisir(self):
        self.arastir_yaz("insansı robotlar")
        ac = mock.Mock(return_value={"durum": "tamam", "ozet": "Bulgular", "onay_bekleyen": []})
        with mock.patch.object(hv, "arastir_calistir", ac), mock.patch.object(hv, "sef_calistir") as sc:
            s = hv.onayla()
        ac.assert_called_once_with("insansı robotlar")
        sc.assert_not_called()
        self.assertEqual(s, {"cevap": "[web araştırması] Bulgular", "kademe": "arastir", "sef_onerisi": None})
        self.assertFalse(self.bekleyen.exists())

    def test_onayla_arastir_tek_kullanimlik(self):
        self.arastir_yaz("konu")
        ac = mock.Mock(return_value={"durum": "tamam", "ozet": "o", "onay_bekleyen": []})
        with mock.patch.object(hv, "arastir_calistir", ac):
            hv.onayla()
            ikinci = hv.onayla()
        ac.assert_called_once()
        self.assertEqual(ikinci["cevap"], "Bekleyen şef önerisi yok.")

    def test_onayla_oneri_yoksa_arastir_calismaz(self):
        with mock.patch.object(hv, "arastir_calistir") as ac:
            hv.onayla()
        ac.assert_not_called()

    def test_onayla_sef_onerisi_arastiri_cagirmaz(self):
        self.oneri_yaz(tur="sef", ekip="demir", istek="soru")
        sef = mock.Mock(return_value={"durum": "tamam", "ozet": "Hazır", "onay_bekleyen": []})
        with mock.patch.object(hv, "sef_calistir", sef), mock.patch.object(hv, "arastir_calistir") as ac:
            s = hv.onayla()
        ac.assert_not_called()
        self.assertEqual(s["kademe"], "sef")

    def test_onayla_arastir_hata_ozeti(self):
        self.arastir_yaz("konu")
        with mock.patch.object(hv, "arastir_calistir",
                               return_value={"durum": "hata", "ozet": "olmadı", "onay_bekleyen": []}):
            self.assertEqual(hv.onayla()["cevap"], "[web araştırması] olmadı")

    def test_yeni_mesaj_dusen_arastir_icin_not_ekler(self):
        self.arastir_yaz("konu")
        hv.mesaj("selam")
        self.assertIn("Sistem notu", self.claude.call_args.args[0])
        self.assertFalse(self.bekleyen.exists())

    def test_json_onayla_arastir(self):
        self.arastir_yaz("konu")
        girdi = io.TextIOWrapper(io.BytesIO(b""), encoding="cp1254")
        ham = io.BytesIO()
        cikti = io.TextIOWrapper(ham, encoding="cp1254")
        with mock.patch.object(sys, "argv", ["hive.py", "--json", "--onayla"]), mock.patch.object(sys, "stdin", girdi), \
                mock.patch.object(sys, "stdout", cikti), \
                mock.patch.object(hv, "arastir_calistir",
                                  return_value={"durum": "tamam", "ozet": "Bulgu", "onay_bekleyen": []}):
            hv.main()
            cikti.flush()
        self.assertEqual(json.loads(ham.getvalue().decode("utf-8"))["kademe"], "arastir")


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
        self.assertEqual(json.loads(cikti), {"cevap": "cevap", "kademe": "opus", "sef_onerisi": None})
        self.assertTrue(self.claude.call_args.args[0].startswith("Görkem: merhaba dünya"))
        self.assertEqual(cikti.count("\n"), 1)   # tek satır

    def test_turkce_karakter_utf8_gidip_gelir(self):
        self.claude.return_value = {"result": "çğıöşü İĞ ✓", "session_id": "S"}
        _, cikti = self.calistir(["--json"], "şğüıöç Ünicode ✓")
        self.assertEqual(json.loads(cikti)["cevap"], "çğıöşü İĞ ✓")
        self.assertIn("şğüıöç Ünicode ✓", self.claude.call_args.args[0])

    def test_metin_argumani_yoksayilir_stdin_kullanilir(self):
        self.calistir(["--json", "ARGUMAN"], "STDIN")
        girdi = self.claude.call_args.args[0]
        self.assertIn("STDIN", girdi)
        self.assertNotIn("ARGUMAN", girdi)

    def test_bos_stdin_cokertmez(self):
        kod, cikti = self.calistir(["--json"], "")
        self.assertEqual(kod, 0)
        self.assertIn("cevap", json.loads(cikti))

    def test_oneri_json_icinde_doner_duz_metin_yok(self):
        def sahte(*a, **k):
            araclar_mcp.isle({"id": 1, "method": "tools/call",
                              "params": {"name": "sef_sor", "arguments": {"ekip": "demir", "istek": "S"}}})
            return {"result": "C", "session_id": "s"}

        self.claude.side_effect = sahte
        _, cikti = self.calistir(["--json"], "demire sor")
        self.assertEqual(json.loads(cikti)["sef_onerisi"], {"tur": "sef", "ekip": "demir", "istek": "S"})
        self.assertNotIn("--onayla", cikti)       # "Öneri: ..." düz metni basılmaz

    def test_durum_yolu_claude_cagirmaz(self):
        with mock.patch.object(hv, "pano_metni", return_value="PANO"):
            _, cikti = self.calistir(["--json"], "durum")
        self.assertEqual(json.loads(cikti), {"cevap": "PANO", "kademe": "kod", "sef_onerisi": None})
        self.claude.assert_not_called()

    def test_hata_json_olarak_doner(self):
        self.claude.return_value = {"is_error": True, "result": "zaman aşımı"}
        kod, cikti = self.calistir(["--json"], "m")
        self.assertEqual(kod, 0)
        s = json.loads(cikti)
        self.assertEqual(s["kademe"], "hata")
        self.assertTrue(s["cevap"].startswith("Hata: "))

    def test_json_onayla_stdin_okumaz_json_yazar(self):
        self.oneri_yaz(ekip="demir", istek="soru")
        sef = mock.Mock(return_value={"durum": "tamam", "ozet": "Hazır", "onay_bekleyen": ["A"]})
        with mock.patch.object(hv, "sef_calistir", sef):
            kod, cikti = self.calistir(["--json", "--onayla"], "BU METİN YOKSAYILMALI")
        self.assertEqual(kod, 0)
        sef.assert_called_once_with("demir", "soru")
        s = json.loads(cikti)
        self.assertEqual(s["kademe"], "sef")
        self.assertEqual(s["cevap"].splitlines(), ["[demir şefi] Hazır", "Onay bekliyor: A"])
        self.assertIsNone(s["sef_onerisi"])
        self.claude.assert_not_called()

    def test_json_onayla_oneri_yoksa(self):
        _, cikti = self.calistir(["--onayla", "--json"], "")
        self.assertEqual(json.loads(cikti), {"cevap": "Bekleyen şef önerisi yok.", "kademe": "kod", "sef_onerisi": None})

    def test_json_onayla_tek_kullanimlik(self):
        self.oneri_yaz(ekip="demir", istek="soru")
        with mock.patch.object(hv, "sef_calistir",
                               return_value={"durum": "tamam", "ozet": "ok", "onay_bekleyen": []}) as sef:
            self.calistir(["--json", "--onayla"])
            _, ikinci = self.calistir(["--json", "--onayla"])
        sef.assert_called_once()
        self.assertEqual(json.loads(ikinci)["cevap"], "Bekleyen şef önerisi yok.")

    def test_json_olmadan_onceki_davranis_korunur(self):
        with mock.patch.object(sys, "argv", ["hive.py", "selam"]), mock.patch("builtins.print") as yaz:
            hv.main()
        self.assertEqual(yaz.call_args_list[0].args[0], "cevap")

    def test_yeni_json_ile_de_oturumu_siler(self):
        self.oturum.write_text("{}", encoding="utf-8")
        with mock.patch.object(sys, "argv", ["hive.py", "--yeni", "--json"]), mock.patch("builtins.print"):
            self.assertEqual(hv.main(), 0)
        self.assertFalse(self.oturum.exists())


if __name__ == "__main__":
    unittest.main()
