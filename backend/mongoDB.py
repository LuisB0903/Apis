from pymongo import MongoClient
from pymongo.errors import ConnectionFailure
import json

URI = "mongodb://admin:test1234@localhost:27017/"

def load_json(filename):
    """Carga datos desde un archivo JSON."""
    with open(filename, "r", encoding="utf-8") as f:
        return json.load(f)

def search_games_by_user_input(collection):
    """Permite al usuario buscar juegos especificando primero la llave y luego el valor."""
    # 1. Obtenemos un documento de muestra para ver qué llaves hay
    sample_doc = collection.find_one()
    if not sample_doc:
        print("La base de datos está vacía, no hay llaves para mostrar.")
        return
        
    # Extraemos las llaves (omitiendo '_id')
    llaves_disponibles = [k for k in sample_doc.keys() if k != '_id']

    while True:
        # Imprimimos las llaves existentes
        print("\n--- Tipos de llaves disponibles ---")
        for llave in llaves_disponibles:
            print(f"- {llave}")
            
        # 2. Pedimos la llave a la API (en este caso la base de datos) por la que va a buscar
        llave_query = input("\nIngresa la llave por la que deseas buscar (o escribe 'salir' para terminar): ").strip()
        
        if llave_query.lower() == 'salir':
            break
            
        if llave_query not in llaves_disponibles:
            print(f"⚠️ La llave '{llave_query}' no es válida. Por favor, elige una de la lista.")
            continue
            
        # 3. Preguntamos el valor que va a buscar
        valor_query = input(f"Ingresa el valor que deseas buscar en la llave '{llave_query}': ").strip()
        
        try:
            # Primero intentamos búsqueda parcial con regex (ideal para campos de texto)
            resultados = collection.find({llave_query: {'$regex': valor_query, '$options': 'i'}})
            juegos_encontrados = list(resultados)
        except Exception:
            # Si da error (ej. porque el campo es un número y no soporta regex), intentamos la búsqueda exacta
            try:
                if '.' in valor_query:
                    val_exacto = float(valor_query)
                else:
                    val_exacto = int(valor_query)
            except ValueError:
                val_exacto = valor_query
                
            resultados = collection.find({llave_query: val_exacto})
            juegos_encontrados = list(resultados)

        if juegos_encontrados:
            print(f"\n--- Se encontraron {len(juegos_encontrados)} juego(s) ---")
            for game in juegos_encontrados:
                print(game)
        else:
            print("\nNo se encontraron resultados para tu búsqueda.")

try:
    # Conexión
    client = MongoClient(URI)
    # Verificar conexion
    client.admin.command('ping')
    print('Conexion exitosa')
    # Cargar datos
    games = load_json('./games/games.json')
    # Crear base de datos y coleccion
    db = client['steam_games']
    collection = db['games']
    # Insercion de datos
    collection.insert_many(games)
    # Busqueda
    search_games_by_user_input(collection)
except ConnectionFailure as e:
    print(f"No se pudo conectar a mongo: {e}")
finally:
    client.close()
