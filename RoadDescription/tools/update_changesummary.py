"""Refresh the Git history section, preserving the engineering handover notes."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess

SUMMARY = Path(__file__).resolve().parents[1] / "changesummary.txt"
BEGIN = "----- Git 提交记录开始 -----"
END = "----- Git 提交记录结束 -----"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="仅检查记录是否已覆盖当前 HEAD")
    args = parser.parse_args()
    old = SUMMARY.read_text(encoding="utf-8")
    if old.count(BEGIN) != 1 or old.count(END) != 1 or old.index(BEGIN) > old.index(END):
        parser.error("请保留文件中的 Git 提交记录起止标记")
    history = subprocess.check_output(
        ["git", "-C", str(SUMMARY.parent), "log", "--reverse", "--topo-order",
         "--no-decorate", "--no-notes", "--no-show-signature", "--format=%as  %h  %s", "HEAD"],
        encoding="utf-8",
    )
    before, section = old.split(BEGIN)
    _, after = section.split(END)
    updated = before + BEGIN + "\n" + history + END + after
    if args.check:
        if old != updated:
            parser.exit(1, "提交记录待刷新，请运行本脚本（不带 --check）。\n")
    elif old != updated:
        SUMMARY.write_text(updated, encoding="utf-8")
    print(f"已核对 {len(history.splitlines())} 条提交记录。")


if __name__ == "__main__":
    main()
