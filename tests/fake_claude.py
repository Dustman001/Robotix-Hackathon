"""Stand-in for the ``claude`` CLI used by unit tests.

Behaviour is chosen by environment variables:

* ``FAKE_CLAUDE_MODE``: ok | no_credential | rate_limit | rate_limit_once | sleep | invalid | nonjson
* ``FAKE_CLAUDE_OUTPUT``: JSON for ``structured_output`` in ``ok`` mode
* ``FAKE_CLAUDE_LOG``: file to which argv and stdin length are appended (one JSON line per call)
"""

import json
import os
import sys
import time


def main() -> None:
    stdin = sys.stdin.buffer.read().decode("utf-8")
    log = os.environ.get("FAKE_CLAUDE_LOG")
    calls = 0
    if log:
        if os.path.exists(log):
            with open(log, encoding="utf-8") as fh:
                calls = sum(1 for _ in fh)
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"argv": sys.argv[1:], "stdin_len": len(stdin)}) + "\n")

    mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
    if mode == "sleep":
        time.sleep(30)
    if mode == "nonjson":
        print("not json")
        return
    if mode == "no_credential":
        print(json.dumps({"is_error": True, "api_error": "no_credential", "result": "Not logged in"}))
        return
    if mode == "rate_limit" or (mode == "rate_limit_once" and calls == 0):
        print(json.dumps({"is_error": True, "api_error": "rate_limit", "api_error_status": 429}))
        return
    if mode == "invalid":
        print(json.dumps({"is_error": False, "structured_output": {"unexpected": 1}}))
        return
    output = json.loads(os.environ.get("FAKE_CLAUDE_OUTPUT", '{"ok": true}'))
    print(json.dumps({"is_error": False, "structured_output": output, "result": json.dumps(output)}))


if __name__ == "__main__":
    main()
