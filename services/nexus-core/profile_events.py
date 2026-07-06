"""
Nexus Core — Broadcast do estado de perfis para todos os clientes.

Extraído de api_routes para ser compartilhado com quem mais troca o perfil ativo
(ex: SystemActionsPlugin via botão system.set_profile no deck) — persistência +
notificação + re-tema do device sempre andam juntos, num lugar só.
"""
from user_profile_store import save_profile_state, get_active_profile
from profile_theme import with_profile_theme


async def broadcast_profile_state(sio, ctx) -> None:
    """Persiste o estado e avisa todos os clientes Socket.IO conectados."""
    save_profile_state(ctx.user_profile_state)
    active = get_active_profile(ctx.user_profile_state)
    await sio.emit('user_profile_changed', {
        'state': ctx.user_profile_state,
        'active_profile': active,
    })
    # Re-emite o layout com o tema do (novo) perfil ativo para o device adaptar na
    # hora — sem isto a troca só refletiria na próxima operação de layout.
    if ctx.current_layout:
        await sio.emit('config_update', {'layout': with_profile_theme(ctx.current_layout, active)})
