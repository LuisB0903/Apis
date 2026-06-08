import chromadb
from chromadb.utils import embedding_functions
from dotenv import load_dotenv

chroma = chroma.HttpClient('localhost', port=8000)

load_dotenv()

ef = embedding_functions.GoogleGeminiEmbenddingFunction(
    model_name = "gemini-embedding-2",
    task_type = "RETRIEVAL_QUERY",
    dimension = 768
)

collection = chroma.get_or_create_collection(name="games", embedding_function=ef)

def embed_query(query):
    return ef.embed_query(query)

def search(query):
    return collection.query(embed_query(query), n_results=5, include=["metadatas", "distances", "documents"])