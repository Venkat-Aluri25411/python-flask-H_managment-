import os
import sys
import mysql.connector
import bcrypt

# Add current directory to path to import config
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from config import Config

def get_admin_connection():
    # Connect without specifying database to create it
    try:
        conn = mysql.connector.connect(
            host=Config.MYSQL_HOST,
            user=Config.MYSQL_USER,
            password=Config.MYSQL_PASSWORD,
            port=Config.MYSQL_PORT
        )
        return conn
    except mysql.connector.Error as err:
        print(f"Error connecting to MySQL Server: {err}")
        print("Please ensure MySQL is running and configuration is correct.")
        sys.exit(1)

def run_schema(cursor):
    schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database', 'schema.sql')
    if not os.path.exists(schema_path):
        print(f"Schema file not found at {schema_path}")
        sys.exit(1)

    print("Executing schema.sql...")
    with open(schema_path, 'r') as f:
        schema_sql = f.read()

    # Split statements by semicolon
    statements = schema_sql.split(';')
    for statement in statements:
        statement = statement.strip()
        if statement:
            try:
                cursor.execute(statement)
            except mysql.connector.Error as err:
                # Ignore warning-like errors or print details
                print(f"Executing statement error (might be fine if already exists): {err}")

def seed_data(cursor, conn):
    print("Seeding initial data...")

    # 1. Seed Hostels
    hostels = [
        ('Hostel A', 0),
        ('Hostel B', 0),
        ('Hostel C', 0),
        ('Hostel G', 0)
    ]
    for h_name, count in hostels:
        cursor.execute("SELECT hostel_name FROM hostel WHERE hostel_name = %s", (h_name,))
        if not cursor.fetchone():
            cursor.execute("INSERT INTO hostel (hostel_name, total_students_present) VALUES (%s, %s)", (h_name, count))
            print(f"Hostel {h_name} seeded.")

    # 2. Seed Rooms (101 to 105 in each hostel)
    hostel_names = ['Hostel A', 'Hostel B', 'Hostel C', 'Hostel G']
    for h_name in hostel_names:
        for r_num in ['101', '102', '103', '104', '105']:
            cursor.execute("SELECT room_number FROM room WHERE room_number = %s AND hostel_name = %s", (r_num, h_name))
            if not cursor.fetchone():
                # Let's seed rooms with capacity 3, available space 3, status Available
                cursor.execute(
                    "INSERT INTO room (room_number, hostel_name, capacity, available_space, status) VALUES (%s, %s, %s, %s, %s)",
                    (r_num, h_name, 3, 3, 'Available')
                )
                print(f"Room {r_num} in {h_name} seeded.")

    # 3. Seed Default Admin Staff
    admin_email = 'admin@hostel.com'
    cursor.execute("SELECT staff_id FROM staff WHERE email_id = %s", (admin_email,))
    if not cursor.fetchone():
        password_raw = 'adminpassword123'
        hashed_password = bcrypt.hashpw(password_raw.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        cursor.execute(
            """INSERT INTO staff (name, email_id, password, contact_number, hostel_name, designation, gender) 
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            ('System Administrator', admin_email, hashed_password, '1234567890', None, 'Admin', 'Male')
        )
        print(f"Default admin seeded: {admin_email} / {password_raw}")
        
    conn.commit()

def main():
    print("Connecting to MySQL...")
    conn = get_admin_connection()
    cursor = conn.cursor()
    
    # Run Schema
    run_schema(cursor)
    
    # Select DB explicitly (just in case)
    cursor.execute(f"USE {Config.MYSQL_DATABASE}")
    
    # Seed
    seed_data(cursor, conn)
    
    cursor.close()
    conn.close()
    print("Database initialization and seeding completed successfully!")

if __name__ == '__main__':
    main()
