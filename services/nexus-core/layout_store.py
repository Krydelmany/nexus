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
from logger import setup_logger

logger = setup_logger()

# Caminho do arquivo de layout (relativo ao diretório deste arquivo)
LAYOUT_FILE = os.path.join(os.path.dirname(__file__), "layout.json")
LAYOUT_BACKUP = LAYOUT_FILE + ".bak"


def save_layout(layout: Dict[str, Any]) -> bool:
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
        # Cria backup do layout anterior (se existir)
        if os.path.exists(LAYOUT_FILE):
            shutil.copy2(LAYOUT_FILE, LAYOUT_BACKUP)
            logger.debug(f"Backup criado: {LAYOUT_BACKUP}")
        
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
        logger.info(f"✅ Layout salvo com sucesso ({widgets_count} widgets)")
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
    logger.warning(f"Layout principal não encontrado/inválido. Tentando backup...")
    layout = _load_from_file(LAYOUT_BACKUP)
    if layout is not None:
        logger.info("✅ Layout recuperado do backup")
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
        logger.debug(f"Arquivo não existe: {filepath}")
        return None
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Validação básica da estrutura
        if not isinstance(data, dict):
            logger.error(f"JSON inválido em {filepath}: não é um objeto")
            return None
        
        layout = data.get('layout')
        if not layout:
            logger.error(f"JSON inválido em {filepath}: falta campo 'layout'")
            return None
        
        if 'widgets' not in layout:
            logger.error(f"Layout inválido em {filepath}: falta campo 'widgets'")
            return None
        
        # Migração: garante que todos os widgets tenham posição explícita
        layout = _normalize_positions(layout)
        
        widgets_count = len(layout.get('widgets', []))
        last_updated = data.get('last_updated', 'unknown')
        logger.info(f"✅ Layout carregado de {filepath} ({widgets_count} widgets, última atualização: {last_updated})")
        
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


def clear_layout() -> bool:
    """
    Remove o arquivo de layout (útil para testes ou reset manual).
    
    Returns:
        True se removeu com sucesso ou arquivo não existia, False em erro
    """
    try:
        if os.path.exists(LAYOUT_FILE):
            os.remove(LAYOUT_FILE)
            logger.info(f"Layout removido: {LAYOUT_FILE}")
        
        if os.path.exists(LAYOUT_BACKUP):
            os.remove(LAYOUT_BACKUP)
            logger.info(f"Backup removido: {LAYOUT_BACKUP}")
        
        return True
    except Exception as e:
        logger.error(f"Erro ao limpar layout: {str(e)}")
        return False
