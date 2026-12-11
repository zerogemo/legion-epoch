import unittest
import tempfile
from pathlib import Path
import epoch_core as e

class EpochCoreTests(unittest.TestCase):
    def test_config_is_valid(self):
        cfg = e.read_config()
        self.assertEqual(cfg["schema"], "legion-epoch-ecosystem/0.1")
        self.assertGreaterEqual(len(cfg["entities"]), 1)
        self.assertTrue(all(item.get("id") and item.get("kind") in {"agent", "service", "platform"}
                            for item in cfg["entities"]))

    def test_graph_detects_uncovered_capabilities(self):
        config = {"policy":{"overlap_threshold":0.8}, "strategic_capabilities":[
            {"id":"quality_measurement","priority":"high"}]}
        snap = {"entities":[{"id":"agent-a","kind":"agent","capabilities":["task_execution"]}]}
        graph = e.build_graph(snap,config)
        self.assertEqual(graph["strategic_capabilities"][0]["coverage"],"uncovered")

    def test_unobserved_agent_is_not_counted_as_available_provider(self):
        config = {"policy":{"overlap_threshold":0.8}, "strategic_capabilities":[
            {"id":"agent_coordination","priority":"high","accepts":["agent_coordination"],"require_all":True}]}
        snap = {"entities":[{"id":"orchestrator","kind":"agent","runtime":"UNOBSERVED",
            "presence":"present","capabilities":["agent_coordination"]}]}
        graph = e.build_graph(snap,config)
        cap = graph["strategic_capabilities"][0]
        self.assertEqual(cap["coverage"],"partial")
        self.assertEqual(cap["providers"],[])
        self.assertEqual(cap["declared_providers"],["orchestrator"])
        self.assertEqual(cap["unobserved_capabilities"],["agent_coordination"])

    def test_plan_does_not_mutate_production(self):
        config = {"policy":{"restart_warning":5}}
        snap = {"systemd":{"system":{"units":[{"unit":"bad.service","active_state":"failed","restarts":0}]},
                           "user":{"units":[]}},
                "entities":[{"id":"x","kind":"agent","runtime":"UNKNOWN","presence":"present"}]}
        graph = {"strategic_capabilities":[],"overlap_candidates":[]}
        plan = e.make_plan(snap,graph,config)
        self.assertEqual(plan["actions"][0]["type"],"REPAIR_REVIEW")
        self.assertFalse(plan["actions"][0]["automatic"])
        self.assertIn("restart",plan["forbidden_automatic_actions"])

    def test_event_chain_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/"test.sqlite"
            conn = e.init_db(db)
            e.append_event(conn,"test","one",{"v":1})
            e.append_event(conn,"test","two",{"v":2})
            conn.close()
            self.assertTrue(e.verify_ledger(db)["valid"])
            conn = e.sqlite3.connect(db)
            conn.execute("DROP TRIGGER events_no_update")
            conn.execute("UPDATE events SET subject='changed' WHERE seq=1")
            conn.commit(); conn.close()
            self.assertFalse(e.verify_ledger(db)["valid"])

    def test_ledger_verification_cache_invalidates_after_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "cache.sqlite"
            conn = e.init_db(db)
            e.append_event(conn, "test", "one", {"v": 1})
            conn.commit()
            e._verify_ledger_cached.cache_clear()
            first = e.verify_ledger(db)
            second = e.verify_ledger(db)
            self.assertEqual(first, second)
            self.assertEqual(e._verify_ledger_cached.cache_info().hits, 1)
            e.append_event(conn, "test", "two", {"v": 2})
            conn.commit()
            updated = e.verify_ledger(db)
            self.assertTrue(updated["valid"])
            self.assertEqual(updated["events"], 2)
            self.assertEqual(e._verify_ledger_cached.cache_info().misses, 2)
            conn.close()
            e._verify_ledger_cached.cache_clear()

    def test_missing_telemetry_never_claims_quality(self):
        config={"policy":{"restart_warning":5}}
        snap={"systemd":{"system":{"state":"unavailable","units":[]},"user":{"state":"unavailable","units":[]}},
              "entities":[{"id":"agent-a","kind":"agent","runtime":"UNKNOWN","capabilities":[]}]}
        graph={"strategic_capabilities":[],"overlap_candidates":[]}
        plan=e.make_plan(snap,graph,config)
        self.assertEqual(plan["evidence_gaps"]["quality"],"unknown")
        self.assertEqual(plan["evidence_gaps"]["unit_economics"],"unknown")

if __name__ == "__main__":
    unittest.main()
