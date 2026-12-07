import json
import math
import hashlib
import hmac
import re
from datetime import datetime, timedelta
from decimal import Decimal
from statistics import mean
from urllib.parse import urlparse, parse_qs

def execute_action(action: str, payload: dict, tenant_ctx: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Payload must be a dictionary.")
    
    if action == "calculate_fee_structure":
        return calculate_fee_structure(payload)
    elif action == "optimize_split_payments":
        return optimize_split_payments(payload)
    elif action == "generate_reconciliation_report":
        return generate_reconciliation_report(payload)
    else:
        return {"status": "error", "message": "Unknown action."}

def calculate_fee_structure(payload: dict) -> dict:
    transaction_amount = Decimal(payload.get("transaction_amount", 0))
    payment_method = payload.get("payment_method", "")
    liberation_rate = payload.get("liberation_rate", "D+0")
    chargeback_score = Decimal(payload.get("chargeback_score", 0))
    
    fee_percentage = get_fee_percentage(payment_method)
    fee = transaction_amount * fee_percentage
    net_amount = transaction_amount - fee
    
    liberation_days = get_liberation_days(liberation_rate)
    liberation_date = datetime.now() + timedelta(days=liberation_days)
    
    return {
        "transaction_amount": float(transaction_amount),
        "fee": float(fee),
        "net_amount": float(net_amount),
        "liberation_date": liberation_date.isoformat(),
        "chargeback_score": float(chargeback_score),
        "fee_percentage": float(fee_percentage)
    }

def optimize_split_payments(payload: dict) -> dict:
    transaction_amount = Decimal(payload.get("transaction_amount", 0))
    payment_method = payload.get("payment_method", "")
    
    split_percentage = get_split_percentage(payment_method)
    split_amount = transaction_amount * split_percentage
    
    return {
        "transaction_amount": float(transaction_amount),
        "split_amount": float(split_amount),
        "remaining_amount": float(transaction_amount - split_amount)
    }

def generate_reconciliation_report(payload: dict) -> dict:
    transactions = payload.get("transactions", [])
    total_amount = sum(Decimal(tx.get("amount", 0)) for tx in transactions)
    
    return {
        "total_transactions": len(transactions),
        "total_amount": float(total_amount),
        "average_amount": float(total_amount / len(transactions)) if transactions else 0
    }

def handle_webhook(event_type: str, payload: dict, tenant_ctx: dict) -> dict:
    if event_type in ["invoice.payment_failed", "PAYMENT_OVERDUE", "orders/paid", "order.created"]:
        action = determine_action(event_type)
        result = execute_action(action, payload, tenant_ctx)
        return {"handled": True, "event_type": event_type, **result}
    return {"handled": False, "event_type": event_type}

def determine_action(event_type: str) -> str:
    action_map = {
        "invoice.payment_failed": "generate_reconciliation_report",
        "PAYMENT_OVERDUE": "optimize_split_payments",
        "orders/paid": "calculate_fee_structure",
        "order.created": "calculate_fee_structure"
    }
    return action_map.get(event_type, "calculate_fee_structure")

def get_fee_percentage(payment_method: str) -> Decimal:
    fees = {
        "PIX": Decimal("0.0099"),
        "QR": Decimal("0.02"),
        "Checkout Transparente": Decimal("0.025")
    }
    return fees.get(payment_method, Decimal("0.02"))

def get_liberation_days(liberation_rate: str) -> int:
    liberation_days_map = {
        "D+0": 0,
        "D+14": 14,
        "D+30": 30
    }
    return liberation_days_map.get(liberation_rate, 0)

def get_split_percentage(payment_method: str) -> Decimal:
    split_map = {
        "PIX": Decimal("0.5"),
        "QR": Decimal("0.4"),
        "Checkout Transparente": Decimal("0.3")
    }
    return split_map.get(payment_method, Decimal("0.5"))