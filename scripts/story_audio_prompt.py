"""Select a quest or an existing reading JSON and export its voices in order."""
from character_prompt import main, pick


def start():
    source = input("输入任务 ID，或拖入 export-recap 导出的任务 JSON：").strip().strip('"')
    if not source:
        return
    gender = pick("1 女漂视角   2 男漂视角\n选择版本 [1]：", {"1": "female", "2": "male"}, "1")
    flag = "--quest-id" if source.isdecimal() else "--story"
    command = ["export-voice", flag, source, "--gender", gender]
    print("段号 / 事件数 / 首句")
    main([*command, "--list-segments"])
    segment = input("输入段号，直接回车导出整个任务，输入 q 退出：").strip()
    if segment.lower() == "q":
        return
    if segment:
        command.extend(["--segment", segment])
    main(command)


if __name__ == "__main__":
    start()
