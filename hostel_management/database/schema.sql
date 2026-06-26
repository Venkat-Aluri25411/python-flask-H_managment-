CREATE DATABASE IF NOT EXISTS hostel_management_db;
USE hostel_management_db;

-- 1. Hostel Table
CREATE TABLE IF NOT EXISTS hostel (
    hostel_name VARCHAR(50) PRIMARY KEY,
    total_students_present INT DEFAULT 0
);

-- 2. Room Table
CREATE TABLE IF NOT EXISTS room (
    room_number VARCHAR(10),
    hostel_name VARCHAR(50),
    capacity INT NOT NULL,
    available_space INT NOT NULL,
    status VARCHAR(20) DEFAULT 'Available',
    PRIMARY KEY (room_number, hostel_name),
    FOREIGN KEY (hostel_name) REFERENCES hostel(hostel_name) ON DELETE CASCADE
);

-- 3. Student Table
CREATE TABLE IF NOT EXISTS student (
    student_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email_id VARCHAR(100) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    date_of_birth DATE NOT NULL,
    contact_number VARCHAR(15) NOT NULL,
    gender VARCHAR(10) NOT NULL, -- 'Male' / 'Female' (or Boys/Girls)
    room VARCHAR(10),
    hostel_name VARCHAR(50),
    fee_status VARCHAR(10) DEFAULT 'Unpaid', -- 'Paid' / 'Unpaid'
    first_login_date DATETIME DEFAULT NULL,
    FOREIGN KEY (room, hostel_name) REFERENCES room(room_number, hostel_name) ON DELETE SET NULL,
    FOREIGN KEY (hostel_name) REFERENCES hostel(hostel_name) ON DELETE SET NULL
);

-- 4. Staff Table
CREATE TABLE IF NOT EXISTS staff (
    staff_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email_id VARCHAR(100) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    contact_number VARCHAR(15) NOT NULL,
    hostel_name VARCHAR(50),
    designation VARCHAR(50) NOT NULL,
    gender VARCHAR(10) NOT NULL,
    FOREIGN KEY (hostel_name) REFERENCES hostel(hostel_name) ON DELETE SET NULL
);

-- 5. Student Leave Table
CREATE TABLE IF NOT EXISTS student_leave (
    leave_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    reason TEXT NOT NULL,
    start_date DATE NOT NULL,
    return_date DATE NOT NULL,
    status VARCHAR(20) DEFAULT 'Pending', -- 'Pending', 'On Leave', 'Returned'
    FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE
);

-- 6. Maintenance Request Table
CREATE TABLE IF NOT EXISTS maintenance_request (
    request_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    room_number VARCHAR(10) NOT NULL,
    description TEXT NOT NULL,
    request_date DATE NOT NULL,
    status VARCHAR(20) DEFAULT 'Pending', -- 'Pending', 'In Progress', 'Resolved'
    FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE
);

-- 7. Fee Payment Table
CREATE TABLE IF NOT EXISTS fee_payment (
    payment_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    payment_status VARCHAR(10) DEFAULT 'Paid', -- 'Paid', 'Unpaid'
    payment_date DATE NOT NULL,
    FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE
);

-- 8. Visitor Table
CREATE TABLE IF NOT EXISTS visitor (
    visitor_id INT AUTO_INCREMENT PRIMARY KEY,
    visitor_name VARCHAR(100) NOT NULL,
    student_id INT NOT NULL,
    contact_number VARCHAR(15) NOT NULL,
    check_in_time DATETIME NOT NULL,
    check_out_time DATETIME DEFAULT NULL,
    purpose VARCHAR(255) NOT NULL,
    FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE
);

-- 9. Notices Table
CREATE TABLE IF NOT EXISTS notices (
    notice_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    message TEXT NOT NULL,
    posted_by VARCHAR(100) NOT NULL, -- Admin / Staff designation
    posted_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    is_active TINYINT(1) DEFAULT 1 -- Soft delete
);
