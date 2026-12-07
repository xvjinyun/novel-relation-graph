from __future__ import annotations

from app.nlp.alias import AliasEntry, AliasNormalizer


def test_manual_merge_normalizes_three_titles():
    normalizer = AliasNormalizer()
    normalizer.merge("林黛玉", ["颦儿", "林姑娘", "黛玉"])
    for alias in ["颦儿", "林姑娘", "黛玉", "林黛玉"]:
        assert normalizer.normalize(alias) == "林黛玉"
    assert normalizer.normalize_counts({"林黛玉": 2, "颦儿": 1, "林姑娘": 3}) == {"林黛玉": 6}


def test_auto_mining_generates_surname_candidates():
    candidates = AliasNormalizer().mine_candidates(
        ["林黛玉", "黛玉", "贾宝玉", "宝玉", "薛宝钗", "宝钗"]
    )
    pairs = {(candidate.main_name, candidate.alias) for candidate in candidates}
    assert ("林黛玉", "黛玉") in pairs
    assert ("贾宝玉", "宝玉") in pairs
    assert ("薛宝钗", "宝钗") in pairs
    assert all(candidate.source == "auto" for candidate in candidates)


def test_auto_candidate_applied_only_after_confirmation():
    normalizer = AliasNormalizer()
    candidates = normalizer.mine_candidates(["林黛玉", "黛玉"])
    assert normalizer.normalize("黛玉") == "黛玉"
    normalizer.apply_candidates(candidates)
    assert normalizer.normalize("黛玉") == "林黛玉"
    entry = normalizer.entries()[0]
    assert entry.source == "auto"
    assert entry.confirmed is False


def test_manual_overrides_auto():
    normalizer = AliasNormalizer(
        entries=[AliasEntry(main_name="林黛玉", alias="黛玉", source="auto", confirmed=False)]
    )
    normalizer.add_alias("薛黛玉", "黛玉", "manual")
    assert normalizer.normalize("黛玉") == "薛黛玉"
    assert normalizer.conflicts == []


def test_conflicting_manual_claims_are_recorded():
    normalizer = AliasNormalizer()
    normalizer.add_alias("林黛玉", "黛玉", "manual")
    normalizer.add_alias("薛黛玉", "黛玉", "manual")
    assert normalizer.normalize("黛玉") == "林黛玉"
    assert len(normalizer.conflicts) == 1
    assert normalizer.conflicts[0].rejected_main == "薛黛玉"


def test_conflicting_auto_candidate_does_not_override():
    normalizer = AliasNormalizer(
        entries=[AliasEntry(main_name="林黛玉", alias="黛玉", source="manual")]
    )
    normalizer.add_alias("薛黛玉", "黛玉", "auto")
    assert normalizer.normalize("黛玉") == "林黛玉"
    assert len(normalizer.conflicts) == 1


def test_split_removes_alias_mapping():
    normalizer = AliasNormalizer()
    normalizer.merge("林黛玉", ["颦儿"])
    assert normalizer.split("颦儿") == "林黛玉"
    assert normalizer.normalize("颦儿") == "颦儿"
    assert normalizer.split("不存在") is None


def test_unknown_name_normalizes_to_itself():
    assert AliasNormalizer().normalize("陌生人") == "陌生人"


def test_alias_chain_resolves_to_root():
    normalizer = AliasNormalizer()
    normalizer.add_alias("林黛玉", "黛玉", "manual")
    normalizer.add_alias("黛玉", "颦儿", "manual")
    assert normalizer.normalize("颦儿") == "林黛玉"


def test_json_roundtrip(tmp_path):
    normalizer = AliasNormalizer()
    normalizer.merge("林黛玉", ["颦儿", "林姑娘"])
    normalizer.add_alias("贾宝玉", "宝二爷", "auto", False)
    path = tmp_path / "aliases.json"
    normalizer.export_json(path)
    restored = AliasNormalizer.load_json_file(path)
    assert restored.to_dict() == normalizer.to_dict()
    assert restored.normalize("颦儿") == "林黛玉"
    assert restored.normalize("宝二爷") == "贾宝玉"


def test_empty_names_are_rejected():
    import pytest

    with pytest.raises(ValueError):
        AliasNormalizer().add_alias("", "别名")
