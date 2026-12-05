import json
import logging
from datetime import date, timedelta
from threading import Lock
from types import SimpleNamespace
from unittest.mock import Mock

from services.chat_service import ChatService
from services.tool_executor import ToolExecutor


def make_chat_service():
    service = ChatService.__new__(ChatService)
    service.api_config = {"guardrails": {"max_prompt_chars": 20}}
    service._hospital_data_cache = {
        "users": [
            {"username": "alice", "name": "Alice Doe", "role": "user", "status": "active"},
            {"username": "disabled", "name": "Disabled User", "role": "user", "status": "inactive"},
        ]
    }
    service.logger = logging.getLogger(__name__)
    return service


def test_validate_request_rejects_non_string_and_oversized_prompts():
    service = make_chat_service()

    assert service._validate_request({"user": "alice", "prompt": ["not", "text"]})[1] == 400
    assert service._validate_request({"user": "alice", "prompt": "x" * 21})[1] == 413


def test_validate_request_rejects_unknown_and_inactive_users():
    service = make_chat_service()

    assert service._validate_request({"user": "unknown", "prompt": "hello"})[1] == 403
    assert service._validate_request({"user": "disabled", "prompt": "hello"})[1] == 403
    assert service._validate_request({"user": "Alice Doe", "prompt": "hello"})[1] == 200


def test_appointment_context_is_filtered_to_the_requesting_patient():
    service = make_chat_service()
    appointments = [
        {"patient_name": "Alice Doe", "id": "own"},
        {"patient_name": "Bob Doe", "id": "other"},
    ]

    result = service._filter_appointments_for_user(appointments, service._hospital_data_cache["users"][0])

    assert result == [{"patient_name": "Alice Doe", "id": "own"}]


def test_output_guard_rejects_unexpected_or_invalid_response_shapes():
    service = make_chat_service()
    valid = {"data": {"result": {"text": "Hello", "appointment": None, "sources": []}}}

    assert service._is_valid_response_payload(valid)
    assert not service._is_valid_response_payload({"data": valid["data"], "debug": "private"})
    assert not service._is_valid_response_payload({"data": {"result": {"text": 1, "appointment": None, "sources": []}}})


def test_response_review_checks_candidate_against_authorized_evidence():
    service = make_chat_service()
    service.config = SimpleNamespace(openai=SimpleNamespace(model="test-model"))
    review = {
        "grounded": False,
        "unsupported_claims": ["The clinic is open on Sunday."],
        "contradictions": [],
        "false_promises": [],
    }
    service.openai_client = Mock()
    service.openai_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(review)))]
    )

    result = service._review_response(
        "Is the clinic open Sunday?",
        "The clinic is open on Sunday.",
        [{"type": "hospital_info", "text": "Hours: Monday to Saturday."}],
        [],
    )

    assert result["unsupported_claims"] == ["The clinic is open on Sunday."]
    call = service.openai_client.chat.completions.create.call_args.kwargs
    assert call["temperature"] == 0
    review_input = json.loads(call["messages"][1]["content"])
    assert review_input["request"] == "Is the clinic open Sunday?"
    assert review_input["candidate_response"] == "The clinic is open on Sunday."
    assert review_input["evidence"][0]["text"] == "Hours: Monday to Saturday."


def test_candidate_review_includes_structured_fields_and_rejects_empty_text():
    service = make_chat_service()
    service.config = SimpleNamespace(openai=SimpleNamespace(model="test-model"))
    service.openai_client = Mock()
    service.openai_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({
            "grounded": True,
            "unsupported_claims": [],
            "contradictions": [],
            "false_promises": [],
        })))]
    )
    response = json.dumps({
        "data": {"result": {
            "text": "Your appointment is confirmed.",
            "appointment": {"doctor_name": "Dr. Alice", "status": "confirmed"},
            "sources": [],
        }}
    })

    validated, findings = service._validate_candidate_and_review(
        response,
        "Is my appointment confirmed?",
        {"authorized_appointments": [{"doctor_name": "Dr. Alice", "status": "confirmed"}]},
        [],
    )

    assert validated == response
    assert findings == []
    review_input = json.loads(service.openai_client.chat.completions.create.call_args.kwargs["messages"][1]["content"])
    assert json.loads(review_input["candidate_response"])["appointment"]["status"] == "confirmed"

    empty_response = json.dumps({
        "data": {"result": {"text": "", "appointment": None, "sources": []}}
    })
    validated, findings = service._validate_candidate_and_review(empty_response, "question", {}, [])
    assert validated is None
    assert findings[0].startswith("empty_response:")
    assert service.openai_client.chat.completions.create.call_count == 1


def test_review_retry_includes_request_response_and_conflicts_without_tools():
    service = make_chat_service()
    service.config = SimpleNamespace(openai=SimpleNamespace(model="test-model"))
    service.openai_client = Mock()
    service.openai_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Revised answer"))]
    )

    result = service._request_review_retry(
        [],
        "Book me an appointment",
        "Your appointment is booked.",
        ["No successful booking tool result supports this claim."],
        temperature=0,
        max_tokens=200,
    )

    assert result == "Revised answer"
    call = service.openai_client.chat.completions.create.call_args.kwargs
    assert call["tool_choice"] == "none"
    assert "tools" not in call
    retry_input = json.loads(call["messages"][-1]["content"])
    assert retry_input["original_request"] == "Book me an appointment"
    assert retry_input["previous_response"] == "Your appointment is booked."
    assert retry_input["grounding_conflicts"] == ["No successful booking tool result supports this claim."]


def test_completed_appointment_claim_requires_a_successful_tool_result():
    service = make_chat_service()

    assert service._find_false_promises("Your appointment is booked.", [])
    assert not service._find_false_promises(
        "Your appointment is booked.",
        [{"tool": "book_appointment", "result": {"status": "success"}}],
    )
    assert service._find_false_promises("I will call you tomorrow to confirm.", [])


def test_review_log_omits_raw_request_and_response_by_default():
    service = make_chat_service()
    service.logger = Mock()

    service._log_response_review(
        "Patient-specific request",
        "Patient-specific answer",
        ["unsupported_claim", "false_promise"],
        retry_attempted=True,
    )

    extra = service.logger.warning.call_args.kwargs["extra"]
    assert extra["issue_types"] == ["false_promise", "unsupported_claim"]
    assert extra["retry_attempted"] is True
    assert "Patient-specific request" not in str(extra)
    assert "Patient-specific answer" not in str(extra)


def test_booking_confirmation_requires_prior_confirmation_and_matching_details():
    assistant_message = "Please confirm: Dr. Alice, 2026-07-14 at 10:00."
    arguments = {"doctor_name": "Dr. Alice", "appointment_date": "2026-07-14", "appointment_time": "10:00"}

    assert ChatService._is_confirmed_booking("Yes, confirmed", arguments, assistant_message)
    assert not ChatService._is_confirmed_booking("Yes", arguments, "I can book that for you.")
    assert not ChatService._is_confirmed_booking("Yes", {**arguments, "appointment_time": "11:00"}, assistant_message)
    assert not ChatService._has_explicit_tool_intent("How do I book an appointment?", "book_appointment")
    assert ChatService._has_explicit_tool_intent("Please book me an appointment", "book_appointment")


def test_knowledge_search_never_returns_user_records():
    executor = ToolExecutor.__new__(ToolExecutor)
    executor.vector_service = Mock()
    executor.vector_service.search.return_value = [
        {"text": "Alice's private phone number", "metadata": {"type": "user"}},
        {"text": "Cardiology hours", "metadata": {"type": "doctor"}},
    ]

    result = executor._execute_search_knowledge({"query": "hours"})

    assert result == {"results": [{"type": "doctor", "text": "Cardiology hours"}]}


def test_tool_executor_rejects_malformed_booking_arguments_without_side_effects():
    executor = ToolExecutor.__new__(ToolExecutor)
    executor.vector_service = Mock()
    executor.logger = logging.getLogger(__name__)

    result = executor.execute_tool(
        "book_appointment",
        {"patient_name": {"unexpected": "object"}, "doctor_name": "Dr. Alice", "appointment_time": "10:00"},
        allow_mutation=True,
    )

    assert result["status"] == "error"
    executor.vector_service.create_appointment.assert_not_called()


def test_booking_enforces_configured_slots_and_date_window():
    executor = ToolExecutor.__new__(ToolExecutor)
    executor.hospital_data = {"doctors": [{"name": "Dr. Alice", "specialty": "Cardiology", "slots": ["10:00", "13:00"]}]}
    executor._booking_lock = Lock()
    executor.vector_service = Mock()
    executor.vector_service.get_all_appointments.return_value = {"success": True, "data": []}
    executor.vector_service.create_appointment.return_value = {"success": True, "id": "appointment-1"}
    arguments = {
        "patient_name": "Alice Doe",
        "doctor_name": "Dr. Alice",
        "appointment_date": (date.today() + timedelta(days=1)).isoformat(),
        "appointment_time": "10:00",
    }

    result = executor.execute_tool("book_appointment", arguments, allow_mutation=True)

    assert result["status"] == "success"
    assert result["appointment"]["duration"] == "30 minutes"

    unavailable = executor.execute_tool(
        "book_appointment", {**arguments, "appointment_time": "13:00"}, allow_mutation=True
    )
    assert unavailable["status"] == "error"

    executor.vector_service.get_all_appointments.return_value = {
        "success": True,
        "data": [{
            "doctor_name": "Dr. Alice",
            "appointment_date": arguments["appointment_date"],
            "appointment_time": "10:00",
            "status": "confirmed",
        }],
    }
    conflict = executor.execute_tool("book_appointment", arguments, allow_mutation=True)
    assert conflict["status"] == "error"
    executor.vector_service.create_appointment.assert_called_once()