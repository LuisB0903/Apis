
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
        "id": str(doc["_id"]),
        "type": doc["type"],
        "name": doc["name"],
        "steam_appid": doc["steam_appid"],
        "required_age": doc["required_age"],
        "is_free": doc["is_free"],
        "dlc": doc["dlc"],
        "detailed_description": doc["detailed_description"],
        "about_the_game": doc["about_the_game"],
        "short_description": doc["short_description"],
        "spported_languages": doc["spported_languages"],
        "reviews": doc["reviews"],
        "header_image": doc["header_image"],
        "capsule_image": doc["capsule_image"],
        "capsule_imagev5": doc["capsule_imagev5"],
        "website": doc["website"],
        "pc_requirements": doc["pc_requirements"],
        "mac_requirements": doc["mac_requirements"],
        "linux_requirements": doc["linux_requirements"],
        "developers": doc["developers"],
        "publishers": doc["publishers"],
        "price_overview": doc["price_overview"],
        "platforms": doc["platforms"],
        "categories": doc["categories"],
        "genres": doc["genres"],
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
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

