import re
from typing import Dict, Any
import mysql.connector
from mysql_connection import get_mysql_conn
from pdf_assignment import read_config

def desc_table(table_name: str) -> Dict[str, Any]:
    """Get table description/schema"""
    conn = get_mysql_conn()
    cursor = conn.cursor(dictionary=True)

    try:
        # CHANGE: Add input validation to prevent SQL injection
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', table_name):
            return {"success": False, "error": "Invalid table name format"}

        # CHANGE: Use safe string formatting since MySQL doesn't support parameterized table names
        #  cannot be parameterized in MySQL, so we validate input instead
        cursor.execute(f"DESC {table_name}")
        table_description = cursor.fetchall()
        return {"success": True, "data": table_description}

    except mysql.connector.Error as e:
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

def get_all_appointments() -> Dict[str, Any]:
    """Get all appointments"""
    conn = get_mysql_conn()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(read_config.get_config_value("mysql", "select_all_appointments"))
        appointments = cursor.fetchall()
        return {"success": True, "data": appointments}

    except mysql.connector.Error as e:
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

def get_appointments_by_patient(patient_name: str) -> Dict[str, Any]:
    """Get appointments by patient name"""
    conn = get_mysql_conn()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "select_appointments_by_patient"),
            (patient_name,)
        )
        appointments = cursor.fetchall()
        return {"success": True, "data": appointments}

    except mysql.connector.Error as e:
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

def get_appointments_by_doctor(doctor_name: str) -> Dict[str, Any]:
    """Get appointments by doctor name"""
    conn = get_mysql_conn()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "select_appointments_by_doctor"),
            (doctor_name,)
        )
        appointments = cursor.fetchall()
        return {"success": True, "data": appointments}

    except mysql.connector.Error as e:
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

def get_chat_history_by_user(user: str) -> Dict[str, Any]:
    """Get chat history by user"""
    conn = get_mysql_conn()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "select_chat_by_user"),
            (user,)
        )
        chat_history = cursor.fetchall()
        return {"success": True, "data": chat_history}

    except mysql.connector.Error as e:
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

def get_last_n_chat_messages(user: str, n: int = 5) -> Dict[str, Any]:
    """Get last N chat messages for a user"""
    conn = get_mysql_conn()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            read_config.get_config_value("mysql", "select_last_n_chat"),
            (user, n)
        )
        messages = cursor.fetchall()
        # Reverse to get chronological order
        messages = list(reversed(messages))
        return {"success": True, "data": messages}

    except mysql.connector.Error as e:
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()

def get_hospital_data() -> Dict[str, Any]:
    """Get hospital data"""
    conn = get_mysql_conn()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(read_config.get_config_value("mysql", "select_hospital_data"))
        row = cursor.fetchone()
        data = {} if row is None else eval(row["data"])
        return {"success": True, "data": data}

    except mysql.connector.Error as e:
        return {"success": False, "error": str(e)}

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    #print(f"Hospital Data: {get_hospital_data()}")
    #print(f"All Appointments: {get_all_appointments()}")
    #print(f"Chat History: {get_chat_history_by_user(user='john_doe')}")
    print(f"Table Description: {desc_table('appointments')}")
