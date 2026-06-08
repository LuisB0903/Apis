import requests
import json
import os
import re
import html
import random
import time

def load_env():
    """Carga variables desde el archivo .env."""
    env_vars = {}
    if os.path.exists(".env"):
        with open(".env", "r") as f:
            for line in f:
                if "=" in line:
                    key, value = line.strip().split("=", 1)
                    env_vars[key] = value
    return env_vars

def sanitize_filename(filename):
    """Elimina caracteres no permitidos en nombres de archivo de Windows."""
    return re.sub(r'[<>:"/\\|?*]', '', filename)

def clean_html(text):
    """Elimina etiquetas HTML y decodifica entidades HTML (como &quot;)."""
    if not isinstance(text, str):
        return text
    # Eliminar etiquetas HTML
    clean_text = re.sub(r'<[^>]+>', '', text)
    # Decodificar entidades HTML (ej: &quot; -> ", &amp; -> &)
    return html.unescape(clean_text).strip()

def clean_data_recursive(data):
    """Limpia HTML de forma recursiva en strings dentro de listas o dicts."""
    if isinstance(data, dict):
        return {k: clean_data_recursive(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [clean_data_recursive(item) for item in data]
    elif isinstance(data, str):
        return clean_html(data)
    else:
        return data

def get_steam_game_data(app_id, verbose=True):
    """Obtiene datos de un juego y retorna el diccionario. Retorna None si falla o no es un juego."""
    url = f"https://store.steampowered.com/api/appdetails?appids={app_id}&l=spanish"
    
    keys_to_remove = [
        "packages", "package_groups", "metacritic", "screenshots", 
        "movies", "recommendations", "support_info", 
        "content_descriptors", "ratings"
    ]
    
    try:
        response = requests.get(url, timeout=10)
        if response.status_code == 429:
            if verbose: print("¡Rate limit alcanzado! Esperando 30 segundos...")
            return "retry"
            
        response.raise_for_status()
        data = response.json()
        
        if str(app_id) in data and data[str(app_id)]["success"]:
            game_info = data[str(app_id)]["data"]
            
            # Solo queremos juegos (no DLCs, soundtracks, etc.)
            if game_info.get("type") != "game":
                if verbose: print(f"AppID {app_id} no es un juego ({game_info.get('type')}).")
                return None
            
            # 1. Eliminar llaves no deseadas
            for key in keys_to_remove:
                game_info.pop(key, None)
            
            # 2. Limpiar HTML de todos los campos
            game_info = clean_data_recursive(game_info)
            
            return game_info
        else:
            return None
            
    except Exception as e:
        if verbose: print(f"Error con AppID {app_id}: {e}")
        return None

def save_json(data, filename):
    """Guarda un diccionario o lista en la carpeta games."""
    os.makedirs("games", exist_ok=True)
    filepath = os.path.join("games", filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    print(f"Datos guardados exitosamente en {filepath}")

def get_all_apps():
    """Obtiene la lista de aplicaciones de Steam usando el nuevo endpoint IStoreService."""
    env = load_env()
    api_key = env.get("steamApiKey")
    
    if not api_key:
        print("Error: No se encontró 'steamApiKey' en el archivo .env")
        return []

    print("Obteniendo lista de aplicaciones (IStoreService)...")
    url = f"https://api.steampowered.com/IStoreService/GetAppList/v1/?key={api_key}&max_results=5000"
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()
        apps = data.get("response", {}).get("apps", [])
        print(f"Se obtuvieron {len(apps)} aplicaciones de la lista maestra.")
        return apps
    except Exception as e:
        print(f"Error al obtener la lista de apps: {e}")
        return []

def download_random_games(count=100):
    apps = get_all_apps()
    if not apps: return
    
    random.shuffle(apps)
    all_games_list = []
    tried_count = 0
    
    print(f"Iniciando descarga aleatoria de {count} juegos...")
    
    while len(all_games_list) < count and tried_count < len(apps):
        app = apps[tried_count]
        app_id = app["appid"]
        tried_count += 1
        
        result = get_steam_game_data(app_id, verbose=True)
        
        if result == "retry":
            time.sleep(30)
            continue
        elif result is not None:
            all_games_list.append(result)
            print(f"Progreso: {len(all_games_list)}/{count} - {result.get('name')}")
            time.sleep(1.5)
        else:
            time.sleep(0.2)

    # Guardar todos los juegos en un solo archivo
    save_json(all_games_list, "games.json")
    print(f"\n¡Finalizado! Se guardaron {len(all_games_list)} juegos en games.json.")

if __name__ == "__main__":
    print("--- Steam Game Data Tool ---")
    print("1. Buscar un juego por ID o URL (Archivo Individual)")
    print("2. Descargar 100 juegos aleatorios (Un solo JSON: games.json)")
    opcion = input("Selecciona una opción: ").strip()
    
    if opcion == "1":
        app_id_input = input("Ingresa el ID del juego (AppID): ").strip()
        app_id = ""
        if app_id_input.isdigit():
            app_id = app_id_input
        else:
            match = re.search(r'/app/(\d+)', app_id_input)
            if match:
                app_id = match.group(1)
        
        if app_id:
            game_info = get_steam_game_data(app_id)
            if game_info:
                filename = f"{sanitize_filename(game_info['name'])}.json"
                save_json(game_info, filename)
            else:
                print("No se pudo obtener la información.")
        else:
            print("ID no válido.")
            
    elif opcion == "2":
        download_random_games(100)
    else:
        print("Opción no válida.")
