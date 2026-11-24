r"""Utilitário único de validação e requisição HTTP segura (proteção contra SSRF).

Usado por ``plugins/http_monitor.py``, ``plugins/weather.py`` e rotas de layout/configuração.

Separação de responsabilidades:
  - ``validate_url_syntax(url)``: validação estática/sintática SEM DNS (segura para
    edição offline em ``/api/update_config``, ``/api/widget/config``, ``rollback``/``redo``).
    Bloqueia esquemas fora de ``http``/``https``, barra invertida (``\``), credenciais
    (``@``/userinfo), ``localhost``/``*.localhost``, divergência entre ``urllib.parse`` e
    ``urllib3`` e literais IP não-globais (incluindo RFC 1918, loopback, link-local,
    CGNAT 100.64.0.0/10, multicast, IPv6 locais e formas numéricas/octais/hexadecimais).
  - ``safe_get_sync(...)``: validação sintática + resolução DNS com timeout em thread
    separada (rejeitando DNS indisponível ou qualquer IP não-global) + ``requests.get``
    com ``allow_redirects=False`` e bloqueio de respostas ``3xx``.

Risco residual documentado: como ``requests`` abre a conexão TCP a partir do hostname
original (para manter TLS/SNI padrão), um servidor DNS malicioso com TTL=0 ainda pode
tentar DNS rebinding entre a validação pré-requisição e a conexão efetiva.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import threading
import urllib.parse
from typing import Any, Callable

import requests
from urllib3.exceptions import LocationParseError
from urllib3.util import parse_url as urllib3_parse_url


DEFAULT_DNS_TIMEOUT_S = 3.0
_NUMERIC_HOST_RE = re.compile(r"^[0-9a-fA-FxX.]+$")


class UnsafeUrlError(ValueError):
    """URL bloqueada pela política anti-SSRF."""


class UrlResolutionError(UnsafeUrlError):
    """Falha ou timeout na resolução DNS da URL."""


class RedirectBlockedError(UnsafeUrlError):
    """Resposta HTTP 3xx bloqueada pela política anti-SSRF."""


def is_global_ip(raw_ip: str) -> bool:
    """Retorna True somente para endereços unicast globalmente roteáveis."""
    ip = ipaddress.ip_address(raw_ip)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


def _parse_ip_literal(hostname: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Detecta literais IPv4/IPv6 e formas alternativas IPv4 (decimal, octal, hex, curta)."""
    try:
        return ipaddress.ip_address(hostname)
    except ValueError:
        pass
    if _NUMERIC_HOST_RE.match(hostname):
        try:
            packed = socket.inet_aton(hostname)
            return ipaddress.IPv4Address(packed)
        except OSError:
            pass
    return None


def validate_url_syntax(url: str) -> tuple[str, str, int]:
    """Valida sintaticamente a URL sem fazer DNS (rejeita bypasses e literais não-globais)."""
    if not isinstance(url, str):
        raise UnsafeUrlError("URL inválida: esperado texto.")
    cleaned = url.strip()
    if not cleaned:
        raise UnsafeUrlError("URL inválida.")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise UnsafeUrlError("URL inválida: contém caracteres de controle ou espaços.")
    if "\\" in cleaned:
        raise UnsafeUrlError("URL bloqueada: barra invertida ('\\') não é permitida.")

    try:
        parsed = urllib.parse.urlsplit(cleaned)
        u3 = urllib3_parse_url(cleaned)
    except (ValueError, LocationParseError) as exc:
        raise UnsafeUrlError("URL malformada.") from exc

    scheme = (parsed.scheme or "").lower()
    u3_scheme = (u3.scheme or "").lower()
    if scheme not in ("http", "https") or u3_scheme != scheme:
        raise UnsafeUrlError("Esquema de URL não permitido: use apenas http:// ou https://.")

    if (
        "@" in (parsed.netloc or "")
        or parsed.username is not None
        or parsed.password is not None
        or u3.auth is not None
    ):
        raise UnsafeUrlError("URL bloqueada: credenciais na URL não são permitidas.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    u3_host = (u3.host or "").strip("[]").lower().rstrip(".")
    if not hostname or not u3_host or hostname != u3_host:
        raise UnsafeUrlError("URL bloqueada: hostname inválido ou ambíguo.")

    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise UnsafeUrlError("URL bloqueada: acesso a localhost não é permitido.")

    try:
        port = (443 if scheme == "https" else 80) if parsed.port is None else parsed.port
    except ValueError as exc:
        raise UnsafeUrlError("Porta de URL inválida.") from exc
    u3_port = (443 if scheme == "https" else 80) if u3.port is None else u3.port
    if port != u3_port or not (1 <= port <= 65535):
        raise UnsafeUrlError("Porta de URL inválida ou ambígua.")

    ip_literal = _parse_ip_literal(hostname)
    if ip_literal is not None and not is_global_ip(str(ip_literal)):
        raise UnsafeUrlError(
            "URL bloqueada: endereços locais, privados ou não públicos não são permitidos."
        )

    return cleaned, hostname, port


def resolve_public_ips_sync(
    hostname: str,
    port: int,
    *,
    dns_timeout: float = DEFAULT_DNS_TIMEOUT_S,
) -> list[str]:
    """Resolve DNS em thread daemon com timeout e exige que TODOS os IPs sejam globais."""
    ip_literal = _parse_ip_literal(hostname)
    if ip_literal is not None:
        ip_str = str(ip_literal)
        if not is_global_ip(ip_str):
            raise UnsafeUrlError(
                "URL bloqueada: endereços locais, privados ou não públicos não são permitidos."
            )
        return [ip_str]

    result_box: dict[str, Any] = {}
    done = threading.Event()

    def _lookup() -> None:
        try:
            result_box["addrinfos"] = socket.getaddrinfo(
                hostname, port, type=socket.SOCK_STREAM
            )
        except BaseException as exc:  # noqa: BLE001
            result_box["error"] = exc
        finally:
            done.set()

    worker = threading.Thread(target=_lookup, name="nexus-dns-lookup", daemon=True)
    worker.start()
    if not done.wait(timeout=dns_timeout):
        raise UrlResolutionError(f"Timeout ao resolver DNS para '{hostname}'.")

    if "error" in result_box:
        exc = result_box["error"]
        raise UrlResolutionError(f"Não foi possível resolver o host '{hostname}'.") from exc

    addrinfos = result_box.get("addrinfos") or []
    if not addrinfos:
        raise UrlResolutionError(f"Nenhum endereço IP encontrado para '{hostname}'.")

    validated_ips: list[str] = []
    for _family, _socktype, _proto, _canonname, sockaddr in addrinfos:
        ip_str = sockaddr[0]
        if "%" in ip_str:
            ip_str = ip_str.split("%", 1)[0]
        try:
            allowed = is_global_ip(ip_str)
        except ValueError as exc:
            raise UnsafeUrlError("URL bloqueada: endereço IP inválido.") from exc
        if not allowed:
            raise UnsafeUrlError(
                "URL bloqueada: endereços locais, privados ou não públicos não são permitidos."
            )
        if ip_str not in validated_ips:
            validated_ips.append(ip_str)

    return validated_ips


def validate_public_url(
    url: str,
    *,
    dns_timeout: float = DEFAULT_DNS_TIMEOUT_S,
) -> str:
    """Validação completa (sintaxe + DNS com timeout + todos os IPs globais)."""
    cleaned, hostname, port = validate_url_syntax(url)
    resolve_public_ips_sync(hostname, port, dns_timeout=dns_timeout)
    return cleaned


def validate_layout_urls_syntax(layout: dict | None) -> None:
    """Valida sintaticamente qualquer URL de widget no layout sem depender de DNS."""
    if not isinstance(layout, dict):
        return
    widgets = layout.get("widgets")
    if not isinstance(widgets, list):
        return
    for widget in widgets:
        if not isinstance(widget, dict):
            continue
        if "_url" in widget and widget.get("_url") is not None:
            validate_url_syntax(widget.get("_url"))
        elif widget.get("_source_plugin") == "http_monitor" and "_url" in widget:
            raise UnsafeUrlError("URL inválida no widget Monitor HTTP.")
        elif widget.get("type") == "weather" and "_url" in widget:
            raise UnsafeUrlError("URL inválida no widget de clima.")


def safe_get_sync(
    url: str,
    *,
    timeout: float = 8.0,
    requester: Callable[..., Any] = requests.get,
    dns_timeout: float = DEFAULT_DNS_TIMEOUT_S,
) -> Any:
    """Executa GET seguro: valida URL + DNS com timeout, proíbe redirects e bloqueia 3xx."""
    cleaned = validate_public_url(url, dns_timeout=dns_timeout)
    response = requester(cleaned, timeout=timeout, allow_redirects=False)
    status = getattr(response, "status_code", None)
    is_redir = (
        (isinstance(status, int) and 300 <= status < 400)
        or getattr(response, "is_redirect", False) is True
        or getattr(response, "is_permanent_redirect", False) is True
    )
    if is_redir:
        raise RedirectBlockedError(
            "Redirecionamentos HTTP não são permitidos por segurança."
        )
    return response
