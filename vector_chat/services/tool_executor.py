import json
import logging
import os
from typing import Dict, Any, List

from services.vector_store_service import VectorStoreService


class ToolExecutor:
    """Handles tool execution for the chat service."""

    def __init__(self, vector_service: VectorStoreService):
        self.vector_service = vector_service
        self.logger = logging.getLogger(__name__)

        # Load tool definitions from JSON file
        self.tool_definitions = self._load_tool_definitions()

    def _load_tool_definitions(self) -> Dict[str, Any]:
        """Load tool definitions from JSON file."""
        try:
            config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'tool_definitions.json')
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            self.logger.error(f"Failed to load tool definitions: {e}")
            return {"tools": []}

    def execute_tool(self, tool_name: str, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool based on name and arguments."""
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
            self.logger.error(f"Tool execution failed for {tool_name}: {e}")
            return {"error": f"Tool execution failed: {str(e)}"}

    def _execute_search_knowledge(self, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute knowledge search tool."""
        query = tool_args.get("query", "")
        top_k = int(tool_args.get("top_k", 5) or 5)
        results = self.vector_service.search(query, top_k=top_k, collection_name="hospital_knowledge")
        return {"results": results}

    def _execute_book_appointment(self, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute appointment booking tool with enhanced data extraction."""
        # CHANGE: Extract comprehensive appointment data with better field mapping
        appointment_data = {
            "patient_name": str(tool_args.get("patient_name", "")),
            "doctor_name": str(tool_args.get("doctor_name", "")),
            "specialty": str(tool_args.get("specialty", "")),
            # CHANGE: Handle multiple time field variations
            "appointment_time": str(tool_args.get("appointment_time") or tool_args.get("time") or tool_args.get("slot", "")),
            "appointment_date": str(tool_args.get("appointment_date") or tool_args.get("date", "")),
            "requested_time": str(tool_args.get("requested_time", "")),
            "requested_date": str(tool_args.get("requested_date", "")),
            "duration": str(tool_args.get("duration", "30 minutes")),
            "status": str(tool_args.get("status", "confirmed")),
            # CHANGE: Extract patient details if available
            "patient_age": str(tool_args.get("patient_age") or tool_args.get("age", "")),
        }

        # CHANGE: Validate required fields with better error messages
        if not appointment_data["patient_name"] or not appointment_data["doctor_name"]:
            return {"status": "error", "message": "Patient name and doctor name are required"}

        # CHANGE: Validate time information
        if not appointment_data["appointment_time"] and not appointment_data["requested_time"]:
            return {"status": "error", "message": "Appointment time is required"}

        # CHANGE: Ensure duration is valid
        if appointment_data["duration"] != "30 minutes":
            appointment_data["duration"] = "30 minutes"

        result = self.vector_service.create_appointment(appointment_data)
        if result.get("success"):
            return {
                "status": "success",
                "appointment": appointment_data,
                "appointment_id": result.get("id"),
                "message": "Appointment booked successfully"
            }
        else:
            return {"status": "error", "message": result.get("error", "Unknown error")}

    def _execute_cancel_appointment(self, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute appointment cancellation tool with role-based authorization."""
        appointment_id = str(tool_args.get("appointment_id", ""))
        user_role = str(tool_args.get("user_role", ""))
        requesting_user = str(tool_args.get("requesting_user", ""))
        reason = str(tool_args.get("reason", ""))

        if not appointment_id or not user_role or not requesting_user:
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
            return {"status": "error", "message": result.get("error", "Failed to cancel appointment")}

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Get tool definitions for OpenAI API."""
        return self.tool_definitions.get("tools", [])
