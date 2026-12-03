import json
import logging
import os
from contextlib import contextmanager
from typing import Dict, Any

import mysql.connector
from dotenv import load_dotenv

from config import config_manager
from models import ChatMessage, Appointment

# CHANGE: Load environment variables from chat.env
load_dotenv('chat.env')


class DatabaseError(Exception):
    """Custom exception for database operations."""
    pass


class DatabaseConnection:
    """Database connection manager with connection pooling."""

    def __init__(self):
        self.config = config_manager.get_config().database
        self.logger = logging.getLogger(__name__)

    @contextmanager
    def get_connection(self):
        """Context manager for database connections."""
        conn = None
        try:
            conn = mysql.connector.connect(
                host=self.config.host,
                user=self.config.user,
                password=self.config.password,
                database=self.config.database,
                port=self.config.port,
                autocommit=False
            )
            yield conn
        except mysql.connector.Error as e:
            self.logger.error(f"Database connection error: {e}")
            if conn:
                conn.rollback()
            raise DatabaseError(f"Database connection failed: {e}")
        finally:
            if conn:
                conn.close()


class ChatRepository:
    """Repository for chat message operations."""

    def __init__(self, db_connection: DatabaseConnection):
        self.db = db_connection
        self.logger = logging.getLogger(__name__)

    def create_message(self, message: ChatMessage) -> Dict[str, Any]:
        """Create a new chat message."""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                # CHANGE: Use environment variable for SQL query
                sql_query = os.getenv("SQL_INSERT_CHAT_MESSAGE")
                cursor.execute(sql_query, (message.user, message.role, message.content))
                conn.commit()
                message_id = cursor.lastrowid
                cursor.close()

                self.logger.info(f"Chat message created with ID: {message_id}")
                return {"success": True, "id": message_id, "message": "Chat message created successfully"}

        except Exception as e:
            self.logger.error(f"Failed to create chat message: {e}")
            raise DatabaseError(f"Failed to create chat message: {e}")

    def get_last_n_messages(self, user: str, n: int = 5) -> Dict[str, Any]:
        """Get last N chat messages for a user."""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # CHANGE: Use environment variable for SQL query
                sql_query = os.getenv("SQL_SELECT_CHAT_HISTORY_BY_USER")
                cursor.execute(sql_query, (user, n))
                messages = cursor.fetchall()
                cursor.close()

                # Reverse to get chronological order
                messages = list(reversed(messages))
                return {"success": True, "data": messages}

        except Exception as e:
            self.logger.error(f"Failed to get chat messages: {e}")
            raise DatabaseError(f"Failed to get chat messages: {e}")


class AppointmentRepository:
    """Repository for appointment operations."""

    def __init__(self, db_connection: DatabaseConnection):
        self.db = db_connection
        self.logger = logging.getLogger(__name__)

    def create_appointment(self, appointment: Appointment) -> Dict[str, Any]:
        """Create a new appointment."""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                # CHANGE: Use environment variable for SQL query
                sql_query = os.getenv("SQL_INSERT_APPOINTMENT")
                cursor.execute(
                    sql_query,
                    (appointment.patient_name, appointment.doctor_name, appointment.specialty,
                     appointment.appointment_time, appointment.appointment_date,
                     appointment.requested_time, appointment.requested_date,
                     appointment.duration, appointment.status)
                )
                conn.commit()
                appointment_id = cursor.lastrowid
                cursor.close()

                self.logger.info(f"Appointment created with ID: {appointment_id}")
                return {"success": True, "id": appointment_id, "message": "Appointment created successfully"}

        except Exception as e:
            self.logger.error(f"Failed to create appointment: {e}")
            raise DatabaseError(f"Failed to create appointment: {e}")

    def get_all_appointments(self) -> Dict[str, Any]:
        """Get all appointments."""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # CHANGE: Use environment variable for SQL query
                sql_query = os.getenv("SQL_SELECT_ALL_APPOINTMENTS")
                cursor.execute(sql_query)
                appointments = cursor.fetchall()
                cursor.close()

                return {"success": True, "data": appointments}

        except Exception as e:
            self.logger.error(f"Failed to get appointments: {e}")
            raise DatabaseError(f"Failed to get appointments: {e}")


class HospitalDataRepository:
    """Repository for hospital data operations."""

    def __init__(self, db_connection: DatabaseConnection):
        self.db = db_connection
        self.logger = logging.getLogger(__name__)

    def get_hospital_data(self) -> Dict[str, Any]:
        """Get hospital data."""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # CHANGE: Use environment variable for SQL query
                sql_query = os.getenv("SQL_SELECT_HOSPITAL_DATA")
                cursor.execute(sql_query)
                row = cursor.fetchone()
                cursor.close()

                # CHANGE: Fix type error by using json.loads instead of eval
                if row is None:
                    data = {}
                else:
                    try:
                        # Handle both string and already parsed data
                        raw_data = row["data"]
                        if isinstance(raw_data, str):
                            data = json.loads(raw_data)
                        elif isinstance(raw_data, dict):
                            data = raw_data
                        else:
                            # Fallback for other types
                            data = json.loads(str(raw_data))
                    except (json.JSONDecodeError, TypeError) as e:
                        self.logger.warning(f"Failed to parse hospital data as JSON: {e}")
                        # Fallback to eval for backward compatibility
                        try:
                            data = eval(str(row["data"]))
                        except Exception as eval_error:
                            self.logger.error(f"Failed to parse hospital data: {eval_error}")
                            data = {}

                return {"success": True, "data": data}

        except Exception as e:
            self.logger.error(f"Failed to get hospital data: {e}")
            raise DatabaseError(f"Failed to get hospital data: {e}")

    def create_or_update_hospital_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Create or update hospital data."""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()

                # CHANGE: Convert data to JSON string for storage
                data_json = json.dumps(data) if isinstance(data, dict) else str(data)

                # Check if data exists
                cursor.execute("SELECT COUNT(*) FROM hospital_data")
                count = cursor.fetchone()[0]

                if count == 0:
                    # CHANGE: Use environment variable for insert query
                    sql_query = os.getenv("SQL_INSERT_HOSPITAL_DATA")
                    cursor.execute(sql_query, (data_json,))
                else:
                    # CHANGE: Use environment variable for update query
                    sql_query = os.getenv("SQL_UPDATE_HOSPITAL_DATA")
                    cursor.execute(sql_query, (data_json,))

                conn.commit()
                cursor.close()

                return {"success": True, "message": "Hospital data updated successfully"}

        except Exception as e:
            self.logger.error(f"Failed to update hospital data: {e}")
            raise DatabaseError(f"Failed to update hospital data: {e}")
