import argparse
import sys
import io
from .db import (
    init_db, add_contract, get_contract, list_contracts,
    update_contract, delete_contract, filter_contracts,
    get_expiring_contracts, transition_renewal_status, VALID_RENEWAL_STATUSES,
    VALID_RISK_LEVELS, add_follow_up, list_follow_ups, get_latest_follow_up,
)
from .validators import validate_date_range, validate_amount, days_until_expiry, validate_risk_level
from .exporter import generate_reminder_md, export_reminder_md, export_contracts_md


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


def _safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        print(text)


def _print_contract(c):
    remaining = days_until_expiry(c["end_date"])
    _safe_print(f"  ID:         {c['id']}")
    _safe_print(f"  合同名称:   {c['name']}")
    _safe_print(f"  对方公司:   {c['counterparty']}")
    _safe_print(f"  负责人:     {c['manager']}")
    _safe_print(f"  开始日期:   {c['start_date']}")
    _safe_print(f"  结束日期:   {c['end_date']}")
    _safe_print(f"  金额:       {c['amount']:,.2f} 元")
    _safe_print(f"  续签状态:   {_status_label(c['renewal_status'])}")
    _safe_print(f"  风险级别:   {_risk_label(c.get('risk_level', 'low'))}")
    _safe_print(f"  附件路径:   {c.get('attachment_path', '') or '无'}")
    _safe_print(f"  剩余天数:   {remaining} 天")
    _safe_print("")


def cmd_add(args):
    try:
        validate_date_range(args.start_date, args.end_date)
        amount = validate_amount(args.amount)
    except ValueError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)
    cid = add_contract(
        name=args.name,
        counterparty=args.counterparty,
        manager=args.manager,
        start_date=args.start_date,
        end_date=args.end_date,
        amount=amount,
        renewal_status=args.status,
        risk_level=args.risk,
        attachment_path=args.attachment or "",
    )
    print(f"合同已添加，ID: {cid}")


def cmd_edit(args):
    contract = get_contract(args.id)
    if not contract:
        print(f"错误: 合同 ID={args.id} 不存在", file=sys.stderr)
        sys.exit(1)
    updates = {}
    if args.name:
        updates["name"] = args.name
    if args.counterparty:
        updates["counterparty"] = args.counterparty
    if args.manager:
        updates["manager"] = args.manager
    if args.start_date or args.end_date:
        sd = args.start_date or contract["start_date"]
        ed = args.end_date or contract["end_date"]
        try:
            validate_date_range(sd, ed)
        except ValueError as e:
            print(f"错误: {e}", file=sys.stderr)
            sys.exit(1)
        updates["start_date"] = sd
        updates["end_date"] = ed
    if args.amount:
        try:
            updates["amount"] = validate_amount(args.amount)
        except ValueError as e:
            print(f"错误: {e}", file=sys.stderr)
            sys.exit(1)
    if args.attachment is not None:
        updates["attachment_path"] = args.attachment
    if updates:
        update_contract(args.id, **updates)
        print(f"合同 ID={args.id} 已更新")
    else:
        print("未指定任何更新字段")


def cmd_list(args):
    contracts = list_contracts()
    if not contracts:
        print("暂无合同记录")
        return
    for c in contracts:
        _print_contract(c)


def cmd_show(args):
    contract = get_contract(args.id)
    if not contract:
        print(f"错误: 合同 ID={args.id} 不存在", file=sys.stderr)
        sys.exit(1)
    _print_contract(contract)
    follow_ups = list_follow_ups(args.id)
    if follow_ups:
        print("  跟进记录:")
        for fu in follow_ups:
            _safe_print(f"    [{fu['created_at'][:10]}] 沟通: {fu.get('communication', '') or '无'}")
            _safe_print(f"      续签备注: {fu.get('renewal_note', '') or '无'}")
            _safe_print(f"      风险说明: {fu.get('risk_note', '') or '无'}")
            _safe_print(f"      下次跟进: {fu.get('next_follow_up_date', '') or '无'}")
        print("")
    else:
        print("  跟进记录: 无")
        print("")


def cmd_delete(args):
    contract = get_contract(args.id)
    if not contract:
        print(f"错误: 合同 ID={args.id} 不存在", file=sys.stderr)
        sys.exit(1)
    delete_contract(args.id)
    print(f"合同 ID={args.id} 已删除")


def cmd_filter(args):
    fu_start = args.follow_up_start if hasattr(args, 'follow_up_start') and args.follow_up_start else None
    fu_end = args.follow_up_end if hasattr(args, 'follow_up_end') and args.follow_up_end else None
    contracts = filter_contracts(
        days_until_expiry=args.days,
        manager=args.manager,
        renewal_status=args.status,
        risk_level=args.risk,
        follow_up_date_start=fu_start,
        follow_up_date_end=fu_end,
    )
    if not contracts:
        print("无匹配的合同")
        return
    for c in contracts:
        _print_contract(c)


def cmd_remind(args):
    md = generate_reminder_md(days=args.days)
    if args.output:
        path = export_reminder_md(args.output, days=args.days)
        print(f"提醒已导出到: {path}")
    else:
        _safe_print(md)


def cmd_export(args):
    fu_start = args.follow_up_start if hasattr(args, 'follow_up_start') and args.follow_up_start else None
    fu_end = args.follow_up_end if hasattr(args, 'follow_up_end') and args.follow_up_end else None
    path = export_contracts_md(
        args.output,
        manager=args.manager,
        renewal_status=args.status,
        risk_level=args.risk,
        follow_up_date_start=fu_start,
        follow_up_date_end=fu_end,
    )
    print(f"合同列表已导出到: {path}")


def cmd_transition(args):
    try:
        transition_renewal_status(args.id, args.status)
        print(f"合同 ID={args.id} 续签状态已更新为: {_status_label(args.status)}")
    except ValueError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_follow_up(args):
    try:
        fuid = add_follow_up(
            contract_id=args.id,
            communication=args.communication or "",
            renewal_note=args.renewal_note or "",
            risk_note=args.risk_note or "",
            next_follow_up_date=args.next_date or "",
        )
        print(f"跟进记录已添加，ID: {fuid}")
    except ValueError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_set_risk(args):
    try:
        validate_risk_level(args.level)
    except ValueError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)
    contract = get_contract(args.id)
    if not contract:
        print(f"错误: 合同 ID={args.id} 不存在", file=sys.stderr)
        sys.exit(1)
    update_contract(args.id, risk_level=args.level)
    print(f"合同 ID={args.id} 风险级别已更新为: {_risk_label(args.level)}")


def main():
    parser = argparse.ArgumentParser(
        prog="contract-manager",
        description="本地合同到期提醒与续签管理器",
    )
    sub = parser.add_subparsers(dest="command", help="可用命令")

    p_add = sub.add_parser("add", help="新增合同")
    p_add.add_argument("--name", required=True, help="合同名称")
    p_add.add_argument("--counterparty", required=True, help="对方公司")
    p_add.add_argument("--manager", required=True, help="负责人")
    p_add.add_argument("--start-date", required=True, help="开始日期 (YYYY-MM-DD)")
    p_add.add_argument("--end-date", required=True, help="结束日期 (YYYY-MM-DD)")
    p_add.add_argument("--amount", required=True, help="金额")
    p_add.add_argument("--status", default="active",
                       choices=VALID_RENEWAL_STATUSES, help="续签状态 (默认: active)")
    p_add.add_argument("--risk", default="low",
                       choices=VALID_RISK_LEVELS, help="风险级别 (默认: low)")
    p_add.add_argument("--attachment", default="", help="附件路径")
    p_add.set_defaults(func=cmd_add)

    p_edit = sub.add_parser("edit", help="编辑合同")
    p_edit.add_argument("id", type=int, help="合同 ID")
    p_edit.add_argument("--name", help="合同名称")
    p_edit.add_argument("--counterparty", help="对方公司")
    p_edit.add_argument("--manager", help="负责人")
    p_edit.add_argument("--start-date", help="开始日期 (YYYY-MM-DD)")
    p_edit.add_argument("--end-date", help="结束日期 (YYYY-MM-DD)")
    p_edit.add_argument("--amount", help="金额")
    p_edit.add_argument("--attachment", help="附件路径")
    p_edit.set_defaults(func=cmd_edit)

    p_list = sub.add_parser("list", help="列出所有合同")
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="查看合同详情")
    p_show.add_argument("id", type=int, help="合同 ID")
    p_show.set_defaults(func=cmd_show)

    p_del = sub.add_parser("delete", help="删除合同")
    p_del.add_argument("id", type=int, help="合同 ID")
    p_del.set_defaults(func=cmd_delete)

    p_filter = sub.add_parser("filter", help="筛选合同")
    p_filter.add_argument("--days", type=int, help="到期天数内")
    p_filter.add_argument("--manager", help="负责人")
    p_filter.add_argument("--status", choices=VALID_RENEWAL_STATUSES, help="续签状态")
    p_filter.add_argument("--risk", choices=VALID_RISK_LEVELS, help="风险级别")
    p_filter.add_argument("--follow-up-start", help="跟进日期范围起始 (YYYY-MM-DD)")
    p_filter.add_argument("--follow-up-end", help="跟进日期范围结束 (YYYY-MM-DD)")
    p_filter.set_defaults(func=cmd_filter)

    p_remind = sub.add_parser("remind", help="到期提醒")
    p_remind.add_argument("--days", type=int, default=30, help="提醒天数 (默认: 30)")
    p_remind.add_argument("--output", "-o", help="导出为 Markdown 文件")
    p_remind.set_defaults(func=cmd_remind)

    p_export = sub.add_parser("export", help="导出合同列表为 Markdown")
    p_export.add_argument("--output", "-o", required=True, help="输出文件路径")
    p_export.add_argument("--manager", help="筛选负责人")
    p_export.add_argument("--status", choices=VALID_RENEWAL_STATUSES, help="筛选续签状态")
    p_export.add_argument("--risk", choices=VALID_RISK_LEVELS, help="筛选风险级别")
    p_export.add_argument("--follow-up-start", help="跟进日期范围起始 (YYYY-MM-DD)")
    p_export.add_argument("--follow-up-end", help="跟进日期范围结束 (YYYY-MM-DD)")
    p_export.set_defaults(func=cmd_export)

    p_trans = sub.add_parser("transition", help="续签状态流转")
    p_trans.add_argument("id", type=int, help="合同 ID")
    p_trans.add_argument("status", choices=VALID_RENEWAL_STATUSES, help="目标状态")
    p_trans.set_defaults(func=cmd_transition)

    p_fu = sub.add_parser("follow-up", help="新增跟进记录")
    p_fu.add_argument("id", type=int, help="合同 ID")
    p_fu.add_argument("--communication", help="沟通记录")
    p_fu.add_argument("--renewal-note", help="续签备注")
    p_fu.add_argument("--risk-note", help="风险说明")
    p_fu.add_argument("--next-date", help="下一次跟进日期 (YYYY-MM-DD)")
    p_fu.set_defaults(func=cmd_follow_up)

    p_risk = sub.add_parser("set-risk", help="设置合同风险级别")
    p_risk.add_argument("id", type=int, help="合同 ID")
    p_risk.add_argument("level", choices=VALID_RISK_LEVELS, help="风险级别")
    p_risk.set_defaults(func=cmd_set_risk)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(0)

    init_db()
    args.func(args)


if __name__ == "__main__":
    main()
