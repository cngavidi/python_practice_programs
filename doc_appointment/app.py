from flask import Flask, request, jsonify
from flask_cors import CORS
from doc_chat_service import process_chat

app = Flask(__name__)
CORS(app)


@app.route('/chat', methods=['POST'])
def chat_endpoint():
    data = request.get_json()
    result, status = process_chat(data)
    return jsonify(result), status


@app.route("/", methods=["GET"])
def health():
    return "OpenAI Webhost is running!", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
