import json
import os
import re
from threading import Lock

from flask import Flask, request, jsonify
from flask_cors import CORS
from openai import OpenAI

from pdf_assignment.read_config import get_config_value

client = OpenAI(api_key=get_config_value('openai', 'open_api_key'))
app = Flask(__name__)
CORS(app)

HOSPITAL_FILE = "../config/hospital_data.json"
APPOINTMENTS_FILE = "../config/appointments.json"
CHAT_HISTORY_FILE = "../config/chat_history.json"
file_lock = Lock()


def load_json_file(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r") as f:
        try:
            return json.load(f)
        except Exception:
            return default


def save_json_file(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def append_appointment(appointment):
    with file_lock:
        appointments = load_json_file(APPOINTMENTS_FILE, [])
        appointments.append({"appointment": appointment})
        save_json_file(APPOINTMENTS_FILE, appointments)


def append_chat_history(user, message):
    with file_lock:
        history = load_json_file(CHAT_HISTORY_FILE, {})
        user_history = history.get(user, [])
        user_history.append(message)
        history[user] = user_history
        save_json_file(CHAT_HISTORY_FILE, history)


def get_last_n_chat(user, n=5):
    history = load_json_file(CHAT_HISTORY_FILE, {})
    return history.get(user, [])[-n:]


def clean_json_string(s):
    s = re.sub(r"^```json\n?", "", s)
    s = re.sub(r"^```", "", s)
    s = re.sub(r"```$", "", s)
    s = s.strip()
    return s


@app.route('/chat', methods=['POST'])
def complete():
    data = request.get_json()
    prompt = data.get("prompt", "")
    user = data.get("user", None)
    role = data.get("role", "user")
    temperature = data.get("temperature", 0.7)
    max_tokens = data.get("max_tokens", 150)
    appointment = data.get("appointment")
    print(f"prompt: {prompt}, user: {user}, role: {role}, temperature: {temperature}, tokens: {max_tokens}")

    if not user or not isinstance(user, str) or not user.strip():
        return jsonify({"error": "User is required"}), 400
    if not prompt:
        return jsonify({"error": "Prompt is required"}), 400
    if appointment:
        if not all(k in appointment for k in ("patient_name", "doctor_name", "slot")):
            return jsonify({"error": "Appointment must have patient_name, doctor_name, slot"}), 400

    append_chat_history(user, {"role": role, "content": prompt})

    with file_lock:
        hospital_data = load_json_file(HOSPITAL_FILE, {})
        appointments = load_json_file(APPOINTMENTS_FILE, [])
        last_5_history = get_last_n_chat(user, 5)
        messages = last_5_history + [{
            "role": role,
            "content": f"User: {user}\n\n"
                       f"Prompt: {prompt}\n\n"
                       f"Appointments: {json.dumps(appointments)}\n\n"
                       f"Hospital Data: {json.dumps(hospital_data)}\n\n"
        }]

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens
        )
        assistant_message = response.choices[0].message.content

        result = assistant_message
        print("Response from OpenAI:", assistant_message)

        if assistant_message == '':
            return jsonify({"error": "Some error occurred, try after some time!"}), 500

        result = clean_json_string(result)
        append_chat_history(user, {"role": "assistant", "content": result})

        if "successfully booked" in assistant_message.lower():
            try:
                response_json = json.loads(result)
                appointment = response_json["result"]["appointment"]
                with file_lock:
                    appointments = load_json_file(APPOINTMENTS_FILE, [])
                    appointments.append({"appointment": appointment})
                    save_json_file(APPOINTMENTS_FILE, appointments)
            except Exception as e:
                return jsonify({"error": f"Failed to parse JSON from LLM: {str(e)}", "raw": result}), 500

    except Exception as e:
        error_message = None
        if hasattr(e, "body") and isinstance(e.body, dict) and "message" in e.body:
            error_message = e.body["message"]
        else:
            error_message = str(e)
        result = {"error": error_message}
    return result


@app.route("/", methods=["GET"])
def health():
    return "OpenAI Webhost is running!", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
