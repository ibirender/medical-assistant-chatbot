# Amazon Bedrock Medical Assistant WhatsApp Chatbot

A production-ready FastAPI backend integrating **Twilio WhatsApp API** and **Amazon Bedrock Agent Runtime** (Mumbai Region: `ap-south-1`). This service serves as the webhook receiver that forwards WhatsApp messages to your Bedrock Agent and replies back with the agent's synthesized response.

---

## 🏗️ Architecture Flow

```
WhatsApp User 
    📱
    │ (Sends message)
    ▼
Twilio WhatsApp Gateway
    ⚙️
    │ (Forwards webhook request to /webhook)
    ▼
FastAPI Backend (this application)
    🐍  ── [Validates Twilio Signature]
    │ (Converts phone number to Bedrock session ID)
    ▼
Amazon Bedrock Agent Runtime API
    🧠  ── [Queries Knowledge Base / Medical PDFs in S3]
    │ (Streams agent response back)
    ▼
FastAPI Response
    📝  ── [Formulates Twilio XML/TwiML message]
    │ (Sends response to Twilio API)
    ▼
Twilio WhatsApp Gateway
    ⚙️
    │ (Replies to user)
    ▼
WhatsApp User
```

---

## 📁 Folder Structure

```text
Whatsap chatbot/
├── .env.example          # Template for environment configuration
├── bedrock_client.py     # Wrapper client for Amazon Bedrock Agent Runtime
├── main.py               # FastAPI application and webhook endpoints
├── README.md             # Setup and documentation
└── requirements.txt      # Python dependencies list
```

---

## 🛠️ Prerequisites

Before you start, make sure you have:
1. **Python 3.8+** installed.
2. **AWS Account Credentials** with access permissions for the Bedrock Agent (`bedrock:InvokeAgent`).
3. **Bedrock Agent ID** and **Agent Alias ID** from the AWS console (specifically `ap-south-1` region).
4. **Twilio Account** (either a trial or production account) with a WhatsApp Sandbox setup.
5. **ngrok** installed (optional, for local development testing).

---

## 🚀 Installation & Setup

### 1. Navigate to your Workspace
Navigate to your chatbot project directory:
```bash
cd "c:\Users\BIRENDER KUMAR\OneDrive\Documents\Desktop\Whatsap chatbot"
```

### 2. Set Up a Virtual Environment (Recommended)
Create and activate a Python virtual environment to manage dependencies separately:

**On Windows:**
```powershell
python -m venv venv
.\venv\Scripts\activate
```

**On macOS/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
Install all the required Python packages:
```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables
Copy `.env.example` to create your private `.env` file:
```bash
copy .env.example .env
```
Open the `.env` file and replace the placeholders with your actual credentials:
```env
AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE
AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY
AWS_REGION=ap-south-1
BEDROCK_AGENT_ID=ABC123XYZ
BEDROCK_AGENT_ALIAS_ID=TSTALIASID
TWILIO_ACCOUNT_SID=ACXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
TWILIO_AUTH_TOKEN=your_auth_token_here
VERIFY_TWILIO_SIGNATURE=false
```
> **Note:** Setting `VERIFY_TWILIO_SIGNATURE=false` is recommended during local development using ngrok, as the request host headers may mismatch. Ensure you toggle it to `true` in production environments for security.

---

## 💻 Running & Testing Locally

### 1. Start the FastAPI Server
Run the FastAPI development server using `uvicorn`:
```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```
Your server will start running locally at: `http://127.0.0.1:8000`

### 2. Verify Client and Connection (Developer Testing Endpoint)
To test if your AWS Bedrock integration works without sending a WhatsApp message:
Open your browser or run a GET request to:
`http://127.0.0.1:8000/test-agent?message=What are the symptoms of heat stroke?&session_id=dev_test_123`

You should receive a JSON response showing the output directly from your Bedrock Medical Assistant Agent:
```json
{
  "session_id": "dev_test_123",
  "query": "What are the symptoms of heat stroke?",
  "agent_response": "Symptoms of heat stroke include high body temperature (103°F or higher), hot, red, dry, or damp skin, rapid and strong pulse, headache, dizziness, nausea, confusion, and losing consciousness..."
}
```

---

## 🔗 Connecting Twilio to Your Local Server

Because Twilio communicates via public webhook URLs, your local server must be exposed to the internet.

### 1. Start ngrok Tunnel
Expose port `8000` using ngrok:
```bash
ngrok http 8000
```
ngrok will generate a secure public URL, such as: `https://abcd-12-34-56.ngrok-free.app`

### 2. Configure Twilio WhatsApp Sandbox Webhook
1. Go to the [Twilio Console](https://console.twilio.com/).
2. Navigate to **Messaging** > **Try it out** > **Send a WhatsApp message** (Sandbox page).
3. Under the **Sandbox Settings** tab:
   * Paste your ngrok forwarding URL appended with `/webhook` in the **When a message comes in** field.
     * Example: `https://abcd-12-34-56.ngrok-free.app/webhook`
   * Set the HTTP request method to **POST**.
4. Click **Save**.

### 3. Test on WhatsApp
1. Follow the instructions on the Twilio Sandbox page to join your sandbox by sending the activation keyword (e.g., `join direction-simple`) to the Twilio sandbox number.
2. Send a query to the WhatsApp chat (e.g., *"How should I treat a minor burn?"*).
3. The message flows to FastAPI, queries your Amazon Bedrock Medical Assistant Agent, and delivers the medical advice response back to your WhatsApp thread!

---

## 🛠️ Production Deployment Guide

When you are ready to deploy this backend to production:

### 1. Secure Your Server
* Enable Twilio Signature Verification: Set `VERIFY_TWILIO_SIGNATURE=true` in your environment variables.
* Use SSL/TLS (`https`) at all times.

### 2. Hosting Options

#### Option A: AWS Elastic Beanstalk
Since you are already heavily using AWS (`ap-south-1`), you can deploy this FastAPI backend using AWS Elastic Beanstalk.
* Zip `main.py`, `bedrock_client.py`, `requirements.txt`, `.env` (or set environment variables in Beanstalk Configuration console).
* Deploy the zip package. Beanstalk automatically provisions load balancing, auto-scaling, and SSL.

#### Option B: AWS ECS (Elastic Container Service) with Fargate
1. Create a `Dockerfile`:
   ```dockerfile
   FROM python:3.10-slim
   WORKDIR /app
   COPY requirements.txt .
   RUN pip install --no-cache-dir -r requirements.txt
   COPY . .
   EXPOSE 8000
   CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
   ```
2. Build and push the Docker image to AWS ECR (Elastic Container Registry).
3. Run it in ECS Fargate behind an Application Load Balancer (ALB). Set the IAM role of the ECS task to have access to Amazon Bedrock instead of passing secret keys directly as environment variables (which is the recommended best practice for IAM roles).
