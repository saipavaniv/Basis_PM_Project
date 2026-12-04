"""Phase 6: the self-improving loop keeps only real improvements and writes the winner back."""
import json

import pytest
import yaml

from basis import config, db, llm
from basis import recipe as recipes
from basis.research import loop
from basis.research.proposers import LLMProposer, MutateProposer
from basis.understand.embed import TfidfEmbedder

from . import synth

EMB = TfidfEmbedder(dims=64)
BASE = {"understand": {"min_cluster_size_factor": 2.5}}


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("p6")
    synth.seed(tmp)
    s = config.get_settings()
    s.recipe_file = tmp / "recipe.yaml"
    s.research_dir = tmp / "research"
    recipes.save(BASE)
    exp0 = loop.init(["s"], EMB, progress=lambda m: None)
    return tmp, exp0


def test_baseline_recorded(lab):
    tmp, exp0 = lab
    assert exp0["exp_id"] == 0 and exp0["status"] == "baseline" and 0 < exp0["pus"] <= 100
    assert (tmp / "research" / "results.tsv").read_text().startswith("exp_id\t")
    assert (tmp / "research" / "recipes" / "exp_0000.yaml").exists()
    with pytest.raises(ValueError):
        loop.init(["s"], EMB)


def test_discard_does_not_touch_recipe(lab):
    tmp, _ = lab
    before = (tmp / "recipe.yaml").read_text()
    row = loop.evaluate_candidate({"forecast.model": "naive"}, "naive only", "test", ["s"], EMB, min_delta=1e9)
    assert row["status"] in ("discard", "keep")                     # keep only via the simplicity rule
    if row["status"] == "discard":
        assert (tmp / "recipe.yaml").read_text() == before
    # the same recipe is never evaluated twice
    again = loop.evaluate_candidate({"forecast.model": "naive"}, "again", "test", ["s"], EMB)
    assert again["status"] == "duplicate"


def test_keep_writes_recipe_and_notebook(lab):
    tmp, _ = lab
    row = loop.evaluate_candidate({"priority.w_severity": 0.6}, "more weight on severity", "test", ["s"], EMB,
                                  min_delta=-1e9, min_p=0.0)
    assert row["status"] == "keep"
    saved = recipes.load(tmp / "recipe.yaml")
    assert saved["priority"]["w_severity"] == 0.6
    assert loop.best_experiment()["exp_id"] == row["exp_id"]
    lines = (tmp / "research" / "results.tsv").read_text().strip().splitlines()
    assert lines[-1].split("\t")[7] == "keep"


def test_loop_runs_and_stops_on_budget(lab):
    rows = loop.run(experiments=2, fast_only=True, apps=["s"], embedder=EMB, progress=lambda m: None,
                    _proposer=MutateProposer(seed=3, fast_only=True))
    assert len(rows) == 2
    assert all(r["status"] in ("keep", "discard", "invalid") for r in rows)
    assert all(not recipes.SPACE[p].slow for r in rows for p in r["changes"])


def test_mutations_stay_in_bounds():
    m = MutateProposer(seed=1)
    best = recipes.validate({})
    for _ in range(200):
        p = m.propose(best, [])
        cand = best
        for k, v in p["changes"].items():
            cand = recipes.set_value(cand, k, v)
        assert recipes.validate(cand) == cand


def test_llm_proposer_is_validated_and_falls_back():
    good = llm.register_callable(lambda p, s: json.dumps({"description": "try trees",
                                                           "changes": {"forecast.model": "hgb",
                                                                       "forecast.ewma_alpha": 7.0,
                                                                       "not.a.knob": 1}}), "fake")
    p = LLMProposer(good, "program", fast_only=True).propose(recipes.validate({}), [])
    assert p["changes"] == {"forecast.model": "hgb", "forecast.ewma_alpha": 0.95}      # clamped, unknown dropped
    bad = llm.register_callable(lambda p, s: "not json at all", "bad")
    p = LLMProposer(bad, "program", fast_only=True).propose(recipes.validate({}), [])
    assert p["proposer"] == "mutate(fallback)" and p["changes"]
    llm._registered = None


def test_recipe_validation():
    r = recipes.validate({"forecast": {"model": "hgb", "features": ["lag1", "bogus"]}})
    assert r["forecast"]["features"] == ["lag1"]
    with pytest.raises(recipes.RecipeError):
        recipes.validate({"forecast": {"model": "transformer"}})
    with pytest.raises(recipes.RecipeError):
        recipes.validate({"nonsense": {}})
    assert recipes.recipe_hash({}) == recipes.recipe_hash(recipes.DEFAULTS)
