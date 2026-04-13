"""
Worldpay Text-to-Pay BEN Event Callback Application

This app handles:
1. OAuth 2.0 token endpoint (for Worldpay to authenticate)
2. Webhook endpoint (to receive BEN events)
"""

from flask import Flask, request, jsonify
from functools import wraps
import jwt
import datetime
import uuid
import logging
import os
import json

# Load .env file if it exists
from dotenv import load_dotenv
load_dotenv()

app = Flask(__name__)

# Configuration from environment variables (.env file)
CONFIG = {
    "CLIENT_ID": os.getenv("OAUTH_CLIENT_ID", "dev-client-id"),
    "CLIENT_SECRET": os.getenv("OAUTH_CLIENT_SECRET", "dev-client-secret"),
    "JWT_SECRET": os.getenv("JWT_SECRET", "dev-jwt-secret"),
    "TOKEN_EXPIRY_SECONDS": int(os.getenv("TOKEN_EXPIRY_SECONDS", "3600"))
}

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# =============================================================================
# OAuth 2.0 Token Endpoint
# =============================================================================

@app.route('/oauth/token', methods=['POST'])
def get_token():
    """
    OAuth 2.0 Client Credentials endpoint.
    Worldpay calls this to get an access token before sending events.
    """
    # Get credentials from request
    client_id = request.form.get('client_id')
    client_secret = request.form.get('client_secret')
    grant_type = request.form.get('grant_type')
    
    logger.info(f"Token request received - client_id: {client_id}, grant_type: {grant_type}")
    
    # Validate grant type
    if grant_type != 'client_credentials':
        logger.warning(f"Invalid grant_type: {grant_type}")
        return jsonify({
            "error": "unsupported_grant_type",
            "error_description": "Only client_credentials grant type is supported"
        }), 400
    
    # Validate credentials
    if client_id != CONFIG["CLIENT_ID"] or client_secret != CONFIG["CLIENT_SECRET"]:
        logger.warning(f"Invalid credentials for client_id: {client_id}")
        return jsonify({
            "error": "invalid_client",
            "error_description": "Invalid client credentials"
        }), 401
    
    # Generate JWT token
    expiry = datetime.datetime.utcnow() + datetime.timedelta(seconds=CONFIG["TOKEN_EXPIRY_SECONDS"])
    token_payload = {
        "sub": client_id,
        "iat": datetime.datetime.utcnow(),
        "exp": expiry,
        "jti": str(uuid.uuid4())
    }
    
    access_token = jwt.encode(token_payload, CONFIG["JWT_SECRET"], algorithm="HS256")
    
    logger.info(f"Token issued for client_id: {client_id}")
    
    return jsonify({
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": CONFIG["TOKEN_EXPIRY_SECONDS"]
    })


# =============================================================================
# Token Verification Decorator
# =============================================================================

def require_auth(f):
    """Decorator to verify Bearer token on protected endpoints."""
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization')
        
        if not auth_header:
            logger.warning("Missing Authorization header")
            return jsonify({"error": "Missing Authorization header"}), 401
        
        try:
            # Extract token from "Bearer <token>"
            parts = auth_header.split()
            if len(parts) != 2 or parts[0].lower() != 'bearer':
                raise ValueError("Invalid Authorization header format")
            
            token = parts[1]
            
            # Verify token
            payload = jwt.decode(token, CONFIG["JWT_SECRET"], algorithms=["HS256"])
            request.token_payload = payload
            
        except jwt.ExpiredSignatureError:
            logger.warning("Token has expired")
            return jsonify({"error": "Token has expired"}), 401
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {str(e)}")
            return jsonify({"error": "Invalid token"}), 401
        except ValueError as e:
            logger.warning(f"Auth header error: {str(e)}")
            return jsonify({"error": str(e)}), 401
        
        return f(*args, **kwargs)
    return decorated


# =============================================================================
# BEN Event Webhook Endpoint
# =============================================================================

@app.route('/webhooks/texttopay', methods=['POST'])
@require_auth
def handle_texttopay_event():
    """
    Webhook endpoint to receive Worldpay Text-to-Pay BEN events.
    """
    try:
        payload = request.get_json()
        
        if not payload:
            logger.warning("Empty payload received")
            return jsonify({"error": "Empty payload"}), 400
        
        # Extract event info
        event_type = payload.get("eventType")
        notification_id = payload.get("notificationId")
        data = payload.get("data", {})
        
        logger.info(f"Event received - type: {event_type}, notification_id: {notification_id}")
        
        # Handle Text-to-Pay conversation status event
        if event_type == "texttopay.conversation.status":
            handle_conversation_status(data, notification_id)
        else:
            logger.warning(f"Unknown event type: {event_type}")
        
        return jsonify({"status": "received", "notificationId": notification_id}), 200
    
    except Exception as e:
        logger.error(f"Error processing webhook: {str(e)}")
        return jsonify({"error": "Internal server error"}), 500


def handle_conversation_status(data: dict, notification_id: str):
    """
    Process the texttopay.conversation.status event.
    """
    # Extract key fields
    merchant_id = data.get("merchantId")
    customer_id = data.get("customerId")
    
    payment_details = data.get("paymentDetails", {})
    payment_id = payment_details.get("id")
    payment_status = payment_details.get("status")
    total_amount = payment_details.get("totalAmount")
    currency = payment_details.get("currency")
    
    invoice_details = data.get("invoiceDetails", [])
    invoice_reference = invoice_details[0].get("reference") if invoice_details else None
    
    transaction_details = data.get("transactionDetails", {})
    transaction_status = transaction_details.get("status")
    
    contact_details = data.get("contactDetails", {})
    phone_number = contact_details.get("phoneNumber")
    
    logger.info(f"""
    ============================================
    PAYMENT STATUS UPDATE
    ============================================
    Notification ID:  {notification_id}
    Merchant ID:      {merchant_id}
    Customer ID:      {customer_id}
    Phone:            {phone_number}
    Invoice Ref:      {invoice_reference}
    Payment ID:       {payment_id}
    Payment Status:   {payment_status}
    Transaction:      {transaction_status}
    Amount:           {total_amount} {currency}
    ============================================
    """)
    
    # Handle different payment statuses
    if payment_status == "completed":
        on_payment_completed(
            invoice_reference=invoice_reference,
            payment_id=payment_id,
            amount=total_amount,
            currency=currency,
            customer_id=customer_id,
            merchant_id=merchant_id
        )
    elif payment_status == "failed":
        on_payment_failed(
            invoice_reference=invoice_reference,
            payment_id=payment_id,
            customer_id=customer_id
        )
    elif payment_status == "in-progress":
        on_payment_in_progress(
            invoice_reference=invoice_reference,
            payment_id=payment_id
        )
    else:
        logger.info(f"Unhandled payment status: {payment_status}")


# =============================================================================
# Event Storage
# =============================================================================

EVENTS_FILE = os.path.join(os.path.dirname(__file__), "events.json")


def save_event_to_file(event_data: dict):
    """
    Save event data to a JSON file for persistence.
    Each event is appended to the events.json file.
    """
    try:
        # Load existing events
        if os.path.exists(EVENTS_FILE):
            with open(EVENTS_FILE, "r") as f:
                events = json.load(f)
        else:
            events = []
        
        # Append new event
        events.append(event_data)
        
        # Save back to file
        with open(EVENTS_FILE, "w") as f:
            json.dump(events, f, indent=2)
        
        logger.info(f"Event saved to {EVENTS_FILE}")
    except Exception as e:
        logger.error(f"Failed to save event: {str(e)}")


def get_all_events():
    """Get all saved events."""
    if os.path.exists(EVENTS_FILE):
        with open(EVENTS_FILE, "r") as f:
            return json.load(f)
    return []


# =============================================================================
# Payment Status Handlers
# =============================================================================

def on_payment_completed(invoice_reference: str, payment_id: str, amount: int, 
                         currency: str, customer_id: str, merchant_id: str):
    """
    Handle successful payment completion.
    - Update database
    - Trigger SmartFlow confirmation message
    - Log transaction
    """
    logger.info(f"✅ Payment COMPLETED for invoice: {invoice_reference}")
    
    # Save event to JSON file
    event_data = {
        "invoice_reference": invoice_reference,
        "payment_id": payment_id,
        "amount": amount,
        "currency": currency,
        "customer_id": customer_id,
        "merchant_id": merchant_id,
        "status": "completed",
        "timestamp": datetime.datetime.utcnow().isoformat()
    }
    save_event_to_file(event_data)
    
    # TODO: Trigger SmartFlow to send confirmation message
    # trigger_smartflow_confirmation(customer_id, invoice_reference, amount)
    
    logger.info(f"Invoice {invoice_reference} marked as PAID - Amount: ${amount/100:.2f} {currency}")


def on_payment_failed(invoice_reference: str, payment_id: str, customer_id: str):
    """
    Handle failed payment.
    - Update database
    - Notify merchant
    - Optionally trigger retry flow
    """
    logger.warning(f"❌ Payment FAILED for invoice: {invoice_reference}")
    
    # Save event to JSON file
    event_data = {
        "invoice_reference": invoice_reference,
        "payment_id": payment_id,
        "customer_id": customer_id,
        "status": "failed",
        "timestamp": datetime.datetime.utcnow().isoformat()
    }
    save_event_to_file(event_data)
    
    # TODO: Notify merchant of failed payment
    # notify_merchant(invoice_reference, "Payment failed")


def on_payment_in_progress(invoice_reference: str, payment_id: str):
    """
    Handle payment in progress (customer received invoice).
    """
    logger.info(f"⏳ Payment IN PROGRESS for invoice: {invoice_reference}")
    
    # Save event to JSON file
    event_data = {
        "invoice_reference": invoice_reference,
        "payment_id": payment_id,
        "status": "in-progress",
        "timestamp": datetime.datetime.utcnow().isoformat()
    }
    save_event_to_file(event_data)


# =============================================================================
# Health Check & Events Endpoints
# =============================================================================

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint for monitoring."""
    return jsonify({
        "status": "healthy",
        "service": "worldpay-callback",
        "timestamp": datetime.datetime.utcnow().isoformat()
    })


@app.route('/events', methods=['GET'])
def get_events():
    """View all saved events."""
    events = get_all_events()
    return jsonify({
        "total": len(events),
        "events": events
    })


# =============================================================================
# Main
# =============================================================================

if __name__ == '__main__':
    logger.info("Starting Worldpay Text-to-Pay Callback Server...")
    logger.info(f"OAuth Client ID: {CONFIG['CLIENT_ID']}")
    
    # Run the server
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True
    )
