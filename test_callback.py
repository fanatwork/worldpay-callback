"""
Test script to simulate Worldpay BEN events locally.
Run this to test your callback endpoint.
"""

import requests
import json
import os
from dotenv import load_dotenv

# Load .env file
load_dotenv()

BASE_URL = "http://localhost:5000"

# Load credentials from .env (same as app.py uses)
CLIENT_ID = os.getenv("OAUTH_CLIENT_ID", "dev-client-id")
CLIENT_SECRET = os.getenv("OAUTH_CLIENT_SECRET", "dev-client-secret")


def test_oauth_token():
    """Test getting an OAuth token."""
    print("\n" + "="*50)
    print("TEST: OAuth Token Endpoint")
    print("="*50)
    
    response = requests.post(
        f"{BASE_URL}/oauth/token",
        data={
            "grant_type": "client_credentials",
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET
        }
    )
    
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    if response.status_code == 200:
        return response.json()["access_token"]
    return None


def test_webhook_completed(token: str):
    """Test webhook with a completed payment event."""
    print("\n" + "="*50)
    print("TEST: Webhook - Payment Completed")
    print("="*50)
    
    payload = {
        "data": {
            "customerId": "9faea7f4-0c00-45ba-b4b8-c340a750640b",
            "merchantId": "4445068958529",
            "contactDetails": {
                "email": "test@example.com",
                "phoneNumber": "+15551234567"
            },
            "invoiceDetails": [
                {
                    "reference": "INV-2026-0042"
                }
            ],
            "paymentDetails": {
                "id": "069fd0e2-d35d-4cc8-b857-77b8199b7438",
                "status": "completed",
                "currency": "USD",
                "totalAmount": 15000,
                "createdDateTime": "2026-04-08T15:24:52.855441Z",
                "lastUpdatedDateTime": "2026-04-08T15:25:37.187064Z"
            },
            "transactionDetails": {
                "action": "CHARGE",
                "amount": 15000,
                "status": "SETTLING",
                "paymentMethod": {
                    "id": "cc1d327f-7584-4f20-93b4-0ce700b0f873",
                    "type": "CreditCard",
                    "identifier": "1111"
                },
                "paymentGateway": {
                    "authCode": "419d4de1-b1f2-4800-8e77-76a261d2d545",
                    "gatewayTransactionId": "7a7c35e7-5bc9-4d0c-9bb6-7bfc5b7e00d2",
                    "customerReferenceNumber": "INV-2026-0042"
                }
            }
        },
        "version": "2.0",
        "createdAt": "2026-04-08T15:25:37.632Z",
        "eventType": "texttopay.conversation.status",
        "eventCount": 1,
        "notificationId": "4285d61e-b856-41b8-a5a1-4c5d140489ed"
    }
    
    response = requests.post(
        f"{BASE_URL}/webhooks/texttopay",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        },
        json=payload
    )
    
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")


def test_webhook_failed(token: str):
    """Test webhook with a failed payment event."""
    print("\n" + "="*50)
    print("TEST: Webhook - Payment Failed")
    print("="*50)
    
    payload = {
        "data": {
            "customerId": "9faea7f4-0c00-45ba-b4b8-c340a750640b",
            "merchantId": "4445068958529",
            "contactDetails": {
                "phoneNumber": "+15551234567"
            },
            "invoiceDetails": [
                {
                    "reference": "INV-2026-0043"
                }
            ],
            "paymentDetails": {
                "id": "abcd1234-d35d-4cc8-b857-77b8199b7438",
                "status": "failed",
                "currency": "USD",
                "totalAmount": 5000
            },
            "transactionDetails": {
                "action": "CHARGE",
                "amount": 5000,
                "status": "DECLINED"
            }
        },
        "eventType": "texttopay.conversation.status",
        "notificationId": "failed-event-001"
    }
    
    response = requests.post(
        f"{BASE_URL}/webhooks/texttopay",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        },
        json=payload
    )
    
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")


def test_webhook_no_auth():
    """Test webhook without authentication (should fail)."""
    print("\n" + "="*50)
    print("TEST: Webhook - No Auth (should fail)")
    print("="*50)
    
    response = requests.post(
        f"{BASE_URL}/webhooks/texttopay",
        headers={"Content-Type": "application/json"},
        json={"test": "data"}
    )
    
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")


def test_health_check():
    """Test health check endpoint."""
    print("\n" + "="*50)
    print("TEST: Health Check")
    print("="*50)
    
    response = requests.get(f"{BASE_URL}/health")
    
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")


if __name__ == "__main__":
    print("\n🚀 Starting Worldpay Callback Tests\n")
    
    # Test health check
    test_health_check()
    
    # Test OAuth token
    token = test_oauth_token()
    
    if token:
        # Test webhook with valid token
        test_webhook_completed(token)
        test_webhook_failed(token)
    
    # Test webhook without auth
    test_webhook_no_auth()
    
    print("\n✅ Tests completed!\n")
