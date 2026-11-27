"""第 11 天 · 给 Agent 第一个真正的工具。

在第 10 天 trim_history.py 的基础上，只加三样新东西：
1. 一个工具 calculator：算一道加减乘除算式。
2. parse_tool_call：从模型回来的正文里拆出“想用哪个工具、参数是什么”。
3. agent_turn：一轮 Agent 循环——问模型 → 是工具调用就执行、
   把结果喂回去再问；不是工具调用就是最终回答。

get_reply / ask / load_history / save_history / trim_messages
和昨天一模一样，没动。
"""

import ast
import json
import os

import requests

BASE_URL = "https://api.helloltq.dpdns.org/v1"
MODEL = "deepseek-v4.1-flash-1017"
HISTORY_FILE = "chat_history.json"
SYSTEM_PROMPT = (
    "你是一个耐心、简短回答问题的助手。\n"
    "你有一个工具可以用：\n"
    "- calculator：算一道加减乘除算式，比如 23*47。\n"
    "需要算数的时候，不要自己心算，直接只回一行 JSON：\n"
    '{"tool": "calculator", "args": {"expression": "23*47"}}\n'
    "不需要算数的时候，就直接用一句话回答问题。"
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


# 工具登记表：以后想加新工具，只往这里加一行，再在设定里告诉模型。
TOOLS = {
    "calculator": {
        "description": "算一道加减乘除算式：args 里写 expression，比如 23*47。",
        "run": run_calculator,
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
    print("开始聊天吧，直接打字就行，输入 退出 就结束。")
    print("试试问它一道算术题，比如：23乘47，再加100，等于多少？")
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
