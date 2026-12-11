"""Workspace credit enrichment uses only the selected profile's account scope."""
import unittest
from unittest.mock import patch

from codex_monitor import usage


class WorkspaceBalanceTests(unittest.TestCase):
    def fetch(self, payload, *responses):
        auth = {"tokens": {"access_token": "test", "account_id": "work/1"}}
        with patch.object(usage, "_get", side_effect=[payload, *responses]) as get:
            result = usage.fetch_usage(auth)
        return result, [call.args[0] for call in get.call_args_list]

    def test_shared_zero_and_separate_monthly_allowance(self):
        data, paths = self.fetch({"plan_type": "business", "spend_control": {}}, {"balance": "0"},
                                 {"effective_monthly_limit": {"limit_mode": "amount_credits", "limit": 40},
                                  "current_month_usage": 12.5})
        self.assertEqual(paths, ["/wham/usage", "/accounts/work%2F1/remaining_balance",
                                 "/accounts/work%2F1/spend-controls/current-user/monthly-usage"])
        self.assertEqual(data["workspace_balance"], "0")
        self.assertEqual(data["member_credits_remaining"], 27.5)
        self.assertEqual(data["member_credits_total"], 40)
        self.assertIsNone(data["member_credits_reset_at"])

    def test_optional_failure_preserves_member_reset_and_usage(self):
        for response in (usage.UsageError("denied", 403), {"balance": "NaN"},
                         {"balance": 9, "account_id": "other"}):
            data, _ = self.fetch({"plan_type": "edu", "individual_limit": {
                "limit": 100, "used": 1, "reset_at": 1786161204}}, response)
            self.assertNotIn("workspace_balance", data)
            self.assertTrue(data["workspace_balance_requested"])
            self.assertEqual(data["member_credits_remaining"], 99)
            self.assertIsNotNone(data["member_credits_reset_at"])

    def test_tries_scoped_balance_when_plan_is_unknown_or_missing(self):
        for payload in ({}, {"plan_type": "new-workspace", "account_id": None},
                        {"plan_type": "plus", "credits": {"has_credits": True}}):
            data, paths = self.fetch(payload, {"balance": "24.5"})
            self.assertEqual(paths[-1], "/accounts/work%2F1/remaining_balance")
            self.assertEqual(data["workspace_balance"], "24.5")

    def test_skips_personal_known_balance_unlimited_or_mismatched_account(self):
        for payload in ({"plan_type": "plus"}, {"plan_type": "team", "credits": {"balance": 0}},
                        {"plan_type": "business", "credits": {"unlimited": True}},
                        {"plan_type": "enterprise", "account_id": "other"}):
            _, paths = self.fetch(payload)
            self.assertEqual(paths, ["/wham/usage"])
