import os
import stripe
from flask import Blueprint, request, jsonify, current_app, session
from datetime import datetime

payment_bp = Blueprint("payment", __name__, url_prefix="/payments")

@payment_bp.route("/create-checkout-session", methods=["POST"])
def create_checkout_session():
    """
    Create a Stripe Checkout session for the user's cart
    """
    try:
        # Validate request
        if not request.json:
            return jsonify({"error": "No JSON data provided"}), 400
        
        data = request.json
        cart_items = data.get("items", [])
        
        if not cart_items:
            return jsonify({"error": "Cart is empty"}), 400

        # Get user's cart from session/database
        user_cart = get_user_cart(session.get("user_id"))
        if not user_cart:
            return jsonify({"error": "Cart not found"}), 404

        # Build line items from cart
        line_items = []
        total_amount = 0
        
        for item in user_cart.items:
            # Validate product exists and has inventory
            product = get_product_by_id(item.product_id)
            if not product or product.stock_quantity < item.quantity:
                return jsonify({"error": f"Product {item.product_id} unavailable"}), 400
            
            line_items.append({
                "price_data": {
                    "currency": "sgd",  # SGD for Singapore
                    "product_data": {
                        "name": product.name,
                        "description": product.description[:100] if product.description else "",
                        "images": [product.image_url] if product.image_url else [],
                    },
                    "unit_amount": int(product.price * 100),  # Convert to cents
                },
                "quantity": item.quantity,
            })
            total_amount += product.price * item.quantity

        # Create order record in database first
        order = create_order(
            user_id=session.get("user_id"),
            items=user_cart.items,
            total_amount=total_amount,
            status="pending"
        )

        # Create Stripe Checkout session
        checkout_session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=line_items,
            mode="payment",
            customer_email=session.get("user_email"),  # Pre-fill email if available
            client_reference_id=order.id,  # Link to your order ID
            metadata={
                "order_id": order.id,
                "user_id": session.get("user_id", "anonymous"),
                "cart_id": session.get("cart_id", "")
            },
            success_url=request.host_url + "payments/success?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=request.host_url + "cart",
            shipping_address_collection={
                "allowed_countries": ["SG", "MY", "US", "GB"],  # Singapore + international
            },
            expires_at=int((datetime.now() + timedelta(hours=24)).timestamp()),  # 24h expiry
        )

        # Update order with Stripe session ID
        update_order_stripe_id(order.id, checkout_session.id)

        return jsonify({
            "sessionId": checkout_session.id,
            "publicKey": current_app.config["STRIPE_PUBLIC_KEY"]
        })

    except stripe.error.StripeError as e:
        current_app.logger.error(f"Stripe error: {str(e)}")
        return jsonify({"error": "Payment processing error"}), 400
    except Exception as e:
        current_app.logger.error(f"Unexpected error: {str(e)}")
        return jsonify({"error": "Internal server error"}), 500

@payment_bp.route("/success", methods=["GET"])
def payment_success():
    """
    Handle successful payment
    """
    session_id = request.args.get("session_id")
    
    if not session_id:
        return jsonify({"error": "Missing session ID"}), 400

    try:
        # Retrieve the checkout session
        checkout_session = stripe.checkout.Session.retrieve(session_id)
        
        # Verify payment was successful
        if checkout_session.payment_status == "paid":
            # Update order status in database
            order = update_order_status(
                checkout_session.metadata.order_id, 
                "completed",
                checkout_session.payment_intent
            )
            
            # Clear user's cart
            clear_user_cart(checkout_session.metadata.user_id)
            
            # Send confirmation email
            send_order_confirmation(order)
            
            return jsonify({
                "status": "success",
                "order_id": order.id,
                "amount": order.total_amount
            })
        else:
            return jsonify({"error": "Payment not completed"}), 400

    except Exception as e:
        current_app.logger.error(f"Error processing success: {str(e)}")
        return jsonify({"error": "Error verifying payment"}), 500

@payment_bp.route("/webhook", methods=["POST"])
def stripe_webhook():
    """
    Handle Stripe webhooks for payment events
    """
    payload = request.get_data()
    sig_header = request.headers.get("Stripe-Signature")
    webhook_secret = current_app.config["STRIPE_WEBHOOK_SECRET"]

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, webhook_secret
        )
    except ValueError as e:
        return jsonify({"error": "Invalid payload"}), 400
    except stripe.error.SignatureVerificationError as e:
        return jsonify({"error": "Invalid signature"}), 400

    # Handle different event types
    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        handle_successful_payment(session)
    elif event["type"] == "checkout.session.expired":
        session = event["data"]["object"]
        handle_expired_session(session)

    return jsonify({"status": "success"})

# Helper functions
def get_user_cart(user_id):
    """Retrieve user's cart from database"""
    # Your cart retrieval logic here
    pass

def get_product_by_id(product_id):
    """Retrieve product details"""
    # Your product retrieval logic here
    pass

def create_order(user_id, items, total_amount, status):
    """Create order record in database"""
    # Your order creation logic here
    pass

def handle_successful_payment(checkout_session):
    """Process successful payment from webhook"""
    # Update order, send email, etc.
    pass
