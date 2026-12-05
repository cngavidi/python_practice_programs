class ChatConfig {
    constructor() {
        this.messages = null;
        this.apiConfig = null;

        this.loadConfig().catch(error => {
            console.error('Failed to load configuration:', error);
            this.setFallbackConfig();
        });
    }

    async loadConfig() {
        this.messages = {
            "ui_messages": {
                "welcome": "Welcome to the Hospital Chat Service! I can help you with appointments, doctor information, and hospital services. How can I assist you today?",
                "typing_indicator": "Typing...",
                "ready_status": "Ready to chat",
                "connection_error": "Connection error: Unable to reach the server. Please check if the server is running.",
                "server_error": "Server error",
                "processing_error": "Error processing response",
                "json_parse_error": "I apologize, but I encountered an issue processing your request. Please try again."
            },
            "placeholders": {
                "user_name": "Enter your name...",
                "message_input": "Type your message...",
                "send_button": "Send Message"
            }
        };

        this.apiConfig = {
            "endpoints": {
                "chat": "/chat"
            },
            "default_params": {
                "temperature": 0.0,
                "max_tokens": 500
            }
        };
    }

    setFallbackConfig() {
        this.messages = {
            "ui_messages": {
                "welcome": "Welcome to the Hospital Chat Service!",
                "typing_indicator": "Typing...",
                "ready_status": "Ready to chat",
                "connection_error": "Connection error",
                "server_error": "Server error",
                "processing_error": "Error processing response",
                "json_parse_error": "Please try again."
            },
            "placeholders": {
                "user_name": "Enter your name...",
                "message_input": "Type your message...",
                "send_button": "Send Message"
            }
        };

        this.apiConfig = {
            "endpoints": {
                "chat": "/chat"
            },
            "default_params": {
                "temperature": 0.0,
                "max_tokens": 500
            }
        };
    }

    getMessage(path) {
        const keys = path.split('.');
        let value = this.messages;
        for (const key of keys) {
            value = value?.[key];
        }
        return value || path;
    }

    getApiConfig(path) {
        const keys = path.split('.');
        let value = this.apiConfig;
        for (const key of keys) {
            value = value?.[key];
        }
        return value;
    }
}

class ChatUI {
    constructor() {
        this.config = new ChatConfig();

        // CHANGE: Add null checks for all DOM elements
        this.chatBox = document.getElementById('chat-box');
        this.userInput = document.getElementById('user-input');
        this.userNameInput = document.getElementById('user-name');
        this.sendButton = document.getElementById('send-button');
        this.statusIndicator = document.getElementById('status-indicator');
        this.loadingIndicator = null;

        // CHANGE: Validate that all required elements exist
        if (!this.chatBox || !this.userInput || !this.userNameInput || !this.sendButton) {
            console.error('Required DOM elements not found:', {
                chatBox: !!this.chatBox,
                userInput: !!this.userInput,
                userNameInput: !!this.userNameInput,
                sendButton: !!this.sendButton
            });
            return;
        }

        this.initializeUI();
    }

    initializeUI() {
        setTimeout(() => {
            if (this.config.messages) {
                // CHANGE: Add null checks before setting properties
                if (this.userNameInput) {
                    this.userNameInput.placeholder = this.config.getMessage('placeholders.user_name');
                }
                if (this.userInput) {
                    this.userInput.placeholder = this.config.getMessage('placeholders.message_input');
                }
                if (this.sendButton) {
                    this.sendButton.textContent = this.config.getMessage('placeholders.send_button');
                }

                this.displayMessage(
                    this.config.getMessage('ui_messages.welcome'),
                    'Assistant',
                    'assistant'
                );

                if (this.statusIndicator) {
                    this.statusIndicator.textContent = this.config.getMessage('ui_messages.ready_status');
                }
            }
        }, 100);

        this.setupEventListeners();
    }

    setupEventListeners() {
        // CHANGE: Add null checks before adding event listeners
        if (this.userInput) {
            this.userInput.addEventListener('input', () => this.toggleSendButton());
            this.userInput.addEventListener('keydown', (event) => this.handleKeyPress(event));
        }

        if (this.userNameInput) {
            this.userNameInput.addEventListener('input', () => this.toggleSendButton());
        }

        if (this.sendButton) {
            this.sendButton.addEventListener('click', () => {
                this.sendMessage().catch(error => {
                    console.error('Send message error:', error);
                    this.handleError(error);
                });
            });
        }
    }

    toggleSendButton() {
        if (this.sendButton && this.userInput && this.userNameInput) {
            this.sendButton.disabled = !(this.userInput.value.trim() && this.userNameInput.value.trim());
        }
    }

    showLoadingIndicator() {
        if (this.loadingIndicator || !this.chatBox) return;

        this.loadingIndicator = document.createElement('div');
        this.loadingIndicator.className = 'message assistant-message loading';
        this.loadingIndicator.innerHTML = `<span class="message-name">Assistant:</span> <span class="typing-indicator">${this.config.getMessage('ui_messages.typing_indicator')}</span>`;
        this.chatBox.appendChild(this.loadingIndicator);
        this.chatBox.scrollTop = this.chatBox.scrollHeight;
    }

    hideLoadingIndicator() {
        if (this.loadingIndicator) {
            this.loadingIndicator.remove();
            this.loadingIndicator = null;
        }
    }

    async sendMessage() {
        if (!this.userInput || !this.userNameInput) {
            console.error('Required input elements not found');
            return;
        }

        const message = this.userInput.value.trim();
        const userName = this.userNameInput.value.trim();

        if (message && userName) {
            this.displayMessage(message, userName, 'user');
            this.userInput.value = '';

            if (this.sendButton) {
                this.sendButton.disabled = true;
            }
            this.showLoadingIndicator();

            try {
                const response = await fetch('http://localhost:5001/chat', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        user: userName,
                        prompt: message,
                        temperature: this.config.getApiConfig('default_params.temperature'),
                        max_tokens: this.config.getApiConfig('default_params.max_tokens')
                    })
                });

                this.hideLoadingIndicator();

                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }

                const data = await response.json();
                this.handleResponse(data);

            } catch (error) {
                this.hideLoadingIndicator();
                this.handleError(error);
            } finally {
                this.toggleSendButton();
            }
        }
    }

    handleResponse(data) {
        try {
            let responseText;

            if (data.error) {
                responseText = `Error: ${data.error}`;
                if (data.raw) {
                    responseText += `\n\nRaw response: ${data.raw}`;
                }
            } else if (data.result && data.result.text) {
                responseText = data.result.text;
            } else if (data.text) {
                responseText = data.text;
            } else {
                responseText = JSON.stringify(data, null, 2);
            }

            // CHANGE: Add 'assistant' role parameter for proper styling
            this.displayMessage(responseText, 'Assistant', 'assistant');

        } catch (parseError) {
            console.error('Error parsing response:', parseError);
            this.displayMessage(
                `${this.config.getMessage('ui_messages.processing_error')}: ${parseError.message}\n\nRaw data: ${JSON.stringify(data)}`,
                'Assistant',
                'assistant'
            );
        }
    }

    handleError(error) {
        console.error('Error:', error);

        let errorMessage;
        if (error.message && error.message.includes('Failed to fetch')) {
            errorMessage = this.config.getMessage('ui_messages.connection_error');
        } else if (error.message && error.message.includes('HTTP error')) {
            errorMessage = `${this.config.getMessage('ui_messages.server_error')}: ${error.message}`;
        } else {
            errorMessage = `Error: ${error.message || error}`;
        }

        // CHANGE: Add 'assistant' role parameter for proper styling
        this.displayMessage(errorMessage, 'Assistant', 'assistant');
    }

    // CHANGE: Fix displayMessage function to properly handle role parameter
    displayMessage(message, userName, role) {
        if (!this.chatBox) {
            console.error('Chat box element not found');
            return;
        }

        const messageElement = document.createElement('div');
        // CHANGE: Properly apply CSS class based on role parameter
        messageElement.className = `message ${role}-message`;

        const formattedMessage = message.replace(/\n/g, '<br>');
        messageElement.innerHTML = `<span class="message-name">${userName}:</span> ${formattedMessage}`;

        this.chatBox.appendChild(messageElement);
        this.chatBox.scrollTop = this.chatBox.scrollHeight;
    }

    handleKeyPress(event) {
        if (event.key === 'Enter' && this.sendButton && !this.sendButton.disabled) {
            this.sendMessage().catch(error => {
                console.error('Send message error:', error);
                this.handleError(error);
            });
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    try {
        new ChatUI();
    } catch (error) {
        console.error('Failed to initialize chat UI:', error);
    }
});