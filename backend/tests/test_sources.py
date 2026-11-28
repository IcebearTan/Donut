"""Unit tests for Donut Source Fetcher Service (adapters, SSRF guard, dedup, isolation, routes)."""
from __future__ import annotations

import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

SAMPLE_ARXIV_ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>ArXiv Query</title>
  <entry>
    <id>http://arxiv.org/abs/2611.01234v2</id>
    <updated>2026-11-28T06:00:00Z</updated>
    <published>2026-11-28T05:30:00Z</published>
    <title>  Memory-Augmented
      Planning in Autonomous Agents  </title>
    <summary>We propose a <b>hierarchical</b> episodic memory architecture for LLM agents.</summary>
    <author><name>Alice Zhang</name></author>
    <author><name>Bob Lin</name></author>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2611.05678v1</id>
    <published>2026-11-27T14:00:00Z</published>
    <title>Efficient Retrieval Compression</title>
    <summary>Compressing retrieval chunks cuts token overhead by 60%.</summary>
    <author><name>Carol Wu</name></author>
  </entry>
</feed>
"""

SAMPLE_RSS2 = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Tech Notes</title>
    <item>
      <title>SQLite WAL Tips &amp; Tricks</title>
      <link>https://example.org/posts/sqlite-wal</link>
      <guid>post-sqlite-wal</guid>
      <pubDate>Sat, 28 Nov 2026 04:00:00 GMT</pubDate>
      <description><![CDATA[<p>Keep <strong>writes</strong> fast on 4GB hosts.</p>]]></description>
    </item>
  </channel>
</rss>
"""

SAMPLE_ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Research Blog</title>
  <entry>
    <id>tag:blog.example.org,2026:101</id>
    <title>Evaluating Agent Benchmarks</title>
    <link rel="alternate" href="https://blog.example.org/agent-benchmarks"/>
    <published>2026-11-28T02:00:00Z</published>
    <author><name>Simon W.</name></author>
    <summary>A practical field report on benchmark contamination.</summary>
  </entry>
</feed>
"""


class SourceFetcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["PORTAL_DATA_DIR"] = self._tmp.name
        os.environ["OPENCLAW_GATEWAY_TOKEN"] = "test-source-gateway-token"
        from app import config, db, source_fetcher

        self._orig_vault = config.VAULT_DIR
        self._orig_sf_vault = source_fetcher.VAULT_DIR
        self._orig_db = config.DB_PATH
        new_vault = Path(self._tmp.name) / "vault"
        new_vault.mkdir(parents=True, exist_ok=True)
        config.VAULT_DIR = new_vault
        source_fetcher.VAULT_DIR = new_vault
        config.DB_PATH = Path(self._tmp.name) / "portal.db"
        db.DB_PATH = config.DB_PATH
        db.init_db()
        from app import auth

        auth.seed_users()

    def tearDown(self) -> None:
        from app import config, db, source_fetcher

        config.VAULT_DIR = self._orig_vault
        source_fetcher.VAULT_DIR = self._orig_sf_vault
        config.DB_PATH = self._orig_db
        db.DB_PATH = self._orig_db
        self._tmp.cleanup()

    def test_parsers_arxiv_rss_atom(self) -> None:
        from app.source_adapters import parse_arxiv_xml, parse_rss_or_atom_xml

        papers = parse_arxiv_xml(SAMPLE_ARXIV_ATOM, source_id="arxiv-mem", source_name="arXiv Mem", limit=5)
        self.assertEqual(len(papers), 2)
        self.assertEqual(papers[0]["fingerprint"], "arxiv:2611.01234")
        self.assertEqual(papers[0]["url"], "https://arxiv.org/abs/2611.01234")
        self.assertEqual(papers[0]["pdf_url"], "https://arxiv.org/pdf/2611.01234")
        self.assertEqual(papers[0]["title"], "Memory-Augmented Planning in Autonomous Agents")
        self.assertEqual(papers[0]["authors"], ["Alice Zhang", "Bob Lin"])
        self.assertNotIn("<b>", papers[0]["summary"])

        rss_items = parse_rss_or_atom_xml(SAMPLE_RSS2, source_id="rss-tech", source_name="Tech Notes", limit=5)
        self.assertEqual(len(rss_items), 1)
        self.assertEqual(rss_items[0]["title"], "SQLite WAL Tips & Tricks")
        self.assertIn("Keep writes fast", rss_items[0]["summary"])
        self.assertTrue(rss_items[0]["fingerprint"].startswith("rss:"))

        atom_items = parse_rss_or_atom_xml(SAMPLE_ATOM, source_id="atom-blog", source_name="Research Blog", limit=5)
        self.assertEqual(len(atom_items), 1)
        self.assertEqual(atom_items[0]["url"], "https://blog.example.org/agent-benchmarks")
        self.assertEqual(atom_items[0]["authors"], ["Simon W."])

    def test_ssrf_blocks_private_loopback_and_dns_rebinding(self) -> None:
        from app.source_adapters import SourceFetchError, validate_public_url

        forbidden = [
            "http://127.0.0.1:8081/portal-api/health",
            "http://localhost:18789/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/internal",
            "http://192.168.1.1/rss.xml",
            "http://[::1]/feed",
            "file:///etc/passwd",
            "https://user:pass@example.org/feed.xml",
        ]
        for bad in forbidden:
            with self.assertRaises(SourceFetchError, msg=f"Expected SSRF block for {bad}"):
                validate_public_url(bad, resolve_dns=False)

        fake_private_dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
        with mock.patch("app.source_adapters.socket.getaddrinfo", return_value=fake_private_dns):
            with self.assertRaises(SourceFetchError):
                validate_public_url("https://rebind.example.org/feed.xml", resolve_dns=True)

        fake_public_dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with mock.patch("app.source_adapters.socket.getaddrinfo", return_value=fake_public_dns):
            ok = validate_public_url("https://example.org/feed.xml", resolve_dns=True)
            self.assertEqual(ok, "https://example.org/feed.xml")

    def test_two_user_isolation_and_two_phase_dedup(self) -> None:
        from app import source_adapters, source_fetcher

        bear_src = source_fetcher.upsert_source(
            "bear",
            {
                "id": "arxiv-agent-mem",
                "name": "arXiv Agent Memory",
                "adapter": "arxiv",
                "config": {"categories": ["cs.AI"], "keywords": ["agent memory"]},
            },
        )
        self.assertEqual(bear_src["id"], "arxiv-agent-mem")
        # 'her' must not see bear's sources
        self.assertEqual(source_fetcher.list_sources("her"), [])

        with mock.patch.object(source_adapters, "safe_http_get", return_value=SAMPLE_ARXIV_ATOM):
            # Dry-run fetch returns 2 new items without advancing watermark
            res1 = source_fetcher.fetch_sources("bear", source_ids=["arxiv-agent-mem"], only_new=True, dry_run=True)
            self.assertEqual(res1["new_count"], 2)
            self.assertFalse(res1["marked_seen"])

            res2 = source_fetcher.fetch_sources("bear", source_ids=["arxiv-agent-mem"], only_new=True, dry_run=True)
            self.assertEqual(res2["new_count"], 2)

            # Mark seen -> subsequent fetch yields 0 new items
            marked = source_fetcher.mark_items_seen("bear", "arxiv-agent-mem", res2["items"])
            self.assertEqual(marked, 2)

            res3 = source_fetcher.fetch_sources("bear", source_ids=["arxiv-agent-mem"], only_new=True, dry_run=True)
            self.assertEqual(res3["new_count"], 0)
            self.assertEqual(res3["total_fetched"], 2)

            # Same source created for 'her' has independent watermark (still 2 new)
            source_fetcher.upsert_source(
                "her",
                {
                    "id": "arxiv-agent-mem",
                    "name": "Her arXiv",
                    "adapter": "arxiv",
                    "config": {"categories": ["cs.AI"]},
                },
            )
            her_res = source_fetcher.fetch_sources("her", source_ids=["arxiv-agent-mem"], only_new=True, dry_run=False)
            self.assertEqual(her_res["new_count"], 2)
            self.assertEqual(her_res["marked_count"], 2)

    def test_user_and_agent_routes(self) -> None:
        from fastapi.testclient import TestClient
        from app import auth, db, main, source_adapters

        client = TestClient(main.app)
        with db.db_session() as conn:
            conn.execute("UPDATE users SET token_version = 1 WHERE id = 'bear'")
        client.cookies.set("portal_session", auth.create_session_token("bear", 1))

        # Create RSS source via user API
        r = client.post(
            "/portal-api/sources",
            json={
                "id": "tech-rss",
                "name": "Tech Notes",
                "adapter": "rss",
                "config": {"url": "https://example.org/rss.xml"},
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["source"]["id"], "tech-rss")

        # Reject private URL at creation time
        r_bad = client.post(
            "/portal-api/sources",
            json={
                "name": "Internal",
                "adapter": "rss",
                "config": {"url": "http://127.0.0.1:8081/secret"},
            },
        )
        self.assertEqual(r_bad.status_code, 400)

        with mock.patch.object(source_adapters, "safe_http_get", return_value=SAMPLE_RSS2):
            # Test saved source (does not mark seen)
            r_test = client.post("/portal-api/sources/tech-rss/test?limit=3")
            self.assertEqual(r_test.status_code, 200, r_test.text)
            self.assertEqual(r_test.json()["count"], 1)

            # Loopback Agent API fetch + mark-seen
            headers = {
                "Authorization": "Bearer test-source-gateway-token",
                "X-OpenClaw-Agent-Id": "main",
            }
            r_fetch = client.post(
                "/portal-api/agent/sources/fetch",
                headers=headers,
                json={"source_ids": ["tech-rss"], "only_new": True, "dry_run": True},
            )
            self.assertEqual(r_fetch.status_code, 200, r_fetch.text)
            items = r_fetch.json()["items"]
            self.assertEqual(len(items), 1)

            r_mark = client.post(
                "/portal-api/agent/sources/mark-seen",
                headers=headers,
                json={"source_id": "tech-rss", "items": items},
            )
            self.assertEqual(r_mark.status_code, 200, r_mark.text)
            self.assertEqual(r_mark.json()["marked_count"], 1)

            # Fetch again -> 0 new
            r_fetch2 = client.post(
                "/portal-api/agent/sources/fetch",
                headers=headers,
                json={"source_ids": ["tech-rss"], "only_new": True, "dry_run": True},
            )
            self.assertEqual(r_fetch2.json()["new_count"], 0)

        # Bad bearer token rejected
        r_unauth = client.get(
            "/portal-api/agent/sources",
            headers={"Authorization": "Bearer wrong-token", "X-OpenClaw-Agent-Id": "main"},
        )
        self.assertEqual(r_unauth.status_code, 401)

    def test_briefings_sources_integration_and_skip_if_empty(self) -> None:
        from fastapi.testclient import TestClient
        from app import (
            main,
            source_adapters,
            source_fetcher,
            workbench_briefings,
            workbench_briefings_collect,
        )

        orig_b_vault = workbench_briefings.VAULT_DIR
        orig_c_vault = workbench_briefings_collect.VAULT_DIR
        workbench_briefings.VAULT_DIR = source_fetcher.VAULT_DIR
        workbench_briefings_collect.VAULT_DIR = source_fetcher.VAULT_DIR
        try:
            source_fetcher.upsert_source(
                "bear",
                {
                    "id": "arxiv-mem",
                    "name": "arXiv Memory",
                    "adapter": "arxiv",
                    "config": {"categories": ["cs.AI"], "keywords": ["agent memory"]},
                },
            )
            stream, _ = workbench_briefings.upsert_briefing_stream(
                "bear",
                {
                    "id": "paper-daily",
                    "name": "论文日报",
                    "cadence": "daily",
                    "sections": [{"id": "sources", "enabled": True}],
                    "source_ids": ["arxiv-mem"],
                    "skip_if_empty": True,
                    "metrics_config": {
                        "max_count": 2,
                        "slots": [{"id": "src", "label": "论文上新", "source": "sources"}],
                    },
                },
            )
            cfg = workbench_briefings.load_briefings_config("bear")
            with mock.patch.object(source_adapters, "safe_http_get", return_value=SAMPLE_ARXIV_ATOM):
                collected = workbench_briefings_collect.collect_local_briefing_context("bear", stream, cfg["settings"])
                self.assertFalse(collected["should_skip"])
                self.assertEqual(collected["sources_new_count"], 2)
                self.assertEqual(collected["metrics"], [{"label": "论文上新", "value": "2 条上新"}])
                self.assertIn("Memory-Augmented Planning", collected["local_markdown"])

                # Publish via loopback notify API with mark_seen_items -> advances seen.db watermark
                client = TestClient(main.app)
                headers = {
                    "Authorization": "Bearer test-source-gateway-token",
                    "X-OpenClaw-Agent-Id": "main",
                }
                r_pub = client.post(
                    "/portal-api/notify/briefing",
                    headers=headers,
                    json={
                        "stream_id": "paper-daily",
                        "title": "论文日报测试期",
                        "content": "## 今日精选\n- 精读 2 篇记忆架构论文。",
                        "metrics": collected["metrics"],
                        "mark_seen_items": collected["fetched_source_items"],
                    },
                )
                self.assertEqual(r_pub.status_code, 200, r_pub.text)
                self.assertEqual(r_pub.json()["sources_marked_seen"], 2)

                # Next collect finds 0 new items -> skip_if_empty triggers 0-token skip!
                collected2 = workbench_briefings_collect.collect_local_briefing_context("bear", stream, cfg["settings"])
                self.assertTrue(collected2["should_skip"])
                self.assertEqual(collected2["sources_new_count"], 0)
        finally:
            workbench_briefings.VAULT_DIR = orig_b_vault
            workbench_briefings_collect.VAULT_DIR = orig_c_vault


if __name__ == "__main__":
    unittest.main()
