// CHANGE: Add loading state management
const chatBox = document.getElementById('chat-box');
const userInput = document.getElementById('user-input');
const userNameInput = document.getElementById('user-name');
const roleSelect = document.getElementById('role-select');
const sendButton = document.getElementById('send-button');

// CHANGE: Add loading indicator element
let loadingIndicator = null;

function toggleSendButton() {
    sendButton.disabled = !(userInput.value.trim() && userNameInput.value.trim());
}

// CHANGE: Add loading indicator functions
function showLoadingIndicator() {
    if (loadingIndicator) return;

    loadingIndicator = document.createElement('div');
    loadingIndicator.className = 'message assistant-message loading';
    loadingIndicator.innerHTML = '<span class="message-name">Assistant:</span> <span class="typing-indicator">Typing...</span>';
    chatBox.appendChild(loadingIndicator);
    chatBox.scrollTop = chatBox.scrollHeight;
}

function hideLoadingIndicator() {
    if (loadingIndicator) {
        loadingIndicator.remove();
        loadingIndicator = null;
    }
}

// CHANGE: Enhanced error handling and response parsing
function sendMessage() {
    const message = userInput.value.trim();
    const userName = userNameInput.value.trim();
    const role = roleSelect.value;

    if (message && userName) {
        displayMessage(message, userName, role);
        userInput.value = '';

        // CHANGE: Disable send button and show loading
        sendButton.disabled = true;
        showLoadingIndicator();

        fetch('http://localhost:5000/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                user: userName,
                prompt: message,
                role: role,
                temperature: 0.7,
                max_tokens: 500  // CHANGE: Increased max_tokens
            })
        })
            .then(response => {
                // CHANGE: Check if response is ok before parsing
                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }
                return response.json();
            })
            .then(data => {
                hideLoadingIndicator();

                // CHANGE: Enhanced response handling with fallbacks
                try {
                    let responseText = '';

                    if (data.error) {
                        // Handle error responses
                        responseText = `Error: ${data.error}`;
                        if (data.raw) {
                            responseText += `\n\nRaw response: ${data.raw}`;
                        }
                    } else if (data.result && data.result.text) {
                        // Handle successful responses with result structure
                        responseText = data.result.text;

                        // Add appointment info if available
                        if (data.result.appointment) {
                            responseText += `\n\nAppointment: ${JSON.stringify(data.result.appointment, null, 2)}`;
                        }

                        // Add sources if available
                        if (data.result.sources && data.result.sources.length > 0) {
                            responseText += `\n\nSources: ${JSON.stringify(data.result.sources, null, 2)}`;
                        }
                    } else if (data.text) {
                        // Handle direct text responses
                        responseText = data.text;
                    } else {
                        // Fallback for unexpected response structure
                        responseText = JSON.stringify(data, null, 2);
                    }

                    displayMessage(responseText, 'Assistant', 'assistant');

                } catch (parseError) {
                    console.error('Error parsing response:', parseError);
                    displayMessage(`Error parsing response: ${parseError.message}\n\nRaw data: ${JSON.stringify(data)}`, 'Assistant', 'assistant');
                }
            })
            .catch(error => {
                hideLoadingIndicator();
                console.error('Error:', error);

                // CHANGE: More detailed error messages
                let errorMessage = 'Error processing response';
                if (error.message.includes('Failed to fetch')) {
                    errorMessage = 'Connection error: Unable to reach the server. Please check if the server is running.';
                } else if (error.message.includes('HTTP error')) {
                    errorMessage = `Server error: ${error.message}`;
                } else {
                    errorMessage = `Error: ${error.message}`;
                }

                displayMessage(errorMessage, 'Assistant', 'assistant');
            })
            .finally(() => {
                // CHANGE: Re-enable send button
                toggleSendButton();
            });
    }
}

function displayMessage(message, userName, role) {
    const messageElement = document.createElement('div');
    messageElement.className = `message ${role}-message`;

    // CHANGE: Better message formatting with line breaks
    const formattedMessage = message.replace(/\n/g, '<br>');
    messageElement.innerHTML = `<span class="message-name">${userName}:</span> ${formattedMessage}`;

    chatBox.appendChild(messageElement);
    chatBox.scrollTop = chatBox.scrollHeight;
}

function handleKeyPress(event) {
    if (event.key === 'Enter' && !sendButton.disabled) {
        sendMessage();
    }
}
