# api_tools.py
import sys
import os

_PROMPTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")

def _read_prompt(filename):
    path = os.path.join(_PROMPTS_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    content = "".join(line for line in lines if not line.startswith("# Description:"))
    return content.strip()

# Simple in-memory cache decorator
def memory_cache(func):
    cache = {}
    def wrapper(*args, **kwargs):
        # Create a simple cache key from arguments
        key = (args, tuple(sorted(kwargs.items())))
        if key in cache:
            # Print cache hit details to terminal (in gray color)
            sys.stdout.write(f"\033[90m[API Cache] HIT - Retrieving '{func.__name__}' from memory cache.\033[0m\n")
            sys.stdout.flush()
            return cache[key]
        
        # Print cache miss details to terminal (in yellow color)
        sys.stdout.write(f"\033[93m[API Cache] MISS - Fetching '{func.__name__}' from simulated API...\033[0m\n")
        sys.stdout.flush()
        
        result = func(*args, **kwargs)
        cache[key] = result
        return result
    wrapper.cache = cache
    return wrapper

@memory_cache
def get_core_prompt():
    return _read_prompt("core.txt")

@memory_cache
def get_boas_vindas():
    return _read_prompt("boas_vindas.txt")

@memory_cache
def get_eventos_disponiveis():
    return _read_prompt("eventos_disponiveis.txt")

@memory_cache
def get_informacoes_usuario():
    return _read_prompt("informacoes_usuario.txt")

@memory_cache
def get_informacoes_sistema():
    return _read_prompt("informacoes_sistema.txt")

@memory_cache
def get_eventos_participante():
    return _read_prompt("eventos_participante.txt")

@memory_cache
def get_atividades_realizadas():
    return _read_prompt("atividades_realizadas.txt")

@memory_cache
def get_analise_evento_especifico():
    return _read_prompt("analise_evento_especifico.txt")

# Tool registry mapping tool names to their description and fetch function
TOOL_REGISTRY = {
    "boas_vindas": {
        "description": "Use when greeting the user, saying hello, or welcoming them.",
        "fetch_func": get_boas_vindas
    },
    "eventos_disponiveis": {
        "description": "Use when the user asks about available, upcoming, or existing events, conferences, or workshops.",
        "fetch_func": get_eventos_disponiveis
    },
    "informacoes_usuario": {
        "description": "Use when the user asks about themselves, their profile, their running statistics, recent activities, performance data, or when answering a training or running suggestion requires knowing the user's current fitness data.",
        "fetch_func": get_informacoes_usuario
    },
    "informacoes_sistema": {
        "description": "Use when the user asks about system status, current environment, date/time, or technical specs.",
        "fetch_func": get_informacoes_sistema
    },
    "eventos_participante": {
        "description": "Use when the user asks about their active challenges, progress, remaining distance, rankings, goals, or when answering a training or running suggestion requires knowing how much is left to complete a challenge.",
        "fetch_func": get_eventos_participante
    },
    "atividades_realizadas": {
        "description": "Use when the user asks about their history, past challenges, completed activities, or past performance.",
        "fetch_func": get_atividades_realizadas
    },
    "analise_evento_especifico": {
        "description": "Use when the user asks for analytics, statistics, ratings, or feedback about specific events.",
        "fetch_func": get_analise_evento_especifico
    }
}

def clear_all_caches():
    """Clears the memory cache of all tools and the core prompt."""
    get_core_prompt.cache.clear()
    for tool_name, data in TOOL_REGISTRY.items():
        data["fetch_func"].cache.clear()
