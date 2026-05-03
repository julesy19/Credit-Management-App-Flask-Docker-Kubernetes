from datetime import datetime, date
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-moi-en-prod"
#app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///app.db"
import os

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")

app.config["SQLALCHEMY_DATABASE_URI"] = f"mysql+pymysql://suivi_user:2211@{MYSQL_HOST}/suivi_depenses?charset=utf8mb4"

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False




db = SQLAlchemy(app)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tdate = db.Column(db.Date, nullable=False, default=date.today)
    ttype = db.Column(db.String(10), nullable=False)  # IN ou OUT
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    card = db.Column(db.String(50), nullable=True)    # carte si OUT
    card_name = db.Column(db.String(60), nullable=True)
    note = db.Column(db.String(200), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)



def parse_date(s: str):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None

@app.route("/")
def dashboard():
    # filtres dates optionnels
    start = parse_date(request.args.get("start", "") or "")
    end = parse_date(request.args.get("end", "") or "")

    q = Transaction.query
    if start:
        q = q.filter(Transaction.tdate >= start)
    if end:
        q = q.filter(Transaction.tdate <= end)

    income = q.with_entities(func.coalesce(func.sum(Transaction.amount), 0))\
              .filter(Transaction.ttype == "IN").scalar()
    expense = q.with_entities(func.coalesce(func.sum(Transaction.amount), 0))\
               .filter(Transaction.ttype == "OUT").scalar()
    balance = income - expense

    latest = q.order_by(Transaction.tdate.desc(), Transaction.id.desc()).limit(8).all()

    # Totaux OUT par carte
    by_card = q.with_entities(Transaction.card, func.coalesce(func.sum(Transaction.amount), 0))\
               .filter(Transaction.ttype == "OUT")\
               .group_by(Transaction.card)\
               .order_by(func.sum(Transaction.amount).desc())\
               .all()

    return render_template(
        "dashboard.html",
        income=float(income),
        expense=float(expense),
        balance=float(balance),
        latest=latest,
        by_card=by_card,
        start=start.isoformat() if start else "",
        end=end.isoformat() if end else ""
    )

@app.route("/transactions")
def transactions():
    ttype = request.args.get("type", "")
    card = request.args.get("card", "")
    q = Transaction.query

    if ttype in ("IN", "OUT"):
        q = q.filter(Transaction.ttype == ttype)

    if card:
        q = q.filter(Transaction.card == card)

    rows = q.order_by(Transaction.tdate.desc(), Transaction.id.desc()).all()

    # 🔥 Totaux
    total_in = sum(float(t.amount) for t in rows if t.ttype == "IN")
    total_out = sum(float(t.amount) for t in rows if t.ttype == "OUT")
    balance = total_in - total_out

    cards = db.session.query(Transaction.card)\
        .filter(Transaction.card.isnot(None))\
        .distinct().all()
    cards = [c[0] for c in cards if c[0]]

    return render_template(
        "transactions.html",
        rows=rows,
        ttype=ttype,
        card=card,
        cards=cards,
        total_in=total_in,
        total_out=total_out,
        balance=balance
    )

@app.route("/add", methods=["GET", "POST"])
def add():
    if request.method == "POST":
        tdate = parse_date(request.form.get("tdate", ""))
        ttype = request.form.get("ttype", "")
        amount = request.form.get("amount", "")
        category = (request.form.get("category", "") or "").strip()

        # Ici: on normalise le moyen de paiement
        card = (request.form.get("card", "") or "").strip().upper() or None
        card_name = (request.form.get("card_name", "") or "").strip() or None


        note = (request.form.get("note", "") or "").strip() or None

        # validations
        errors = []
        if not tdate:
            errors.append("Date invalide.")
        if ttype not in ("IN", "OUT"):
            errors.append("Type invalide (IN ou OUT).")

        try:
            amount = float(amount)
            if amount <= 0:
                errors.append("Le montant doit être > 0.")
        except Exception:
            errors.append("Montant invalide.")

        if not category:
            errors.append("Catégorie obligatoire.")

        # Carte obligatoire seulement pour OUT + doit être VISA ou DEBIT
        # Carte obligatoire seulement pour OUT
        if ttype == "OUT":
            if card not in ("VISA", "DEBIT"):
                errors.append("Choisis un moyen de paiement: VISA ou DEBIT.")
            if not card_name:
                errors.append("Nom de carte obligatoire (ex: Visa RBC / Débit Desjardins).")

        # Pour IN: carte autorisée mais optionnelle
        elif ttype == "IN":
            if card:  # si l'utilisateur a choisi un moyen de paiement
                if card not in ("VISA", "DEBIT"):
                    errors.append("Choisis un moyen de paiement valide: VISA ou DEBIT.")
                if not card_name:
                    errors.append("Si tu choisis une carte pour IN, ajoute aussi le nom (ex: Débit Desjardins).")
            else:
                # pas de carte = OK
                card = None
                card_name = None



        if errors:
            for e in errors:
                flash(e, "danger")
            return redirect(url_for("add"))

        tx = Transaction(
            tdate=tdate,
            ttype=ttype,
            amount=amount,
            category=category,
            card=card,
            note=note,
            card_name=card_name
        )
        db.session.add(tx)
        db.session.commit()
        flash("Transaction ajoutée ✅", "success")
        return redirect(url_for("transactions"))

    return render_template("add.html")


@app.route("/delete/<int:tx_id>", methods=["POST"])
def delete(tx_id):
    tx = Transaction.query.get_or_404(tx_id)
    db.session.delete(tx)
    db.session.commit()
    flash("Transaction supprimée.", "info")
    return redirect(url_for("transactions"))




@app.route("/categories")
def categories():
    # mêmes filtres dates que dashboard
    start = parse_date(request.args.get("start", "") or "")
    end = parse_date(request.args.get("end", "") or "")

    q = Transaction.query
    if start:
        q = q.filter(Transaction.tdate >= start)
    if end:
        q = q.filter(Transaction.tdate <= end)

    # Totaux par catégorie (IN et OUT séparés)
    income_by_cat = (
        q.with_entities(Transaction.category, func.coalesce(func.sum(Transaction.amount), 0))
         .filter(Transaction.ttype == "IN")
         .group_by(Transaction.category)
         .order_by(func.sum(Transaction.amount).desc())
         .all()
    )

    expense_by_cat = (
        q.with_entities(Transaction.category, func.coalesce(func.sum(Transaction.amount), 0))
         .filter(Transaction.ttype == "OUT")
         .group_by(Transaction.category)
         .order_by(func.sum(Transaction.amount).desc())
         .all()
    )

    # format pour Chart.js
    income_labels = [c for c, _ in income_by_cat]
    income_values = [float(v) for _, v in income_by_cat]

    expense_labels = [c for c, _ in expense_by_cat]
    expense_values = [float(v) for _, v in expense_by_cat]
    

    total_income = sum(float(v) for _, v in income_by_cat)
    total_expense = sum(float(v) for _, v in expense_by_cat)
    balance = total_income - total_expense



    return render_template(
    "categories.html",
    start=start.isoformat() if start else "",
    end=end.isoformat() if end else "",
    income_by_cat=income_by_cat,
    expense_by_cat=expense_by_cat,
    income_labels=income_labels,
    income_values=income_values,
    expense_labels=expense_labels,
    expense_values=expense_values,
    total_income=total_income,
    total_expense=total_expense,
    balance=balance
)

@app.route("/stats")
def stats():
    from sqlalchemy import extract

    month = request.args.get("month", None)

    q = Transaction.query

    # 🔎 Filtre par mois si sélectionné
    if month:
        try:
            month = int(month)
            q = q.filter(extract("month", Transaction.tdate) == month)
        except ValueError:
            month = None

    # 🔹 Récupération brute groupée par mois et type
    monthly_raw = (
        q.with_entities(
            extract("year", Transaction.tdate).label("year"),
            extract("month", Transaction.tdate).label("month"),
            Transaction.ttype,
            func.sum(Transaction.amount)
        )
        .group_by("year", "month", Transaction.ttype)
        .order_by("year", "month")
        .all()
    )

    # 🔹 Restructuration des données
    monthly_dict = {}

    for year, month_num, ttype, total in monthly_raw:
        key = (int(year), int(month_num))
        if key not in monthly_dict:
            monthly_dict[key] = {"IN": 0.0, "OUT": 0.0}

        monthly_dict[key][ttype] = float(total)

    monthly_data = []
    total_global_in = 0
    total_global_out = 0

    for (year, month_num), values in sorted(monthly_dict.items()):
        income = values["IN"]
        expense = values["OUT"]
        balance = income - expense

        total_global_in += income
        total_global_out += expense

        monthly_data.append({
            "year": year,
            "month": month_num,
            "income": income,
            "expense": expense,
            "balance": balance
        })

    total_global_balance = total_global_in - total_global_out

    return render_template(
        "stats.html",
        monthly_data=monthly_data,
        total_global_in=total_global_in,
        total_global_out=total_global_out,
        total_global_balance=total_global_balance,
        month=month or ""
    )

@app.route("/stats2")
def stats2():
    from sqlalchemy import extract

    month = request.args.get("month", None)

    q = Transaction.query

    if month:
        try:
            month = int(month)
            q = q.filter(extract("month", Transaction.tdate) == month)
        except:
            month = None

    # 🔹 IN / OUT par mois
    monthly_totals = (
        q.with_entities(
            extract("year", Transaction.tdate).label("year"),
            extract("month", Transaction.tdate).label("month"),
            Transaction.ttype,
            func.sum(Transaction.amount)
        )
        .group_by("year", "month", Transaction.ttype)
        .order_by("year", "month")
        .all()
    )

    # 🔹 Par semaine (IN et OUT séparés)
    weekly_totals = (
        q.with_entities(
            extract("year", Transaction.tdate),
            extract("week", Transaction.tdate),
            Transaction.ttype,
            func.sum(Transaction.amount)
        )
        .group_by(extract("year", Transaction.tdate),
                  extract("week", Transaction.tdate),
                  Transaction.ttype)
        .order_by(extract("year", Transaction.tdate),
                  extract("week", Transaction.tdate))
        .all()
    )

    # 🔹 Par catégorie + mois (IN & OUT)
    by_cat_month = (
        q.with_entities(
            Transaction.category,
            extract("year", Transaction.tdate),
            extract("month", Transaction.tdate),
            Transaction.ttype,
            func.sum(Transaction.amount)
        )
        .group_by(Transaction.category,
                  extract("year", Transaction.tdate),
                  extract("month", Transaction.tdate),
                  Transaction.ttype)
        .order_by(Transaction.category)
        .all()
    )

    return render_template(
        "stats2.html",
        monthly_totals=monthly_totals,
        weekly_totals=weekly_totals,
        by_cat_month=by_cat_month,
        month=month or ""
    )


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=5000)