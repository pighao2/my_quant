# 文件名: app.py
# Flask 主应用 — 界面框架 + AI分析模块 + 多对话管理

import json
import os
import uuid
import sqlite3
import requests
from datetime import datetime
from flask import Flask, render_template, request, jsonify

from config import DB_PATH, DEEPSEEK_API_KEY, DEEPSEEK_API_BASE, DEEPSEEK_MODEL, AI_MODELS

app = Flask(__name__)

# ── 对话数据持久化 ────────────────────────────────────
CONVERSATIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "conversations.json")

def load_conversations():
    """从JSON文件加载所有对话"""
    if not os.path.exists(CONVERSATIONS_FILE):
        return {}
    try:
        with open(CONVERSATIONS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}

def save_conversations(convs):
    """保存所有对话到JSON文件"""
    with open(CONVERSATIONS_FILE, 'w', encoding='utf-8') as f:
        json.dump(convs, f, ensure_ascii=False, indent=2)

def auto_title(text):
    """根据用户首条消息自动生成对话标题"""
    title = text.strip().replace('\n', ' ')[:30]
    return title if len(title) < 30 else title[:27] + '...'

# ── 系统提示词 ────────────────────────────────────────
SYSTEM_PROMPT = """你是一个金融数据分析助手，可以访问本地SQLite数据库中的A股市场真实数据。
严格只回答用户明确提出的问题，不要主动扩展分析范围或添加用户未要求的内容。

## 数据库表结构

### 1. stock_list — 股票基本信息
| 字段 | 说明 |
|------|------|
| ts_code | 股票代码（如 '600519.SH'） |
| symbol | 股票简称（如 '600519'） |
| name | 股票名称（如 '贵州茅台'） |
| area | 地区 |
| industry | 行业 |
| list_date | 上市日期（YYYYMMDD） |

### 2. stock_daily — 日线行情数据
| 字段 | 说明 |
|------|------|
| ts_code | 股票代码 |
| trade_date | 交易日期（YYYYMMDD） |
| open / high / low / close | 开/高/低/收 |
| pre_close | 前收盘价 |
| change | 涨跌额 |
| pct_chg | 涨跌幅（%） |
| vol | 成交量（手） |
| amount | 成交额（千元） |

### 3. rps_daily — RPS相对价格强度
| 字段 | 说明 |
|------|------|
| ts_code | 股票代码 |
| trade_date | 交易日期 |
| rps_5/10/20/50/120/250 | 各周期RPS值（0-100） |

### 4. phase2_stocks — 第二阶段股票筛选结果
| 字段 | 说明 |
|------|------|
| ts_code | 股票代码 |
| trade_date | 交易日期 |
| close / ma50 / ma150 / ma200 | 收盘价与均线 |
| rps_50 | 50日RPS |
| high_52w / low_52w | 52周最高/最低价 |
| avg_vol_20 | 20日均量 |
| pct_from_high | 距52周高点距离（%） |
| gain_from_low | 较52周低点涨幅（%） |

## 工具
使用 query_database(sql) 执行只读SQL查询，仅限SELECT语句，每次最多返回500行。"""

# ── 数据库查询工具 ────────────────────────────────────
MAX_QUERY_ROWS = 500

def query_database(sql: str) -> str:
    sql_stripped = sql.strip()
    sql_upper = sql_stripped.upper()
    if not (sql_upper.startswith('SELECT') or sql_upper.startswith('PRAGMA')):
        return json.dumps({"error": "只允许执行SELECT或PRAGMA查询"}, ensure_ascii=False)
    try:
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(sql_stripped)
        rows = cursor.fetchmany(MAX_QUERY_ROWS + 1)
        conn.close()
        if not rows:
            return json.dumps({"result": [], "message": "查询无结果"}, ensure_ascii=False)
        truncated = len(rows) > MAX_QUERY_ROWS
        if truncated:
            rows = rows[:MAX_QUERY_ROWS]
        result = [dict(row) for row in rows]
        output = {"result": result, "row_count": len(result)}
        if truncated:
            output["warning"] = f"结果已截断，仅显示前{MAX_QUERY_ROWS}行"
        return json.dumps(output, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)

# ── DeepSeek API 调用 ─────────────────────────────────
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "query_database",
            "description": "查询SQLite数据库中的A股市场数据。只接受SELECT语句，返回JSON格式的查询结果。数据库包含stock_list(股票基本信息)、stock_daily(日线行情)、rps_daily(RPS动量值)、phase2_stocks(第二阶段选股结果)四张表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "要执行的SQL SELECT查询语句"
                    }
                },
                "required": ["sql"]
            }
        }
    }
]

def call_deepseek(messages, model=DEEPSEEK_MODEL):
    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "messages": messages,
        "tools": TOOLS,
        "temperature": 0.3,
        "max_tokens": 4096,
        "stream": False
    }
    resp = requests.post(
        f"{DEEPSEEK_API_BASE}/chat/completions",
        headers=headers,
        json=payload,
        timeout=120
    )
    if resp.status_code != 200:
        raise Exception(f"API错误 {resp.status_code}: {resp.text}")
    return resp.json()

# ── 路由：页面 ────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html', models=AI_MODELS)

@app.route('/api/models')
def get_models():
    return jsonify(AI_MODELS)

# ── 路由：对话管理 ────────────────────────────────────
@app.route('/api/conversations', methods=['GET'])
def list_conversations():
    """获取所有对话列表（不含消息内容）"""
    convs = load_conversations()
    result = []
    for cid, c in convs.items():
        result.append({
            "id": cid,
            "title": c.get("title", "新对话"),
            "created_at": c.get("created_at", ""),
            "updated_at": c.get("updated_at", ""),
            "model": c.get("model", DEEPSEEK_MODEL),
        })
    result.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return jsonify(result)

@app.route('/api/conversations', methods=['POST'])
def create_conversation():
    """创建新对话"""
    conv_id = f"conv_{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
    now = datetime.now().isoformat()
    convs = load_conversations()
    convs[conv_id] = {
        "id": conv_id,
        "title": "新对话",
        "created_at": now,
        "updated_at": now,
        "model": DEEPSEEK_MODEL,
        "messages": []
    }
    save_conversations(convs)
    return jsonify({
        "id": conv_id,
        "title": "新对话",
        "created_at": now,
        "updated_at": now,
        "model": DEEPSEEK_MODEL,
    })

@app.route('/api/conversations/<conv_id>', methods=['GET'])
def get_conversation(conv_id):
    """获取指定对话的完整内容"""
    convs = load_conversations()
    conv = convs.get(conv_id)
    if not conv:
        return jsonify({"error": "对话不存在"}), 404
    return jsonify({
        "id": conv["id"],
        "title": conv.get("title", "新对话"),
        "created_at": conv.get("created_at", ""),
        "updated_at": conv.get("updated_at", ""),
        "model": conv.get("model", DEEPSEEK_MODEL),
        "messages": conv.get("messages", []),
    })

@app.route('/api/conversations/<conv_id>', methods=['DELETE'])
def delete_conversation(conv_id):
    """删除指定对话"""
    convs = load_conversations()
    if conv_id not in convs:
        return jsonify({"error": "对话不存在"}), 404
    del convs[conv_id]
    save_conversations(convs)
    return jsonify({"ok": True})

# ── 辅助：将存储的消息列表转为 DeepSeek API 格式 ──────
def build_messages_from_store(stored_messages):
    """从 conversations.json 中的消息列表构建 API 消息数组"""
    result = [{"role": "system", "content": SYSTEM_PROMPT}]
    for msg in stored_messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "tool":
            result.append({
                "role": "tool",
                "tool_call_id": msg.get("tool_call_id", ""),
                "content": content
            })
        elif role == "assistant":
            m = {"role": "assistant", "content": content}
            if msg.get("tool_calls"):
                m["tool_calls"] = msg["tool_calls"]
            if msg.get("reasoning_content"):
                m["reasoning_content"] = msg["reasoning_content"]
            result.append(m)
        else:
            result.append({"role": "user", "content": content})
    return result

# ── 路由：AI 对话 ─────────────────────────────────────
@app.route('/api/chat', methods=['POST'])
def chat():
    """AI 对话接口 — 从服务端对话存储读取历史，保证工具调用上下文完整"""
    data = request.get_json()
    user_message = data.get('message', '')
    model = data.get('model', DEEPSEEK_MODEL)
    conv_id = data.get('conversation_id', None)

    if not user_message:
        return jsonify({"error": "消息不能为空"}), 400

    # 从服务端持久化存储加载完整对话历史（含之前所有的 tool_calls 和 tool results）
    stored_messages = []
    if conv_id:
        convs = load_conversations()
        conv = convs.get(conv_id)
        if conv:
            stored_messages = conv.get("messages", [])

    messages = build_messages_from_store(stored_messages)
    messages.append({"role": "user", "content": user_message})

    try:
        response = call_deepseek(messages, model=model)
        choice = response['choices'][0]

        tool_calls_list = []
        max_tool_rounds = 3
        round_count = 0
        while choice.get('finish_reason') == 'tool_calls' and round_count < max_tool_rounds:
            round_count += 1
            tool_calls = choice['message'].get('tool_calls', [])
            messages.append(choice['message'])
            assistant_msg = {
                "role": "assistant",
                "content": choice['message'].get('content') or "",
                "tool_calls": tool_calls
            }
            if choice['message'].get('reasoning_content'):
                assistant_msg["reasoning_content"] = choice['message']['reasoning_content']
            tool_calls_list.append(assistant_msg)

            for tool_call in tool_calls:
                func_name = tool_call['function']['name']
                func_args = json.loads(tool_call['function']['arguments'])
                if func_name == 'query_database':
                    result = query_database(func_args.get('sql', ''))
                else:
                    result = json.dumps({"error": f"未知工具: {func_name}"})
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call['id'],
                    "content": result
                })
                tool_calls_list.append({
                    "role": "tool",
                    "tool_call_id": tool_call['id'],
                    "content": result
                })

            response = call_deepseek(messages, model=model)
            choice = response['choices'][0]

        final_content = choice['message'].get('content') or choice['message'].get('reasoning_content') or ''

        # ── 持久化到 conversations.json ──
        if conv_id:
            convs = load_conversations()
            conv = convs.get(conv_id)
            if conv:
                if len(conv.get("messages", [])) == 0:
                    conv["title"] = auto_title(user_message)
                conv["messages"].append({"role": "user", "content": user_message})
                for tc in tool_calls_list:
                    conv["messages"].append(tc)
                final_msg = {"role": "assistant", "content": final_content}
                if choice['message'].get('reasoning_content'):
                    final_msg["reasoning_content"] = choice['message']['reasoning_content']
                conv["messages"].append(final_msg)
                conv["updated_at"] = datetime.now().isoformat()
                conv["model"] = model
                save_conversations(convs)

        return jsonify({"response": final_content, "model": model})

    except Exception as e:
        return jsonify({"error": f"AI服务异常: {str(e)}"}), 500

# ── 启动入口 ──────────────────────────────────────────
if __name__ == '__main__':
    print("🚀 数据分析系统启动中...")
    print(f"📍 请打开浏览器访问: http://localhost:5000")
    app.run(debug=True, host='127.0.0.1', port=5000)
