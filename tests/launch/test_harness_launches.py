from lemonaid.harness import programs, resume_lines
from lemonaid.launch import harness_launches


def test_a_harness_has_a_shared_server_exactly_when_its_resume_line_can_name_one():
    channels = [f"{each.name}:x" for each in programs.every()]

    assert {c for c in channels if harness_launches.of(c).server} == {
        c for c in channels if resume_lines.of(c).server_flag
    }
