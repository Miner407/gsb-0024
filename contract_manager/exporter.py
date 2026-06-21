import os
from datetime import date
from .db import get_expiring_contracts, list_contracts, filter_contracts, get_latest_follow_up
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


def _risk_label(risk_level):
    labels = {
        "high": "高风险",
        "medium": "中风险",
        "low": "低风险",
    }
    return labels.get(risk_level, risk_level)


def _get_follow_up_info(contract_id, db_path=None):
    latest = get_latest_follow_up(contract_id, db_path)
    if latest is None:
        return "无", "无"
    summary = latest.get("communication", "") or "无"
    if len(summary) > 30:
        summary = summary[:30] + "..."
    next_date = latest.get("next_follow_up_date", "") or "无"
    return summary, next_date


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
    lines.append(
        "| 序号 | 合同名称 | 对方公司 | 负责人 | 到期日期 | 剩余天数 | 金额 |"
        " 续签状态 | 风险级别 | 最近跟进 | 下次跟进日期 |"
    )
    lines.append(
        "|------|----------|----------|--------|----------|----------|------|"
        "----------|----------|----------|--------------|"
    )
    for idx, c in enumerate(contracts, 1):
        remaining = days_until_expiry(c["end_date"])
        latest_summary, next_date = _get_follow_up_info(c["id"], db_path)
        lines.append(
            f"| {idx} | {c['name']} | {c['counterparty']} | {c['manager']} "
            f"| {c['end_date']} | {remaining} | {_format_amount(c['amount'])} "
            f"| {_status_label(c['renewal_status'])} | {_risk_label(c.get('risk_level', 'low'))} "
            f"| {latest_summary} | {next_date} |"
        )
    lines.append("")
    return "\n".join(lines)


def export_contracts_md(output_path, manager=None, renewal_status=None,
                        risk_level=None, follow_up_date_start=None,
                        follow_up_date_end=None, db_path=None):
    contracts = filter_contracts(
        manager=manager, renewal_status=renewal_status,
        risk_level=risk_level,
        follow_up_date_start=follow_up_date_start,
        follow_up_date_end=follow_up_date_end,
        db_path=db_path,
    )
    lines = [
        "# 合同列表",
        "",
    ]
    if manager:
        lines.append(f"> 筛选 - 负责人: {manager}")
    if renewal_status:
        lines.append(f"> 筛选 - 续签状态: {_status_label(renewal_status)}")
    if risk_level:
        lines.append(f"> 筛选 - 风险级别: {_risk_label(risk_level)}")
    if follow_up_date_start or follow_up_date_end:
        range_desc = f"{follow_up_date_start or '...'} ~ {follow_up_date_end or '...'}"
        lines.append(f"> 筛选 - 跟进日期范围: {range_desc}")
    if any([manager, renewal_status, risk_level, follow_up_date_start, follow_up_date_end]):
        lines.append("")
    if not contracts:
        lines.append("*暂无匹配的合同*")
        lines.append("")
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True) if os.path.dirname(output_path) else None
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return output_path
    lines.append(
        "| 序号 | 合同名称 | 对方公司 | 负责人 | 开始日期 | 结束日期 | 金额 |"
        " 续签状态 | 风险级别 | 最近跟进 | 下次跟进日期 | 附件 |"
    )
    lines.append(
        "|------|----------|----------|--------|----------|----------|------|"
        "----------|----------|----------|--------------|------|"
    )
    for idx, c in enumerate(contracts, 1):
        att = c.get("attachment_path", "") or ""
        latest_summary, next_date = _get_follow_up_info(c["id"], db_path)
        lines.append(
            f"| {idx} | {c['name']} | {c['counterparty']} | {c['manager']} "
            f"| {c['start_date']} | {c['end_date']} | {_format_amount(c['amount'])} "
            f"| {_status_label(c['renewal_status'])} | {_risk_label(c.get('risk_level', 'low'))} "
            f"| {latest_summary} | {next_date} | {att} |"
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
