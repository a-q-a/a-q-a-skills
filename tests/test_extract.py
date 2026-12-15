import json
from pathlib import Path
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/a-q-a-extract/scripts"
sys.path.insert(0, str(SCRIPTS))
import extract
import fetch_page


class PageTests(unittest.TestCase):
    def read(self, html, **options):
        title, blocks = extract.Reader().read(html)
        return extract.extract(blocks, **options)

    def test_note_outside_window(self):
        html = """<nav>広告</nav><main><h2>保存</h2><p>バックアップは14日分</p>
        <p>請求方法</p><aside class="notice"><h3>旧プラン</h3>
        <p>旧プランは7日分です。</p></aside><footer>広告</footer></main>"""
        result = self.read(html, keyword="バックアップ", context=0)
        self.assertIn("旧プランは7日分", result["text"])
        self.assertNotIn("請求方法", result["text"])
        self.assertNotIn("広告", result["text"])

    def test_rows_keep_context(self):
        html = """<h1>料金</h1><h2>通常便</h2><table><caption>国内</caption>
        <tr><th>重量</th><th>料金</th></tr>
        <tr><td>５０ｇ以内</td><td>100円</td></tr>
        <tr><td>150g以内</td><td>200円</td></tr></table>"""
        result = self.read(html, tables=True, keyword="50g以内")
        self.assertEqual(result["matches"], 1)
        for part in ["通常便", "国内", "重量", "100円"]:
            self.assertIn(part, result["text"])
        self.assertNotIn("200円", result["text"])

    def test_rows_without_headings(self):
        r = self.read("<table><tr><td>A</td><td>3</td></tr></table>", tables=True)
        self.assertEqual(r["text"], "A | 3")

    def test_navigation_and_unsafe_content(self):
        html = """<header>outside</header><main><p>one <b>two</b></p><nav>skip</nav>
        <script>skip</script><template>skip</template><div hidden>skip</div>
        <p aria-hidden="true">skip</p><p>three</p></main>"""
        self.assertEqual(self.read(html)["text"], "one two\nthree")

    def test_overlap_and_empty(self):
        html = "<p>A</p><p>Test one</p><p>B</p><p>test two</p>"
        result = self.read(html, keyword="TEST")
        self.assertEqual(result["matches"], 2)
        self.assertEqual(result["text"].count("B"), 1)
        self.assertEqual(self.read(html, keyword="missing")["text"], "")

    def test_clipping(self):
        html = "<p>" + "風" * 600 + "料金" + "林" * 400 + "</p>"
        result = self.read(html, keyword="料金", limit=250)
        self.assertTrue(result["truncated"])
        self.assertIn("料金", result["text"])
        self.assertLessEqual(len(result["text"]), 250)

    def test_japanese_encoding(self):
        self.assertEqual(fetch_page.decode("日本".encode("cp932"), "Shift_JIS"), "日本")

    def test_command_line(self):
        r = subprocess.run([sys.executable, str(SCRIPTS / "extract.py"), "--stdin", "-k", "料金"],
                           input="<title>例</title><p>料金 100円</p>".encode(), capture_output=True, check=True)
        data = json.loads(r.stdout)
        self.assertEqual(data["title"], "例")
        self.assertIsNone(data["source"])
        self.assertIn("100円", data["text"])


class NetworkTests(unittest.TestCase):
    def test_public_url(self):
        host, url = fetch_page.target("https://EXAMPLE.org:443/記事?q=1#section")
        self.assertEqual(host, "example.org")
        self.assertEqual(url, "https://example.org/%E8%A8%98%E4%BA%8B?q=1")

    def test_reject_invalid_destinations(self):
        for url in ["file:///tmp/example", "http://example.org", "https://example.org:81",
                    "https://127.0.0.1/", "https://[::1]/", "https://me@example.org",
                    "https://foo.internal/", "https://example.org/\n", "https://a.example\\foo"]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                fetch_page.target(url)

    @patch.object(socket, "getaddrinfo")
    def test_no_private_dns(self, lookup):
        for ip in ["127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254", "224.0.0.1"]:
            lookup.return_value = [(None,)*4 + ((addr, 443),) for addr in ("93.184.216.34", ip)]
            with self.subTest(ip=ip), self.assertRaises(ValueError):
                fetch_page.resolve("example.org")

    @patch.object(fetch_page, "DirectHTTPS")
    def test_redirect_is_rechecked(self, connection):
        response = connection.return_value.getresponse.return_value.__enter__.return_value
        response.status = 302
        response.getheader.return_value = "http://127.0.0.1/"
        with self.assertRaises(ValueError):
            fetch_page.fetch("https://example.org")
        self.assertEqual(connection.call_count, 1)


if __name__ == "__main__":
    unittest.main()
