import pytest
from handler import execute_action, handle_webhook
from datetime import datetime, timedelta

def test_calculate_fee_structure_primary_sample_payload():
    payload = {
        "transaction_amount": 1000,
        "payment_method": "PIX",
        "liberation_rate": "D+0",
        "chargeback_score": 0.2,
        "subscription_status": True
    }
    tenant_ctx = {"tenant_id": "abc"}
    result = execute_action("calculate_fee_structure", payload, tenant_ctx)
    # Fee: 1000 * 0.0099 = 9.9
    # Net: 1000 - 9.9 = 990.1
    # Liberation: D+0 = today
    assert isinstance(result, dict)
    assert result["transaction_amount"] == 1000.0
    assert abs(result["fee"] - 9.9) < 1e-6
    assert abs(result["net_amount"] - 990.1) < 1e-6
    liberation_date = datetime.fromisoformat(result["liberation_date"])
    now = datetime.now()
    assert liberation_date.date() == now.date()
    assert abs(result["chargeback_score"] - 0.2) < 1e-6
    assert abs(result["fee_percentage"] - 0.0099) < 1e-6

def test_secondary_actions_edge_cases():
    # Edge case for calculate_fee_structure: unknown payment method, D+14, high chargeback
    payload1 = {
        "transaction_amount": 50000.75,
        "payment_method": "UNKNOWN",
        "liberation_rate": "D+14",
        "chargeback_score": 0.99
    }
    tenant_ctx = {}
    result1 = execute_action("calculate_fee_structure", payload1, tenant_ctx)
    # Default fee_percentage: 0.02
    expected_fee = 50000.75 * 0.02
    expected_net = 50000.75 - expected_fee
    liberation_date = datetime.now() + timedelta(days=14)
    assert abs(result1["fee"] - expected_fee) < 1e-6
    assert abs(result1["net_amount"] - expected_net) < 1e-6
    assert abs(result1["fee_percentage"] - 0.02) < 1e-6
    assert abs(result1["chargeback_score"] - 0.99) < 1e-6
    liberation_result_date = datetime.fromisoformat(result1["liberation_date"])
    assert liberation_result_date.date() == liberation_date.date()

    # Edge case for optimize_split_payments: QR method, large amount
    payload2 = {
        "transaction_amount": 1234567.89,
        "payment_method": "QR"
    }
    result2 = execute_action("optimize_split_payments", payload2, tenant_ctx)
    # QR split: 0.4
    expected_split = 1234567.89 * 0.4
    expected_remaining = 1234567.89 - expected_split
    assert abs(result2["split_amount"] - expected_split) < 1e-6
    assert abs(result2["remaining_amount"] - expected_remaining) < 1e-6
    assert result2["transaction_amount"] == 1234567.89

    # Edge case for generate_reconciliation_report: empty and non-empty transactions
    payload3 = {"transactions": []}
    result3 = execute_action("generate_reconciliation_report", payload3, tenant_ctx)
    assert result3["total_transactions"] == 0
    assert result3["total_amount"] == 0.0
    assert result3["average_amount"] == 0

    payload4 = {
        "transactions": [
            {"amount": 100.5},
            {"amount": 200.25},
            {"amount": 0},
            {"amount": 99.25}
        ]
    }
    result4 = execute_action("generate_reconciliation_report", payload4, tenant_ctx)
    total = 100.5 + 200.25 + 0 + 99.25
    avg = total / 4
    assert result4["total_transactions"] == 4
    assert abs(result4["total_amount"] - total) < 1e-6
    assert abs(result4["average_amount"] - avg) < 1e-6

def test_handle_webhook_realistic_mercadopago_event():
    # Simulate a realistic MercadoPago webhook for orders/paid
    event_type = "orders/paid"
    payload = {
        "transaction_amount": 1500,
        "payment_method": "Checkout Transparente",
        "liberation_rate": "D+30",
        "chargeback_score": 0.05,
        "order_id": "mp-123456"
    }
    tenant_ctx = {"tenant_id": "mp-tenant"}
    result = handle_webhook(event_type, payload, tenant_ctx)
    assert result["handled"] is True
    assert result["event_type"] == event_type
    # Should include calculate_fee_structure results
    assert "fee" in result
    assert "net_amount" in result
    assert abs(result["fee_percentage"] - 0.025) < 1e-6
    assert abs(result["chargeback_score"] - 0.05) < 1e-6
    liberation_date = datetime.fromisoformat(result["liberation_date"])
    expected_date = datetime.now() + timedelta(days=30)
    assert liberation_date.date() == expected_date.date()

def test_boundary_and_invalid_values():
    tenant_ctx = {}

    # Zero transaction amount
    payload_zero = {
        "transaction_amount": 0,
        "payment_method": "PIX",
        "liberation_rate": "D+0",
        "chargeback_score": 0
    }
    result_zero = execute_action("calculate_fee_structure", payload_zero, tenant_ctx)
    assert result_zero["transaction_amount"] == 0.0
    assert result_zero["fee"] == 0.0
    assert result_zero["net_amount"] == 0.0

    # Negative transaction amount (should still compute)
    payload_neg = {
        "transaction_amount": -100,
        "payment_method": "PIX",
        "liberation_rate": "D+0",
        "chargeback_score": 0
    }
    result_neg = execute_action("calculate_fee_structure", payload_neg, tenant_ctx)
    assert result_neg["transaction_amount"] == -100.0
    assert result_neg["fee"] < 0
    assert result_neg["net_amount"] > result_neg["transaction_amount"]

    # Invalid payload type
    with pytest.raises(ValueError):
        execute_action("calculate_fee_structure", "not a dict", tenant_ctx)

    # Unknown action
    payload = {"transaction_amount": 100}
    result = execute_action("unknown_action", payload, tenant_ctx)
    assert result["status"] == "error"
    assert "Unknown action" in result["message"]

    # handle_webhook with unhandled event_type
    result = handle_webhook("unrelated_event", {}, tenant_ctx)
    assert result["handled"] is False
    assert result["event_type"] == "unrelated_event"