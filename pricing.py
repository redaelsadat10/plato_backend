import math
from datetime import datetime, timezone


def calculate_parking_fee(entry_time: datetime, exit_time: datetime, rules: dict) -> dict:
    """
    حساب مدة الركنة وتكلفتها بناءً على قواعد جدول pricing_rules:
    - أول free_minutes (مثلاً 60 دقيقة) مجاناً.
    - بعد كده الساعات الكاملة بـ hourly_rate، والكسور بتتحسب بالربع ساعة (quarter_rate) أو النص ساعة (half_rate).
    """
    if entry_time.tzinfo is None:
        entry_time = entry_time.replace(tzinfo=timezone.utc)
    if exit_time.tzinfo is None:
        exit_time = exit_time.replace(tzinfo=timezone.utc)

    total_seconds = max(0, (exit_time - entry_time).total_seconds())
    total_minutes = math.ceil(total_seconds / 60)

    free_minutes = int(rules["free_minutes"])
    hourly_rate = float(rules["hourly_rate"])
    quarter_rate = float(rules["quarter_rate"])
    half_rate = float(rules["half_rate"])

    if total_minutes <= free_minutes:
        return {
            "total_minutes": total_minutes,
            "billable_minutes": 0,
            "amount": 0.0
        }

    billable_minutes = total_minutes - free_minutes
    full_hours = billable_minutes // 60
    remaining_minutes = billable_minutes % 60

    amount = full_hours * hourly_rate

    if remaining_minutes == 0:
        pass
    elif remaining_minutes <= 15:
        amount += quarter_rate
    elif remaining_minutes <= 30:
        amount += half_rate
    elif remaining_minutes <= 45:
        amount += half_rate + quarter_rate
    else:
        amount += hourly_rate

    return {
        "total_minutes": total_minutes,
        "billable_minutes": billable_minutes,
        "amount": round(amount, 2)
    }