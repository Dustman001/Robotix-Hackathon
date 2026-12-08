"""Stand-in for the ``claude`` CLI used by unit tests.

Behaviour is chosen by environment variables:

* ``FAKE_CLAUDE_MODE``: ok, no_credential, usage_limit, rate_limit, rate_limit_once, sleep,
  invalid, nonjson
* ``FAKE_CLAUDE_OUTPUT``: JSON for ``structured_output`` in ``ok`` mode
* ``FAKE_CLAUDE_LOG``: file to which argv and stdin length are appended (one JSON line per call)
"""

import json
import os
import sys
import time

USAGE = {
    "input_tokens": 3,
    "cache_creation_input_tokens": 100,
    "cache_read_input_tokens": 0,
    "output_tokens": 7,
}


def _emit(result: dict[str, object], stream: bool) -> None:
    """Print a result as ``--output-format json`` (one object) or stream-json (lines)."""
    if stream:
        print(json.dumps({"type": "system", "subtype": "init"}))
        print(json.dumps({"type": "assistant", "message": {"content": []}}))
        print(json.dumps({"type": "result", **result}))
    else:
        print(json.dumps(result))


def main() -> None:
    stdin = sys.stdin.buffer.read().decode("utf-8")
    stream = "--input-format" in sys.argv and sys.argv[sys.argv.index("--input-format") + 1] == "stream-json"
    images = 0
    text_len = len(stdin)
    if stream:
        message = json.loads(stdin.strip().splitlines()[0])
        content = message["message"]["content"]
        images = sum(1 for c in content if c["type"] == "image")
        text_len = sum(len(c["text"]) for c in content if c["type"] == "text")
    log = os.environ.get("FAKE_CLAUDE_LOG")
    calls = 0
    if log:
        if os.path.exists(log):
            with open(log, encoding="utf-8") as fh:
                calls = sum(1 for _ in fh)
        with open(log, "a", encoding="utf-8") as fh:
            entry = {"argv": sys.argv[1:], "stdin_len": text_len, "images": images, "stream": stream}
            fh.write(json.dumps(entry) + "\n")

    mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
    if mode == "sleep":
        time.sleep(30)
    if mode == "nonjson":
        print("not json")
        return
    if mode == "no_credential":
        _emit({"is_error": True, "api_error": "no_credential", "result": "Not logged in"}, stream)
        return
    if mode == "usage_limit":
        _emit({"is_error": True, "api_error": "usage_limit_reached", "api_error_status": 429}, stream)
        return
    if mode == "rate_limit" or (mode == "rate_limit_once" and calls == 0):
        _emit({"is_error": True, "api_error": "rate_limit", "api_error_status": 429}, stream)
        return
    if mode == "invalid":
        _emit({"is_error": False, "structured_output": {"unexpected": 1}}, stream)
        return
    output = json.loads(os.environ.get("FAKE_CLAUDE_OUTPUT", '{"ok": true}'))
    _emit(
        {"is_error": False, "structured_output": output, "result": json.dumps(output), "usage": USAGE},
        stream,
    )


if __name__ == "__main__":
    main()
