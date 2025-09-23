from flask import Blueprint, render_template, request, redirect, url_for, session, flash, abort
from models import Product, db
from datetime import datetime
import uuid
from flask import session

public_bp = Blueprint("public", __name__)

# -----------------------------
# Pricing options (cents)
# -----------------------------
SIZE_OPTIONS = {
    "20cm x 30cm": 0,        # base price
    "40cm x 60cm": 8000,     # +S$ 80.00
}
FRAME_OPTIONS = {
    "No frame": 0,
    "Black": 2000,           # +S$ 20.00
    "White": 2000,           # +S$ 20.00
}

# -----------------------------
# Helpers: cart & pricing
# -----------------------------
def _get_cart():
    """Return cart list from session, create if missing."""
    return session.setdefault("cart", [])

def _save_cart(cart):
    session["cart"] = cart
    session.modified = True

def _unit_price_cents(product, size, frame):
    return int(product.price_cents) + int(SIZE_OPTIONS.get(size, 0)) + int(FRAME_OPTIONS.get(frame, 0))

def _cart_totals():
    cart = _get_cart()
    total = sum(int(item["unit_price_cents"]) * int(item["qty"]) for item in cart)
    return total

# -----------------------------
# Public pages
# -----------------------------
@public_bp.route("/", endpoint="index")
def home():
    return render_template("home.html")

def _build_products_query():
    q          = request.args.get("q", "").strip()
    min_price  = request.args.get("min_price", type=int)
    max_price  = request.args.get("max_price", type=int)
    category   = request.args.get("category", "").strip()
    media_type = request.args.get("media_type", "").strip()

    products_q = Product.query
    if q:
        products_q = products_q.filter(Product.title.ilike(f"%{q}%"))
    if min_price is not None:
        products_q = products_q.filter(Product.price_cents >= min_price * 100)
    if max_price is not None:
        products_q = products_q.filter(Product.price_cents <= max_price * 100)
    if category:
        products_q = products_q.filter_by(category=category)
    if media_type:
        products_q = products_q.filter(Product.mime_type.ilike(f"{media_type}%"))

    filters = {
        "q": q, "min_price": min_price, "max_price": max_price,
        "category": category, "media_type": media_type,
    }
    return products_q, filters

@public_bp.route("/shop")
def shop():
    products_q, filters = _build_products_query()
    products = products_q.order_by(Product.created_at.desc()).all()
    categories  = [c[0] for c in db.session.query(Product.category).distinct() if c[0]]
    media_types = [m[0] for m in db.session.query(Product.mime_type).distinct() if m[0]]
    return render_template(
        "shop.html",
        products=products,
        categories=categories,
        media_types=media_types,
        filters=filters,
    )

@public_bp.route("/about")
def about():
    return render_template("about.html")

@public_bp.route("/contact")
def contact():
    return render_template("contact.html")

# -----------------------------
# Product detail (GET shows page, POST adds to cart)
# -----------------------------
@public_bp.route("/product/<int:product_id>", methods=["GET", "POST"])
def product(product_id):
    p = Product.query.get_or_404(product_id)

    if request.method == "POST":
        size  = request.form.get("size", "20cm x 30cm")
        frame = request.form.get("frame", "No frame")
        qty   = request.form.get("qty", type=int, default=1)
        qty   = 1 if qty is None or qty < 1 else qty

        unit_price = _unit_price_cents(p, size, frame)

        cart = _get_cart()
        # merge with existing same (product,size,frame)
        for item in cart:
            if item["product_id"] == p.id and item["size"] == size and item["frame"] == frame:
                item["qty"] += qty
                _save_cart(cart)
                flash("Added to cart.", "success")
                return redirect(url_for("public.cart"))

        # else push new line
        cart.append({
            "product_id": p.id,
            "title": p.title,
            "size": size,
            "frame": frame,
            "qty": qty,
            "unit_price_cents": unit_price,
            # show image in cart (your files live under static/uploads)
            "image": p.media_key,     # assume Product.media_key is the filename
        })
        _save_cart(cart)
        flash("Added to cart.", "success")
        return redirect(url_for("public.cart"))

    # GET: show page
    return render_template(
        "product.html",
        product=p,
        size_options=SIZE_OPTIONS,    # dict for select
        frame_options=FRAME_OPTIONS,  # dict for select
    )

# -----------------------------
# Cart pages & actions
# -----------------------------

@public_bp.route("/cart")
def cart():
    cart_raw = session.get("cart", [])
    items = []
    total = 0

    for idx, it in enumerate(cart_raw):
        # basic fields with safe defaults
        pid   = it.get("product_id") or it.get("id")
        qty   = int(it.get("qty", 1))
        size  = it.get("size", "20cm x 30cm")
        frame = it.get("frame", "No frame")

        # skip if product was removed from DB
        p = Product.query.get(pid)
        if not p:
            continue

        # If old cart entry has no unit price, recompute and persist it
        unit = it.get("unit_price_cents")
        if unit is None:
            size_add  = int(SIZE_OPTIONS.get(size, 0))
            frame_add = int(FRAME_OPTIONS.get(frame, 0))
            unit = int(p.price_cents) + size_add + frame_add
            it["unit_price_cents"] = unit  # normalize old entry

        subtotal = int(unit) * qty
        total += subtotal

        items.append({
            "idx": idx,
            "title": p.title,
            "image": p.media_key,                # stored under static/uploads/
            "size": size,
            "frame": frame,
            "qty": qty,
            "unit_price_cents": unit,
            "subtotal_cents": subtotal,
        })

    # Save normalized cart back into the session
    session["cart"] = cart_raw
    session.modified = True

    return render_template("cart.html", items=items, total=total)

@public_bp.route("/cart/inc/<int:item_idx>", methods=["POST"])
def cart_inc(item_idx):
    cart = _get_cart()
    if 0 <= item_idx < len(cart):
        cart[item_idx]["qty"] += 1
        _save_cart(cart)
    return redirect(url_for("public.cart"))

@public_bp.route("/cart/dec/<int:item_idx>", methods=["POST"])
def cart_dec(item_idx):
    cart = _get_cart()
    if 0 <= item_idx < len(cart):
        cart[item_idx]["qty"] = max(1, int(cart[item_idx]["qty"]) - 1)
        _save_cart(cart)
    return redirect(url_for("public.cart"))

@public_bp.route("/cart/del/<int:item_idx>", methods=["POST"])
def cart_del(item_idx):
    cart = _get_cart()
    if 0 <= item_idx < len(cart):
        cart.pop(item_idx)
        _save_cart(cart)
    return redirect(url_for("public.cart"))

# -----------------------------
# Checkout → Confirmation (very simple demo flow)
# -----------------------------
@public_bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    cart = _get_cart()
    if not cart:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("public.shop"))

    total = _cart_totals()

    if request.method == "POST":
        # In a real app: charge payment & create DB Order record.
        # Here we just clear cart and show a confirmation number.
        order_no = uuid.uuid4().hex[:8].upper()
        session["cart"] = []
        session.modified = True
        return redirect(url_for("public.confirmation", order_no=order_no))

    # GET: show simple checkout (you said you already have checkout.html)
    return render_template("checkout.html", total=total, items=cart)

@public_bp.route("/confirmation")
def confirmation():
    order_no = request.args.get("order_no")
    if not order_no:
        return redirect(url_for("public.shop"))
    return render_template("confirmation.html", order_no=order_no)


@public_bp.app_context_processor
def inject_cart_count():
    cart = session.get("cart", [])
    try:
        count = sum(int(item.get("qty", 1)) for item in cart)
    except Exception:
        count = 0
    return {"cart_count": count}