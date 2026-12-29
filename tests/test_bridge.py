import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

BRIDGE = Path(__file__).resolve().parents[1] / "utilities" / "agent-bridge"
serve = runpy.run_path(str(BRIDGE))["serve"]


INIT = {"jsonrpc": "2.0", "id": 0, "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                   "clientInfo": {"name": "fixture", "version": "1"}}}
READY = {"jsonrpc": "2.0", "method": "notifications/initialized"}
META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {}}


def rpc(number, method, **params):
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params}


def invoke(number, tool, **args):
    return rpc(number, "tools/call", name="unify_" + tool, arguments=args)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()

    def exchange(self, *messages):
        lines = [m if isinstance(m, bytes) else json.dumps(m).encode() for m in messages]
        stdin = io.TextIOWrapper(io.BytesIO(b"\n".join(lines) + b"\n"))
        with stdin, patch("sys.stdin", stdin), patch("sys.stdout", new_callable=io.StringIO) as out:
            serve(self.client)
        self.assertNotIn("PRIVATE", out.getvalue())
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_legacy_handshake_and_tool_list(self):
        replies = self.exchange(invoke(9, "trigger", name="first"), INIT, invoke(1, "status"),
                                READY, rpc("two", "ping"), rpc(3, "tools/list"))
        self.assertEqual([m["id"] for m in replies], [9, 0, 1, "two", 3])
        self.assertIn("error", replies[0])
        self.assertEqual(replies[1]["result"]["protocolVersion"], "2025-11-25")
        self.assertIn("error", replies[2])
        self.assertEqual(replies[3]["result"], {})
        tools = replies[4]["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["unify_status", "unify_jobs", "unify_trigger"])
        self.assertTrue(all(t["inputSchema"]["additionalProperties"] is False for t in tools))
        self.assertFalse(tools[2]["annotations"]["readOnlyHint"])
        self.client.assert_not_called()

    def test_modern_discovery_version_and_inline_call(self):
        self.client.return_value = {"ready": True, "location": "PRIVATE"}
        replies = self.exchange(
            rpc(1, "server/discover", _meta=META),
            rpc(2, "tools/call", name="unify_status", _meta={"io.modelcontextprotocol/clientCapabilities": {}}),
            rpc(3, "tools/call", name="unify_status", _meta={**META, "io.modelcontextprotocol/protocolVersion": "2040-01-01"}),
            rpc(4, "tools/call", name="unify_status", _meta=META))
        self.assertIn("2026-07-28", replies[0]["result"]["supportedVersions"])
        self.assertEqual(replies[1]["error"]["code"], -32602)
        self.assertEqual(replies[2]["error"]["code"], -32022)
        self.assertEqual(replies[3]["result"]["resultType"], "complete")
        self.client.assert_called_once_with({"op": "status"})

    def test_service_requests_and_output_projection(self):
        status = {"ready": True, "version": "0.1.0", "session_available": True,
                  "scheduled_jobs_available": False, "free_gib": 3}
        job = {"name": "daily-2", "status": "running", "allow_mcp": True, "paused": False,
               "daily": "08:15", "last_id": "j123-4"}
        record = {**job, "argv": ["PRIVATE"], "logs": "PRIVATE", "every": None}
        self.client.side_effect = [{**status, "device": "PRIVATE"}, {"jobs": [record]}, record]
        replies = self.exchange(INIT, READY, invoke(1, "status"), invoke(2, "jobs"),
                                invoke(3, "trigger", name="daily-2"))
        self.assertEqual(self.client.call_args_list, [call({"op": "status"}), call({"op": "jobs"}),
                                                      call({"op": "trigger", "name": "daily-2"})])
        self.assertEqual([json.loads(r["result"]["content"][0]["text"]) for r in replies[1:]],
                         [status, {"jobs": [job]}, job])

    def test_unadvertised_tools_and_invalid_arguments_never_dispatch(self):
        notification = invoke(1, "trigger", name="daily")
        del notification["id"]
        invalid = [invoke(i, "trigger", name=value) for i, value in
                   enumerate(["", "../bad", "a\n", "-option", "a b", "a" * 65, [], None], 1)]
        replies = self.exchange(INIT, READY, notification, *invalid,
                                invoke(9, "trigger", name="daily", argv=["extra"]),
                                invoke(10, "jobs", command="extra"), invoke(11, "shell"),
                                invoke(12, "trigger"), rpc(13, "tools/call", name=[]),
                                rpc(14, "tools/call", name="unify_status", arguments=[]))
        self.assertEqual(len(replies), 15)
        self.assertTrue(all("error" in r or r["result"]["isError"] for r in replies[1:]))
        self.client.assert_not_called()

    def test_ambiguous_or_oversized_frames_never_start_a_job(self):
        valid = invoke(1, "trigger", name="example")
        ambiguous = json.dumps(valid).replace('"example"', '"ignored", "name": "example"')
        oversized = b" " * 65537 + json.dumps(valid).encode()
        replies = self.exchange(INIT, READY, ambiguous.encode(), oversized,
                                {**valid, "result": {}}, rpc(2, "ping"))
        self.assertEqual([r["error"]["code"] for r in replies[1:4]], [-32700, -32700, -32600])
        self.assertEqual(replies[-1]["result"], {})
        self.client.assert_not_called()

    def test_malformed_messages_and_backend_denials(self):
        self.client.side_effect = [PermissionError("PRIVATE"), {"jobs": [{"name": "x", "status": "PRIVATE"}]}]
        replies = self.exchange(b"\xff", b"{", [], rpc(True, "ping"), INIT, READY, rpc(1, "other"),
                                invoke(2, "trigger", name="denied"), invoke(3, "jobs"))
        self.assertEqual([r["error"]["code"] for r in replies[:4]], [-32700, -32700, -32600, -32600])
        self.assertEqual(replies[5]["error"]["code"], -32601)
        self.assertTrue(all(r["result"]["isError"] for r in replies[6:]))


class ScriptTests(unittest.TestCase):
    def test_local_config_and_dispatch_with_substitute_utilities(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve() / "fixture project" / "utilities"
            folder.mkdir(parents=True)
            bridge = folder / BRIDGE.name
            shutil.copy2(BRIDGE, bridge)
            for command in ("fleet", "runon"):
                script = folder / command
                script.write_text("""#!/bin/sh
set -eu
[ "$UNIFY_DIR" = "$PWD" ]
[ -z "${BASH_ENV:-}" ]
case "$PATH" in *untrusted*) exit 1 ;; esac
echo PRIVATE >&2
case "${0##*/} $*" in
    'fleet --json') echo '{"ready":true,"device":"PRIVATE"}' ;;
    'runon list --json') echo '{"jobs":[{"name":"fixture","status":"idle","allow_mcp":true,"logs":"PRIVATE"}]}' ;;
    'runon trigger fixture') echo '{"name":"fixture","status":"queued","id":"PRIVATE"}' ;;
    *) exit 1 ;;
esac
""")
                script.chmod(0o755)

            config = subprocess.run([sys.executable, bridge, "--config"], text=True, capture_output=True,
                                    check=True, timeout=5)
            local = json.loads(config.stdout)["mcpServers"]["unify"]
            self.assertTrue(Path(local["command"]).is_absolute())
            self.assertEqual(local["args"][-1], str(bridge))
            env = {**os.environ, "UNIFY_DIR": "untrusted", "PATH": "/untrusted", "BASH_ENV": "untrusted"}
            calls = [INIT, READY, invoke(1, "status"), invoke(2, "jobs"),
                     invoke(3, "trigger", name="fixture"), invoke(4, "trigger", name="denied")]
            reply = subprocess.run([local["command"], *local["args"]], text=True, capture_output=True,
                                   check=True, timeout=5, env=env, input="".join(json.dumps(m) + "\n" for m in calls))
            self.assertEqual(reply.stderr, "")
            self.assertNotIn("PRIVATE", reply.stdout)
            results = [json.loads(line)["result"] for line in reply.stdout.splitlines()]
            self.assertEqual([r["isError"] for r in results[1:]], [False, False, False, True])
            self.assertEqual(json.loads(results[3]["content"][0]["text"]), {"name": "fixture", "status": "queued"})
