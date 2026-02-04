from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from datetime import datetime
import statistics
from sqlalchemy import text

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret123'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'


# ================= MODELS =================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(100))
    monthly_budget = db.Column(db.Float, default=0.0)


class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    amount = db.Column(db.Float)
    category = db.Column(db.String(50))
    date = db.Column(db.Date)
    note = db.Column(db.String(200))


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ================= ROUTES =================

@app.route('/', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip()
        password = request.form.get('password') or ''
        if not email or not password:
            error = 'Please provide both email and password.'
        else:
            user = User.query.filter_by(email=email, password=password).first()
            if user:
                login_user(user)
                return redirect(url_for('dashboard'))
            error = 'Invalid email or password.'
    return render_template('login.html', error=error)


@app.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        email = (request.form.get('email') or '').strip()
        password = request.form.get('password') or ''
        confirm = request.form.get('confirm') or ''
        budget = request.form.get('monthly_budget') or ''
        if not name or not email or not password:
            error = 'Please fill name, email and password.'
        elif password != confirm:
            error = 'Passwords do not match.'
        else:
            try:
                b = float(budget) if budget else 0.0
            except Exception:
                b = 0.0
            user = User(name=name, email=email, password=password, monthly_budget=b)
            db.session.add(user)
            try:
                db.session.commit()
                return redirect(url_for('login'))
            except Exception as ex:
                db.session.rollback()
                error = 'Registration failed (email may already be used).'
    return render_template('register.html', error=error)


@app.route('/dashboard')
@login_required
def dashboard():
    # Build base query for current user
    q = Expense.query.filter_by(user_id=current_user.id)

    # Filters
    category = request.args.get('category')
    qtext = request.args.get('q')
    date_from = request.args.get('date_from')
    date_to = request.args.get('date_to')
    min_amount = request.args.get('min_amount')
    max_amount = request.args.get('max_amount')

    if category:
        q = q.filter(Expense.category == category)
    if qtext:
        like = f"%{qtext}%"
        q = q.filter((Expense.note.ilike(like)) | (Expense.category.ilike(like)))
    if date_from:
        try:
            df = datetime.strptime(date_from, '%Y-%m-%d').date()
            q = q.filter(Expense.date >= df)
        except Exception:
            pass
    if date_to:
        try:
            dt = datetime.strptime(date_to, '%Y-%m-%d').date()
            q = q.filter(Expense.date <= dt)
        except Exception:
            pass
    if min_amount:
        try:
            q = q.filter(Expense.amount >= float(min_amount))
        except Exception:
            pass
    if max_amount:
        try:
            q = q.filter(Expense.amount <= float(max_amount))
        except Exception:
            pass

    expenses = q.order_by(Expense.date.desc()).all()

    # Distinct categories for filter select
    cats = [c[0] for c in db.session.query(Expense.category).filter_by(user_id=current_user.id).distinct().all()]

    filters = {
        'category': category or '',
        'q': qtext or '',
        'date_from': date_from or '',
        'date_to': date_to or '',
        'min_amount': min_amount or '',
        'max_amount': max_amount or ''
    }

    return render_template('index.html', expenses=expenses, categories=cats, filters=filters)


@app.route('/add_expense', methods=['POST'])
@login_required
def add_expense():
    expense = Expense(
        user_id=current_user.id,
        amount=float(request.form['amount']),
        category=request.form['category'],
        date=datetime.strptime(request.form['date'], "%Y-%m-%d").date(),
        note=request.form['note']
    )
    db.session.add(expense)
    db.session.commit()
    return redirect(url_for('dashboard'))


@app.route('/insights')
@login_required
def insights():
    expenses = Expense.query.filter_by(user_id=current_user.id).all()
    if len(expenses) < 2:
        return jsonify({"message": "Add more data to get insights", "need_more_data": True})

    # Aggregate totals by (year, month) and by (year, month, category)
    totals = {}
    cat_totals = {}
    for e in expenses:
        ym = (e.date.year, e.date.month)
        totals[ym] = totals.get(ym, 0.0) + (e.amount or 0.0)
        cat_key = (ym, e.category)
        cat_totals[cat_key] = cat_totals.get(cat_key, 0.0) + (e.amount or 0.0)

    today = datetime.today().date()
    curr_key = (today.year, today.month)
    if today.month == 1:
        prev_key = (today.year - 1, 12)
    else:
        prev_key = (today.year, today.month - 1)

    curr_total = round(totals.get(curr_key, 0.0), 2)
    prev_total = round(totals.get(prev_key, 0.0), 2)
    percent_change = None
    if prev_total > 0:
        percent_change = round(((curr_total - prev_total) / prev_total) * 100, 1)

    # Category-wise comparison between current and previous month
    category_changes = []
    categories = {}
    for (ym, cat), amt in cat_totals.items():
        if ym == curr_key:
            categories.setdefault(cat, {})['current'] = round(amt, 2)
        if ym == prev_key:
            categories.setdefault(cat, {})['previous'] = round(amt, 2)

    for cat, vals in categories.items():
        curr = vals.get('current', 0.0)
        prev = vals.get('previous', 0.0)
        change = None
        if prev > 0:
            change = round(((curr - prev) / prev) * 100, 1)
        category_changes.append({
            'category': cat,
            'current': curr,
            'previous': prev,
            'percent_change': change
        })

    # Top overspending categories (rule: >20% increase and current >= 50)
    top_over = [c for c in sorted(category_changes, key=lambda x: x['current'], reverse=True)
                if c['percent_change'] is not None and c['percent_change'] > 20 and c['current'] >= 50]

    # Suggestions (human-like rule-based tips)
    suggestions = []
    if percent_change is not None:
        if percent_change > 20:
            suggestions.append(f"Your total spending is up {percent_change}% vs last month. Review recent purchases and set a monthly cap.")
        elif percent_change < -20:
            suggestions.append(f"Great — spending dropped {abs(percent_change)}% vs last month. Consider allocating savings or increasing an emergency fund.")
    elif prev_total == 0 and curr_total > 0:
        suggestions.append("New activity this month — track next month to get comparative insights.")

    for t in top_over[:3]:
        suggestions.append(f"Spending on {t['category']} increased {t['percent_change']}% — try limiting this category or set a small budget for it.")

    # Chart data: top categories in current month
    chart_data = sorted([(r['category'], r['current']) for r in category_changes], key=lambda x: x[1], reverse=True)[:6]
    chart_labels = [c for c, _ in chart_data]
    chart_values = [v for _, v in chart_data]

    # Budget calculations
    budget = round(current_user.monthly_budget or 0.0, 2)
    budget_used_percent = None
    budget_alert = None
    if budget > 0:
        budget_used_percent = round((curr_total / budget) * 100, 1)
        if budget_used_percent >= 100:
            budget_alert = 'danger'
        elif budget_used_percent >= 80:
            budget_alert = 'warning'
    budget_remaining = round(budget - curr_total, 2)

    return jsonify({
        'message': 'Insights ready',
        'total_current': curr_total,
        'total_previous': prev_total,
        'percent_change': percent_change,
        'category_changes': category_changes,
        'top_over': top_over,
        'suggestions': suggestions,
        'chart': {'labels': chart_labels, 'values': chart_values},
        'budget': budget,
        'budget_used_percent': budget_used_percent,
        'budget_alert': budget_alert,
        'budget_remaining': budget_remaining
    })


# ----------------- Expense CRUD & Export -----------------
@app.route('/expense/<int:expense_id>')
@login_required
def get_expense(expense_id):
    e = Expense.query.get_or_404(expense_id)
    if e.user_id != current_user.id:
        return jsonify({'error': 'Not allowed'}), 403
    return jsonify({'id': e.id, 'amount': e.amount, 'category': e.category, 'date': e.date.isoformat(), 'note': e.note})

@app.route('/set_budget', methods=['POST'])
@login_required
def set_budget():
    try:
        b = float(request.form.get('monthly_budget', 0) or 0)
        current_user.monthly_budget = b
        db.session.commit()
    except Exception:
        db.session.rollback()
    return redirect(url_for('dashboard'))

@app.route('/expenses_data')
@login_required
def expenses_data():
    # Return last 6 months totals, optionally filtered by category via query string
    cat_filter = request.args.get('category')
    today = datetime.today().date()
    year = today.year
    month = today.month
    ym_list = []
    for i in range(5, -1, -1):
        m = month - i
        y = year
        while m <= 0:
            m += 12
            y -= 1
        ym_list.append((y, m))

    totals = {}
    expenses = Expense.query.filter_by(user_id=current_user.id).all()
    for e in expenses:
        if cat_filter and e.category != cat_filter:
            continue
        ym = (e.date.year, e.date.month)
        totals[ym] = totals.get(ym, 0.0) + (e.amount or 0.0)

    labels = []
    values = []
    for y, m in ym_list:
        labels.append(datetime(y, m, 1).strftime('%b %Y'))
        values.append(round(totals.get((y, m), 0.0), 2))

    return jsonify({'labels': labels, 'values': values})
@app.route('/edit_expense/<int:expense_id>', methods=['POST'])
@login_required
def edit_expense(expense_id):
    e = Expense.query.get_or_404(expense_id)
    if e.user_id != current_user.id:
        return 'Forbidden', 403
    try:
        e.amount = float(request.form.get('amount', e.amount))
        e.category = request.form.get('category', e.category)
        e.date = datetime.strptime(request.form.get('date'), '%Y-%m-%d').date()
        e.note = request.form.get('note', e.note)
        db.session.commit()
    except Exception as ex:
        db.session.rollback()
        return f'Error updating expense: {ex}', 400
    return redirect(url_for('dashboard'))

@app.route('/delete_expense/<int:expense_id>', methods=['POST'])
@login_required
def delete_expense(expense_id):
    e = Expense.query.get_or_404(expense_id)
    if e.user_id != current_user.id:
        return 'Forbidden', 403
    db.session.delete(e)
    db.session.commit()
    return redirect(url_for('dashboard'))

@app.route('/export.csv')
@login_required
def export_csv():
    import io, csv
    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(['id','date','category','amount','note'])
    expenses = Expense.query.filter_by(user_id=current_user.id).order_by(Expense.date.desc()).all()
    for e in expenses:
        cw.writerow([e.id, e.date.isoformat(), e.category, f"{(e.amount or 0):.2f}", e.note or ''])
    output = si.getvalue()
    return app.response_class(output, mimetype='text/csv', headers={'Content-Disposition':'attachment;filename=expenses.csv'})

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('login'))


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Ensure the `monthly_budget` and `name` columns exist (simple migration for SQLite)
        try:
            res = db.session.execute(text("PRAGMA table_info('user')")).fetchall()
            cols = [r[1] for r in res]
            if 'monthly_budget' not in cols:
                db.session.execute(text("ALTER TABLE user ADD COLUMN monthly_budget FLOAT DEFAULT 0.0"))
                db.session.commit()
            if 'name' not in cols:
                db.session.execute(text("ALTER TABLE user ADD COLUMN name VARCHAR(100) DEFAULT ''"))
                db.session.commit()
        except Exception as e:
            # If migration fails, rollback and continue (app will still run)
            db.session.rollback()
            print('Migration check failed:', e)
    app.run(debug=True)
