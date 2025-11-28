from flask import Flask, request, jsonify, render_template, send_from_directory, redirect, url_for, session, flash
import os
import requests
import json
from dotenv import load_dotenv
import bcrypt
from functools import wraps
import sqlite3
import uuid
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Load environment variables from api_key.env file
load_dotenv('api_key.env')

# Initialize Flask app
app = Flask(__name__, static_folder='static', template_folder='templates')
app.secret_key = os.getenv('SECRET_KEY', 'your-secret-key-for-sessions')  # Set a secret key for sessions
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', "YOUR_API_KEY_HERE")  # Load API key from env file
YOUTUBE_API_KEY = os.getenv('YOUTUBE_API_KEY', "YOUR_YOUTUBE_API_KEY")  # Load YouTube API key from env file

# Initialize YouTube API client
youtube = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)

# Database setup
def get_db_connection():
    conn = sqlite3.connect('users.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create users table if it doesn't exist
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    
    conn.commit()
    conn.close()

# Create the database and tables
init_db()

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Landing Page Route
@app.route('/')
def landing():
    return render_template('landing.html')

# Authentication Routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    # Get the redirect parameter if any
    redirect_to = request.args.get('redirect', 'index')
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            return render_template('login.html', error='Please provide both username and password', redirect_to=redirect_to)
        
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user and bcrypt.checkpw(password.encode('utf-8'), user['password']):
            session['user_id'] = user['id']
            session['username'] = user['username']
            
            # Redirect based on the 'redirect' parameter
            if redirect_to == 'books':
                return redirect(url_for('books'))
            elif redirect_to == 'videos':
                return redirect(url_for('index') + '#history-videos')
            else:
                return redirect(url_for('index'))
        
        return render_template('login.html', error='Invalid username or password', redirect_to=redirect_to)
    
    return render_template('login.html', redirect_to=redirect_to)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        # Form validation
        if not username or not email or not password or not confirm_password:
            return render_template('register.html', error='All fields are required')
        
        if password != confirm_password:
            return render_template('register.html', error='Passwords do not match')
        
        # Hash the password
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        conn = get_db_connection()
        
        # Check if username or email already exists
        existing_user = conn.execute('SELECT * FROM users WHERE username = ? OR email = ?', 
                                    (username, email)).fetchone()
        
        if existing_user:
            conn.close()
            return render_template('register.html', error='Username or email already in use')
        
        # Create a new user
        try:
            user_id = str(uuid.uuid4())
            conn.execute('INSERT INTO users (id, username, email, password) VALUES (?, ?, ?, ?)', 
                        (user_id, username, email, hashed_password))
            conn.commit()
            conn.close()
            
            # Log the user in
            session['user_id'] = user_id
            session['username'] = username
            
            return redirect(url_for('index'))
        except Exception as e:
            conn.close()
            return render_template('register.html', error=f'Registration failed: {str(e)}')
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('landing'))

# Main Routes
@app.route('/home')
@login_required
def index():
    return render_template('index.html', username=session.get('username'))

@app.route('/static/<path:path>')
def serve_static(path):
    return send_from_directory('static', path)

# API Routes
@app.route('/api/chat', methods=['POST'])
@login_required
def chat():
    data = request.json
    user_message = data.get('message', '')
    
    if not user_message:
        return jsonify({"error": "No message provided"}), 400
    
    # Prepare the prompt for the Gemini API
    prompt = f"You are an AI homework helper. Respond to the following question from a student named {session.get('username')}:\n\n{user_message}"
    
    try:
        # Call Gemini API with Gemini 2.0 Flash model
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}",
            headers={"Content-Type": "application/json"},
            json={
                "contents": [
                    {
                        "parts": [
                            {
                                "text": prompt
                            }
                        ]
                    }
                ],
                "generationConfig": {
                    "temperature": 0.7,
                    "topK": 40,
                    "topP": 0.95,
                    "maxOutputTokens": 1024
                }
            },
            timeout=30  # Add timeout to prevent hanging requests
        )
        
        # Process the response
        if response.status_code == 200:
            result = response.json()
            # Extract the text from the response
            ai_response = ""
            try:
                ai_response = result.get('candidates', [{}])[0].get('content', {}).get('parts', [{}])[0].get('text', '')
                if not ai_response:
                    ai_response = "I'm having trouble formulating a response. Please try again."
            except Exception as e:
                print(f"Error extracting response: {str(e)}")
                print(f"API Response: {json.dumps(result, indent=2)}")
                ai_response = "Error processing the API response."
        elif response.status_code == 503:
            # Handle overloaded model specifically
            print(f"Model overloaded: {response.status_code}")
            print(f"Response: {response.text}")
            error_data = response.json().get('error', {})
            error_message = error_data.get('message', 'Unknown error')
            
            if "overloaded" in error_message.lower():
                return jsonify({
                    "response": "I'm currently experiencing high traffic. Please try again in a moment or rephrase your question.",
                    "error_details": {
                        "code": response.status_code,
                        "message": error_message
                    }
                }), 503
            else:
                ai_response = f"Service temporarily unavailable. Please try again later."
        else:
            print(f"API Error: {response.status_code}")
            print(f"Response: {response.text}")
            
            # Try to parse error details
            try:
                error_data = response.json().get('error', {})
                error_message = error_data.get('message', 'Unknown error')
                error_status = error_data.get('status', 'ERROR')
                
                ai_response = f"I'm having trouble processing your request (Error: {error_status}). Please try rephrasing your question."
            except:
                ai_response = f"Error: API returned status code {response.status_code}."
            
        return jsonify({"response": ai_response})
    
    except requests.exceptions.Timeout:
        print("Request timed out")
        return jsonify({
            "response": "The request took too long to process. Please try a simpler question or try again later.",
        }), 504
    except requests.exceptions.RequestException as e:
        print(f"Request exception: {str(e)}")
        return jsonify({
            "response": "There was a problem connecting to the AI service. Please try again later.",
        }), 503
    except Exception as e:
        print(f"Exception: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/youtube-search', methods=['POST'])
@login_required
def youtube_search():
    try:
        data = request.json
        query = data.get('query', '')
        
        print(f"Received search query: {query}")  # Debug log
        print(f"Using YouTube API key: {YOUTUBE_API_KEY[:5]}...")  # Debug log
        
        if not query:
            return jsonify({"error": "No search query provided"}), 400
        
        # Search for videos
        search_response = youtube.search().list(
            q=query + " tutorial",
            part="id,snippet",
            maxResults=3,
            type="video",
            videoDefinition="high",
            relevanceLanguage="en"
        ).execute()
        
        print(f"Search response: {search_response}")  # Debug log
        
        videos = []
        for item in search_response.get('items', []):
            video = {
                'id': item['id']['videoId'],
                'title': item['snippet']['title'],
                'channel': item['snippet']['channelTitle']
            }
            videos.append(video)
        
        print(f"Found {len(videos)} videos")  # Debug log
        return jsonify({"videos": videos})
    
    except HttpError as e:
        print(f"An HTTP error {e.resp.status} occurred: {e.content}")  # Debug log
        return jsonify({"error": "Error fetching videos from YouTube"}), 500
    except Exception as e:
        print(f"An error occurred: {str(e)}")  # Debug log
        return jsonify({"error": str(e)}), 500

@app.route('/books')
@login_required
def books():
    return render_template('books.html', username=session.get('username'))

# Predefined book list
BOOK_LIST = {
    "mathematics": [
        {
            "title": "Calculus",
            "author": "James Stewart",
            "description": "A comprehensive textbook covering differential and integral calculus with applications.",
            "rating": 4.7
        },
        {
            "title": "Linear Algebra and Its Applications",
            "author": "Gilbert Strang",
            "description": "A clear and accessible introduction to linear algebra with practical applications.",
            "rating": 4.6
        },
        {
            "title": "Abstract Algebra",
            "author": "David S. Dummit and Richard M. Foote",
            "description": "A thorough treatment of abstract algebra concepts and their applications.",
            "rating": 4.5
        },
        {
            "title": "Principles of Mathematical Analysis",
            "author": "Walter Rudin",
            "description": "A rigorous introduction to mathematical analysis and real analysis.",
            "rating": 4.6
        },
        {
            "title": "Probability and Statistics for Engineering and the Sciences",
            "author": "Jay L. Devore",
            "description": "A comprehensive introduction to probability and statistics with engineering applications.",
            "rating": 4.5
        }
    ],
    "physics": [
        {
            "title": "Classical Mechanics",
            "author": "Herbert Goldstein, Charles P. Poole Jr., and John L. Safko",
            "description": "A comprehensive treatment of classical mechanics with modern applications.",
            "rating": 4.6
        },
        {
            "title": "Introduction to Electrodynamics",
            "author": "David J. Griffiths",
            "description": "A clear and engaging introduction to electrodynamics with numerous examples.",
            "rating": 4.7
        },
        {
            "title": "Introduction to Quantum Mechanics",
            "author": "David J. Griffiths",
            "description": "An accessible introduction to quantum mechanics with clear explanations.",
            "rating": 4.6
        },
        {
            "title": "Fundamentals of Statistical and Thermal Physics",
            "author": "Frederick Reif",
            "description": "A comprehensive treatment of statistical mechanics and thermal physics.",
            "rating": 4.5
        }
    ],
    "chemistry": [
        {
            "title": "Chemistry: The Central Science",
            "author": "Theodore E. Brown et al.",
            "description": "A comprehensive introduction to chemistry with modern applications.",
            "rating": 4.5
        },
        {
            "title": "Organic Chemistry",
            "author": "Paula Yurkanis Bruice",
            "description": "A clear and engaging introduction to organic chemistry concepts.",
            "rating": 4.4
        },
        {
            "title": "Physical Chemistry",
            "author": "Peter Atkins and Julio de Paula",
            "description": "A thorough treatment of physical chemistry principles and applications.",
            "rating": 4.5
        },
        {
            "title": "Fundamentals of Analytical Chemistry",
            "author": "Douglas A. Skoog et al.",
            "description": "A comprehensive introduction to analytical chemistry techniques and methods.",
            "rating": 4.6
        }
    ],
    "biology": [
        {
            "title": "Campbell Biology",
            "author": "Neil A. Campbell and Jane B. Reece",
            "description": "A comprehensive introduction to biology with modern research and applications.",
            "rating": 4.7
        },
        {
            "title": "Molecular Biology of the Gene",
            "author": "James D. Watson et al.",
            "description": "A detailed exploration of molecular biology and genetics.",
            "rating": 4.6
        },
        {
            "title": "Molecular Cell Biology",
            "author": "Harvey Lodish et al.",
            "description": "A comprehensive treatment of cell biology with modern research.",
            "rating": 4.5
        },
        {
            "title": "Ecology: The Economy of Nature",
            "author": "Robert E. Ricklefs and Gary L. Miller",
            "description": "A comprehensive introduction to ecological principles and concepts.",
            "rating": 4.4
        }
    ],
    "computer science": [
        {
            "title": "Introduction to Algorithms",
            "author": "Thomas H. Cormen et al.",
            "description": "A comprehensive introduction to algorithms and their analysis.",
            "rating": 4.7
        },
        {
            "title": "Data Structures and Algorithms in Python",
            "author": "Michael T. Goodrich et al.",
            "description": "A practical introduction to data structures and algorithms using Python.",
            "rating": 4.5
        },
        {
            "title": "Operating System Concepts",
            "author": "Abraham Silberschatz et al.",
            "description": "A comprehensive treatment of operating system principles and design.",
            "rating": 4.6
        },
        {
            "title": "Computer Organization and Design RISC-V Edition",
            "author": "David A. Patterson and John L. Hennessy",
            "description": "A comprehensive guide to computer architecture and organization.",
            "rating": 4.7
        }
    ],
    "engineering": [
        {
            "title": "Marks' Standard Handbook for Mechanical Engineers",
            "author": "Multiple contributors",
            "description": "A comprehensive reference for mechanical engineering principles and practices.",
            "rating": 4.6
        },
        {
            "title": "Perry's Chemical Engineers' Handbook",
            "author": "Multiple contributors",
            "description": "A comprehensive reference for chemical engineering principles and practices.",
            "rating": 4.7
        }
    ],
    "history": [
        {
            "title": "A History of the World",
            "author": "J.M. Roberts and Odd Arne Westad",
            "description": "A comprehensive overview of world history from ancient times to the present.",
            "rating": 4.5
        }
    ],
    "literature": [
        {
            "title": "The Norton Anthology of English Literature",
            "author": "Multiple editors",
            "description": "A comprehensive collection of English literature from various periods.",
            "rating": 4.6
        }
    ],
    "social sciences": [
        {
            "title": "Psychology",
            "author": "David G. Myers and C. Nathan DeWall",
            "description": "A comprehensive introduction to psychology with modern research.",
            "rating": 4.5
        },
        {
            "title": "Sociology",
            "author": "John J. Macionis",
            "description": "A clear and engaging introduction to sociological concepts and theories.",
            "rating": 4.4
        },
        {
            "title": "Principles of Economics",
            "author": "N. Gregory Mankiw",
            "description": "A comprehensive introduction to economic principles and theories.",
            "rating": 4.6
        },
        {
            "title": "American Government",
            "author": "James Q. Wilson and John J. Dilulio Jr.",
            "description": "A comprehensive overview of American government and politics.",
            "rating": 4.5
        }
    ],
    "philosophy": [
        {
            "title": "The Oxford Dictionary of Philosophy",
            "author": "Simon Blackburn",
            "description": "A comprehensive reference for philosophical terms and concepts.",
            "rating": 4.5
        }
    ],
    "fine arts": [
        {
            "title": "Gardner's Art Through the Ages: A Global History",
            "author": "Fred S. Kleiner",
            "description": "A comprehensive overview of art history from ancient times to the present.",
            "rating": 4.6
        }
    ],
    "music": [
        {
            "title": "The Oxford Companion to Music",
            "author": "Edited by Alison Latham",
            "description": "A comprehensive reference for music theory, history, and practice.",
            "rating": 4.5
        }
    ],
    "linguistics": [
        {
            "title": "The Cambridge Encyclopedia of Language",
            "author": "David Crystal",
            "description": "A comprehensive reference for language and linguistics.",
            "rating": 4.6
        }
    ]
}

@app.route('/api/book-suggestions', methods=['POST'])
@login_required
def book_suggestions():
    data = request.json
    subject = data.get('subject', '').lower()
    
    if not subject:
        return jsonify({"error": "No subject provided"}), 400
    
    # Find matching books
    books = []
    for category, book_list in BOOK_LIST.items():
        if subject in category or category in subject:
            books.extend(book_list)
    
    if not books:
        return jsonify({"error": "No books found for this subject"}), 404
    
    return jsonify({"books": books[:3]})  # Return up to 3 books

@app.route('/api/books', methods=['POST'])
@login_required
def get_book_recommendations():
    try:
        data = request.get_json()
        subject = data.get('subject')
        
        if not subject:
            return jsonify({'error': 'Subject is required'}), 400

        # Convert subject to lowercase for case-insensitive matching
        subject = subject.lower()
        
        # Find matching books from the predefined list
        books = []
        for category, book_list in BOOK_LIST.items():
            if subject in category or category in subject:
                books.extend(book_list)
        
        if not books:
            return jsonify({'error': 'No books found for this subject'}), 404

        return jsonify({'books': books[:3]})  # Return up to 3 books
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True) 