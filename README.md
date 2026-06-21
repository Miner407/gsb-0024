# 本地合同到期提醒与续签管理器

基于 Python + SQLite 的命令行工具，用于管理合同生命周期，包括到期提醒、续签状态流转、履约跟进记录和风险分级。

## 功能特性

- 合同 CRUD（新增、查看、编辑、删除、列表）
- 到期提醒（指定天数内即将到期的合同，含续签状态、最近跟进摘要、下次跟进日期）
- 续签状态流转（active → pending → renewed / terminated）
- 履约跟进记录（沟通记录、续签备注、风险说明、下次跟进日期）
- 风险级别标记（高风险 / 中风险 / 低风险）
- 按负责人、风险级别、跟进日期范围等多维度筛选
- Markdown 导出（到期提醒、合同列表）
- 已终止合同禁止新增跟进记录

## 启动命令

```bash
python -m contract_manager <command> [options]
```

## 常用命令示例

```bash
# 新增合同
python -m contract_manager add --name "测试合同" --counterparty "甲方公司" --manager "张三" --start-date 2025-01-01 --end-date 2025-12-31 --amount 50000

# 查看合同详情（含跟进记录）
python -m contract_manager show 1

# 编辑合同
python -m contract_manager edit 1 --name "新名称" --amount 60000

# 新增跟进记录
python -m contract_manager follow-up 1 --communication "电话沟通续签意向" --renewal-note "对方倾向续签" --risk-note "价格可能调整" --next-date 2025-07-01

# 设置风险级别
python -m contract_manager set-risk 1 high

# 续签状态流转
python -m contract_manager transition 1 pending

# 筛选合同（按到期天数、负责人、风险级别、跟进日期范围）
python -m contract_manager filter --days 30 --manager "张三" --risk high --follow-up-start 2025-06-01 --follow-up-end 2025-06-30

# 到期提醒（终端输出或导出为 Markdown）
python -m contract_manager remind --days 30
python -m contract_manager remind --days 30 -o reminder.md

# 导出合同列表为 Markdown
python -m contract_manager export -o contracts.md --manager "张三" --risk high
```

## 测试命令

```bash
python -m pytest tests/test_contract_manager.py -v
```

## 数据库文件位置

默认数据库文件位于项目根目录下的 `data/contracts.db`，首次运行时自动创建。

## 导出文件位置

导出文件路径由 `-o` / `--output` 参数指定，可输出到任意位置。例如：

```bash
python -m contract_manager remind -o ./exports/reminder.md
python -m contract_manager export -o ./exports/contracts.md
```

## 已知限制

- 数据存储使用 SQLite 本地文件，不支持多用户并发写入
- 跟进记录摘要截断为 30 字符以内（Markdown 表格展示用）
- 不支持合同模板或批量导入
- 金额精度最多保留两位小数
- 续签状态流转遵循固定规则：active → pending → renewed / terminated，已终止不可逆转
- 已终止合同不允许新增跟进记录
