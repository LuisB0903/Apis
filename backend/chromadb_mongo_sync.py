import os
from dotenv import load_dotenv
import re
import chromadb
from pymongo import MongoClient
import dotenv
from chromadb.utils import embedding_functions

# Configuración de entorno
load_dotenv()
MONGO_URI = os.getenv("MONGO_URI")

# --- Conexiones -----
# Conectar a MongoDB
mongo = MongoClient(MONGO_URI)

# Conectar a ChromaDB
chroma = chromadb.HttpClient(host="localhost", port=8000)

# -- Configuración -------
DB_NAME = "steam_games"
COLLECTION_NAME = "games"
CHROMA_COLLECTION = "steam_games_embeddings"
BATCH_SIZE = 100
LIMIT_RECORDS = 500  # Quitar o ajustar este límite para procesar toda la DB

# --- Limpieza de texto ---
def clean_html(raw_html):
    if not isinstance(raw_html, str):
        return ""
    cleanr = re.compile('<.*?>')
    cleantext = re.sub(cleanr, '', raw_html)
    return cleantext.strip()

# --- Función de Embedding ---
print("Cargando función de embedding...")
ef = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)

# -- Obtener colección en ChromaDB (Global para poder hacer búsquedas) ---
chroma_collection = chroma.get_or_create_collection(
    name=CHROMA_COLLECTION,
    embedding_function=ef,
    metadata={"hnsw:space": "cosine"}
)

def sync_mongo_to_chroma():
    """Sincroniza todos los juegos desde MongoDB hacia ChromaDB."""
    global chroma_collection
    
    # -- Limpiar colección antigua de ChromaDB ---
    try:
        chroma.delete_collection(CHROMA_COLLECTION)
        print(f"Colección de ChromaDB '{CHROMA_COLLECTION}' eliminada para empezar desde cero.")
    except Exception as e:
        pass

    # -- Crear nueva colección en ChromaDB ---
    chroma_collection = chroma.get_or_create_collection(
        name=CHROMA_COLLECTION,
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"}
    )

    # --- Extraer de MongoDB e Insertar en ChromaDB ---
    print("Conectando a MongoDB y extrayendo juegos...")
    mongo_db = mongo[DB_NAME]
    mongo_collection = mongo_db[COLLECTION_NAME]

    # Obtenemos un cursor con límite de documentos (para probar, borrar .limit() para todo)
    cursor = mongo_collection.find({}).limit(LIMIT_RECORDS)

    documents = []
    ids = []
    metadatas = []

    print("Procesando datos...")
    for doc in cursor:
        doc_id = str(doc.get('_id'))
        name = doc.get('name', 'Juego Desconocido')
        
        # Extraer descripción, limpiando el HTML
        raw_desc = doc.get('detailed_description', '')
        if not raw_desc:
            raw_desc = doc.get('short_description', '')
        description = clean_html(raw_desc)
        
        # Extraer géneros, combinando la lista en un string de manera segura
        genres = doc.get('genres', [])
        parsed_genres = []
        if isinstance(genres, list):
            for g in genres:
                if isinstance(g, dict):
                    parsed_genres.append(str(g.get('description', g)))
                else:
                    parsed_genres.append(str(g))
        else:
            parsed_genres.append(str(genres))
        genres_str = ", ".join(parsed_genres)
        
        # Extraer desarrollador
        developers = doc.get('developers', [])
        parsed_devs = []
        if isinstance(developers, list):
            for d in developers:
                if isinstance(d, dict):
                    parsed_devs.append(str(d.get('name', d)))
                else:
                    parsed_devs.append(str(d))
        else:
            parsed_devs.append(str(developers))
        developer_str = ", ".join(parsed_devs)
        
        # Construir el texto base que se convertirá en vectores (embedding)
        text_to_embed = f"Título del juego: {name}. Géneros: {genres_str}. Desarrollador: {developer_str}. Descripción detallada: {description}."
        
        # Metadatos para después hacer filtros estilo SQL (where) en ChromaDB
        metadata = {
            "name": name,
            "genres": genres_str,
            "developer": developer_str
        }
        
        documents.append(text_to_embed)
        ids.append(doc_id)
        metadatas.append(metadata)

    # -- Inserción por lotes (Batches) ---
    print(f"\nInsertando {len(documents)} juegos en ChromaDB en lotes de {BATCH_SIZE}...")

    for i in range(0, len(documents), BATCH_SIZE):
        batch_docs = documents[i : i+BATCH_SIZE]
        batch_ids = ids[i : i+BATCH_SIZE]
        batch_metadatas = metadatas[i : i+BATCH_SIZE]
        
        try:
            chroma_collection.add(
                documents=batch_docs,
                ids=batch_ids,
                metadatas=batch_metadatas
            )
            print(f" Lote insertado: {i} a {i + len(batch_docs) - 1}")
        except Exception as e:
            print(f" Error insertando lote {i}: {e}")

    print(f"\nProceso completado. Documentos totales en ChromaDB ('{CHROMA_COLLECTION}'): {chroma_collection.count()}")

def add_single_game_to_chroma(doc: dict):
    """Convierte y añade un único juego directamente a ChromaDB (ej: desde un POST /games)."""
    if not chroma_collection:
        return
        
    doc_id = str(doc.get('_id'))
    name = doc.get('name', 'Juego Desconocido')
    
    raw_desc = doc.get('detailed_description', '')
    if not raw_desc:
        raw_desc = doc.get('short_description', '')
    description = clean_html(raw_desc)
    
    # Extraer géneros
    genres = doc.get('genres', [])
    parsed_genres = []
    if isinstance(genres, list):
        for g in genres:
            if isinstance(g, dict):
                parsed_genres.append(str(g.get('description', g)))
            else:
                parsed_genres.append(str(g))
    else:
        parsed_genres.append(str(genres))
    genres_str = ", ".join(parsed_genres)
    
    # Extraer desarrollador
    developers = doc.get('developers', [])
    parsed_devs = []
    if isinstance(developers, list):
        for d in developers:
            if isinstance(d, dict):
                parsed_devs.append(str(d.get('name', d)))
            else:
                parsed_devs.append(str(d))
    else:
        parsed_devs.append(str(developers))
    developer_str = ", ".join(parsed_devs)
    
    text_to_embed = f"Título del juego: {name}. Géneros: {genres_str}. Desarrollador: {developer_str}. Descripción detallada: {description}."
    
    metadata = {
        "name": name,
        "genres": genres_str,
        "developer": developer_str
    }
    
    try:
        chroma_collection.add(
            documents=[text_to_embed],
            ids=[doc_id],
            metadatas=[metadata]
        )
        print(f"Juego '{name}' añadido exitosamente a ChromaDB.")
    except Exception as e:
        print(f"Error añadiendo '{name}' a ChromaDB: {e}")

def update_single_game_in_chroma(doc: dict):
    """Actualiza un juego existente en ChromaDB (ej: desde un PUT /games)."""
    if not chroma_collection:
        return
        
    doc_id = str(doc.get('_id'))
    name = doc.get('name', 'Juego Desconocido')
    
    raw_desc = doc.get('detailed_description', '')
    if not raw_desc:
        raw_desc = doc.get('short_description', '')
    description = clean_html(raw_desc)
    
    # Extraer géneros
    genres = doc.get('genres', [])
    parsed_genres = []
    if isinstance(genres, list):
        for g in genres:
            if isinstance(g, dict):
                parsed_genres.append(str(g.get('description', g)))
            else:
                parsed_genres.append(str(g))
    else:
        parsed_genres.append(str(genres))
    genres_str = ", ".join(parsed_genres)
    
    # Extraer desarrollador
    developers = doc.get('developers', [])
    parsed_devs = []
    if isinstance(developers, list):
        for d in developers:
            if isinstance(d, dict):
                parsed_devs.append(str(d.get('name', d)))
            else:
                parsed_devs.append(str(d))
    else:
        parsed_devs.append(str(developers))
    developer_str = ", ".join(parsed_devs)
    
    text_to_embed = f"Título del juego: {name}. Géneros: {genres_str}. Desarrollador: {developer_str}. Descripción detallada: {description}."
    
    metadata = {
        "name": name,
        "genres": genres_str,
        "developer": developer_str
    }
    
    try:
        chroma_collection.update(
            documents=[text_to_embed],
            ids=[doc_id],
            metadatas=[metadata]
        )
        print(f"Juego '{name}' actualizado exitosamente en ChromaDB.")
    except Exception as e:
        print(f"Error actualizando '{name}' en ChromaDB: {e}")

def delete_single_game_in_chroma(doc_id: str):
    """Elimina un juego de ChromaDB por su ID."""
    if not chroma_collection:
        return
    try:
        chroma_collection.delete(ids=[doc_id])
        print(f"Juego con ID '{doc_id}' eliminado exitosamente de ChromaDB.")
    except Exception as e:
        print(f"Error eliminando ID '{doc_id}' de ChromaDB: {e}")


# --- Función de Búsqueda ---
def search_games(query_text: str, n_results: int = 5):
    """Busca videojuegos en ChromaDB utilizando similitud semántica."""
    print(f"\nBuscando '{query_text}'...")
    try:
        results = chroma_collection.query(
            query_texts=[query_text],
            n_results=n_results
        )
        
        if not results['documents'] or not results['documents'][0]:
            print("No se encontraron resultados.")
            return []
            
        found_games = []
        for i in range(len(results['documents'][0])):
            doc_id = results['ids'][0][i]
            metadata = results['metadatas'][0][i]
            distance = results['distances'][0][i] if 'distances' in results and results['distances'] else "N/A"
            
            game_info = {
                "id": doc_id,
                "name": metadata.get('name', 'N/A'),
                "developer": metadata.get('developer', 'N/A'),
                "genres": metadata.get('genres', 'N/A'),
                "distance": distance
            }
            found_games.append(game_info)
            
        return found_games
    except Exception as e:
        print(f"Error durante la búsqueda: {e}")
        return []

if __name__ == '__main__':
    print("Iniciando sincronización completa de MongoDB a ChromaDB...")
    sync_mongo_to_chroma()
