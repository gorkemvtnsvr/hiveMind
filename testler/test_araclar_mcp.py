"""betikler/araclar_mcp.py birim testleri. Geçici dizin; gerçek veri/ayna ve veri/bekleyen_sef.json'a dokunulmaz."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "betikler"))
import araclar_mcp as am  # noqa: E402


class Ortam(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.kok = Path(self._tmp.name).resolve()
        self.ayna = self.kok / "ayna"
        self.ayna.mkdir()
        self.bekleyen = self.kok / "bekleyen_sef.json"
        for ad, deger in (("AYNA", self.ayna), ("BEKLEYEN", self.bekleyen)):
            p = mock.patch.object(am, ad, deger)
            p.start()
            self.addCleanup(p.stop)

    def cagri(self, ad, args, kimlik=1):
        return am.isle({"jsonrpc": "2.0", "id": kimlik, "method": "tools/call",
                        "params": {"name": ad, "arguments": args}})


class Protokol(Ortam):
    def test_initialize(self):
        c = am.isle({"jsonrpc": "2.0", "id": 7, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
        self.assertEqual(c["id"], 7)
        self.assertEqual(c["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(c["result"]["serverInfo"]["name"], "hive")
        self.assertIn("tools", c["result"]["capabilities"])

    def test_initialize_surum_yoksa_varsayilan(self):
        c = am.isle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(c["result"]["protocolVersion"], am.SURUM)

    def test_tools_list(self):
        c = am.isle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        adlar = [t["name"] for t in c["result"]["tools"]]
        self.assertEqual(adlar, ["ayna_listele", "ayna_oku", "sef_sor"])
        for t in c["result"]["tools"]:
            self.assertFalse(t["inputSchema"]["additionalProperties"])

    def test_bildirim_none(self):
        self.assertIsNone(am.isle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertIsNone(am.isle({"jsonrpc": "2.0", "method": "tools/list"}))

    def test_kimlik_sifir_cevaplanir(self):
        self.assertEqual(am.isle({"id": 0, "method": "ping"})["result"], {})

    def test_bilinmeyen_yontem_ve_arac(self):
        self.assertEqual(am.isle({"id": 1, "method": "x/y"})["error"]["code"], -32601)
        c = self.cagri("yok_arac", {})
        self.assertEqual(c["error"]["code"], -32602)

    def test_arac_cagrisi_icerik_bicimi(self):
        c = self.cagri("ayna_listele", {})
        self.assertFalse(c["result"]["isError"])
        self.assertEqual(c["result"]["content"][0]["type"], "text")
        self.assertEqual(c["result"]["content"][0]["text"], "Ayna boş.")


class Dayaniklilik(Ortam):
    """Bozuk biçimli istek sunucuyu düşürmemeli. Şu an düşürüyor (bkz. rapor): düzelince 'beklenmeyen başarı' verir."""

    def test_params_liste(self):
        am.isle({"id": 1, "method": "tools/call", "params": ["x"]})

    def test_arac_adi_liste(self):
        am.isle({"id": 1, "method": "tools/call", "params": {"name": ["x"]}})

    def test_arguments_dize(self):
        am.isle({"id": 1, "method": "tools/call", "params": {"name": "ayna_oku", "arguments": "x"}})


class AynaListele(Ortam):
    def test_yalniz_izinli_dosyalar_sirali(self):
        for ad in ("b.md", "a.json", "x.py", "Buyuk.md", "c.txt"):
            (self.ayna / ad).write_text("x", encoding="utf-8")
        self.assertEqual(am.ayna_listele({}).splitlines(), ["a.json", "b.md"])

    def test_ayna_yoksa_bos(self):
        self.ayna.rmdir()
        self.assertEqual(am.ayna_listele({}), "Ayna boş.")


class AynaOku(Ortam):
    def test_gecerli_okuma_ve_temizlik(self):
        (self.ayna / "pano.md").write_text("ab\u200bc\u202ed\x00e", encoding="utf-8")
        self.assertEqual(am.ayna_oku({"dosya": "pano.md"}), "abcde")

    def test_sinir(self):
        (self.ayna / "uzun.md").write_text("a" * (am.OKUMA_SINIR + 500), encoding="utf-8")
        self.assertEqual(len(am.ayna_oku({"dosya": "uzun.md"})), am.OKUMA_SINIR)

    def test_yol_kacisi_reddedilir(self):
        (self.kok / "gizli.md").write_text("SIR", encoding="utf-8")
        (self.ayna / "alt").mkdir()
        (self.ayna / "alt" / "i.md").write_text("ic", encoding="utf-8")
        (self.ayna / "x.py").write_text("print(1)", encoding="utf-8")
        kotu = ["../gizli.md", "..\\gizli.md", "..", "../../etc/passwd", str(self.kok / "gizli.md"),
                "C:/Windows/win.ini", "/etc/passwd", "alt/i.md", "alt\\i.md", "x.py", "x.md.py", "pano.txt",
                "", None, 5, "a.md\n", "a.md\x00", "A.md", ".md", "a b.md", "pano.md/../x.md",
                "x" * 61 + ".md"]
        for k in kotu:
            with self.subTest(dosya=k):
                with self.assertRaises(ValueError):
                    am.ayna_oku({"dosya": k})

    def test_olmayan_dosya_ve_klasor(self):
        (self.ayna / "klasor.md").mkdir()
        for ad in ("yok.md", "klasor.md"):
            with self.assertRaises(ValueError):
                am.ayna_oku({"dosya": ad})

    def test_symlink_kacisi(self):
        hedef = self.kok / "gizli.md"
        hedef.write_text("SIR", encoding="utf-8")
        try:
            (self.ayna / "baglanti.md").symlink_to(hedef)
        except (OSError, NotImplementedError):
            self.skipTest("symlink oluşturulamadı")
        with self.assertRaises(ValueError):
            am.ayna_oku({"dosya": "baglanti.md"})

    def test_arac_cagrisi_reddi_isError(self):
        c = self.cagri("ayna_oku", {"dosya": "../x.md"})
        self.assertTrue(c["result"]["isError"])
        self.assertTrue(c["result"]["content"][0]["text"].startswith("Reddedildi"))

    def test_utf8_olmayan_dosya_reddedilir(self):
        (self.ayna / "bozuk.md").write_bytes(b"\xff\xfe\xfa")
        c = self.cagri("ayna_oku", {"dosya": "bozuk.md"})
        self.assertTrue(c["result"]["isError"])


class SefSor(Ortam):
    def test_gecersiz_ekip_ve_bos_istek(self):
        kotu = [{"ekip": "x", "istek": "a"}, {"ekip": "", "istek": "a"}, {"ekip": None, "istek": "a"},
                {"ekip": "demir", "istek": ""}, {"ekip": "demir", "istek": "   "}, {"ekip": "demir"},
                {"ekip": "demir", "istek": "\x00\u200b"}, {}, {"ekip": "DEMIR", "istek": "a"},
                {"ekip": "../demir", "istek": "a"}]
        for k in kotu:
            with self.subTest(k=k):
                c = self.cagri("sef_sor", k)
                self.assertTrue(c["result"]["isError"])
                self.assertFalse(self.bekleyen.exists())

    def test_gecerli_istek_bekleyene_yazilir_sef_calismaz(self):
        with mock.patch("subprocess.run") as sp, mock.patch("subprocess.Popen") as po:
            c = self.cagri("sef_sor", {"ekip": "demir", "istek": "Kol projesi nerede?"})
            sp.assert_not_called()
            po.assert_not_called()
        self.assertFalse(c["result"]["isError"])
        self.assertIn("şef henüz çalışmadı", c["result"]["content"][0]["text"])
        self.assertEqual(json.loads(self.bekleyen.read_text(encoding="utf-8")),
                         {"ekip": "demir", "istek": "Kol projesi nerede?"})
        self.assertFalse(self.bekleyen.with_suffix(".tmp").exists())

    def test_istek_temizlenir_ve_sinirlanir(self):
        self.cagri("sef_sor", {"ekip": "orumcek", "istek": " a\u200bb\x00c" + "x" * 1000})
        k = json.loads(self.bekleyen.read_text(encoding="utf-8"))
        self.assertTrue(k["istek"].startswith("abc"))
        self.assertLessEqual(len(k["istek"]), am.ISTEK_SINIR)

    def test_yeni_oneri_eskisini_ezer(self):
        self.cagri("sef_sor", {"ekip": "demir", "istek": "bir"})
        self.cagri("sef_sor", {"ekip": "mansion", "istek": "iki"})
        self.assertEqual(json.loads(self.bekleyen.read_text(encoding="utf-8"))["ekip"], "mansion")

    def test_reddedilen_istek_eski_oneriyi_bozmaz(self):
        self.cagri("sef_sor", {"ekip": "demir", "istek": "bir"})
        self.cagri("sef_sor", {"ekip": "yok", "istek": "iki"})
        self.assertEqual(json.loads(self.bekleyen.read_text(encoding="utf-8"))["istek"], "bir")


class Dongu(Ortam):
    def calistir(self, satirlar: str) -> list[dict]:
        girdi = io.TextIOWrapper(io.BytesIO(satirlar.encode("utf-8")), encoding="utf-8")
        cikti_ham = io.BytesIO()
        cikti = io.TextIOWrapper(cikti_ham, encoding="utf-8", newline="\n")
        with mock.patch.object(sys, "stdin", girdi), mock.patch.object(sys, "stdout", cikti):
            am.main()
            cikti.flush()
        metin = cikti_ham.getvalue().decode("utf-8")
        return [json.loads(s) for s in metin.splitlines()]

    def test_bozuk_json_atlanir_gerisi_islenir(self):
        girdi = "\n".join([
            "bu json degil",
            json.dumps({"id": 1, "method": "ping"}),
            "{eksik",
            json.dumps([1, 2]),                                   # dict değil → atlanır
            json.dumps({"method": "notifications/initialized"}),  # bildirim → cevap yok
            "",
            json.dumps({"id": 2, "method": "tools/list"}),
        ]) + "\n"
        cevaplar = self.calistir(girdi)
        self.assertEqual([c["id"] for c in cevaplar], [1, 2])
        self.assertEqual(cevaplar[0]["result"], {})

    def test_turkce_cikti_utf8(self):
        (self.ayna / "pano.md").write_text("şğüöçİ", encoding="utf-8")
        girdi = json.dumps({"id": 1, "method": "tools/call",
                            "params": {"name": "ayna_oku", "arguments": {"dosya": "pano.md"}}}) + "\n"
        self.assertEqual(self.calistir(girdi)[0]["result"]["content"][0]["text"], "şğüöçİ")


if __name__ == "__main__":
    unittest.main()
