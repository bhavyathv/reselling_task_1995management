import os
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO

from flask import Flask, render_template, request, redirect, url_for, flash, session, make_response
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func, or_, text
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from config import Config

app = Flask(__name__)
app.config.from_object(Config)
db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    sku = db.Column(db.String(60), unique=True, nullable=False)
    category = db.Column(db.String(80), default="")
    unit = db.Column(db.String(30), default="pcs")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Purchase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    supplier = db.Column(db.String(120), default="")
    quantity = db.Column(db.Integer, nullable=False)
    unit_cost = db.Column(db.Numeric(12, 2), nullable=False)
    extra_cost = db.Column(db.Numeric(12, 2), default=0)
    purchase_date = db.Column(db.Date, default=date.today)
    product = db.relationship("Product")


class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    platform = db.Column(db.String(100), default="")
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(12, 2), nullable=False)
    platform_fee = db.Column(db.Numeric(12, 2), default=0)
    sale_date = db.Column(db.Date, default=date.today)
    product = db.relationship("Product")


def money(value):
    try:
        return Decimal(str(value or 0))
    except (InvalidOperation, TypeError):
        return Decimal("0")


def stock_for(product_id):
    bought = db.session.query(func.coalesce(func.sum(Purchase.quantity), 0)).filter_by(product_id=product_id).scalar()
    sold = db.session.query(func.coalesce(func.sum(Sale.quantity), 0)).filter_by(product_id=product_id).scalar()
    return int(bought or 0) - int(sold or 0)


def product_profit(product_id, start=None, end=None):
    purchases = Purchase.query.filter_by(product_id=product_id)
    sales = Sale.query.filter_by(product_id=product_id)
    if start:
        purchases = purchases.filter(Purchase.purchase_date >= start)
        sales = sales.filter(Sale.sale_date >= start)
    if end:
        purchases = purchases.filter(Purchase.purchase_date <= end)
        sales = sales.filter(Sale.sale_date <= end)
    cost = sum((money(p.unit_cost) * p.quantity + money(p.extra_cost) for p in purchases.all()), Decimal("0"))
    revenue = sum((money(s.unit_price) * s.quantity - money(s.platform_fee) for s in sales.all()), Decimal("0"))
    return revenue - cost


@app.context_processor
def inject_globals():
    return {"current_user": session.get("username"), "today": date.today().isoformat()}


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or len(password) < 6:
            flash("Enter a username and a password with at least 6 characters.", "error")
        elif User.query.filter_by(username=username).first():
            flash("That username already exists.", "error")
        else:
            user = User(username=username, password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            session["user_id"] = user.id
            session["username"] = user.username
            flash("Account created. Welcome to TAELUM!", "success")
            return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
        if user and check_password_hash(user.password_hash, request.form.get("password", "")):
            session["user_id"] = user.id
            session["username"] = user.username
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "error")
    return render_template("auth.html", mode="login")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/settings", methods=["GET", "POST"])
def settings():
    user = User.query.get(session.get("user_id"))
    if not user:
        session.clear()
        return redirect(url_for("login"))
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")
        if not check_password_hash(user.password_hash, current_password):
            flash("Current password is incorrect.", "error")
        elif len(new_password) < 6:
            flash("New password must contain at least 6 characters.", "error")
        elif new_password != confirm_password:
            flash("New passwords do not match.", "error")
        else:
            user.password_hash = generate_password_hash(new_password)
            db.session.commit()
            flash("Password updated successfully.", "success")
            return redirect(url_for("settings"))
    return render_template("settings.html", account=user)


@app.before_request
def require_login():
    allowed = {"login", "register", "static"}
    if request.endpoint and request.endpoint not in allowed and "user_id" not in session:
        return redirect(url_for("login"))


@app.route("/")
def dashboard():
    products = Product.query.order_by(Product.name).all()
    product_count = len(products)
    total_stock = sum(max(stock_for(p.id), 0) for p in products)
    purchases = Purchase.query.all()
    sales = Sale.query.all()
    investment = sum((money(p.unit_cost) * p.quantity + money(p.extra_cost) for p in purchases), Decimal("0"))
    revenue = sum((money(s.unit_price) * s.quantity for s in sales), Decimal("0"))
    fees = sum((money(s.platform_fee) for s in sales), Decimal("0"))
    gross_profit = revenue - fees - investment
    low_stock = [p for p in products if 0 <= stock_for(p.id) <= 5]
    recent_sales = Sale.query.order_by(Sale.sale_date.desc(), Sale.id.desc()).limit(5).all()
    labels, values = [], []
    for offset in range(6, -1, -1):
        day = date.today() - timedelta(days=offset)
        amount = db.session.query(func.coalesce(func.sum(Sale.unit_price * Sale.quantity), 0)).filter(Sale.sale_date == day).scalar()
        labels.append(day.strftime("%d %b"))
        values.append(float(amount or 0))
    return render_template("dashboard.html", product_count=product_count, total_stock=total_stock,
                           investment=investment, revenue=revenue, fees=fees, gross_profit=gross_profit,
                           low_stock=low_stock, recent_sales=recent_sales, chart_labels=labels, chart_values=values)


@app.route("/products", methods=["GET", "POST"])
def products():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        sku = request.form.get("sku", "").strip()
        if not name or not sku:
            flash("Product name and SKU are required.", "error")
        elif Product.query.filter_by(sku=sku).first():
            flash("SKU already exists. Use a unique SKU.", "error")
        else:
            db.session.add(Product(name=name, sku=sku, category=request.form.get("category", "").strip(),
                                   unit=request.form.get("unit", "pcs").strip() or "pcs"))
            db.session.commit()
            flash("Product added successfully.", "success")
            return redirect(url_for("products"))
    q = request.args.get("q", "").strip()
    query = Product.query
    if q:
        query = query.filter(or_(Product.name.ilike(f"%{q}%"), Product.sku.ilike(f"%{q}%"), Product.category.ilike(f"%{q}%")))
    rows = query.order_by(Product.name).all()
    return render_template("products.html", products=rows, q=q, stock_for=stock_for)


@app.route("/products/<int:product_id>/edit", methods=["POST"])
def edit_product(product_id):
    p = Product.query.get_or_404(product_id)
    p.name = request.form.get("name", p.name).strip()
    p.category = request.form.get("category", p.category).strip()
    p.unit = request.form.get("unit", p.unit).strip()
    db.session.commit()
    flash("Product updated.", "success")
    return redirect(url_for("products"))


@app.route("/products/<int:product_id>/delete", methods=["POST"])
def delete_product(product_id):
    p = Product.query.get_or_404(product_id)
    if Purchase.query.filter_by(product_id=p.id).first() or Sale.query.filter_by(product_id=p.id).first():
        flash("This product has transaction history and cannot be deleted.", "error")
    else:
        db.session.delete(p)
        db.session.commit()
        flash("Product deleted.", "success")
    return redirect(url_for("products"))


@app.route("/purchases", methods=["GET", "POST"])
def purchases():
    if request.method == "POST":
        try:
            qty = int(request.form["quantity"])
            cost = money(request.form["unit_cost"])
            extra = money(request.form.get("extra_cost", 0))
            if qty <= 0 or cost < 0 or extra < 0:
                raise ValueError()
            p = Product.query.get_or_404(int(request.form["product_id"]))
            db.session.add(Purchase(product_id=p.id, supplier=request.form.get("supplier", "").strip(),
                                    quantity=qty, unit_cost=cost, extra_cost=extra,
                                    purchase_date=date.fromisoformat(request.form.get("purchase_date") or date.today().isoformat())))
            db.session.commit()
            flash("Purchase recorded and stock updated.", "success")
            return redirect(url_for("purchases"))
        except (ValueError, KeyError, InvalidOperation):
            flash("Enter valid purchase details. Quantity must be greater than zero.", "error")
    rows = Purchase.query.order_by(Purchase.purchase_date.desc(), Purchase.id.desc()).all()
    return render_template("purchases.html", purchases=rows, products=Product.query.order_by(Product.name).all())


@app.route("/sales", methods=["GET", "POST"])
def sales():
    if request.method == "POST":
        try:
            qty = int(request.form["quantity"])
            price = money(request.form["unit_price"])
            fee = money(request.form.get("platform_fee", 0))
            p = Product.query.get_or_404(int(request.form["product_id"]))
            if qty <= 0 or price < 0 or fee < 0 or qty > stock_for(p.id):
                flash(f"Invalid quantity or insufficient stock. Available stock: {stock_for(p.id)}.", "error")
            else:
                db.session.add(Sale(product_id=p.id, platform=request.form.get("platform", "").strip(),
                                    quantity=qty, unit_price=price, platform_fee=fee,
                                    sale_date=date.fromisoformat(request.form.get("sale_date") or date.today().isoformat())))
                db.session.commit()
                flash("Sale recorded and stock updated.", "success")
                return redirect(url_for("sales"))
        except (ValueError, KeyError, InvalidOperation):
            flash("Enter valid sales details.", "error")
    rows = Sale.query.order_by(Sale.sale_date.desc(), Sale.id.desc()).all()
    product_stock = {p.id: stock_for(p.id) for p in Product.query.all()}
    return render_template("sales.html", sales=rows, products=Product.query.order_by(Product.name).all(), product_stock=product_stock)


@app.route("/inventory")
def inventory():
    rows = Product.query.order_by(Product.name).all()
    data = []
    for p in rows:
        bought = db.session.query(func.coalesce(func.sum(Purchase.quantity), 0)).filter_by(product_id=p.id).scalar()
        sold = db.session.query(func.coalesce(func.sum(Sale.quantity), 0)).filter_by(product_id=p.id).scalar()
        data.append({"product": p, "purchased": int(bought or 0), "sold": int(sold or 0), "stock": int(bought or 0)-int(sold or 0)})
    return render_template("inventory.html", rows=data)


@app.route("/reports")
def reports():
    products = Product.query.order_by(Product.name).all()
    summary = []
    for p in products:
        purchased = Purchase.query.filter_by(product_id=p.id).all()
        sold = Sale.query.filter_by(product_id=p.id).all()
        cost = sum((money(x.unit_cost)*x.quantity + money(x.extra_cost) for x in purchased), Decimal("0"))
        sales_total = sum((money(x.unit_price)*x.quantity for x in sold), Decimal("0"))
        fees_total = sum((money(x.platform_fee) for x in sold), Decimal("0"))
        summary.append({"product": p, "cost": cost, "revenue": sales_total, "fees": fees_total, "profit": sales_total-fees_total-cost})
    return render_template("reports.html", summary=summary)


@app.route("/reports/pdf")
def report_pdf():
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 55
    pdf.setTitle("TAELUM Business Report")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(45, y, "TAELUM - Business Report")
    y -= 28
    pdf.setFont("Helvetica", 9)
    pdf.drawString(45, y, f"Generated: {date.today().isoformat()}")
    y -= 32
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(45, y, "Product")
    pdf.drawString(235, y, "Stock")
    pdf.drawString(300, y, "Revenue")
    pdf.drawString(390, y, "Cost")
    pdf.drawString(475, y, "Profit")
    y -= 18
    pdf.setFont("Helvetica", 9)
    for p in Product.query.order_by(Product.name).all():
        if y < 65:
            pdf.showPage()
            y = height - 55
            pdf.setFont("Helvetica", 9)
        purchases = Purchase.query.filter_by(product_id=p.id).all()
        sales_rows = Sale.query.filter_by(product_id=p.id).all()
        cost = sum((money(x.unit_cost)*x.quantity + money(x.extra_cost) for x in purchases), Decimal("0"))
        revenue = sum((money(x.unit_price)*x.quantity for x in sales_rows), Decimal("0"))
        fees = sum((money(x.platform_fee) for x in sales_rows), Decimal("0"))
        pdf.drawString(45, y, p.name[:28])
        pdf.drawRightString(270, y, str(stock_for(p.id)))
        pdf.drawRightString(365, y, f"{revenue-fees:.2f}")
        pdf.drawRightString(455, y, f"{cost:.2f}")
        pdf.drawRightString(550, y, f"{revenue-fees-cost:.2f}")
        y -= 17
    pdf.save()
    response = make_response(buffer.getvalue())
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = "attachment; filename=taelum_business_report.pdf"
    return response


@app.route("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return {"status": "success", "database": "TAELUM MySQL connected"}
    except Exception as error:
        return {"status": "error", "message": str(error)}, 500


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(debug=True)
