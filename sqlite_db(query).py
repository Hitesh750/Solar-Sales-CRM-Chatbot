import sqlite3
import bcrypt
from datetime import datetime, timedelta

def create_tables(conn):
    """
    Initialize the SQLite database with tables 
    
    """
    c = conn.cursor()

    # Create user_employees table
    c.execute('''
        CREATE TABLE IF NOT EXISTS user_employees (
            agent_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at DATETIME DEFAULT DATETIME
        )
    ''')

    # Create orders table
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            customer_email TEXT NOT NULL,
            system_size_kw DECIMAL NOT NULL,
            closer_id INTEGER NOT NULL,
            deal_close_date DATE NOT NULL,
            FOREIGN KEY(closer_id) REFERENCES user_employees(agent_id)
        )
    ''')

    # Create payout_submitted table
    c.execute('''
        CREATE TABLE IF NOT EXISTS payout_submitted (
            payout_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER,
            agent_id INTEGER NOT NULL,
            amount DECIMAL NOT NULL,
            payment_type TEXT NOT NULL,
            submitted_date DATE NOT NULL,
            FOREIGN KEY(agent_id) REFERENCES user_employees(agent_id),
            FOREIGN KEY(order_id) REFERENCES orders(order_id)
        )
    ''')

    # Create orders_stage table
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders_stage (
            stage_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            stage TEXT NOT NULL CHECK(stage IN (
                'Project Acceptance', 
                'Engineering', 'Permitting', 'Install Scheduled', 'Installation Complete', 
                'Inspection', 'PTO', 'Cancel', 'Hold'
            )),
            comment TEXT,
            updated_by INTEGER NOT NULL,
            updated_at DATETIME DEFAULT DATETIME,
            FOREIGN KEY(order_id) REFERENCES orders(order_id),
            FOREIGN KEY(updated_by) REFERENCES user_employees(agent_id)
        )
    ''')



def insert_user_employees(conn, users):
    c = conn.cursor()
    for user in users:
        name, email, password, role = user
        hashed_password = bcrypt.hashpw(password, bcrypt.gensalt())
        c.execute('''
            INSERT INTO user_employees (name, email, password, role, created_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (name, email, hashed_password, role, datetime.now()))
    conn.commit()

def get_user_ids(conn):
    c = conn.cursor()
    c.execute('SELECT agent_id, email FROM user_employees')
    return {row[1]: row[0] for row in c.fetchall()}

def insert_orders(conn, orders):
    c = conn.cursor()
    c.executemany('''
        INSERT INTO orders (customer_name, customer_email, system_size_kw, closer_id, deal_close_date)
        VALUES (?, ?, ?, ?, ?)
    ''', orders)
    conn.commit()

def get_order_ids(conn):
    c = conn.cursor()
    c.execute('SELECT order_id, customer_name FROM orders')
    return {row[1]: row[0] for row in c.fetchall()}

def insert_payouts(conn, payouts):
    c = conn.cursor()
    c.executemany('''
        INSERT INTO payout_submitted (order_id, agent_id, amount, payment_type, submitted_date)
        VALUES (?, ?, ?, ?, ?)
    ''', payouts)
    conn.commit()

def insert_order_stages(conn, stages):
    c = conn.cursor()
    c.executemany('''
        INSERT INTO orders_stage (order_id, stage, comment, updated_by, updated_at)
        VALUES (?, ?, ?, ?, ?)
    ''', stages)
    conn.commit()


if __name__ == '__main__':
    conn = sqlite3.connect('chatbot.db')

    create_tables(conn)

    password = b'12345678'
    users = [
        ('Hitesh Malviya', 'hitesh@gmail.com', password, 'Closer'),
        ('Vijay Sharma', 'vijay@gmail.com', password, 'Setter'),
        ('Akash Kumar', 'aakash@gmail.com', password, 'Setter')
    ]
    insert_user_employees(conn, users)

    # Fetch IDs dynamically
    user_ids = get_user_ids(conn)

    # Dynamic orders using fetched user_ids
    orders = [
        ('Rahul Sharma', 'rahul@gmail.com', 5.0, user_ids['hitesh@gmail.com'], '2025-10-01'),
        ('Deepak Kumar', 'deepak@gmail.com', 10.0, user_ids['vijay@gmail.com'], '2025-10-05'),
        ('Amit Singh', 'amit@gmail.com', 7.50, user_ids['hitesh@gmail.com'], '2025-09-15'),
        ('Mayank Sharma', 'mayank@gmail.com', 5.0, user_ids['aakash@gmail.com'], '2025-11-04'),
        ('Deepali Kumari', 'deepali@gmail.com', 10.0, user_ids['vijay@gmail.com'], '2025-11-02')
    ]
    insert_orders(conn, orders)

    # Fetch order IDs dynamically
    order_map = get_order_ids(conn)
    today = datetime.now().date()

    # Dynamic payout entries
    payouts = [
        (order_map.get('Rahul Sharma'), user_ids['hitesh@gmail.com'], 30000.0, 'M1', str(today)),
        (order_map.get('Deepak Kumar'), user_ids['vijay@gmail.com'], 40000.0, 'M2', '2025-11-04'),
        (None, user_ids['hitesh@gmail.com'], 15000.0, 'ADVANCE', str(today - timedelta(days=5))),
        (order_map.get('Amit Singh'), user_ids['hitesh@gmail.com'], 20000.0, 'M1', '2025-09-10'),
        (order_map.get('Mayank Sharma'), user_ids['aakash@gmail.com'], 50000.0, 'CLAWBACK', today.strftime('%Y-%m-%d')),  # 2025-11-08
        (order_map.get('Deepali Kumari'), user_ids['vijay@gmail.com'], 20000.0, 'M2', '2025-10-25'),
        (None, user_ids['aakash@gmail.com'], 15000.0, 'ADVANCE', (today - timedelta(days=2)).strftime('%Y-%m-%d')),  # 2025-11-07
        (order_map.get('Amit Singh'), user_ids['vijay@gmail.com'], 20000.0, 'M1', '2025-09-13'),
        (order_map.get('Rahul Sharma'), user_ids['hitesh@gmail.com'], 15000.0, 'ADVANCE', (today - timedelta(days=5)).strftime('%Y-%m-%d')),  # 2025-11-04
        (order_map.get('Amit Singh'), user_ids['aakash@gmail.com'], 80000.0, 'M2', '2025-09-10')
    ]
    insert_payouts(conn, payouts)

    # Dynamic stage entries
    stages = [
        (order_map.get('Rahul Sharma'), 'Project Acceptance', 'Accepted successfully', user_ids['hitesh@gmail.com'], datetime.now()),
        (order_map.get('Deepak Kumar'), 'Engineering', 'Design started', user_ids['vijay@gmail.com'], datetime.now()),
        (order_map.get('Rahul Sharma'), 'Installation Complete', 'Installation finished on time', user_ids['hitesh@gmail.com'], datetime.now()),
        (order_map.get('Amit Singh'), 'PTO', 'Permission to operate granted', user_ids['hitesh@gmail.com'], datetime.now()),
        (order_map.get('Deepak Kumar'), 'Hold', 'Design phase in hold', user_ids['aakash@gmail.com'], datetime.now()),
    ]
    insert_order_stages(conn, stages)

    conn.close()
    print('Database initialized as chatbot.db')