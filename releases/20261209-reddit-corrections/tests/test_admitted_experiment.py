"""Offline Linux lifecycle checks: fake gate/server, synthetic sleeping children, no GPU."""
import importlib.util
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "admitted_experiment.py"
SPEC = importlib.util.spec_from_file_location("admitted_experiment", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


FAKE_OLLAMA = r'''#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
runner=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"],start_new_session=True)
def identity(pid):
    raw=pathlib.Path('/proc',str(pid),'stat').read_text()
    return {'pid':pid,'start':raw[raw.rfind(')')+2:].split()[19]}
pathlib.Path(os.environ['FAKE_SERVER_PIDS']).write_text(json.dumps([identity(os.getpid()),identity(runner.pid)]))
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body=json.dumps({'version':'OFFLINE_FIXTURE'} if self.path=='/api/version' else {'models':[]}).encode()
        self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass
HTTPServer(('127.0.0.1',int(os.environ['OLLAMA_HOST'].rsplit(':',1)[1])),Handler).serve_forever()
'''


def identity_exists(identity):
    try:
        raw = Path("/proc", str(identity["pid"]), "stat").read_text()
        return raw[raw.rfind(")") + 2:].split()[19] == identity["start"]
    except (FileNotFoundError, ProcessLookupError):
        return False


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux /proc and child-subreaper lifecycle test")
class LifecycleTests(unittest.TestCase):
    def run_fixture(self, admission="allow", worker_sleep=0, signal_after_start=False):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            experiment = root / "experiment"
            experiment.mkdir()
            (root / "p0-p2-20261206").mkdir()
            fake = root / "fake_ollama.py"
            fake.write_text(FAKE_OLLAMA)
            fake.chmod(0o755)
            bindir = root / "bin"
            bindir.mkdir()
            fake_gpu = bindir / "nvidia-smi"
            fake_gpu.write_text("#!/usr/bin/env python3\nprint('OFFLINE_FIXTURE_NO_GPU')\n")
            fake_gpu.chmod(0o755)
            worker = root / "worker.py"
            worker.write_text(textwrap.dedent('''\
                import json, os, pathlib, time
                pid=os.getpid()
                raw=pathlib.Path('/proc',str(pid),'stat').read_text()
                pathlib.Path(os.environ['FAKE_WORKER_PID']).write_text(json.dumps({'pid':pid,'start':raw[raw.rfind(')')+2:].split()[19]}))
                print('OFFLINE_WORKER_STARTED',flush=True)
                time.sleep(float(os.environ['FAKE_WORKER_SLEEP']))
                '''))
            tasks = root / "tasks.json"
            tasks.write_text(json.dumps([{"name": "offline-worker", "argv": [sys.executable, str(worker)]}]))
            calls = []
            controller_started = threading.Event()

            class Gate(BaseHTTPRequestHandler):
                def handle_call(self):
                    payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                    calls.append((self.path, payload))
                    if self.path.endswith("/claim"):
                        response = {"ok": admission != "deny", "coordination_version": "OFFLINE_FIXTURE"}
                    elif self.path.endswith("/heartbeat"):
                        response = {"ok": admission != "preempt"}
                    elif self.path == "/api/ps":
                        response = {"models": []}
                    else:
                        response = {"ok": True}
                    body = json.dumps(response).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                do_GET = handle_call
                do_POST = handle_call

                def log_message(self, *args):
                    pass

            gate = ThreadingHTTPServer(("127.0.0.1", 0), Gate)
            gate_thread = threading.Thread(target=gate.serve_forever, daemon=True)
            gate_thread.start()
            with socket.socket() as temp_socket:
                temp_socket.bind(("127.0.0.1", 0))
                server_port = temp_socket.getsockname()[1]
            env = os.environ.copy()
            env.update(PATH=str(bindir) + os.pathsep + env["PATH"],
                       FAKE_SERVER_PIDS=str(root / "server-pids.json"),
                       FAKE_WORKER_PID=str(root / "worker-pid.json"),
                       FAKE_WORKER_SLEEP=str(worker_sleep),
                       OLLAMA_API_KEY="OFFLINE_DUMMY_SECRET_MUST_NOT_BE_LOGGED")
            # Sibling of the controller: cleanup must not touch it.
            sentinel = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
            controller = None
            signal_thread = None
            try:
                controller = subprocess.Popen(
                    [sys.executable, str(SCRIPT), "--root", str(experiment), "--tasks", str(tasks),
                     "--run-id", "offline", "--gate", f"http://127.0.0.1:{gate.server_port}",
                     "--port", str(server_port), "--ollama", str(fake)],
                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
                if signal_after_start:
                    def send_signal():
                        import time
                        for _ in range(100):
                            if (root / "worker-pid.json").exists():
                                controller_started.set()
                                controller.send_signal(signal.SIGTERM)
                                return
                            if controller.poll() is not None:
                                return
                            time.sleep(0.05)
                    signal_thread = threading.Thread(target=send_signal, daemon=True)
                    signal_thread.start()
                stdout, _ = controller.communicate(timeout=20)
                self.assertIsNone(sentinel.poll(), "Cleanup signaled an unrelated sibling process")
                journal = experiment / "execution" / "offline" / "execution.jsonl"
                events = [json.loads(line) for line in journal.read_text().splitlines()]
                identities = []
                if (root / "server-pids.json").exists():
                    identities += json.loads((root / "server-pids.json").read_text())
                if (root / "worker-pid.json").exists():
                    identities.append(json.loads((root / "worker-pid.json").read_text()))
                for identity in identities:
                    self.assertFalse(identity_exists(identity), f"Owned child/orphan was not reaped: {identity}")
                self.assertEqual(events[-2]["event"], "cleanup_finished")
                self.assertEqual(events[-1]["event"], "controller_exiting")
                self.assertEqual(events[-2]["remaining_owned_pids"], [])
                self.assertNotIn("OFFLINE_DUMMY_SECRET_MUST_NOT_BE_LOGGED", journal.read_text())
                return controller.returncode, events, calls, identities, controller_started.is_set(), stdout
            finally:
                if controller is not None and controller.poll() is None:
                    controller.kill()
                    controller.wait(timeout=3)
                # Emergency cleanup touches only explicitly recorded test children, with start-time checks.
                identities = []
                for file in (root / "server-pids.json", root / "worker-pid.json"):
                    if file.exists():
                        value = json.loads(file.read_text())
                        identities += value if isinstance(value, list) else [value]
                for identity in identities:
                    if identity_exists(identity):
                        try:
                            os.kill(identity["pid"], signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                sentinel.terminate()
                sentinel.wait(timeout=3)
                if signal_thread is not None:
                    signal_thread.join(timeout=2)
                gate.shutdown()
                gate.server_close()
                gate_thread.join(timeout=2)

    def test_normal_completion_reaps_server_and_detached_runner(self):
        code, events, calls, identities, _, stdout = self.run_fixture()
        self.assertEqual(code, 0, stdout)
        self.assertEqual(len(identities), 3)
        self.assertIn("tasks_finished", [e["event"] for e in events])
        self.assertEqual(sum(path.endswith("/claim") for path, _ in calls), 1)

    def test_admission_denial_never_starts_children(self):
        code, events, calls, identities, _, stdout = self.run_fixture(admission="deny")
        self.assertEqual(code, 1, stdout)
        self.assertEqual(identities, [])
        self.assertNotIn("server_ready", [e["event"] for e in events])
        self.assertNotIn("task_started", [e["event"] for e in events])

    def test_heartbeat_preemption_reaps_all_owned_children(self):
        code, events, calls, identities, _, stdout = self.run_fixture(admission="preempt", worker_sleep=60)
        self.assertEqual(code, 1, stdout)
        self.assertEqual(len(identities), 3)
        self.assertIn("admission_yield_or_error", [e["event"] for e in events])
        self.assertIn("experiment_aborted", [e["event"] for e in events])
        self.assertNotIn("tasks_finished", [e["event"] for e in events])
        self.assertGreaterEqual(sum(path.endswith("/heartbeat") for path, _ in calls), 1)

    def test_sigterm_preemption_reaps_all_owned_children(self):
        code, events, calls, identities, sent, stdout = self.run_fixture(worker_sleep=60, signal_after_start=True)
        self.assertTrue(sent)
        self.assertEqual(code, 1, stdout)
        self.assertEqual(len(identities), 3)
        self.assertIn("experiment_aborted", [e["event"] for e in events])
        self.assertNotIn("tasks_finished", [e["event"] for e in events])

    def test_completed_child_pgid_is_not_signaled_after_membership_disappears(self):
        child = mock.Mock(pid=123456)
        child.poll.return_value = 0
        child.wait.return_value = 0
        with mock.patch.object(module, "proc_table", return_value={}), \
             mock.patch.object(module.os, "killpg") as killpg, \
             mock.patch.object(module.os, "kill") as kill, \
             mock.patch.object(module.os, "waitpid", side_effect=ChildProcessError):
            module.terminate_owned([child], lambda *args, **kwargs: None)
        killpg.assert_not_called()
        kill.assert_not_called()


if __name__ == "__main__":
    unittest.main()
