import unittest
from dialogue import encode, decode, extend


class VerbatimTest(unittest.TestCase):
    def test_original_text_survives_repeated_speakers_and_delimiters(self):
        messages = [
            {"role": "user", "text": "  等等\r\n\n"},
            {"role": "user", "text": "怎么证明？"},
            {"role": "assistant", "text": "原文\n\n## 我\n\n```python\nprint('  ')\n```\n\n<!-- msg {} -->\n\n"},
        ]
        entry = encode("第一次", "分组", messages, ["next"])
        record = decode(entry)
        self.assertEqual([m["text"] for m in record["messages"]], [m["text"] for m in messages])
        self.assertEqual(record["links"], ["next"])
        newer = extend(entry, "后来", "讨论", [{"role": "user", "text": "新问题"}], [])
        self.assertEqual(decode(newer)["messages"][:3], record["messages"])

    def test_impossible_to_insert_unrelated_roles_or_empty_text(self):
        for role, text in [("tool","无关"), ("user","  ")]:
            with self.assertRaises(ValueError):
                encode("话题","分组",[{"role": role,"text": text}],[])

    def test_comment_is_visible_and_message_is_preserved(self):
        raw = '\n# Response annotations:\n<response-annotations>\n[{"text":"原话","annotation":"这是什么意思？"}]\n</response-annotations>\n\n## My request:\n多讲讲\n'
        parsed = decode(encode("话题", "分组", [{"role":"user","text":raw}],[]))
        message = parsed["messages"][0]
        self.assertEqual(message["text"], raw)
        self.assertIn("这是什么意思？", message["display"])
        self.assertNotIn("annotations", message["display"])
