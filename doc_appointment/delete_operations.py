from typing import Dict, Any

import mysql.connector

from mysql_connection import get_mysql_conn
from pdf_assignment import read_config


def delete_appointment_by_id(appointment_id: int) -> Dict[str, Any]:
    """Delete an appointment by ID"""
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "delete_appointment_by_id"),
            (appointment_id,)
        )
        conn.commit()

        if cursor.rowcount == 0:
            return {"success": False, "error": "Appointment not found"}

        return {"success": True, "message": f"Appointment {appointment_id} deleted successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


def delete_all_appointments() -> Dict[str, Any]:
    """Delete all appointments"""
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute(read_config.get_config_value("mysql", "delete_all_appointments"))
        conn.commit()
        return {"success": True, "message": "All appointments deleted successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


def delete_chat_history_by_user(user: str) -> Dict[str, Any]:
    """Delete chat history for a specific user"""
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "delete_chat_by_user"),
            (user,)
        )
        conn.commit()

        if cursor.rowcount == 0:
            return {"success": False, "error": "No chat history found for user"}

        return {"success": True, "message": f"Chat history for user '{user}' deleted successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


def delete_all_chat_history() -> Dict[str, Any]:
    """Delete all chat history"""
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute(read_config.get_config_value("mysql", "delete_all_chat_history"))
        conn.commit()
        return {"success": True, "message": "All chat history deleted successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


def delete_all_hospital_data() -> Dict[str, Any]:
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute(read_config.get_config_value("mysql", "delete_all_hospital_data"))
        conn.commit()
        return {"success": True, "message": "All hospital Data deleted successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


def drop_appointments_table() -> Dict[str, Any]:
    conn = get_mysql_conn()
    cursor = conn.cursor()

    try:
        cursor.execute("DROP TABLE IF EXISTS appointments")
        conn.commit()
        return {"success": True, "message": "Appointments table dropped successfully"}

    except mysql.connector.Error as e:
        conn.rollback()
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    print(f"Hospital Data deleted: {delete_all_hospital_data()}")
    #print(f"All Appointments deleted: {delete_all_appointments()}")
    print(f"Chat History deleted: {delete_all_chat_history()}")
