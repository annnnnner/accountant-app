import subprocess
import sys
from pathlib import Path


TEST_SCRIPTS = [
    "test_upload_voice.py",
    "test_upload_voice_settle.py",
]


def enable_utf8_console() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def run_one(script_name: str, project_dir: Path) -> tuple[bool, str]:
    script_path = project_dir / script_name
    if not script_path.exists():
        return False, f"{script_name}: 文件不存在"

    print(f"\n===== 开始执行: {script_name} =====")
    proc = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    print(proc.stdout.rstrip() or "(无标准输出)")
    if proc.stderr.strip():
        print("\n[stderr]")
        print(proc.stderr.rstrip())

    ok = proc.returncode == 0
    if ok:
        print(f"===== {script_name} 通过 =====")
        return True, f"{script_name}: 通过"

    print(f"===== {script_name} 失败 (exit={proc.returncode}) =====")
    return False, f"{script_name}: 失败 (exit={proc.returncode})"


def main() -> int:
    enable_utf8_console()
    project_dir = Path(__file__).resolve().parent
    print("开始执行回归测试总入口...")

    passed = 0
    failed = 0
    details: list[str] = []

    for script in TEST_SCRIPTS:
        ok, msg = run_one(script, project_dir)
        details.append(msg)
        if ok:
            passed += 1
        else:
            failed += 1

    print("\n===== 回归测试汇总 =====")
    print(f"总数: {len(TEST_SCRIPTS)}")
    print(f"通过: {passed}")
    print(f"失败: {failed}")
    for item in details:
        print(f"- {item}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
