"""离线回归测试；不抓 RSS、不调用 DeepSeek、不真实推送。"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import ai_daily_brief as brief


# 真实历史记录（仓库 2026-12-16 的 digest_state.json），标题未另行改写。
LEGACY = [
    {"date": "2026-12-12", "key": "a0beaac744c1327e", "tk": "6bdd4284b25cb1fe",
     "title": "Introducing GPT‑6.3 Astra"},
    {"date": "2026-12-13", "key": "de484c7beb34757b", "tk": "ed2b4166a9753a57",
     "title": "OpenAI时隔24天发布GPT-6.3，奥特曼为上一代模型致歉"},
    {"date": "2026-12-14", "key": "0c4ee0a0049af043", "tk": "128fa16879849d69",
     "title": "GPT-6.3 Astra发布！打通原生音视频，24小时持续思考，成本碾压Fab"},
]
# Actions 历史日志中的实际来源链接；用记录哈希验证未混淆文章。
ACTUAL = [
    ("OpenAI News", "https://openai.com/index/introducing-gpt-6-3-astra"),
    ("36氪", "https://36kr.com/newsflashes/4108754519312129?f=rss"),
    ("量子位", "https://www.qbitai.com/2026/12/516739.html"),
]
LAUNCH = "openaigpt6dot3launch"


def candidate(title, ident, source="test", **kwargs):
    return {"title": title, "link": "https://example.invalid/" + ident,
            "source": source, "tier": 2, "summary": "", "published": "12-16 07:30",
            "age_hours": 0.5, **kwargs}


def picked(*keys, category="模型发布"):
    return {"items": [{"id": i, "event_key": key, "score": 5,
                       "category": category, "one_line": "具体新事实"}
                      for i, key in enumerate(keys)]}


class EventDedupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "digest_state.json"
        for p in (
            patch.object(brief, "STATE_FILE", str(self.path)),
            patch.object(brief, "_state_cutoff", return_value="2026-11-16"),
            patch.object(brief, "today_str", return_value="2026-12-16 周三"),
            patch.object(brief, "log"),
            # 所有测试禁网/禁真实推送，即使未来代码意外执行相关路径也会失败。
            patch.object(brief.urllib.request, "urlopen",
                         side_effect=AssertionError("unexpected network")),
            patch.object(brief, "dispatch",
                         side_effect=AssertionError("unexpected dispatch")),
            patch.object(brief, "alert",
                         side_effect=AssertionError("unexpected alert")),
        ):
            p.start()
            self.addCleanup(p.stop)

    def seed(self, recent=None):
        state = {"last_sent": "2026-12-14", "sent_at": "2026-12-14 08:00:00"}
        if recent is not None:
            state["recent"] = recent
        self.path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    def select(self, items, keys, category="模型发布", records=None):
        return brief.select(picked(*keys, category=category), [], items,
                            records=records)

    def test_real_legacy_titles_map_to_same_release(self):
        self.assertEqual(len({r["key"] for r in LEGACY}), 3)
        self.assertEqual(len({r["tk"] for r in LEGACY}), 3)
        self.assertEqual([brief.release_event_key(r["title"]) for r in LEGACY],
                         [LAUNCH] * 3)
        self.assertEqual([brief.link_key(link) for _, link in ACTUAL],
                         [r["key"] for r in LEGACY])

    def test_replay_dec_12_to_14_cross_source_aliases(self):
        # 每天仅能看到此前实际已发记录，不用未来记录作弊。
        for i, rec in enumerate(LEGACY):
            source, link = ACTUAL[i]
            item = candidate(rec["title"], str(i), source=source)
            item["link"] = link
            item["tier"] = 1 if i == 0 else 2
            history = LEGACY[:i]
            with self.subTest(date=rec["date"]):
                self.assertEqual(len(brief.filter_recent([item], history)),
                                 1 if i == 0 else 0)
                # 即使 LLM 每日生成了不同 key，选择阶段仍可拦截。
                self.assertEqual(len(self.select([item], [f"alias-{i}"],
                                                 records=history)),
                                 1 if i == 0 else 0)

    def test_preserve_material_progress_and_different_model_versions(self):
        self.seed(LEGACY)
        examples = [
            ("GPT-6.3 Astra API now available to all developers", "openai-gpt-6-3-api-rollout"),
            ("OpenAI将GPT-6.3 API价格下调50%", "openai-gpt-6-3-api-price-cut-50"),
            ("GPT-6.3 修复重大安全漏洞", "openai-gpt-6-3-security-fix"),
            ("Introducing GPT-6.3.1", "gpt-6-3-1-launch"),
            ("OpenAI launches GPT-6.4", "gpt-6-4-launch"),
            ("GPT-6.3 Mini发布", "gpt-6-3-mini-launch"),
            ("OpenAI发布全新Skydive", "openai-skydive-launch"),
        ]
        for i, (title, key) in enumerate(examples):
            item = candidate(title, str(i))
            with self.subTest(title=title):
                self.assertEqual(brief.filter_recent([item], brief.recent_records()), [item])
                rows = self.select([item], [key])
                self.assertEqual(len(rows), 1)
                self.assertNotEqual(rows[0]["event_key"], LAUNCH)

    def test_progress_also_deduped_on_later_day(self):
        self.seed(LEGACY)
        first = candidate("OpenAI GPT-6.3 API开放给全部开发者", "api-1")
        rows = self.select([first], ["openai-gpt-6-3-api-rollout"])
        brief.mark_sent(rows)
        second = candidate("GPT-6.3 now available via API", "api-2")
        self.assertEqual(self.select([second], ["OPENAI_GPT_6.3_API_ROLLOUT"]), [])

    def test_general_event_key_persists_across_days(self):
        self.seed([])
        first = candidate("Anthropic files for IPO", "ipo-a")
        rows = self.select([first], ["Anthropic IPO Filed"], category="融资并购")
        brief.mark_sent(rows)
        history = brief.recent_records()
        self.assertEqual(history[0]["event_key"], "anthropicipofiled")
        self.assertEqual(history[0]["title"], first["title"])
        self.assertEqual(history[0]["one_line"], "具体新事实")
        same = candidate("Anthropic正式递交上市申请", "ipo-b")
        new = candidate("Anthropic IPO获正式批准", "ipo-c")
        actual = self.select([same, new], ["ANTHROPIC-IPO_Filed", "anthropic-ipo-approved"],
                             category="融资并购")
        self.assertEqual([r["link"] for r in actual], [new["link"]])

    def test_duplicate_does_not_consume_quota(self):
        self.seed(LEGACY[:1])
        items = [candidate("OpenAI launches GPT-6.3 Astra", "dup", "a"),
                 candidate("GPT-6.3 API全量开放", "new-a", "a"),
                 candidate("Google unveils Gemini 5", "new-b", "a")]
        rows = self.select(items, ["alias", "gpt-6-3-api-rollout", "gemini-5-launch"])
        self.assertEqual([r["link"] for r in rows], [i["link"] for i in items[1:]])

    def test_same_day_local_release_key_overrides_llm_aliases(self):
        self.seed([])
        items = [candidate(LEGACY[0]["title"], "a", "a"),
                 candidate(LEGACY[1]["title"], "b", "b"),
                 candidate("GPT-6.3 API全量开放", "c", "c")]
        rows = self.select(items, ["model-alias-a", "model-alias-b", "api-rollout"])
        self.assertEqual([r["link"] for r in rows], [items[0]["link"], items[2]["link"]])

    def test_legacy_migration_only_on_mark_and_preserves_hashes(self):
        self.seed(LEGACY)
        before = self.path.read_bytes()
        self.assertEqual(brief.recent_event_keys(), {LAUNCH})
        self.assertEqual(brief.recent_keys(), {r[k] for r in LEGACY for k in ("key", "tk")})
        self.assertEqual(self.path.read_bytes(), before)
        brief.mark_sent([])
        after = brief.load_state()
        self.assertEqual(after["last_sent"], "2026-12-16")
        self.assertEqual([r["event_key"] for r in after["recent"]], [LAUNCH] * 3)
        for old, new in zip(LEGACY, after["recent"]):
            self.assertEqual({k: new[k] for k in old}, old)

    def test_legacy_missing_recent_or_event_key_and_expired_records(self):
        self.seed()
        self.assertEqual(brief.recent_keys(), set())
        self.assertEqual(brief.recent_event_keys(), set())
        self.seed([{"date": "2026-11-15", "title": LEGACY[0]["title"],
                    "event_key": LAUNCH}, {"date": "2026-12-13", "title": "未知旧新闻"},
                   {"date": "2026-12-13", "title": "其他旧新闻", "event_key": 42}])
        self.assertEqual(brief.recent_event_keys(), set())
        self.assertEqual(len(brief.event_history(brief.recent_records())), 2)
        item = candidate("OpenAI launches GPT-6.3 Astra", "old")
        self.assertEqual(len(self.select([item], [""])), 1)
        brief.mark_sent([])
        self.assertEqual(len(brief.load_state()["recent"]), 2)

    def test_existing_article_dedup_unchanged(self):
        old = candidate("旧标题", "a")
        link = "https://example.invalid/2026/12/12/same?utm_source=rss"
        old["link"] = link
        self.seed([{"date": "2026-12-12", "key": brief.link_key(link),
                    "tk": brief.title_key(old["title"]), "title": old["title"]}])
        renamed = candidate("完全不同的原标题", "b")
        renamed["link"] = "https://example.invalid/2026/12/16/same?f=rss"
        retitled = candidate(old["title"], "c")
        self.assertEqual(brief.filter_recent([renamed, retitled], brief.recent_records()), [])

    def test_not_a_launch_just_because_product_mentioned(self):
        for title in ("OpenAI to launch GPT-6.3", "OpenAI will launch GPT-6.3",
                      "传闻OpenAI将发布GPT-6.3", "GPT-6.3 API开放",
                      "GPT-6.3 benchmark results", "OpenAI发布GPT-6.3 Mini API",
                      "GPT-6.3发布后重大降价", "OpenAI relaunches GPT-6.3",
                      "OpenAI launches GPT-6.3 for enterprise customers",
                      "GPT-6.3发布新功能"):
            self.assertEqual(brief.release_event_key(title), "", title)

    def test_model_receives_history_before_limits_without_network(self):
        self.seed(LEGACY)
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "choices": [{"message": {"content": '{"items":[]}'}}]
        }).encode()
        with patch.object(brief.urllib.request, "urlopen", return_value=response) as mocked:
            self.assertEqual(brief.call_deepseek([], "test-key", "test-model",
                                                brief.event_history(brief.recent_records())),
                             {"items": []})
        body = json.loads(mocked.call_args.args[0].data)
        prompt = body["messages"][1]["content"]
        self.assertIn("先比对历史，再打分和限额", prompt)
        self.assertIn("重大降价", prompt)
        self.assertIn(LEGACY[0]["title"], prompt)
        self.assertIn(LAUNCH, prompt)
        self.assertNotIn(LEGACY[0]["key"], prompt)

    def test_all_candidates_duplicate_is_normal_empty_dry_run(self):
        self.seed(LEGACY)
        before = self.path.read_bytes()
        items = [candidate("OpenAI launches GPT-6.3 Astra", "dup")]
        with patch.object(brief, "collect", return_value=(items, [])), \
             patch.object(brief, "call_deepseek") as llm, \
             patch.object(brief, "mark_sent") as mark, \
             patch("sys.argv", ["ai_daily_brief.py", "--no-wait", "--dry-run"]), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            brief.main()
        self.assertIn("今日无重大事件", out.getvalue())
        llm.assert_not_called()
        mark.assert_not_called()
        brief.dispatch.assert_not_called()
        brief.alert.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_full_main_dry_run_passes_history_and_keeps_progress(self):
        self.seed(LEGACY)
        before = self.path.read_bytes()
        items = [candidate("OpenAI launches GPT-6.3 Astra", "dup"),
                 candidate("GPT-6.3 API全量开放", "progress")]
        with patch.object(brief, "collect", return_value=(items, [])), \
             patch.object(brief, "call_deepseek",
                          return_value=picked("gpt-6-3-api-rollout")) as model, \
             patch.object(brief, "mark_sent") as mark, \
             patch.dict(brief.os.environ, {"DEEPSEEK_API_KEY": "test-key"}), \
             patch("sys.argv", ["ai_daily_brief.py", "--no-wait", "--dry-run"]), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            brief.main()
        args = model.call_args.args
        self.assertEqual(len(args[0]), 1)
        self.assertEqual(args[0][0]["id"], 0)
        self.assertEqual(args[0][0]["标题"], items[1]["title"])
        self.assertEqual({r["event_key"] for r in args[3]}, {LAUNCH})
        self.assertIn(items[1]["link"], out.getvalue())
        self.assertNotIn(items[0]["link"], out.getvalue())
        mark.assert_not_called()
        brief.dispatch.assert_not_called()
        brief.alert.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_fake_llm_has_local_event_key(self):
        self.assertEqual(brief.fake_llm([candidate(LEGACY[0]["title"], "a")])
                         ["items"][0]["event_key"], LAUNCH)


if __name__ == "__main__":
    unittest.main()
