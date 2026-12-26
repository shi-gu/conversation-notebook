import unittest

from formatting import format_note, render_note


class ReadingNotes(unittest.TestCase):
    def test_reading_hides_metadata_and_indexes_actual_note_links(self):
        raw = "# 原问题\n\n<!-- group: 随笔 -->\n\n看 [相关](./测试.md)。\n\n`[示例](fake.md)`"
        result = format_note(raw)
        self.assertEqual(result["links"], ["测试"])
        self.assertIn('data-note="测试"', result["html"])
        self.assertNotIn("group:", result["html"])
        self.assertIn("原问题", result["html"])

    def test_remote_images_are_shown_as_text_without_network_fetch(self):
        result = render_note("![流程图](https://example.org/map.png)\n\n[资料](https://example.org)")
        self.assertIn("流程图", result)
        self.assertNotIn("<img", result)
        self.assertIn("noreferrer", result)

    def test_math_survives_markdown_before_typesetting(self):
        raw = r"答：\(a_i * b_j * c\) 和 $x_1^2$，再看 \[\sqrt{2}\] 与 $$x<y$$"
        html = render_note(raw)
        self.assertEqual(html.count('class="formula"'), 4)
        self.assertIn(r"\(a_i * b_j * c\)", html)
        self.assertIn("$$x&lt;y$$", html)
        self.assertNotIn("<em>", html)

    def test_multiline_math_is_not_a_list_or_heading(self):
        raw = "之前\n" + r"""\[
\begin{aligned}
a &= \frac{1}{2}\\
- b &= c
\end{aligned}
\]""" + "\n之后"
        html = render_note(raw)
        self.assertIn(r"\begin{aligned}", html)
        self.assertIn(r"a &amp;= \frac{1}{2}\\", html)
        self.assertIn("<p>之后</p>", html)
        self.assertNotIn("<ul>", html)
        self.assertIn('class="formula"', render_note("> $$\n> x^2\n> $$"))

    def test_math_ignores_code_escapes_and_prices(self):
        raw = r"""价格 $5 到 $10，\$x\$，未闭合 $z，行内 `\(x\) $y$`。

~~~python
print("$$x$$")
~~~"""
        html = render_note(raw)
        self.assertNotIn('class="formula"', html)
        self.assertIn(r"<code>\(x\) $y$</code>", html)
        self.assertIn(r"$a+\$b$", render_note(r"$a+\$b$"))

    def test_a_price_cannot_consume_code_or_the_next_formula(self):
        for sep in ("，行内代码 `$x$`。", "，另见", " 另见 "):
            html = render_note("价格 $5 到 $10" + sep + "$x^2$。")
            self.assertIn("价格 $5 到 $10", html)
            self.assertIn('<span class="formula">$x^2$</span>', html)
            self.assertEqual(html.count('class="formula"'), 1)
            if "`" in sep:
                self.assertIn("<code>$x$</code>", html)
        self.assertIn('class="formula"', render_note("$2x + 1$"))

    def test_math_keeps_links_and_html_inert(self):
        result = format_note(r"$[示例](fake.md) <img src=x>$ 参见 [正文](real.md)")
        self.assertEqual(result["links"], ["real"])
        self.assertNotIn("<img", result["html"])
        self.assertIn("&lt;img src=x&gt;", result["html"])
