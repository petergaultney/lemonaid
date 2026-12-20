from lemonaid.brief import frontmatter


def test_reusing_a_block_keeps_edits_private_and_reads_changed_yaml(monkeypatch):
    calls = []
    load = frontmatter.yaml.safe_load

    def counted(source):
        calls.append(source)
        return load(source)

    monkeypatch.setattr(frontmatter.yaml, "safe_load", counted)
    block = ["contributors: [Ada]", "status: running"]
    first = frontmatter.parsed(block)
    first["contributors"].append("Grace")
    first["status"] = "done"
    assert frontmatter.parsed(block) == {"contributors": ["Ada"], "status": "running"}
    assert len(calls) == 1

    block[1] = "status: blocked"
    assert frontmatter.parsed(block)["status"] == "blocked"
