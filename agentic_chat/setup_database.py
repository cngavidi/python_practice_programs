import mysql.connector
import json
import logging
import os
from typing import Dict, Any
from dotenv import load_dotenv
from config import config_manager

# CHANGE: Load environment variables from chat.env file
load_dotenv('chat.env')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_database_connection():
    """Get database connection using config."""
    config = config_manager.get_config()
    return mysql.connector.connect(
        host=config.database.host,
        user=config.database.user,
        password=config.database.password,
        database=config.database.database,
        port=config.database.port
    )

def get_sql_query(env_var_name: str, fallback_sql: str = "") -> str:
    """
    CHANGE: Get SQL query from environment with fallback and validation.

    Args:
        env_var_name: Environment variable name
        fallback_sql: Fallback SQL if environment variable not found

    Returns:
        SQL query string
    """
    sql_query = os.getenv(env_var_name)
    if not sql_query:
        if fallback_sql:
            logger.warning(f"Environment variable {env_var_name} not found, using fallback SQL")
            return fallback_sql
        else:
            raise ValueError(f"Environment variable {env_var_name} not found and no fallback provided")
    return sql_query

def create_tables():
    """Create all required database tables using environment queries."""
    conn = get_database_connection()
    cursor = conn.cursor()

    try:
        # CHANGE: Use environment variables for table creation queries with fallbacks
        chat_history_sql = get_sql_query(
            "SQL_CREATE_CHAT_HISTORY",
            """CREATE TABLE IF NOT EXISTS chat_history (
                                                           id INT AUTO_INCREMENT PRIMARY KEY,
                                                           user VARCHAR(255) NOT NULL,
                role ENUM('user', 'assistant', 'system') NOT NULL,
                content TEXT NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_user_timestamp (user, timestamp)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
        )

        appointments_sql = get_sql_query(
            "SQL_CREATE_APPOINTMENTS",
            """CREATE TABLE IF NOT EXISTS appointments (
                                                           id INT AUTO_INCREMENT PRIMARY KEY,
                                                           patient_name VARCHAR(255) NOT NULL,
                doctor_name VARCHAR(255) NOT NULL,
                specialty VARCHAR(255) DEFAULT '',
                appointment_time VARCHAR(100) DEFAULT '',
                appointment_date VARCHAR(100) DEFAULT '',
                requested_time VARCHAR(100) DEFAULT '',
                requested_date VARCHAR(100) DEFAULT '',
                duration VARCHAR(50) DEFAULT '30 minutes',
                status ENUM('confirmed', 'pending', 'cancelled') DEFAULT 'confirmed',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_patient (patient_name),
                INDEX idx_doctor (doctor_name),
                INDEX idx_date (appointment_date)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
        )

        hospital_data_sql = get_sql_query(
            "SQL_CREATE_HOSPITAL_DATA",
            """CREATE TABLE IF NOT EXISTS hospital_data (
                                                            id INT AUTO_INCREMENT PRIMARY KEY,
                                                            data JSON NOT NULL,
                                                            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
               ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
        )

        cursor.execute(chat_history_sql)
        logger.info("Created chat_history table")

        cursor.execute(appointments_sql)
        logger.info("Created appointments table")

        cursor.execute(hospital_data_sql)
        logger.info("Created hospital_data table")

        conn.commit()
        logger.info("All tables created successfully")

    except mysql.connector.Error as e:
        logger.error(f"Error creating tables: {e}")
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

def insert_sample_hospital_data():
    """Insert sample hospital data."""
    conn = get_database_connection()
    cursor = conn.cursor()

    try:
        # Sample hospital data
        hospital_data = {
            "hospital_name": "City General Hospital",
            "address": "123 Medical Center Drive, Healthcare City, HC 12345",
            "phone": "+1-555-HOSPITAL",
            "emergency": "+1-555-EMERGENCY",
            "visiting_hours": "9:00 AM - 8:00 PM",
            "departments": [
                {
                    "name": "Cardiology",
                    "services": ["Heart Surgery", "Cardiac Catheterization", "Echocardiography", "Stress Testing"]
                },
                {
                    "name": "Orthopedics",
                    "services": ["Joint Replacement", "Sports Medicine", "Fracture Care", "Spine Surgery"]
                },
                {
                    "name": "Neurology",
                    "services": ["Brain Surgery", "Stroke Care", "Epilepsy Treatment", "Memory Disorders"]
                },
                {
                    "name": "Emergency Medicine",
                    "services": ["24/7 Emergency Care", "Trauma Surgery", "Critical Care", "Ambulance Services"]
                }
            ],
            "doctors": [
                {
                    "name": "Dr. Sarah Johnson",
                    "department": "Cardiology",
                    "specialization": "Interventional Cardiology",
                    "available_slots": ["Monday 9-12", "Wednesday 2-5", "Friday 10-3"]
                },
                {
                    "name": "Dr. Michael Chen",
                    "department": "Orthopedics",
                    "specialization": "Joint Replacement Surgery",
                    "available_slots": ["Tuesday 8-11", "Thursday 1-4", "Saturday 9-12"]
                },
                {
                    "name": "Dr. Emily Rodriguez",
                    "department": "Neurology",
                    "specialization": "Stroke and Cerebrovascular Disease",
                    "available_slots": ["Monday 1-4", "Wednesday 9-12", "Friday 2-5"]
                },
                {
                    "name": "Dr. James Wilson",
                    "department": "Emergency Medicine",
                    "specialization": "Emergency and Trauma Care",
                    "available_slots": ["24/7 Emergency Coverage"]
                }
            ],
            "policies": {
                "appointment_cancellation": "24 hours advance notice required",
                "insurance_accepted": ["Medicare", "Medicaid", "Blue Cross", "Aetna", "Cigna"],
                "payment_methods": ["Cash", "Credit Card", "Insurance", "Payment Plans"],
                "visitor_policy": "2 visitors per patient, visiting hours 9 AM - 8 PM"
            }
        }

        # Check if data already exists
        hospital_data_sql = get_sql_query("SQL_READ_HOSPITAL_DATA", "SELECT COUNT(*) FROM hospital_data")
        cursor.execute(hospital_data_sql)
        result = cursor.fetchone()
        count = result[0] if result and len(result) > 0 else 0

        # CHANGE: Convert to JSON string before insertion
        data_json = json.dumps(hospital_data)

        if count == 0:
            insert_sql = get_sql_query("SQL_INSERT_HOSPITAL_DATA", "INSERT INTO hospital_data (data) VALUES (%s)")
            cursor.execute(insert_sql, (data_json,))
            logger.info("Inserted sample hospital data")
        else:
            update_sql = get_sql_query("SQL_UPDATE_HOSPITAL_DATA", "UPDATE hospital_data SET data = %s WHERE id = 1")
            cursor.execute(update_sql, (data_json,))
            logger.info("Updated existing hospital data")

        conn.commit()

    except mysql.connector.Error as e:
        logger.error(f"Error inserting hospital data: {e}")
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

def insert_sample_appointments():
    """Insert sample appointment data for testing."""
    conn = get_database_connection()
    cursor = conn.cursor()

    try:
        # Check if appointments already exist
        appointments_data_sql = get_sql_query("SQL_READ_APPOINTMENT_DATA", "SELECT COUNT(*) FROM appointments")
        cursor.execute(appointments_data_sql)
        result = cursor.fetchone()
        count = result[0] if result and len(result) > 0 else 0

        if count == 0:
            sample_appointments = [
                ("John Doe", "Dr. Sarah Johnson", "Cardiology", "10:00 AM", "2026-04-20", "10:00 AM", "2026-04-20", "30 minutes", "confirmed"),
                ("Jane Smith", "Dr. Michael Chen", "Orthopedics", "2:00 PM", "2026-04-21", "2:00 PM", "2026-04-21", "45 minutes", "confirmed"),
                ("Bob Wilson", "Dr. Emily Rodriguez", "Neurology", "11:00 AM", "2026-04-22", "11:00 AM", "2026-04-22", "30 minutes", "pending")
            ]

            insert_sql = get_sql_query(
                "SQL_INSERT_APPOINTMENT",
                """INSERT INTO appointments
                   (patient_name, doctor_name, specialty, appointment_time, appointment_date,
                    requested_time, requested_date, duration, status)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"""
            )
            cursor.executemany(insert_sql, sample_appointments)

            logger.info(f"Inserted {len(sample_appointments)} sample appointments")
        else:
            logger.info("Sample appointments already exist, skipping insertion")

        conn.commit()

    except mysql.connector.Error as e:
        logger.error(f"Error inserting sample appointments: {e}")
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

def verify_setup():
    """Verify that all tables and data are properly set up."""
    conn = get_database_connection()
    cursor = conn.cursor()

    try:
        # Check tables exist
        cursor.execute("SHOW TABLES")
        tables = [table[0] for table in cursor.fetchall()]

        required_tables = ['chat_history', 'appointments', 'hospital_data']
        missing_tables = [table for table in required_tables if table not in tables]

        if missing_tables:
            logger.error(f"Missing tables: {missing_tables}")
            return False

        # Check data exists
        cursor.execute("SELECT COUNT(*) FROM hospital_data")
        hospital_result = cursor.fetchone()
        hospital_count = hospital_result[0] if hospital_result and len(hospital_result) > 0 else 0

        cursor.execute("SELECT COUNT(*) FROM appointments")
        appointment_result = cursor.fetchone()
        appointment_count = appointment_result[0] if appointment_result and len(appointment_result) > 0 else 0

        logger.info(f"Setup verification:")
        logger.info(f"- Tables created: {len(tables)}")
        logger.info(f"- Hospital data records: {hospital_count}")
        logger.info(f"- Sample appointments: {appointment_count}")

        return hospital_count > 0

    except mysql.connector.Error as e:
        logger.error(f"Error verifying setup: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def print_environment_variables():
    """CHANGE: Print all SQL environment variables for debugging."""
    logger.info("Reading SQL environment variables from chat.env:")

    sql_env_vars = [
        "SQL_CREATE_CHAT_HISTORY",
        "SQL_CREATE_APPOINTMENTS",
        "SQL_CREATE_HOSPITAL_DATA",
        "SQL_INSERT_HOSPITAL_DATA",
        "SQL_UPDATE_HOSPITAL_DATA",
        "SQL_INSERT_APPOINTMENT",
        "SQL_READ_HOSPITAL_DATA",
        "SQL_READ_APPOINTMENT_DATA"
    ]

    for var_name in sql_env_vars:
        value = os.getenv(var_name)
        if value:
            logger.info(f"✓ {var_name}: Found ({len(value)} chars)")
        else:
            logger.warning(f"✗ {var_name}: Not found")

def main():
    """Main setup function."""
    try:
        logger.info("Starting database setup...")

        # CHANGE: Print environment variables for debugging
        print_environment_variables()

        # Create tables
        create_tables()

        # Insert sample data
        insert_sample_hospital_data()
        insert_sample_appointments()

        # Verify setup
        if verify_setup():
            logger.info("Database setup completed successfully!")
        else:
            logger.error("Database setup verification failed!")

    except Exception as e:
        logger.error(f"Database setup failed: {e}")
        raise

if __name__ == "__main__":
    main()
