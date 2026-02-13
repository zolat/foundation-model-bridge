from afmb.tags import KnownTag, with_tag


def test_with_tag_merges_tags() -> None:
    tags = with_tag({"tenant": "acme"}, KnownTag.USE_CASE, "invoice")
    assert tags["tenant"] == "acme"
    assert tags["use_case"] == "invoice"
