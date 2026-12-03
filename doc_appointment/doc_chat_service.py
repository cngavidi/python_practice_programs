import re
import json
from openai import OpenAI
from pdf_assignment.read_config import get_config_value
from read_operations import (
    get_hospital_data, get_all_appointments, get_last_n_chat_messages
)
from create_operations import create_chat_message, create_appointment

client = OpenAI(api_key=get_config_value('openai', 'open_api_key'))


def _load_hospital_data():
    hospital_data_result = get_hospital_data()
    hospital_data = hospital_data_result.get("data", {}) if hospital_data_result.get("success") else {}
    print("Hospital data loaded and cached")
    return hospital_data


_hospital_data_cache = _load_hospital_data()


def clean_json_string(s):
    s = re.sub(r"^```json\n?", "", s)
    s = re.sub(r"^```", "", s)
    s = re.sub(r"```$", "", s)
    s = s.strip()
    return s


def process_chat(data):
    prompt = data.get("prompt", "")
    user = data.get("user", None)
    role = data.get("role", "user")
    temperature = data.get("temperature", 0.7)
    max_tokens = data.get("max_tokens", 150)
    appointment = data.get("appointment")
    print(f"prompt: {prompt}, user: {user}, role: {role}, temperature: {temperature}, tokens: {max_tokens}")

    if not user or not isinstance(user, str) or not user.strip():
        return {"error": "User is required"}, 400
    if not prompt:
        return {"error": "Prompt is required"}, 400
    if appointment:
        if not all(k in appointment for k in ("patient_name", "doctor_name", "slot")):
            return {"error": "Appointment must have patient_name, doctor_name, slot"}, 400

    create_chat_message(user, role, prompt)

    hospital_data = _hospital_data_cache

    appointments_result = get_all_appointments()
    appointments = appointments_result.get("data", []) if appointments_result.get("success") else []

    last_5_history_result = get_last_n_chat_messages(user, 10)
    last_5_history = last_5_history_result.get("data", []) if last_5_history_result.get("success") else []

    messages = last_5_history + [{
        "role": role,
        "content": (
            f"User: {user}\n\n"
            f"content: {prompt}\n\n"
            f"Appointments: {appointments}\n\n"
            f"Hospital Data: {hospital_data}"
        )
    }]

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=temperature,
            max_completion_tokens=max_tokens
        )
        assistant_message = response.choices[0].message.content

        result = assistant_message
        print("Response from OpenAI:", assistant_message)

        if assistant_message == '':
            return {"error": "Some error occurred, try after some time!"}, 500

        result = clean_json_string(result)
        create_chat_message(user, "assistant", result)

        if assistant_message and "successfully booked" in assistant_message.lower():
            try:
                response_json = json.loads(result)
                appointment_data = response_json["data"]["result"]["appointment"]

                create_appointment(appointment_data)

            except KeyError as e:
                return {"error": f"Missing required field in LLM response: {str(e)}", "raw": result}, 500
            except json.JSONDecodeError as e:
                return {"error": f"Invalid JSON from LLM: {str(e)}", "raw": result}, 500
            except Exception as e:
                return {"error": f"Failed to process appointment booking: {str(e)}", "raw": result}, 500

        print(f"Response: {json.loads(result)['data']}")
        return json.loads(result)["data"], 200

    except Exception as e:
        if hasattr(e, "body") and isinstance(e.body, dict) and "message" in e.body:
            return {"error": e.body["message"]}, 500
        else:
            return {"error": str(e)}, 500


def refresh_hospital_data():
    global _hospital_data_cache
    _hospital_data_cache = _load_hospital_data()
    return _hospital_data_cache
