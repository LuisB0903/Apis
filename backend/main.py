
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from bson import ObjectId
from bson.errors import InvalidId
from typing import Optional
import os
from datetime import datetime
from chromadb_mongo_sync import search_games as chroma_search_games, add_single_game_to_chroma

# ─────────────────────────────────────────────────────────────
#  CONEXIÓN A MONGODB
# ─────────────────────────────────────────────────────────────
MONGO_URI = "mongodb://admin:test1234@localhost:27017"
client     = MongoClient(MONGO_URI)
db         = client["steam_games"]
games      = db["games"]

# Índice para evitar nombres duplicados
# games.create_index("name", unique=True)

# ─────────────────────────────────────────────────────────────
#  APLICACIÓN
# ─────────────────────────────────────────────────────────────
app = FastAPI(
    title="Game API",
    description="Creación de una api para buscar juegos en Steam, con MongoDB",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────────────────────
#  MODELOS PYDANTIC
#  Definen qué datos acepta y devuelve la API.
#  Son el "contrato" con el frontend.
# ─────────────────────────────────────────────────────────────
class GameIn(BaseModel):
    """Lo que el frontend ENVÍA para crear/actualizar un juego."""
    name: str = Field(..., min_length=2, max_length=100, description="Nombre del juego")
    type: str = Field(..., min_length=2, max_length=100, description="Tipo de juego")
    steam_appid: int = Field(..., ge=0, le=999999999, description="ID del juego en Steam")
    required_age: int = Field(..., ge=0, le=18, description="Edad requerida para el juego")
    is_free: bool = Field(..., description="Indica si el juego es gratuito")
    dlc: list[int] = Field(..., description="Lista de DLCs del juego")
    detailed_description: str = Field(..., min_length=2, max_length=1000, description="Descripción detallada del juego")
    about_the_game: str = Field(..., min_length=2, max_length=1000, description="Descripción del juego")
    short_description: str = Field(..., min_length=2, max_length=1000, description="Descripción corta del juego")
    spported_languages: str = Field(..., min_length=2, max_length=1000, description="Idiomas soportados del juego")
    reviews: str = Field(..., min_length=2, max_length=1000, description="Reseñas del juego")
    header_image: str = Field(..., min_length=2, max_length=1000, description="Imagen del encabezado del juego")
    capsule_image: str = Field(..., min_length=2, max_length=1000, description="Imagen de la cápsula del juego")
    capsule_imagev5: str = Field(..., min_length=2, max_length=1000, description="Imagen de la cápsula del juego")
    website: str = Field(..., min_length=2, max_length=1000, description="Sitio web del juego")
    pc_requirements: dict = Field(..., description="Requisitos de PC del juego")
    mac_requirements: dict = Field(..., description="Requisitos de Mac del juego")
    linux_requirements: dict = Field(..., description="Requisitos de Linux del juego")
    developers: list[str] = Field(..., description="Lista de desarrolladores del juego")
    publishers: list[str] = Field(..., description="Lista de editores del juego")
    price_overview: dict = Field(..., description="Resumen de precios del juego")
    platforms: dict = Field(..., description="Plataformas del juego")
    categories: list[dict] = Field(..., description="Categorías del juego")
    genres:     list[dict] = Field(..., description="Géneros del juego")

    model_config = {"populate_by_name": True}

class GameOut(BaseModel):
    """Lo que la API DEVUELVE. Incluye el _id como string."""
    id:         str
    type:       str
    name:       str
    steam_appid:        int
    required_age: int
    is_free:    bool
    dlc:        list[int]
    detailed_description: str
    about_the_game: str
    short_description: str
    spported_languages: str
    reviews: str
    header_image: str
    capsule_image: str
    capsule_imagev5: str
    website: str
    pc_requirements: dict
    mac_requirements: dict
    linux_requirements: dict
    developers: list[str]
    publishers: list[str]
    price_overview: dict
    platforms: dict
    categories: list[dict]
    genres:     list[dict]
    created_at: str
    updated_at: str

    model_config = {"populate_by_name": True}

# ─────────────────────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────────────────────

def doc_to_out(doc: dict) -> dict:
    """Convierte un documento MongoDB al formato de salida."""
    return {
        "id": str(doc.get("_id", "")),
        "type": doc.get("type", ""),
        "name": doc.get("name", ""),
        "steam_appid": doc.get("steam_appid", 0),
        "required_age": doc.get("required_age", 0),
        "is_free": doc.get("is_free", False),
        "dlc": doc.get("dlc", []),
        "detailed_description": doc.get("detailed_description", ""),
        "about_the_game": doc.get("about_the_game", ""),
        "short_description": doc.get("short_description", ""),
        "spported_languages": doc.get("spported_languages", ""),
        "reviews": doc.get("reviews", ""),
        "header_image": doc.get("header_image", ""),
        "capsule_image": doc.get("capsule_image", ""),
        "capsule_imagev5": doc.get("capsule_imagev5", ""),
        "website": doc.get("website", ""),
        "pc_requirements": doc.get("pc_requirements") if isinstance(doc.get("pc_requirements"), dict) else {},
        "mac_requirements": doc.get("mac_requirements") if isinstance(doc.get("mac_requirements"), dict) else {},
        "linux_requirements": doc.get("linux_requirements") if isinstance(doc.get("linux_requirements"), dict) else {},
        "developers": doc.get("developers", []),
        "publishers": doc.get("publishers", []),
        "price_overview": doc.get("price_overview") if isinstance(doc.get("price_overview"), dict) else {},
        "platforms": doc.get("platforms") if isinstance(doc.get("platforms"), dict) else {},
        "categories": doc.get("categories", []),
        "genres": doc.get("genres", []),
        "created_at": doc.get("created_at", ""),
        "updated_at": doc.get("updated_at", ""),
    }


def parse_id(id_str: str) -> ObjectId:
    """Convierte string a ObjectId o lanza 404."""
    try:
        return ObjectId(id_str)
    except (InvalidId, Exception):
        raise HTTPException(status_code=404, detail="Personaje no encontrado")


# ─────────────────────────────────────────────────────────────
#  ENDPOINTS
#  Cada uno es un "verbo + ruta" = una acción del contrato REST
# ─────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    """Verificar que la API y MongoDB están vivos."""
    try:
        client.admin.command("ping")
        return {"status": "ok", "mongodb": "connected"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

@app.post("/games", response_model=GameOut, status_code=status.HTTP_201_CREATED)
def create_game(game: GameIn):
    """Crear un nuevo juego en la base de datos."""
    game_dict = game.model_dump()
    game_dict["created_at"] = datetime.now().isoformat()
    game_dict["updated_at"] = datetime.now().isoformat()
    
    try:
        result = games.insert_one(game_dict)
        game_dict["_id"] = result.inserted_id
        
        # Guardar en ChromaDB
        add_single_game_to_chroma(game_dict)
        
        return doc_to_out(game_dict)
    except DuplicateKeyError:
        raise HTTPException(status_code=400, detail="El juego ya existe")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/games/search", response_model=list[GameOut])
def search_games(
    name: Optional[str] = None,
    type: Optional[str] = None,
    developer: Optional[str] = None,
    genre: Optional[str] = None,
    is_free: Optional[bool] = None,
    limit: int = 10
):
    """Buscar juegos en la base de datos por varios parámetros."""
    query = {}
    if name:
        query["name"] = {"$regex": name, "$options": "i"}
    if type:
        query["type"] = {"$regex": type, "$options": "i"}
    if developer:
        query["developers"] = {"$regex": developer, "$options": "i"}
    if genre:
        # Busca tanto en string suelto como en list de dicts
        query["$or"] = [
            {"genres.description": {"$regex": genre, "$options": "i"}},
            {"genres": {"$regex": genre, "$options": "i"}}
        ]
    if is_free is not None:
        query["is_free"] = is_free

    try:
        results = games.find(query).limit(limit)
        return [doc_to_out(doc) for doc in results]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/games/chroma_search")
def search_games_chroma(query: str, limit: int = 5):
    """Buscar juegos utilizando búsqueda semántica vectorial en ChromaDB."""
    try:
        results = chroma_search_games(query, n_results=limit)
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
