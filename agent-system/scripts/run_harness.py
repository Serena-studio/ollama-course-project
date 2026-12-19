"""一键跑批：环境自检 -> pytest -> 汇总。非零退出码表示不合格。"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    print("=== 进出口代理单证一致性核对助手 · 测试 Harness ===")
    print(f"Python {sys.version.split()[0]}")
    t0 = time.time()
    for mod in ("fastapi", "yaml", "httpx", "pytest", "jinja2"):
        try:
            __import__(mod)
            print(f"  [OK] 依赖 {mod}")
        except ImportError:
            print(f"  [FAIL] 缺少依赖 {mod}")
            return 1
    rc = subprocess.call([sys.executable, "-m", "pytest", "-v", "tests/"], cwd=ROOT)
    elapsed = time.time() - t0
    print(f"=== 汇总：退出码={rc} 耗时={elapsed:.2f}s ===")
    return rc


if __name__ == "__main__":
    sys.exit(main())
