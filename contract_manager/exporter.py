import os
from datetime import date
from .db import get_expiring_contracts, list_contracts, filter_contracts
from .validators import days_until_expiry


def _format_amount(amount):
    return f"{amount:,.2f} 元"


def _status_label(status):
    labels = {
        "active": "生效中",
        "pending": "待续签",
        "renewed": "已续签",
        "terminated": "已终止",
    }
    return labels.get(status, status)


def generate_reminder_md(days=30, db_path=None):
    contracts = get_expiring_contracts(days=days, db_path=db_path)
    today = date.today().isoformat()
    lines = [
        f"# 合同到期提醒",
        f"",
        f"> 生成日期: {today} | 未来 {days} 天内到期",
        f"",
    ]
    if not contracts:
        lines.append("*暂无即将到期的合同*")
        lines.append("")
        return "\n".join(lines)
    lines.append(f"| 序号 | 合同名称 | 对方公司 | 负责人 | 到期日期 | 剩余天数 | 金额 | 续签状态 |")
    lines.append(f"|------|----------|----------|--------|----------|----------|------|----------|")
    for idx, c in enumerate(contracts, 1):
        remaining = days_until_expiry(c["end_date"])
        lines.append(
            f"| {idx} | {c['name']} | {c['counterparty']} | {c['manager']} "
            f"| {c['end_date']} | {remaining} | {_format_amount(c['amount'])} "
            f"| {_status_label(c['renewal_status'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def export_contracts_md(output_path, manager=None, renewal_status=None, db_path=None):
    if manager or renewal_status:
        contracts = filter_contracts(manager=manager, renewal_status=renewal_status, db_path=db_path)
    else:
        contracts = list_contracts(db_path=db_path)
    lines = [
        "# 合同列表",
        "",
    ]
    if manager:
        lines.append(f"> 筛选 - 负责人: {manager}")
    if renewal_status:
        lines.append(f"> 筛选 - 续签状态: {_status_label(renewal_status)}")
    if manager or renewal_status:
        lines.append("")
    if not contracts:
        lines.append("*暂无匹配的合同*")
        lines.append("")
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True) if os.path.dirname(output_path) else None
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return output_path
    lines.append("| 序号 | 合同名称 | 对方公司 | 负责人 | 开始日期 | 结束日期 | 金额 | 续签状态 | 附件 |")
    lines.append("|------|----------|----------|--------|----------|----------|------|----------|------|")
    for idx, c in enumerate(contracts, 1):
        att = c.get("attachment_path", "") or ""
        lines.append(
            f"| {idx} | {c['name']} | {c['counterparty']} | {c['manager']} "
            f"| {c['start_date']} | {c['end_date']} | {_format_amount(c['amount'])} "
            f"| {_status_label(c['renewal_status'])} | {att} |"
        )
    lines.append("")
    content = "\n".join(lines)
    dir_name = os.path.dirname(os.path.abspath(output_path))
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)
    return output_path


def export_reminder_md(output_path, days=30, db_path=None):
    content = generate_reminder_md(days=days, db_path=db_path)
    dir_name = os.path.dirname(os.path.abspath(output_path))
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)
    return output_path
