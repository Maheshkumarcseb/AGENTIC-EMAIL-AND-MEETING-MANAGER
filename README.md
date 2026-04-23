PROJECT:- AGENTIC-EMAIL-AND-MEETING-MANAGER
--> An intelligent full-stack application that automates email handling and meeting scheduling using AI agents. 
This system reads incoming emails, generates smart replies, and schedules meetings with Google Calendar integration.


--> FEATURES
1) Email Automation
Automatically reads latest emails using Gmail API
Extracts sender, subject, and content
Generates AI-based replies (polite, professional tone)
Sends responses back to the sender

2) AI-Powered Reply Generation
Uses LLM (Groq / Gemini / OpenAI)
Generates context-aware responses
Customizable tone and length

3)Calendar Integration
Schedules meetings automatically
Generates Google Meet links
Stores and retrieves upcoming meetings

4) Multi-Agent System
Email Reader Agent
Reply Generator Agent
Email Sender Agent
Calendar Scheduling Agent

6) Frontend Dashboard
Run Agent button
View latest email
Show upcoming meetings
Clean UI using HTML, CSS, JavaScript

--> Tech Stack
Backend
Python (FastAPI / Flask)
Gmail API
Google Calendar API
LangChain (optional for agents)
LLM APIs (Groq / Gemini)
Frontend
HTML
CSS
JavaScript


--> SETUP INSTRUCTION

1) Clone Repository
git clone https://github.com/your-username/AI-Email-Calendar-Agent.git
cd AI-Email-Calendar-Agent

2) Create Virtual Environment
python -m venv venv
source venv/bin/activate   # Mac/Linux
venv\Scripts\activate      # Windows

3) Install Dependencies
pip install -r requirements.txt

4) Setup Environment Variables
Create a .env file:
GROQ_API_KEY=your_groq_api_key
GOOGLE_CLIENT_ID=your_client_id
GOOGLE_CLIENT_SECRET=your_client_secret

--> API SETUP
Gmail API
Enable Gmail API in Google Cloud Console
Download credentials.json
Add OAuth consent
Google Calendar API
Enable Calendar API
Configure OAuth

--> Run the Project
python main.py
Open in browser:
http://127.0.0.1:8000

--> How It Works
User clicks Run Agent
System reads latest email
AI generates reply
Reply is sent automatically
If meeting detected → schedules event
UI shows meeting details
UI also shows the scheduled meetings
