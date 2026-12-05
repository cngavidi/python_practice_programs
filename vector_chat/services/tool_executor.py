import json
import logging
import os
import re
import threading
from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Optional

from services.vector_store_service import VectorStoreService


class ToolExecutor:
    """Handles tool execution for the chat service."""

    def __init__(self, vector_service: VectorStoreService, hospital_data: Optional[Dict[str, Any]] = None):
        self.vector_service = vector_service
        self.hospital_data = hospital_data or {}
        self.logger = logging.getLogger(__name__)
        self._booking_lock = threading.Lock()

        # Load tool definitions from JSON file
        self.tool_definitions = self._load_tool_definitions()

    def _load_tool_definitions(self) -> Dict[str, Any]:
        """Load tool definitions from JSON file."""
        try:
            config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'tool_definitions.json')
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            self.logger.error("Failed to load tool definitions", extra={"error_type": type(e).__name__})
            return {"tools": []}

    def execute_tool(
        self, tool_name: str, tool_args: Dict[str, Any], allow_mutation: bool = False
    ) -> Dict[str, Any]:
        """Execute a tool based on name and arguments."""
        if not isinstance(tool_args, dict):
            return {"status": "error", "message": "Tool arguments must be a JSON object"}

        if tool_name in {"book_appointment", "cancel_appointment"} and not allow_mutation:
            return {"status": "error", "message": "An explicit action request is required"}

        try:
            if tool_name == "search_knowledge":
                return self._execute_search_knowledge(tool_args)
            elif tool_name == "book_appointment":
                return self._execute_book_appointment(tool_args)
            elif tool_name == "cancel_appointment":
                return self._execute_cancel_appointment(tool_args)
            else:
                return {"error": f"Unknown tool: {tool_name}"}

        except Exception as e:
            self.logger.error("Tool execution failed", extra={"error_type": type(e).__name__})
            return {"status": "error", "message": "Tool execution failed"}

    def _execute_search_knowledge(self, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute knowledge search tool."""
        if set(tool_args) - {"query", "top_k"}:
            return {"status": "error", "message": "Unsupported search fields"}
        query = tool_args.get("query", "")
        top_k = tool_args.get("top_k", 5)
        if not isinstance(query, str) or not query.strip() or len(query) > 1000:
            return {"status": "error", "message": "Search query is invalid"}
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 20:
            return {"status": "error", "message": "Search result limit is invalid"}
        results = self.vector_service.search(query, top_k=top_k, collection_name="hospital_knowledge")
        safe_types = {
            "doctor", "validation_rule", "process_rule", "formatting_rule", "hospital_info"
        }
        safe_results = []
        for result in results:
            metadata = result.get("metadata") if isinstance(result, dict) else None
            text = result.get("text") if isinstance(result, dict) else None
            if isinstance(metadata, dict) and metadata.get("type") in safe_types and isinstance(text, str):
                safe_results.append({"type": metadata.get("type"), "text": text[:2000]})
        return {"results": safe_results}

    def _execute_book_appointment(self, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute appointment booking tool with enhanced data extraction."""
        allowed_fields = {
            "patient_name", "doctor_name", "specialty", "appointment_time", "time", "slot",
            "appointment_date", "date", "requested_time", "requested_date"
        }
        if set(tool_args) - allowed_fields:
            return {"status": "error", "message": "Unsupported appointment fields"}

        string_fields = allowed_fields
        if any(
            key in tool_args and (not isinstance(tool_args[key], str) or len(tool_args[key]) > 200)
            for key in string_fields
        ):
            return {"status": "error", "message": "Appointment fields must be short text values"}

        appointment_data = {
            "patient_name": tool_args.get("patient_name", "").strip(),
            "doctor_name": tool_args.get("doctor_name", "").strip(),
            "specialty": tool_args.get("specialty", "").strip(),
            "appointment_time": (tool_args.get("appointment_time") or tool_args.get("time") or tool_args.get("slot", "")).strip(),
            "appointment_date": (tool_args.get("appointment_date") or tool_args.get("date", "")).strip(),
            "requested_time": tool_args.get("requested_time", "").strip(),
            "requested_date": tool_args.get("requested_date", "").strip(),
            "duration": "30 minutes",
            "status": "confirmed",
        }

        if not appointment_data["patient_name"] or not appointment_data["doctor_name"]:
            return {"status": "error", "message": "Patient name and doctor name are required"}

        doctor = next(
            (
                candidate for candidate in self.hospital_data.get("doctors", [])
                if isinstance(candidate, dict)
                and candidate.get("name", "").strip().casefold() == appointment_data["doctor_name"].casefold()
            ),
            None,
        )
        if not doctor:
            return {"status": "error", "message": "Doctor is not available"}
        if appointment_data["specialty"] and appointment_data["specialty"].casefold() != str(doctor.get("specialty", "")).casefold():
            return {"status": "error", "message": "Doctor specialty does not match"}
        appointment_data["specialty"] = str(doctor.get("specialty", ""))

        appointment_data["appointment_time"] = appointment_data["appointment_time"] or appointment_data["requested_time"]
        appointment_data["appointment_date"] = appointment_data["appointment_date"] or appointment_data["requested_date"]
        if not appointment_data["appointment_time"] or not appointment_data["appointment_date"]:
            return {"status": "error", "message": "Appointment date and time are required"}

        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", appointment_data["appointment_time"]):
            return {"status": "error", "message": "Appointment time must use HH:MM format"}
        if datetime.strptime(appointment_data["appointment_time"], "%H:%M").minute not in {0, 30}:
            return {"status": "error", "message": "Appointment time must align to a 30-minute slot"}
        appointment_start = datetime.strptime(appointment_data["appointment_time"], "%H:%M")
        appointment_end = appointment_start + timedelta(minutes=30)
        break_periods = (("07:00", "08:00"), ("13:00", "14:00"), ("20:00", "21:00"))
        for break_start, break_end in break_periods:
            start = datetime.strptime(break_start, "%H:%M")
            end = datetime.strptime(break_end, "%H:%M")
            if appointment_start < end and appointment_end > start:
                return {"status": "error", "message": "Doctor is unavailable during this break"}
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", appointment_data["appointment_date"]):
            return {"status": "error", "message": "Appointment date must use YYYY-MM-DD format"}
        try:
            appointment_date = date.fromisoformat(appointment_data["appointment_date"])
        except ValueError:
            return {"status": "error", "message": "Appointment date must use YYYY-MM-DD format"}
        today = date.today()
        if not today <= appointment_date <= today + timedelta(days=30):
            return {"status": "error", "message": "Appointment date must be within the next 30 days"}
        if appointment_date == today and appointment_start.time() <= datetime.now().time():
            return {"status": "error", "message": "Appointment time must be in the future"}

        available_slots = doctor.get("slots", [])
        if not isinstance(available_slots, list):
            return {"status": "error", "message": "Doctor availability is invalid"}
        if appointment_data["appointment_time"] not in available_slots:
            return {"status": "error", "message": "Requested doctor slot is unavailable"}

        appointment_data["requested_time"] = appointment_data["appointment_time"]
        appointment_data["requested_date"] = appointment_data["appointment_date"]

        # Serialize check-and-create within this process to reduce double-booking races.
        with self._booking_lock:
            existing_result = self.vector_service.get_all_appointments()
            if not existing_result.get("success"):
                return {"status": "error", "message": "Unable to verify appointment availability"}
            for existing in existing_result.get("data", []):
                if not isinstance(existing, dict) or str(existing.get("status", "")).casefold() == "cancelled":
                    continue
                existing_time = existing.get("appointment_time") or existing.get("requested_time")
                existing_date = existing.get("appointment_date") or existing.get("requested_date")
                if (
                    str(existing.get("doctor_name", "")).strip().casefold()
                    == appointment_data["doctor_name"].casefold()
                    and existing_date == appointment_data["appointment_date"]
                    and existing_time == appointment_data["appointment_time"]
                ):
                    return {"status": "error", "message": "Requested appointment slot is already occupied"}

            result = self.vector_service.create_appointment(appointment_data)
        if result.get("success"):
            return {
                "status": "success",
                "appointment": appointment_data,
                "appointment_id": result.get("id"),
                "message": "Appointment booked successfully"
            }
        else:
            return {"status": "error", "message": "Unable to create appointment"}

    def _execute_cancel_appointment(self, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute appointment cancellation tool with role-based authorization."""
        allowed_fields = {"appointment_id", "user_role", "requesting_user", "reason"}
        if set(tool_args) - allowed_fields:
            return {"status": "error", "message": "Unsupported cancellation fields"}

        if any(not isinstance(tool_args.get(key, ""), str) for key in allowed_fields):
            return {"status": "error", "message": "Cancellation fields must be text values"}

        appointment_id = tool_args.get("appointment_id", "").strip()
        user_role = tool_args.get("user_role", "").strip()
        requesting_user = tool_args.get("requesting_user", "").strip()
        reason = tool_args.get("reason", "").strip()

        if (
            not appointment_id or len(appointment_id) > 128
            or not user_role or len(user_role) > 32
            or not requesting_user or len(requesting_user) > 200
            or len(reason) > 500
        ):
            return {"status": "error", "message": "Missing required fields for cancellation"}

        # Validate user role according to hospital_data.json access control
        valid_roles = ["user", "doctor", "employee", "admin", "system"]
        if user_role not in valid_roles:
            return {"status": "error", "message": "Invalid user role"}

        result = self.vector_service.cancel_appointment(
            appointment_id=appointment_id,
            user_role=user_role,
            requesting_user=requesting_user,
            reason=reason
        )

        if result.get("success"):
            return {
                "status": "success",
                "message": result.get("message", "Appointment cancelled successfully"),
                "appointment_id": appointment_id,
                "cancelled_by": requesting_user,
                "cancelled_at": result.get("cancelled_at")
            }
        else:
            return {"status": "error", "message": "Unable to cancel appointment"}

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Get tool definitions for OpenAI API."""
        return self.tool_definitions.get("tools", [])
