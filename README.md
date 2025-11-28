# AI Homework Helper Chatbot

An AI-powered chatbot that assists students with their homework across various subjects using the Gemini AI API.

## Features

- **Subject Coverage**: Mathematics, Science, English, History, Computer Science, and general knowledge
- **Interactive UI**: Modern, responsive chat interface
- **Markdown Support**: Formats code blocks, bold text, and more
- **Educational Focus**: Provides step-by-step explanations rather than just answers

## Tech Stack

- **Backend**: Python with Flask
- **Frontend**: HTML, CSS, JavaScript
- **AI**: Google's Gemini API

## Setup Instructions

### Prerequisites

- Python 3.7 or higher
- A Gemini API key

### Installation

1. Clone this repository
2. Install the required packages:
   ```
   pip install -r requirements.txt
   ```
3. Set up your Gemini API key:
   - The API key is stored in `api_key.env` file
   - You can modify this file to replace the API key with your own if needed
   - Alternatively, you can create a new environment variable: `export GEMINI_API_KEY=your_api_key_here`

### Running the Application

1. Start the Flask server:
   ```
   python app.py
   ```
2. Open your browser and navigate to `http://localhost:5000`

## Usage

1. Type your homework question in the input field
2. Click "Send" or press Enter
3. The AI will respond with a detailed explanation
4. You can also click on subject tags to quickly start a question about a specific subject

## API Integration

The application uses Google's Gemini API for generating responses. The prompt is structured to guide the AI to:
- Provide educational, step-by-step explanations
- Break down complex problems
- Maintain a friendly, encouraging tone

## License

This project is open source and available under the MIT License.

## Acknowledgements

- Google for providing the Gemini API
- The Flask team for the web framework
- All contributors and users of this educational tool 