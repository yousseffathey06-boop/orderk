from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-secret-before-deployment"
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{BASE_DIR / 'orderk.db'}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="customer")  # customer, seller, admin
    governorate = db.Column(db.String(80), default="القاهرة")

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    description = db.Column(db.Text, default="")
    price = db.Column(db.Float, nullable=False)
    image = db.Column(db.String(500), default="")
    stock = db.Column(db.Integer, default=10)
    seller_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    customer_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    address = db.Column(db.String(300), nullable=False)
    governorate = db.Column(db.String(80), nullable=False)
    total = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(30), default="جديد")
    items_text = db.Column(db.Text, nullable=False)

def current_user():
    if "user_id" not in session:
        return None
    return db.session.get(User, session["user_id"])

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("سجّل الدخول أولاً.")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

@app.context_processor
def inject_user():
    return {"logged_user": current_user(), "cart_count": sum(session.get("cart", {}).values())}

@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    query = Product.query
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    if category:
        query = query.filter_by(category=category)
    products = query.order_by(Product.id.desc()).all()
    categories = [x[0] for x in db.session.query(Product.category).distinct().all()]
    return render_template("index.html", products=products, categories=categories, q=q, selected_category=category)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "customer")
        governorate = request.form.get("governorate", "القاهرة")
        if not name or not email or len(password) < 8:
            flash("اكتب البيانات بشكل صحيح. كلمة المرور يجب ألا تقل عن 8 أحرف.")
        elif User.query.filter_by(email=email).first():
            flash("البريد الإلكتروني مستخدم بالفعل.")
        else:
            user = User(name=name, email=email, password_hash=generate_password_hash(password),
                        role=role if role in ("customer", "seller") else "customer", governorate=governorate)
            db.session.add(user); db.session.commit()
            session["user_id"] = user.id
            flash("تم إنشاء الحساب بنجاح.")
            return redirect(url_for("index"))
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, request.form.get("password", "")):
            session["user_id"] = user.id
            return redirect(url_for("index"))
        flash("البريد الإلكتروني أو كلمة المرور غير صحيحة.")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/product/<int:product_id>")
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    return render_template("product.html", product=product)

@app.route("/cart")
def cart():
    cart_data = session.get("cart", {})
    products = []
    total = 0
    for pid, qty in cart_data.items():
        product = db.session.get(Product, int(pid))
        if product:
            subtotal = product.price * qty
            total += subtotal
            products.append({"product": product, "qty": qty, "subtotal": subtotal})
    return render_template("cart.html", items=products, total=total)


@app.post("/cart/add/<int:product_id>")
def add_to_cart(product_id):
    product = Product.query.get_or_404(product_id)

    if product.stock <= 0:
        flash("عذراً، هذا المنتج غير متوفر حالياً.")
        return redirect(request.referrer or url_for("index"))

    cart_data = session.get("cart", {})
    key = str(product.id)

    current_qty = int(cart_data.get(key, 0))

    if current_qty >= product.stock:
        flash("وصلت للحد الأقصى من الكمية المتاحة.")
    else:
        cart_data[key] = current_qty + 1
        session["cart"] = cart_data
        flash("تمت إضافة المنتج إلى السلة بنجاح.")

    return redirect(request.referrer or url_for("index"))

    product = Product.query.get_or_404(product_id)
    cart_data = session.get("cart", {})
    key = str(product.id)
    cart_data[key] = min(cart_data.get(key, 0) + 1, product.stock)
    session["cart"] = cart_data
    flash("تمت إضافة المنتج إلى السلة.")
    return redirect(request.referrer or url_for("index"))

@app.post("/cart/remove/<int:product_id>")
def remove_from_cart(product_id):
    cart_data = session.get("cart", {})
    cart_data.pop(str(product_id), None)
    session["cart"] = cart_data
    return redirect(url_for("cart"))

@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    cart_data = session.get("cart", {})
    if not cart_data:
        flash("السلة فارغة.")
        return redirect(url_for("index"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        governorate = request.form.get("governorate", "").strip()
        if not all([name, phone, address, governorate]):
            flash("أكمل بيانات التوصيل.")
            return redirect(url_for("checkout"))
        lines, total = [], 0
        for pid, qty in cart_data.items():
            product = db.session.get(Product, int(pid))
            if not product or product.stock < qty:
                flash("أحد المنتجات لم يعد متاحاً بالكمية المطلوبة.")
                return redirect(url_for("cart"))
            total += product.price * qty
            lines.append(f"{product.name} × {qty}")
            product.stock -= qty
        order = Order(customer_id=current_user().id, customer_name=name, phone=phone,
                      address=address, governorate=governorate, total=total,
                      items_text="، ".join(lines))
        db.session.add(order); db.session.commit()
        session["cart"] = {}
        return redirect(url_for("order_success", order_id=order.id))
    return render_template("checkout.html")

@app.route("/order-success/<int:order_id>")
@login_required
def order_success(order_id):
    order = Order.query.filter_by(id=order_id, customer_id=current_user().id).first_or_404()
    return render_template("success.html", order=order)

@app.route("/my-orders")
@login_required
def my_orders():
    orders = Order.query.filter_by(customer_id=current_user().id).order_by(Order.id.desc()).all()
    return render_template("orders.html", orders=orders)

@app.route("/seller")
@login_required
def seller():
    if current_user().role not in ("seller", "admin"):
        flash("هذه الصفحة مخصصة للبائعين.")
        return redirect(url_for("index"))
    products = Product.query.filter_by(seller_id=current_user().id).all()
    return render_template("seller.html", products=products)

@app.post("/seller/add")
@login_required
def seller_add():
    if current_user().role not in ("seller", "admin"):
        return redirect(url_for("index"))
    try:
        product = Product(name=request.form["name"].strip(), category=request.form["category"].strip(),
                          description=request.form.get("description", "").strip(),
                          price=float(request.form["price"]), image=request.form.get("image", "").strip(),
                          stock=max(0, int(request.form.get("stock", 1))), seller_id=current_user().id)
        if product.price <= 0 or not product.name or not product.category:
            raise ValueError()
        db.session.add(product); db.session.commit()
        flash("تم نشر المنتج.")
    except (ValueError, KeyError):
        flash("راجع بيانات المنتج والسعر والكمية.")
    return redirect(url_for("seller"))

@app.route("/admin")
@login_required
def admin():
    if current_user().role != "admin":
        flash("غير مصرح لك بدخول لوحة الإدارة.")
        return redirect(url_for("index"))
    return render_template("admin.html", users=User.query.count(), products=Product.query.count(),
                           orders=Order.query.order_by(Order.id.desc()).all())

@app.post("/admin/order/<int:order_id>")
@login_required
def update_order(order_id):
    if current_user().role != "admin":
        return redirect(url_for("index"))
    order = Order.query.get_or_404(order_id)
    status = request.form.get("status")
    if status in ("جديد", "قيد التجهيز", "خرج للتوصيل", "تم التسليم", "ملغي"):
        order.status = status
        db.session.commit()
    return redirect(url_for("admin"))

@app.cli.command("init-db")
def init_db():
    db.create_all()
    if Product.query.count() == 0:
        samples = [
            Product(name="سماعة لاسلكية", category="إلكترونيات", description="سماعة بلوتوث للاستخدام اليومي.", price=650, image="", stock=12),
            Product(name="تيشيرت قطني", category="ملابس", description="تيشيرت قطني مريح.", price=280, image="", stock=20),
            Product(name="باقة خضروات", category="سوبر ماركت", description="خضروات طازجة مختارة.", price=95, image="", stock=30),
            Product(name="حقيبة ظهر", category="إكسسوارات", description="حقيبة عملية للجامعة والعمل.", price=420, image="", stock=8),
        ]
        db.session.add_all(samples)
    db.session.commit()
    print("Orderk database initialized. Create an admin user manually or promote a user in the database.")

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=5000, debug=True)
