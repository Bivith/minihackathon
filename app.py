import os
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, flash
from pymongo import MongoClient
from bson.objectid import ObjectId
from dotenv import load_dotenv
from seed_books import seed_books



# Load environment variables
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

# Debug prints
print(f"🔍 MONGO_URI: {os.getenv('MONGO_URI')}")
print(f"🔍 DB_NAME: {os.getenv('DB_NAME')}")

# Flask app
app = Flask(__name__)
app.secret_key = "yoursecretkey"

# Connect to MongoDB
MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = os.getenv("DB_NAME")
client = MongoClient(MONGO_URI)
db = client[DB_NAME]            # ✅ Database object
books_col = db["books"]
orders_col = db["orders"]# ✅ Collection object

# Auto-seed if no books
if books_col.count_documents({}) == 0:
    from seed_books import seed_books
    seed_books()

# Admin credentials (simple): set ADMIN_PASSWORD in env. For production use a proper auth system.
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

# ---------- Helper functions ----------

@app.route("/")
def home():
    books = list(books_col.find())
    return render_template("index.html", books=books)


def get_cart():
    return session.setdefault("cart", {})

def cart_total_and_items(cart):
    items = []
    total = 0.0
    for book_id, qty in cart.items():
        book = books_col.find_one({"_id": ObjectId(book_id)})
        if not book:
            continue
        price = float(book.get("price", 0))
        subtotal = price * int(qty)
        items.append({
            "book": book,
            "qty": int(qty),
            "subtotal": subtotal
        })
        total += subtotal
    return items, total

# ---------- Public Routes ----------
@app.route("/")
def index():
    q = request.args.get("q", "")
    if q:
        cursor = books_col.find({"$text": {"$search": q}})
    else:
        cursor = books_col.find().sort("title", 1)
    books = list(cursor)
    return render_template("index.html", books=books, q=q)

@app.route("/search", methods=["GET"])
def search():
    query = request.args.get("q", "")
    books = list(DB_NAME.books.find({"title": {"$regex": query, "$options": "i"}}))
    return render_template("index.html", books=books, search_query=query)


@app.route("/book/<book_id>")
def book_detail(book_id):
    book = books_col.find_one({"_id": ObjectId(book_id)})
    if not book:
        flash("Book not found.", "warning")
        return redirect(url_for("index"))
    return render_template("book_detail.html", book=book)

@app.route("/cart")
def cart():
    cart = get_cart()
    items, total = cart_total_and_items(cart)
    return render_template("cart.html", items=items, total=total)

@app.route("/cart/add/<book_id>", methods=["POST"])
def add_to_cart(book_id):
    cart = get_cart()
    qty = int(request.form.get("qty", 1))
    if cart.get(book_id):
        cart[book_id] = int(cart[book_id]) + qty
    else:
        cart[book_id] = qty
    session["cart"] = cart
    flash("Added to cart.", "success")
    return redirect(request.referrer or url_for("index"))

@app.route("/cart/update", methods=["POST"])
def update_cart():
    cart = get_cart()
    for book_id, qty in request.form.items():
        try:
            q = int(qty)
        except:
            q = 0
        if q <= 0:
            cart.pop(book_id, None)
        else:
            cart[book_id] = q
    session["cart"] = cart
    flash("Cart updated.", "success")
    return redirect(url_for("cart"))

@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    cart = get_cart()
    items, total = cart_total_and_items(cart)
    if not items:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("index"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        address = request.form.get("address", "").strip()
        if not name or not email or not address:
            flash("Please fill all details.", "danger")
            return render_template("checkout.html", items=items, total=total)

        order = {
            "customer_name": name,
            "email": email,
            "address": address,
            "items": [{
                "book_id": ObjectId(it["book"]["_id"]),
                "title": it["book"]["title"],
                "qty": it["qty"],
                "price": float(it["book"]["price"]),
                "subtotal": float(it["subtotal"])
            } for it in items],
            "total": float(total),
            "status": "placed",
            "created_at": datetime.utcnow()
        }
        res = orders_col.insert_one(order)

        # Clear cart
        session["cart"] = {}
        return render_template("order_confirm.html", order_id=str(res.inserted_id), order=order)

    return render_template("checkout.html", items=items, total=total)

# ---------- Admin routes ----------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        password = request.form.get("password", "")
        if password == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            flash("Logged in as admin.", "success")
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid password.", "danger")
            return redirect(url_for("admin_login"))
    return render_template("admin_login.html")

def admin_required(func):
    from functools import wraps
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            flash("Please login as admin.", "warning")
            return redirect(url_for("admin_login"))
        return func(*args, **kwargs)
    return wrapper

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    flash("Logged out.", "info")
    return redirect(url_for("index"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    total_books = books_col.count_documents({})
    total_orders = orders_col.count_documents({})
    # total sales overall
    pipeline = [
        {"$group": {"_id": None, "total": {"$sum": "$total"}}}
    ]
    agg = list(orders_col.aggregate(pipeline))
    total_sales = float(agg[0]["total"]) if agg else 0.0
    return render_template("admin_dashboard.html", total_books=total_books, total_orders=total_orders, total_sales=total_sales)

@app.route("/admin/books")
@admin_required
def admin_books():
    books = list(books_col.find().sort("title", 1))
    return render_template("admin_books.html", books=books)

@app.route("/admin/books/add", methods=["GET", "POST"])
@admin_required
def admin_add_book():
    if request.method == "POST":
        title = request.form.get("title","").strip()
        author = request.form.get("author","").strip()
        price = float(request.form.get("price") or 0)
        description = request.form.get("description","").strip()
        image = request.form.get("image","").strip()  # for simplicity use image URL
        book = {
            "title": title,
            "author": author,
            "price": price,
            "description": description,
            "image": image
        }
        books_col.insert_one(book)
        flash("Book added.", "success")
        return redirect(url_for("admin_books"))
    return render_template("admin_edit_book.html", book=None)

@app.route("/admin/books/edit/<book_id>", methods=["GET", "POST"])
@admin_required
def admin_edit_book(book_id):
    book = books_col.find_one({"_id": ObjectId(book_id)})
    if not book:
        flash("Book not found.", "warning")
        return redirect(url_for("admin_books"))
    if request.method == "POST":
        title = request.form.get("title","").strip()
        author = request.form.get("author","").strip()
        price = float(request.form.get("price") or 0)
        description = request.form.get("description","").strip()
        image = request.form.get("image","").strip()
        books_col.update_one({"_id": book["_id"]}, {"$set": {
            "title": title, "author": author, "price": price,
            "description": description, "image": image
        }})
        flash("Book updated.", "success")
        return redirect(url_for("admin_books"))
    return render_template("admin_edit_book.html", book=book)

@app.route("/admin/books/delete/<book_id>", methods=["POST"])
@admin_required
def admin_delete_book(book_id):
    books_col.delete_one({"_id": ObjectId(book_id)})
    flash("Book deleted.", "info")
    return redirect(url_for("admin_books"))

@app.route("/admin/orders")
@admin_required
def admin_orders():
    orders = list(orders_col.find().sort("created_at", -1))
    return render_template("admin_orders.html", orders=orders)

@app.route("/admin/orders/update_status/<order_id>", methods=["POST"])
@admin_required
def admin_update_status(order_id):
    new_status = request.form.get("status")
    orders_col.update_one({"_id": ObjectId(order_id)}, {"$set": {"status": new_status}})
    flash("Order status updated.", "success")
    return redirect(url_for("admin_orders"))

@app.route("/admin/sales")
@admin_required
def admin_sales():
    # Sales per day (last 30 days) and per week (last 12 weeks)
    now = datetime.utcnow()
    start_30 = now - timedelta(days=30)
    pipeline_days = [
        {"$match": {"created_at": {"$gte": start_30}}},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
            "total_sales": {"$sum": "$total"},
            "orders": {"$sum": 1}
        }},
        {"$sort": {"_id": 1}}
    ]
    daily = list(orders_col.aggregate(pipeline_days))

    start_84 = now - timedelta(weeks=12)
    pipeline_weeks = [
        {"$match": {"created_at": {"$gte": start_84}}},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%U", "date": "$created_at"}},  # year-weeknum
            "total_sales": {"$sum": "$total"},
            "orders": {"$sum": 1}
        }},
        {"$sort": {"_id": 1}}
    ]
    weekly = list(orders_col.aggregate(pipeline_weeks))

    return render_template("admin_dashboard.html", daily=daily, weekly=weekly, sales_mode=True)

# ---------- Search index creation (optional) ----------
@app.cli.command("create-text-index")
def create_text_index():
    books_col.create_index([("title", "text"), ("author", "text"), ("description", "text")])
    print("Text index created.")

# ---------- Run ----------
if __name__ == "__main__":
    app.run(debug=True)
