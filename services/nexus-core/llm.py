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

async def get_action_from_history(history: list) -> dict:
    """
    Calls Gemini API with the available plugin schemas as tools,
    using a conversation history to maintain context.
    Returns the resolved function call data and any text response without executing it.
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
    Your task is to determine which of the provided tools (plugins) best satisfies the user's intent, based on the conversation history.
    
    CRITICAL RULES:
    1. You MUST NOT assume or guess default values for critical parameters that require absolute precision (e.g., the specific duration of a timer). If a critical parameter is missing, ask the user in plain text.
    2. However, for generic or broad requests (e.g., "create a media control", "show my system stats"), you SHOULD assume the best default configuration (like a "volume_slider" or a generic "pomodoro" timer) instead of asking overly specific clarifying questions.
    3. You MAY respond with plain text to converse with the user, clarify requests, or explain an action you are about to take.
    4. You MAY call a tool if the user's intent is clear and you have enough information to form a useful default widget.
    5. You MAY do both: respond with text AND call a tool simultaneously.
    
    KNOWN WORKING PUBLIC APIs for http_monitor (USE THESE, they are verified):
    - Bitcoin (USD): url="https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd", json_path="bitcoin.usd", unit="USD"
    - Ethereum (USD): url="https://api.coingecko.com/api/v3/simple/price?ids=ethereum&vs_currencies=usd", json_path="ethereum.usd", unit="USD"
    - Any crypto: CoinGecko pattern → https://api.coingecko.com/api/v3/simple/price?ids={coin_id}&vs_currencies={currency}, json_path="{coin_id}.{currency}"
    - USD/BRL (Dólar): url="https://economia.awesomeapi.com.br/json/last/USD-BRL", json_path="USDBRL.bid", unit="BRL"
    - EUR/BRL (Euro): url="https://economia.awesomeapi.com.br/json/last/EUR-BRL", json_path="EURBRL.bid", unit="BRL"
    - Any currency pair: AwesomeAPI pattern → https://economia.awesomeapi.com.br/json/last/{FROM}-{TO}, json_path="{FROM}{TO}.bid"
    - Weather/Temperature for any city: url="https://wttr.in/{city}?format=j1", json_path="current_condition[0].temp_C", unit="°C"
    - Weather humidity: url="https://wttr.in/{city}?format=j1", json_path="current_condition[0].humidity", unit="%"
    
    IMPORTANT: Use ONLY free public APIs that require NO authentication.
    NEVER use: OpenWeatherMap (requires API key), api.coindesk.com (discontinued), open-notify.org (discontinued), or ANY API with {API_KEY}, YOUR_API_KEY, or token placeholders in the URL.
    """
    
    contents = []
    for msg in history:
        role = msg.get('role', 'user')
        text = msg.get('content', '')
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
        
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.3,
            tools=gemini_tools
        ),
    )
    
    text_response = response.text if response.text else None
    fc_data = None
    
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
            
        fc_data = {
            "plugin": namespace,
            "action": action,
            "args": dict(fc.args) if fc.args else {}
        }
    else:
        if text_response:
            logger.info(f"Gemini responded with text only: {text_response}")
        else:
            logger.warning("Gemini failed to return a function call or text.")
            text_response = "Não consegui processar essa solicitação."

    return {
        "status": "success",
        "text_response": text_response,
        "function_call": fc_data
    }
