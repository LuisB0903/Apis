import json
import re
import chromadb
from pymongo import MongoClient
import dotenv

# --- Connections -----
mongo = MongoClient(dotenv.get_key('.env', 'MONGO_URI'))
chroma = chromadb.HttpClient(host="localhost", port=8000)

# -- Config -------
DB_NAME = "steam_games"
COLLECTION_NAME = "games"
BATCH_SIZE = 100
dotenv.load_dotenv()

# --- MongoDB source ----
mongo_db = mongo[DB_NAME]
mongo_collection = mongo_db[COLLECTION_NAME]

# -- Clear ChromaDB collection if exists ---
try:
    chroma.delete_collection("steam_games")
    print("ChromaDB collection 'steam_games' cleared.")
except Exception as e:
    print(f"ChromaDB collection 'steam_games' does not exist or could not be deleted: {e}")
    pass

# -- Embedding function (init BEFORE collecion) ---
embedding_fn = chromadb.utils.embedding_functions.GoogleGeminiEmbeddingFunction(
    model_name="gemini-embedding-2", task_type="RETRIEVAL_DOCUMENT", dimensions=768
)

# -- ChromaDB target collection ---
chroma_collection = chroma.get_or_create_collection(
    name=COLLECTION_NAME,
    embedding_function=embedding_fn,
    metadata={"hnsw:space": "cosine"}
)