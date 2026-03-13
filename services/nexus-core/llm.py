import os
from google import genai
from google.genai import types
from logger import setup_logger
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
logger = setup_logger()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not set. AI generation will fail.")

client = genai.Client(api_key=GEMINI_API_KEY)

async def get_action_from_prompt(prompt: str) -> dict:
    """
    Calls Gemini API with the available plugin schemas as tools.
    Returns the resolved function call data without executing it.
    """
    if not GEMINI_API_KEY:
        raise ValueError("Gemini API key is not configured.")
        
    # Dynamically load tool schemas
    from plugins import AVAILABLE_PLUGINS
    schemas = []
    
    for PluginClass in AVAILABLE_PLUGINS:
        plugin_instance = PluginClass()
        schema = plugin_instance.get_tool_schema()
        if schema:
            schemas.append(schema)
            
    # Wrap in google genai Tool structure
    gemini_tools = [types.Tool(function_declarations=schemas)] if schemas else None

    system_prompt = """
    You are the central intelligence coordinator for the Nexus IoT system.
    The user will provide you with a command or intent.
    Your sole task is to determine which of the provided tools (plugins) best satisfies the user's intent.
    You MUST call exactly one tool. Do not respond with plain text.
    Extract the necessary parameters from the user's prompt and call the appropriate function.
    """
    
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.3,
            tools=gemini_tools
        ),
    )
    
    if response.function_calls:
        fc = response.function_calls[0]
        logger.info(f"Gemini chose tool: {fc.name} with args: {fc.args}")
        
        # We need to map back the tool name to <namespace>.<action>.
        parts = fc.name.split('_')
        if len(parts) >= 2:
            action = parts[-1]
            namespace = '_'.join(parts[:-1])
        else:
            namespace = fc.name
            action = "execute"
            
        return {
            "status": "success",
            "plugin": namespace,
            "action": action,
            "args": dict(fc.args) if fc.args else {}
        }
    else:
        logger.warning("Gemini failed to return a function call. Text returned: " + str(response.text))
        return {
            "status": "error",
            "message": "AI could not determine an appropriate action."
        }
