"""Lemonaid's OpenClaw plugin, run by node against a stand-in for OpenClaw's plugin API."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from lemonaid.harness.openclaw import plugin_install

KEY = "agent:main:x"
_PLUGIN = Path(plugin_install.__file__).parent / "gateway_plugin" / "index.js"

# Registers the plugin with a stand-in API, runs each step's hook, and prints what the plugin
# handed lemonaid, what each hook returned, and what it steered into or queued for a turn. A step
# is [hook, event, context]; `code` makes the stand-in lemonaid exit with that code, and `said`
# is what it prints. The stand-in steering takes text only when `steers` is true.
_HARNESS = """
import { register, finalText } from %(plugin)s;
const [settings, steps, code, said, steers] = JSON.parse(process.argv[2]);
const handlers = {};
const ran = [];
const handed = [];
const run = async (event, payload) => {
  ran.push([event, payload]);
  return { code, stdout: said, stderr: code === 2 ? "refused\\n" : "" };
};
const workflow = {
  steerActiveRun: async (input) => {
    handed.push(["steered", input]);
    return steers ? { steered: true } : { steered: false, reason: "no active run" };
  },
  enqueueNextTurnInjection: async (input) => handed.push(["queued", input]),
};
let clock = 0;
register(
  { on: (name, handler) => (handlers[name] = handler), session: { workflow } },
  settings,
  run,
  () => clock,
);
const returned = [];
for (const [hook, event, ctx, at] of steps) {
  clock = at ?? clock;
  returned.push((await handlers[hook](event, ctx)) ?? null);
}
console.log(JSON.stringify({ ran, returned, handed, final: finalText(steps[0][1].messages) }));
"""


def _run(
    tmp_path,
    steps: list,
    code: int = 0,
    docs_index: str = "",
    said: str = "",
    steers: bool = True,
) -> dict:
    if shutil.which("node") is None:
        pytest.skip("node isn't installed")
    script = tmp_path / "harness.mjs"
    script.write_text(_HARNESS % {"plugin": json.dumps(_PLUGIN.as_uri())})
    settings = {"ownEdits": str(tmp_path / "own-edits"), "docsIndex": docs_index}
    done = subprocess.run(
        ["node", str(script), json.dumps([settings, steps, code, said, steers])],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_a_turn_is_reported_when_it_starts_and_ends_with_what_the_lemon_said_last(tmp_path):
    messages = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": [{"type": "text", "text": "(quiet)"}]},
    ]
    found = _run(
        tmp_path,
        [
            [
                "agent_end",
                {"messages": messages, "success": True, "runId": "r1"},
                {"sessionKey": KEY},
                9000,
            ],
            ["llm_input", {"runId": "r2"}, {"sessionKey": KEY}, 10000],
        ],
    )

    assert found["final"] == "(quiet)"
    assert found["ran"] == [
        [
            "turn-end",
            {
                "session_key": KEY,
                "run": "r1",
                "at": 9,
                "said": "(quiet)",
                "failed": False,
                "error": "",
            },
        ],
        ["turn", {"session_key": KEY, "run": "r2", "at": 10}],
    ]


def test_a_failed_turn_is_reported_without_a_message(tmp_path):
    found = _run(
        tmp_path,
        [
            [
                "agent_end",
                {"messages": [], "success": False, "error": "rate limited"},
                {"sessionKey": KEY},
            ]
        ],
    )

    [(event, payload)] = found["ran"]
    assert (event, payload["failed"], payload["error"], payload["said"]) == (
        "turn-end",
        True,
        "rate limited",
        "",
    )


def test_a_running_turn_is_renewed_once_a_minute_from_its_tool_calls(tmp_path):
    steps = [
        ["llm_input", {"runId": "r1"}, {"sessionKey": KEY}, 0],
        ["after_tool_call", {"params": {}}, {"sessionKey": KEY}, 30000],
        ["after_tool_call", {"params": {}}, {"sessionKey": KEY}, 61000],
    ]

    assert [payload["at"] for _, payload in _run(tmp_path, steps)["ran"]] == [0, 61]


def test_a_tool_call_naming_no_watched_doc_starts_nothing(tmp_path):
    found = _run(
        tmp_path, [["before_tool_call", {"params": {"command": "ls"}}, {"sessionKey": KEY}]]
    )

    assert found == {"ran": [], "returned": [None], "handed": [], "final": ""}


def test_a_tool_call_naming_a_watched_doc_is_handed_to_lemonaid(tmp_path):
    writer = tmp_path / "own-edits" / f"openclaw-{KEY}"
    writer.mkdir(parents=True)
    (writer / "abc.doc").write_text("/srv/notes/plan.md")
    params = {"path": "/srv/notes/plan.md"}

    found = _run(
        tmp_path,
        [
            ["before_tool_call", {"params": params, "toolCallId": "c1"}, {"sessionKey": KEY}],
            [
                "after_tool_call",
                {"params": params, "toolCallId": "c1", "result": "ok"},
                {"sessionKey": KEY},
                1000,
            ],
        ],
    )

    tools = [payload for event, payload in found["ran"] if event == "tool"]
    assert [(t["hook_event_name"], t["tool_use_id"]) for t in tools] == [
        ("PreToolUse", "c1"),
        ("PostToolUse", "c1"),
    ]
    assert tools[1]["tool_response"] == "ok"


def test_a_push_lemonaid_refuses_is_blocked(tmp_path):
    found = _run(
        tmp_path,
        [["before_tool_call", {"params": {"command": "git push -q"}}, {"sessionKey": KEY}]],
        code=2,
    )

    assert found["returned"] == [{"block": True, "blockReason": "refused"}]


def test_each_command_a_session_runs_is_given_its_session_key(tmp_path):
    found = _run(
        tmp_path,
        [
            ["resolve_exec_env", {"sessionKey": KEY, "toolName": "exec"}, {"sessionKey": KEY}],
            ["resolve_exec_env", {"toolName": "exec"}, {}],
        ],
    )

    assert found["returned"] == [{"OPENCLAW_SESSION_KEY": KEY}, None]
    assert found["ran"] == []


def _index(tmp_path, *triggers: dict) -> str:
    path = tmp_path / "index.json"
    path.write_text(
        json.dumps({"/docs/prs.md": {"mtime": 1.0, "doc": {"triggers": list(triggers)}}})
    )
    return str(path)


def test_a_turn_starts_with_the_context_lemonaid_gives_it(tmp_path):
    found = _run(
        tmp_path,
        [
            [
                "before_prompt_build",
                {"prompt": "history and hi", "currentUserMessage": "hi"},
                {"sessionKey": KEY, "sessionId": "s1", "workspaceDir": "/srv"},
            ]
        ],
        docs_index=_index(tmp_path),
        said=json.dumps({"context": "Write plainly."}),
    )

    assert found["ran"] == [
        ["prompt", {"session_key": KEY, "session_id": "s1", "cwd": "/srv", "prompt": "hi"}]
    ]
    assert found["returned"] == [{"prependContext": "Write plainly."}]


def test_without_docs_a_turn_starts_nothing(tmp_path):
    found = _run(tmp_path, [["before_prompt_build", {"prompt": "hi"}, {"sessionKey": KEY}]])

    assert (found["ran"], found["returned"]) == ([], [None])


def test_only_a_tool_call_a_trigger_could_match_starts_lemonaid(tmp_path):
    index = _index(tmp_path, {"kind": "command", "pattern": r"^make release\b"})
    steps = [
        ["before_tool_call", {"params": {"command": "ls"}}, {"sessionKey": KEY}],
        ["before_tool_call", {"params": {"command": "cd x && make release"}}, {"sessionKey": KEY}],
    ]

    found = _run(tmp_path, steps, docs_index=index)

    assert [payload["tool_input"]["command"] for _, payload in found["ran"]] == [
        "cd x && make release"
    ]


def test_a_doc_given_at_a_tool_call_is_steered_into_the_turn_or_else_queued(tmp_path):
    index = _index(tmp_path, {"kind": "edit", "pattern": "*.py"})
    event = {"toolName": "write", "params": {"path": "a.py"}, "toolCallId": "c1"}
    said = json.dumps({"context": "Type everything."})

    steered = _run(
        tmp_path, [["before_tool_call", event, {"sessionKey": KEY}]], docs_index=index, said=said
    )
    queued = _run(
        tmp_path,
        [["before_tool_call", event, {"sessionKey": KEY}]],
        docs_index=index,
        said=said,
        steers=False,
    )

    text = {"sessionKey": KEY, "text": "Type everything.", "idempotencyKey": "lemonaid-docs-c1"}
    assert steered["handed"] == [["steered", text]]
    assert [kind for kind, _ in queued["handed"]] == ["steered", "queued"]
    assert steered["returned"] == [None]


def test_a_compaction_that_compacted_something_is_reported(tmp_path):
    found = _run(
        tmp_path,
        [
            ["after_compaction", {"compactedCount": 0}, {"sessionKey": KEY}],
            ["after_compaction", {"compactedCount": 12}, {"sessionKey": KEY}],
        ],
        docs_index=_index(tmp_path),
    )

    assert found["ran"] == [["compaction", {"session_key": KEY}]]


@pytest.mark.parametrize(
    ("pattern", "command"),
    [
        (r"^make release\Z", "make release"),  # \Z means nothing to JavaScript
        (r"(?i)^MAKE release", "make release"),
        (r"^make release$", "make reléase"),
        (r"^tool []ab]$", "tool a"),  # Python reads the first ] as a literal
        (r"^tool [^]ab]$", "tool c"),
        (r"^\Wmake release$", "\ufeffmake release"),  # JavaScript trims U+FEFF
    ],
)
def test_a_trigger_javascript_might_read_otherwise_starts_lemonaid(tmp_path, pattern, command):
    index = _index(tmp_path, {"kind": "command", "pattern": pattern})

    found = _run(
        tmp_path,
        [["before_tool_call", {"params": {"command": command}}, {"sessionKey": KEY}]],
        docs_index=index,
    )

    assert len(found["ran"]) == 1


def test_a_wrapped_script_starts_lemonaid_since_its_commands_are_quoted(tmp_path):
    index = _index(tmp_path, {"kind": "command", "pattern": r"^make release\b"})
    script = 'tools.exec_command({"cmd": "make release"})'

    found = _run(
        tmp_path,
        [["before_tool_call", {"params": {"input": script}}, {"sessionKey": KEY}]],
        docs_index=index,
    )

    assert len(found["ran"]) == 1


def test_a_rebuilt_prompt_gets_the_same_context_without_asking_again(tmp_path):
    def build(request):
        return [
            "before_prompt_build",
            {"currentUserMessage": "hi", "currentUserMessageId": request},
            {"sessionKey": KEY, "sessionId": "s1"},
        ]

    found = _run(
        tmp_path,
        [build("m1"), build("m1"), build("m2")],
        docs_index=_index(tmp_path),
        said=json.dumps({"context": "Write plainly."}),
    )

    assert [event for event, _ in found["ran"]] == ["prompt", "prompt"]
    assert found["returned"][1] == {"prependContext": "Write plainly."}


@pytest.mark.parametrize("index", ["stale", "missing"])
def test_an_index_lemonaid_would_rebuild_starts_lemonaid(tmp_path, index):
    path = _index(tmp_path)  # no triggers, so a fresh one would start nothing
    if index == "stale":
        os.utime(path, (0, 0))
    else:
        os.remove(path)

    found = _run(
        tmp_path,
        [["before_tool_call", {"params": {"command": "make release"}}, {"sessionKey": KEY}]],
        docs_index=path,
    )

    assert len(found["ran"]) == 1
