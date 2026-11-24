"""
Layout Store - Persistência do current_layout em JSON no disco

Este módulo gerencia a persistência do estado do layout para que
configurações sobrevivam a reinicializações do servidor.

Decisões de Design:
- Atomic writes: Escreve em .tmp → renomeia (previne corrupção)
- Backup automático: Mantém layout.json.bak como fallback
- Validação: Verifica estrutura antes de retornar
- Graceful degradation: Retorna None se arquivo não existe/inválido
- Migração automática: Widgets sem posição recebem auto-posicionamento
"""

import json
import os
import shutil
from datetime import datetime
from typing import Optional, Dict, Any
import activity_log
from logger import setup_logger

logger = setup_logger()

# Caminho do arquivo de layout (relativo ao diretório deste arquivo)
LAYOUT_FILE = os.path.join(os.path.dirname(__file__), "layout.json")
LAYOUT_BACKUP = LAYOUT_FILE + ".bak"
LAYOUT_HISTORY_FILE = os.path.join(os.path.dirname(__file__), "layout_history.json")
LAYOUT_REDO_FILE = os.path.join(os.path.dirname(__file__), "layout_redo.json")

MAX_HISTORY_ENTRIES = 20
_history_seq = 0   # contador monotônico em memória (reinicia a cada restart, mas seq persiste no arquivo)


# ---------------------------------------------------------------------------
# Histórico de layout (rollback)
# ---------------------------------------------------------------------------

def push_history(layout: Dict[str, Any], summary: str = '', operation: str = '') -> None:
    """
    Persiste um snapshot do layout atual no histórico (estado ANTES da próxima mudança).
    Mantém no máximo MAX_HISTORY_ENTRIES entradas (FIFO).
    """
    global _history_seq
    try:
        entries = _load_history_raw()
        # Determina próximo seq
        last_seq = entries[-1]['seq'] if entries else 0
        _history_seq = last_seq + 1

        entry = {
            'seq': _history_seq,
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'summary': summary,
            'operation': operation,
            'layout': layout,
        }
        entries.append(entry)

        # Truncar ao limite
        if len(entries) > MAX_HISTORY_ENTRIES:
            entries = entries[-MAX_HISTORY_ENTRIES:]

        _write_history(entries)
        logger.debug(f"Histórico: {len(entries)} entradas (seq {_history_seq}) — '{summary or operation}'")
    except Exception as e:
        logger.exception('Erro ao salvar histórico')


def load_history() -> list[Dict[str, Any]]:
    """
    Retorna a lista de entradas do histórico sem o campo 'layout' (apenas metadados).
    Útil para o endpoint GET /api/layout/history.
    """
    entries = _load_history_raw()
    return [
        {k: v for k, v in e.items() if k != 'layout'}
        for e in entries
    ]


def redo_count() -> int:
    return len(_load_redo_raw())


def clear_redo_history() -> None:
    _write_redo([])


def peek_rollback_layout(steps: int = 1) -> Optional[Dict[str, Any]]:
    """Retorna o layout alvo de rollback sem alterar os arquivos de histórico/redo."""
    steps = max(1, min(steps, MAX_HISTORY_ENTRIES))
    try:
        entries = _load_history_raw()
        if len(entries) < steps:
            return None
        return entries[-steps].get('layout')
    except Exception:
        logger.exception('Erro ao inspecionar histórico para rollback')
        return None


def peek_redo_layout() -> Optional[Dict[str, Any]]:
    """Retorna o layout alvo de redo sem alterar os arquivos de histórico/redo."""
    try:
        entries = _load_redo_raw()
        if not entries:
            return None
        return entries[-1].get('layout')
    except Exception:
        logger.exception('Erro ao inspecionar pilha de redo')
        return None


def rollback_layout(steps: int = 1) -> Optional[Dict[str, Any]]:
    """
    Desfaz as últimas `steps` operações restaurando o snapshot correspondente.

    Remove as `steps` entradas mais recentes do histórico e retorna o layout
    da entrada que ficou no topo. Se não há entradas suficientes, retorna None.

    Returns:
        Layout restaurado, ou None se histórico insuficiente.
    """
    steps = max(1, min(steps, MAX_HISTORY_ENTRIES))
    try:
        entries = _load_history_raw()
        if len(entries) < steps:
            logger.warning(f"Rollback de {steps} passo(s) solicitado, mas histórico tem só {len(entries)} entradas.")
            return None

        # A entry que vamos restaurar é a que ficará no topo após remover `steps`
        # entries[-steps] = estado de `steps` operações atrás
        target_entry = entries[-steps]
        restored_layout = target_entry['layout']

        current_layout = _load_from_file(LAYOUT_FILE)
        if current_layout is None:
            return None

        # O último estado desfeito deve ser o primeiro a ser refeito.
        redo_entries = _load_redo_raw()
        intermediate_states = entries[-steps + 1:] if steps > 1 else []
        redo_entries.extend(
            [{'layout': current_layout}]
            + [{'layout': entry['layout']} for entry in reversed(intermediate_states)]
        )
        _write_redo(redo_entries[-MAX_HISTORY_ENTRIES:])

        # Remove as entradas mais recentes (as que estamos desfazendo)
        trimmed = entries[:-steps]
        _write_history(trimmed)

        logger.info(
            f"Rollback {steps} passo(s): restaurando seq {target_entry['seq']} — "
            f"'{target_entry.get('summary', '')}'"
        )
        return restored_layout

    except Exception as e:
        logger.exception('Erro no rollback')
        return None


def redo_layout() -> Optional[Dict[str, Any]]:
    """Restaura o estado mais recente desfeito, preservando o caminho de undo."""
    try:
        entries = _load_redo_raw()
        if not entries:
            return None
        current_layout = _load_from_file(LAYOUT_FILE)
        if current_layout is None:
            return None

        target = entries.pop()['layout']
        _write_redo(entries)
        push_history(current_layout, summary='Operação refeita', operation='redo')
        return target
    except Exception as e:
        logger.exception('Erro no redo')
        return None


def _load_history_raw() -> list[Dict[str, Any]]:
    """Carrega todas as entradas do histórico (incluindo layout). Retorna [] em caso de erro."""
    if not os.path.exists(LAYOUT_HISTORY_FILE):
        return []
    try:
        with open(LAYOUT_HISTORY_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data.get('entries', [])
    except Exception as e:
        logger.exception('Erro ao ler histórico')
        return []


def _write_history(entries: list) -> None:
    """Escrita atômica do arquivo de histórico."""
    data = {'version': '1.0', 'entries': entries}
    tmp = LAYOUT_HISTORY_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, LAYOUT_HISTORY_FILE)


def _load_redo_raw() -> list[Dict[str, Any]]:
    if not os.path.exists(LAYOUT_REDO_FILE):
        return []
    try:
        with open(LAYOUT_REDO_FILE, 'r', encoding='utf-8') as f:
            return json.load(f).get('entries', [])
    except Exception as e:
        logger.exception('Erro ao ler redo')
        return []


def _write_redo(entries: list[Dict[str, Any]]) -> None:
    tmp = LAYOUT_REDO_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'version': '1.0', 'entries': entries}, f, ensure_ascii=False)
    os.replace(tmp, LAYOUT_REDO_FILE)


# ---------------------------------------------------------------------------
# Persistência principal do layout
# ---------------------------------------------------------------------------

def save_layout(layout: Dict[str, Any], summary: str = '', operation: str = '', _skip_history: bool = False) -> bool:
    """
    Salva o layout no disco de forma atômica com backup automático.
    
    Args:
        layout: Dicionário contendo 'widgets' e 'columns'
    
    Returns:
        True se salvou com sucesso, False caso contrário
    
    Implementação:
        1. Valida que layout tem estrutura mínima
        2. Cria backup do arquivo anterior (se existir)
        3. Escreve em arquivo temporário
        4. Renomeia atomicamente (previne corrupção)
    """
    if not layout:
        logger.warning("Tentativa de salvar layout vazio/None. Ignorando.")
        return False
    
    # Validação básica: layout deve ter 'widgets'
    if 'widgets' not in layout:
        logger.error(f"Layout inválido: falta campo 'widgets'. Layout: {layout}")
        return False
    
    try:
        # Snapshot do layout atual para histórico (antes de sobrescrever)
        if not _skip_history and os.path.exists(LAYOUT_FILE):
            current = _load_from_file(LAYOUT_FILE)
            if current is not None:
                clear_redo_history()
                push_history(current, summary=summary, operation=operation)

        # Cria backup do layout anterior (se existir)
        if os.path.exists(LAYOUT_FILE):
            shutil.copy2(LAYOUT_FILE, LAYOUT_BACKUP)
            logger.debug('Backup criado: %s', LAYOUT_BACKUP)
        
        # Prepara dados para salvar (adiciona metadata)
        data = {
            "version": "1.0",
            "layout": layout,
            "last_updated": datetime.utcnow().isoformat() + "Z"
        }
        
        # Atomic write: Escreve em arquivo temporário
        tmp_file = LAYOUT_FILE + ".tmp"
        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        # Renomeia (operação atômica no filesystem)
        os.replace(tmp_file, LAYOUT_FILE)
        
        widgets_count = len(layout.get('widgets', []))
        logger.info('Layout salvo com sucesso (%s widgets)', widgets_count)
        # Diário de atividade: só mudanças nomeadas (checkpoints do runtime não têm operação).
        activity_log.record_layout_change(operation, summary)
        return True
        
    except Exception as e:
        logger.error(f"Erro ao salvar layout: {str(e)}")
        return False


def load_layout() -> Optional[Dict[str, Any]]:
    """
    Carrega o layout do disco com fallback para backup.
    
    Returns:
        Dicionário do layout se encontrado e válido, None caso contrário
    
    Comportamento:
        1. Tenta carregar layout.json
        2. Se falhar, tenta layout.json.bak
        3. Se ambos falharem, retorna None (graceful degradation)
    """
    # Tenta carregar arquivo principal
    layout = _load_from_file(LAYOUT_FILE)
    if layout is not None:
        return layout
    
    # Fallback: tenta backup
    logger.warning('Layout principal não encontrado/inválido. Tentando backup...')
    layout = _load_from_file(LAYOUT_BACKUP)
    if layout is not None:
        logger.info("Layout recuperado do backup")
        # Restaura backup como arquivo principal
        save_layout(layout)
        return layout
    
    # Nenhum arquivo válido encontrado
    logger.info("Nenhum layout salvo encontrado. Iniciando com layout vazio.")
    return None


def _load_from_file(filepath: str) -> Optional[Dict[str, Any]]:
    """
    Carrega e valida JSON de um arquivo específico.
    
    Args:
        filepath: Caminho completo do arquivo
    
    Returns:
        Layout se válido, None caso contrário
    """
    if not os.path.exists(filepath):
        logger.debug('Arquivo não existe: %s', filepath)
        return None
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Validação básica da estrutura
        if not isinstance(data, dict):
            logger.error('JSON inválido em %s: não é um objeto', filepath)
            return None
        
        layout = data.get('layout')
        if not layout:
            logger.error("JSON inválido em %s: falta campo 'layout'", filepath)
            return None
        
        if 'widgets' not in layout:
            logger.error("Layout inválido em %s: falta campo 'widgets'", filepath)
            return None
        
        # Migração: garante que todos os widgets tenham posição explícita
        layout = _normalize_positions(layout)
        layout = _translate_default_labels(layout)

        widgets_count = len(layout.get('widgets', []))
        last_updated = data.get('last_updated', 'unknown')
        logger.info(
            'Layout carregado de %s (%s widgets, última atualização: %s)',
            filepath, widgets_count, last_updated,
        )
        
        return layout
        
    except json.JSONDecodeError as e:
        logger.error(f"JSON corrompido em {filepath}: {str(e)}")
        return None
    except Exception as e:
        logger.error(f"Erro ao ler {filepath}: {str(e)}")
        return None


def _normalize_positions(layout: Dict[str, Any]) -> Dict[str, Any]:
    """
    Garante que todos os widgets tenham posições explícitas (gridColumn, gridRow).
    Widgets sem posição recebem auto-posicionamento.
    """
    from layout_ops import normalize_widget_positions
    
    widgets = layout.get('widgets', [])
    needs_migration = any(
        w.get('gridColumn') is None or w.get('gridRow') is None
        for w in widgets
    )
    
    if needs_migration:
        logger.info(f"Migrando layout: {len(widgets)} widgets sem posição explícita receberão auto-posicionamento")
        layout = normalize_widget_positions(layout)
    
    return layout


# Nomes padrão antigos, em inglês, que os plugins davam aos widgets. Só o nome
# EXATO do padrão é traduzido: um nome escolhido pela pessoa nunca muda.
LEGACY_DEFAULT_LABELS: Dict[str, Dict[str, str]] = {
    'media_player': {'Media Player': 'Mídia'},
    'system_monitor': {'System Monitor': 'Monitor do sistema'},
    'stat': {'HTTP Monitor': 'Monitor web'},
}


def _translate_default_labels(layout: Dict[str, Any]) -> Dict[str, Any]:
    """Troca os nomes padrão em inglês de layouts salvos antes da tradução."""
    for widget in layout.get('widgets', []):
        if not isinstance(widget, dict):
            continue
        new_label = LEGACY_DEFAULT_LABELS.get(widget.get('type'), {}).get(widget.get('label'))
        if new_label:
            widget['label'] = new_label
    return layout


def clear_layout() -> bool:
    """
    Remove o arquivo de layout (útil para testes ou reset manual).
    
    Returns:
        True se removeu com sucesso ou arquivo não existia, False em erro
    """
    try:
        if os.path.exists(LAYOUT_FILE):
            os.remove(LAYOUT_FILE)
            logger.info('Layout removido: %s', LAYOUT_FILE)
        
        if os.path.exists(LAYOUT_BACKUP):
            os.remove(LAYOUT_BACKUP)
            logger.info('Backup removido: %s', LAYOUT_BACKUP)
        
        return True
    except Exception as e:
        logger.error(f"Erro ao limpar layout: {str(e)}")
        return False
