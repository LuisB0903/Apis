from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from bson import ObjectId
from bson.errors import InvalidId
from typing import Optional
import os
from dotenv import load_dotenv
import json
import hashlib
import redis
from datetime import datetime, timedelta
from chromadb_mongo_sync import (
    search_games as chroma_search_games, 
    add_single_game_to_chroma,
    update_single_game_in_chroma,
    delete_single_game_in_chroma
)
from fastapi import Depends
from fastapi.security import OAuth2PasswordRequestForm
from auth import (
    UserCreate, Token, get_password_hash, verify_password, 
    create_access_token, get_current_user, ACCESS_TOKEN_EXPIRE_MINUTES
)

load_dotenv()

# ─────────────────────────────────────────────────────────────
#  CONEXIÓN A MONGODB & REDIS
# ─────────────────────────────────────────────────────────────
try:
    redis_client = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)
except Exception as e:
    print("No se pudo conectar a Redis:", e)

MONGO_URI = os.getenv("MONGO_URI")
client     = MongoClient(MONGO_URI)
db         = client["steam_games"]
games      = db["games"]
users      = db["users"]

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
# ─────────────────────────────────────────────────────────────
class GameIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    type: str = Field(..., min_length=2, max_length=100)
    steam_appid: int = Field(..., ge=0, le=999999999)
    required_age: int = Field(..., ge=0, le=18)
    is_free: bool
    dlc: list[int]
    detailed_description: str = Field(..., min_length=2, max_length=10000)
    about_the_game: str = Field(..., min_length=2, max_length=10000)
    short_description: str = Field(..., min_length=2, max_length=10000)
    spported_languages: str = Field(..., min_length=2, max_length=10000)
    reviews: str = Field(..., min_length=2, max_length=10000)
    header_image: str = Field(..., min_length=2, max_length=10000)
    capsule_image: str = Field(..., min_length=2, max_length=10000)
    capsule_imagev5: str = Field(..., min_length=2, max_length=10000)
    website: str = Field(..., min_length=2, max_length=10000)
    pc_requirements: dict
    mac_requirements: dict
    linux_requirements: dict
    developers: list[str]
    publishers: list[str]
    price_overview: dict
    platforms: dict
    categories: list[dict]
    genres: list[dict]

    model_config = {"populate_by_name": True}

class GameOut(BaseModel):
    id: str
    type: str
    name: str
    steam_appid: int
    required_age: int
    is_free: bool
    dlc: list[int]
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
    genres: list[dict]
    created_at: str
    updated_at: str

    model_config = {"populate_by_name": True}

# ─────────────────────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────────────────────

def doc_to_out(doc: dict) -> dict:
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
    try:
        return ObjectId(id_str)
    except (InvalidId, Exception):
        raise HTTPException(status_code=404, detail="ID inválido")


# ─────────────────────────────────────────────────────────────
#  ENDPOINTS CRUD & SEARCH
# ─────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    try:
        client.admin.command("ping")
        return {"status": "ok", "mongodb": "connected"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

@app.post("/games", response_model=GameOut, status_code=status.HTTP_201_CREATED)
def create_game(game: GameIn, current_user: str = Depends(get_current_user)):
    game_dict = game.model_dump()
    game_dict["created_at"] = datetime.now().isoformat()
    game_dict["updated_at"] = datetime.now().isoformat()
    
    try:
        result = games.insert_one(game_dict)
        game_dict["_id"] = result.inserted_id
        add_single_game_to_chroma(game_dict)
        return doc_to_out(game_dict)
    except DuplicateKeyError:
        raise HTTPException(status_code=400, detail="El juego ya existe")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/games/{game_id}", response_model=GameOut)
def update_game(game_id: str, game: GameIn, current_user: str = Depends(get_current_user)):
    obj_id = parse_id(game_id)
        
    game_dict = game.model_dump()
    game_dict["updated_at"] = datetime.now().isoformat()
    
    existing = games.find_one({"_id": obj_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Juego no encontrado")
        
    game_dict["created_at"] = existing.get("created_at", datetime.now().isoformat())
    
    try:
        games.replace_one({"_id": obj_id}, game_dict)
        game_dict["_id"] = obj_id
        update_single_game_in_chroma(game_dict)
        return doc_to_out(game_dict)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/games/{game_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_game(game_id: str, current_user: str = Depends(get_current_user)):
    obj_id = parse_id(game_id)
        
    existing = games.find_one({"_id": obj_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Juego no encontrado")
        
    try:
        games.delete_one({"_id": obj_id})
        delete_single_game_in_chroma(game_id)
        return None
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
    query = {}
    if name:
        query["name"] = {"$regex": name, "$options": "i"}
    if type:
        query["type"] = {"$regex": type, "$options": "i"}
    if developer:
        query["developers"] = {"$regex": developer, "$options": "i"}
    if genre:
        query["$or"] = [
            {"genres.description": {"$regex": genre, "$options": "i"}},
            {"genres": {"$regex": genre, "$options": "i"}}
        ]
    if is_free is not None:
        query["is_free"] = is_free

    query_params_str = f"{name}-{type}-{developer}-{genre}-{is_free}-{limit}"
    cache_key = f"search:mongo:{hashlib.md5(query_params_str.encode()).hexdigest()}"
    
    try:
        cached_result = redis_client.get(cache_key)
        if cached_result:
            return json.loads(cached_result)
    except Exception:
        pass

    try:
        results = games.find(query).limit(limit)
        final_results = [doc_to_out(doc) for doc in results]
        
        try:
            redis_client.set(cache_key, json.dumps(final_results), ex=60)
        except Exception:
            pass
            
        return final_results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/games/chroma_search")
def search_games_chroma(query: str, limit: int = 5):
    cache_key = f"search:chroma:{hashlib.md5(f'{query}-{limit}'.encode()).hexdigest()}"
    
    try:
        cached_result = redis_client.get(cache_key)
        if cached_result:
            return json.loads(cached_result)
    except Exception:
        pass

    try:
        results = chroma_search_games(query, n_results=limit)
        try:
            redis_client.set(cache_key, json.dumps(results), ex=60)
        except Exception:
            pass
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ─────────────────────────────────────────────────────────────
#  ENDPOINTS DE AUTENTICACIÓN
# ─────────────────────────────────────────────────────────────

@app.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register(user: UserCreate):
    if users.find_one({"username": user.username}):
        raise HTTPException(status_code=400, detail="El usuario ya existe")
    
    hashed_password = get_password_hash(user.password)
    user_dict = {"username": user.username, "hashed_password": hashed_password}
    users.insert_one(user_dict)
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/login", response_model=Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = users.find_one({"username": form_data.username})
    if not user or not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user["username"]}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}
