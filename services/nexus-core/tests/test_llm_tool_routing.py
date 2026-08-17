import asyncio
from types import SimpleNamespace

import llm


def _schema(name: str) -> dict:
    return {
        'name': name,
        'description': name,
        'parameters': {'type': 'OBJECT', 'properties': {}},
    }


def _tool_names(config) -> list[str]:
    if not config.tools:
        return []
    return [
        declaration.name
        for tool in config.tools
        for declaration in tool.function_declarations
    ]


def test_non_streaming_request_sends_only_selected_tools(monkeypatch):
    schemas = [_schema('timer_create'), _schema('weather_get')]
    captured = {}

    async def fake_generate_content(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            usage_metadata=SimpleNamespace(
                prompt_token_count=120,
                candidates_token_count=8,
            ),
            text='Qual duração você prefere?',
            function_calls=[],
        )

    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas,
        {
            'timer_create': ('timer', 'create'),
            'weather_get': ('weather', 'get'),
        },
    ))
    monkeypatch.setattr(llm.client.aio.models, 'generate_content', fake_generate_content)

    result = asyncio.run(llm.get_action_from_history([
        {'role': 'user', 'content': 'cria um timer'},
    ]))

    assert _tool_names(captured['config']) == ['timer_create']
    assert result['tools_sent'] == ['timer_create']


def test_streaming_conversation_sends_no_tools(monkeypatch):
    schemas = [_schema('timer_create'), _schema('weather_get')]
    captured = {}

    async def fake_generate_content_stream(**kwargs):
        captured.update(kwargs)

        async def chunks():
            yield SimpleNamespace(
                usage_metadata=SimpleNamespace(
                    prompt_token_count=80,
                    candidates_token_count=3,
                ),
                candidates=[SimpleNamespace(
                    content=SimpleNamespace(parts=[SimpleNamespace(
                        text='Bom dia!',
                        function_call=None,
                    )]),
                )],
            )

        return chunks()

    monkeypatch.setattr(llm, 'GEMINI_API_KEY', 'test-key')
    monkeypatch.setattr(llm, '_load_tool_schemas', lambda: (
        schemas,
        {
            'timer_create': ('timer', 'create'),
            'weather_get': ('weather', 'get'),
        },
    ))
    monkeypatch.setattr(
        llm.client.aio.models,
        'generate_content_stream',
        fake_generate_content_stream,
    )

    async def collect():
        return [item async for item in llm.stream_llm_response([
            {'role': 'user', 'content': 'bom dia! tudo bem por aí?'},
        ])]

    chunks = asyncio.run(collect())
    complete = chunks[-1]['result']

    assert captured['config'].tools is None
    assert complete['tools_sent'] == []
    assert complete['text_response'] == 'Bom dia!'
