import datetime
from functools import wraps
import mysql.connector
from flask import Flask, render_template, request, redirect, url_for, session, flash
import bcrypt

from config import Config

app = Flask(__name__)
app.config.from_object(Config)

# --- Helper Functions & Decorators ---

def get_db_connection():
    """Establish and return a connection to the MySQL database."""
    return mysql.connector.connect(
        host=Config.MYSQL_HOST,
        user=Config.MYSQL_USER,
        password=Config.MYSQL_PASSWORD,
        database=Config.MYSQL_DATABASE,
        port=Config.MYSQL_PORT
    )

def student_required(f):
    """Decorator to restrict access to logged-in students."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('student_logged_in'):
            flash("Please sign in as a student to access this page.", "error")
            return redirect(url_for('student_login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    """Decorator to restrict access to logged-in staff/admins."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('admin_logged_in'):
            flash("Please sign in as an administrator to access this page.", "error")
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

def hash_password(password):
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def check_password(password, hashed):
    """Verify a plaintext password against a bcrypt hash."""
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

# Context processor to pass active page and date
@app.context_processor
def inject_global_vars():
    return {
        'current_date': datetime.date.today().strftime('%Y-%m-%d'),
        'active_page': request.endpoint
    }


# --- Error Handling ---

@app.errorhandler(500)
def internal_server_error(e):
    return render_template('failure.html', error_message="A database execution error occurred. Please make sure schema is seeded and MySQL is running."), 500

@app.errorhandler(404)
def page_not_found(e):
    return render_template('failure.html', error_message="The requested page could not be found."), 404


# --- Routes ---

@app.route('/')
def welcome():
    """Welcome Entry Page."""
    # If already logged in, redirect to respective dashboard
    if session.get('admin_logged_in'):
        return redirect(url_for('admin_dashboard'))
    elif session.get('student_logged_in'):
        return redirect(url_for('student_dashboard'))
    return render_template('welcome.html')


@app.route('/student/login', methods=['GET', 'POST'])
def student_login():
    """Student Login Route."""
    if session.get('student_logged_in'):
        return redirect(url_for('student_dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT * FROM student WHERE email_id = %s", (email,))
        student = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if student and check_password(password, student['password']):
            session['student_logged_in'] = True
            session['student_id'] = student['student_id']
            session['student_name'] = student['name']
            session['student_email'] = student['email_id']
            
            flash(f"Welcome back, {student['name']}!", "success")
            return redirect(url_for('student_dashboard'))
        else:
            flash("Invalid email or password.", "error")
            return redirect(url_for('student_login'))
            
    return render_template('student_login.html')


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """Staff & Admin Login Route."""
    if session.get('admin_logged_in'):
        return redirect(url_for('admin_dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT * FROM staff WHERE email_id = %s", (email,))
        staff = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if staff and check_password(password, staff['password']):
            session['admin_logged_in'] = True
            session['admin_id'] = staff['staff_id']
            session['admin_name'] = staff['name']
            session['admin_email'] = staff['email_id']
            session['admin_designation'] = staff['designation']
            
            flash(f"Access granted. Welcome, {staff['name']}!", "success")
            return redirect(url_for('admin_dashboard'))
        else:
            flash("Invalid administrator credentials.", "error")
            return redirect(url_for('admin_login'))
            
    return render_template('admin_login.html')


@app.route('/logout')
def logout():
    """Sign Out Route."""
    session.clear()
    flash("You have been signed out successfully.", "success")
    return redirect(url_for('welcome'))


# --- Student Panel Routes ---

@app.route('/student/dashboard')
@student_required
def student_dashboard():
    """Student Dashboard."""
    student_id = session['student_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Reload student detail to get latest room allocation and fee status
    cursor.execute("SELECT * FROM student WHERE student_id = %s", (student_id,))
    student = cursor.fetchone()
    
    cursor.close()
    conn.close()
    
    return render_template('student_dashboard.html', student=student)


@app.route('/student/room_allocation', methods=['GET', 'POST'])
@student_required
def room_allocation():
    """Handle automatic room allocation based on gender."""
    student_id = session['student_id']
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Check current allocation
    cursor.execute("SELECT * FROM student WHERE student_id = %s", (student_id,))
    student = cursor.fetchone()
    
    if request.method == 'POST':
        if student['room']:
            flash("You already have an allocated room.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('room_allocation'))
            
        gender = student['gender'] # 'Male' or 'Female'
        
        # Gender Rules: Boys -> Hostel A, B, C / Girls -> Hostel G
        if gender == 'Male':
            allowed_hostels = ('Hostel A', 'Hostel B', 'Hostel C')
        elif gender == 'Female':
            allowed_hostels = ('Hostel G',)
        else:
            flash("Invalid gender profile. Please contact Admin.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('room_allocation'))
            
        # Look for a room with available_space > 0 in allowed hostels
        format_strings = ','.join(['%s'] * len(allowed_hostels))
        query = f"""SELECT * FROM room 
                    WHERE hostel_name IN ({format_strings}) 
                      AND available_space > 0 
                    ORDER BY hostel_name ASC, room_number ASC 
                    LIMIT 1"""
        cursor.execute(query, allowed_hostels)
        room = cursor.fetchone()
        
        if room:
            room_number = room['room_number']
            hostel_name = room['hostel_name']
            new_space = room['available_space'] - 1
            new_status = 'Full' if new_space == 0 else 'Available'
            
            # Start Transaction
            try:
                # 1. Update Room space
                cursor.execute(
                    "UPDATE room SET available_space = %s, status = %s WHERE room_number = %s AND hostel_name = %s",
                    (new_space, new_status, room_number, hostel_name)
                )
                # 2. Update Hostel count
                cursor.execute(
                    "UPDATE hostel SET total_students_present = total_students_present + 1 WHERE hostel_name = %s",
                    (hostel_name,)
                )
                # 3. Update Student profile
                now = datetime.datetime.now()
                cursor.execute(
                    "UPDATE student SET room = %s, hostel_name = %s, first_login_date = %s WHERE student_id = %s",
                    (room_number, hostel_name, now, student_id)
                )
                conn.commit()
                flash(f"Room allocated successfully! Room: {room_number} ({hostel_name})", "success")
            except mysql.connector.Error as err:
                conn.rollback()
                flash(f"Failed to allocate room: {err}", "error")
        else:
            flash("No available rooms in designated hostels. Please contact administration.", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('room_allocation'))
        
    # GET: fetch room details if allocated
    room_details = None
    if student['room']:
        cursor.execute(
            "SELECT * FROM room WHERE room_number = %s AND hostel_name = %s",
            (student['room'], student['hostel_name'])
        )
        room_details = cursor.fetchone()
        
    cursor.close()
    conn.close()
    return render_template('room_allocation.html', student=student, room_details=room_details)


@app.route('/student/apply_leave', methods=['GET', 'POST'])
@student_required
def apply_leave():
    """Apply for leaves and view history."""
    student_id = session['student_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if request.method == 'POST':
        start_date = request.form.get('start_date')
        return_date = request.form.get('return_date')
        reason = request.form.get('reason', '').strip()
        
        if not start_date or not return_date or not reason:
            flash("All form fields are required.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('apply_leave'))
            
        try:
            cursor.execute(
                "INSERT INTO student_leave (student_id, reason, start_date, return_date, status) VALUES (%s, %s, %s, %s, %s)",
                (student_id, reason, start_date, return_date, 'Pending')
            )
            conn.commit()
            flash("Leave request submitted successfully.", "success")
        except mysql.connector.Error as err:
            flash(f"Error submitting leave request: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('apply_leave'))
        
    # GET: fetch leave history
    cursor.execute("SELECT * FROM student_leave WHERE student_id = %s ORDER BY leave_id DESC", (student_id,))
    leaves = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('apply_leave.html', leaves=leaves)


@app.route('/student/maintenance', methods=['GET', 'POST'])
@student_required
def maintenance_request():
    """Submit maintenance complaints and view logs."""
    student_id = session['student_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Get student room details
    cursor.execute("SELECT * FROM student WHERE student_id = %s", (student_id,))
    student = cursor.fetchone()
    
    if request.method == 'POST':
        description = request.form.get('description', '').strip()
        
        if not student['room']:
            flash("You must be allocated a room before filing complaints.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('maintenance_request'))
            
        if not description:
            flash("Please enter a description.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('maintenance_request'))
            
        try:
            today = datetime.date.today()
            cursor.execute(
                "INSERT INTO maintenance_request (student_id, room_number, description, request_date, status) VALUES (%s, %s, %s, %s, %s)",
                (student_id, student['room'], description, today, 'Pending')
            )
            conn.commit()
            flash("Maintenance request registered successfully.", "success")
        except mysql.connector.Error as err:
            flash(f"Error logging complaint: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('maintenance_request'))
        
    # GET: fetch complaint list
    requests_list = []
    if student['room']:
        cursor.execute("SELECT * FROM maintenance_request WHERE student_id = %s ORDER BY request_id DESC", (student_id,))
        requests_list = cursor.fetchall()
        
    cursor.close()
    conn.close()
    return render_template('maintenance_request.html', student=student, requests=requests_list)


@app.route('/student/fee_status')
@student_required
def fee_status():
    """View payment status and payment history."""
    student_id = session['student_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM student WHERE student_id = %s", (student_id,))
    student = cursor.fetchone()
    
    cursor.execute("SELECT * FROM fee_payment WHERE student_id = %s ORDER BY payment_id DESC", (student_id,))
    payments = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('fee_status.html', student=student, payments=payments)


@app.route('/student/notices')
@student_required
def notices():
    """Notice board circulars view."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Select only active notices
    cursor.execute("SELECT * FROM notices WHERE is_active = 1 ORDER BY notice_id DESC")
    active_notices = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('notices.html', notices=active_notices)


@app.route('/student/rules')
@student_required
def rules():
    """Rules and regulations listing."""
    return render_template('rules.html')


# --- Admin / Staff Panel Routes ---

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    """Admin Dashboard showing database metrics counts via SQL count queries."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    counts = {}
    
    # 1. Total Students Count
    cursor.execute("SELECT COUNT(*) as cnt FROM student")
    counts['total_students'] = cursor.fetchone()['cnt']
    
    # 2. Pending Maintenance Requests Count
    cursor.execute("SELECT COUNT(*) as cnt FROM maintenance_request WHERE status = 'Pending'")
    counts['pending_maintenance'] = cursor.fetchone()['cnt']
    
    # 3. Students On Leave Count
    cursor.execute("SELECT COUNT(*) as cnt FROM student_leave WHERE status = 'On Leave'")
    counts['students_on_leave'] = cursor.fetchone()['cnt']
    
    # 4. Unpaid Fees Count
    cursor.execute("SELECT COUNT(*) as cnt FROM student WHERE fee_status = 'Unpaid'")
    counts['unpaid_fees'] = cursor.fetchone()['cnt']
    
    # Fetch Hostels Data for overview
    cursor.execute("SELECT * FROM hostel ORDER BY hostel_name")
    hostels_data = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('admin_dashboard.html', counts=counts, hostels_data=hostels_data)


@app.route('/admin/student/add', methods=['GET', 'POST'])
@admin_required
def add_student():
    """Manual registration of students by administrators."""
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        contact = request.form.get('contact_number', '').strip()
        dob = request.form.get('date_of_birth')
        gender = request.form.get('gender')
        
        if not name or not email or not password or not contact or not dob or not gender:
            flash("All registration fields are required.", "error")
            return redirect(url_for('add_student'))
            
        hashed = hash_password(password)
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Check if email is already taken
        cursor.execute("SELECT student_id FROM student WHERE email_id = %s", (email,))
        if cursor.fetchone():
            flash("Email is already registered.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('add_student'))
            
        try:
            cursor.execute(
                """INSERT INTO student (name, email_id, password, date_of_birth, contact_number, gender, fee_status) 
                   VALUES (%s, %s, %s, %s, %s, %s, 'Unpaid')""",
                (name, email, hashed, dob, contact, gender)
            )
            conn.commit()
            flash("Student profile registered successfully.", "success")
        except mysql.connector.Error as err:
            flash(f"Error enrolling student: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('view_students'))
        
    return render_template('add_student.html')


@app.route('/admin/student/view')
@admin_required
def view_students():
    """Paginated list of students with search filtering (50 per page)."""
    search_query = request.args.get('search', '').strip()
    page = request.args.get('page', 1, type=int)
    per_page = 50
    offset = (page - 1) * per_page
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Build query with LIKE search
    if search_query:
        # Search by name, email, hostel, or room
        count_sql = """SELECT COUNT(*) as count FROM student 
                       WHERE name LIKE %s OR email_id LIKE %s OR hostel_name LIKE %s OR room LIKE %s"""
        cursor.execute(count_sql, (f'%{search_query}%', f'%{search_query}%', f'%{search_query}%', f'%{search_query}%'))
        total_records = cursor.fetchone()['count']
        
        data_sql = """SELECT * FROM student 
                      WHERE name LIKE %s OR email_id LIKE %s OR hostel_name LIKE %s OR room LIKE %s 
                      ORDER BY student_id DESC LIMIT %s OFFSET %s"""
        cursor.execute(data_sql, (f'%{search_query}%', f'%{search_query}%', f'%{search_query}%', f'%{search_query}%', per_page, offset))
        students = cursor.fetchall()
    else:
        cursor.execute("SELECT COUNT(*) as count FROM student")
        total_records = cursor.fetchone()['count']
        
        cursor.execute("SELECT * FROM student ORDER BY student_id DESC LIMIT %s OFFSET %s", (per_page, offset))
        students = cursor.fetchall()
        
    cursor.close()
    conn.close()
    
    total_pages = (total_records + per_page - 1) // per_page
    
    return render_template(
        'view_students.html',
        students=students,
        search_query=search_query,
        current_page=page,
        total_pages=total_pages,
        total_records=total_records
    )


@app.route('/admin/student/edit/<int:student_id>', methods=['GET', 'POST'])
@admin_required
def edit_student(student_id):
    """Modify student profile details and support room deallocation."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM student WHERE student_id = %s", (student_id,))
    student = cursor.fetchone()
    
    if not student:
        flash("Student profile not found.", "error")
        cursor.close()
        conn.close()
        return redirect(url_for('view_students'))
        
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        contact = request.form.get('contact_number', '').strip()
        dob = request.form.get('date_of_birth')
        gender = request.form.get('gender')
        fee_status = request.form.get('fee_status')
        room_action = request.form.get('room_action') # 'keep' or 'clear'
        
        if not name or not email or not contact or not dob or not gender or not fee_status:
            flash("All profile fields are required.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('edit_student', student_id=student_id))
            
        try:
            # Start transaction in case we deallocate room
            if room_action == 'clear' and student['room']:
                room_number = student['room']
                hostel_name = student['hostel_name']
                
                # 1. Update Room Available slots
                cursor.execute(
                    "UPDATE room SET available_space = available_space + 1, status = 'Available' WHERE room_number = %s AND hostel_name = %s",
                    (room_number, hostel_name)
                )
                # 2. Update Hostel occupancy count
                cursor.execute(
                    "UPDATE hostel SET total_students_present = total_students_present - 1 WHERE hostel_name = %s",
                    (hostel_name,)
                )
                # 3. Modify Student parameters
                cursor.execute(
                    """UPDATE student SET name = %s, email_id = %s, contact_number = %s, date_of_birth = %s, 
                       gender = %s, fee_status = %s, room = NULL, hostel_name = NULL WHERE student_id = %s""",
                    (name, email, contact, dob, gender, fee_status, student_id)
                )
            else:
                cursor.execute(
                    """UPDATE student SET name = %s, email_id = %s, contact_number = %s, date_of_birth = %s, 
                       gender = %s, fee_status = %s WHERE student_id = %s""",
                    (name, email, contact, dob, gender, fee_status, student_id)
                )
            conn.commit()
            flash("Student profile updated successfully.", "success")
        except mysql.connector.Error as err:
            conn.rollback()
            flash(f"Failed to update profile: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('view_students'))
        
    cursor.close()
    conn.close()
    return render_template('edit_student.html', student=student)


@app.route('/admin/student/delete/<int:student_id>', methods=['GET', 'POST'])
@admin_required
def delete_student(student_id):
    """Delete a student and revert database occupancy values (available space and hostel counts)."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM student WHERE student_id = %s", (student_id,))
    student = cursor.fetchone()
    
    if not student:
        flash("Student profile not found.", "error")
        cursor.close()
        conn.close()
        return redirect(url_for('view_students'))
        
    if request.method == 'POST':
        room_number = student['room']
        hostel_name = student['hostel_name']
        
        try:
            # Revert allocations if assigned
            if room_number:
                # 1. Update Room Available slots
                cursor.execute(
                    "UPDATE room SET available_space = available_space + 1, status = 'Available' WHERE room_number = %s AND hostel_name = %s",
                    (room_number, hostel_name)
                )
                # 2. Update Hostel occupancy count
                cursor.execute(
                    "UPDATE hostel SET total_students_present = total_students_present - 1 WHERE hostel_name = %s",
                    (hostel_name,)
                )
                
            # 3. Delete Student Record
            cursor.execute("DELETE FROM student WHERE student_id = %s", (student_id,))
            conn.commit()
            flash("Student profile deleted and room space released.", "success")
        except mysql.connector.Error as err:
            conn.rollback()
            flash(f"Error deleting record: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('view_students'))
        
    cursor.close()
    conn.close()
    return render_template('delete_student.html', student=student)


@app.route('/admin/staff/add', methods=['GET', 'POST'])
@admin_required
def add_staff():
    """Manual enrollment of staff members."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        contact = request.form.get('contact_number', '').strip()
        designation = request.form.get('designation')
        gender = request.form.get('gender')
        hostel_name = request.form.get('hostel_name') or None
        
        if not name or not email or not password or not contact or not designation or not gender:
            flash("All staff registration fields are required.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('add_staff'))
            
        # Check email uniqueness
        cursor.execute("SELECT staff_id FROM staff WHERE email_id = %s", (email,))
        if cursor.fetchone():
            flash("Email ID is already registered for another staff member.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('add_staff'))
            
        hashed = hash_password(password)
        try:
            cursor.execute(
                """INSERT INTO staff (name, email_id, password, contact_number, hostel_name, designation, gender) 
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (name, email, hashed, contact, hostel_name, designation, gender)
            )
            conn.commit()
            flash("Staff member enrolled successfully.", "success")
        except mysql.connector.Error as err:
            flash(f"Error enrolling staff member: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('view_staff'))
        
    # Get hostels list to populate dropdown
    cursor.execute("SELECT hostel_name FROM hostel ORDER BY hostel_name")
    hostels = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('add_staff.html', hostels=hostels)


@app.route('/admin/staff/view')
@admin_required
def view_staff():
    """Staff listing with search filter and pagination."""
    search_query = request.args.get('search', '').strip()
    page = request.args.get('page', 1, type=int)
    per_page = 50
    offset = (page - 1) * per_page
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if search_query:
        count_sql = """SELECT COUNT(*) as count FROM staff 
                       WHERE name LIKE %s OR email_id LIKE %s OR designation LIKE %s"""
        cursor.execute(count_sql, (f'%{search_query}%', f'%{search_query}%', f'%{search_query}%'))
        total_records = cursor.fetchone()['count']
        
        data_sql = """SELECT * FROM staff 
                      WHERE name LIKE %s OR email_id LIKE %s OR designation LIKE %s 
                      ORDER BY staff_id DESC LIMIT %s OFFSET %s"""
        cursor.execute(data_sql, (f'%{search_query}%', f'%{search_query}%', f'%{search_query}%', per_page, offset))
        staff_list = cursor.fetchall()
    else:
        cursor.execute("SELECT COUNT(*) as count FROM staff")
        total_records = cursor.fetchone()['count']
        
        cursor.execute("SELECT * FROM staff ORDER BY staff_id DESC LIMIT %s OFFSET %s", (per_page, offset))
        staff_list = cursor.fetchall()
        
    cursor.close()
    conn.close()
    
    total_pages = (total_records + per_page - 1) // per_page
    
    return render_template(
        'view_staff.html',
        staff_list=staff_list,
        search_query=search_query,
        current_page=page,
        total_pages=total_pages,
        total_records=total_records
    )


@app.route('/admin/staff/edit/<int:staff_id>', methods=['GET', 'POST'])
@admin_required
def edit_staff(staff_id):
    """Modify staff member parameters."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM staff WHERE staff_id = %s", (staff_id,))
    staff = cursor.fetchone()
    
    if not staff:
        flash("Staff profile not found.", "error")
        cursor.close()
        conn.close()
        return redirect(url_for('view_staff'))
        
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        contact = request.form.get('contact_number', '').strip()
        designation = request.form.get('designation')
        gender = request.form.get('gender')
        hostel_name = request.form.get('hostel_name') or None
        
        if not name or not email or not contact or not designation or not gender:
            flash("All profile fields are required.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('edit_staff', staff_id=staff_id))
            
        try:
            cursor.execute(
                """UPDATE staff SET name = %s, email_id = %s, contact_number = %s, 
                   designation = %s, gender = %s, hostel_name = %s WHERE staff_id = %s""",
                (name, email, contact, designation, gender, hostel_name, staff_id)
            )
            conn.commit()
            flash("Staff profile details updated successfully.", "success")
        except mysql.connector.Error as err:
            flash(f"Error updating staff profile: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('view_staff'))
        
    # Get Hostels dropdown
    cursor.execute("SELECT hostel_name FROM hostel ORDER BY hostel_name")
    hostels = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('edit_staff.html', staff=staff, hostels=hostels)


@app.route('/admin/staff/delete/<int:staff_id>', methods=['GET', 'POST'])
@admin_required
def delete_staff(staff_id):
    """Remove a staff member record."""
    # Prevent self-deletion of currently logged staff
    if staff_id == session.get('admin_id'):
        flash("You cannot delete your own logged staff profile.", "error")
        return redirect(url_for('view_staff'))
        
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM staff WHERE staff_id = %s", (staff_id,))
    staff = cursor.fetchone()
    
    if not staff:
        flash("Staff profile not found.", "error")
        cursor.close()
        conn.close()
        return redirect(url_for('view_staff'))
        
    if request.method == 'POST':
        try:
            cursor.execute("DELETE FROM staff WHERE staff_id = %s", (staff_id,))
            conn.commit()
            flash("Staff record removed successfully.", "success")
        except mysql.connector.Error as err:
            flash(f"Failed to remove staff record: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('view_staff'))
        
    cursor.close()
    conn.close()
    return render_template('delete_staff.html', staff=staff)


@app.route('/admin/rooms')
@admin_required
def manage_rooms():
    """Display hostels and rooms list grouped by hostels."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM hostel ORDER BY hostel_name")
    hostels = cursor.fetchall()
    
    rooms_by_hostel = {}
    for h in hostels:
        cursor.execute("SELECT * FROM room WHERE hostel_name = %s ORDER BY room_number", (h['hostel_name'],))
        rooms_by_hostel[h['hostel_name']] = cursor.fetchall()
        
    cursor.close()
    conn.close()
    return render_template('manage_rooms.html', hostels=hostels, rooms_by_hostel=rooms_by_hostel)


@app.route('/admin/hostel/<hostel_name>')
@admin_required
def hostel_details(hostel_name):
    """View details of a specific hostel, rooms, and students residing in it."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM hostel WHERE hostel_name = %s", (hostel_name,))
    hostel = cursor.fetchone()
    
    if not hostel:
        flash("Hostel not found.", "error")
        cursor.close()
        conn.close()
        return redirect(url_for('manage_rooms'))
        
    # Rooms list
    cursor.execute("SELECT * FROM room WHERE hostel_name = %s ORDER BY room_number", (hostel_name,))
    rooms = cursor.fetchall()
    
    # Residents list
    cursor.execute("SELECT * FROM student WHERE hostel_name = %s ORDER BY room, name", (hostel_name,))
    students = cursor.fetchall()
    
    # Calculate full rooms count
    cursor.execute("SELECT COUNT(*) as count FROM room WHERE hostel_name = %s AND available_space = 0", (hostel_name,))
    full_rooms_count = cursor.fetchone()['count']
    
    cursor.close()
    conn.close()
    return render_template('hostel_details.html', hostel=hostel, rooms=rooms, students=students, full_rooms_count=full_rooms_count)


@app.route('/admin/complaints')
@admin_required
def complaints():
    """List maintenance requests from students."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    query = """SELECT mr.*, s.name as student_name, s.hostel_name 
               FROM maintenance_request mr 
               JOIN student s ON mr.student_id = s.student_id 
               ORDER BY mr.request_id DESC"""
    cursor.execute(query)
    requests_list = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('complaints.html', requests=requests_list)


@app.route('/admin/complaints/update/<int:request_id>', methods=['POST'])
@admin_required
def update_complaint_status(request_id):
    """Modify complaint request status (Pending / In Progress / Resolved)."""
    status = request.form.get('status')
    if status not in ('Pending', 'In Progress', 'Resolved'):
        flash("Invalid status selected.", "error")
        return redirect(url_for('complaints'))
        
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute(
            "UPDATE maintenance_request SET status = %s WHERE request_id = %s",
            (status, request_id)
        )
        conn.commit()
        flash(f"Complaint request #REQ{request_id} marked as {status}.", "success")
    except mysql.connector.Error as err:
        flash(f"Failed to update request: {err}", "error")
        
    cursor.close()
    conn.close()
    return redirect(url_for('complaints'))


@app.route('/admin/leaves')
@admin_required
def manage_leaves():
    """List leave requests."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    query = """SELECT sl.*, s.name as student_name, s.room, s.hostel_name 
               FROM student_leave sl 
               JOIN student s ON sl.student_id = s.student_id 
               ORDER BY sl.leave_id DESC"""
    cursor.execute(query)
    leaves = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('manage_leaves.html', leaves=leaves)


@app.route('/admin/leaves/update/<int:leave_id>', methods=['POST'])
@admin_required
def update_leave_status(leave_id):
    """Modify leave request status (Pending / On Leave / Returned)."""
    status = request.form.get('status')
    if status not in ('Pending', 'On Leave', 'Returned'):
        flash("Invalid status selected.", "error")
        return redirect(url_for('manage_leaves'))
        
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute(
            "UPDATE student_leave SET status = %s WHERE leave_id = %s",
            (status, leave_id)
        )
        conn.commit()
        flash(f"Leave request #LV{leave_id} marked as {status}.", "success")
    except mysql.connector.Error as err:
        flash(f"Failed to update leave request status: {err}", "error")
        
    cursor.close()
    conn.close()
    return redirect(url_for('manage_leaves'))


@app.route('/admin/fees')
@admin_required
def fee_management():
    """View and update student fee statuses (Paid / Unpaid)."""
    search_query = request.args.get('search', '').strip()
    page = request.args.get('page', 1, type=int)
    per_page = 50
    offset = (page - 1) * per_page
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if search_query:
        count_sql = """SELECT COUNT(*) as count FROM student 
                       WHERE name LIKE %s OR email_id LIKE %s"""
        cursor.execute(count_sql, (f'%{search_query}%', f'%{search_query}%'))
        total_records = cursor.fetchone()['count']
        
        data_sql = """SELECT student_id, name, email_id, hostel_name, room, fee_status 
                      FROM student 
                      WHERE name LIKE %s OR email_id LIKE %s 
                      ORDER BY student_id DESC LIMIT %s OFFSET %s"""
        cursor.execute(data_sql, (f'%{search_query}%', f'%{search_query}%', per_page, offset))
        students = cursor.fetchall()
    else:
        cursor.execute("SELECT COUNT(*) as count FROM student")
        total_records = cursor.fetchone()['count']
        
        cursor.execute(
            """SELECT student_id, name, email_id, hostel_name, room, fee_status 
               FROM student ORDER BY student_id DESC LIMIT %s OFFSET %s""",
            (per_page, offset)
        )
        students = cursor.fetchall()
        
    cursor.close()
    conn.close()
    
    total_pages = (total_records + per_page - 1) // per_page
    return render_template(
        'fee_management.html',
        students=students,
        search_query=search_query,
        current_page=page,
        total_pages=total_pages,
        total_records=total_records
    )


@app.route('/admin/fees/update/<int:student_id>', methods=['POST'])
@admin_required
def update_fee_status(student_id):
    """Toggle fee status. If marking Paid, record a transaction in fee_payment table."""
    action = request.form.get('action') # 'mark_paid' or 'mark_unpaid'
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    try:
        if action == 'mark_paid':
            amount = request.form.get('amount')
            if not amount or float(amount) <= 0:
                flash("Please specify a valid payment amount.", "error")
                cursor.close()
                conn.close()
                return redirect(url_for('fee_management'))
                
            amount_val = float(amount)
            today = datetime.date.today()
            
            # 1. Update Student status
            cursor.execute("UPDATE student SET fee_status = 'Paid' WHERE student_id = %s", (student_id,))
            # 2. Record transaction
            cursor.execute(
                "INSERT INTO fee_payment (student_id, amount, payment_status, payment_date) VALUES (%s, %s, 'Paid', %s)",
                (student_id, amount_val, today)
            )
            conn.commit()
            flash("Fees marked as Paid and transaction recorded successfully.", "success")
        elif action == 'mark_unpaid':
            # Mark student fee status back to Unpaid
            cursor.execute("UPDATE student SET fee_status = 'Unpaid' WHERE student_id = %s", (student_id,))
            conn.commit()
            flash("Fees marked as Unpaid.", "success")
        else:
            flash("Invalid action parameters.", "error")
    except mysql.connector.Error as err:
        conn.rollback()
        flash(f"Database error updating status: {err}", "error")
        
    cursor.close()
    conn.close()
    return redirect(url_for('fee_management'))


@app.route('/admin/payments')
@admin_required
def view_payments():
    """Roster of payments credited by students (with search and pagination)."""
    search_query = request.args.get('search', '').strip()
    page = request.args.get('page', 1, type=int)
    per_page = 50
    offset = (page - 1) * per_page
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if search_query:
        count_sql = """SELECT COUNT(*) as count FROM fee_payment fp 
                       JOIN student s ON fp.student_id = s.student_id 
                       WHERE s.name LIKE %s OR s.email_id LIKE %s"""
        cursor.execute(count_sql, (f'%{search_query}%', f'%{search_query}%'))
        total_records = cursor.fetchone()['count']
        
        data_sql = """SELECT fp.*, s.name as student_name, s.email_id as student_email 
                      FROM fee_payment fp 
                      JOIN student s ON fp.student_id = s.student_id 
                      WHERE s.name LIKE %s OR s.email_id LIKE %s 
                      ORDER BY fp.payment_id DESC LIMIT %s OFFSET %s"""
        cursor.execute(data_sql, (f'%{search_query}%', f'%{search_query}%', per_page, offset))
        payments = cursor.fetchall()
    else:
        cursor.execute("SELECT COUNT(*) as count FROM fee_payment")
        total_records = cursor.fetchone()['count']
        
        data_sql = """SELECT fp.*, s.name as student_name, s.email_id as student_email 
                      FROM fee_payment fp 
                      JOIN student s ON fp.student_id = s.student_id 
                      ORDER BY fp.payment_id DESC LIMIT %s OFFSET %s"""
        cursor.execute(data_sql, (per_page, offset))
        payments = cursor.fetchall()
        
    cursor.close()
    conn.close()
    
    total_pages = (total_records + per_page - 1) // per_page
    return render_template(
        'view_payments.html',
        payments=payments,
        search_query=search_query,
        current_page=page,
        total_pages=total_pages,
        total_records=total_records
    )


@app.route('/admin/visitors', methods=['GET', 'POST'])
@admin_required
def visitor_tracking():
    """Register visitor entry and log histories (with search and pagination)."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'check_in':
            visitor_name = request.form.get('visitor_name', '').strip()
            student_id = request.form.get('student_id')
            contact = request.form.get('contact_number', '').strip()
            purpose = request.form.get('purpose', '').strip()
            
            if not visitor_name or not student_id or not contact or not purpose:
                flash("All visitor entry details are required.", "error")
                cursor.close()
                conn.close()
                return redirect(url_for('visitor_tracking'))
                
            try:
                now = datetime.datetime.now()
                cursor.execute(
                    """INSERT INTO visitor (visitor_name, student_id, contact_number, check_in_time, purpose) 
                       VALUES (%s, %s, %s, %s, %s)""",
                    (visitor_name, student_id, contact, now, purpose)
                )
                conn.commit()
                flash(f"Visitor check-in registered: {visitor_name}", "success")
            except mysql.connector.Error as err:
                flash(f"Failed to record visitor: {err}", "error")
                
            cursor.close()
            conn.close()
            return redirect(url_for('visitor_tracking'))
            
    # GET: fetch visitors logs with pagination and search
    search_query = request.args.get('search', '').strip()
    page = request.args.get('page', 1, type=int)
    per_page = 50
    offset = (page - 1) * per_page
    
    if search_query:
        count_sql = """SELECT COUNT(*) as count FROM visitor v 
                       JOIN student s ON v.student_id = s.student_id 
                       WHERE v.visitor_name LIKE %s OR s.name LIKE %s"""
        cursor.execute(count_sql, (f'%{search_query}%', f'%{search_query}%'))
        total_records = cursor.fetchone()['count']
        
        data_sql = """SELECT v.*, s.name as student_name 
                      FROM visitor v 
                      JOIN student s ON v.student_id = s.student_id 
                      WHERE v.visitor_name LIKE %s OR s.name LIKE %s 
                      ORDER BY v.visitor_id DESC LIMIT %s OFFSET %s"""
        cursor.execute(data_sql, (f'%{search_query}%', f'%{search_query}%', per_page, offset))
        visitors = cursor.fetchall()
    else:
        cursor.execute("SELECT COUNT(*) as count FROM visitor")
        total_records = cursor.fetchone()['count']
        
        data_sql = """SELECT v.*, s.name as student_name 
                      FROM visitor v 
                      JOIN student s ON v.student_id = s.student_id 
                      ORDER BY v.visitor_id DESC LIMIT %s OFFSET %s"""
        cursor.execute(data_sql, (per_page, offset))
        visitors = cursor.fetchall()
        
    # Get students list for check-in form selection dropdown
    cursor.execute("SELECT student_id, name, room FROM student ORDER BY name")
    students_list = cursor.fetchall()
    
    cursor.close()
    conn.close()
    
    total_pages = (total_records + per_page - 1) // per_page
    
    return render_template(
        'visitor_tracking.html',
        visitors=visitors,
        students=students_list,
        search_query=search_query,
        current_page=page,
        total_pages=total_pages,
        total_records=total_records
    )


@app.route('/admin/visitors/checkout/<int:visitor_id>', methods=['POST'])
@admin_required
def visitor_checkout(visitor_id):
    """Record visitor check-out exit timestamp."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    try:
        now = datetime.datetime.now()
        cursor.execute(
            "UPDATE visitor SET check_out_time = %s WHERE visitor_id = %s",
            (now, visitor_id)
        )
        conn.commit()
        flash("Visitor exit check-out timestamp recorded.", "success")
    except mysql.connector.Error as err:
        flash(f"Failed to record checkout: {err}", "error")
        
    cursor.close()
    conn.close()
    return redirect(url_for('visitor_tracking'))


@app.route('/admin/notices', methods=['GET', 'POST'])
@admin_required
def manage_notices():
    """Post new bulletins and show active bulletins roster."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        message = request.form.get('message', '').strip()
        posted_by = session.get('admin_name', 'Admin')
        
        if not title or not message:
            flash("Notice title and detailed message are required.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('manage_notices'))
            
        try:
            cursor.execute(
                "INSERT INTO notices (title, message, posted_by, is_active) VALUES (%s, %s, %s, 1)",
                (title, message, posted_by)
            )
            conn.commit()
            flash("Circular published successfully on notice boards.", "success")
        except mysql.connector.Error as err:
            flash(f"Failed to publish notice: {err}", "error")
            
        cursor.close()
        conn.close()
        return redirect(url_for('manage_notices'))
        
    # GET: fetch all active notices (soft deletes hidden)
    cursor.execute("SELECT * FROM notices WHERE is_active = 1 ORDER BY notice_id DESC")
    active_notices = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('manage_notices.html', notices=active_notices)


@app.route('/admin/notices/delete/<int:notice_id>', methods=['POST'])
@admin_required
def delete_notice(notice_id):
    """Soft delete notice by marking is_active = 0."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    try:
        cursor.execute("UPDATE notices SET is_active = 0 WHERE notice_id = %s", (notice_id,))
        conn.commit()
        flash("Bulletin deleted (soft-deleted) successfully.", "success")
    except mysql.connector.Error as err:
        flash(f"Failed to delete bulletin: {err}", "error")
        
    cursor.close()
    conn.close()
    return redirect(url_for('manage_notices'))


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
