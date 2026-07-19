from src.eval.metrics import answer_contains_expected, hit_at_k, reciprocal_rank


def _chunk(source, text):
    return {"source": source, "text": text}


def test_hit_at_k_true_when_source_and_content_both_match():
    chunks = [_chunk("docs/getting_started.md", "The IP range is 34.120.0.0/16 for firewall allowlisting.")]
    assert hit_at_k(chunks, ["getting_started.md"], ["34.120.0.0/16"]) is True


def test_hit_at_k_false_when_source_matches_but_content_does_not():
    chunks = [_chunk("docs/getting_started.md", "This section is about something unrelated.")]
    assert hit_at_k(chunks, ["getting_started.md"], ["34.120.0.0/16"]) is False


def test_hit_at_k_false_when_content_matches_but_wrong_source():
    chunks = [_chunk("docs/troubleshooting.md", "The IP range is 34.120.0.0/16.")]
    assert hit_at_k(chunks, ["getting_started.md"], ["34.120.0.0/16"]) is False


def test_hit_at_k_true_when_source_constraint_is_empty():
    chunks = [_chunk("docs/anything.md", "contains the magic phrase here")]
    assert hit_at_k(chunks, [], ["magic phrase"]) is True


def test_hit_at_k_checks_any_chunk_in_list_not_just_first():
    chunks = [
        _chunk("docs/wrong.md", "irrelevant"),
        _chunk("docs/getting_started.md", "34.120.0.0/16 is the range"),
    ]
    assert hit_at_k(chunks, ["getting_started.md"], ["34.120.0.0/16"]) is True


def test_reciprocal_rank_first_position():
    chunks = [_chunk("docs/getting_started.md", "34.120.0.0/16")]
    assert reciprocal_rank(chunks, ["getting_started.md"], ["34.120.0.0/16"]) == 1.0


def test_reciprocal_rank_third_position():
    chunks = [
        _chunk("docs/a.md", "no match"),
        _chunk("docs/b.md", "no match either"),
        _chunk("docs/getting_started.md", "34.120.0.0/16"),
    ]
    assert reciprocal_rank(chunks, ["getting_started.md"], ["34.120.0.0/16"]) == 1.0 / 3


def test_reciprocal_rank_zero_when_no_match_found():
    chunks = [_chunk("docs/a.md", "irrelevant"), _chunk("docs/b.md", "also irrelevant")]
    assert reciprocal_rank(chunks, ["getting_started.md"], ["34.120.0.0/16"]) == 0.0


def test_answer_contains_expected_true_case_insensitive():
    assert answer_contains_expected("The IP Range Is 34.120.0.0/16.", ["34.120.0.0/16"]) is True


def test_answer_contains_expected_false_when_missing():
    assert answer_contains_expected("Something else entirely.", ["34.120.0.0/16"]) is False


def test_answer_contains_expected_vacuously_true_when_unspecified():
    """Used for ambiguous/unanswerable questions with no single correct phrase."""
    assert answer_contains_expected("Anything at all.", []) is True


def test_answer_contains_expected_matches_any_of_multiple_phrases():
    assert answer_contains_expected("Nexus Cloud does not currently integrate with SAP.", ["not currently integrate", "unsupported entirely"]) is True
