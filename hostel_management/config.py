import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'hostel_management_super_secret_key_129847')
    MYSQL_HOST = os.environ.get('MYSQL_HOST', 'localhost')
    MYSQL_USER = os.environ.get('MYSQL_USER', 'root')
    MYSQL_PASSWORD = os.environ.get('MYSQL_PASSWORD', 'root')  # By default root, can be modified via env
    MYSQL_DATABASE = os.environ.get('MYSQL_DATABASE', 'hostel_management_db')
    MYSQL_PORT = int(os.environ.get('MYSQL_PORT', 3306))
