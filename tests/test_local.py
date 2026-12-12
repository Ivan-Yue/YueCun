"""Local tests never use the user's archive or network."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import app
import archive
import transcription


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        config = patch.object(archive, "CONFIG", self.base / "data/sources.json")
        config.start()
        self.addCleanup(config.stop)
        self.lib = app.Library()
        self.lib._start = lambda sources: None
        self.params = dict(root=str(self.base / "notes"), url="https://x.com/example?s=20",
                           platform="X", name="示例", feed="", full=False)

    def subscribe(self):
        self.assertEqual(self.lib.save_source(self.params), {"name":"示例"})
        return self.base / "notes/示例"

    def test_clean_start(self):
        self.assertEqual(self.lib.state()["sources"], [])
        self.assertEqual(self.lib.raw_location(), "")
        self.assertEqual(self.lib.state()["preferences"]["transcription"]["mode"], "local")

    def test_wrong_platform_or_path(self):
        for field, value in [("root","relative"),("platform","抖音"),("name","../other")]:
            self.assertIn("error", self.lib.save_source({**self.params, field:value}))
        self.assertFalse((self.base/"notes").exists())

    def test_archive_and_dismiss(self):
        folder = self.subscribe()
        source = self.lib._config["sources"][0]
        now = datetime.now(archive.LOCAL)
        entry = archive.Entry("https://example.org/1", "一篇示例", now, body="<p>示例正文</p>")
        with patch.object(archive, "get_entries", return_value=([entry],0,False)):
            def sync():
                return archive.sync(source, lambda line: None, now=now)[0]
            self.assertEqual(sync(),1)
            self.assertEqual(sync(),0)
            name = self.lib.notes("示例")[0]["id"]
            self.assertTrue((folder/name).exists())
            self.assertEqual(self.lib.manage_note("示例",name,"delete"),{})
            self.assertEqual(sync(),0)
            self.assertFalse((folder/name).exists())

    def test_copy_media_and_delete(self):
        folder = self.subscribe()
        md = folder/"test.md"
        image = folder/"test--图01.jpg"
        video = folder/"test--视频.mp4"
        image.write_bytes(b"image")
        video.write_bytes(b"movie")
        md.write_text("# Title\n![a](./test--图01.jpg)\n[v](./test--视频.mp4)",encoding="utf8")
        other = folder/"other.md"
        other.write_text("![shared](./test--图01.jpg)",encoding="utf8")
        raw = self.base/"vault/Raw"
        self.assertIn("error",self.lib.set_raw_location(str(folder)))
        self.lib.set_raw_location(str(raw.parent))
        self.assertEqual(app.Library().raw_location(), str(raw))
        item = {"id":md.name,"title":"新标题.md"}
        self.assertIn("error",self.lib.copy_notes("示例",[item,item]))
        self.assertFalse((raw/"新标题.md").exists())
        self.assertEqual(self.lib.copy_notes("示例",[item]),{"existing":0})
        self.assertEqual(self.lib.copy_notes("示例",[item]),{"existing":1})
        self.assertEqual((raw/"新标题.md").read_text(encoding="utf8").count("./assets/"),2)
        self.assertTrue(md.is_file())
        self.assertEqual(self.lib.manage_note("示例",md.name,"delete"),{})
        self.assertTrue(image.is_file() and other.is_file())
        self.assertFalse(video.exists())
        self.assertTrue((raw/"assets"/video.name).is_file())

    def test_model_key_isolation(self):
        fields = dict(mode="api",base_url="https://example.org/v1",api_model="demo",api_key="demo-only")
        config = {"transcription":transcription.save_settings({},fields)}
        self.assertNotIn("demo-only", str(config))
        self.assertNotIn("protected_key",transcription.visible(config))
        with self.assertRaises(archive.ArchiveError):
            transcription.save_settings(config,dict(fields,api_key="",base_url="https://example.net/v1"))

    def test_x_only_articles(self):
        valid = dict(author={"screen_name":"example"},article={"title":"Title"},id="42",
                     created_at="Mon, 07 Dec 2026 04:00:00 GMT")
        rows = [dict(valid,article=None),dict(valid,author={"screen_name":"other"}),valid]
        with patch.object(archive,"fx_article_api",return_value={"results":rows}):
            entries = archive.read_x_articles("https://x.com/example", datetime(2026,12,1,tzinfo=archive.LOCAL))
            self.assertEqual([e.article_id for e in entries],["42"])
