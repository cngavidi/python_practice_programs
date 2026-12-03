from typing import Dict, Any
import json

import mysql.connector

from mysql_connection import get_mysql_conn
from pdf_assignment import read_config


def create_tables():
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        # Create appointments table
        cursor.execute(read_config.get_config_value("mysql", "create_appointments_table"))

        # Create chat history table
        cursor.execute(read_config.get_config_value("mysql", "create_chat_history_table"))

        # Create hospital data table
        cursor.execute(read_config.get_config_value("mysql", "create_hospital_data_table"))

        conn.commit()
        return {"success": True, "message": "All tables created successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

def create_appointment(appointment_data: Dict[str, Any]) -> Dict[str, Any]:
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        patient_name = appointment_data.get("username") or appointment_data.get("patient_name")
        doctor_name = appointment_data.get("doctor") or appointment_data.get("doctor_name")
        specialty = appointment_data.get("specialty", "")
        appointment_time = appointment_data.get("appointment_time", "")
        appointment_date = appointment_data.get("appointment_date", "")
        requested_time = appointment_data.get("requested_time", "")
        requested_date = appointment_data.get("requested_date", "")
        duration = appointment_data.get("duration", "30 minutes")
        status = appointment_data.get("status", "confirmed")

        x = cursor.execute(
            read_config.get_config_value("mysql", "insert_appointment_complete"),
            (patient_name, doctor_name, specialty, appointment_time, appointment_date,
             requested_time, requested_date, duration, status)
        )
        conn.commit()
        appointment_id = cursor.lastrowid
        print(f"Appointment created successfully, {appointment_id}")
        return {"success": True, "id": appointment_id, "message": "Appointment created successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


def create_chat_message(user: str, role: str, content: str) -> Dict[str, Any]:
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "insert_chat_message"),
            (user, role, content)
        )
        conn.commit()
        message_id = cursor.lastrowid
        return {"success": True, "id": message_id, "message": "Chat message created successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

def create_or_update_hospital_data(data: Dict) -> Dict[str, Any]:
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        data_str = json.dumps(data) if isinstance(data, dict) else str(data)
        cursor.execute(
            read_config.get_config_value("mysql", "insert_or_update_hospital_data"),
            (data_str,)
        )
        conn.commit()
        return {"success": True, "message": "Hospital data updated successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

if __name__ == "__main__":
    import sys
    import os
    sys.path.append(os.path.dirname(os.path.dirname(__file__)))

    from chat.openai_webhost import load_json_file

    #create_tables()

    HOSPITAL_FILE = "../config/hospital_data.json"
    hospital_data = load_json_file(HOSPITAL_FILE, {})
    print(f"Hospital Data Inserted: {create_or_update_hospital_data(hospital_data)}")
