from urllib import response
from click import prompt
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import base64
import os
from fastapi.staticfiles import StaticFiles
from datetime import datetime, timedelta, timezone
import dateparser
import re
from langchain_groq import ChatGroq
from dotenv import load_dotenv
import os

load_dotenv()
app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
#  CONFIG
groq_api_key = os.getenv("GROQ_API_KEY")
#  gemini_api_key = os.getenv("GEMINI_API_KEY")
SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/calendar"
]

#  GOOGLE AUTH
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

def authenticate():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    else:
        flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
        creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    gmail_service = build("gmail", "v1", credentials=creds)
    calendar_service = build("calendar", "v3", credentials=creds)
    return gmail_service, calendar_service
gmail_service, calendar_service = authenticate()

#  TOOLS
def read_email():
    results = gmail_service.users().messages().list(
    userId="me",
    labelIds=["INBOX"],
    q="is:unread -from:me",
    maxResults=1
).execute()
    messages = results.get("messages", [])
    if not messages:
        return {"snippet": "No emails found", "from": ""}
    msg = gmail_service.users().messages().get(
        userId="me",
        id=messages[0]["id"]
    ).execute()
    headers = msg["payload"]["headers"]
    sender = ""
    for header in headers:
        if header["name"] == "From":
            sender = header["value"]

    # Extract email properly
    import re
    match = re.search(r'<(.+?)>', sender)
    if match:
        sender = match.group(1)
    else:
        sender = sender.strip()
    # avoid sending to yourself
    profile = gmail_service.users().getProfile(userId="me").execute()
    my_email = profile.get("emailAddress")
    if sender == my_email:
        print(" Self email detected → ignoring")
        return {
        "snippet": msg.get("snippet", ""),
        "from": "",
        "id": messages[0]["id"]
        }
    return {
    "snippet": msg.get("snippet", ""),
    "from": sender,
    "id": messages[0]["id"]
}

def extract_datetime_from_email(email_text):
    print(" Extracting datetime from email...")
    # Extract date + time pattern manually
    pattern = r'(\d{1,2}[-/]\d{1,2}[-/]\d{4}).*?(\d{1,2}:\d{2}\s*(?:am|pm|AM|PM))'
    match = re.search(pattern, email_text)
    if match:
        datetime_str = match.group(1) + " " + match.group(2)
        print(" Extracted string:", datetime_str)
        dt = dateparser.parse(
            datetime_str,
            settings={
                'DATE_ORDER': 'DMY'
            }
        )
    else:
        # fallback to general parsing
        dt = dateparser.parse(
            email_text,
            settings={
                'PREFER_DATES_FROM': 'future',
                'RELATIVE_BASE': datetime.now(),
                'DATE_ORDER': 'DMY'
            }
        )
    if not dt:
        print(" No datetime detected")
        return None
    print(" Extracted:", dt)
    return dt.replace(tzinfo=timezone.utc)

def is_time_slot_free(start_time):
    end_time = start_time + timedelta(minutes=30)
    events = calendar_service.events().list(
        calendarId="primary",
        timeMin=start_time.isoformat(),
        timeMax=end_time.isoformat(),
        singleEvents=True
    ).execute()
    return len(events.get("items", [])) == 0

def get_free_time_slots():
    print("\n Fetching calendar events")
    now = datetime.now(timezone.utc)
    end = now + timedelta(days=1)  # check next 24 hours
    events_result = calendar_service.events().list(
        calendarId="primary",
        timeMin=now.isoformat(),
        timeMax=end.isoformat(),
        singleEvents=True,
        orderBy="startTime"
    ).execute()
    events = events_result.get("items", [])
    busy_slots = []
    for event in events:
        start = event["start"].get("dateTime")
        end = event["end"].get("dateTime")
        if start and end:
            busy_slots.append((
                datetime.fromisoformat(start.replace("Z", "+00:00")),
                datetime.fromisoformat(end.replace("Z", "+00:00"))
            ))

    # Define working hours
    work_start = now.replace(hour=9, minute=0, second=0, microsecond=0)
    work_end = now.replace(hour=18, minute=0, second=0, microsecond=0)
    free_slots = []
    current = work_start
    # Find gaps between busy slots
    for start, end in sorted(busy_slots):
        if current < start:
            free_slots.append((current, start))
        current = max(current, end)
    if current < work_end:
        free_slots.append((current, work_end))
    #  Pick top 3 slots (30 mins each)
    suggestions = []
    for start, end in free_slots:
        slot_start = start
        while slot_start + timedelta(minutes=30) <= end:
            suggestions.append(slot_start)
            slot_start += timedelta(minutes=30)
    if not suggestions:
        return ["No free slots available"]
    # Return top 3 slots
    return suggestions[:3]

def send_email(to: str, content: str):
    print("\n Step 4: Preparing email...")
    if not to:
        print(" No recipient found. Skipping email.")
        return "No valid recipient"
    message = f"To: {to}\r\nSubject: AI Reply\r\n\r\n{content}"
    print(" Encoding email...")
    raw = base64.urlsafe_b64encode(message.encode("utf-8")).decode("utf-8")
    print(" Sending email via Gmail API...")
    gmail_service.users().messages().send(
        userId="me",
        body={"raw": raw}
    ).execute()
    print(" Email sent successfully!")
    return "Email sent successfully"

llm = ChatGroq(
    groq_api_key=os.getenv("GROQ_API_KEY"),
    model_name="llama-3.1-8b-instant"
)

#  LANGGRAPH SETUP
from langgraph.graph import StateGraph, END
from typing import TypedDict
class AgentState(TypedDict):
    email: str
    sender: str
    decision: str
    response: str
    id: str   
    
#  NODES

def read_email_node(state):
    print("\n Step 1: Reading email...")
    data = read_email()
    print("Email snippet:", data["snippet"])
    print(" Sender:", data["from"])
    if not data["from"]:
        print(" No valid sender found")
    return {
        "email": data["snippet"],
        "sender": data["from"],
        "id": data.get("id")  
    }

def decision_node(state):
    print("\n Step 2: Analyzing email with Groq...")
    if not state["sender"]:
        print(" Skipping decision (no sender)")
        return {"decision": "NO EMAIL"}
    try:
        prompt = f"""
        Email: {state['email']}
        Is this a meeting request? Answer only YES or NO.
        """
        response = llm.invoke(prompt)
        decision = response.content.strip()
        print(" Decision:", decision)
        return {"decision": decision}
    except Exception as e:
        print(" Groq Error:", str(e))
        return {"decision": "ERROR"}

def mark_as_read(message_id):
    gmail_service.users().messages().modify(
        userId="me",
        id=message_id,
        body={"removeLabelIds": ["UNREAD"]}
    ).execute()

def handle_meeting_node(state):
    print("\n Step 3: Smart meeting handling...")
    #  STEP 1: ALWAYS initialize first
    event_data = {"event_link": None, "meet_link": None}
    #  STEP 2: Extract time
    requested_time = extract_datetime_from_email(state["email"])
    #  STEP 3: No time
    if not requested_time:
        print(" No time found")
        reply = """NO.
    Please provide a specific date and time for the meeting."""
    else:
        print(" Requested time:", requested_time)
        # STEP 4: Check availability
        if is_time_slot_free(requested_time):
            print(" Slot is FREE → booking meeting")
            # STEP 4.1: Create event
            event_data = create_calendar_event(requested_time, state["sender"])
            reply = f"""YES.
            Meeting scheduled at {requested_time.strftime("%A %I:%M %p")}
            Google Meet Link:
            {event_data.get("meet_link")}"""

        else:
            print(" Slot is BUSY → suggesting alternatives")
            slots = get_free_time_slots()
            if isinstance(slots[0], str):
                reply = """NO.
                I am fully booked."""
            else:
                formatted = "\n".join(
                    [s.strftime("%A %I:%M %p") for s in slots]
                )
                reply = f"""NO.
                That time is already booked.
                Available slots:
                {formatted}"""

    # STEP 5: Send email
    send_email(state["sender"], reply)

    # STEP 6: Mark as read
    if state.get("id"):
        mark_as_read(state["id"])

    # STEP 7: Always return safely
    return {
        "response": reply,
        "event_link": event_data.get("event_link"),
        "meet_link": event_data.get("meet_link")
    }

def create_calendar_event(start_time, email):
    end_time = start_time + timedelta(minutes=30)
    event = {
        "summary": "Meeting via AI Agent",
        "start": {
            "dateTime": start_time.isoformat(),
            "timeZone": "UTC",
        },
        "end": {
            "dateTime": end_time.isoformat(),
            "timeZone": "UTC",
        },
        "attendees": [
            {"email": email}
        ],

        # ADD GOOGLE MEET
        "conferenceData": {
            "createRequest": {
                "requestId": "meet-" + start_time.strftime("%Y%m%d%H%M"),
                "conferenceSolutionKey": {
                    "type": "hangoutsMeet"
                }
            }
        }
    }

    event = calendar_service.events().insert(
        calendarId="primary",
        body=event,
        conferenceDataVersion=1   
    ).execute()
    event_link = event.get("htmlLink")
    meet_link = None
    if "conferenceData" in event:
        entry = event["conferenceData"].get("entryPoints", [])
        if entry:
            meet_link = entry[0].get("uri")
    print("Event:", event_link)
    print(" Meet:", meet_link)
    return {
        "event_link": event_link,
        "meet_link": meet_link
    }

@app.get("/meetings")
def get_meetings():
    print(" Fetching meetings...")
    now = datetime.utcnow().isoformat() + "Z"   
    events = calendar_service.events().list(
        calendarId="primary",
        timeMin=now,              
        maxResults=10,
        singleEvents=True,
        orderBy="startTime"
    ).execute()
    meetings = []
    for event in events.get("items", []):
        print("EVENT:", event.get("summary"), event.get("start"))
        start = event.get("start", {})
        #  skip birthdays / all-day events
        if "dateTime" not in start:
            continue
        meetings.append({
            "summary": event.get("summary", "No Title"),
            "start": start.get("dateTime"),
            "link": event.get("htmlLink")
        })
    print(" Meetings found:", len(meetings))
    return meetings[:10]

def handle_other_node(state):
    print("\n Step 3: Handling general email...")
    prompt = f"""
    Write a professional reply to this email:
    {state['email']}
    Tone: polite
    Length: short
    """
    response = llm.invoke(prompt)
    reply = response.content.strip()
    print("Sending reply...")
    send_email(state["sender"], reply)
    print("Email sent successfully")
    # MARK EMAIL AS READ
    if state.get("id"):
        print("Marking email as read...")
        mark_as_read(state["id"])
    return {"response": reply}


#  ROUTING LOGIC

def route_decision(state):
    if "YES" in state["decision"].upper():
        return "meeting"
    return "other"

# GRAPH

graph = StateGraph(AgentState)
graph.add_node("read_email", read_email_node)
graph.add_node("decision", decision_node)
graph.add_node("meeting", handle_meeting_node)
graph.add_node("other", handle_other_node)
graph.set_entry_point("read_email")
graph.add_edge("read_email", "decision")
graph.add_conditional_edges(
    "decision",
    route_decision,
    {
        "meeting": "meeting",
        "other": "other"
    }
)

graph.add_edge("meeting", END)
graph.add_edge("other", END)
app_graph = graph.compile()

# API

class EmailRequest(BaseModel):
    trigger: str

@app.post("/run-agent")
def run_agent(req: EmailRequest):
    try:
        result = app_graph.invoke({})
        # Case 1: No email found
        if not result.get("email") or result.get("email") == "No emails found":
            return {
                "status": "no_email",
                "message": "No email found in inbox"
            }
        # Case 2: No sender
        if not result.get("sender"):
            return {
                "status": "no_sender",
                "message": "Email ignored (self mail or invalid sender)"
            }
        return {
        "status": "success",
        "message": "Email processed and reply sent",
        "email": result.get("email"),
        "decision": result.get("decision"),
        "reply": result.get("response"),
        "event_link": result.get("event_link")   
        }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e)
        }

# FRONTEND
@app.get("/", response_class=HTMLResponse)
def home():
    with open("templates/index.html", "r", encoding="utf-8") as f:
        return f.read()