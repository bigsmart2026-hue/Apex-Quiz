"""Start temporary Arena API/realtime servers and run the WebSocket smoke test."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[1]
API_PORT = 8765
REALTIME_PORT = 8766
API_HEALTH = f"http://127.0.0.1:{API_PORT}/api/health"
REALTIME_HEALTH = f"http://127.0.0.1:{REALTIME_PORT}/health"


def _start(module: str, port: int, env: dict, stdout, stderr):
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            module,
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env=env,
        stdout=stdout,
        stderr=stderr,
    )


def main() -> int:
    temp = Path(tempfile.mkdtemp(prefix="arena-smoke-"))
    db_path = temp / "arena-smoke.db"
    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": f"sqlite+aiosqlite:///{db_path.as_posix()}",
            "ARENA_ENABLED": "true",
            "ENVIRONMENT": "development",
        }
    )

    api_log = open(temp / "api.log", "w", encoding="utf-8")
    realtime_log = open(temp / "realtime.log", "w", encoding="utf-8")
    processes = []
    code = 1
    try:
        processes.append(_start("app.main:app", API_PORT, env, api_log, api_log))
        processes.append(
            _start(
                "app.arena.realtime.app:app",
                REALTIME_PORT,
                env,
                realtime_log,
                realtime_log,
            )
        )

        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if any(process.poll() is not None for process in processes):
                raise RuntimeError("An Arena server exited during startup")
            try:
                api = httpx.get(API_HEALTH, timeout=2)
                realtime = httpx.get(REALTIME_HEALTH, timeout=2)
                if api.status_code == 200 and realtime.status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("Arena servers did not become healthy")

        completed = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "arena_ws_smoke.py"),
                "--api",
                f"http://127.0.0.1:{API_PORT}/api",
                "--ws",
                f"ws://127.0.0.1:{REALTIME_PORT}/ws/arena",
            ],
            cwd=ROOT,
            timeout=120,
        )
        code = completed.returncode
    except Exception as exc:
        print(f"Arena smoke failed: {exc}", file=sys.stderr)
    finally:
        for process in processes:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if code != 0:
            print("--- api.log ---", file=sys.stderr)
            print(
                (temp / "api.log").read_text(
                    encoding="utf-8", errors="replace"
                )[-8000:],
                file=sys.stderr,
            )
            print("--- realtime.log ---", file=sys.stderr)
            print(
                (temp / "realtime.log").read_text(
                    encoding="utf-8", errors="replace"
                )[-8000:],
                file=sys.stderr,
            )
        api_log.close()
        realtime_log.close()
        shutil.rmtree(temp, ignore_errors=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
