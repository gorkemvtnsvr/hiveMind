"""betikler/dagit.py birim testleri. claude çağrısı sahte; gerçek ekip klasörlerine dokunulmaz."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "betikler"))
import dagit as dg  # noqa: E402
import ortak  # noqa: E402

BOLMELER = {"ortak_yasak": ["Bash", "PowerShell", "Read(./.env)"], "sef": {"ek_yasak": ["WebSearch", "Read(./veri/posta/**)"]}}


def sema(**alan):
    taban = {"durum": "tamam", "ozet": "özet", "onay_bekleyen": []}
    taban.update(alan)
    return json.dumps(taban, ensure_ascii=False)


class OzetDogrula(unittest.TestCase):
    def test_gecerli(self):
        self.assertEqual(dg.ozet_dogrula(sema(onay_bekleyen=["a", "b"])),
                         {"durum": "tamam", "ozet": "özet", "onay_bekleyen": ["a", "b"]})

    def test_json_etrafinda_metin_kabul(self):
        self.assertEqual(dg.ozet_dogrula("Tamam:\n" + sema() + "\nbitti")["durum"], "tamam")

    def test_tum_durumlar(self):
        for d in ("tamam", "bilgi_yok", "hata"):
            self.assertEqual(dg.ozet_dogrula(sema(durum=d))["durum"], d)

    def test_sema_reddi(self):
        kotu = [
            sema(durum="basarili"), sema(durum=""), sema(durum=None),
            sema(ozet=5), sema(ozet=None), sema(ozet=["a"]), sema(ozet={"a": 1}),
            sema(onay_bekleyen="dize"), sema(onay_bekleyen={"a": 1}), sema(onay_bekleyen=7),
            json.dumps({"ozet": "x"}), json.dumps({"durum": "tamam"}),
            "JSON yok", "", None, "[1, 2]", "{bozuk json}", "{\"durum\": \"tamam\"", '{"a": 1} ve {"b": 2}',
        ]
        for k in kotu:
            with self.subTest(girdi=k):
                self.assertIsNone(dg.ozet_dogrula(k))

    def test_durum_liste_ise_reddedilir(self):
        """Bilinen hata: durum liste/dict olunca `in DURUMLAR` TypeError verir (None dönmeli)."""
        self.assertIsNone(dg.ozet_dogrula(sema(durum=["tamam"])))

    def test_ozet_siniri_ve_temizlik(self):
        s = dg.ozet_dogrula(sema(ozet="a​b\x00c" + "x" * 5000))
        self.assertTrue(s["ozet"].startswith("abc"))
        self.assertEqual(len(s["ozet"]), dg.OZET_SINIR)

    def test_onay_bekleyen_sinirlari(self):
        s = dg.ozet_dogrula(sema(onay_bekleyen=["1", 2, None, "3​", {"x": 1}, "4", "5", "6", "7"]))
        # önce ilk 5 öğe alınır, sonra str olmayanlar atılır: "1", "3"
        self.assertEqual(s["onay_bekleyen"], ["1", "3"])
        self.assertEqual(len(dg.ozet_dogrula(sema(onay_bekleyen=["x" * 900]))["onay_bekleyen"][0]), 200)
        self.assertLessEqual(len(dg.ozet_dogrula(sema(onay_bekleyen=[str(i) for i in range(20)]))["onay_bekleyen"]), 5)

    def test_onay_bekleyen_eksik_veya_null(self):
        self.assertEqual(dg.ozet_dogrula(json.dumps({"durum": "tamam", "ozet": "x"}))["onay_bekleyen"], [])
        self.assertEqual(dg.ozet_dogrula(sema(onay_bekleyen=None))["onay_bekleyen"], [])

    def test_ekstra_alanlar_tasinmaz(self):
        s = dg.ozet_dogrula(json.dumps({"durum": "tamam", "ozet": "x", "komut": "rm -rf", "onay_bekleyen": []}))
        self.assertEqual(set(s), {"durum", "ozet", "onay_bekleyen"})


class SefCalistirOrtam(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.kok = Path(self._tmp.name).resolve()
        (self.kok / "orumcek" / "ayarlar").mkdir(parents=True)
        (self.kok / "orumcek" / "ayarlar" / "bolmeler.json").write_text(json.dumps(BOLMELER), encoding="utf-8")
        (self.kok / "demir").mkdir()
        self.ekipler = [{"anahtar": "orumcek", "ad": "Örümcek", "klasor": self.kok / "orumcek"},
                        {"anahtar": "demir", "ad": "Demir", "klasor": self.kok / "demir"}]
        for ad, deger in (("AGENTWORK", self.kok / "orumcek"), ("ekipleri_oku", lambda: self.ekipler),
                          ("olay_yaz", mock.Mock())):
            p = mock.patch.object(dg, ad, deger)
            p.start()
            self.addCleanup(p.stop)
        self.claude = mock.Mock(return_value={"result": sema(), "is_error": False})
        p = mock.patch.object(dg, "claude_calistir", self.claude)
        p.start()
        self.addCleanup(p.stop)


class SefCalistir(SefCalistirOrtam):
    def test_kayitsiz_ekip(self):
        for ad in ("yok", "", "ORUMCEK", "../demir", "orumcek\n"):
            with self.subTest(ad=ad):
                s = dg.sef_calistir(ad, "soru")
                self.assertEqual(s["durum"], "hata")
                self.assertEqual(s["onay_bekleyen"], [])
        self.claude.assert_not_called()

    def test_kayitsiz_ekip_adi_temizlenir(self):
        s = dg.sef_calistir("x​" * 30, "soru")
        self.assertLessEqual(len(s["ozet"]), len("Kayıtlı ekip değil: ") + 20)

    def test_gecerli_cevap(self):
        s = dg.sef_calistir("demir", "soru")
        self.assertEqual(s["durum"], "tamam")
        self.claude.assert_called_once()

    def test_istek_temizlenir_ve_sinirlanir(self):
        dg.sef_calistir("demir", "a​b" + "x" * 1000)
        girdi = self.claude.call_args.args[0]
        self.assertTrue(girdi.startswith("ab"))
        self.assertEqual(len(girdi), dg.ISTEK_SINIR)

    def test_modelin_hatasi_ve_sema_disi_cevap(self):
        for sonuc in ({"is_error": True, "result": sema()}, {"result": "serbest metin"}, {"result": None}, {}):
            with self.subTest(sonuc=sonuc):
                self.claude.return_value = sonuc
                s = dg.sef_calistir("demir", "soru")
                self.assertEqual(s["durum"], "hata")
                self.assertEqual(s["onay_bekleyen"], [])

    def test_olaylar(self):
        dg.sef_calistir("demir", "soru")
        dg.olay_yaz.assert_has_calls([mock.call("sef-demir", "basladi"), mock.call("sef-demir", "bitti")])
        self.claude.return_value = {"result": "bozuk"}
        dg.sef_calistir("demir", "soru")
        dg.olay_yaz.assert_called_with("sef-demir", "hata")


class Yetkiler(SefCalistirOrtam):
    def kwargs(self, anahtar):
        dg.sef_calistir(anahtar, "soru")
        return self.claude.call_args.kwargs

    def test_orumcek_headless_ve_yasaklar(self):
        k = self.kwargs("orumcek")
        self.assertEqual(k["ayar"], ".claude/headless.json")
        yasak = k["yasak"].split(",")
        for beklenen in (*BOLMELER["ortak_yasak"], *BOLMELER["sef"]["ek_yasak"], "Write", "Edit", "Agent", "Task"):
            self.assertIn(beklenen, yasak)
        self.assertEqual(k["cwd"], self.kok / "orumcek")

    def test_diger_ekip_yazma_ve_kabuk_yasak(self):
        k = self.kwargs("demir")
        self.assertNotIn("ayar", k)
        yasak = k["yasak"].split(",")
        for beklenen in ("Write", "Edit", "Bash", "PowerShell", "WebSearch", "WebFetch", "Agent", "Task",
                         "NotebookEdit"):
            self.assertIn(beklenen, yasak)
        self.assertEqual(k["cwd"], self.kok / "demir")

    def test_araclar_yalniz_okuma(self):
        for ekip in ("orumcek", "demir"):
            with self.subTest(ekip=ekip):
                k = self.kwargs(ekip)
                self.assertEqual(k["araclar"], "Read,Glob,Grep")
                self.assertEqual(k["izin"], "Read(./**),Glob,Grep")
                self.assertEqual(k["model"], "opus")
                self.assertNotIn("mcp", k)
                self.assertIn("JSON", k["ek_istem"])

    def test_okuma_yasaklari_her_ekipte_gider(self):
        beklenen = ["Read(~/.claude/**)", "Read(//c/Users/gorke/Desktop/**/.env*)",
                    "Read(//c/Users/gorke/Desktop/**/secrets/**)", "Read(//c/Users/gorke/Desktop/Ekipler/hiveMind/veri/**)",
                    "Read(./veri/ajan/posta/**)", "Read(./notlar/ajanlar/posta-*)", "Read(./veri/posta/**)"]
        self.assertEqual(dg.OKUMA_YASAKLARI, beklenen)
        for ekip in ("orumcek", "demir"):
            with self.subTest(ekip=ekip):
                yasak = self.kwargs(ekip)["yasak"].split(",")
                for y in beklenen:
                    self.assertIn(y, yasak)
                for y in ("Write", "Edit", "Bash", "WebFetch", "Agent"):
                    self.assertIn(y, yasak)
                self.assertNotIn("", yasak)

    def test_okuma_yasaklari_komut_satirinda(self):
        sahte = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout=json.dumps({"result": sema()})))
        with mock.patch.object(ortak.subprocess, "run", sahte),                 mock.patch.object(dg, "claude_calistir", ortak.claude_calistir):
            dg.sef_calistir("demir", "soru")
        komut = sahte.call_args.args[0]
        yasak = komut[komut.index("--disallowedTools") + 1].split(",")
        for y in dg.OKUMA_YASAKLARI:
            self.assertIn(y, yasak)

    def test_komut_satiri(self):
        """claude_calistir'in gerçekten ürettiği komut: yalnız Read,Glob,Grep, MCP yok, yazma yasakları var."""
        sahte = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout=json.dumps({"result": sema()})))
        with mock.patch.object(ortak.subprocess, "run", sahte), \
                mock.patch.object(dg, "claude_calistir", ortak.claude_calistir):
            dg.sef_calistir("demir", "soru")
        komut = sahte.call_args.args[0]
        self.assertEqual(komut[komut.index("--tools") + 1], "Read,Glob,Grep")
        self.assertEqual(komut[komut.index("--allowedTools") + 1], "Read(./**),Glob,Grep")
        self.assertIn("--strict-mcp-config", komut)
        self.assertNotIn("--mcp-config", komut)
        self.assertNotIn("--dangerously-skip-permissions", komut)
        self.assertNotIn("--permission-mode", komut)
        yasak = komut[komut.index("--disallowedTools") + 1].split(",")
        self.assertTrue({"Write", "Edit", "Bash"} <= set(yasak))
        self.assertEqual(sahte.call_args.kwargs["input"], "soru")
        self.assertEqual(Path(sahte.call_args.kwargs["cwd"]), self.kok / "demir")

    def test_komut_satiri_orumcek_settings(self):
        sahte = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout=json.dumps({"result": sema()})))
        with mock.patch.object(ortak.subprocess, "run", sahte), \
                mock.patch.object(dg, "claude_calistir", ortak.claude_calistir):
            dg.sef_calistir("orumcek", "soru")
        komut = sahte.call_args.args[0]
        self.assertEqual(komut[komut.index("--settings") + 1], ".claude/headless.json")
        self.assertEqual(komut[komut.index("--tools") + 1], "Read,Glob,Grep")

    def test_orumcek_yasaklari_dosya_eksikse_hata(self):
        """bolmeler.json okunamazsa şef yasaksız çalışmamalı: istisna fırlar, claude çağrılmaz."""
        (self.kok / "orumcek" / "ayarlar" / "bolmeler.json").unlink()
        with self.assertRaises(OSError):
            dg.sef_calistir("orumcek", "soru")
        self.claude.assert_not_called()

    def test_gercek_bolmeler_dosyasi_uyumlu(self):
        gercek = ortak.AGENTWORK / "ayarlar" / "bolmeler.json"
        if not gercek.is_file():
            self.skipTest("agentWork/ayarlar/bolmeler.json yok")
        with mock.patch.object(dg, "AGENTWORK", ortak.AGENTWORK):
            yasak = dg.orumcek_yasaklari().split(",")
        for beklenen in ("Bash", "Write", "Edit", "WebSearch", "WebFetch", "Agent", "Task"):
            self.assertIn(beklenen, yasak)
        self.assertTrue(any(y.startswith("Read(./.env") for y in yasak))


class ArastirCalistir(unittest.TestCase):
    """arastir_calistir: yalnız WebSearch/WebFetch; dosya okuma ve yazma yasak; boş klasör; sonnet."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.kok = Path(self._tmp.name).resolve()
        self.claude = mock.Mock(return_value={"result": sema(), "is_error": False})
        for ad, deger in (("VERI", self.kok / "veri"), ("olay_yaz", mock.Mock()), ("claude_calistir", self.claude)):
            p = mock.patch.object(dg, ad, deger)
            p.start()
            self.addCleanup(p.stop)

    def test_yalniz_web_araclari_ve_sonnet(self):
        dg.arastir_calistir("insansı robotlar")
        k = self.claude.call_args.kwargs
        self.assertEqual(k["araclar"], "WebSearch,WebFetch")
        self.assertEqual(k["izin"], "WebSearch,WebFetch")
        self.assertEqual(k["model"], "sonnet")
        self.assertNotIn("mcp", k)
        self.assertNotIn("ayar", k)
        self.assertIn("JSON", k["ek_istem"])

    def test_okuma_yazma_kabuk_ve_ajan_yasak(self):
        dg.arastir_calistir("konu")
        yasak = self.claude.call_args.kwargs["yasak"].split(",")
        for y in ("Read", "Glob", "Grep", "Write", "Edit", "Bash", "PowerShell", "Agent", "Task"):
            self.assertIn(y, yasak)
        self.assertNotIn("WebSearch", yasak)
        self.assertNotIn("WebFetch", yasak)
        self.assertNotIn("", yasak)

    def test_bos_klasorde_calisir_depo_disinda(self):
        dg.arastir_calistir("konu")
        cwd = Path(self.claude.call_args.kwargs["cwd"]).resolve()
        self.assertEqual(cwd, (Path(tempfile.gettempdir()) / "hive_arastirma_bos").resolve())
        self.assertTrue(cwd.is_dir())
        depo = Path(__file__).resolve().parent.parent
        self.assertNotIn(depo, [cwd, *cwd.parents])          # hiveMind altında değil
        self.assertNotIn(ortak.AGENTWORK.resolve(), [cwd, *cwd.parents])
        self.assertFalse((cwd / "CLAUDE.md").exists())

    def test_konu_temizlenir_ve_sinirlanir(self):
        dg.arastir_calistir("a" + chr(0x200B) + "b" + "x" * 1000)
        girdi = self.claude.call_args.args[0]
        self.assertTrue(girdi.startswith("ab"))
        self.assertEqual(len(girdi), dg.ISTEK_SINIR)

    def test_gecerli_ozet(self):
        self.claude.return_value = {"result": sema(ozet="Bulgu https://x.org"), "is_error": False}
        s = dg.arastir_calistir("konu")
        self.assertEqual(s, {"durum": "tamam", "ozet": "Bulgu https://x.org", "onay_bekleyen": []})

    def test_hata_ve_sema_disi_cevap(self):
        for sonuc in ({"is_error": True, "result": sema()}, {"result": "serbest metin"}, {"result": None}, {}):
            with self.subTest(sonuc=sonuc):
                self.claude.return_value = sonuc
                s = dg.arastir_calistir("konu")
                self.assertEqual(s["durum"], "hata")
                self.assertEqual(s["onay_bekleyen"], [])

    def test_olaylar(self):
        dg.arastir_calistir("konu")
        dg.olay_yaz.assert_has_calls([mock.call("arastir", "basladi"), mock.call("arastir", "bitti")])
        self.claude.return_value = {"result": "bozuk"}
        dg.arastir_calistir("konu")
        dg.olay_yaz.assert_called_with("arastir", "hata")

    def test_komut_satiri(self):
        """claude_calistir'in gerçek komutu: yalnız web araçları, MCP yok, Read yasak, metin stdin'de."""
        sahte = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout=json.dumps({"result": sema()})))
        with mock.patch.object(ortak.subprocess, "run", sahte), \
                mock.patch.object(dg, "claude_calistir", ortak.claude_calistir):
            dg.arastir_calistir("konu")
        komut = sahte.call_args.args[0]
        self.assertEqual(komut[komut.index("--tools") + 1], "WebSearch,WebFetch")
        self.assertEqual(komut[komut.index("--allowedTools") + 1], "WebSearch,WebFetch")
        self.assertIn("--strict-mcp-config", komut)
        self.assertNotIn("--mcp-config", komut)
        self.assertNotIn("--dangerously-skip-permissions", komut)
        yasak = komut[komut.index("--disallowedTools") + 1].split(",")
        self.assertTrue({"Read", "Glob", "Grep", "Write", "Edit", "Bash"} <= set(yasak))
        self.assertEqual(komut[komut.index("--model") + 1], "sonnet")
        self.assertEqual(sahte.call_args.kwargs["input"], "konu")
        cwd = Path(sahte.call_args.kwargs["cwd"]).resolve()
        self.assertEqual(cwd, (Path(tempfile.gettempdir()) / "hive_arastirma_bos").resolve())
        self.assertNotIn(Path(__file__).resolve().parent.parent, [cwd, *cwd.parents])


if __name__ == "__main__":
    unittest.main()
