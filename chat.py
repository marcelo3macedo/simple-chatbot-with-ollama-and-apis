#!/usr/bin/env python3
import argparse
import json
import sys
import urllib.request
import urllib.error

# Import the mock API tools and cache manager
from api_tools import TOOL_REGISTRY, get_core_prompt, clear_all_caches

# ANSI Color Codes for terminal UI
COLOR_RESET = "\033[0m"
COLOR_BOLD = "\033[1m"
COLOR_SYSTEM = "\033[93m"  # Yellow
COLOR_USER = "\033[92m"    # Green
COLOR_AI = "\033[96m"      # Cyan
COLOR_ERROR = "\033[91m"   # Red
COLOR_GRAY = "\033[90m"    # Gray

def print_color(text, color, end="\n", flush=False):
    """Prints text in the specified ANSI color."""
    sys.stdout.write(f"{color}{text}{COLOR_RESET}{end}")
    if flush:
        sys.stdout.flush()

def display_help():
    """Displays the list of available commands."""
    print_color("\nAvailable Commands:", COLOR_BOLD)
    print_color("  /help              - Show this help menu", COLOR_SYSTEM)
    print_color("  /exit or /quit     - Exit the chat session", COLOR_SYSTEM)
    print_color("  /memory            - View current conversation memory (last 10 messages)", COLOR_SYSTEM)
    print_color("  /system            - Display current prompt configuration and active modules", COLOR_SYSTEM)
    print_color("  /system reload     - Invalidate and clear all API memory caches", COLOR_SYSTEM)
    print_color("  /system <file.txt> - Switch to loading a static system prompt from a local text file", COLOR_SYSTEM)
    print_color("  /clear             - Clear current conversation memory", COLOR_SYSTEM)
    print()

def display_memory(history):
    """Displays the current messages in the sliding memory window."""
    if not history:
        print_color("\n[Memory is currently empty]", COLOR_GRAY)
        return
    
    print_color(f"\n--- Conversation Memory ({len(history)}/10 messages in sliding window) ---", COLOR_BOLD + COLOR_SYSTEM)
    for idx, msg in enumerate(history, 1):
        role = msg["role"].capitalize()
        color = COLOR_USER if msg["role"] == "user" else COLOR_AI
        print_color(f"[{idx}] {role}:", COLOR_BOLD + color, end=" ")
        print(msg["content"])
    print_color("-" * 55, COLOR_SYSTEM)
    print()

def detect_intent(api_url, model, user_message, history, modules):
    """Asks Ollama to classify user intent and return a list of relevant modules."""
    if not modules:
        return []
        
    module_descriptions = []
    for name, data in modules.items():
        module_descriptions.append(f"- {name}: {data['description']}")
    
    modules_list_str = "\n".join(module_descriptions)
    
    # Format recent context for classifier
    history_context = ""
    if history:
        history_context = "Recent conversation context:\n"
        for msg in history[-4:]:  # look at last 4 turns
            role = msg["role"].upper()
            history_context += f"{role}: {msg['content']}\n"
        history_context += "\n"
        
    classification_prompt = (
        "You are an intent classifier. Analyze the user's message (in the context of the recent conversation) "
        "and select which information modules are NEEDED to give a good answer. You must respond ONLY with a "
        "comma-separated list of the relevant module names. Do not include any explanation or extra text.\n\n"
        f"Available modules:\n{modules_list_str}\n\n"
        "Rules:\n"
        "1. Select ONLY from the list of available modules.\n"
        "2. Think about what data is REQUIRED to answer well, even if the user did not explicitly mention those topics.\n"
        "3. If none of the modules are relevant, reply with 'none'.\n"
        "4. Reply format example: module_a, module_b\n\n"
        f"{history_context}"
        f"Current User Message: \"{user_message}\"\n"
        "Selection:"
    )
    
    data = {
        "model": model,
        "messages": [{"role": "user", "content": classification_prompt}],
        "stream": False
    }
    
    req = urllib.request.Request(
        f"{api_url}/api/chat",
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    
    try:
        with urllib.request.urlopen(req) as response:
            res = json.loads(response.read().decode("utf-8"))
            content = res.get("message", {}).get("content", "").strip()
            
            # Clean response to list of modules
            if content.lower() == "none" or not content:
                return []
            
            selected = [item.strip() for item in content.split(",") if item.strip()]
            # Filter only valid modules
            valid_selected = [name for name in selected if name in modules]
            return valid_selected
    except Exception:
        # If classification fails, gracefully return empty list
        return []

def stream_chat(api_url, model, system_prompt, history):
    """Sends the conversation history to Ollama and streams the response."""
    payload_messages = []
    if system_prompt:
        payload_messages.append({"role": "system", "content": system_prompt})
    
    payload_messages.extend(history)

    data = {
        "model": model,
        "messages": payload_messages,
        "stream": True
    }

    req = urllib.request.Request(
        f"{api_url}/api/chat",
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    full_response = ""
    print_color("\nAssistant > ", COLOR_BOLD + COLOR_AI, end="", flush=True)

    try:
        with urllib.request.urlopen(req) as response:
            for line in response:
                if line:
                    chunk = json.loads(line.decode("utf-8"))
                    content = chunk.get("message", {}).get("content", "")
                    full_response += content
                    print_color(content, COLOR_AI, end="", flush=True)
        print("\n")
        return full_response
    except urllib.error.URLError as e:
        print_color(f"\nConnection Error: Failed to connect to Ollama at {api_url}.", COLOR_ERROR)
        print_color("Please ensure Ollama is running and accessible.", COLOR_ERROR)
        print_color(f"Details: {e.reason}", COLOR_GRAY)
        return None
    except Exception as e:
        print_color(f"\nAn error occurred: {e}", COLOR_ERROR)
        return None

def main():
    parser = argparse.ArgumentParser(description="Terminal Chat with local Ollama model (gpt-oss).")
    parser.add_argument("--model", type=str, default="gpt-oss", help="Ollama model name (default: gpt-oss)")
    parser.add_argument("--system-file", type=str, default=None, help="Use a static system prompt file instead of dynamic pluggables")
    parser.add_argument("--url", type=str, default="http://localhost:11434", help="Ollama API base URL (default: http://localhost:11434)")
    args = parser.parse_args()

    api_url = args.url.rstrip("/")
    model = args.model
    static_system_file = args.system_file

    # Initialize modules from the importable TOOL_REGISTRY
    modules = TOOL_REGISTRY
    pluggables_active = static_system_file is None and len(modules) > 0
    active_system_prompt = ""
    last_composed_prompt = ""

    print_color("===================================================", COLOR_BOLD + COLOR_SYSTEM)
    print_color("   Ollama Local Terminal Chat (Dynamic Mock APIs)  ", COLOR_BOLD + COLOR_SYSTEM)
    print_color("===================================================", COLOR_BOLD + COLOR_SYSTEM)
    print_color(f"Model:          {model}", COLOR_SYSTEM)
    print_color(f"API Endpoint:   {api_url}", COLOR_SYSTEM)

    if static_system_file:
        print_color(f"Prompt Mode:    Static System File ({static_system_file})", COLOR_SYSTEM)
        try:
            with open(static_system_file, "r", encoding="utf-8") as f:
                active_system_prompt = f.read().strip()
            print_color(f"System Prompt:  {active_system_prompt}", COLOR_SYSTEM)
        except Exception as e:
            print_color(f"Error loading static file {static_system_file}: {e}", COLOR_ERROR)
            sys.exit(1)
    elif pluggables_active:
        print_color(f"Prompt Mode:    Dynamic Mock API Pluggables ({len(modules)} endpoints registered)", COLOR_SYSTEM)
        print_color(f"Loaded modules: {', '.join(modules.keys())}", COLOR_GRAY)
        print_color("Core Persona:   [Loaded from api_tools.get_core_prompt]", COLOR_GRAY)
    else:
        # Fallback to core persona
        print_color("Prompt Mode:    Basic Core Persona Only", COLOR_SYSTEM)
        active_system_prompt = get_core_prompt()
        print_color(f"System Prompt:  {active_system_prompt}", COLOR_SYSTEM)

    print_color("Type /help to see special commands.", COLOR_GRAY)
    print_color("===================================================", COLOR_BOLD + COLOR_SYSTEM)
    print()

    history = []  # Sliding window of conversation history (max 10 messages)

    while True:
        try:
            print_color("User > ", COLOR_BOLD + COLOR_USER, end="", flush=True)
            user_input = input().strip()

            if not user_input:
                continue

            # Command Handling
            if user_input.startswith("/"):
                parts = user_input.split(" ", 1)
                cmd = parts[0].lower()
                
                if cmd in ("/exit", "/quit"):
                    print_color("Goodbye!", COLOR_BOLD + COLOR_SYSTEM)
                    break
                elif cmd == "/help":
                    display_help()
                elif cmd == "/memory":
                    display_memory(history)
                elif cmd == "/clear":
                    history.clear()
                    print_color("Conversation memory cleared.", COLOR_SYSTEM)
                elif cmd == "/system":
                    if len(parts) > 1:
                        sub_arg = parts[1].strip()
                        if sub_arg == "reload":
                            # Invalidate and clear all in-memory caches
                            clear_all_caches()
                            print_color("All simulated API in-memory caches have been invalidated/cleared.", COLOR_SYSTEM)
                        else:
                            # Switch to static system file
                            try:
                                with open(sub_arg, "r", encoding="utf-8") as f:
                                    active_system_prompt = f.read().strip()
                                static_system_file = sub_arg
                                pluggables_active = False
                                print_color(f"Switched to static file: {static_system_file}", COLOR_SYSTEM)
                                print_color(active_system_prompt, COLOR_GRAY)
                            except Exception as e:
                                print_color(f"Error loading file {sub_arg}: {e}", COLOR_ERROR)
                    else:
                        if static_system_file:
                            print_color(f"Mode: Static File ({static_system_file})", COLOR_SYSTEM)
                            print_color(f"Prompt: {active_system_prompt}", COLOR_SYSTEM)
                        elif pluggables_active:
                            print_color("Mode: Dynamic Mock API Pluggables", COLOR_SYSTEM)
                            print_color(f"Available Modules: {', '.join(modules.keys())}", COLOR_SYSTEM)
                            print_color(f"Last Generated Prompt:\n{last_composed_prompt or '[No request made yet]'}", COLOR_GRAY)
                        else:
                            print_color("Mode: Core Persona Only", COLOR_SYSTEM)
                            print_color(f"Prompt: {active_system_prompt}", COLOR_SYSTEM)
                        print_color("\nCommands:", COLOR_GRAY)
                        print_color("  /system reload            - Clear all mock API caches", COLOR_GRAY)
                        print_color("  /system <path_to_file.txt> - Switch to static prompt file", COLOR_GRAY)
                else:
                    print_color(f"Unknown command: {cmd}. Type /help for assistance.", COLOR_ERROR)
                continue

            # If pluggables are active, dynamically build the system prompt
            if pluggables_active:
                print_color("🔍 Detecting intent and selecting context...", COLOR_GRAY, end="\r", flush=True)
                selected_modules = detect_intent(api_url, model, user_input, history, modules)
                
                # Compose prompt: place context modules first and the Core Rules/Persona at the end.
                composed_lines = []
                if selected_modules:
                    print_color(f"🔍 Selected modules: {', '.join(selected_modules)}", COLOR_SYSTEM)
                    for mod_name in selected_modules:
                        # Call the registered mock API function (triggers cache hit/miss output)
                        module_content = modules[mod_name]["fetch_func"]()
                        composed_lines.append(f"--- Context: {mod_name} ---\n{module_content}")
                else:
                    print_color("🔍 Selected modules: none (using core baseline)", COLOR_SYSTEM)
                
                # Append core persona/styling rules at the end (always called, triggers cache hit/miss)
                core_prompt_content = get_core_prompt()
                composed_lines.append(core_prompt_content)
                
                active_system_prompt = "\n\n".join(composed_lines)
                last_composed_prompt = active_system_prompt
            else:
                last_composed_prompt = active_system_prompt

            # Append user message to history and keep last 10 messages
            history.append({"role": "user", "content": user_input})
            history = history[-10:]

            # Query the model and stream response
            ai_response = stream_chat(api_url, model, active_system_prompt, history)
            
            # If request succeeded, add response to history
            if ai_response is not None:
                history.append({"role": "assistant", "content": ai_response})
                history = history[-10:]

        except KeyboardInterrupt:
            print_color("\nChat interrupted. Type /exit or Ctrl+D to quit.", COLOR_SYSTEM)
        except EOFError:
            print_color("\nGoodbye!", COLOR_BOLD + COLOR_SYSTEM)
            break

if __name__ == "__main__":
    main()
