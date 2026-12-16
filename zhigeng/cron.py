from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta


class CronError(ValueError):
    pass


def _parse_field(expr: str, lo: int, hi: int, name: str, wrap_7: bool = False) -> set[int]:
    text = str(expr).strip()
    if not text:
        raise CronError(f"cron 的{name}字段不能为空")
    values: set[int] = set()
    for raw_part in text.split(","):
        part = raw_part.strip()
        if not part:
            raise CronError(f"cron 的{name}字段格式错误：{text}")
        step = 1
        base = part
        if "/" in part:
            base, step_text = part.split("/", 1)
            try:
                step = int(step_text)
            except ValueError as exc:
                raise CronError(f"cron 的{name}字段步长无效：{part}") from exc
            if step <= 0:
                raise CronError(f"cron 的{name}字段步长必须大于 0")
        base = base.strip()
        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            start_text, end_text = base.split("-", 1)
            try:
                start, end = int(start_text), int(end_text)
            except ValueError as exc:
                raise CronError(f"cron 的{name}字段格式错误：{part}") from exc
        else:
            try:
                start = int(base)
            except ValueError as exc:
                raise CronError(f"cron 的{name}字段只支持数字、*、范围和步长：{part}") from exc
            end = hi if "/" in part else start
        if start < lo or end > hi or start > end:
            raise CronError(f"cron 的{name}字段超出范围（{lo}-{hi}）：{part}")
        values.update(range(start, end + 1, step))
    if wrap_7 and 7 in values:
        values.discard(7)
        values.add(0)
    if not values:
        raise CronError(f"cron 的{name}字段没有匹配值")
    return values


@dataclass(frozen=True)
class CronExpression:
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]
    dom_star: bool
    dow_star: bool
    source: str

    @classmethod
    def parse(cls, expression: str) -> "CronExpression":
        if not isinstance(expression, str):
            raise CronError("cron 必须是字符串")
        parts = expression.strip().split()
        if len(parts) != 5:
            raise CronError("cron 必须包含 5 段：分 时 日 月 周")
        minute, hour, dom, month, dow = parts
        raw_weekdays = _parse_field(dow, 0, 7, "周", wrap_7=True)
        # cron 里 0 和 7 都代表周日
        if "0" in dow or "7" in dow:
            raw_weekdays.add(0)
        return cls(
            minutes=frozenset(_parse_field(minute, 0, 59, "分")),
            hours=frozenset(_parse_field(hour, 0, 23, "时")),
            days=frozenset(_parse_field(dom, 1, 31, "日")),
            months=frozenset(_parse_field(month, 1, 12, "月")),
            weekdays=frozenset(raw_weekdays),
            dom_star=dom.strip() == "*",
            dow_star=dow.strip() == "*",
            source=" ".join(parts),
        )

    def _day_matches(self, current: date) -> bool:
        if current.month not in self.months:
            return False
        dom_match = current.day in self.days
        dow_match = ((current.weekday() + 1) % 7) in self.weekdays
        if self.dom_star and self.dow_star:
            return True
        if self.dom_star:
            return dow_match
        if self.dow_star:
            return dom_match
        # 标准 cron 语义：日和周同时受限时，满足任意一个即可。
        return dom_match or dow_match

    def matches(self, dt: datetime) -> bool:
        return (
            dt.minute in self.minutes
            and dt.hour in self.hours
            and self._day_matches(dt.date())
        )

    def next_after(self, now: datetime, max_days: int = 5 * 366) -> datetime:
        if now.tzinfo is None:
            raise CronError("计算下次运行时间需要带时区的时间")
        start = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
        first_day = start.date()
        hours = sorted(self.hours)
        minutes = sorted(self.minutes)
        for offset in range(max_days + 1):
            current = first_day + timedelta(days=offset)
            if not self._day_matches(current):
                continue
            for hour in hours:
                if offset == 0 and hour < start.hour:
                    continue
                for minute in minutes:
                    if offset == 0 and (hour, minute) < (start.hour, start.minute):
                        continue
                    candidate = datetime.combine(current, time(hour, minute), tzinfo=now.tzinfo)
                    if candidate >= start:
                        return candidate
        raise CronError("cron 在可预见的时间内不会触发，请检查日期设置")


_WEEKDAYS = {0: "周日", 1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六"}


def validate_cron(expression: str) -> CronExpression:
    expression = (expression or "").strip()
    if not expression:
        raise CronError("cron 不能为空")
    parsed = CronExpression.parse(expression)
    # 确保这个表达式未来确实会触发，同时拒绝 2 月 31 日之类的无效日期。
    parsed.next_after(datetime.now().astimezone())
    return parsed


def describe_cron(expression: str) -> str:
    try:
        expr = CronExpression.parse(expression)
    except CronError:
        return expression
    parts = expression.strip().split()
    if len(parts) != 5:
        return expression
    minute, hour, dom, month, dow = parts
    if month == "*" and dom == "*":
        if dow == "*":
            if hour == "*" and minute == "*":
                return "每分钟"
            if hour == "*" and minute.startswith("*/"):
                return f"每 {minute[2:]} 分钟"
            if minute == "0" and hour == "*":
                return "每小时整点"
            if minute == "0" and hour.startswith("*/"):
                return f"每 {hour[2:]} 小时"
            if hour.isdigit() and minute.isdigit():
                return f"每天 {int(hour):02d}:{int(minute):02d}"
        if hour.isdigit() and minute.isdigit():
            hm = f"{int(hour):02d}:{int(minute):02d}"
            if dow in ("1-5", "1,2,3,4,5"):
                return f"工作日 {hm}"
            if dow in ("0,6", "6,0", "0,6,7", "6,0,7"):
                return f"周末 {hm}"
            if dow.isdigit():
                return f"每{_WEEKDAYS[int(dow) % 7]} {hm}"
    return f"Cron {expr.source}"
