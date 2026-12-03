import json
import logging
import re
from typing import Dict, Any, List, Union

from openai import OpenAI
from openai.types.chat import (
    ChatCompletionSystemMessageParam,
    ChatCompletionUserMessageParam,
    ChatCompletionAssistantMessageParam,
    ChatCompletionToolMessageParam,
    ChatCompletion
)
from openai.types.chat.chat_completion_tool_param import ChatCompletionToolParam

from config import config_manager
from database import DatabaseConnection, ChatRepository, AppointmentRepository, HospitalDataRepository
from models import ChatMessage, Appointment
from vector_service import VectorStoreService


class ChatServiceError(Exception):
    """Custom exception for chat service operations."""
    pass


class ToolExecutor:
    """Handles tool execution for the chat service."""

    def __init__(self, vector_service: VectorStoreService, appointment_repo: AppointmentRepository):
        self.vector_service = vector_service
        self.appointment_repo = appointment_repo
        self.logger = logging.getLogger(__name__)

    def execute_tool(self, tool_name: str, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool based on name and arguments."""
        try:
            if tool_name == "search_knowledge":
                query = tool_args.get("query", "")
                top_k = int(tool_args.get("top_k", 5) or 5)
                results = self.vector_service.search(query, top_k=top_k)
                return {"results": results}

            elif tool_name == "book_appointment":
                appointment = Appointment(
                    id=None,
                    patient_name=str(tool_args.get("patient_name", "")),
                    doctor_name=str(tool_args.get("doctor_name", "")),
                    specialty=str(tool_args.get("specialty", "")),
                    appointment_time=str(tool_args.get("appointment_time", "")),
                    appointment_date=str(tool_args.get("appointment_date", "")),
                    requested_time=str(tool_args.get("requested_time", "")),
                    requested_date=str(tool_args.get("requested_date", "")),
                    duration=str(tool_args.get("duration", "30 minutes")),
                    status=str(tool_args.get("status", "confirmed"))
                )

                result = self.appointment_repo.create_appointment(appointment)
                if result.get("success"):
                    return {"status": "success", "appointment": appointment.__dict__}
                else:
                    return {"status": "error", "message": result.get("error", "Unknown error")}

            else:
                return {"error": f"Unknown tool: {tool_name}"}

        except Exception as e:
            self.logger.error(f"Tool execution failed for {tool_name}: {e}")
            return {"error": f"Tool execution failed: {str(e)}"}


class ChatService:
    """Main chat service handling conversation logic."""

    def __init__(self):
        self.config = config_manager.get_config()
        self.logger = logging.getLogger(__name__)

        # Initialize dependencies
        self.openai_client = OpenAI(api_key=self.config.openai.api_key)
        self.db_connection = DatabaseConnection()

        # Initialize repositories
        self.chat_repo = ChatRepository(self.db_connection)
        self.appointment_repo = AppointmentRepository(self.db_connection)
        self.hospital_repo = HospitalDataRepository(self.db_connection)

        # Initialize services
        self.vector_service = VectorStoreService(self.openai_client)
        self.tool_executor = ToolExecutor(self.vector_service, self.appointment_repo)

        # Load and cache hospital data
        self._hospital_data_cache = self._load_hospital_data()

    def _load_hospital_data(self) -> Dict[str, Any]:
        """Load and cache hospital data."""
        try:
            result = self.hospital_repo.get_hospital_data()
            hospital_data = result.get("data", {}) if result.get("success") else {}

            # Index data in vector store
            self.vector_service.index_hospital_data(hospital_data)

            self.logger.info("Hospital data loaded and cached successfully")
            return hospital_data

        except Exception as e:
            self.logger.error(f"Failed to load hospital data: {e}")
            return {}

    def refresh_hospital_data(self) -> Dict[str, Any]:
        """Refresh hospital data cache."""
        self._hospital_data_cache = self._load_hospital_data()
        return self._hospital_data_cache

    @staticmethod
    def _clean_json_string(text: str) -> str:
        """Clean JSON response from LLM."""
        text = re.sub(r"^```json\n?", "", text or "")
        text = re.sub(r"^```", "", text)
        text = re.sub(r"```$", "", text)
        return text.strip()

    @staticmethod
    def _validate_request(data: Dict[str, Any]) -> tuple[str, int]:
        """Validate incoming chat request."""
        user = data.get("user")
        prompt = data.get("prompt")
        appointment = data.get("appointment")

        if not user or not isinstance(user, str) or not user.strip():
            return "User is required", 400

        if not prompt:
            return "Prompt is required", 400

        if appointment:
            required_fields = ("patient_name", "doctor_name", "slot")
            if not all(k in appointment for k in required_fields):
                return f"Appointment must have {', '.join(required_fields)}", 400

        return "", 200

    @staticmethod
    def _get_tool_definitions() -> List[ChatCompletionToolParam]:
        """Get OpenAI tool definitions."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "search_knowledge",
                    "description": "Semantic search over hospital data and policies.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"},
                            "top_k": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5}
                        },
                        "required": ["query"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "book_appointment",
                    "description": "Create an appointment after explicit user confirmation.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "patient_name": {"type": "string"},
                            "doctor_name": {"type": "string"},
                            "slot": {"type": "string"}
                        },
                        "required": ["patient_name", "doctor_name", "slot"]
                    }
                }
            }
        ]

    # CHANGE: Add response validation method
    def _validate_and_fix_json_response(self, response_text: str) -> str:
        """Validate and attempt to fix incomplete JSON responses."""
        try:
            # Try to parse as-is first
            json.loads(response_text)
            return response_text
        except json.JSONDecodeError as e:
            self.logger.warning(f"Invalid JSON detected: {e}")

            # CHANGE: Attempt to fix common JSON truncation issues
            if response_text.strip().endswith(','):
                # Remove trailing comma
                response_text = response_text.strip()[:-1]

            # CHANGE: Try to close incomplete JSON structures
            open_braces = response_text.count('{') - response_text.count('}')
            open_brackets = response_text.count('[') - response_text.count(']')

            # Add missing closing braces/brackets
            response_text += '}' * open_braces
            response_text += ']' * open_brackets

            try:
                json.loads(response_text)
                self.logger.info("Successfully fixed incomplete JSON")
                return response_text
            except json.JSONDecodeError:
                # CHANGE: Return a fallback valid JSON response
                self.logger.error("Could not fix JSON, returning fallback response")
                return json.dumps({
                    "data": {
                        "result": {
                            "text": "I apologize, but I encountered an issue processing your request. Please try again.",
                            "appointment": None,
                            "sources": []
                        }
                    }
                })

    def process_chat(self, data: Dict[str, Any]) -> tuple[Dict[str, Any], int]:
        """Process chat request and return response."""
        try:
            # Validate request
            error_msg, status_code = self._validate_request(data)
            if status_code != 200:
                return {"error": error_msg}, status_code

            # Extract request parameters
            prompt = data.get("prompt", "")
            user = data.get("user")
            role = data.get("role", "user")
            temperature = data.get("temperature", self.config.openai.temperature)
            # CHANGE: Increase max_tokens to prevent truncation
            max_tokens = data.get("max_tokens", max(500, self.config.openai.max_tokens))

            if user is None:
                return {"error": "User is required"}, 400
            user = str(user)

            self.logger.info(f"Processing chat for user: {user}, prompt length: {len(prompt)}")

            # Save user message
            user_message = ChatMessage(id=None, user=user, role=role, content=prompt)
            self.chat_repo.create_message(user_message)

            # Get context data
            appointments_result = self.appointment_repo.get_all_appointments()
            appointments = appointments_result.get("data", []) if appointments_result.get("success") else []

            history_result = self.chat_repo.get_last_n_messages(user, 10)
            chat_history = history_result.get("data", []) if history_result.get("success") else []

            # Format chat history with proper message types
            formatted_history: List[Union[
                ChatCompletionSystemMessageParam, ChatCompletionUserMessageParam, ChatCompletionAssistantMessageParam]] = []
            for msg in chat_history:
                if isinstance(msg, dict) and msg.get("content"):
                    msg_role = msg.get("role", "user")
                    msg_content = str(msg.get("content", ""))

                    if msg_role == "system":
                        formatted_history.append(ChatCompletionSystemMessageParam(role="system", content=msg_content))
                    elif msg_role == "assistant":
                        formatted_history.append(
                            ChatCompletionAssistantMessageParam(role="assistant", content=msg_content))
                    else:
                        formatted_history.append(ChatCompletionUserMessageParam(role="user", content=msg_content))

            # Get relevant context from vector store
            retrieved_docs = self.vector_service.search(prompt, top_k=5)
            retrieved_summary = [
                {"text": doc.get("text"), "metadata": doc.get("metadata")}
                for doc in retrieved_docs
            ]

            # Build messages with proper OpenAI message types
            system_message = ChatCompletionSystemMessageParam(
                role="system",
                content=(
                    'You are a hospital scheduling assistant. '
                    'Always respond as compact JSON with schema: '
                    '{"data":{"result":{"text":string,"appointment":object|null,"sources":array}}}. '
                    'Prefer retrieved context; if data is not available, say so. '
                    'Use available tools when appropriate. '
                    'IMPORTANT: Always provide complete, valid JSON responses. Do not truncate.'
                )
            )

            user_content = (
                f"User: {user}\n\n"
                f"content: {prompt}\n\n"
                f"Appointments: {appointments}\n\n"
                f"Retrieved Context: {retrieved_summary}\n\n"
                f"Hospital Data: {self._hospital_data_cache}"
            )

            current_user_message = ChatCompletionUserMessageParam(role="user", content=user_content)

            messages: List[Union[
                ChatCompletionSystemMessageParam, ChatCompletionUserMessageParam, ChatCompletionAssistantMessageParam, ChatCompletionToolMessageParam]] = [system_message] + formatted_history + [
                current_user_message]

            # Get OpenAI response with tools
            tools = self._get_tool_definitions()
            response = self.openai_client.chat.completions.create(
                model=self.config.openai.model,
                messages=messages,
                temperature=temperature,
                max_completion_tokens=max_tokens,
                tools=tools,
                tool_choice="auto"
            )

            if not isinstance(response, ChatCompletion):
                return {"error": "Unexpected streaming response"}, 500

            if not response.choices:
                return {"error": "No response choices available"}, 500

            message = response.choices[0].message

            # Handle tool calls
            tool_turns = 0
            while message.tool_calls and tool_turns < 2:
                # Filter to only function tool calls
                function_tool_calls = [
                    tc for tc in message.tool_calls
                    if hasattr(tc, 'function') and tc.function is not None
                ]

                # Add assistant message with tool calls
                tool_calls_payload = []
                for tc in function_tool_calls:
                    tool_calls_payload.append({
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments
                        }
                    })

                assistant_message_with_tools = ChatCompletionAssistantMessageParam(
                    role="assistant",
                    content=message.content or "",
                    tool_calls=tool_calls_payload
                )
                messages.append(assistant_message_with_tools)

                # Execute tools and add results
                for call in function_tool_calls:
                    tool_name = call.function.name
                    try:
                        tool_args = json.loads(call.function.arguments or "{}")
                    except json.JSONDecodeError:
                        tool_args = {}

                    result = self.tool_executor.execute_tool(tool_name, tool_args)

                    tool_message = ChatCompletionToolMessageParam(
                        role="tool",
                        tool_call_id=call.id,
                        content=json.dumps(result)
                    )
                    messages.append(tool_message)

                # Get follow-up response
                response = self.openai_client.chat.completions.create(
                    model=self.config.openai.model,
                    messages=messages,
                    temperature=temperature,
                    max_completion_tokens=max_tokens
                )

                if isinstance(response, ChatCompletion) and response.choices:
                    message = response.choices[0].message
                else:
                    break

                tool_turns += 1

            # Process final response
            assistant_content = message.content or ""
            if not assistant_content.strip():
                return {"error": "Some error occurred, try after some time!"}, 500

            # Clean and validate JSON response
            cleaned_response = self._clean_json_string(assistant_content)

            # CHANGE: Validate and fix JSON before parsing
            validated_response = self._validate_and_fix_json_response(cleaned_response)

            # Save assistant response
            assistant_message = ChatMessage(
                id=None,
                user=user,
                role="assistant",
                content=validated_response
            )
            self.chat_repo.create_message(assistant_message)

            # Parse and validate response
            try:
                payload = json.loads(validated_response)
            except json.JSONDecodeError as e:
                return {"error": f"Invalid JSON from LLM: {str(e)}", "raw": validated_response}, 500

            if not isinstance(payload, dict) or "data" not in payload:
                return {"error": "LLM response missing 'data' field", "raw": payload}, 500

            self.logger.info(f"Chat processed successfully for user: {user}")
            return payload["data"], 200

        except Exception as e:
            self.logger.error(f"Chat processing failed: {e}")
            if hasattr(e, "body") and isinstance(e.body, dict) and "message" in e.body:
                return {"error": e.body["message"]}, 500
            else:
                return {"error": str(e)}, 500
