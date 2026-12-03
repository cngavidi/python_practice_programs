import json
import logging
import re
from datetime import datetime, timezone
from typing import Dict, Any, List

from openai import OpenAI
from openai.types.chat import (
    ChatCompletionSystemMessageParam,
    ChatCompletionUserMessageParam,
    ChatCompletionAssistantMessageParam,
    ChatCompletionToolMessageParam,
    ChatCompletion
)

from services.tool_executor import ToolExecutor
from services.vector_store_service import VectorStoreService
from utils.config_manager import config_manager


class ChatServiceError(Exception):
    """Custom exception for chat service operations."""
    pass


class ChatService:
    """Main chat service handling conversation logic."""

    def __init__(self):
        self.config = config_manager.get_config()
        self.messages = config_manager.get_messages()
        self.tools_config = config_manager.get_tools()
        self.api_config = config_manager.get_api_config()
        self.logger = logging.getLogger(__name__)

        # Initialize services
        self.openai_client = OpenAI(api_key=self.config.openai.api_key)
        self.vector_service = VectorStoreService(self.openai_client)
        self.tool_executor = ToolExecutor(self.vector_service)

        # Load and cache hospital data
        self._hospital_data_cache = self._load_hospital_data()

    def _load_hospital_data(self) -> Dict[str, Any]:
        """Load and cache hospital data from config file."""
        try:
            # Load hospital data directly from config manager
            hospital_data = config_manager.get_hospital_data()

            if hospital_data:
                # Index the data in vector store for search functionality
                self.vector_service.index_hospital_data(hospital_data)
                self.logger.info("Hospital data loaded and cached successfully")
                return hospital_data
            else:
                self.logger.warning("No hospital data found in configuration")
                return {}

        except Exception as e:
            self.logger.error(f"Failed to load hospital data: {e}")
            return {}

    def refresh_hospital_data(self) -> Dict[str, Any]:
        """Refresh hospital data cache."""
        self._hospital_data_cache = self._load_hospital_data()
        return self._hospital_data_cache

    # CHANGE: Add method to fetch user details by role
    def get_users_by_role(self, role: str) -> List[Dict[str, Any]]:
        """Get users filtered by role from hospital data."""
        try:
            users = self._hospital_data_cache.get("users", [])
            if not users:
                return []

            # Filter users by role
            filtered_users = [user for user in users if user.get("role") == role]
            self.logger.info(f"Found {len(filtered_users)} users with role '{role}'")
            return filtered_users

        except Exception as e:
            self.logger.error(f"Failed to get users by role: {e}")
            return []

    # CHANGE: Add method to get all users
    def get_all_users(self) -> List[Dict[str, Any]]:
        """Get all users from hospital data."""
        try:
            users = self._hospital_data_cache.get("users", [])
            self.logger.info(f"Found {len(users)} total users")
            return users

        except Exception as e:
            self.logger.error(f"Failed to get all users: {e}")
            return []

    # CHANGE: Add method to get user by username
    def get_user_by_username(self, username: str) -> Dict[str, Any]:
        """Get user details by username."""
        try:
            users = self._hospital_data_cache.get("users", [])
            for user in users:
                if user.get("username") == username:
                    return user

            self.logger.warning(f"User '{username}' not found")
            return {}

        except Exception as e:
            self.logger.error(f"Failed to get user by username: {e}")
            return {}

    @staticmethod
    def _clean_json_string(text: str) -> str:
        """Clean JSON response from LLM."""
        text = re.sub(r"^```json?", "", text or "")
        text = re.sub(r"^```", "", text)
        text = re.sub(r"```$", "", text)
        text.strip('\n')
        return text.strip()

    # CHANGE: Add the missing _validate_request method
    def _validate_request(self, data: Dict[str, Any]) -> tuple[str, int]:
        """Validate incoming chat request."""
        user = data.get("user")
        prompt = data.get("prompt")
        appointment = data.get("appointment")

        error_messages = self.api_config.get("error_messages", {})

        if not user or not isinstance(user, str) or not user.strip():
            return error_messages.get("user_required", "User is required"), 400

        if not prompt:
            return error_messages.get("prompt_required", "Prompt is required"), 400

        if appointment:
            required_fields = ("patient_name", "doctor_name", "slot")
            if not all(k in appointment for k in required_fields):
                return error_messages.get("appointment_fields", "Invalid appointment data"), 400

        return "", 200

    def _get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Get OpenAI tool definitions from configuration."""
        return self.tools_config.get("tools", [])

    def _validate_and_fix_json_response(self, response_text: str) -> str:
        """Validate and attempt to fix incomplete JSON responses."""
        try:
            json.loads(response_text)
            return response_text
        except json.JSONDecodeError as e:
            self.logger.warning(f"Invalid JSON detected: {e}")

            if response_text.strip().endswith(','):
                response_text = response_text.strip()[:-1]

            open_braces = response_text.count('{') - response_text.count('}')
            open_brackets = response_text.count('[') - response_text.count(']')

            response_text += '}' * open_braces
            response_text += ']' * open_brackets

            try:
                json.loads(response_text)
                self.logger.info("Successfully fixed incomplete JSON")
                return response_text
            except json.JSONDecodeError:
                self.logger.error("Could not fix JSON, returning fallback response")
                fallback_message = self.messages.get("ui_messages", {}).get("json_parse_error",
                                                                            "Error processing request")
                return json.dumps({
                    "data": {
                        "result": {
                            "text": fallback_message,
                            "appointment": None,
                            "sources": []
                        }
                    }
                })

    def cancel_appointment(self, data: Dict[str, Any]) -> tuple[Dict[str, Any], int]:
        """Cancel an appointment with role-based authorization."""
        try:
            appointment_id = data.get("appointment_id")
            user_role = data.get("user_role")
            requesting_user = data.get("requesting_user")
            reason = data.get("reason", "")

            error_messages = self.api_config.get("error_messages", {})

            if not appointment_id:
                return {"error": "Appointment ID is required"}, 400
            if not user_role:
                return {"error": "User role is required"}, 400
            if not requesting_user:
                return {"error": "Requesting user is required"}, 400

            result = self.vector_service.cancel_appointment(
                appointment_id=appointment_id,
                user_role=user_role,
                requesting_user=requesting_user,
                reason=reason
            )

            if result.get("success"):
                return {
                    "success": True,
                    "message": result.get("message", "Appointment cancelled successfully"),
                    "appointment_id": appointment_id,
                    "cancelled_by": requesting_user,
                    "cancelled_at": result.get("cancelled_at")
                }, 200
            else:
                error_msg = result.get("error", "Failed to cancel appointment")
                if "not found" in error_msg.lower():
                    return {"error": error_messages.get("appointment_not_found", error_msg)}, 404
                elif "not authorized" in error_msg.lower() or "only cancel" in error_msg.lower():
                    return {"error": error_messages.get("unauthorized_cancellation", error_msg)}, 403
                elif "already cancelled" in error_msg.lower():
                    return {"error": error_messages.get("appointment_already_cancelled", error_msg)}, 400
                else:
                    return {"error": error_msg}, 500

        except Exception as e:
            self.logger.error(f"Appointment cancellation failed: {e}")
            return {"error": str(e)}, 500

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
            user_info = self.get_user_by_username(user)
            role = user_info.get("role", "user")
            default_params = self.api_config.get("default_params", {})
            temperature = data.get("temperature", default_params.get("temperature", 0.5))
            max_tokens = data.get("max_tokens", default_params.get("max_tokens", 500))

            if user is None:
                return {"error": self.api_config.get("error_messages", {}).get("user_required", "User required")}, 400
            user = str(user)

            self.logger.info(f"Processing chat for user: {user_info}, prompt length: {len(prompt)}")

            # Save user message
            self.vector_service.create_chat_message(user, role, prompt)

            # Get context data
            appointments_result = self.vector_service.get_all_appointments()
            appointments = appointments_result.get("data", []) if appointments_result.get("success") else []

            history_result = self.vector_service.get_last_n_chat_messages(user,
                                                                          default_params.get("chat_history_limit", 10))
            chat_history = history_result.get("data", []) if history_result.get("success") else []

            # Format chat history
            formatted_history = []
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
            retrieved_docs = self.vector_service.search(prompt, top_k=default_params.get("top_k_search", 5),
                                                        collection_name="hospital_knowledge")
            retrieved_summary = [
                {"text": doc.get("text"), "metadata": doc.get("metadata")}
                for doc in retrieved_docs
            ]

            # Build messages with system prompt from configuration
            system_prompt = self.messages.get("system_prompts", {}).get("hospital_assistant",
                                                                        "You are a helpful assistant.")
            system_message = ChatCompletionSystemMessageParam(role="system", content=system_prompt)
            date = datetime.now(timezone.utc)

            # Include user role and hospital data in context for authorization
            user_content = (
                f"User: {user_info.get('username')}\n"
                f"User Role: {user_info.get('role')}\n"
                f"Date and Time now: {date}\n"
                f"content: {prompt}\n\n"
                f"Appointments: {appointments}\n\n"
                f"Retrieved Context: {retrieved_summary}\n\n"
                f"Hospital Data: {self._hospital_data_cache}"
            )

            current_user_message = ChatCompletionUserMessageParam(role="user", content=user_content)
            messages = [system_message] + formatted_history + [current_user_message]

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

            if hasattr(response, 'usage') and response.usage:
                usage = response.usage
                self.logger.info(f"🔥 TOKENS USED - User: {user}, Prompt tokens: {usage.prompt_tokens}, "
                                 f"Completion tokens: {usage.completion_tokens}, Total tokens: {usage.total_tokens}")
            else:
                self.logger.warning(f"⚠️  TOKEN USAGE - User: {user}, No usage data available from OpenAI response")

            if not isinstance(response, ChatCompletion):
                return {"error": self.api_config.get("error_messages", {}).get("openai_error", "OpenAI error")}, 500

            if not response.choices:
                return {"error": self.api_config.get("error_messages", {}).get("no_choices", "No response")}, 500

            message = response.choices[0].message
            self.logger.info(f"message: {message}")

            # Handle tool calls
            tool_turns = 0
            while message.tool_calls and tool_turns < 2:
                function_tool_calls = [
                    tc for tc in message.tool_calls
                    if hasattr(tc, 'function') and tc.function is not None
                ]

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

                for call in function_tool_calls:
                    tool_name = call.function.name
                    try:
                        tool_args = json.loads(call.function.arguments or "{}")
                    except json.JSONDecodeError:
                        tool_args = {}

                    if tool_name == "cancel_appointment":
                        tool_args["user_role"] = role
                        tool_args["requesting_user"] = user

                    result = self.tool_executor.execute_tool(tool_name, tool_args)

                    tool_message = ChatCompletionToolMessageParam(
                        role="tool",
                        tool_call_id=call.id,
                        content=json.dumps(result)
                    )
                    messages.append(tool_message)

                response = self.openai_client.chat.completions.create(
                    model=self.config.openai.model,
                    messages=messages,
                    temperature=temperature,
                    max_completion_tokens=max_tokens
                )

                if isinstance(response, ChatCompletion) and response.choices:
                    message = response.choices[0].message
                    self.logger.info(f"message: {message}")
                else:
                    break

                self.logger.info(f"Tool turns: {tool_turns}")
                if hasattr(response, 'usage') and response.usage:
                    usage = response.usage
                    self.logger.info(f"🔥 TOKENS USED - User: {user}, Prompt tokens: {usage.prompt_tokens}, "
                                     f"Completion tokens: {usage.completion_tokens}, Total tokens: {usage.total_tokens}")
                else:
                    self.logger.warning(f"⚠️  TOKEN USAGE - User: {user}, No usage data available from OpenAI response")

                if not isinstance(response, ChatCompletion):
                    return {"error": self.api_config.get("error_messages", {}).get("openai_error", "OpenAI error")}, 500

                if not response.choices:
                    return {"error": self.api_config.get("error_messages", {}).get("no_choices", "No response")}, 500

                tool_turns += 1

            # Process final response
            assistant_content = message.content or ""
            if not assistant_content.strip():
                return {"error": self.api_config.get("error_messages", {}).get("empty_response", "Empty response")}, 500

            # Clean and validate JSON response
            cleaned_response = self._clean_json_string(assistant_content)
            validated_response = self._validate_and_fix_json_response(cleaned_response)

            # Save assistant response
            self.vector_service.create_chat_message(user, "assistant", validated_response)

            # Parse and validate response
            try:
                payload = json.loads(validated_response)
            except json.JSONDecodeError as e:
                error_msg = self.api_config.get("error_messages", {}).get("json_parse_error", "JSON parse error")
                return {"error": f"{error_msg}: {str(e)}", "raw": cleaned_response}, 500

            if not isinstance(payload, dict) or "data" not in payload:
                error_msg = self.api_config.get("error_messages", {}).get("missing_data_field", "Missing data field")
                return {"error": error_msg, "raw": payload}, 500

            self.logger.info(f"Chat processed successfully for user: {user_info.get('username')}")
            return payload["data"], 200

        except Exception as e:
            self.logger.error(f"Chat processing failed: {e}")
            if hasattr(e, "body") and isinstance(e.body, dict) and "message" in e.body:
                return {"error": e.body["message"]}, 500
            else:
                return {"error": str(e)}, 500
