import re
from datetime import datetime, date

DATE_FORMAT = "%Y-%m-%d"


def validate_date(date_str):
    try:
        datetime.strptime(date_str, DATE_FORMAT)
        return True
    except ValueError:
        return False


def validate_date_range(start_date, end_date):
    if not validate_date(start_date):
        raise ValueError(f"开始日期格式无效: {start_date}，请使用 YYYY-MM-DD 格式")
    if not validate_date(end_date):
        raise ValueError(f"结束日期格式无效: {end_date}，请使用 YYYY-MM-DD 格式")
    s = datetime.strptime(start_date, DATE_FORMAT).date()
    e = datetime.strptime(end_date, DATE_FORMAT).date()
    if e < s:
        raise ValueError(f"结束日期 ({end_date}) 不能早于开始日期 ({start_date})")
    return True


def validate_amount(amount_str):
    try:
        val = float(amount_str)
    except (ValueError, TypeError):
        raise ValueError(f"金额格式无效: {amount_str}，请输入有效数字")
    if val < 0:
        raise ValueError(f"金额不能为负数: {val}")
    if not re.match(r'^\d+(\.\d{1,2})?$', str(amount_str).strip()):
        raise ValueError(f"金额格式无效: {amount_str}，最多保留两位小数")
    return val


def days_until_expiry(end_date):
    if not validate_date(end_date):
        raise ValueError(f"日期格式无效: {end_date}")
    end = datetime.strptime(end_date, DATE_FORMAT).date()
    today = date.today()
    return (end - today).days
