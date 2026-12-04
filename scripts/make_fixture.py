from __future__ import annotations

import json
import shutil
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
REPO = ARTIFACTS / "demo-repo"


def git(*args: str) -> str:
    result = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def _force_remove(function, path, _exc) -> None:
    try:
        Path(path).chmod(stat.S_IWRITE)
    except OSError:
        pass
    function(path)


def main() -> None:
    ARTIFACTS.mkdir(exist_ok=True)
    if REPO.exists():
        shutil.rmtree(REPO, onerror=_force_remove)
    REPO.mkdir(parents=True)
    git("init", "-b", "main")
    git("config", "user.name", "Change Guard Demo")
    git("config", "user.email", "demo@example.com")
    (REPO / "service").mkdir()
    (REPO / "service" / "__init__.py").write_text("", encoding="utf-8")
    (REPO / "service" / "orders.py").write_text(
        "def cancel(order_id: str, reason: str = ''):\n"
        "    return {'id': order_id, 'reason': reason}\n\n\n"
        "def refund(order_id: str):\n"
        "    return {'id': order_id}\n",
        encoding="utf-8",
    )
    (REPO / "web.py").write_text(
        "from service.orders import cancel\n\n\n"
        "def cancel_route(order_id):\n"
        "    return cancel(order_id, 'user')\n",
        encoding="utf-8",
    )
    (REPO / "tests").mkdir()
    (REPO / "tests" / "test_orders.py").write_text(
        "from service.orders import cancel\n\n\n"
        "def test_cancel():\n"
        "    assert cancel('1', 'x')['id'] == '1'\n",
        encoding="utf-8",
    )
    git("add", ".")
    git("commit", "-m", "base order cancellation")
    base = git("rev-parse", "HEAD")

    (REPO / "service" / "orders.py").write_text(
        "def cancel(order_id: str):\n"
        "    return {'id': order_id, 'reason': 'removed'}\n\n\n"
        "def refund(order_id: str):\n"
        "    return {'id': order_id}\n\n\n"
        "def audit(order_id: str):\n"
        "    return {'id': order_id, 'audit': True}\n",
        encoding="utf-8",
    )
    (REPO / "web.py").write_text(
        "from service.orders import cancel\n\n\n"
        "def cancel_route(order_id):\n"
        "    return cancel(order_id)\n",
        encoding="utf-8",
    )
    git("add", ".")
    git("commit", "-m", "drop reason parameter")
    head = git("rev-parse", "HEAD")

    payload = {"repo": str(REPO), "base": base, "head": head}
    (ARTIFACTS / "demo.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()
