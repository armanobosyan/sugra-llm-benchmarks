"""Tests for the validator and the payload build. Run: python -m unittest -v"""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.benchdb import build, compact, validate  # noqa: E402

DATA = ROOT / "data" / "database.json"


def fixture() -> dict:
    """A minimal valid database with the shapes the contract cares about."""
    return {
        "schema_version": "1.0.0",
        "data_version": "2026101401",
        "as_of": "2026-10-14",
        "default_publication_id": "publication-a",
        "comparison_policy": {"score_selection": "preserve every reported observation"},
        "categories": [{"id": "agentic-coding", "name_en": "Agentic coding", "order": 1, "description_en": "Changing real programs."}],
        "families": [{"id": "frontiercode", "name": "FrontierCode", "category_id": "agentic-coding", "tags": [], "about": {"maintainer": "Cognition", "url": "https://example.org/frontiercode", "what_it_tests": "Real repository tasks.", "introduced": "2026", "status": "checked", "evidence_url": None, "notes": None}}],
        "benchmarks": [
            {
                "id": "frontiercode-v1-1--percent",
                "family_id": "frontiercode",
                "category_id": "agentic-coding",
                "name": "FrontierCode v1.1",
                "version": "1.1",
                "version_label": "FrontierCode v1.1",
                "metric_label": "FrontierCode v1.1",
                "unit": "percent",
                "higher_is_better": True,
                "definition_status": "source_label_preserved",
                "cross_publication_equivalence": "not_established",
                "unit_denominator": None,
            },
            {
                "id": "cost-per-task--usd",
                "family_id": "frontiercode",
                "category_id": "agentic-coding",
                "name": "Cost per task",
                "version": None,
                "version_label": "Cost per task",
                "metric_label": "Average cost per task",
                "unit": "usd",
                "higher_is_better": False,
                "definition_status": "source_label_preserved",
                "cross_publication_equivalence": "not_established",
                "unit_denominator": "task",
            },
        ],
        "models": [
            {"id": "model-x", "name": "Model X", "developer": "Vendor A", "identity_scope": "named model", "release_date": None},
            {"id": "model-y-reported-as-x", "name": "Model Y (reported as Model X)", "developer": "Vendor A", "identity_scope": "named model", "release_date": None},
        ],
        "publications": [
            {
                "id": "publication-a",
                "name": "Model X launch",
                "publisher": "Vendor A",
                "url": "https://example.com/model-x",
                "source_id": "publication-a",
                "published_at": None,
                "checked_on": "2026-10-14",
                "kind": "official_release_comparison",
                "comparison_scope": "publisher_comparison",
                "methodology_url": None,
                "coverage": "Only the transcribed rows.",
            }
        ],
        "observations": [obs("obs-00000000000000000001", 46.2, "max"), obs("obs-00000000000000000002", 52.1, "xhigh")],
        "change_log": [{"at": "2026-10-14", "reviewer": "test", "reason": "seed", "added_observations": 2}],
        "research_catalog": {"policy": "never exported", "benchmark_registry": [{"name": "Imported label kept as reported"}]},
    }


def obs(oid: str, value: float, effort: str | None, **over) -> dict:
    row = {
        "id": oid,
        "benchmark_id": "frontiercode-v1-1--percent",
        "model_id": "model-x",
        "publication_id": "publication-a",
        "value": value,
        "unit": "percent",
        "unit_denominator": None,
        "conditions": {
            "model_label_as_published": "Model X",
            "benchmark_label_as_published": "FrontierCode v1.1",
            "setup_as_reported": "as printed",
            "model_setup_as_reported": "as printed",
            "reasoning_effort": effort,
            "harness": None,
            "tools": None,
            "fallback_policy": None,
            "attempt_budget": None,
            "context_tokens": None,
            "dataset_revision": None,
            "protocol_equivalence": "not_established",
        },
        "source_url": "https://example.com/model-x",
        "source_locator": "Table 1",
        "methodology_url": None,
        "checked_on": "2026-10-14",
        "evidence_type": "official_publication_checked",
        "review_status": "source_checked",
        "status": "active",
        "comparison_scope": "publisher_comparison",
        "supersedes": None,
    }
    row.update(over)
    return row


class ValidateFixture(unittest.TestCase):
    def test_fixture_is_valid(self):
        self.assertEqual(validate.validate(fixture()), [])

    def test_two_efforts_are_two_rows(self):
        db = fixture()
        self.assertEqual(validate.validate(db), [])
        values = sorted(o["value"] for o in db["observations"])
        self.assertEqual(values, [46.2, 52.1])

    def test_same_conditions_twice_is_refused(self):
        db = fixture()
        db["observations"][1]["conditions"]["reasoning_effort"] = "max"
        problems = validate.validate(db)
        self.assertTrue(any("identical conditions" in p for p in problems), problems)

    def test_second_configuration_in_the_same_cell_is_a_row(self):
        db = fixture()
        db["observations"][1]["conditions"]["reasoning_effort"] = "max"
        db["observations"][1]["conditions"]["model_setup_as_reported"] = 'second value printed in the same cell as "60.9% (Mythos 5.1)"'
        self.assertEqual(validate.validate(db), [])

    def test_same_values_under_two_labels_is_refused(self):
        db = fixture()
        db["benchmarks"].append({**db["benchmarks"][0], "id": "frontiercode-v1-1-main--percent", "name": "FrontierCode v1.1 (main)"})
        db["observations"] += [
            obs("obs-00000000000000000003", 46.2, "max", benchmark_id="frontiercode-v1-1-main--percent"),
            obs("obs-00000000000000000004", 30.0, None, model_id="model-y-reported-as-x"),
            obs("obs-00000000000000000005", 30.0, None, model_id="model-y-reported-as-x", benchmark_id="frontiercode-v1-1-main--percent"),
        ]
        problems = validate.validate(db)
        self.assertTrue(any("one test under two labels" in p for p in problems), problems)

    def test_different_values_under_two_labels_are_two_definitions(self):
        db = fixture()
        db["benchmarks"].append({**db["benchmarks"][0], "id": "frontiercode-v1-1-main--percent", "name": "FrontierCode v1.1 (main)"})
        db["observations"] += [
            obs("obs-00000000000000000003", 41.0, "max", benchmark_id="frontiercode-v1-1-main--percent"),
            obs("obs-00000000000000000004", 30.0, None, model_id="model-y-reported-as-x"),
            obs("obs-00000000000000000005", 30.0, None, model_id="model-y-reported-as-x", benchmark_id="frontiercode-v1-1-main--percent"),
        ]
        self.assertEqual(validate.validate(db), [])

    def test_unit_must_match_benchmark(self):
        db = fixture()
        db["observations"][0]["unit"] = "score"
        problems = validate.validate(db)
        self.assertTrue(any("differs from benchmark unit" in p for p in problems), problems)

    def test_percent_range(self):
        db = fixture()
        db["observations"][0]["value"] = 101
        self.assertTrue(any("percent out of range" in p for p in validate.validate(db)))

    def test_elo_is_a_positive_number(self):
        db = fixture()
        db["benchmarks"][0]["unit"] = "elo"
        db["benchmarks"][0]["id"] = "arena--elo"
        for o in db["observations"]:
            o["benchmark_id"] = "arena--elo"
            o["unit"] = "elo"
        db["observations"][0]["value"] = 1747.8
        db["observations"][1]["value"] = 0
        problems = validate.validate(db)
        self.assertEqual(len([p for p in problems if "elo must be" in p]), 1, problems)

    def test_usd_needs_denominator(self):
        db = fixture()
        db["benchmarks"][1]["unit_denominator"] = None
        self.assertTrue(any("usd needs a unit_denominator" in p for p in validate.validate(db)))

    def test_unknown_references_are_named(self):
        db = fixture()
        db["observations"][0]["model_id"] = "ghost"
        db["observations"][0]["publication_id"] = "nowhere"
        problems = validate.validate(db)
        self.assertTrue(any("unknown model_id 'ghost'" in p for p in problems), problems)
        self.assertTrue(any("unknown publication_id 'nowhere'" in p for p in problems), problems)

    def test_reported_as_identity_says_so_in_its_name(self):
        db = fixture()
        db["models"][1]["name"] = "Model Y"
        self.assertTrue(any("reported as" in p for p in validate.validate(db)))

    def test_used_family_needs_an_about_block(self):
        db = fixture()
        del db["families"][0]["about"]
        self.assertTrue(any("about block" in p for p in validate.validate(db)))

    def test_pending_about_passes_without_text(self):
        db = fixture()
        db["families"][0]["about"] = {"status": "pending"}
        self.assertEqual(validate.validate(db), [])

    def test_checked_about_needs_text_and_https(self):
        db = fixture()
        db["families"][0]["about"]["what_it_tests"] = ""
        self.assertTrue(any("what_it_tests" in p for p in validate.validate(db)))
        db = fixture()
        db["families"][0]["about"]["url"] = "http://example.org"
        self.assertTrue(any("must be https" in p for p in validate.validate(db)))

    def test_category_needs_an_english_description(self):
        db = fixture()
        del db["categories"][0]["description_en"]
        self.assertTrue(any("description_en" in p for p in validate.validate(db)))

    def test_em_dash_in_the_score_file_is_refused(self):
        db = fixture()
        self.assertEqual(validate.validate(db), [])
        db["observations"][0]["source_locator"] = "Table 1 — row 2"
        self.assertTrue(any("em dash" in p for p in validate.validate(db)))
        db = fixture()
        db["research_catalog"]["policy"] = "never — exported"
        self.assertTrue(any("em dash" in p for p in validate.validate(db)))

    def test_supersedes_must_resolve(self):
        db = fixture()
        db["observations"][0]["supersedes"] = "obs-ffffffffffffffffffff"
        self.assertTrue(any("supersedes unknown id" in p for p in validate.validate(db)))

    def test_change_log_newer_than_as_of(self):
        db = fixture()
        db["change_log"].append({"at": "2026-11-01", "reviewer": "t", "reason": "r"})
        self.assertTrue(any("newer than as_of" in p for p in validate.validate(db)))

    def test_prices_are_optional_on_a_1_0_database(self):
        self.assertEqual(validate.validate(fixture()), [])

    def test_price_publisher_must_be_the_model_developer(self):
        db = fixture()
        db["publications"].append(
            {
                "id": "publication-prices",
                "name": "Vendor A prices",
                "publisher": "Vendor B",
                "url": "https://example.com/prices",
                "source_id": "publication-prices",
                "published_at": None,
                "checked_on": "2026-10-15",
                "kind": "official_price_list",
                "comparison_scope": "price_list",
                "methodology_url": None,
                "coverage": "The token table only.",
            }
        )
        db["prices"] = [
            {
                "id": "price-model-x-input-standard-any-list",
                "model_id": "model-x",
                "publication_id": "publication-prices",
                "component": "input",
                "value": 2,
                "unit": "usd_per_million_tokens",
                "schedule": "standard",
                "context_band": "any",
                "context_threshold_tokens": None,
                "modality": "text",
                "region": None,
                "meter": None,
                "offer": "list",
                "valid_from": None,
                "valid_until": None,
                "checked_on": "2026-10-15",
                "source_url": "https://example.com/prices",
                "source_locator": "Standard table",
                "status": "active",
                "note": None,
            }
        ]
        problems = validate.validate(db)
        self.assertTrue(any("not the model developer" in p for p in problems), problems)
        db["publications"][-1]["publisher"] = "Vendor A"
        self.assertEqual(validate.validate(db), [])

    def test_observation_cannot_hang_on_a_price_list(self):
        db = fixture()
        db["publications"].append(
            {
                "id": "publication-prices",
                "name": "Vendor A prices",
                "publisher": "Vendor A",
                "url": "https://example.com/prices",
                "source_id": "publication-prices",
                "published_at": None,
                "checked_on": "2026-10-15",
                "kind": "official_price_list",
                "comparison_scope": "price_list",
                "methodology_url": None,
                "coverage": "The token table only.",
            }
        )
        db["observations"][0]["publication_id"] = "publication-prices"
        self.assertTrue(any("cannot hang on a price list" in p for p in validate.validate(db)))

    def _independent(self, db: dict) -> dict:
        db["publications"].append(
            {
                "id": "publication-evaluator",
                "name": "Evaluator leaderboard",
                "publisher": "Evaluator",
                "url": "https://example.org/board",
                "source_id": "publication-evaluator",
                "published_at": None,
                "checked_on": "2026-10-27",
                "kind": "independent_leaderboard",
                "comparison_scope": "independent_measurement",
                "methodology_url": None,
                "coverage": "The cost column only.",
            }
        )
        row = obs(
            "obs-00000000000000000009", 6.0, None,
            benchmark_id="cost-per-task--usd", unit="usd", unit_denominator="task",
            publication_id="publication-evaluator",
            evidence_type="independent_publication_checked", comparison_scope="independent_measurement",
        )
        db["observations"].append(row)
        return row

    def test_independent_leaderboard_carries_a_cost_per_task(self):
        db = fixture()
        self._independent(db)
        db["benchmarks"][1]["display_group"] = "price"
        self.assertEqual(validate.validate(db), [])

    def test_independent_leaderboard_scores_a_test_a_publisher_printed(self):
        db = fixture()
        row = self._independent(db)
        row.update(benchmark_id="frontiercode-v1-1--percent", unit="percent", unit_denominator=None, value=50.0)
        self.assertEqual(validate.validate(db), [])

    def test_independent_leaderboard_refuses_a_test_no_publisher_printed(self):
        db = fixture()
        db["benchmarks"].append(dict(
            db["benchmarks"][0], id="frontiercode-v2--percent", name="FrontierCode v2", version="2",
            version_label="FrontierCode v2", metric_label="FrontierCode v2",
        ))
        row = self._independent(db)
        row.update(benchmark_id="frontiercode-v2--percent", unit="percent", unit_denominator=None, value=50.0)
        self.assertTrue(any("scores only a test a publisher's own page also printed" in p for p in validate.validate(db)))

    def test_independent_score_needs_an_active_publisher_row(self):
        db = fixture()
        row = self._independent(db)
        row.update(benchmark_id="frontiercode-v1-1--percent", unit="percent", unit_denominator=None, value=50.0)
        for o in db["observations"][:2]:
            o["status"] = "withdrawn"
        self.assertTrue(any("scores only a test a publisher's own page also printed" in p for p in validate.validate(db)))

    def test_independent_row_needs_its_own_evidence_type(self):
        db = fixture()
        row = self._independent(db)
        row.update(evidence_type="official_publication_checked", comparison_scope="publisher_comparison")
        self.assertTrue(any("must be independent_publication_checked" in p for p in validate.validate(db)))
        db = fixture()
        db["observations"][0].update(evidence_type="independent_publication_checked", comparison_scope="independent_measurement")
        self.assertTrue(any("must be official_publication_checked" in p for p in validate.validate(db)))

    def test_display_group_price_is_only_for_a_cost_per_task(self):
        db = fixture()
        db["benchmarks"][0]["display_group"] = "price"
        self.assertTrue(any("only for a usd cost per task" in p for p in validate.validate(db)))
        db = fixture()
        db["benchmarks"][1]["display_group"] = "top"
        self.assertTrue(any("display_group 'top'" in p for p in validate.validate(db)))

    def test_duplicate_active_price_is_refused(self):
        db = fixture()
        db["publications"].append(
            {
                "id": "publication-prices",
                "name": "Vendor A prices",
                "publisher": "Vendor A",
                "url": "https://example.com/prices",
                "source_id": "publication-prices",
                "published_at": None,
                "checked_on": "2026-10-15",
                "kind": "official_price_list",
                "comparison_scope": "price_list",
                "methodology_url": None,
                "coverage": "The token table only.",
            }
        )
        row = {
            "id": "price-model-x-input-standard-any-list",
            "model_id": "model-x",
            "publication_id": "publication-prices",
            "component": "input",
            "value": 2,
            "unit": "usd_per_million_tokens",
            "schedule": "standard",
            "context_band": "any",
            "context_threshold_tokens": None,
            "modality": "text",
            "region": None,
            "meter": None,
            "offer": "list",
            "valid_from": None,
            "valid_until": None,
            "checked_on": "2026-10-15",
            "source_url": "https://example.com/prices",
            "source_locator": "Standard table",
            "status": "active",
            "note": None,
        }
        other = dict(row)
        other["id"] = "price-model-x-input-standard-any-list-again"
        other["value"] = 3
        db["prices"] = [row, other]
        self.assertTrue(any("duplicate active price" in p for p in validate.validate(db)))


def fact(value, **over) -> dict:
    row = {"value": value, "as_printed": str(value), "source_url": "https://example.com/model-x", "source_locator": "Model card", "checked_on": "2026-10-14"}
    row.update(over)
    return row


class ModelFacts(unittest.TestCase):
    def with_facts(self, **facts) -> dict:
        db = fixture()
        db["schema_version"] = "1.2.0"
        db["prices"] = []
        db["models"][0]["facts"] = facts
        return db

    def problems(self, **facts) -> list[str]:
        return validate.validate(self.with_facts(**facts))

    def test_a_full_facts_object_is_valid(self):
        self.assertEqual(
            self.problems(
                context_window_tokens=fact(1048576, as_printed="1,048,576"),
                max_output_tokens=fact(65536),
                input_modalities=fact(["text", "image", "audio", "video", "pdf"]),
                output_modalities=fact(["text"]),
                weights=fact("open"),
                license=fact("Apache 2.0"),
            ),
            [],
        )

    def test_an_unprinted_fact_is_null(self):
        self.assertEqual(self.problems(context_window_tokens=None, weights=fact("closed")), [])

    def test_facts_need_schema_1_2(self):
        db = self.with_facts(weights=fact("closed"))
        db["schema_version"] = "1.1.0"
        self.assertTrue(any("facts need schema 1.2.0" in p for p in validate.validate(db)))

    def test_every_fact_needs_its_page_and_date(self):
        found = self.problems(weights=fact("closed", source_url="http://example.com"), max_output_tokens=fact(8192, checked_on="2026-10-15"))
        self.assertTrue(any("weights: source_url must be https" in p for p in found))
        self.assertTrue(any("max_output_tokens: checked_on is after as_of" in p for p in found))
        found = self.problems(weights=fact("closed", as_printed=""))
        self.assertTrue(any("weights: missing as_printed" in p for p in found))

    def test_token_counts_are_positive_whole_numbers(self):
        for bad in (0, -1, 1.5, "1M", True):
            found = self.problems(context_window_tokens=fact(bad))
            self.assertTrue(any("positive whole number" in p for p in found), bad)

    def test_modalities_come_from_the_list(self):
        for bad in ([], ["text", "text"], ["text", "smell"], "text"):
            found = self.problems(input_modalities=fact(bad))
            self.assertTrue(any("input_modalities: value must be a list" in p for p in found), bad)

    def test_weights_are_open_or_closed(self):
        self.assertTrue(any("weights: value must be one of" in p for p in self.problems(weights=fact("partly"))))

    def test_only_open_weights_carry_a_licence(self):
        self.assertTrue(any("only open weights carry a licence" in p for p in self.problems(weights=fact("closed"), license=fact("MIT"))))
        self.assertTrue(any("only open weights carry a licence" in p for p in self.problems(license=fact("MIT"))))

    def test_a_licence_is_a_name_not_a_repo_id(self):
        for slug in ("apache-2.0", "glm-5.3", "qwen3.8-max"):
            self.assertTrue(any("not a licence name" in p for p in self.problems(weights=fact("open"), license=fact(slug))), slug)
        for name in ("MIT", "Apache 2.0", "Kimi K3 License"):
            self.assertEqual(self.problems(weights=fact("open"), license=fact(name)), [], name)

    def test_unknown_facts_and_keys_are_refused(self):
        found = self.problems(speed=fact(90), weights=fact("closed", rank=1))
        self.assertTrue(any("unknown fact 'speed'" in p for p in found))
        self.assertTrue(any("weights: unknown key 'rank'" in p for p in found))

    def test_payload_keeps_the_facts_and_drops_null_ones(self):
        db = self.with_facts(context_window_tokens=None, weights=fact("closed"))
        payload = build.build_payload(db, "0" * 64)
        model = next(m for m in payload["models"] if m["id"] == "model-x")
        self.assertEqual(model["facts"], {"weights": fact("closed")})

    def sized(self, **facts) -> list[str]:
        db = self.with_facts(weights=fact("open"), **facts)
        db["schema_version"] = "1.3.0"
        return validate.validate(db)

    def test_size_and_memory_facts_are_valid(self):
        self.assertEqual(
            self.sized(
                total_parameters=fact(30.5, as_printed="30.5B in total"),
                active_parameters=fact(3.3, as_printed="3.3B activated"),
                runs_in_gpu_memory_gb=fact(24, as_printed="a single RTX 4090", notes="an RTX 4090 has 24 GB"),
                runs_in_memory_gb=fact(32, as_printed="a Mac with 32GB RAM"),
            ),
            [],
        )
        self.assertEqual(self.sized(total_parameters=fact(8), effective_parameters=fact(4.5)), [])

    def test_size_facts_need_schema_1_3(self):
        db = self.with_facts(weights=fact("open"), total_parameters=fact(8))
        self.assertTrue(any("size and memory facts need schema 1.3.0" in p for p in validate.validate(db)))

    def test_sizes_and_memory_are_positive_numbers(self):
        for bad in (0, -1, "30B", True):
            self.assertTrue(any("positive number of billions" in p for p in self.sized(total_parameters=fact(bad))), bad)
            self.assertTrue(any("positive number of gigabytes" in p for p in self.sized(runs_in_memory_gb=fact(bad))), bad)

    def test_active_and_effective_are_part_of_the_total(self):
        self.assertTrue(any("more than total_parameters" in p for p in self.sized(total_parameters=fact(8), active_parameters=fact(9))))
        self.assertTrue(any("more than total_parameters" in p for p in self.sized(total_parameters=fact(8), effective_parameters=fact(9))))
        self.assertTrue(any("needs total_parameters beside it" in p for p in self.sized(active_parameters=fact(3))))

    def test_only_open_weights_run_in_memory(self):
        for name, value in (("runs_in_gpu_memory_gb", 80), ("runs_on_phone", True)):
            db = self.with_facts(weights=fact("closed"), **{name: fact(value)})
            db["schema_version"] = "1.3.0"
            self.assertTrue(any("only open weights run in the reader's memory" in p for p in validate.validate(db)), name)

    def test_a_phone_statement_is_only_ever_true(self):
        self.assertEqual(self.sized(total_parameters=fact(5.1), runs_on_phone=fact(True, as_printed="mobile and edge devices (E2B, E4B)")), [])
        for bad in (False, 1, "yes"):
            self.assertTrue(any("value must be true" in p for p in self.sized(runs_on_phone=fact(bad))), bad)


def router_list() -> dict:
    return {
        "id": "publication-router-models",
        "name": "Router model list",
        "publisher": "Router",
        "url": "https://example.net/api/models",
        "source_id": "publication-router-models",
        "published_at": None,
        "checked_on": "2026-10-14",
        "kind": "router_price_list",
        "comparison_scope": "router_price",
        "methodology_url": None,
        "coverage": "Text prices of open-weight models only.",
    }


def router_price(component: str = "input", value: float = 0.22, **over) -> dict:
    row = {
        "id": f"router-price-model-x-{component}",
        "model_id": "model-x",
        "publication_id": "publication-router-models",
        "component": component,
        "value": value,
        "unit": "usd_per_million_tokens",
        "schedule": "standard",
        "context_band": "any",
        "context_threshold_tokens": None,
        "modality": "text",
        "region": None,
        "meter": None,
        "offer": "list",
        "valid_from": None,
        "valid_until": None,
        "checked_on": "2026-10-14",
        "source_url": "https://example.net/vendor/model-x",
        "source_locator": "models API, id vendor/model-x, pricing.prompt",
        "status": "active",
        "note": None,
    }
    row.update(over)
    return row


class RouterPrices(unittest.TestCase):
    def db(self, weights: str = "open", **over) -> dict:
        db = fixture()
        db["schema_version"] = "1.3.0"
        db["prices"] = []
        db["models"][0]["facts"] = {"weights": fact(weights)}
        db["publications"].append(router_list())
        db["router_prices"] = [router_price(**over)]
        return db

    def test_an_open_model_without_a_developer_price_takes_a_router_price(self):
        self.assertEqual(validate.validate(self.db()), [])

    def test_router_prices_need_schema_1_3(self):
        db = self.db()
        db["schema_version"] = "1.2.0"
        self.assertTrue(any("router_prices need schema 1.3.0" in p for p in validate.validate(db)))

    def test_only_open_weights_take_a_router_price(self):
        self.assertTrue(any("weights fact is open" in p for p in validate.validate(self.db(weights="closed"))))

    def test_the_developer_price_comes_first(self):
        db = self.db()
        db["publications"].append(dict(router_list(), id="publication-prices", publisher="Vendor A", kind="official_price_list", comparison_scope="price_list"))
        db["prices"] = [router_price(id="price-model-x-input", publication_id="publication-prices", value=0.3)]
        self.assertTrue(any("the developer prints a price for model-x" in p for p in validate.validate(db)))

    def test_a_router_price_is_a_plain_text_list_price(self):
        for key, bad in (("unit", "cny_per_million_tokens"), ("schedule", "batch"), ("offer", "promotional"), ("modality", "image"), ("region", "eu")):
            found = validate.validate(self.db(**{key: bad}))
            self.assertTrue(any(f"a router price has {key}" in p for p in found), key)
        self.assertTrue(any("free router listing" in p for p in validate.validate(self.db(value=0))))
        self.assertTrue(any("input, output or cached_input" in p for p in validate.validate(self.db(component="cache_write"))))

    def test_router_and_developer_lists_do_not_mix(self):
        db = self.db(id="router-price-x", publication_id="publication-a")
        self.assertTrue(any("is not a router_price_list" in p for p in validate.validate(db)))
        db = self.db(id="price-model-x-input")
        self.assertTrue(any("start with router-price-" in p for p in validate.validate(db)))
        db = self.db()
        db["observations"][0]["publication_id"] = "publication-router-models"
        self.assertTrue(any("cannot hang on a price list" in p for p in validate.validate(db)))

    def test_payload_keeps_router_prices_apart_and_round_trips(self):
        payload = build.build_payload(self.db(), "0" * 64)
        self.assertNotIn("prices", payload)
        self.assertEqual([r["id"] for r in payload["router_prices"]], ["router-price-model-x-input"])
        self.assertEqual(payload["counts"]["router_prices"], 1)
        self.assertEqual(compact.decode(compact.encode(payload)), payload)

    def test_a_published_router_price_may_not_vanish(self):
        previous = {"observations": [], "router_prices": [{"id": "router-price-gone"}]}
        found = build.no_loss_problems(previous, self.db())
        self.assertEqual(found, ["build: price router-price-gone was in the published payload and is gone from data"])


class BuildFixture(unittest.TestCase):
    def test_payload_drops_catalog_and_nulls(self):
        payload = build.build_payload(fixture(), "abc")
        self.assertNotIn("research_catalog", payload)
        row = payload["observations"][0]
        self.assertNotIn("supersedes", row)
        self.assertNotIn("harness", row["conditions"])
        self.assertEqual(row["conditions"]["reasoning_effort"], "max")
        self.assertEqual(payload["counts"]["observations"], 2)
        self.assertEqual(payload["source_sha256"], "abc")

    def test_payload_keeps_only_active_rows(self):
        db = fixture()
        db["observations"][1]["status"] = "withdrawn"
        payload = build.build_payload(db, "x")
        self.assertEqual([o["id"] for o in payload["observations"]], ["obs-00000000000000000001"])

    def test_render_is_deterministic(self):
        a = build.render(build.build_payload(fixture(), "x"))
        b = build.render(build.build_payload(copy.deepcopy(fixture()), "x"))
        self.assertEqual(a, b)
        self.assertTrue(a.endswith("\n"))

    def test_no_loss_against_previous_payload(self):
        db = fixture()
        previous = build.build_payload(db, "x")
        del db["observations"][1]
        problems = build.no_loss_problems(previous, db)
        self.assertEqual(len(problems), 1)
        self.assertIn("obs-00000000000000000002", problems[0])

    def test_withdrawn_row_is_not_a_loss(self):
        db = fixture()
        previous = build.build_payload(db, "x")
        db["observations"][1]["status"] = "withdrawn"
        self.assertEqual(build.no_loss_problems(previous, db), [])

    def test_check_detects_stale_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "database.json"
            out = Path(tmp) / "benchmarks.v1.json"
            data.write_text(json.dumps(fixture()), encoding="utf-8")
            self.assertEqual(build.main([str(data), str(out)]), 0)
            self.assertTrue((Path(tmp) / "benchmarks.v1.compact.json").exists())
            self.assertEqual(build.main(["--check", str(data), str(out)]), 0)
            db = fixture()
            db["data_version"] = "2026101501"
            data.write_text(json.dumps(db), encoding="utf-8")
            self.assertEqual(build.main(["--check", str(data), str(out)]), 1)

    def test_check_detects_stale_compact_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "database.json"
            out = Path(tmp) / "benchmarks.v1.json"
            data.write_text(json.dumps(fixture()), encoding="utf-8")
            self.assertEqual(build.main([str(data), str(out)]), 0)
            (Path(tmp) / "benchmarks.v1.compact.json").write_text("{}", encoding="utf-8")
            self.assertEqual(build.main(["--check", str(data), str(out)]), 1)


class CompactFixture(unittest.TestCase):
    def test_round_trip_is_exact(self):
        payload = build.build_payload(fixture(), "abc")
        small = compact.encode(payload)
        self.assertEqual(small["encoding"], "columns")
        self.assertEqual(compact.decode(small), payload)

    def test_strings_are_written_once_and_numbers_stay_numbers(self):
        payload = build.build_payload(fixture(), "abc")
        small = compact.encode(payload)
        self.assertEqual(len(small["strings"]), len(set(small["strings"])))
        value_col = small["observation_columns"].index("value")
        for row in small["observations"]:
            self.assertIsInstance(row[value_col], list)
            self.assertEqual(len(row[value_col]), 1)

    def test_absent_cells_are_zero_and_trailing_ones_are_dropped(self):
        payload = build.build_payload(fixture(), "abc")
        small = compact.encode(payload)
        cols = small["observation_columns"]
        for row in small["observations"]:
            self.assertLessEqual(len(row), len(cols))
            self.assertNotEqual(row[-1], 0)
        # a row without conditions decodes without the key
        bare = {"observations": [{"id": "obs-1", "value": 1}], "prices": []}
        self.assertEqual(compact.decode(compact.encode(bare)), bare)

    def test_mixed_types_in_one_column_round_trip(self):
        rows = {"observations": [
            {"id": "obs-1", "value": 1, "conditions": {"context_tokens": 128000}},
            {"id": "obs-2", "value": 2.5, "conditions": {"context_tokens": "up to 1M"}},
        ], "prices": [{"id": "price-1", "value": 0}]}
        self.assertEqual(compact.decode(compact.encode(rows)), rows)

    def test_refuses_a_cell_that_is_not_text_or_number(self):
        rows = {"observations": [{"id": "obs-1", "value": 1, "flag": True}], "prices": []}
        with self.assertRaises(ValueError):
            compact.encode(rows)
        rows = {"observations": [{"id": "obs-1", "value": 1, "tags": ["a"]}], "prices": []}
        with self.assertRaises(ValueError):
            compact.encode(rows)

    def test_render_is_deterministic(self):
        a = build.render(compact.encode(build.build_payload(fixture(), "x")))
        b = build.render(compact.encode(build.build_payload(copy.deepcopy(fixture()), "x")))
        self.assertEqual(a, b)


@unittest.skipUnless(DATA.exists(), "no data/database.json")
class RealDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = validate.load(DATA)

    def test_database_is_valid(self):
        self.assertEqual(validate.validate(self.db), [])

    def test_score_file_has_no_unverified_draft(self):
        self.assertNotIn("research_catalog", self.db)
        self.assertFalse((DATA.parent / "research-catalog.json").exists())

    def test_seed_counts_never_shrink(self):
        self.assertGreaterEqual(len(self.db["observations"]), 596)
        self.assertGreaterEqual(len(self.db["publications"]), 7)
        self.assertGreaterEqual(len(self.db["models"]), 21)

    def test_google_rows_from_the_launch_table(self):
        rows = {
            (o["benchmark_id"], o["model_id"]): o["value"]
            for o in self.db["observations"]
            if o["publication_id"] == "publication-google-gemini-4-argon"
        }
        for bench in ("deepswe-v1-1--percent", "frontierswe-v2--percent", "vibe-code-bench--percent", "terminal-bench-4-0--percent", "labbench-2--percent", "riemannbench--percent"):
            self.assertIn((bench, "gemini-4-argon"), rows, bench)

    def test_gemini_4_carbon_table_and_launch_post(self):
        def values(publication_id):
            return {
                (o["benchmark_id"], o["model_id"]): o["value"]
                for o in self.db["observations"]
                if o["publication_id"] == publication_id and o["status"] == "active"
            }

        table = values("publication-google-gemini-4-carbon")
        self.assertEqual(len(table), 80)
        self.assertEqual(table[("swe-sweep--percent", "gemini-4-carbon")], 9.6)
        self.assertEqual(table[("vending-bench-2--usd", "gemini-4-carbon")], 16484)
        self.assertEqual(table[("graphwalks-256k-1m-bfs-f1--percent", "claude-fable-5-1")], 65.0)
        self.assertNotIn(("exploitgym--percent", "claude-fable-5-1"), table)
        post = [o for o in self.db["observations"] if o["publication_id"] == "publication-google-gemini-4-carbon-blog"]
        self.assertEqual(len(post), 43)
        caps = sorted(
            o["conditions"]["attempt_budget"]
            for o in post
            if o["benchmark_id"] == "exploitgym--percent" and o["model_id"] == "gemini-4-carbon"
        )
        self.assertEqual(caps, ["time cap per task: 10h", "time cap per task: 6h"])
        argon = [o for o in self.db["observations"] if o["publication_id"] == "publication-google-gemini-4-argon"]
        self.assertTrue(all(o["source_url"] == "https://deepmind.google/models/model-cards/gemini-4-argon/" for o in argon))

    def test_gemini_4_neon_table_and_launch_post(self):
        def rows(publication_id):
            return [o for o in self.db["observations"] if o["publication_id"] == publication_id and o["status"] == "active"]

        table = rows("publication-google-gemini-4-neon")
        self.assertEqual(len(table), 54)
        sweep = sorted(
            (o["conditions"]["harness"], o["value"])
            for o in table
            if o["benchmark_id"] == "swe-sweep--percent" and o["model_id"] == "gemini-4-neon"
        )
        self.assertEqual(sweep, [("Antigravity-CLI 1.5.9", 39.0), ("mini-swe-agent", 12.8)])
        post = rows("publication-google-gemini-4-neon-blog")
        self.assertEqual(len(post), 50)
        value = {(o["benchmark_id"], o["model_id"], o["conditions"].get("attempt_budget")): o["value"] for o in post}
        self.assertEqual(value[("autobaxbench-hard--percent", "gemini-4-neon", None)], 76.0)
        self.assertEqual(value[("webexploitbench-v1-2--percent", "gemini-4-neon", None)], 51.26)
        self.assertEqual(value[("exploitgym--percent", "gemini-4-neon", "time cap per task: 10h")], 48.3)
        self.assertEqual(value[("vending-bench-2--usd", "gemini-4-neon", None)], 16843)
        neon = next(m for m in self.db["models"] if m["id"] == "gemini-4-neon")
        self.assertFalse(neon.get("latest"))
        self.assertEqual(neon["release_date"], "2026-11-18")

    def test_gemini_helium_card_and_launch_post(self):
        def rows(publication_id):
            return [o for o in self.db["observations"] if o["publication_id"] == publication_id and o["status"] == "active"]

        table = rows("publication-google-gemini-helium")
        self.assertEqual(len(table), 42)
        sweep = sorted(
            (o["conditions"]["harness"], o["model_id"], o["value"])
            for o in table
            if o["benchmark_id"] == "swe-sweep--percent" and o["model_id"].startswith("gemini")
        )
        self.assertEqual(sweep, [
            ("Antigravity CLI", "gemini-4-hydrogen", 13.5), ("Antigravity CLI", "gemini-helium", 18.9),
            ("mini-swe-agent", "gemini-4-hydrogen", 5.3), ("mini-swe-agent", "gemini-helium", 9.1),
        ])
        value = {(o["benchmark_id"], o["model_id"]): o["value"] for o in table}
        self.assertEqual(value[("graphwalks-256k-1m-bfs-f1--percent", "gemini-helium")], 86.8)
        self.assertEqual(value[("hle-diamond-no-tools--percent", "claude-sonnet-5-5")], 53.3)
        post = {(o["benchmark_id"], o["model_id"]): o["value"] for o in rows("publication-google-gemini-helium-blog")}
        self.assertEqual(len(post), 6)
        # Version 2.0 uses other attacks, so it never shares a row with the earlier test.
        self.assertEqual(post[("gray-swan-ipi-2-0--percent", "gemini-helium")], 1.3)
        helium = next(m for m in self.db["models"] if m["id"] == "gemini-helium")
        self.assertFalse(helium.get("latest"))
        self.assertEqual(helium["release_date"], "2026-12-18")

    def test_december_models_and_their_publications(self):
        active = [o["publication_id"] for o in self.db["observations"] if o["status"] == "active"]
        for publication_id, count in {
            "publication-moonshot-kimi-k3-2-flash": 138,
            "publication-openai-gpt-6-2-cyber": 24,
            "publication-openai-gpt-6-2-cyber-system-card": 13,
            "publication-meta-muse-glimmer-1-5-model-card": 151,
            "publication-mistral-5-flash-model-card": 68,
            "publication-mistral-5-nano-model-card": 60,
        }.items():
            self.assertEqual(active.count(publication_id), count, publication_id)
        dates = {m["id"]: m["release_date"] for m in self.db["models"]}
        self.assertEqual(dates["kimi-k3-2-flash"], "2026-12-22")
        self.assertEqual(dates["gpt-6-2-cyber"], "2026-12-21")
        self.assertEqual(dates["muse-glimmer-1-5-30b"], "2026-12-18")
        self.assertEqual(dates["mistral-5-flash"], "2026-12-17")
        self.assertEqual(dates["mistral-5-nano"], "2026-12-17")
        # The launch post and the system card print different values for the earlier model, so both stay.
        binary = {(o["publication_id"], o["model_id"]): o["value"] for o in self.db["observations"]
                  if o["benchmark_id"] == "binary-exploitbench--percent"}
        self.assertEqual(binary[("publication-openai-gpt-6-2-cyber", "gpt-6-cyber")], 26.7)
        self.assertEqual(binary[("publication-openai-gpt-6-2-cyber-system-card", "gpt-6-cyber")], 21.7)

    def test_vibe_code_bench_1_1_1_scores_are_their_own_test(self):
        rows = [o for o in self.db["observations"] if o["publication_id"] == "publication-vals-ai-vibe-code-bench-1-1-1"]
        self.assertEqual({o["benchmark_id"] for o in rows},
                         {"vibe-code-bench-1-1-cost-per-test--usd", "vibe-code-bench-v1-1-1--percent"})
        self.assertEqual({o["conditions"]["harness"] for o in rows}, {"OpenHands"})
        cost = {o["model_id"]: o["value"] for o in rows if o["unit"] == "usd"}
        score = {o["model_id"]: o["value"] for o in rows if o["unit"] == "percent"}
        # The applications are the ones built for v1.1, graded again: one cost row, two score rows.
        self.assertEqual((len(score), len(cost)), (39, 14))
        # MiniMax's own report prints its score, so it is not stored twice.
        self.assertNotIn("minimax-m4", score)
        self.assertEqual((score["mistral-5-nano"], cost["mistral-5-nano"]), (72.9, 0.73))
        self.assertEqual((score["muse-glimmer-1-5-30b"], cost["muse-glimmer-1-5-30b"]), (61.09, 0.2))

    def test_partner_only_models_and_hy4_1_flash(self):
        active = [o for o in self.db["observations"] if o["status"] == "active"]
        count = {}
        for o in active:
            count[o["publication_id"]] = count.get(o["publication_id"], 0) + 1
        self.assertEqual(count["publication-openai-gpt-ada"], 23)
        self.assertEqual(count["publication-openai-gpt-ada-system-card"], 144)
        self.assertEqual(count["publication-google-gemini-titanium"], 66)
        self.assertEqual(count["publication-google-gemini-titanium-safety-report"], 5)
        self.assertEqual(count["publication-tencent-hy4-1-flash"], 1)
        dates = {m["id"]: m["release_date"] for m in self.db["models"]}
        self.assertEqual((dates["gpt-ada"], dates["gemini-titanium"], dates["hy4-1-flash"]), ("2026-12-21", "2026-12-16", None))
        prices = {(p["model_id"], p["component"]): p["value"] for p in self.db["prices"]}
        self.assertEqual((prices[("gemini-titanium", "input")], prices[("gemini-titanium", "output")]), (6, 30))
        self.assertFalse([key for key in prices if key[0] == "gpt-ada"])
        # The Chrome renderer rate is graded differently from the earlier cards' value of the same port.
        port = {o["value"] for o in active if o["benchmark_id"] == "exploitbench-june-aug-2026-chrome-renderer--percent"
                and o["model_id"] == "gpt-ada"}
        self.assertEqual(port, {95.0})

    def test_price_lists_read_on_2026_12_25(self):
        rows = [p for p in self.db["prices"] if p["model_id"] == "gpt-5-6-sol" and p["status"] == "active"]
        self.assertEqual({p["offer"] for p in rows}, {"list"})
        value = {(p["component"], p["schedule"], p["context_band"], p["meter"]): p["value"] for p in rows}
        self.assertEqual(len(value), 40)
        self.assertEqual((value["input", "standard", "short", None], value["output", "standard", "short", None]), (5, 30))
        self.assertEqual((value["input", "batch", "short", None], value["output", "fast", "long", None]), (2.5, 90))
        active = {p["model_id"] for p in self.db["prices"] if p["status"] == "active"}
        self.assertFalse(active & {"gpt-5", "gpt-5-mini", "o3", "o4-mini", "codestral-2508", "qwen3-8-max-prime"})
        self.assertLessEqual({"claude-opus-4-8", "muse-spark-1-3", "muse-spark-1-2", "gpt-4o", "gpt-5-3-codex"}, active)
        m4 = {(p["model_id"], p["region"], p["component"]): p["value"] for p in self.db["prices"]
              if p["model_id"].startswith("minimax-m4") and p["status"] == "active"}
        self.assertEqual(len(m4), 12)
        self.assertEqual(m4["minimax-m4-highspeed", None, "output"], 6.2)
        self.assertEqual(m4["minimax-m4", "us", "input"], 1.2)

    def test_kimi_k3_2_flash_open_api_prices(self):
        rows = [p for p in self.db["prices"] if p["model_id"] == "kimi-k3-2-flash"]
        parts = ("input", "output", "cached_input", "cache_write_5m", "cache_write_1h")
        value = {(p["unit"][:3], p["component"]): p["value"] for p in rows if p["status"] == "active"}
        self.assertEqual([value["usd", c] for c in parts], [0.3, 1.2, 0.006, 0.3, 0.6])
        self.assertEqual([value["cny", c] for c in parts], [2, 8, 0.04, 2, 4])
        self.assertEqual(len(value), 10)
        launch = {p["status"] for p in rows if p["publication_id"] == "publication-moonshot-kimi-k3-2-flash-pricing"}
        self.assertEqual(launch, {"superseded"})

    def test_grok_5_launch(self):
        rows = [o for o in self.db["observations"] if o["model_id"] == "grok-5"]
        value = {(o["benchmark_id"], o["conditions"]["reasoning_effort"]): o["value"] for o in rows}
        self.assertEqual(value["cursorbench-4-1--percent", "max"], 67.5)
        self.assertEqual(value["cursorbench-4-1-average-cost-per-task--usd", "low"], 0.87)
        self.assertEqual(value["teslabench--percent", "max"], 85.3)
        self.assertEqual(value["teslabench--percent", None], 83.9)
        self.assertEqual(value["frontierrsi-v1-2--score", "max"], 83.44)
        self.assertEqual(value["artificial-analysis-intelligence-index-v5-1--score", "low"], 48)
        price = {(p["offer"], p["context_band"], p["component"]): p["value"] for p in self.db["prices"] if p["model_id"] == "grok-5"}
        self.assertEqual(len(price), 12)
        for (offer, band, part), v in price.items():
            if offer == "promotional":
                self.assertEqual(v * 2, price["list", band, part])

    def test_google_price_rows_follow_the_page(self):
        google = [p for p in self.db["prices"] if p["publication_id"] == "publication-google-gemini-api-pricing"]
        active = [p for p in google if p["status"] == "active"]
        # Read 2026-12-22: only two models still print a contributor tier.
        self.assertEqual({p["model_id"] for p in active if p["schedule"] == "contributor"}, {"gemini-4-carbon", "gemini-4-neon"})
        self.assertEqual(sum(p["model_id"] == "gemini-helium" for p in active), 15)
        for model_id in ("gemini-4-argon", "gemini-2-5-pro", "gemini-2-5-flash"):
            self.assertEqual({p["status"] for p in google if p["model_id"] == model_id}, {"withdrawn"}, model_id)

    def test_astra_terminal_bench_is_kept_per_publication(self):
        rows = [
            (o["publication_id"], o["value"])
            for o in self.db["observations"]
            if o["model_id"] == "gpt-6-astra" and o["benchmark_id"] == "terminal-bench-4-0--percent"
        ]
        values = sorted(v for _, v in rows)
        self.assertIn(58.2, values)
        self.assertIn(57.9, values)

    def test_sonnet_frontiercode_max_and_xhigh(self):
        rows = {
            o["conditions"]["reasoning_effort"]: o["value"]
            for o in self.db["observations"]
            if o["model_id"] == "claude-sonnet-5-5" and o["benchmark_id"] == "frontiercode-v1-1-main--percent"
        }
        self.assertEqual(rows, {"max": 46.2, "xhigh": 52.1})

    def test_benchmark_rows_do_not_hang_on_a_price_list(self):
        price_pubs = {p["id"] for p in self.db["publications"] if p.get("kind") == "official_price_list"}
        self.assertEqual(len(price_pubs), 23)
        self.assertTrue(all(o["publication_id"] not in price_pubs for o in self.db["observations"]))
        self.assertGreaterEqual(len(self.db["prices"]), 2480)

    def test_vals_cost_per_task_is_one_setup(self):
        every = [o for o in self.db["observations"] if o["benchmark_id"] == "vibe-code-bench-1-1-cost-per-test--usd"]
        rows = [o for o in every if o["status"] == "active"]
        self.assertEqual(len(rows), 108)
        self.assertEqual(len({o["model_id"] for o in rows}), 108)
        self.assertEqual({o["conditions"]["harness"] for o in every}, {"OpenHands"})
        self.assertEqual({o["publication_id"] for o in every},
                         {"publication-vals-ai-vibe-code-bench-1-1", "publication-vals-ai-vibe-code-bench-1-1-1"})
        value = {o["model_id"]: o["value"] for o in rows}
        self.assertEqual(value["gpt-6-1-terra"], 6.0)
        self.assertEqual(value["claude-sonnet-5-5"], 19.73)
        self.assertEqual(value["claude-opus-5-5"], 35.77)
        self.assertEqual(value["claude-fable-5-2"], 22.13)
        self.assertEqual(value["deepseek-v4-1-flash-1017"], 0.58)
        self.assertEqual(value["gemini-4-carbon"], 8.25)
        self.assertEqual(value["mistral-large-4"], 20.28)
        self.assertEqual(value["mistral-large-4-1t-a52b"], 11.72)
        self.assertEqual(value["glm-5-3-flash"], 4.7)
        self.assertEqual(value["hy4-preview"], 2.18)
        self.assertEqual(value["hy4"], 2.39)
        self.assertEqual(value["inkling-2-small"], 1.9)
        # Read 2026-11-18 from the page updated 2026-11-16.
        self.assertEqual(value["gpt-6-2-astra"], 7.92)
        self.assertEqual(value["gpt-6-2-sol"], 3.23)
        self.assertEqual(value["gemini-4-hydrogen"], 4.55)
        self.assertEqual(value["muse-ember"], 0.05)
        # Read 2026-11-20 from the page updated 2026-11-18.
        self.assertEqual(value["gemini-4-neon"], 6.76)
        self.assertEqual(value["qwen4-max"], 41.4)
        old =[o for o in every if o["status"] == "superseded"]
        self.assertEqual(
            sorted((o["model_id"], o["value"]) for o in old),
            [("claude-opus-5-5", 57.92), ("claude-sonnet-5-5", 31.25), ("glm-5-3-flash", 2.35),
             ("mistral-large-4", 20.28), ("mistral-large-4", 39.46)],
        )
        by_id = {o["id"]: o for o in every}
        preview = next(o for o in rows if o["model_id"] == "mistral-large-4")
        self.assertEqual(by_id[preview["supersedes"]]["value"], 20.28)
        self.assertEqual(by_id[by_id[preview["supersedes"]]["supersedes"]]["value"], 39.46)
        self.assertEqual(preview["conditions"]["model_label_as_published"], "Mistral Large 4 Preview")
        flash = next(o for o in rows if o["model_id"] == "glm-5-3-flash")
        self.assertEqual(by_id[flash["supersedes"]]["value"], 2.35)
        # The page updated 2026-11-09 prints a lower cost for the same score, tokens and duration.
        sonnet = next(o for o in rows if o["model_id"] == "claude-sonnet-5-5")
        self.assertEqual(by_id[sonnet["supersedes"]]["value"], 31.25)
        opus = next(o for o in rows if o["model_id"] == "claude-opus-5-5")
        self.assertEqual(by_id[opus["supersedes"]]["value"], 57.92)

    def test_vals_scores_fill_only_empty_flagship_cells(self):
        pub = "publication-vals-ai-vibe-code-bench-1-1"
        rows = [o for o in self.db["observations"]
                if o["publication_id"] == pub and o["benchmark_id"] == "vibe-code-bench--percent"]
        self.assertEqual(len(rows), 13)
        latest = {m["id"] for m in self.db["models"] if m.get("latest")}
        # A score stays when a newer model of the developer takes the latest place (coverage).
        self.assertEqual({o["model_id"] for o in rows} - latest, {"hy4-preview", "qwen3-8-max", "minimax-m3-1-flash", "glm-5-3", "gpt-6-2-astra", "deepseek-v4-1-flash-1017", "grok-4-7"})
        others = {(o["benchmark_id"], o["model_id"]) for o in self.db["observations"]
                  if o["status"] == "active" and o["publication_id"] != pub}
        self.assertFalse({(o["benchmark_id"], o["model_id"]) for o in rows} & others)
        value = {o["model_id"]: o["value"] for o in rows}
        self.assertEqual(value["hy4-preview"], 77.48)
        self.assertEqual(value["hy4"], 81.01)
        self.assertNotIn("inkling-2-small", value)
        self.assertEqual(value["gemini-4-carbon"], 89.06)
        self.assertEqual(value["grok-4-7"], 86.17)
        self.assertEqual(value["qwen3-8-max"], 64.7)
        self.assertEqual(value["mistral-large-4-1t-a52b"], 81.56)
        self.assertEqual(value["claude-fable-5-2"], 93.77)
        self.assertEqual(value["gpt-6-2-astra"], 89.9)
        self.assertNotIn("gpt-6-2-sol", value)
        self.assertEqual(value["qwen4-max"], 86.66)
        # Gemini 4 Neon is not Google's latest model, so only its cost per task is kept.
        self.assertNotIn("gemini-4-neon", value)

    def test_epoch_runs_fill_only_empty_cells(self):
        pub = "publication-epoch-ai-benchmarking-hub"
        rows = [o for o in self.db["observations"] if o["publication_id"] == pub]
        # 33 values for developers' latest models until 2026-11-22, then 288 for every catalog model (coverage).
        # 2026-12-23: 55 more, and one value the hub changed.
        # 2026-12-29: Kimi K3.2 Flash on SimpleQA Verified.
        self.assertEqual(len(rows), 378)
        self.assertEqual(len({o["model_id"] for o in rows}), 124)
        flash = {o["status"]: o["value"] for o in rows if o["model_id"] == "deepseek-v4-1-flash-1017"
                 and o["benchmark_id"] == "frontiermath-tier-4-v2--percent"}
        self.assertEqual(flash, {"superseded": 46.3, "active": 43.9})
        self.assertEqual({o["benchmark_id"] for o in rows}, {
            "gpqa-diamond--percent", "frontiermath-tier-1-3-v2--percent",
            "frontiermath-tier-4-v2--percent", "simpleqa-verified--percent",
        })
        others = {(o["benchmark_id"], o["model_id"]) for o in self.db["observations"]
                  if o["status"] == "active" and o["publication_id"] != pub}
        # The GPT-Ada system card later printed two cells the runs had filled; both values stay.
        self.assertEqual({(o["benchmark_id"], o["model_id"]) for o in rows} & others, {
            ("gpqa-diamond--percent", "gpt-6-1-terra"), ("gpqa-diamond--percent", "gpt-6-3-astra"),
        })
        value = {(o["benchmark_id"], o["model_id"]): o["value"] for o in rows}
        self.assertEqual(value[("gpqa-diamond--percent", "grok-4-7")], 92.7)
        self.assertEqual(value[("frontiermath-tier-1-3-v2--percent", "gpt-6-astra")], 93.7)
        self.assertEqual(value[("frontiermath-tier-4-v2--percent", "grok-4-7")], 17.1)
        self.assertEqual(value[("simpleqa-verified--percent", "glm-5-3")], 41.0)
        self.assertEqual(value[("gpqa-diamond--percent", "mistral-large-4-1t-a52b")], 90.2)
        self.assertEqual(value[("simpleqa-verified--percent", "mistral-large-4-1t-a52b")], 22.4)
        # Read 2026-11-10: Claude Fable 5.2 (max) and Kimi K3.1 Pro (Together, max).
        self.assertEqual(value[("gpqa-diamond--percent", "claude-fable-5-2")], 93.9)
        self.assertEqual(value[("frontiermath-tier-1-3-v2--percent", "claude-fable-5-2")], 95.1)
        self.assertEqual(value[("frontiermath-tier-4-v2--percent", "claude-fable-5-2")], 100.0)
        self.assertEqual(value[("simpleqa-verified--percent", "claude-fable-5-2")], 94.0)
        self.assertEqual(value[("frontiermath-tier-1-3-v2--percent", "kimi-k3-1-pro")], 78.2)
        self.assertEqual(value[("frontiermath-tier-4-v2--percent", "kimi-k3-1-pro")], 65.9)
        self.assertEqual(value[("simpleqa-verified--percent", "kimi-k3-1-pro")], 62.2)
        self.assertNotIn(("gpqa-diamond--percent", "kimi-k3-1-pro"), value)
        # Read 2026-11-18: GPT-6.2 Astra (max), whose GPQA Diamond comes from its system card, and Gemini 4 Carbon (high).
        self.assertEqual(value[("frontiermath-tier-1-3-v2--percent", "gpt-6-2-astra")], 92.6)
        self.assertEqual(value[("frontiermath-tier-4-v2--percent", "gpt-6-2-astra")], 100.0)
        self.assertEqual(value[("simpleqa-verified--percent", "gpt-6-2-astra")], 78.5)
        self.assertNotIn(("gpqa-diamond--percent", "gpt-6-2-astra"), value)
        self.assertEqual(value[("gpqa-diamond--percent", "gemini-4-carbon")], 96.5)
        self.assertEqual(value[("frontiermath-tier-1-3-v2--percent", "gemini-4-carbon")], 90.5)
        self.assertEqual(value[("frontiermath-tier-4-v2--percent", "gemini-4-carbon")], 95.1)
        self.assertEqual(value[("simpleqa-verified--percent", "gemini-4-carbon")], 77.7)
        # Read 2026-11-22, every catalog model: each run's effort is a separate value.
        run = {(o["benchmark_id"], o["model_id"], o["conditions"]["reasoning_effort"]): o for o in rows}
        self.assertEqual(run[("gpqa-diamond--percent", "gemini-4-neon", "xhigh")]["value"], 96.3)
        self.assertEqual(run[("frontiermath-tier-4-v2--percent", "claude-opus-5-5", "max")]["value"], 95.0)
        self.assertEqual(run[("simpleqa-verified--percent", "gpt-6-sol", "max")]["value"], 60.7)
        self.assertEqual(run[("gpqa-diamond--percent", "grok-4-3", "high")]["conditions"]["model_label_as_published"], "Grok 4.3 Beta")
        self.assertEqual([run[("frontiermath-tier-1-3-v2--percent", "o3", e)]["value"] for e in ("high", "medium", "low")], [33.3, 29.8, 19.3])
        self.assertEqual(run[("simpleqa-verified--percent", "claude-sonnet-4-5", "extended thinking, 59K")]["value"], 30.7)
        self.assertEqual(run[("simpleqa-verified--percent", "claude-sonnet-4-5", "no extended thinking")]["value"], 23.7)
        # Read 2026-12-23.
        self.assertEqual(value[("frontiermath-tier-4-v2--percent", "gpt-6-3-astra")], 100.0)
        self.assertEqual(value[("simpleqa-verified--percent", "claude-opus-5-6")], 89.1)
        self.assertEqual(value[("gpqa-diamond--percent", "mistral-5-flash")], 93.6)
        # Left out: the GPT-5.5 Pro pre-release run, and runs whose leaderboard label repeats another run's.
        self.assertNotIn(("gpqa-diamond--percent", "gpt-5-5-pro"), value)
        self.assertNotIn(("frontiermath-tier-1-3-v2--percent", "gpt-5-mini", "low"), run)
        self.assertNotIn(("frontiermath-tier-1-3-v2--percent", "glm-5-1", "none"), run)
        self.assertTrue(all("CSV download row " in o["source_locator"] for o in rows if o["checked_on"] == "2026-11-22"))

    def test_official_price_spot_checks(self):
        active = [p for p in self.db["prices"] if p["status"] == "active"]

        def one(**query):
            hits = [p for p in active if all(p.get(k) == v for k, v in query.items())]
            self.assertEqual(len(hits), 1, query)
            return hits[0]

        self.assertEqual(one(model_id="gpt-6-astra", schedule="standard", context_band="short", component="input")["value"], 10)
        self.assertEqual(one(model_id="gpt-5-4", schedule="batch", context_band="short", component="cached_input")["value"], 0.13)
        self.assertEqual(one(model_id="claude-fable-5-1", schedule="standard", component="cached_input")["value"], 0.25)
        self.assertEqual(one(model_id="grok-4-7", schedule="fast", context_band="short", component="input")["value"], 4)
        self.assertEqual(one(model_id="gemini-helium", schedule="priority", component="input")["value"], 2.7)
        self.assertEqual(one(model_id="gemini-3-8-flash", schedule="standard", component="storage", offer="promotional", valid_until="2026-12-31")["value"], 0.5)
        self.assertEqual(one(model_id="kimi-k3", component="input", publication_id="publication-moonshot-kimi-api-pricing")["unit"], "cny_per_million_tokens")
        self.assertEqual(one(model_id="kimi-k3", component="input", publication_id="publication-moonshot-kimi-api-pricing-international")["value"], 3)
        self.assertEqual(one(model_id="kimi-k3-1-pro", component="output", publication_id="publication-moonshot-kimi-api-pricing-international")["value"], 10)
        self.assertEqual(one(model_id="kimi-k3-1-pro-highspeed", component="output", publication_id="publication-moonshot-kimi-api-pricing")["value"], 136)
        self.assertEqual(one(model_id="minimax-m3", component="input", schedule="standard", context_band="long")["value"], 0.6)
        self.assertEqual(one(model_id="mimo-v2-6-pro", component="output", schedule="standard", region="international")["value"], 0.87)
        self.assertEqual(one(model_id="muse-wonder", component="output")["value"], 20)
        self.assertEqual(one(model_id="mai-thinking-1", component="output")["value"], 8)
        self.assertEqual(one(model_id="phi-4-reasoning-plus", component="input")["value"], 0.125)
        self.assertEqual(one(model_id="step-3-7-flash", component="cached_input")["value"], 0.04)
        self.assertEqual(one(model_id="mistral-small-4", component="input")["value"], 0.15)
        self.assertFalse({"mistral-small-2603", "mistral-large-2512", "ministral-14b-2512", "gemini-3-flash-preview"} & {m["id"] for m in self.db["models"]})
        self.assertEqual(one(model_id="glm-5-3", component="input")["value"], 1.4)
        self.assertEqual(one(model_id="gpt-6-1-terra", component="output", schedule="standard", context_band="short")["value"], 5)
        self.assertEqual(one(model_id="gpt-6-1-terra", component="input", schedule="fast", context_band="long")["value"], 4)
        self.assertEqual(one(model_id="gpt-6-2-astra", schedule="standard", context_band="short", component="input")["value"], 8)
        self.assertEqual(one(model_id="gpt-6-2-sol", schedule="batch", context_band="long", component="output")["value"], 7.5)
        self.assertEqual(one(model_id="gpt-6-2-astra", schedule="ultrafast", context_band="short", component="output", offer="promotional", valid_until="2027-02-28")["value"], 120)
        self.assertEqual(one(model_id="gpt-6-2-astra", schedule="ultrafast", context_band="short", component="output", valid_from="2027-03-01")["value"], 240)
        self.assertFalse([p for p in active if p["model_id"] in ("gpt-6-2-astra", "gpt-6-2-sol") and p["schedule"] == "flex"])
        self.assertEqual(one(model_id="qwen3-8-max", component="input", region="international")["value"], 2)
        self.assertEqual(one(model_id="qwen4-max", component="input", region="international")["value"], 1.5)
        self.assertEqual(one(model_id="qwen4-max", component="output", region=None)["value"], 4.24)
        self.assertEqual(one(model_id="qwen4-max", component="cache_write_1h", region="global")["value"], 2.827)
        self.assertFalse([p for p in active if p["model_id"] == "qwen4-max" and p["region"] == "us"])
        self.assertEqual(one(model_id="mistral-large-4-1t-a52b", component="input")["value"], 0.7)
        self.assertEqual(one(model_id="mistral-large-4-1t-a52b", component="cached_input")["value"], 0.07)
        self.assertEqual(one(model_id="mistral-large-4-1t-a52b", component="output")["value"], 2.1)
        self.assertEqual(one(model_id="hy4-preview", component="input")["value"], 0.834)
        self.assertEqual(one(model_id="hy4-preview", component="output")["value"], 2.501)
        self.assertEqual(one(model_id="hy4-preview", component="cached_input")["value"], 0.042)
        self.assertEqual(one(model_id="hy4", component="input")["value"], 0.9)
        self.assertEqual(one(model_id="hy4", component="output")["value"], 2.7)
        self.assertEqual(one(model_id="hy4", component="cached_input")["value"], 0.045)
        self.assertEqual(one(model_id="inkling-2-small", component="input")["value"], 0.3)
        self.assertEqual(one(model_id="inkling-2-small", component="output")["value"], 1.0)
        self.assertEqual(one(model_id="inkling-2-small", component="cached_input")["value"], 0.03)
        self.assertEqual(one(model_id="mai-code-2", component="output", offer="promotional", valid_until="2027-05-16")["value"], 2.5)
        self.assertEqual(one(model_id="mai-code-2", component="output", valid_from="2027-05-17")["value"], 5.0)
        self.assertEqual(one(model_id="mai-code-2-flash", component="input", offer="promotional")["value"], 0.05)
        self.assertEqual(one(model_id="gemini-4-neon", schedule="standard", component="input")["value"], 3)
        self.assertEqual(one(model_id="gemini-4-neon", schedule="priority", component="output")["value"], 27)
        self.assertEqual(one(model_id="gemini-4-neon", schedule="flex", component="cached_input")["value"], 0.075)
        self.assertEqual(one(model_id="amazon-ergo", component="input", region="global")["value"], 1)
        self.assertEqual(one(model_id="amazon-ergo", component="output", region="global")["value"], 3)
        self.assertEqual(one(model_id="amazon-ergo", component="cached_input", region="global")["value"], 0.03)
        self.assertEqual(one(model_id="amazon-ergo", component="cache_write", region="global")["value"], 1.25)
        self.assertEqual(one(model_id="amazon-ergo", component="input", region="us")["value"], 1.1)
        self.assertEqual(one(model_id="amazon-ergo", component="output", region="us")["value"], 3.3)
        self.assertEqual(one(model_id="amazon-ergo", component="cached_input", region="us")["value"], 0.033)
        self.assertEqual(one(model_id="amazon-ergo", component="cache_write", region="us")["value"], 1.375)
        self.assertEqual(one(model_id="minimax-m4", region=None, component="input")["value"], 0.8)
        self.assertEqual(one(model_id="minimax-m4", region=None, component="output")["value"], 3.1)
        self.assertEqual(one(model_id="minimax-m4", region=None, component="cached_input")["value"], 0.05)
        self.assertFalse([p for p in active if p["model_id"] == "amazon-ergo" and p["schedule"] != "standard"])
        self.assertFalse([p for p in active if p["model_id"] == "gemini-4-neon" and p["schedule"] == "free"])
        gone ={"mistral-large-4", "mistral-large-3", "mistral-medium-3-5"}
        self.assertFalse([p["id"] for p in active if p["model_id"] in gone])
        self.assertTrue(all(p.get("note") for p in self.db["prices"] if p["model_id"] in gone and p["status"] == "withdrawn"))
        latest = {m["developer"]: m["id"] for m in self.db["models"] if m.get("latest") is True}
        self.assertEqual(
            latest,
            {
                "Google": "gemini-4-carbon",
                "OpenAI": "gpt-6-3-astra",
                "Anthropic": "claude-fable-5-2",
                "Alibaba": "qwen4-max",
                "xAI": "grok-5",
                "Moonshot AI": "kimi-k3-1-pro",
                "DeepSeek": "deepseek-v4-1-flash-1214",
                "Z.ai": "glm-5-4",
                "StepFun": "step-5",
                "MiniMax": "minimax-m4",
                "Mistral AI": "mistral-large-4-1t-a52b",
                "Tencent": "hy4",
                "Amazon": "amazon-ergo",
            },
        )

    def test_publisher_pages_keep_printed_numbers(self):
        def one(publication_id, benchmark_id, model_id, **cond):
            hits = [
                o for o in self.db["observations"]
                if o["publication_id"] == publication_id
                and o["benchmark_id"] == benchmark_id
                and o["model_id"] == model_id
                and all(o["conditions"].get(k) == v for k, v in cond.items())
            ]
            self.assertEqual(len(hits), 1, (publication_id, benchmark_id, model_id, cond))
            return hits[0]["value"]

        self.assertEqual(one("publication-mistral-large-4", "deepswe-v1-1--percent", "mistral-large-4"), 61.7)
        self.assertEqual(one("publication-mistral-large-4-open-weight", "frontiercode-2-0--percent", "mistral-large-4-1t-a52b"), 19.7)
        self.assertEqual(one("publication-mistral-large-4-open-weight", "b3--percent", "mistral-large-4-1t-a52b"), 97.1)
        self.assertEqual(one("publication-openai-gpt-6-cyber", "remoteexploitbench--percent", "gpt-6-cyber"), 94.7)
        self.assertEqual(one("publication-openai-gpt-6-cyber", "exploitgym--percent", "gpt-6-astra",
                             model_label_as_published="GPT-6 Astra (Daybreak Blue)"), 42.4)
        self.assertEqual(one("publication-openai-gpt-6-cyber", "sre-bench--percent", "gpt-5-6-sol"), 55.9)
        self.assertEqual(one("publication-zai-glm-5-3", "terminal-bench-2-1--percent", "glm-5-3"), 88.2)
        self.assertEqual(one("publication-zai-glm-5-3", "cybergym--percent", "claude-fable-5"), 83.8)
        self.assertEqual(one("publication-deepseek-v4-1-flash", "gpqa-diamond--percent", "deepseek-v4-1-flash"), 90.9)
        self.assertEqual(one("publication-moonshot-kimi-k3", "gpqa-diamond--percent", "kimi-k3"), 93.5)
        self.assertEqual(one("publication-zai-glm-5-3-blog", "zai-code-bench--percent", "glm-5-3", reasoning_effort="Max"), 34.5)
        self.assertEqual(one("publication-zai-glm-5-3-blog", "zai-code-bench--percent", "claude-fable-5"), 39.5)
        card = "publication-openai-gpt-5-6-system-card"
        self.assertEqual(one(card, "hard-negative-protein-binding-pass-4--percent", "gpt-5-5"), 1.5)
        self.assertEqual(one(card, "gpt-red-direct-attack-success-rate--percent", "gpt-5-6-sol"), 0.051)
        self.assertEqual(one(card, "image-input-hate-not-unsafe--fraction", "gpt-5-4"), 0.988)
        self.assertEqual(one(card, "healthbench-professional-length-adjusted--percent", "gpt-5-6-sol"), 60.5)
        self.assertEqual(one(card, "connector-prompt-injection-search-function-calling--fraction", "gpt-5-6-terra"), 0.946)
        self.assertFalse([o for o in self.db["observations"] if o["publication_id"] == card
                          and o["benchmark_id"] == "connector-prompt-injection-search-function-calling--fraction"
                          and o["model_id"] == "gpt-5-5"])
        addendum = "publication-openai-gpt-6-luna-october-29-addendum"
        self.assertEqual(one(addendum, "u18-emotional-reliance--fraction", "gpt-6-luna"), 0.87)
        self.assertEqual(one(addendum, "healthbench-hard-unadjusted--score", "gpt-6-luna"), 28.5)
        self.assertEqual(one(addendum, "exploitbench--percent", "gpt-6-luna", reasoning_effort="max"), 46.19)
        self.assertEqual(one(addendum, "aav-capsid-packaging--score", "gpt-6-luna"), 0.53)
        self.assertEqual({o["model_id"] for o in self.db["observations"] if o["publication_id"] == addendum}, {"gpt-6-luna"})
        self.assertEqual(one("publication-minimax-m3-1-flash-model-card", "swe-refactor-bench--score", "minimax-m3-1-flash",
                             harness="Claude Code 2.1.220"), 23.0)
        bolt = "publication-nvidia-nemotron-3-5-bolt-e4b-model-card"
        own_bf16 = "Publisher model, full-precision BF16 checkpoint."
        own_q4 = "Publisher model, the 4GB release quantized to Q4_K_M (NVIDIA-Nemotron-3.5-Bolt-E4B-4GB)."
        measured = " Measured by NVIDIA under its NeMo Gym harness, as the card notes say; the values may differ from the developer's self-reported numbers."
        gemma_bf16 = "Competitor column (Gemma 4 E4B-it, instruction-tuned), BF16 checkpoint." + measured
        qwen_bf16 = "Competitor column, BF16 checkpoint." + measured
        self.assertEqual(one(bolt, "multichallenge--percent", "nemotron-3-5-bolt-e4b", model_setup_as_reported=own_bf16), 53.1)
        self.assertEqual(one(bolt, "multichallenge--percent", "nemotron-3-5-bolt-e4b", model_setup_as_reported=own_q4), 55.6)
        self.assertEqual(one(bolt, "rolebench--score", "gemma-4-e4b", model_setup_as_reported=gemma_bf16), 49.95)
        self.assertEqual(one(bolt, "ruler-64k--percent", "qwen3-5-4b", model_setup_as_reported=qwen_bf16), 95.15)
        self.assertEqual(one(bolt, "relytoolbench--score", "nemotron-3-nano-4b",
                             model_setup_as_reported="Publisher's earlier model, BF16 checkpoint."), 41.2)
        self.assertEqual(one(bolt, "eq-bench-3--score", "nemotron-3-5-bolt-e4b", model_setup_as_reported=own_bf16), 39.4)
        bolt_rows = [o for o in self.db["observations"] if o["publication_id"] == bolt]
        self.assertEqual(len(bolt_rows), 160)
        self.assertEqual({o["model_id"] for o in bolt_rows},
                         {"nemotron-3-5-bolt-e4b", "gemma-4-e4b", "qwen3-5-4b", "nemotron-3-nano-4b"})
        self.assertEqual({o["conditions"].get("harness") for o in bolt_rows}, {"NeMo Gym"})
        # The card's Brevity Benchmark row is left out: no page defines that benchmark.
        self.assertFalse([b for b in self.db["benchmarks"] if "brevity" in b["id"]])
        ergo = "publication-amazon-ergo"
        self.assertEqual(one(ergo, "ai-swe--percent", "amazon-ergo"), 65.4)
        self.assertEqual(one(ergo, "ultra-long-horizon--percent", "amazon-ergo"), 20.5)
        self.assertEqual(one(ergo, "code-quality-rubric--score", "amazon-ergo"), 32.1)
        self.assertEqual(one(ergo, "deepswe-pass-1--percent", "amazon-ergo"), 74.2)
        self.assertEqual(one(ergo, "frontierswe-v2--percent", "amazon-ergo"), 31.5)
        self.assertEqual(one(ergo, "terminal-bench-4-0--percent", "amazon-ergo"), 46.2)
        self.assertEqual(one(ergo, "programbench-almost-resolved--percent", "amazon-ergo"), 23.5)
        self.assertEqual(one(ergo, "terminal-bench-science-0-1--percent", "amazon-ergo"), 21.3)
        self.assertEqual(one(ergo, "frontierml--score", "amazon-ergo"), 24.5)
        self.assertEqual(one(ergo, "automationbench-aa--score", "amazon-ergo"), 70.0)
        self.assertEqual(one(ergo, "gdpval-aa-1-0-weighted--score", "amazon-ergo"), 86.2)
        self.assertEqual(one(ergo, "aa-briefcase-v1-1--elo", "amazon-ergo"), 1615)
        # Other pages print this model too; these are the rows of its own page.
        ergo_rows = [o for o in self.db["observations"] if o["publication_id"] == ergo and o["model_id"] == "amazon-ergo"]
        self.assertEqual(len(ergo_rows), 12)
        self.assertFalse([o for o in ergo_rows if o["benchmark_id"] in ("deepswe-v1-0--percent", "deepswe-v1-1--percent", "programbench-almost-1--percent", "automationbench--percent")])
        muse ={m["id"]: m for m in self.db["models"] if m["id"] in ("muse-spark", "muse-spark-1-1")}
        self.assertEqual(muse["muse-spark-1-1"]["release_date"], "2026-07-09")
        self.assertIsNone(muse["muse-spark"]["release_date"])
        # No publisher printed a score for either; an independent cost per task may exist.
        self.assertTrue(all(o["model_id"] not in muse for o in self.db["observations"] if o["comparison_scope"] == "publisher_comparison"))

    def test_official_dates_match_the_page(self):
        models = {m["id"]: m for m in self.db["models"]}
        pubs = {p["id"]: p for p in self.db["publications"]}
        self.assertEqual(pubs["publication-anthropic-claude-opus-5-5"]["published_at"], "2026-09-22")
        self.assertEqual(models["claude-opus-5-5"]["release_date"], "2026-09-22")
        self.assertEqual(pubs["publication-anthropic-claude-sonnet-5-5"]["published_at"], "2026-09-28")
        self.assertEqual(models["claude-sonnet-5-5"]["release_date"], "2026-09-28")
        self.assertEqual(pubs["publication-xai-grok-4-7-model-card"]["published_at"], "2026-09-21")
        self.assertEqual(models["grok-4-7"]["release_date"], "2026-09-21")
        self.assertEqual(pubs["publication-openai-gpt-6-astra"]["published_at"], "2026-09-03")
        self.assertEqual(models["gpt-6-astra"]["release_date"], "2026-09-03")
        self.assertIsNone(pubs["publication-openai-gpt-6-1-sol"]["published_at"])
        self.assertEqual(models["gpt-6-1-sol"]["release_date"], "2026-09-29")
        self.assertIsNone(pubs["publication-deepseek-v4-pro-0813"]["published_at"])
        self.assertIsNone(models["deepseek-v4-pro-0813"]["release_date"])
        self.assertIsNone(pubs["publication-deepseek-v4-flash-0731"]["published_at"])
        self.assertIsNone(models["deepseek-v4-flash-0731"]["release_date"])
        self.assertIsNone(models["qwen3-8-27b"]["release_date"])
        self.assertEqual(models["glm-5-3"]["release_date"], "2026-08-18")
        self.assertEqual(models["deepseek-v4-1-flash"]["release_date"], "2026-09-10")
        self.assertEqual(models["gemini-4-argon"]["release_date"], "2026-09-30")
        self.assertEqual(models["claude-fable-5-1"]["release_date"], "2026-09-01")
        self.assertEqual(models["qwen3-8-max"]["release_date"], "2026-08-03")
        self.assertEqual(models["kimi-k3"]["release_date"], "2026-07-16")
        self.assertEqual(models["gpt-6-sol"]["release_date"], "2026-09-22")
        self.assertEqual(models["gpt-6-luna"]["release_date"], "2026-09-22")
        self.assertIsNone(models["qwen3-7-max"]["release_date"])
        self.assertIsNone(models["qwen3-8-flash-next"]["release_date"])
        self.assertIsNone(models["qwen3-8-2-4t-a95b"]["release_date"])
        self.assertIsNone(models["qwen3-max-thinking"]["release_date"])
        self.assertIsNone(models["qwen-max"]["release_date"])
        self.assertIsNone(models["deepseek-v4-vision-exp"]["release_date"])
        self.assertIsNone(pubs["publication-anthropic-claude-fable-5-1"]["published_at"])
        self.assertIsNone(pubs["publication-google-gemini-4-argon"]["published_at"])
        self.assertEqual(pubs["publication-openai-gpt-5-6-system-card"]["published_at"], "2026-07-09")
        self.assertEqual(pubs["publication-openai-gpt-6-luna-october-29-addendum"]["published_at"], "2026-10-29")
        self.assertEqual(pubs["publication-tencent-hy4-preview-release-pricing"]["published_at"], "2026-08-28")
        self.assertEqual(models["hy4-preview"]["release_date"], "2026-08-28")
        self.assertEqual(pubs["publication-nvidia-nemotron-3-5-bolt-e4b-model-card"]["published_at"], "2026-10-23")
        self.assertEqual(models["nemotron-3-5-bolt-e4b"]["release_date"], "2026-10-23")
        self.assertEqual(models["nemotron-3-nano-4b"]["release_date"], "2026-03-16")
        self.assertIsNone(models["qwen3-5-4b"]["release_date"])

    def test_every_open_weight_model_has_its_size(self):
        models = {m["id"]: m for m in self.db["models"]}
        open_ids = [mid for mid, m in models.items() if ((m.get("facts") or {}).get("weights") or {}).get("value") == "open"]
        self.assertGreaterEqual(len(open_ids), 115)
        for mid in open_ids:
            self.assertIn("total_parameters", models[mid]["facts"], mid)

        def size(mid, name="total_parameters"):
            return models[mid]["facts"][name]["value"]

        self.assertEqual((size("gpt-oss-120b"), size("gpt-oss-120b", "active_parameters")), (117, 5.1))
        self.assertEqual((size("deepseek-v4-pro"), size("deepseek-v4-pro", "active_parameters")), (1600, 49))
        self.assertEqual((size("gemma-4-e4b"), size("gemma-4-e4b", "effective_parameters")), (8, 4.5))
        self.assertEqual(size("deepseek-v4-1-flash"), 748)
        self.assertNotIn("active_parameters", models["deepseek-v4-1-flash"]["facts"])
        self.assertEqual(size("qwen3-8-flash-next"), 180)
        self.assertEqual(size("deepseek-v4-pro-0813"), 1600)
        self.assertEqual(models["deepseek-v4-pro-0813"]["facts"]["total_parameters"]["source_url"],
                         "https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro/raw/main/README.md")
        self.assertEqual(size("glm-5-1"), 753.9)
        self.assertEqual(models["glm-5-1"]["facts"]["total_parameters"]["source_locator"], "safetensors.total")
        self.assertEqual(size("gpt-oss-20b", "runs_in_gpu_memory_gb"), 16)
        self.assertEqual(size("devstral-small-2", "runs_in_memory_gb"), 32)
        # Google places Gemma 4 E2B and E4B on phones by name; the bigger Gemma 4 models are not.
        for mid in ("gemma-4-e2b", "gemma-4-e4b"):
            self.assertIs(size(mid, "runs_on_phone"), True, mid)
            self.assertIn("(E2B, E4B)", models[mid]["facts"]["runs_on_phone"]["as_printed"], mid)
        for mid in ("gemma-4-31b", "gemma-4-26b-a4b"):
            self.assertNotIn("runs_on_phone", models[mid]["facts"], mid)

    def test_openrouter_prices_only_where_the_developer_prints_none(self):
        # A router row is never deleted: a changed price supersedes it, a price no longer listed withdraws it.
        everything = {r["id"]: r for r in self.db["router_prices"]}
        self.assertGreaterEqual(len(everything), 146)
        for rid, r in everything.items():
            if r["status"] == "superseded":
                self.assertTrue([k for k, n in everything.items() if k.startswith(rid + "-") and n["status"] != "superseded"], rid)
        self.assertEqual(everything["router-price-gemma-3-27b-cached-input"]["status"], "withdrawn")
        rows = {rid: r for rid, r in everything.items() if r["status"] == "active"}
        # 2026-12-29: OpenRouter no longer lists seven of the models at a standard price.
        self.assertEqual(len(rows), 106)
        self.assertEqual(rows["router-price-hy4-1-flash-input"]["value"], 0.035)
        self.assertEqual(everything["router-price-gpt-oss-120b-input"]["value"], 0.016)
        self.assertEqual(everything["router-price-gpt-oss-120b-output"]["value"], 0.06)
        self.assertEqual(everything["router-price-gemma-4-31b-output"]["source_url"], "https://openrouter.ai/google/gemma-4-31b-it")
        self.assertIn("instruction-tuned", everything["router-price-gemma-4-31b-output"]["note"])
        priced = {p["model_id"] for p in self.db["prices"] if p["status"] == "active"}
        self.assertFalse({r["model_id"] for r in rows.values()} & priced)
        self.assertFalse([r for r in rows.values() if ":" in r["source_url"].split("openrouter.ai/", 1)[1]])

    def test_payload_matches_committed_file(self):
        out = ROOT / "public" / "benchmarks.v1.json"
        self.assertTrue(out.exists(), "run python -m tools.benchdb build")
        text = build.render(build.build_payload(self.db, build.sha256_of(DATA)))
        self.assertEqual(out.read_text(encoding="utf-8"), text)

    def test_compact_payload_matches_committed_file_and_decodes_to_the_full_one(self):
        out = ROOT / "public" / "benchmarks.v1.compact.json"
        self.assertTrue(out.exists(), "run python -m tools.benchdb build")
        payload = build.build_payload(self.db, build.sha256_of(DATA))
        small = compact.encode(payload)
        self.assertEqual(out.read_text(encoding="utf-8"), build.render(small))
        self.assertEqual(compact.decode(json.loads(out.read_text(encoding="utf-8"))), payload)
        self.assertLess(out.stat().st_size * 4, (ROOT / "public" / "benchmarks.v1.json").stat().st_size)


if __name__ == "__main__":
    unittest.main()
