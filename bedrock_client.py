import logging
import boto3
from botocore.exceptions import ClientError
from typing import Optional

# Setup logger for the module
logger = logging.getLogger("bedrock_client")

class BedrockAgentClient:
    """
    Client wrapper for Amazon Bedrock Agent Runtime to send messages 
    and retrieve streaming completions from a specific Agent.
    """
    def __init__(
        self,
        aws_access_key_id: str,
        aws_secret_access_key: str,
        region_name: str,
        agent_id: str,
        agent_alias_id: str
    ):
        self.agent_id = agent_id
        self.agent_alias_id = agent_alias_id
        
        logger.info("Initializing Bedrock Agent Runtime client...")
        try:
            # Create a boto3 session with explicit credentials and region
            self.session = boto3.Session(
                aws_access_key_id=aws_access_key_id,
                aws_secret_access_key=aws_secret_access_key,
                region_name=region_name
            )
            # Create the client for bedrock-agent-runtime
            self.client = self.session.client('bedrock-agent-runtime')
            logger.info("Successfully initialized Bedrock Agent Runtime client.")
        except Exception as e:
            logger.error(f"Error initializing boto3 Bedrock client: {str(e)}", exc_info=True)
            raise

    def query_agent(self, session_id: str, input_text: str) -> Optional[str]:
        """
        Sends user message to the Amazon Bedrock Agent and returns the consolidated text response.
        
        Args:
            session_id (str): A unique identifier for the user session (must match ^[a-zA-Z0-9_:-]{2,100}$).
            input_text (str): The prompt or query from the user.
            
        Returns:
            str: The consolidated text response from the Bedrock Agent, or None if failed.
        """
        logger.info(f"Invoking Bedrock Agent [ID: {self.agent_id}, Alias: {self.agent_alias_id}] for Session: {session_id}")
        
        try:
            # Call invoke_agent from Bedrock Agent Runtime
            response = self.client.invoke_agent(
                agentId=self.agent_id,
                agentAliasId=self.agent_alias_id,
                sessionId=session_id,
                inputText=input_text
            )
            
            completion_text = ""
            event_stream = response.get('completion')
            
            if not event_stream:
                logger.warning("Bedrock Agent response did not contain a completion event stream.")
                return None
            
            # Iterate through the event stream chunks to build the full text response
            for event in event_stream:
                chunk = event.get('chunk')
                if chunk:
                    bytes_data = chunk.get('bytes')
                    if bytes_data:
                        completion_text += bytes_data.decode('utf-8')
            
            logger.info(f"Successfully received response from Bedrock Agent for Session: {session_id}")
            return completion_text
            
        except ClientError as e:
            logger.error(f"AWS ClientError querying Bedrock Agent: {str(e)}", exc_info=True)
            raise
        except Exception as e:
            logger.error(f"Unexpected error querying Bedrock Agent: {str(e)}", exc_info=True)
            raise
