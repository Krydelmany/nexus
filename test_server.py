import socketio
import uvicorn

# Create a Socket.IO server
sio = socketio.AsyncServer(cors_allowed_origins='*', async_mode='asgi')

# Wrap with ASGI application
app = socketio.ASGIApp(sio)

@sio.event
async def connect(sid, environ):
    print(f"[Core] Client connected: {sid}")
    await sio.emit('hello', {'msg': 'Nexus conectado!'}, to=sid)

@sio.event
async def disconnect(sid):
    print(f"[Core] Client disconnected: {sid}")

if __name__ == '__main__':
    print("Starting Nexus Core Socket.IO Hello World test server...")
    uvicorn.run(app, host="0.0.0.0", port=8000)
