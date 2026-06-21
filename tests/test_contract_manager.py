import unittest
import os
import tempfile
from datetime import date, timedelta

from contract_manager.db import (
    init_db, add_contract, get_contract, list_contracts,
    update_contract, delete_contract, filter_contracts,
    get_expiring_contracts, transition_renewal_status, VALID_RENEWAL_STATUSES,
)
from contract_manager.validators import (
    validate_date, validate_date_range, validate_amount, days_until_expiry,
)
from contract_manager.exporter import generate_reminder_md, export_reminder_md, export_contracts_md


class TestValidators(unittest.TestCase):

    def test_validate_date_valid(self):
        self.assertTrue(validate_date("2025-01-15"))

    def test_validate_date_invalid(self):
        self.assertFalse(validate_date("2025-13-01"))
        self.assertFalse(validate_date("not-a-date"))
        self.assertFalse(validate_date("2025/01/15"))

    def test_validate_date_range_valid(self):
        self.assertTrue(validate_date_range("2025-01-01", "2025-12-31"))

    def test_validate_date_range_end_before_start(self):
        with self.assertRaises(ValueError):
            validate_date_range("2025-12-31", "2025-01-01")

    def test_validate_date_range_invalid_format(self):
        with self.assertRaises(ValueError):
            validate_date_range("bad", "2025-12-31")
        with self.assertRaises(ValueError):
            validate_date_range("2025-01-01", "bad")

    def test_validate_amount_valid(self):
        self.assertEqual(validate_amount("10000"), 10000.0)
        self.assertEqual(validate_amount("10000.50"), 10000.50)
        self.assertEqual(validate_amount("0"), 0.0)

    def test_validate_amount_invalid(self):
        with self.assertRaises(ValueError):
            validate_amount("abc")
        with self.assertRaises(ValueError):
            validate_amount("-100")

    def test_validate_amount_too_many_decimals(self):
        with self.assertRaises(ValueError):
            validate_amount("100.123")

    def test_days_until_expiry(self):
        future = (date.today() + timedelta(days=15)).isoformat()
        self.assertEqual(days_until_expiry(future), 15)
        past = (date.today() - timedelta(days=5)).isoformat()
        self.assertEqual(days_until_expiry(past), -5)


class TestContractDB(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test.db")
        init_db(self.db_path)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_add_contract(self):
        cid = add_contract(
            name="测试合同A", counterparty="甲方公司", manager="张三",
            start_date="2025-01-01", end_date="2025-12-31", amount=50000.00,
            db_path=self.db_path,
        )
        self.assertIsNotNone(cid)
        self.assertGreater(cid, 0)

    def test_get_contract(self):
        cid = add_contract(
            name="查询合同", counterparty="乙方公司", manager="李四",
            start_date="2025-01-01", end_date="2025-12-31", amount=30000.00,
            db_path=self.db_path,
        )
        contract = get_contract(cid, self.db_path)
        self.assertIsNotNone(contract)
        self.assertEqual(contract["name"], "查询合同")
        self.assertEqual(contract["counterparty"], "乙方公司")
        self.assertEqual(contract["manager"], "李四")
        self.assertEqual(contract["amount"], 30000.00)
        self.assertEqual(contract["renewal_status"], "active")

    def test_get_contract_not_found(self):
        contract = get_contract(9999, self.db_path)
        self.assertIsNone(contract)

    def test_list_contracts(self):
        add_contract(
            name="合同1", counterparty="公司A", manager="张三",
            start_date="2025-01-01", end_date="2025-06-30", amount=10000.00,
            db_path=self.db_path,
        )
        add_contract(
            name="合同2", counterparty="公司B", manager="李四",
            start_date="2025-01-01", end_date="2025-12-31", amount=20000.00,
            db_path=self.db_path,
        )
        contracts = list_contracts(self.db_path)
        self.assertEqual(len(contracts), 2)

    def test_update_contract(self):
        cid = add_contract(
            name="原始合同", counterparty="公司A", manager="张三",
            start_date="2025-01-01", end_date="2025-12-31", amount=10000.00,
            db_path=self.db_path,
        )
        update_contract(cid, name="更新合同", amount=20000.00, db_path=self.db_path)
        contract = get_contract(cid, self.db_path)
        self.assertEqual(contract["name"], "更新合同")
        self.assertEqual(contract["amount"], 20000.00)

    def test_delete_contract(self):
        cid = add_contract(
            name="待删除合同", counterparty="公司A", manager="张三",
            start_date="2025-01-01", end_date="2025-12-31", amount=10000.00,
            db_path=self.db_path,
        )
        delete_contract(cid, self.db_path)
        contract = get_contract(cid, self.db_path)
        self.assertIsNone(contract)

    def test_add_with_attachment(self):
        cid = add_contract(
            name="带附件合同", counterparty="公司A", manager="张三",
            start_date="2025-01-01", end_date="2025-12-31", amount=10000.00,
            attachment_path="/path/to/file.pdf",
            db_path=self.db_path,
        )
        contract = get_contract(cid, self.db_path)
        self.assertEqual(contract["attachment_path"], "/path/to/file.pdf")


class TestFilterContracts(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test.db")
        init_db(self.db_path)
        today = date.today()
        self.soon_end = (today + timedelta(days=10)).isoformat()
        self.later_end = (today + timedelta(days=60)).isoformat()
        self.past_end = (today - timedelta(days=5)).isoformat()
        self.cid_soon = add_contract(
            name="即将到期合同", counterparty="公司A", manager="张三",
            start_date="2025-01-01", end_date=self.soon_end, amount=10000.00,
            renewal_status="active",
            db_path=self.db_path,
        )
        self.cid_later = add_contract(
            name="远期合同", counterparty="公司B", manager="李四",
            start_date="2025-01-01", end_date=self.later_end, amount=20000.00,
            renewal_status="pending",
            db_path=self.db_path,
        )

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_filter_by_days(self):
        contracts = filter_contracts(days_until_expiry=30, db_path=self.db_path)
        ids = [c["id"] for c in contracts]
        self.assertIn(self.cid_soon, ids)
        self.assertNotIn(self.cid_later, ids)

    def test_filter_by_manager(self):
        contracts = filter_contracts(manager="张三", db_path=self.db_path)
        self.assertEqual(len(contracts), 1)
        self.assertEqual(contracts[0]["manager"], "张三")

    def test_filter_by_status(self):
        contracts = filter_contracts(renewal_status="pending", db_path=self.db_path)
        self.assertEqual(len(contracts), 1)
        self.assertEqual(contracts[0]["renewal_status"], "pending")

    def test_filter_combined(self):
        contracts = filter_contracts(
            days_until_expiry=30, manager="张三", db_path=self.db_path
        )
        self.assertEqual(len(contracts), 1)
        self.assertEqual(contracts[0]["name"], "即将到期合同")

    def test_get_expiring_contracts(self):
        contracts = get_expiring_contracts(days=30, db_path=self.db_path)
        self.assertTrue(any(c["id"] == self.cid_soon for c in contracts))
        self.assertFalse(any(c["id"] == self.cid_later for c in contracts))


class TestRenewalStatusTransition(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test.db")
        init_db(self.db_path)
        self.cid = add_contract(
            name="状态流转合同", counterparty="公司A", manager="张三",
            start_date="2025-01-01", end_date="2025-12-31", amount=10000.00,
            renewal_status="active",
            db_path=self.db_path,
        )

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_active_to_pending(self):
        transition_renewal_status(self.cid, "pending", self.db_path)
        contract = get_contract(self.cid, self.db_path)
        self.assertEqual(contract["renewal_status"], "pending")

    def test_active_to_terminated(self):
        transition_renewal_status(self.cid, "terminated", self.db_path)
        contract = get_contract(self.cid, self.db_path)
        self.assertEqual(contract["renewal_status"], "terminated")

    def test_active_to_renewed_not_allowed(self):
        with self.assertRaises(ValueError):
            transition_renewal_status(self.cid, "renewed", self.db_path)

    def test_pending_to_renewed(self):
        transition_renewal_status(self.cid, "pending", self.db_path)
        transition_renewal_status(self.cid, "renewed", self.db_path)
        contract = get_contract(self.cid, self.db_path)
        self.assertEqual(contract["renewal_status"], "renewed")

    def test_pending_to_terminated(self):
        transition_renewal_status(self.cid, "pending", self.db_path)
        transition_renewal_status(self.cid, "terminated", self.db_path)
        contract = get_contract(self.cid, self.db_path)
        self.assertEqual(contract["renewal_status"], "terminated")

    def test_renewed_to_pending(self):
        transition_renewal_status(self.cid, "pending", self.db_path)
        transition_renewal_status(self.cid, "renewed", self.db_path)
        transition_renewal_status(self.cid, "pending", self.db_path)
        contract = get_contract(self.cid, self.db_path)
        self.assertEqual(contract["renewal_status"], "pending")

    def test_terminated_no_transition(self):
        transition_renewal_status(self.cid, "terminated", self.db_path)
        with self.assertRaises(ValueError):
            transition_renewal_status(self.cid, "active", self.db_path)
        with self.assertRaises(ValueError):
            transition_renewal_status(self.cid, "pending", self.db_path)

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            transition_renewal_status(self.cid, "invalid_status", self.db_path)

    def test_nonexistent_contract(self):
        with self.assertRaises(ValueError):
            transition_renewal_status(9999, "pending", self.db_path)

    def test_full_lifecycle(self):
        transition_renewal_status(self.cid, "pending", self.db_path)
        c = get_contract(self.cid, self.db_path)
        self.assertEqual(c["renewal_status"], "pending")

        transition_renewal_status(self.cid, "renewed", self.db_path)
        c = get_contract(self.cid, self.db_path)
        self.assertEqual(c["renewal_status"], "renewed")

        transition_renewal_status(self.cid, "pending", self.db_path)
        c = get_contract(self.cid, self.db_path)
        self.assertEqual(c["renewal_status"], "pending")

        transition_renewal_status(self.cid, "terminated", self.db_path)
        c = get_contract(self.cid, self.db_path)
        self.assertEqual(c["renewal_status"], "terminated")


class TestMarkdownExport(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test.db")
        init_db(self.db_path)
        today = date.today()
        self.soon_end = (today + timedelta(days=10)).isoformat()
        self.cid1 = add_contract(
            name="到期合同", counterparty="甲方公司", manager="张三",
            start_date="2025-01-01", end_date=self.soon_end, amount=50000.00,
            renewal_status="pending",
            db_path=self.db_path,
        )
        self.cid2 = add_contract(
            name="远期合同", counterparty="乙方公司", manager="李四",
            start_date="2025-01-01", end_date=(today + timedelta(days=90)).isoformat(),
            amount=80000.00, renewal_status="active",
            db_path=self.db_path,
        )

    def tearDown(self):
        for f in os.listdir(self.tmp_dir):
            os.remove(os.path.join(self.tmp_dir, f))
        os.rmdir(self.tmp_dir)

    def test_generate_reminder_md(self):
        md = generate_reminder_md(days=30, db_path=self.db_path)
        self.assertIn("合同到期提醒", md)
        self.assertIn("到期合同", md)
        self.assertIn("甲方公司", md)
        self.assertIn("张三", md)
        self.assertNotIn("远期合同", md)

    def test_generate_reminder_md_empty(self):
        tmp_dir2 = tempfile.mkdtemp()
        db_path2 = os.path.join(tmp_dir2, "empty.db")
        init_db(db_path2)
        md = generate_reminder_md(days=30, db_path=db_path2)
        self.assertIn("暂无即将到期的合同", md)
        os.remove(db_path2)
        os.rmdir(tmp_dir2)

    def test_export_reminder_md(self):
        output_path = os.path.join(self.tmp_dir, "reminder.md")
        result_path = export_reminder_md(output_path, days=30, db_path=self.db_path)
        self.assertEqual(result_path, output_path)
        self.assertTrue(os.path.exists(output_path))
        with open(output_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("到期合同", content)
        self.assertIn("待续签", content)

    def test_export_contracts_md(self):
        output_path = os.path.join(self.tmp_dir, "contracts.md")
        result_path = export_contracts_md(output_path, db_path=self.db_path)
        self.assertTrue(os.path.exists(output_path))
        with open(output_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("到期合同", content)
        self.assertIn("远期合同", content)
        self.assertIn("50,000.00 元", content)
        self.assertIn("80,000.00 元", content)

    def test_export_contracts_md_with_filter(self):
        output_path = os.path.join(self.tmp_dir, "filtered.md")
        export_contracts_md(output_path, manager="张三", db_path=self.db_path)
        with open(output_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("到期合同", content)
        self.assertNotIn("远期合同", content)

    def test_export_contracts_md_status_filter(self):
        output_path = os.path.join(self.tmp_dir, "status_filtered.md")
        export_contracts_md(output_path, renewal_status="pending", db_path=self.db_path)
        with open(output_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("到期合同", content)
        self.assertNotIn("远期合同", content)


class TestEditContract(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test.db")
        init_db(self.db_path)
        self.cid = add_contract(
            name="编辑测试合同", counterparty="公司A", manager="张三",
            start_date="2025-01-01", end_date="2025-12-31", amount=10000.00,
            db_path=self.db_path,
        )

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_edit_name(self):
        update_contract(self.cid, name="新名称", db_path=self.db_path)
        c = get_contract(self.cid, self.db_path)
        self.assertEqual(c["name"], "新名称")

    def test_edit_multiple_fields(self):
        update_contract(
            self.cid, name="新名称", counterparty="新公司",
            amount=20000.00, manager="李四",
            db_path=self.db_path,
        )
        c = get_contract(self.cid, self.db_path)
        self.assertEqual(c["name"], "新名称")
        self.assertEqual(c["counterparty"], "新公司")
        self.assertEqual(c["amount"], 20000.00)
        self.assertEqual(c["manager"], "李四")

    def test_edit_dates(self):
        update_contract(
            self.cid,
            start_date="2025-02-01", end_date="2025-11-30",
            db_path=self.db_path,
        )
        c = get_contract(self.cid, self.db_path)
        self.assertEqual(c["start_date"], "2025-02-01")
        self.assertEqual(c["end_date"], "2025-11-30")

    def test_edit_attachment(self):
        update_contract(self.cid, attachment_path="/new/path.pdf", db_path=self.db_path)
        c = get_contract(self.cid, self.db_path)
        self.assertEqual(c["attachment_path"], "/new/path.pdf")

    def test_edit_no_fields(self):
        result = update_contract(self.cid, db_path=self.db_path)
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
