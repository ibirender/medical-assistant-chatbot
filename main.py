import os
import re
import logging
from fastapi import FastAPI, Form, Request, Response, Depends, HTTPException
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from twilio.twiml.messaging_response import MessagingResponse
from twilio.request_validator import RequestValidator

from bedrock_client import BedrockAgentClient

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("whatsapp_chatbot")

# Load environment variables
load_dotenv()

# AWS Configurations
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
BEDROCK_AGENT_ID = os.getenv("BEDROCK_AGENT_ID")
BEDROCK_AGENT_ALIAS_ID = os.getenv("BEDROCK_AGENT_ALIAS_ID")

# Twilio Configurations
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
VERIFY_TWILIO_SIGNATURE = os.getenv("VERIFY_TWILIO_SIGNATURE", "false").lower() in ("true", "1", "t", "yes")

# Validate required configuration variables on startup
required_vars = {
    "AWS_ACCESS_KEY_ID": AWS_ACCESS_KEY_ID,
    "AWS_SECRET_ACCESS_KEY": AWS_SECRET_ACCESS_KEY,
    "AWS_REGION": AWS_REGION,
    "BEDROCK_AGENT_ID": BEDROCK_AGENT_ID,
    "BEDROCK_AGENT_ALIAS_ID": BEDROCK_AGENT_ALIAS_ID,
    "TWILIO_ACCOUNT_SID": TWILIO_ACCOUNT_SID,
    "TWILIO_AUTH_TOKEN": TWILIO_AUTH_TOKEN,
}
missing = [k for k, v in required_vars.items() if not v]
if missing:
    logger.warning(
        f"Missing required environment variables: {', '.join(missing)}. "
        "Please check your .env file or deployment configuration."
    )

# Initialize FastAPI App
app = FastAPI(
    title="Medical Assistant WhatsApp Chatbot Backend",
    description="FastAPI application integration between Twilio WhatsApp API and Amazon Bedrock Agent Runtime",
    version="1.0.0"
)

# Initialize Bedrock Agent Client
# Wrapped in a function/dependency to allow lazy loading and handle initialization errors gracefully
bedrock_client = None
if not missing:
    try:
        bedrock_client = BedrockAgentClient(
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION,
            agent_id=BEDROCK_AGENT_ID,
            agent_alias_id=BEDROCK_AGENT_ALIAS_ID
        )
    except Exception as e:
        logger.error(f"Could not initialize Bedrock client: {e}")


async def verify_twilio_request(request: Request):
    """
    Dependency that verifies the incoming request signature from Twilio.
    Ensures the request actually originated from Twilio servers.
    """
    if not VERIFY_TWILIO_SIGNATURE:
        return

    signature = request.headers.get("X-Twilio-Signature")
    if not signature:
        logger.warning("Twilio signature verification failed: X-Twilio-Signature header is missing.")
        raise HTTPException(status_code=403, detail="Signature missing.")

    if not TWILIO_AUTH_TOKEN:
        logger.error("Twilio verification is enabled, but TWILIO_AUTH_TOKEN is not configured.")
        raise HTTPException(status_code=500, detail="Server misconfiguration.")

    # Twilio signatures are generated based on the exact request URL and post parameters.
    # Behind reverse proxies (like ngrok/AWS ALB), request.url might have HTTP instead of HTTPS,
    # or a different hostname. We reconstruct it using standard headers.
    forwarded_proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    forwarded_host = request.headers.get("x-forwarded-host", request.url.netloc)
    url = f"{forwarded_proto}://{forwarded_host}{request.url.path}"
    if request.url.query:
        url += f"?{request.url.query}"

    # Extract form data
    form_data = await request.form()
    params = {k: v for k, v in form_data.items()}

    validator = RequestValidator(TWILIO_AUTH_TOKEN)
    if not validator.validate(url, params, signature):
        logger.warning(f"Invalid Twilio signature. URL verified: {url}")
        raise HTTPException(status_code=403, detail="Invalid signature.")


@app.get("/health")
def health_check():
    """
    Simple health check endpoint.
    """
    return {
        "status": "healthy",
        "bedrock_client_loaded": bedrock_client is not None,
        "twilio_signature_verification": VERIFY_TWILIO_SIGNATURE
    }


@app.post("/webhook")
async def twilio_whatsapp_webhook(
    request: Request,
    From: str = Form(...),
    Body: str = Form(...),
    verified: None = Depends(verify_twilio_request)
):
    """
    Webhook endpoint to handle incoming WhatsApp messages from Twilio.
    
    Parameters received from Twilio form data:
    - From: The sender phone number (e.g. 'whatsapp:+14155238886')
    - Body: The text message sent by the user
    """
    logger.info(f"Incoming message from: {From} | Body: {Body}")

    # Generate a clean session ID from the user's phone number
    # Amazon Bedrock Agent Runtime requires sessionId to match: ^[a-zA-Z0-9_:-]{2,100}$
    session_id = re.sub(r'[^a-zA-Z0-9_:-]', '', From)
    # Ensure it's truncated to safety limits if needed
    session_id = session_id[-80:]

    # Response object for Twilio
    twiml = MessagingResponse()

    if not bedrock_client:
        logger.error("Bedrock Client is not initialized. Check server environment variables.")
        twiml.message("Sorry, our medical assistant is currently offline. Please try again later.")
        return Response(content=str(twiml), media_type="application/xml")

    try:
        # Query Bedrock Agent
        agent_response = bedrock_client.query_agent(session_id=session_id, input_text=Body)
        
        if not agent_response:
            agent_response = "I'm sorry, I couldn't process that request. Could you please rephrase or try again?"
        
        # WhatsApp limit is 1600 characters per message.
        # If response exceeds this limit, we truncate it and add an ellipsis.
        if len(agent_response) > 1550:
            agent_response = agent_response[:1547] + "..."
            logger.warning("Bedrock Agent response was truncated to fit WhatsApp 1600 char limit.")

        twiml.message(agent_response)
        
    except Exception as e:
        logger.error(f"Error handling WhatsApp request for user {From}: {str(e)}", exc_info=True)
        # Return a polite error message to the user
        twiml.message(
            "I'm sorry, I encountered an error while retrieving information. "
            "If this is an emergency, please contact local medical services immediately."
        )

    # Return Twilio XML response
    return Response(content=str(twiml), media_type="application/xml")


@app.get("/test-agent")
def test_agent_endpoint(message: str, session_id: str = "test_user"):
    """
    Developer utility endpoint to test the Amazon Bedrock Agent integration 
    directly via browser or REST client without Twilio.
    """
    if not bedrock_client:
        raise HTTPException(
            status_code=500, 
            detail="Bedrock Client is not initialized. Please verify your environment variables."
        )
    
    clean_session_id = re.sub(r'[^a-zA-Z0-9_:-]', '', session_id)[-80:]
    try:
        agent_response = bedrock_client.query_agent(session_id=clean_session_id, input_text=message)
        return {
            "session_id": clean_session_id,
            "query": message,
            "agent_response": agent_response
        }
    except Exception as e:
        logger.error(f"Error in test-agent endpoint: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": str(e), "message": "Failed to communicate with Bedrock Agent."}
        )
