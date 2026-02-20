import os
from pydantic import BaseModel, Field
from google import genai
from typing import List, Literal, Optional, Union
from logger import setup_logger
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
logger = setup_logger()

# Load API key from environment
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not set. AI generation will fail.")

client = genai.Client(api_key=GEMINI_API_KEY)

# Define the Pydantic schema that mirrors our TypeScript Widget schema
class ActionArgs(BaseModel):
    value: Optional[str] = Field(None, description="A generic value argument, like a slider's selected value")
    target: Optional[str] = Field(None, description="The specific target entity for the action")
    state: Optional[str] = Field(None, description="A state, such as 'on', 'off', 'toggle'")
    code: Optional[str] = Field(None, description="Python code string to be safely executed via the Nexus AST Sandbox")

class ActionPayload(BaseModel):
    command: str = Field(description="The command to execute, format 'namespace.action' (e.g., 'system.echo')")
    args: Optional[ActionArgs] = Field(default=None, description="Arguments for the command")

class BaseWidget(BaseModel):
    id: str = Field(description="Unique identifier for the widget")
    label: str = Field(description="Display label")
    action: ActionPayload

class ButtonWidget(BaseWidget):
    type: Literal['button'] = 'button'
    icon: Optional[str] = Field(None, description="An emoji icon string")

class SliderWidget(BaseWidget):
    type: Literal['slider'] = 'slider'
    min: int = Field(0)
    max: int = Field(100)
    value: int = Field(50)

class TextWidget(BaseWidget):
    type: Literal['text'] = 'text'
    content: str = Field(description="The text content to display")
    action: ActionPayload = Field(default_factory=lambda: ActionPayload(command="none.none"))

WidgetType = Union[ButtonWidget, SliderWidget, TextWidget]

class DeviceLayout(BaseModel):
    columns: int = Field(description="Number of columns in the grid layout (2, 3, or 4)")
    widgets: List[WidgetType]

class LayoutResponse(BaseModel):
    version: str = "1.0"
    layout: DeviceLayout

async def generate_layout_from_prompt(prompt: str) -> dict:
    """
    Calls the Gemini API to generate a DeviceLayout JSON based on the user prompt.
    Uses Structured Outputs to guarantee schema adherence.
    """
    if not GEMINI_API_KEY:
        raise ValueError("Gemini API key is not configured.")
        
    system_prompt = """
    You are an expert UI designer and automation engineer for the Nexus IoT system.
    Generate a JSON layout for a touch interface based on the user's request.
    You must use the provided JSON schema.
    Available widget types: 'button', 'slider', 'text'.
    
    If the user's request requires backend logic, use 'ai.execute' for 'action.command' and write safe python code inside 'action.args.code' to fulfill the logic. 
    The python code will run in a sandbox. You can use 'math', 'datetime', and 'json'.
    CRITICAL: For IoT actions (like turning off lights, playing media), DO NOT USE os or sys. The sandbox cannot access them.
    Instead, use the injected `call_plugin('namespace.action', args_dict)` function.
    Example code snippet: 
    ```python
    call_plugin('system.echo', {'msg': 'Hello'})
    output = "Echo sent"
    ```
    Store the final result you wish to print or return in a variable named 'output'.
    """
    
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents=prompt,
        config=genai.types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=LayoutResponse,
            temperature=0.7,
        ),
    )
    
    # The response.text is guaranteed to be a JSON string matching LayoutResponse
    import json
    return json.loads(response.text)
