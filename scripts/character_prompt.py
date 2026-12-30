"""Interactive Windows launcher. Resource paths come from the local environment."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from wuwa_story.cli import main


def pick(prompt, options, default):
    while True:
        answer = input(prompt).strip() or default
        if answer in options:
            return options[answer]
        print("请输入列表中的数字。")


def start():
    name = input("请输入角色名（例如今汐）或说话人数字 ID：").strip()
    if not name:
        return
    mode = pick("1 仅音频   2 音频和台词   3 音频和试听页   4 全部   5 仅台词\n选择输出 [4]：",
                {"1": [], "2": ["--text"], "3": ["--html"], "4": ["--text", "--html"],
                 "5": ["--text-only"]}, "4")
    gender = pick("1 全部   2 女漂视角   3 男漂视角\n选择版本 [1]：",
                  {"1": "all", "2": "female", "3": "male"}, "1")
    print("正在读取剧情流程和语音配置…", flush=True)
    flag = "--speaker-id" if name.isdecimal() else "--character"
    main(["export-character", flag, name, "--gender", gender, *mode])


if __name__ == "__main__":
    start()
