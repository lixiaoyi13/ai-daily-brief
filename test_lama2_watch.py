"""Offline regression suite. All searches, summaries and deliveries are synthetic."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import lama2_watch as w

NOW = datetime(2026, 12, 25, 20, 5, tzinfo=w.CST)
STUDY = {"first": "2026-10-01", "date": "2026-12-24", "type": "OBSERVATIONAL",
         "url": "https://clinicaltrials.gov/study/NCT00000000", "title": "Test LAMA2 study",
         "status": "RECRUITING", "age": ["1 Year", "5 Years"], "sites": [], "results": False}
ROW = w.candidate("PubMed", "2026-12-23", "https://pubmed.ncbi.nlm.nih.gov/0/",
                  "LAMA2 testing", "test evidence for a new item")
PICK = dict(id=0, quote="test evidence", title="模拟研究", summary="仅为离线测试。",
            action="模拟数据。", event="test-milestone", stage="临床前")


class Watch(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(w, "STATE", Path(temp) / "history.json"))
        self.providers = {"ClinicalTrials.gov": lambda: {"NCT00000000": STUDY},
                          "PubMed": lambda: []}
        self.enterContext(patch.object(w, "sources", return_value=self.providers))
        self.push = self.enterContext(patch.object(w, "push_dingtalk"))
        self.ai = self.enterContext(patch.object(w, "classify", return_value=[PICK]))

    def test_scheduled_quiet_but_manual_always_reports(self):
        self.assertEqual(w.run(now=NOW), 0)
        self.push.assert_not_called()
        for _ in range(2):
            self.assertEqual(w.run(manual=True, now=NOW), 0)
        self.assertEqual(self.push.call_count, 2)
        title, body = self.push.call_args.args
        self.assertIn("LAMA2 手动检查", title)
        self.assertIn("暂无新进展", body)
        self.assertIn("AI 日报", body)
        self.ai.assert_not_called()

    def test_dry_run_no_state_or_push(self):
        self.providers["PubMed"] = lambda: [ROW]
        self.assertEqual(w.run(True, True, NOW), 0)
        self.push.assert_not_called()
        self.assertFalse(w.STATE.exists())

    def test_source_and_cross_source_dedup_and_new_milestone(self):
        self.providers["PubMed"] = lambda: [ROW, ROW]
        w.run(now=NOW)
        w.run(now=NOW)
        self.ai.assert_called_once()
        self.assertIn("LAMA2 研究快讯", self.push.call_args.args[0])
        self.assertIn(ROW["url"], self.push.call_args.args[1])
        self.providers["PubMed"] = lambda: [dict(ROW, key="reprint")]
        w.run(now=NOW)
        self.push.assert_called_once()
        self.providers["PubMed"] = lambda: [dict(ROW, key="more")]
        self.ai.return_value = [dict(PICK, event="test-more-data")]
        w.run(now=NOW)
        self.assertEqual(self.push.call_count, 2)

    def test_no_delivery_no_advance(self):
        self.providers["PubMed"] = lambda: [ROW]
        self.push.side_effect = RuntimeError("secret=xyz")
        with self.assertRaisesRegex(RuntimeError, "^DingTalk send failed \\(RuntimeError\\)$"):
            w.run(now=NOW)
        self.assertFalse(w.STATE.exists())
        self.push.side_effect = None
        w.run(now=NOW)
        self.assertIn(ROW["key"], w.read_state()["seen"])

    def test_bad_data_does_not_become_news(self):
        self.providers["PubMed"] = lambda: [ROW]
        for bad in (dict(PICK, quote="made up evidence"), dict(PICK, id=-1),
                    dict(PICK, action="https://spoof.invalid"), dict(PICK, stage="营销")):
            self.ai.return_value = [bad]
            self.assertNotEqual(w.run(now=NOW), 0)
            self.assertFalse(w.STATE.exists())
        self.push.assert_not_called()
        w.run(manual=True, now=NOW)
        self.assertIn("无法确认", self.push.call_args.args[1])

    def test_ignore_old_and_future(self):
        self.providers["PubMed"] = lambda: [dict(ROW, date=d) for d in ("", "2026-12-21", "2026-12-26")]
        w.run(now=NOW)
        self.ai.assert_not_called()
        self.push.assert_not_called()

    def test_partial_failure_and_no_false_all_clear(self):
        def bad():
            raise TimeoutError()
        self.providers["ClinicalTrials.gov"] = bad
        self.assertEqual(w.run(manual=True, now=NOW), 1)
        self.assertIn("未完成核查", self.push.call_args.args[1])
        self.providers["PubMed"] = bad
        self.assertEqual(w.run(manual=True, now=NOW), 1)
        self.assertNotIn("暂无新进展", self.push.call_args.args[1])

    def test_trial_baseline_and_field_changes(self):
        def changed(old, **updates):
            return w.registry_events("CTIS", old, {"trial": dict(STUDY, **updates)}, "2026-12-25")
        self.assertFalse(changed(None))
        self.assertTrue(changed(None, first="2026-12-23"))
        prev = {"trial": STUDY}
        self.assertFalse(changed(prev, date="2026-12-25"))
        for delta in ({"age": ["1 Year", "15 Years"]}, {"sites": ["China"]},
                      {"results": True}, {"criteria": "Includes nonambulatory participants"},
                      {"status": "SUSPENDED"}):
            self.assertEqual(len(changed(prev, **delta)), 1)

    def test_registry_pages(self):
        p = {"identificationModule": {"briefTitle": "LAMA2 trial", "nctId": "NCT00000000"},
             "statusModule": {"overallStatus": "RECRUITING",
                              "lastUpdatePostDateStruct": {"date": "2026-12-22"}},
             "contactsLocationsModule": {"locations": [{"status": "RECRUITING", "country": "China"}]}}
        with patch.object(w, "get", side_effect=[b'{"nextPageToken":"p2"}',
                                                 json.dumps({"studies": [{"protocolSection": p}]})]):
            self.assertEqual(w.ctgov()["NCT00000000"]["sites"], ["China"])

    def test_source_safety(self):
        for url in ("https://nih.gov.attacker.invalid", "https://mock@nih.gov", "http://nih.gov",
                    "https://nih.gov/a)@everyone", "javascript:void()"):
            self.assertFalse(w.safe_link(url))
        self.assertEqual(w.safe_link("https://www.curecmd.org/post/test#id"), "https://www.curecmd.org/post/test")
        with patch.object(w, "get", return_value=b'<a href="/post"><time>2026/12/25</time>MDL-101</a>'):
            self.assertEqual(w.headlines("Modalis", "https://modalistx.com/")[0]["date"], "2026-12-25")

    def test_dingtalk_transport_mock(self):
        import ai_daily_brief as daily
        with patch.dict(os.environ, DINGTALK_WEBHOOK="https://example.invalid/", DINGTALK_SECRET="fake"), \
                patch("urllib.request.urlopen") as post:
            post.return_value.__enter__.return_value.read.return_value = b'{"errcode":0}'
            daily.push_dingtalk(*w.render([], NOW, True, ["PubMed"], []))
            req = post.call_args.args[0]
            self.assertIn("sign=", req.full_url)
            data = json.loads(req.data)
            self.assertEqual(data["msgtype"], "markdown")
            self.assertIn("LAMA2", data["markdown"]["title"])
            self.assertIn("AI 日报", data["markdown"]["text"])

    def test_time_before_link_and_disclosure_date(self):
        raw = ('<div>Dec 22, 2026</div><a href="/news/example">Mithril Medicine</a>'
               '<a href="https://finance-frontend-pc-dist.west.edge.storage-yahoo.jp/disclosure/'
               '20261224/100.pdf">MDL-101の研究</a>').encode()
        with patch.object(w, "get", return_value=raw):
            rows = w.headlines("test", "https://www.anthropic.com/")
        self.assertEqual([r["date"] for r in rows], ["2026-12-22", "2026-12-24"])
        self.assertFalse(w.TOPIC.search("LAMA2B LGMD23"))

    def test_fda_designation_is_not_approval(self):
        text = "Modalis LAMA2 FDA&nbsp;Orphan Approval Status: "
        with patch.object(w, "get", return_value=(text + "Not FDA Approved").encode()):
            self.assertEqual(w.fda(), [])

    def test_fda_fallback_handles_no_matches_but_not_failures(self):
        error = w.urllib.error.HTTPError("", 404, "Not Found", {}, io.BytesIO(b'{"message":"No matches found!"}'))
        with patch.object(w, "get", side_effect=[TimeoutError(), error]):
            self.assertEqual(w.fda(), [])
        with patch.object(w, "get", side_effect=TimeoutError()):
            with self.assertRaises(TimeoutError):
                w.fda()

    def test_fallback_news_only_allows_primary_sources(self):
        feed = (b'<rss><channel><item><title>LAMA2 study</title>'
                b'<pubDate>Fri, 25 Dec 2026 00:00:00 GMT</pubDate>'
                b'<link>https://www.bing.com/news/apiclick?url=https%3A%2F%2Fwww.nih.gov%2Fnew</link>'
                b'</item></channel></rss>')
        with patch.object(w, "get", side_effect=[b"bad format", feed]):
            self.assertEqual(w.search_news("zh-CN", "LAMA2")[0]["url"], "https://www.nih.gov/new")


if __name__ == "__main__":
    unittest.main()
