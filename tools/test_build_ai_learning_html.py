import importlib.util
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "tools" / "build_ai_learning_html.py"


def load_builder():
    if not MODULE_PATH.exists():
        raise AssertionError(f"Missing generator: {MODULE_PATH}")

    spec = importlib.util.spec_from_file_location("builder", MODULE_PATH)
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    return builder


class MarkdownConversionTests(unittest.TestCase):
    def test_markdown_to_html_builds_heading_anchor_and_list(self):
        builder = load_builder()
        html, headings = builder.markdown_to_html(
            "# 标题\n\n- 第一项\n- 第二项\n\n[学习路线](./advanced-ai-system/README.md)"
        )

        self.assertIn('<h1 id="标题">标题</h1>', html)
        self.assertIn('<ul><li>第一项</li><li>第二项</li></ul>', html)
        self.assertIn('<a href="./advanced-ai-system/README.md">学习路线</a>', html)
        self.assertEqual(headings, [(1, "标题", "标题")])

    def test_render_article_includes_reader_controls(self):
        builder = load_builder()
        html = builder.render_article("测试文章", "<p>正文</p>", [(2, "章节", "章节")], None, None)

        self.assertIn('data-theme="system"', html)
        self.assertIn('aria-label="主题切换"', html)
        self.assertIn('class="toc"', html)
        self.assertIn('class="progress"', html)

    def test_local_reader_link_keeps_section_anchor(self):
        builder = load_builder()
        html, _ = builder.markdown_to_html(
            "[实战](./劳动法律师用AI运营公众号实战.md#每日备稿)"
        )
        self.assertIn('href="./劳动法律师用AI运营公众号实战.html#每日备稿"', html)

    def test_casebook_link_and_static_contents(self):
        builder = load_builder()
        link, _ = builder.markdown_to_html("[办案手册](./劳动法律师AI办案手册.md#第一课) · [本页跳转](#第一课)")
        self.assertIn(f'href="./{builder.LAWYER_CASEBOOK[2]}#第一课"', link)
        self.assertIn('href="#第一课">本页跳转</a>', link)
        text = "# 律师手册\n\n## 第一课\n\n### 输入与核对\n\n```text\n只读 <材料>\n回列出处\n```"
        body, headings = builder.markdown_to_html(text)
        page = builder.render_casebook("律师手册", body, headings)
        self.assertIn('<a data-level="3" href="#输入与核对">输入与核对</a>', page)
        self.assertIn('<code class="language-text">只读 &lt;材料&gt;\n回列出处</code>', page)
        self.assertIn("navigator.clipboard.writeText(code.textContent)", page)
        self.assertIn("range.selectNodeContents(code)", page)
        self.assertNotIn("localStorage", page)
        self.assertIn(f'href="{builder.LAWYER_CASEBOOK[2]}"', builder.render_index())

    def test_figure_caption_alt_text_and_jump_link(self):
        builder = load_builder()
        html, _ = builder.markdown_to_html(
            '# 练习\n读客户原话。\n![问"谁" & "何时"](./card.png "核对 <行动项>")\n再检查一遍。'
        )
        self.assertIn('href="#figure-card">核对 &lt;行动项&gt;</a>', html)
        self.assertIn('<p>读客户原话。</p>\n<figure class="lesson-figure" id="figure-card">', html)
        self.assertIn('<img src="./card.png" alt="问&quot;谁&quot; &amp; &quot;何时&quot;">', html)
        self.assertIn('<figcaption><span>核对 &lt;行动项&gt;</span>', html)
        self.assertIn('<a href="./card.png"', html)
        self.assertIn('</figure>\n<p>再检查一遍。</p>', html)

    def test_untitled_figure_and_fenced_image_syntax(self):
        builder = load_builder()
        html, _ = builder.markdown_to_html(
            '# 练习\n![第一次记录](card.png)\n![第二次记录](card.png)\n'
            '```markdown\n![代码示范](./example.png)\n```'
        )
        self.assertIn('href="#figure-card-2">第二次记录</a>', html)
        self.assertIn('<figcaption><span>第一次记录</span>', html)
        self.assertIn('![代码示范](./example.png)</code>', html)
        self.assertEqual(html.count('<figure '), 2)


class GeneratedSiteTests(unittest.TestCase):
    def test_casebook_is_shareable_and_discoverable(self):
        builder = load_builder()
        _, source, output = builder.LAWYER_CASEBOOK
        page = (ROOT / output).read_text(encoding="utf-8")
        body, headings = builder.markdown_to_html((ROOT / source).read_text(encoding="utf-8"))
        self.assertEqual(page, builder.render_casebook(headings[0][1], body, headings))
        self.assertIn("<pre><code", body)
        self.assertIn("<table>", body)
        for level, _label, anchor in headings:
            if level in (2, 3):
                self.assertIn(f'href="#{anchor}"', page)
        self.assertNotRegex(page, r'<(?:script|img|iframe)\b[^>]*\bsrc="(?!data:)|<link\b[^>]*\brel="stylesheet"')
        self.assertIn(f'href="{output}"', (ROOT / "index.html").read_text(encoding="utf-8"))
        self.assertIn(f'href="./{output}"', (ROOT / builder.LAWYER_GUIDE[2]).read_text(encoding="utf-8"))
        for entry in ("README.md", "阅读与学习导航.md"):
            self.assertIn(f"](./{source})", (ROOT / entry).read_text(encoding="utf-8"))

    def test_offline_illustrations_and_links(self):
        builder = load_builder()
        for _, source, output in [*builder.ARTICLES, builder.LAWYER_GUIDE]:
            with self.subTest(source=source):
                markdown = (ROOT / source).read_text(encoding="utf-8")
                body, _ = builder.markdown_to_html(markdown)
                page = (ROOT / output).read_text(encoding="utf-8")
                self.assertIn(body, page)
                figures = re.findall(r'<figure class="lesson-figure" id="([^"]+)"><img src="([^"]+)" alt="([^"]+)">', body)
                self.assertTrue(figures, f"Missing illustrated exercise in {output}")
                for anchor, src, _alt in figures:
                    self.assertIn(f'href="#{anchor}"', body)
                    self.assertTrue((ROOT / src).is_file(), src)

        index = (ROOT / "index.html").read_text(encoding="utf-8")
        example = re.search(r'<a href="([^"]+\.html)#(figure-[^"]+)">', index)
        self.assertIsNotNone(example)
        page, anchor = example.groups()
        self.assertIn(f'id="{anchor}"', (ROOT / page).read_text(encoding="utf-8"))
        for src in re.findall(r'<img src="([^"]+)"', index):
            self.assertTrue((ROOT / src).is_file(), src)

    def test_generated_pages_include_required_reader_features(self):
        expected = [
            "index.html",
            "普通人如何高效使用AI-基础篇.html",
            "普通人如何高效使用AI-进阶篇.html",
            "普通人如何高效使用AI-精通篇.html",
            "劳动法律师用AI运营公众号实战.html",
        ]
        for name in expected:
            path = ROOT / name
            self.assertTrue(path.exists(), f"Missing generated page: {path}")
            page = path.read_text(encoding="utf-8")
            self.assertIn('<meta charset="utf-8">', page)
            self.assertIn('data-theme', page)

        article = (ROOT / expected[1]).read_text(encoding="utf-8")
        self.assertIn('class="toc"', article)
        self.assertIn('id="progressBar"', article)
        self.assertIn('普通人如何高效使用 AI', article)

    def test_practice_guide_has_its_own_entry_and_keeps_series_order(self):
        guide_name = "劳动法律师用AI运营公众号实战.html"
        index = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'href="{guide_name}"', index)

        intermediate = (ROOT / "普通人如何高效使用AI-进阶篇.html").read_text(encoding="utf-8")
        self.assertIn(f'href="./{guide_name}"', intermediate)
        self.assertIn('href="普通人如何高效使用AI-精通篇.html"><span>下一篇</span>', intermediate)
        last = (ROOT / "普通人如何高效使用AI-精通篇.html").read_text(encoding="utf-8")
        self.assertNotIn("<span>下一篇</span>", last)

        guide = (ROOT / guide_name).read_text(encoding="utf-8")
        self.assertIn('id="tocNav"', guide)
        self.assertIn("<table>", guide)
        self.assertIn("<pre><code", guide)
        self.assertNotIn('class="article-nav"', guide)


if __name__ == "__main__":
    unittest.main()
