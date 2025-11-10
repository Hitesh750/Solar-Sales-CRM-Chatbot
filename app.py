import sqlite3
import bcrypt
import logging
from datetime import datetime, timedelta,date
from dateutil.relativedelta import relativedelta
import re
from flask import Flask, request, session, redirect, render_template
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity



# Setup logging
logging.basicConfig(filename='chatbot.log', level=logging.INFO, format='%(asctime)s - %(message)s')

app = Flask(__name__)

app.secret_key = 'supersecretkey'  # required for session
app.config["JWT_SECRET_KEY"] = "superjwtsecretkey"   ## required for jwt token

## initialize app with jwt
jwt = JWTManager(app)

### load token from session to header
@app.before_request
def jwt_from_session():
    token = session.get('jwt_token')
    if token:
        request.environ['HTTP_AUTHORIZATION'] = f"Bearer {token}"


@app.route('/')
def redirect_login():
    return redirect('/login')

@app.route('/login', methods=['GET', 'POST'])
def login():
    """
    Handle agent login with email and password.
    """
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        if not email or not password:
            return 'Missing credentials', 400
        conn = sqlite3.connect('chatbot.db')
        c = conn.cursor()
        c.execute('SELECT agent_id, password FROM user_employees WHERE email = ?', (email,))
        user = c.fetchone()
        conn.close()
        if user and bcrypt.checkpw(password.encode('utf-8'), user[1]):
            ## create JWT token for login user
            access_token = create_access_token(identity=str(user[0])) 
            session['user_id'] = user[0]
            session['jwt_token'] = access_token
            logging.info(f"User logged in: agent_id={user[0]}, email={email}")
            return redirect('/chat')
        else:
            logging.info(f"Failed login attempt for email={email}")
            return render_template('login.html', error='Invalid email or password')
    return render_template('login.html', error=None)

@app.route('/logout')
def logout():
    """
    Handle agent logout by clearing the session.
    """
    session.pop('user_id', None)
    session.pop('jwt_token', None)
    return redirect('/login')


@app.route('/chat', methods=['GET', 'POST'])
@jwt_required()  
def chat():
    """
    Handle the chat interface, process queries, and display responses.
    """

    current_user = get_jwt_identity()  ## get user 
    if 'user_id' not in session:
        return redirect('/login')
    response = ''
    if request.method == 'POST':
        query = request.form.get('query')
        if query:
            logging.info(f"User {session['user_id']}: {query}")
            response = process_query(current_user, query)
    return render_template('chat.html', response=response)

def process_query(user_id, query):
    
    query_lower = query.lower()
    if 'payments'  in query_lower:
        start, end = parse_date_range(query_lower)
        if start is None:
            logging.info(f"Invalid date period for query: {query}")
            return 'Invalid date period specified.'
        logging.info(f"Payment query for user_id={user_id}, date range={start} to {end}")
        conn = sqlite3.connect('chatbot.db')
        c = conn.cursor()
        c.execute('''
            SELECT p.payment_type, p.amount, p.submitted_date, o.customer_name, o.order_id
            FROM payout_submitted p
            LEFT JOIN orders o ON p.order_id = o.order_id
            WHERE p.agent_id = ? AND p.submitted_date BETWEEN ? AND ?
        ''', (user_id, start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d')))
        rows = c.fetchall()
        logging.info(f"Payments found for user_id={user_id}: {rows}")
        conn.close()
        if not rows:
            return 'No payments found for the specified period.'
        total = sum(row[1] for row in rows)
        table = ''
        for i, (typ, amt, dt, cust, ord_id) in enumerate(rows, 1):
            if ord_id:
                table += f"{i}) {typ} - ₹{amt:.2f} - Order #{ord_id} - {cust or 'N/A'}<br>"
            else:
                table += f"{i}) {typ} - ₹{amt:.2f} - (No Order)<br>"
        return f"Total Payout  = ₹{total:.2f}<br>{table}"
    elif 'customer' in query_lower or 'order of' in query_lower:
        cust_match = re.search(r'(?:for customer|for order of|for)\s+([\w\s]+)', query_lower)
        if not cust_match:
            logging.info(f"Could not identify customer name in query: {query}")
            return 'Could not identify customer name in query.'
        cust_name = cust_match.group(1).strip()
        conn = sqlite3.connect('chatbot.db')
        c = conn.cursor()
        c.execute('''
            SELECT o.order_id, o.customer_name, o.system_size_kw, s.stage, s.comment
            FROM orders o
            LEFT JOIN orders_stage s ON o.order_id = s.order_id
            WHERE o.customer_name LIKE ? AND o.closer_id = ?
            ORDER BY s.updated_at DESC LIMIT 1
        ''', (f'%{cust_name}%', user_id))
        order = c.fetchone()
        conn.close()
        if not order:
            logging.info(f"No order found for customer: {cust_name}, user_id={user_id}")
            return 'No order found for the specified customer.'
        ord_id, cust, size, stage, comment = order
        if 'project details' in query_lower:
            return f"Project Details for {cust}:<br>System Size: {size}kW<br>Current Stage: {stage}<br>Comment: {comment or 'N/A'}"
        elif 'system size' in query_lower:
            return f"System Size for {cust}: {size}kW"
        elif 'current stage' in query_lower:
            return f"Current Stage for {cust}: {stage}"
        elif 'complete status' in query_lower:
            conn = sqlite3.connect('chatbot.db')
            c = conn.cursor()
            c.execute('SELECT stage FROM orders_stage WHERE order_id = ? ORDER BY updated_at DESC LIMIT 1', (ord_id,))
            status = c.fetchone()
            conn.close()
            return f"Status for {cust}: {status[0] if status else 'N/A'}"
        elif 'payment received' in query_lower:
            conn = sqlite3.connect('chatbot.db')
            c = conn.cursor()
            c.execute('SELECT SUM(amount) FROM payout_submitted WHERE order_id = ?', (ord_id,))
            total = c.fetchone()[0] or 0
            conn.close()
            return f"Payment received for {cust}: ₹{total:.2f}"
        else:
            return 'Unknown order detail query type.'
    logging.info(f"Unknown query type: {query}")
    return 'Unknown query type. Please try a supported query.'

def parse_date_range(query):
    """
    Parse the date range from the query string.
    Returns start and end dates or None if invalid.
    """
    start = end = None
    today = datetime.now().date()
    if 'this month' in query:
        start = today.replace(day=1)
        end = (start + relativedelta(months=1)) - timedelta(days=1)
    elif 'this week' in query:
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=6)
    elif 'last week' in query:
        start = today - timedelta(days=today.weekday() + 7)
        print('start',start)
        end = start + timedelta(days=6)
        print('end',end)
    elif 'last month' in query:
        start = today.replace(day=1) - relativedelta(months=1)
        end = (start + relativedelta(months=1)) - timedelta(days=1)
    elif 'today' in query:
        start = end = today
    elif 'yesterday' in query:
        start = end = today - timedelta(days=1)    
    elif 'between' in query:
        dates = re.findall(r'\d{4}-\d{2}-\d{2}', query)
        if len(dates) == 2:
            try:
                start = datetime.strptime(dates[0], '%Y-%m-%d').date()
                end = datetime.strptime(dates[1], '%Y-%m-%d').date()
                if start > end:
                    return None, None
            except ValueError:
                return None, None
        else:
            return None, None
    else:
        months = [
            'january', 'february', 'march', 'april', 'may', 'june',
            'july', 'august', 'september', 'october', 'november', 'december'
        ]

        for i, month in enumerate(months, start=1):
            if month in query:
                start = date(today.year, i, 1)
                if i == 12:
                    end = date(today.year, 12, 31)
                else:
                    end = date(today.year, i + 1, 1) - timedelta(days=1)
                break
    if not start or not end:
        logging.warning(f"Parsed date range for query '{query}': {start} to {end}")
        return None, None
    
    logging.info(f"Parsed date range for query '{query}': {start} to {end}")
    return start, end

if __name__ == '__main__':
    app.run(debug=True)