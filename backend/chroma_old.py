# 04_chromadb_demo.py
# DragonForge Online — ChromaDB: buscador semántico de lore

import chromadb
from chromadb.utils import embedding_functions
import json

# ─── CONEXIÓN AL SERVIDOR (Docker) ────────────────────────────────────────────
# IMPORTANTE: el modelo de embedding corre LOCALMENTE en Python
# Los vectores se envían al servidor de ChromaDB, no el texto crudo
client = chromadb.HttpClient(host="localhost", port=8000)

print(f"ChromaDB versión: {client.get_version()}")
print(f"Heartbeat: {client.heartbeat()}\n")

# Función de embedding — modelo local, sin API keys, descarga ~90MB la primera vez
ef = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"  # 384 dimensiones, rápido, multilingüe
)

# Limpiar colección si existe
try:
    client.delete_collection("dragonforge_lore")
    print("Colección anterior eliminada")
except:
    pass

coleccion = client.create_collection(
    name="dragonforge_lore",
    embedding_function=ef,
    metadata={"hnsw:space": "cosine"}  # Similaridad coseno como métrica
)


# ─── INSERTAR LORE DEL JUEGO ──────────────────────────────────────────────────
print("\n=== INSERTANDO LORE DE DRAGONFORGE ===\n")

# Cada documento tiene: texto, ID único, y metadata (para filtros)
documentos = [
    # Bestias y jefes
    ("El Dragón Rojo Ignareth fue sellado en las Montañas de Fuego hace tres mil años. Su aliento puede derretir el acero y convertir la tierra en lava durante horas.", "lore_001", {"categoria": "bestias", "zona": "montaña_del_dragon", "nivel_peligro": 5}),
    ("La Araña Reina Arachnis habita las profundidades de la Cripta del Rey Olvidado. Sus telarañas paralizan a las víctimas durante 30 segundos, haciéndolas vulnerables.", "lore_002", {"categoria": "bestias", "zona": "cripta_rey", "nivel_peligro": 4}),
    ("El Golem de Obsidiana es un guardián construido por los enanos de las montañas. Inmune al daño de fuego, vulnerable a la magia de hielo y relámpago.", "lore_003", {"categoria": "bestias", "zona": "forja_enana", "nivel_peligro": 3}),

    # Clases y habilidades
    ("Los Paladines son guerreros sagrados que canalizan la luz divina. Sus habilidades de sanación los hacen indispensables en grupos de mazmorra.", "lore_004", {"categoria": "clases", "zona": None, "nivel_peligro": 0}),
    ("Los Asesinos usan la oscuridad como arma principal. La habilidad Paso de Sombras permite teletransportarse detrás del enemigo sin que este pueda reaccionar.", "lore_005", {"categoria": "clases", "zona": None, "nivel_peligro": 0}),
    ("Los Magos dominan los elementos: fuego, hielo, relámpago y arcano. A nivel 50 pueden especializar su árbol de habilidades en un elemento único, potenciando su daño.", "lore_006", {"categoria": "clases", "zona": None, "nivel_peligro": 0}),

    # Crafteo y armas
    ("Para forjar la Espada Llameante se necesitan: 5 fragmentos de corazón de dragón, 3 lingotes de hierro celestial, y la Runa del Fuego Eterno. Solo los herreros de nivel 60+ pueden intentarlo.", "lore_007", {"categoria": "crafteo", "zona": None, "nivel_peligro": 0}),
    ("Las Runas de Poder son fragmentos del lenguaje primordial. La Runa del Fuego Eterno se obtiene derrotando a Ignareth en dificultad Mítico.", "lore_008", {"categoria": "magia", "zona": "montaña_del_dragon", "nivel_peligro": 5}),
    ("El sistema de encantamiento permite agregar efectos mágicos al equipo. Los encantamientos de fuego aumentan el daño contra criaturas de hielo y no-muertos.", "lore_009", {"categoria": "crafteo", "zona": None, "nivel_peligro": 0}),

    # Zonas y quests
    ("La Ciudad de Inicio es el punto de partida de todo aventurero. Aquí se encuentran los gremios principales, el mercado central, y el Tabernero que da las misiones introductorias.", "lore_010", {"categoria": "zonas", "zona": "ciudad_inicio", "nivel_peligro": 0}),
    ("La Cripta del Rey Olvidado es una mazmorra de nivel 40-50. Contiene 5 jefes, siendo Malachar el Traidor el final. El loot legendario incluye la Daga de las Sombras y el Sello del Rey.", "lore_011", {"categoria": "mazmorras", "zona": "cripta_rey", "nivel_peligro": 4}),
    ("El Bosque Eterno es hogar de los Elfos del Crepúsculo, una facción neutral. Sus misiones otorgan reputación que eventualmente desbloquea armadura de élite y montura élfica.", "lore_012", {"categoria": "zonas", "zona": "bosque_eterno", "nivel_peligro": 2}),

    # Economía y PvP
    ("El mercado de jugadores funciona con oferta y demanda. Los materiales de crafteo raros suben de precio antes de cada raid mundial y bajan al día siguiente.", "lore_013", {"categoria": "economia", "zona": None, "nivel_peligro": 0}),
    ("Las Guerras de Gremio se llevan a cabo en zonas específicas los viernes y sábados. El gremio ganador obtiene control de un territorio y sus recursos por 7 días.", "lore_014", {"categoria": "pvp", "zona": None, "nivel_peligro": 0}),

    # En inglés — para demo cross-lingual
    ("The Red Dragon Ignareth breathes fire hot enough to melt steel instantly. Ancient runes on his scales make him immune to fire magic.", "lore_015", {"categoria": "bestias", "zona": "montaña_del_dragon", "nivel_peligro": 5}),
]

texts  = [d[0] for d in documentos]
ids    = [d[1] for d in documentos]
metas  = [d[2] for d in documentos]

coleccion.add(documents=texts, ids=ids, metadatas=metas)
print(f"Documentos insertados: {coleccion.count()}")
print("ChromaDB generó un vector de 384 dimensiones por cada documento ✓\n")


# ─── BÚSQUEDAS SEMÁNTICAS ─────────────────────────────────────────────────────
print("=" * 65)
print("BÚSQUEDAS SEMÁNTICAS")
print("=" * 65 + "\n")

def buscar(titulo: str, query: str, n: int = 3, filtro: dict = None):
    print(f"🔍 [{titulo}]")
    print(f"   Query: \"{query}\"")
    if filtro:
        print(f"   Filtro: {filtro}")
    
    kwargs = {
        "query_texts": [query],
        "n_results": n,
        "include": ["documents", "distances", "metadatas"]
    }
    if filtro:
        kwargs["where"] = filtro
    
    result = coleccion.query(**kwargs)
    
    print(f"   Resultados:")
    for doc, dist, meta in zip(
        result['documents'][0],
        result['distances'][0],
        result['metadatas'][0]
    ):
        sim = 1 - dist  # distancia coseno → similaridad (1.0 = idéntico)
        cat = meta.get('categoria', '?')
        print(f"   [{sim:.3f}] [{cat:>9}] {doc[:75]}...")
    print()

# Demo 1: Pregunta natural sin palabras clave exactas
buscar(
    "Pregunta natural: arma de fuego",
    "¿Cómo consigo una espada de fuego para mi guerrero?"
)

# Demo 2: Sinónimos — el modelo entiende que son conceptos relacionados
buscar(
    "Sinónimos: el dragón",
    "la bestia más peligrosa del volcán"
)

# Demo 3: Cross-lingual — búsqueda en español, documentos en inglés y español
buscar(
    "Cross-lingual: español → encuentra documentos en inglés",
    "dragón que respira fuego indestructible"
)

# Demo 4: Con filtro de metadata — buscar solo en una categoría
buscar(
    "Búsqueda filtrada: solo crafteo",
    "ingredientes para crear equipo de fuego",
    filtro={"categoria": "crafteo"}
)

# Demo 5: Búsqueda de clase para un estilo de juego
buscar(
    "Clase para estilo de juego",
    "quiero jugar solo y atacar sin ser visto"
)

# Demo 6: Búsqueda de zona por descripción de actividad
buscar(
    "Zona por actividad",
    "quiero hacer misiones para mejorar mi reputación con una facción"
)


# ─── CASO RAG: ASISTENTE DE LORE ─────────────────────────────────────────────
print("=" * 65)
print("CASO DE USO REAL: RAG (Retrieval-Augmented Generation)")
print("=" * 65 + "\n")

print("Escenario: Jugador nuevo pregunta al asistente del juego.\n")

preguntas = [
    "¿Cómo mato al dragón de fuego?",
    "¿Qué clase es mejor si quiero ser mago de fuego?",
    "¿Dónde puedo conseguir dinero rápido en el juego?"
]

for pregunta in preguntas:
    resultados = coleccion.query(
        query_texts=[pregunta],
        n_results=2,
        include=["documents", "distances"]
    )
    
    # El contexto que se enviaría a un LLM (GPT, Claude, etc.)
    contexto = "\n---\n".join(resultados['documents'][0])
    scores   = [f"{1-d:.3f}" for d in resultados['distances'][0]]
    
    print(f"❓ Jugador pregunta: \"{pregunta}\"")
    print(f"   Documentos recuperados (similaridad: {', '.join(scores)}):")
    for doc in resultados['documents'][0]:
        print(f"     • {doc[:90]}...")
    print(f"   → El LLM usaría este contexto para responder con conocimiento del juego")
    print()

print("Sin ChromaDB, el LLM respondería con conocimiento genérico.")
print("Con ChromaDB, responde con información específica de DragonForge. ✓")