from typing import Dict, Any

import mysql.connector

from mysql_connection import get_mysql_conn
from pdf_assignment import read_config


def update_appointment(appointment_id: int, patient_name: str, doctor_name: str, slot: str) -> Dict[str, Any]:
    """Update an appointment by ID"""
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "update_appointment_by_id"),
            (patient_name, doctor_name, slot, appointment_id)
        )
        conn.commit()

        if cursor.rowcount == 0:
            return {"success": False, "error": "Appointment not found"}

        return {"success": True, "message": f"Appointment {appointment_id} updated successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


def update_hospital_data(data: str) -> Dict[str, Any]:
    """Update hospital data"""
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "insert_or_update_hospital_data"),
            (data,)
        )
        conn.commit()
        return {"success": True, "message": "Hospital data updated successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()
