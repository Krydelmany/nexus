import ast
import typing
import concurrent.futures
from logger import setup_logger

logger = setup_logger()

# The only standard library modules allowed to be imported
ALLOWED_IMPORTS = {
    'math',
    'datetime',
    'json',
    'typing'
}

def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    base_name = name.split('.')[0]
    if base_name not in ALLOWED_IMPORTS:
        raise ImportError(f"Import of module '{name}' is blocked by security policy.")
    return __import__(name, globals, locals, fromlist, level)

# Allowed builtins for the sandbox environment (Removed getattr, hasattr, type, object, issubclass)
ALLOWED_BUILTINS = {
    '__import__': safe_import,
    'abs': abs,
    'all': all,
    'any': any,
    'bin': bin,
    'bool': bool,
    'bytearray': bytearray,
    'bytes': bytes,
    'callable': callable,
    'chr': chr,
    'complex': complex,
    'dict': dict,
    'dir': dir,
    'divmod': divmod,
    'enumerate': enumerate,
    'filter': filter,
    'float': float,
    'format': format,
    'frozenset': frozenset,
    'hash': hash,
    'hex': hex,
    'id': id,
    'int': int,
    'isinstance': isinstance,
    'iter': iter,
    'len': len,
    'list': list,
    'map': map,
    'max': max,
    'min': min,
    'next': next,
    'oct': oct,
    'ord': ord,
    'pow': pow,
    'print': print,
    'property': property,
    'range': range,
    'repr': repr,
    'reversed': reversed,
    'round': round,
    'set': set,
    'slice': slice,
    'sorted': sorted,
    'str': str,
    'sum': sum,
    'tuple': tuple,
    'zip': zip,
    'False': False,
    'True': True,
    'None': None,
}

BLOCKED_CALLS = {'eval', 'exec', 'open', 'compile', '__import__', 'breakpoint', 'globals', 'locals', 'vars', 'dir'}

class SecurityVisitor(ast.NodeVisitor):
    def __init__(self):
        self.errors = []
        
    def visit_Import(self, node):
        for alias in node.names:
            if alias.name.split('.')[0] not in ALLOWED_IMPORTS:
                self.errors.append(f"Import of module '{alias.name}' is blocked by security policy.")
        self.generic_visit(node)
        
    def visit_ImportFrom(self, node):
        if node.module and node.module.split('.')[0] not in ALLOWED_IMPORTS:
            self.errors.append(f"Import from module '{node.module}' is blocked by security policy.")
        self.generic_visit(node)
        
    def visit_Call(self, node):
        if isinstance(node.func, ast.Name):
            if node.func.id in BLOCKED_CALLS:
                self.errors.append(f"Call to '{node.func.id}' is blocked by security policy.")
        self.generic_visit(node)
        
    def visit_Attribute(self, node):
        # Prevent access to dunder methods/attributes like __class__, __subclasses__
        if node.attr.startswith('__') and node.attr.endswith('__'):
            self.errors.append(f"Access to special attribute '{node.attr}' is blocked.")
        self.generic_visit(node)

def validate_code(code_str: str) -> typing.List[str]:
    """
    Parses the python code string into an AST and validates it against security policies.
    Returns a list of error messages. Empty list means the code is safe.
    """
    try:
        tree = ast.parse(code_str)
    except SyntaxError as e:
        return [f"Syntax Error: {str(e)}"]
        
    visitor = SecurityVisitor()
    visitor.visit(tree)
    return visitor.errors

def execute_safely(code_str: str, local_context: dict = None) -> dict:
    """
    Executes the given python code in a restricted sandbox environment.
    If local_context is provided, it acts as the initial local variables (e.g. passing arguments).
    Returns the updated local_context after execution, or raises an Exception.
    """
    errors = validate_code(code_str)
    if errors:
        error_msg = "\n".join(errors)
        logger.warning(f"Sandbox rejected code execution:\n{error_msg}")
        raise SecurityError(f"AST Sandbox Violation:\n{error_msg}")
        
    # Create the heavily restricted globals namespace
    safe_globals = {
        '__builtins__': ALLOWED_BUILTINS,
    }
    
    # We can inject some "safe" modules we manually import
    import math
    import datetime
    import json
    safe_globals['math'] = math
    safe_globals['datetime'] = datetime
    safe_globals['json'] = json
    
    safe_locals = local_context or {}
    
    if local_context and 'call_plugin' in local_context:
        safe_globals['call_plugin'] = local_context.pop('call_plugin')
        
    def _run():
        logger.info("Executing safe code within AST Sandbox...")
        exec(code_str, safe_globals, safe_locals)
        return safe_locals

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_run)
        try:
            return future.result(timeout=5.0)  # mata após 5s
        except concurrent.futures.TimeoutError:
            logger.error("Sandbox execution timed out after 5 seconds.")
            raise SecurityError("Execution timed out (5s limit exceeded).")
        except Exception as e:
            logger.error(f"Sandbox execution crashed: {str(e)}")
            raise e

class SecurityError(Exception):
    pass
