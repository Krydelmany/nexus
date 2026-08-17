"""
Nexus Core — Linter de design-time para HTML gerado pelo LLM.

Checagens estáticas (sem LLM, sem rede) sobre o HTML do ai_dynamic, rodadas ANTES
da aprovação humana. O objetivo é pegar problemas que QUEBRAM ou SOMEM no device
sem dar erro — falhas silenciosas que o usuário só descobre olhando a tela.

Filosofia: só alta confiança. NÃO checamos estética (cor/fonte são deliberadamente
livres em temas — o terminal usa #00FF41, o glassmorphism usa rgba próprio), porque
isso geraria falso-positivo. Checamos o que o iframe `sandbox="allow-scripts"`
(sem `allow-same-origin`, sem rede) torna inválido, mais "conteúdo vazio".

Retorna lista de avisos legíveis (não bloqueia a criação) — exibida no modal de
aprovação e usada como gatilho da auto-crítica condicional.
"""
import re

# APIs que o sandbox do iframe bloqueia: usá-las lança exceção ou vira no-op
# silencioso → o widget "morre" sem aviso visível.
_FORBIDDEN_APIS: dict[str, str] = {
    'fetch(':         "fetch() não funciona no iframe (sandbox sem rede) — dados externos via http_monitor/weather",
    'xmlhttprequest': "XMLHttpRequest não funciona no iframe (sandbox sem rede)",
    'localstorage':   "localStorage lança SecurityError no iframe (sandbox sem same-origin) — use nexus_state_save/nexus_state_restore",
    'sessionstorage': "sessionStorage lança SecurityError no iframe (sandbox sem same-origin) — use nexus_state_save/nexus_state_restore",
}

# Rolagem: device é touch fixo; o que não couber fica invisível (não rola).
_OVERFLOW_RE = re.compile(r'overflow(?:-[xy])?\s*:\s*(?:auto|scroll)', re.IGNORECASE)

# Recursos externos: o iframe não tem rede, então não carregam.
_EXTERNAL_IMG_RE = re.compile(r'<img[^>]+src\s*=\s*["\']\s*https?://', re.IGNORECASE)
_EXTERNAL_URL_RE = re.compile(r'url\(\s*["\']?\s*https?://', re.IGNORECASE)

# Blocos <style>/<script> são removidos antes de checar "conteúdo visível",
# senão o CSS interno seria contado como texto e mascararia um body vazio.
_STRIP_RE = re.compile(r'<(style|script)\b[^>]*>.*?</\1\s*>', re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r'<[^>]+>')
# Tags que já constituem conteúdo visual mesmo sem texto.
_VISUAL_TAG_RE = re.compile(r'<(svg|canvas|img|input|button|progress|video)\b', re.IGNORECASE)


def lint_html(html: str) -> list[str]:
    """
    Analisa o HTML e retorna avisos de alta confiança (lista vazia = sem problemas).

    Não levanta exceção e não bloqueia — é informativo. As mensagens vão para o
    modal de aprovação no desktop e podem disparar a auto-crítica condicional.
    """
    if not html or not html.strip():
        return ["HTML vazio."]

    warnings: list[str] = []
    low = html.lower()

    # 1. Rolagem proibida (touch fixo)
    if _OVERFLOW_RE.search(html):
        warnings.append(
            "overflow:auto/scroll detectado — o device é um painel de toque fixo e não rola; "
            "o conteúdo que passar do tamanho fica invisível. Use um size maior ou mostre menos itens."
        )

    # 2. APIs bloqueadas pelo sandbox (falham em silêncio)
    for needle, msg in _FORBIDDEN_APIS.items():
        if needle in low:
            warnings.append(msg)

    # 3. Recursos externos (iframe sem rede)
    if _EXTERNAL_IMG_RE.search(html):
        warnings.append(
            "<img> com URL externa (http) não carrega no iframe sem rede — use SVG inline ou "
            "a thumbnail_b64 fornecida via postMessage."
        )
    if _EXTERNAL_URL_RE.search(html):
        warnings.append("url(http...) externo em CSS não carrega no iframe sem rede.")

    # 4. Conteúdo visível (CONTEÚDO OBRIGATÓRIO — widget sem nada é inútil)
    stripped = _STRIP_RE.sub('', html)
    text_only = _TAG_RE.sub('', stripped).strip()
    has_text = bool(text_only)
    has_visual = bool(_VISUAL_TAG_RE.search(stripped))
    if not has_text and not has_visual:
        warnings.append(
            "nenhum conteúdo visível detectado (sem texto, SVG, canvas ou controle) — "
            "o widget pode renderizar vazio."
        )

    return warnings
