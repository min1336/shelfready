"""Unit tests for the deterministic core.

Run: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from shelfready import api, claims as claimlib, evidence, labels, rulepacks
from shelfready import nutrition as nut
from shelfready.models import Formulation, FormulationError, Product
from shelfready.solver import reformulate
from shelfready.taxonomy import (
    UnknownIngredient,
    allergens_present,
    emphasis_targets,
    market_allergen_names,
    resolve_ingredient_id,
    sulphite_level,
)
from shelfready.verify import verify


def build(ingredients, *, name="Test Bar", claims=None, moisture=0.0, serving=45.0, category="snack_bar", may_contain=None):
    return Formulation.from_dict(
        {
            "product": {
                "name": name,
                "brand": "Test Foods",
                "category": category,
                "serving_grams": serving,
                "claims": claims or [],
                "may_contain": may_contain or [],
            },
            "ingredients": ingredients,
            "process": {"moisture_loss_pct": moisture},
        }
    )


class ModelTests(unittest.TestCase):
    def test_finished_weight_uses_process_loss(self):
        f = build([{"id": "rolled_oats", "grams": 90}, {"id": "water", "grams": 10}], moisture=20)
        self.assertAlmostEqual(f.total_raw_g, 100.0)
        self.assertAlmostEqual(f.finished_g, 80.0)
        n = nut.compute(f)
        self.assertAlmostEqual(n.per_100g["protein_g"], 16.9 * 0.9 / 80 * 100, places=3)

    def test_unknown_ingredient_is_rejected(self):
        with self.assertRaises(UnknownIngredient):
            build([{"name": "unicorn tears", "grams": 10}])

    def test_synonyms_resolve(self):
        self.assertEqual(resolve_ingredient_id("wholegrain oats"), "rolled_oats")
        self.assertEqual(resolve_ingredient_id("unsalted butter"), "butter")
        self.assertEqual(resolve_ingredient_id("oat flakes"), "rolled_oats")

    def test_missing_product_name_is_rejected(self):
        with self.assertRaises(FormulationError):
            Formulation.from_dict({"product": {"brand": "X"}, "ingredients": [{"id": "salt", "grams": 1}]})

    def test_negative_grams_rejected(self):
        with self.assertRaises(FormulationError):
            build([{"id": "salt", "grams": -1}])

    def test_sorted_items_descending(self):
        f = build([{"id": "salt", "grams": 1}, {"id": "rolled_oats", "grams": 10}])
        self.assertEqual([i.ingredient_id for i in f.sorted_items()], ["rolled_oats", "salt"])


class NutritionTests(unittest.TestCase):
    def setUp(self):
        self.formulation = api.load_sample("cocoa-oat-bar")
        self.nutrition = nut.compute(self.formulation)

    def test_energy_is_calculated_from_macros(self):
        kcal = self.nutrition.per_100g["energy_kcal"]
        protein_kcal = self.nutrition.per_100g["protein_g"] * 4
        self.assertGreater(kcal, protein_kcal)
        self.assertLess(kcal, 600)

    def test_available_carb_excludes_fibre_and_polyols(self):
        p = self.nutrition.per_100g
        self.assertAlmostEqual(p["available_carb_g"], p["carbohydrate_total_g"] - p["fibre_g"] - p["polyols_g"], places=2)

    def test_salt_is_sodium_times_two_point_five(self):
        p = self.nutrition.per_100g
        self.assertAlmostEqual(p["salt_g"], p["sodium_mg"] * 2.5 / 1000, places=4)

    def test_us_calorie_ladder(self):
        self.assertEqual(nut._us_calories(4.9)[0], 0)
        self.assertEqual(nut._us_calories(5)[0], 5)
        self.assertEqual(nut._us_calories(51)[0], 50)  # above 50, nearest 10
        self.assertEqual(nut._us_calories(56)[0], 60)

    def test_us_sodium_ladder(self):
        self.assertEqual(nut._us_mineral_mg(4)[0], 0)
        self.assertEqual(nut._us_mineral_mg(142)[0], 140)
        self.assertEqual(nut._us_mineral_mg(146)[0], 150)

    def test_us_fat_ladder(self):
        self.assertEqual(nut._us_fat(0.4)[0], 0)
        self.assertEqual(nut._us_fat(1.24)[0], 1.0)
        self.assertEqual(nut._us_fat(4.7)[0], 4.5)
        self.assertEqual(nut._us_fat(6.4)[0], 6.0)

    def test_us_panel_is_per_serving_and_eu_per_100g(self):
        us = nut.panel(self.formulation, self.nutrition, "us")
        eu = nut.panel(self.formulation, self.nutrition, "eu")
        us_energy = next(r for r in us if r["key"] == "energy")
        eu_energy = next(r for r in eu if r["key"] == "energy")
        self.assertAlmostEqual(
            us_energy["display"], round(self.nutrition.per_100g["energy_kcal"] * self.formulation.product.serving_grams / 100 / 10) * 10, delta=10
        )
        self.assertEqual(eu_energy["basis"], "per_100g")
        self.assertIn("kJ", eu_energy["value"])
        self.assertIn("kcal", eu_energy["value"])

    def test_parse_quantities_handles_comma_and_units(self):
        parsed = nut.parse_quantities("1,653 kJ / 395 kcal")
        self.assertEqual(parsed["kj"][0], 1653)
        self.assertEqual(parsed["kcal"][0], 395)
        parsed = nut.parse_quantities("0,30 g")
        self.assertAlmostEqual(parsed["g"][0], 0.30)


class AllergenTests(unittest.TestCase):
    def test_oats_is_an_eu_allergen_but_not_a_us_one(self):
        f = build([{"id": "rolled_oats", "grams": 50}])
        self.assertIn("gluten_cereal", allergens_present(f, "eu"))
        self.assertNotIn("gluten_cereal", allergens_present(f, "us"))
        self.assertEqual(market_allergen_names(f, "us"), [])
        self.assertEqual(market_allergen_names(f, "eu"), ["cereals containing gluten (oats)"])

    def test_tree_nut_species_is_named(self):
        f = build([{"id": "almond_butter", "grams": 20}])
        self.assertIn("Almond", market_allergen_names(f, "us"))
        self.assertIn("nuts (almond)", market_allergen_names(f, "eu"))

    def test_sulphites_only_above_ten_mg_per_kg(self):
        low = build([{"id": "dried_apricot", "grams": 0.4}, {"id": "rolled_oats", "grams": 99.6}])
        high = build([{"id": "dried_apricot", "grams": 5}, {"id": "rolled_oats", "grams": 95}])
        self.assertLessEqual(sulphite_level(low), 10)
        self.assertNotIn("sulphites", allergens_present(low, "eu"))
        self.assertGreater(sulphite_level(high), 10)
        self.assertIn("sulphites", allergens_present(high, "eu"))

    def test_us_ignores_celery_and_mustard(self):
        f = build([{"id": "celery_powder", "grams": 2}, {"id": "mustard_powder", "grams": 1}, {"id": "water", "grams": 97}])
        self.assertEqual(market_allergen_names(f, "us"), [])
        eu = market_allergen_names(f, "eu")
        self.assertTrue(any("celery" in name for name in eu))
        self.assertTrue(any("mustard" in name for name in eu))

    def test_emphasis_terms(self):
        f = build([{"id": "whey_protein_isolate", "grams": 10}, {"id": "rolled_oats", "grams": 40}])
        pairs = dict(emphasis_targets(f, "eu"))
        self.assertEqual(pairs["whey_protein_isolate"], "(milk)")
        self.assertEqual(pairs["rolled_oats"], "oats")


class LabelTests(unittest.TestCase):
    def test_generated_labels_have_no_blocking_findings(self):
        for sample in api.list_samples():
            formulation = api.load_sample(sample["slug"])
            for market in rulepacks.markets():
                report = verify(formulation, market, labels.render_draft(formulation, market, claims=[]))
                blocking = [f for f in report["findings"] if f["severity"] in ("critical", "major")]
                self.assertEqual(blocking, [], f"{sample['slug']} / {market}: {[f['title'] for f in blocking]}")
                self.assertIn(report["verdict"], ("pass", "pass_with_notes", "needs_evidence"))

    def test_eu_list_emphasises_and_quids(self):
        formulation = api.load_sample("cocoa-oat-bar")
        text = labels.ingredient_text(formulation, "eu")
        self.assertIn("**oats**", text)
        self.assertIn("**(milk)**", text)
        self.assertIn("%", text)

    def test_us_list_is_plain_and_has_contains_statement(self):
        formulation = api.load_sample("cocoa-oat-bar")
        draft = labels.render_draft(formulation, "us")
        self.assertNotIn("**", draft["ingredients"])
        self.assertTrue(draft["allergen_statement"].startswith("Contains:"))
        self.assertIn("Milk", draft["allergen_statement"])
        self.assertIn("oz", draft["net_quantity"])

    def test_soup_contains_celery_in_eu_only(self):
        formulation = api.load_sample("smoky-lentil-soup")
        eu = labels.render_draft(formulation, "eu")["ingredients"]
        us = labels.render_draft(formulation, "us")["ingredients"]
        self.assertIn("**celery", eu.lower())
        self.assertNotIn("celery", str(labels.render_draft(formulation, "us")["allergen_statement"]).lower())
        self.assertIn("Fish", labels.render_draft(formulation, "us")["allergen_statement"])


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.formulation = api.load_sample("cocoa-oat-bar")
        self.draft = api.load_draft("cocoa-oat-bar-eu-from-llm")
        self.report = verify(self.formulation, "eu", self.draft)

    def test_flawed_draft_is_caught(self):
        ids = {f["id"].split(".", 1)[1] for f in self.report["findings"]}
        self.assertTrue("allergen_undeclared_milk" in ids or "allergen_not_emphasised_milk" in ids)
        self.assertIn("missing_quid", ids)
        self.assertIn("missing_business_name", ids)
        self.assertGreaterEqual(self.report["counts"]["critical"], 4)
        self.assertEqual(self.report["verdict"], "fail")

    def test_every_blocking_finding_has_a_citation_and_a_fix(self):
        for finding in self.report["findings"]:
            if finding["severity"] in ("critical", "major"):
                self.assertTrue(finding["basis"], finding["title"])
                self.assertTrue(finding["fix"], finding["title"])

    def test_contains_box_is_flagged_in_eu(self):
        draft = labels.render_draft(self.formulation, "eu")
        draft["ingredients"] = "Rolled oats, whey protein isolate (milk), almond butter (nuts), soy lecithin (soy)"
        draft["allergen_statement"] = None
        report = verify(self.formulation, "eu", draft)
        titles = [f["title"] for f in report["findings"]]
        self.assertTrue(any("not emphasised" in t or "Allergen" in t for t in titles))

    def test_net_quantity_mismatch(self):
        draft = labels.render_draft(self.formulation, "eu")
        draft["net_quantity"] = "60 g"
        report = verify(self.formulation, "eu", draft)
        self.assertTrue(any(f["id"].endswith("net_quantity_mismatch") for f in report["findings"]))

    def test_us_wrong_rounding_is_caught(self):
        draft = labels.render_draft(self.formulation, "us")
        row = next(r for r in draft["nutrition"]["rows"] if r["key"] == "protein")
        row["value"] = "15 g"
        report = verify(self.formulation, "us", draft)
        self.assertTrue(any(f["id"].endswith("nutrition_value_protein") for f in report["findings"]))

    def test_claim_thresholds_differ_by_market(self):
        eu = claimlib.evaluate(self.formulation, "eu", "High fibre")
        us = claimlib.evaluate(self.formulation, "us", "High fibre")
        self.assertEqual(eu["status"], "pass")
        self.assertEqual(us["status"], "fail")
        self.assertAlmostEqual(us["value"], self.formulation.product.serving_grams * 0 + 4.32, delta=0.2)

    def test_claim_replacement_is_strongest_lawful(self):
        best = claimlib.best_variant(self.formulation, "us", "High fibre")
        self.assertIsNotNone(best)
        self.assertEqual(best["text"].lower(), "good source of fiber")
        self.assertTrue(best["passes"])

    def test_gluten_free_needs_evidence(self):
        verdict = claimlib.evaluate(self.formulation, "eu", "Gluten free")
        self.assertEqual(verdict["status"], "needs_evidence")

    def test_gluten_free_passes_with_certificate(self):
        data = self.formulation.as_dict()
        data["evidence"] = {"gluten_free": {"ppm": 5, "certificate": "LOT-2026-12"}}
        formulation = Formulation.from_dict(data)
        draft = labels.render_draft(formulation, "eu")
        report = verify(formulation, "eu", draft)
        self.assertFalse(any(f["id"].endswith("claim_unverified") for f in report["findings"]))

    def test_unsupported_claim_is_flagged(self):
        draft = labels.render_draft(self.formulation, "eu")
        draft["claims"] = ["Natural", "Superfood"]
        report = verify(self.formulation, "eu", draft)
        self.assertEqual(sum(1 for f in report["findings"] if f["id"].endswith("claim_unsupported")), 2)

    def test_ingredient_order_is_checked(self):
        draft = labels.render_draft(self.formulation, "eu")
        parts = draft["ingredients"].split(", ")
        parts[0], parts[1] = parts[1], parts[0]
        draft["ingredients"] = ", ".join(parts)
        report = verify(self.formulation, "eu", draft)
        self.assertTrue(any(f["id"].endswith("ingredient_order") for f in report["findings"]))

    def test_missing_ingredient_is_critical(self):
        draft = labels.render_draft(self.formulation, "eu")
        draft["ingredients"] = draft["ingredients"].replace("Salt, ", "").replace(", Salt", "")
        report = verify(self.formulation, "eu", draft)
        self.assertTrue(any(f["id"].endswith("undisclosed_ingredient") for f in report["findings"]))


class SolverTests(unittest.TestCase):
    def test_finds_milk_free_recipe_that_keeps_claims(self):
        formulation = api.load_sample("cocoa-oat-bar")
        result = reformulate(
            formulation,
            {"markets": ["us", "eu", "uk"], "keep_claims": ["High fibre", "Source of protein"], "remove_allergens": ["milk"]},
        )
        self.assertTrue(result["candidates"])
        best = result["candidates"][0]
        changed = Formulation.from_dict(best["formulation"])
        self.assertNotIn("milk", allergens_present(changed, "eu"))
        self.assertGreater(best["metrics"]["score"], result["baseline"]["metrics"]["score"])
        self.assertTrue(all(v["verdict"].startswith("pass") for v in best["metrics"]["verdicts"].values()))

    def test_candidates_are_stable(self):
        formulation = api.load_sample("cocoa-oat-bar")
        goals = {"markets": ["eu"], "keep_claims": ["High fibre"], "remove_allergens": ["milk"], "max_steps": 2}
        first = reformulate(formulation, goals)["candidates"]
        second = reformulate(formulation, goals)["candidates"]
        self.assertTrue(first)
        self.assertEqual([c["summary"] for c in first], [c["summary"] for c in second])


class EvidenceTests(unittest.TestCase):
    def test_record_verifies_and_detects_tampering(self):
        formulation = api.load_sample("cocoa-oat-bar")
        report = api.check(formulation, ["us", "eu", "uk"])
        record = api.record(formulation, report, [{"tool": "verify_labels", "args": {"markets": ["us"]}, "result": report["summary"]}])
        self.assertTrue(api.verify_record(record)["valid"])
        record["verdicts"]["us"]["verdict"] = "pass"
        self.assertFalse(api.verify_record(record)["valid"])

    def test_chain_links(self):
        formulation = api.load_sample("cocoa-oat-bar")
        report = api.check(formulation, ["eu"])
        trace = [{"tool": "a", "args": {"n": 1}, "result": {}}, {"tool": "b", "args": {"n": 2}, "result": {}}]
        record = api.record(formulation, report, trace)
        self.assertEqual(record["tool_chain"][0]["prev_sha256"], "0" * 64)
        self.assertEqual(record["tool_chain"][1]["prev_sha256"], record["tool_chain"][0]["entry_sha256"])


class SurfaceTests(unittest.TestCase):
    def test_mcp_handshake(self):
        from shelfready import mcp_server

        init = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "shelfready")
        listed = mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in listed["result"]["tools"]}
        self.assertIn("verify_labels", names)
        self.assertIn("reformulate", names)
        called = mcp_server.handle(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "verify_labels", "arguments": {"sample": "cocoa-oat-bar", "markets": ["us"]}},
            }
        )
        payload = json.loads(called["result"]["content"][0]["text"])
        self.assertIn("us", payload["summary"]["verdicts"])

    def test_broker_offline_degrades_cleanly(self):
        import os

        os.environ["SHELFREADY_OFFLINE"] = "1"
        try:
            result = api.discover("OCR a scanned document")
            self.assertFalse(result["ok"])
            self.assertEqual(result["decision"]["use"], "builtin")
        finally:
            os.environ.pop("SHELFREADY_OFFLINE", None)

    def test_web_page_renders(self):
        from shelfready.web import render_page

        page = render_page("/?sample=cocoa-oat-bar&market=eu")
        self.assertIn("ShelfReady", page)
        self.assertIn("NEEDS_EVIDENCE", page.replace("needs evidence", "NEEDS_EVIDENCE").upper())
        self.assertIn("Ingredients", page)

    def test_diff_rows(self):
        formulation = api.load_sample("cocoa-oat-bar")
        diff = api.diff(formulation)
        features = [row["feature"] for row in diff["rows"]]
        self.assertIn("Nutrition basis", features)
        self.assertIn("Salt vs sodium", features)
        self.assertTrue(any("Claim:" in f for f in features))

    def test_rulepacks_are_versioned(self):
        for market in rulepacks.markets():
            described = rulepacks.describe(market)
            self.assertEqual(len(described["sha256"]), 64)
            self.assertTrue(described["claims"])


class BrokerProbeTests(unittest.TestCase):
    """The discovery probe is real HTTP; test it against a local MCP-shaped server."""

    def _serve(self, status: int, body: dict):
        import json as _json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("content-length") or 0)
                self.rfile.read(length)
                payload = _json.dumps(body).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}/mcp"

    def test_probe_success_reads_server_info(self):
        from shelfready.broker import probe

        url = self._serve(200, {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-06-18", "serverInfo": {"name": "demo"}, "capabilities": {"tools": {}}}})
        result = probe(url, timeout=3)
        self.assertTrue(result["ok"])
        self.assertEqual(result["server"], "demo")
        self.assertEqual(result["protocol"], "2025-06-18")

    def test_probe_reports_401_as_needs_auth(self):
        from shelfready.broker import probe

        url = self._serve(401, {"error": "invalid_token", "error_description": "Pass a token"})
        result = probe(url, timeout=3)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 401)
        self.assertIn("token", result["error"])


class AgentTests(unittest.TestCase):
    def test_agent_records_a_chain_and_reaches_a_clean_state(self):
        from shelfready import agent

        formulation = api.load_sample("cocoa-oat-bar")
        result = agent.run(formulation, {"keep_claims": ["High fibre", "Source of protein"], "remove_allergens": ["milk"]})
        record = result["record"]
        self.assertGreaterEqual(len(record["tool_chain"]), 4)
        self.assertTrue(api.verify_record(record)["valid"])
        self.assertEqual(record["tool_chain"][0]["prev_sha256"], "0" * 64)
        verdicts = {m: v["verdict"] for m, v in result["final_report"]["markets"].items()}
        self.assertTrue(all(v.startswith("pass") for v in verdicts.values()), verdicts)
        self.assertNotIn("milk", result["final_formulation"]["ingredients"][0]["id"])

    def test_agent_without_a_goal_adapts_claims(self):
        from shelfready import agent

        result = agent.run(api.load_sample("cocoa-oat-bar"), {})
        self.assertIn("High fibre", result["claims_plan"]["us"])
        for market in ("us", "eu", "uk"):
            self.assertNotIn("Gluten free", result["claims_plan"][market])


if __name__ == "__main__":
    unittest.main()
