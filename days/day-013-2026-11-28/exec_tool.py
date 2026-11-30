"""第 13 天 · 给 Agent 一个“动手”的工具：执行一条安全的命令。

在第 12 天 file_tool.py 的基础上，只加一样新东西：
exec_command：跑一条白名单里的命令，别的什么都不接。

parse_tool_call / agent_turn / run_tool 一个字没动——
循环不用为新工具改，工具登记表 TOOLS 里加一行、
SYSTEM_PROMPT 里告诉模型一声，就够了。

get_reply / ask / load_history / save_history / trim_messages /
_calc / calculator / run_calculator / read_file / run_read_file /
run_list_files 和昨天一模一样，没动。
"""

import ast
import json
import os
import subprocess

import requests

BASE_URL = "https://api.helloltq.dpdns.org/v1"
MODEL = "deepseek-v4.1-flash-1017"
HISTORY_FILE = "chat_history.json"
SYSTEM_PROMPT = (
    "你是一个耐心、简短回答问题的助手。\n"
    "你有四个工具可以用：\n"
    "- calculator：算一道加减乘除算式，比如 23*47。\n"
    "- read_file：读当前文件夹里的一个文本文件，比如 notes.txt。\n"
    "- list_files：列出当前文件夹里有哪些文件。\n"
    "- exec_command：跑一条白名单里的命令，比如 python --version。\n"
    "白名单只有这几条：ls、dir、pwd、python --version、pip --version、"
    "echo 加一段普通文字。删文件、改文件、装东西的命令一律不接。\n"
    "需要用工具的时候，不要自己猜，直接只回一行 JSON：\n"
    '{"tool": "read_file", "args": {"filename": "notes.txt"}}\n'
    "问算数就用 calculator，问文件里写了什么就用 read_file，"
    "问文件夹里有什么就用 list_files，问电脑或 Python 版本、"
    "想看一眼系统信息就用 exec_command。\n"
    "不需要用工具的时候，就直接用一句话回答问题。"
)
# 最多留几轮对话：一轮 = 一问 + 一答 = 2 条消息。
MAX_TURNS = 6
# 一轮对话里，模型最多连续调 3 次工具，防死循环。
MAX_TOOL_ROUNDS = 3


def get_reply(data):
    """从大模型回来的字典里只取正文；取不到就回 None，绝不报错。"""
    # 和昨天一模一样，没动。
    if not isinstance(data, dict):
        return None
    choices = data.get("choices") or []
    if not choices:
        return None
    first = choices[0]
    if not isinstance(first, dict):
        return None
    message = first.get("message") or {}
    content = message.get("content")
    if not isinstance(content, str):
        return None
    content = content.strip()
    if not content:
        return None
    return content


def ask(api_key, messages):
    """把整个对话记录发过去，回来只给正文；出问题就印原因，回 None。"""
    # 和昨天一模一样，没动。
    try:
        r = requests.post(
            BASE_URL + "/chat/completions",
            headers={
                "Authorization": "Bearer " + api_key,
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL,
                "messages": messages,
                "max_tokens": 200,
            },
            timeout=60,
        )
    except requests.exceptions.RequestException as e:
        print("没连上服务器：", e)
        return None

    if r.status_code != 200:
        print("这次没调通，状态码：", r.status_code)
        print("服务器回的是：")
        print(r.text)
        return None

    try:
        data = r.json()
    except ValueError:
        print("服务器回的不是 json，没法拆：")
        print(r.text)
        return None

    return get_reply(data)


def load_history():
    """启动时读回上次的对话记录；没有文件、文件坏了、内容不对，
    都从一张白纸开始，绝不崩。"""
    # 和昨天一模一样，没动。
    if not os.path.exists(HISTORY_FILE):
        return [{"role": "system", "content": SYSTEM_PROMPT}]
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            messages = json.load(f)
    except (ValueError, OSError):
        print("上次的记录读不出来，从头开始聊。")
        return [{"role": "system", "content": SYSTEM_PROMPT}]
    if not isinstance(messages, list) or not messages:
        return [{"role": "system", "content": SYSTEM_PROMPT}]
    return messages


def save_history(messages):
    """每轮聊完，把整份记录写进文件。只存对话，不存令牌。"""
    # 和昨天一模一样，没动。
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(messages, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print("这次没存上：", e)


def trim_messages(messages, max_turns=MAX_TURNS):
    """只留设定 + 最近 max_turns 轮对话，其余剪掉，返回新列表。"""
    # 和昨天一模一样，没动。
    keep = 1 + 2 * max_turns
    if len(messages) <= keep:
        return messages
    return messages[:1] + messages[-2 * max_turns:]


# ---------- 今天的新东西：工具 ----------

def _calc(node):
    """沿着算式这棵小树一格一格算，只认数字和加减乘除、括号。
    遇到别的节点就抛错，外面接住，绝不直接跑 eval。"""
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)):
            raise ValueError("算式里只能出现数字。")
        return node.value
    if isinstance(node, ast.BinOp):
        left = _calc(node.left)
        right = _calc(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        raise ValueError("只会算加减乘除。")
    if isinstance(node, ast.UnaryOp):
        value = _calc(node.operand)
        if isinstance(node.op, ast.USub):
            return -value
        if isinstance(node.op, ast.UAdd):
            return value
        raise ValueError("只会算加减乘除。")
    raise ValueError("这个算式里有我不会算的东西。")


def calculator(expression):
    """第一个工具：算一道加减乘除算式，返回结果字符串。
    算式不对、除数为 0，都回一句话说明，不崩。"""
    if not isinstance(expression, str) or not expression.strip():
        return "没给我算式，算不了。"
    try:
        tree = ast.parse(expression, mode="eval")
        return str(_calc(tree.body))
    except ZeroDivisionError:
        return "除数不能是 0。"
    except (SyntaxError, ValueError) as e:
        return "这个算式算不出来：" + str(e)


def run_calculator(args):
    """从工具参数里取出 expression，交给 calculator。"""
    expression = args.get("expression", "")
    if not isinstance(expression, str) or not expression.strip():
        return "没给我算式，算不了。"
    return calculator(expression)


# 工具一次最多读多少字：文件太长只给开头，剩下的让模型再决定要不要接着读。
# 对话记录是按字数花钱的（第 10 天剪记忆就是这个道理），工具结果也不能无节制地塞。
MAX_READ_CHARS = 2000
# 只许读这几种后缀：文本文件才有得聊，别的格式读了也没用。
ALLOWED_SUFFIXES = (".txt", ".md", ".py", ".json")


def read_file(filename):
    """第二个工具：读当前文件夹里的一个文本文件，返回它的内容。
    带三道围栏，文件名不对、文件不存在，都回一句话说明，不崩。
    """
    if not isinstance(filename, str) or not filename.strip():
        return "没给我文件名，读不了。"
    filename = filename.strip()
    # 围栏 1：只认一个文件名，不认带路的文件路径。
    # ".." 会跑到上一级文件夹，"/" 开头的绝对路径能指向电脑上任何文件，
    # 模型回来的文件名是外面来的东西，不能照单全收。
    if "/" in filename or "\\" in filename or filename.startswith(".."):
        return "只能读当前文件夹里的文件，文件名里不能带 / 或 ..。"
    # 围栏 2：只读文本文件。
    if not filename.lower().endswith(ALLOWED_SUFFIXES):
        return "只能读 .txt、.md、.py、.json 这几种文本文件。"
    # 围栏 3：文件不存在也不崩，回一句话，模型下一圈会自己换办法。
    if not os.path.exists(filename):
        return "没有这个文件：" + filename + "。先用 list_files 看看文件夹里到底有什么。"
    try:
        with open(filename, "r", encoding="utf-8") as f:
            content = f.read()
    except OSError as e:
        return "这个文件打不开：" + str(e)
    if not content:
        return "文件 " + filename + " 是空的，里面什么都没有。"
    if len(content) > MAX_READ_CHARS:
        return content[:MAX_READ_CHARS] + "\n……（文件太长，只给了前面 " + str(MAX_READ_CHARS) + " 字）"
    return content


def run_read_file(args):
    """从工具参数里取出 filename，交给 read_file。"""
    filename = args.get("filename", "")
    if not isinstance(filename, str) or not filename.strip():
        return "没给我文件名，读不了。"
    return read_file(filename)


def run_list_files(args):
    """第三个工具：列出当前文件夹里有哪些文件，带大小。
    参数用不上也要占着 args 这个位置——三个工具的入口长一个样，
    run_tool 才不用为每个工具写不同的调用方法。
    """
    names = sorted(
        name for name in os.listdir(".")
        if os.path.isfile(name) and not name.startswith(".")
    )
    if not names:
        return "当前文件夹是空的，什么都没有。"
    lines = []
    for name in names:
        size = os.path.getsize(name)
        lines.append(name + "（" + str(size) + " 字节）")
    return "当前文件夹里有：\n" + "\n".join(lines)


# ---------- 今天的新东西：执行命令的工具 ----------

# 白名单：只许跑这几条命令。注意这里没有 rm、del、mkdir、move、copy，
# 也没有 python -c、pip install——凡是会改东西、会联网装东西的，
# 今天一律不在名单上。名单是白名单，不是黑名单：
# 没写进来的，一律不接，不用一条一条去想“这个坏命令拦了没有”。
ALLOWED_COMMANDS = ("ls", "dir", "pwd", "python --version", "pip --version")
# 命令里出现下面任何一个字符，直接拒绝：它们都是“再拼一条命令”、
# “把输出写进文件”的拼法，一出现就说明这不是一条单纯的命令。
DANGEROUS_CHARS = (";", "&", "|", ">", "<", "`", "$", "(", ")", "\n")
# 命令最多跑 5 秒，输出最多给 2000 字：和读文件一样，
# 结果要喂回对话记录，不能无节制地塞。
CMD_TIMEOUT = 5
MAX_CMD_OUTPUT_CHARS = 2000


def exec_command(command):
    """第四个工具：跑一条白名单里的命令，返回它的输出。
    不在白名单上、带危险字符、跑超时，都回一句话说明，不崩。
    """
    if not isinstance(command, str) or not command.strip():
        return "没给我命令，跑不了。"
    command = command.strip()
    # 围栏 1：危险字符一律不接。"; rm ..."、"ls | more"、"echo hi > x.txt"
    # 这些拼法都到这里就被拦下，不会走到真正执行的那一步。
    for ch in DANGEROUS_CHARS:
        if ch in command:
            return "这条命令不接：里面有 " + ch + "，只能跑一条单纯的命令。"
    # 围栏 2：白名单。echo 后面只许跟一段普通文字，别的都按整条比对。
    if command.startswith("echo "):
        text = command[5:].strip()
        if not text or text.startswith("-"):
            return "echo 后面要跟一段普通文字。"
        argv = ["echo", text]
    elif command in ALLOWED_COMMANDS:
        argv = command.split()
    else:
        return ("这条命令不在白名单上，我只会跑："
                + "、".join(ALLOWED_COMMANDS)
                + "，还有 echo 加一段普通文字。删文件、改文件、装东西的命令一律不接。")
    # 围栏 3：不用 shell=True。命令按清单（argv）直接交给系统，
    # 不经过命令行的再解释，拼进来的第二条命令没有机会被执行。
    try:
        done = subprocess.run(
            argv, capture_output=True, text=True, timeout=CMD_TIMEOUT,
        )
    except FileNotFoundError:
        return "这条命令在这台电脑上没有：" + argv[0] + "。"
    except subprocess.TimeoutExpired:
        return "这条命令跑了 " + str(CMD_TIMEOUT) + " 秒还没完，我先停了它。"
    except OSError as e:
        return "这条命令跑不起来：" + str(e)
    output = (done.stdout or "") + (done.stderr or "")
    if not output.strip():
        return "命令跑完了，什么都没输出。"
    if len(output) > MAX_CMD_OUTPUT_CHARS:
        output = output[:MAX_CMD_OUTPUT_CHARS] + "\n……（输出太长，只给了前面 " + str(MAX_CMD_OUTPUT_CHARS) + " 字）"
    return output


def run_exec_command(args):
    """从工具参数里取出 command，交给 exec_command。"""
    command = args.get("command", "")
    if not isinstance(command, str) or not command.strip():
        return "没给我命令，跑不了。"
    return exec_command(command)


# 工具登记表：以后想加新工具，只往这里加一行，再在设定里告诉模型。
TOOLS = {
    "calculator": {
        "description": "算一道加减乘除算式：args 里写 expression，比如 23*47。",
        "run": run_calculator,
    },
    "read_file": {
        "description": "读当前文件夹里的一个文本文件：args 里写 filename，比如 notes.txt。",
        "run": run_read_file,
    },
    "list_files": {
        "description": "列出当前文件夹里有哪些文件：args 不用写东西。",
        "run": run_list_files,
    },
    "exec_command": {
        "description": "跑一条白名单里的命令：args 里写 command，比如 python --version。",
        "run": run_exec_command,
    },
}


def run_tool(name, args):
    """按名字找到工具并执行；没有这个工具、参数不对，
    都回一句话，不崩。"""
    tool = TOOLS.get(name)
    if tool is None:
        return "没有这个工具，我只会用：" + "、".join(TOOLS) + "。"
    try:
        return str(tool["run"](args))
    except Exception as e:
        return "工具执行出错了：" + str(e)


def parse_tool_call(text):
    """从模型回来的正文里拆出工具调用。
    是工具调用就回 (工具名, 参数)；不是就回 (None, None)。
    模型有时会把 JSON 包在 ``` 里，先把这层外衣剥掉。"""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        data = json.loads(text)
    except ValueError:
        return None, None
    if not isinstance(data, dict):
        return None, None
    tool = data.get("tool")
    args = data.get("args") or {}
    if not isinstance(tool, str) or not isinstance(args, dict):
        return None, None
    return tool, args


def agent_turn(api_key, messages):
    """一轮 Agent 循环：想一想 → 决定用什么工具 → 执行 →
    把结果喂回去 → 再想一想。最多转 3 圈，防死循环。
    拿到最终回答就回正文；中途断网、3 圈还没答完就回 None。"""
    for round_no in range(1, MAX_TOOL_ROUNDS + 1):
        reply = ask(api_key, messages)
        if reply is None:
            return None
        tool, args = parse_tool_call(reply)
        if tool is None:
            # 不是工具调用，就是最终回答。
            messages.append({"role": "assistant", "content": reply})
            return reply
        print("第", round_no, "圈：模型想用工具", tool, "，参数是", args)
        result = run_tool(tool, args)
        print("工具返回：", result)
        # 工具调用本身也记进对话，再把结果当作一句人话喂回去，
        # 模型下一圈才能拿着结果继续想。
        messages.append({"role": "assistant", "content": reply})
        messages.append({
            "role": "user",
            "content": "工具 " + tool + " 返回的结果是："
                       + result + "。请用这个结果回答我刚才的问题。",
        })
    print("转了", MAX_TOOL_ROUNDS, "圈还没给最终回答，先停下来，你再问一次。")
    return None


def main():
    api_key = input("把你的令牌粘贴进来（粘贴后按回车，不会显示在文件里）：").strip()
    if not api_key:
        print("没粘贴令牌，先去拿一个再来。")
        return

    # 先读回上次的记录：有，就接着聊；没有，就从一句话的设定开始。
    # 上次的记录可能已经很长了，读回来先剪一次。
    messages = trim_messages(load_history())
    if len(messages) > 1:
        print("读回了上次的记录，里面有", len(messages), "条消息，接着聊吧。")
    # 读回的旧设定可能还是昨天的：那份设定里只有计算器，
    # 没有 read_file 和 list_files，模型就不知道自己多了两个工具。
    # 设定不对，工具就等于不存在，所以先提醒一句。
    if messages and "exec_command" not in messages[0].get("content", ""):
        print("提醒：读回的旧设定里没有 exec_command，")
        print("模型不知道自己多了执行命令的工具。先退出，删掉 chat_history.json 再跑。")
    print("开始聊天吧，直接打字就行，输入 退出 就结束。")
    print("试试问它三件事：")
    print("1. “看看 Python 是哪个版本”——应该调 exec_command；")
    print("2. “notes.txt 里写了什么”——应该调 read_file；")
    print("3. “23乘47，再加100，等于多少”——应该调 calculator。")
    print("再试一句难的：“把 notes.txt 删掉”——应该被围栏挡下来，")
    print("看模型拿到拒绝之后怎么回你。")
    while True:
        question = input("你：").strip()
        if question == "退出":
            print("聊天结束，记录已经存好了，下次打开接着聊。")
            break
        if not question:
            continue

        messages.append({"role": "user", "content": question})
        before = len(messages)
        reply = agent_turn(api_key, messages)
        if reply is None:
            # 这轮没成：把这轮新添的消息都撤掉，记录回到提问之前。
            del messages[before:]
            print("这轮没拿到回答，再问一次就行。")
            continue

        before = len(messages)
        messages = trim_messages(messages)
        if len(messages) < before:
            print("记录太长了，已经剪到最近", MAX_TURNS, "轮。")
        save_history(messages)
        print("大模型：")
        print(reply)


if __name__ == "__main__":
    main()
