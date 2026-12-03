
const chatBox = document.getElementById('chat-box');
const userInput = document.getElementById('user-input');
const userNameInput = document.getElementById('user-name');
const roleSelect = document.getElementById('role-select'); // CHANGE: Added role select element
const sendButton = document.getElementById('send-button');

function toggleSendButton() {
    sendButton.disabled = !(userInput.value.trim() && userNameInput.value.trim());
}

function sendMessage() {
    const message = userInput.value.trim();
    const userName = userNameInput.value.trim();
    const role = roleSelect.value;
    if (message && userName) {
        displayMessage(message, userName, role);
        userInput.value = '';
        fetch('http://localhost:5000/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                user: userName,
                prompt: message,
                role: role,
                temperature: 0,
                max_tokens: 2000
            })
        })
            .then(response => response.json())
            .then(data => {
                if (data.results_summary) {
                    displayMessage(`${data.message}\n\n${data.results_summary}`, 'assistant', 'assistant');
                } else if (data.result) {
                    displayMessage(`${data.message}\n${JSON.stringify(data.result, null, 2)}`, 'assistant', 'assistant');
                } else if (data.message) {
                    displayMessage(data.message, 'assistant', 'assistant');
                } else {
                    displayMessage(JSON.stringify(data), 'assistant', 'assistant');
                }
            })
            .catch(error => {
                console.error('Error:', error);
                displayMessage("Error processing response", 'assistant', 'assistant');
            });
    }
}

function displayMessage(message, userName, role) {
    const messageElement = document.createElement('div');
    messageElement.className = `message ${role}-message`;
    messageElement.innerHTML = `<span class="message-name">${userName}:</span> ${message}`;
    chatBox.appendChild(messageElement);
    chatBox.scrollTop = chatBox.scrollHeight;
}

function handleKeyPress(event) {
    if (event.key === 'Enter') {
        sendMessage();
    }
}
