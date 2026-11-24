import json
import os

import requests

BASE_URL = "https://api.helloltq.dpdns.org/v1"
MODEL = "deepseek-v4.1-flash-1017"
HISTORY_FILE = "chat_history.json"
SYSTEM_PROMPT = "你是一个耐心、简短回答问题的助手。"


def get_reply(data):
    """从大模型回来的字典里只取正文；取不到就回 None，绝不报错。"""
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
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(messages, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print("这次没存上：", e)


def main():
    api_key = input("把你的令牌粘贴进来（粘贴后按回车，不会显示在文件里）：").strip()
    if not api_key:
        print("没粘贴令牌，先去拿一个再来。")
        return

    # 先读回上次的记录：有，就接着聊；没有，就从一句话的设定开始。
    messages = load_history()
    if len(messages) > 1:
        print("读回了上次的记录，里面有", len(messages), "条消息，接着聊吧。")
    print("开始聊天吧，直接打字就行，输入 退出 就结束。")
    while True:
        question = input("你：").strip()
        if question == "退出":
            print("聊天结束，记录已经存好了，下次打开接着聊。")
            break
        if not question:
            continue

        # 先把这句人话记进对话记录，再把整份记录发过去。
        messages.append({"role": "user", "content": question})
        reply = ask(api_key, messages)
        if reply is None:
            # 这轮没拿到回答：把刚记进去的那句人话撤下来，
            # 免得一句没回音的问题留在记录里，干扰下一轮。
            messages.pop()
            print("这轮没拿到回答，原因上面已经印了，再问一次就行。")
            continue

        # 模型的回答也要记进去，下一轮它才能“记得”自己说过什么。
        messages.append({"role": "assistant", "content": reply})
        # 每轮聊完就存一次：程序随时关，记忆都不会丢。
        save_history(messages)
        print("大模型：")
        print(reply)


if __name__ == "__main__":
    main()
