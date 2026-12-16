import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API_URL = "https://push2.eastmoney.com/api/qt/stock/get"
USER_AGENT = "ZhigengMonitor/1.0 (stock-close)"
CHINA_TZ = timezone(timedelta(hours=8))
FIELDS = "f43,f57,f58,f59,f60,f86,f169,f170,f47,f48,f47"


def load_context():
    try:
        return json.loads(os.environ.get("SIGNAL_CONTEXT", "{}"))
    except json.JSONDecodeError:
        return {}


def to_number(value):
    if value is None or value == "-" or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def fetch_quote(secid):
    query = urllib.parse.urlencode({"secid": secid, "fields": FIELDS})
    request = urllib.request.Request(
        API_URL + "?" + query,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Referer": "https://quote.eastmoney.com/",
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        raw = response.read().decode("utf-8")
    payload = json.loads(raw)
    data = payload.get("data")
    if not isinstance(data, dict):
        raise RuntimeError("行情接口没有返回 data")
    return data


def format_money(value):
    if value >= 100000000:
        return f"{value / 100000000:.2f} 亿元"
    if value >= 10000:
        return f"{value / 10000:.2f} 万元"
    return f"{value:.0f} 元"


def quote_url(secid, code):
    market = secid.split(".", 1)[0]
    if market == "1":
        return f"https://quote.eastmoney.com/sh{code}.html"
    if market == "0":
        return f"https://quote.eastmoney.com/sz{code}.html"
    return "https://quote.eastmoney.com/"


def read_now(ctx):
    value = ctx.get("now")
    if value:
        try:
            parsed = datetime.fromisoformat(str(value))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=CHINA_TZ)
            return parsed.astimezone(CHINA_TZ)
        except ValueError:
            pass
    return datetime.now(CHINA_TZ)


def main():
    ctx = load_context()
    config = ctx.get("config") or {}
    state = ctx.get("state") or {}
    secid = str(config.get("secid") or "1.600519").strip()
    if "." not in secid:
        print("config.secid 格式应为“市场.代码”，例如 1.600519 或 0.000001", file=sys.stderr)
        return 1
    try:
        data = fetch_quote(secid)
    except Exception as exc:
        print(f"获取行情失败: {exc}", file=sys.stderr)
        return 1

    code = str(data.get("f57") or secid.split(".", 1)[-1])
    name = str(data.get("f58") or code)
    price = to_number(data.get("f43"))
    previous_close = to_number(data.get("f60"))
    change = to_number(data.get("f169"))
    percent = to_number(data.get("f170"))
    timestamp = to_number(data.get("f86"))
    turnover = to_number(data.get("f48")) or 0.0
    decimals = int(to_number(data.get("f59")) or 2)
    if price is None or previous_close is None:
        print(f"行情数据不完整：{name}（{code}）没有有效价格", file=sys.stderr)
        return 1
    scale = float(10 ** decimals)
    price = price / scale
    previous_close = previous_close / scale
    change = (change / scale) if change is not None else price - previous_close
    percent = (percent / 100.0) if percent is not None else (
        (price - previous_close) / previous_close * 100 if previous_close else 0.0
    )
    now = read_now(ctx)
    if timestamp:
        trade_at = datetime.fromtimestamp(timestamp, tz=CHINA_TZ)
    else:
        trade_at = now
    same_day = trade_at.date() == now.date()
    if same_day:
        phase = "盘中" if now.hour < 15 else "今日收盘"
    else:
        phase = f"今日休市 · 最近交易日 {trade_at.strftime('%m-%d')} 收盘"
    sign = "+" if change > 0 else ""
    pct_sign = "+" if percent > 0 else ""
    title = f"{name} {code} {phase} {price:.{decimals}f} 元"
    if same_day and phase == "今日收盘":
        title = f"{name} {code} 今日收盘 {price:.{decimals}f} 元"
    body = (
        f"涨跌 {sign}{change:.{decimals}f} 元（{pct_sign}{percent:.2f}%），"
        f"昨收 {previous_close:.{decimals}f} 元，成交额 {format_money(turnover)}。"
        f"行情时间：{trade_at.strftime('%Y-%m-%d %H:%M')}（北京时间）。"
    )
    date_key = trade_at.strftime("%Y-%m-%d")
    notification = {
        "title": title,
        "body": body,
        "url": quote_url(secid, code),
        "priority": "normal",
        "tags": ["stock", code],
        "dedupeKey": f"stock:{secid}:{date_key}:{phase}",
    }
    state = {
        "secid": secid,
        "lastTradeDate": date_key,
        "lastPrice": price,
        "lastCheckedAt": ctx.get("now"),
    }
    summary = f"{name}（{code}）{phase}，{price:.{decimals}f} 元，{pct_sign}{percent:.2f}%。"
    print(
        json.dumps(
            {"notifications": [notification], "state": state, "summary": summary},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
