import uuid
import logging
from typing import List, Dict, Any, Optional

import chromadb
from chromadb.config import Settings
from chromadb.api.types import EmbeddingFunction, Documents, Embeddings
from openai import OpenAI

from config import config_manager


class OpenAIEmbeddingFunction(EmbeddingFunction):
    """OpenAI embedding function for ChromaDB."""
    
    def __init__(self, openai_client: OpenAI, model: str = "text-embedding-3-small"):
        super().__init__()
        self._client = openai_client
        self._model = model
        self.logger = logging.getLogger(__name__)
    
    def __call__(self, documents: Documents) -> Embeddings:
        """Generate embeddings for documents."""
        try:
            texts: List[str]
            if isinstance(documents, str):
                texts = [documents]
            else:
                texts = list(documents)
            
            resp = self._client.embeddings.create(model=self._model, input=texts)
            return [d.embedding for d in resp.data]
            
        except Exception as e:
            self.logger.error(f"Failed to generate embeddings: {e}")
            raise


class VectorStoreService:
    """Service for vector store operations."""
    
    def __init__(self, openai_client: OpenAI):
        self.config = config_manager.get_config()
        self.logger = logging.getLogger(__name__)
        
        # Initialize OpenAI embedding function
        self._embed = OpenAIEmbeddingFunction(
            openai_client, 
            model=self.config.vector_store.embedding_model
        )
        
        # Initialize ChromaDB
        self._db = chromadb.Client(Settings(
            persist_directory=self.config.vector_store.persist_dir
        ))
        
        self._collection = self._db.get_or_create_collection(
            name=self.config.vector_store.collection_name,
            embedding_function=self._embed,
            metadata={"hnsw:space": "cosine"},
        )
    
    def upsert_documents(
        self,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: Optional[List[str]] = None,
    ) -> None:
        """Upsert documents into the vector store."""
        try:
            if not ids:
                ids = [str(uuid.uuid4()) for _ in documents]
            
            self._collection.upsert(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )
            self.logger.info(f"Upserted {len(documents)} documents to vector store")
            
        except Exception as e:
            self.logger.error(f"Failed to upsert documents: {e}")
            raise
    
    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Search for similar documents."""
        try:
            if not query or not isinstance(query, str):
                return []
            
            results = self._collection.query(
                query_texts=[query],
                n_results=max(1, min(top_k, 20))
            )
            
            ids = results.get("ids") or [[]]
            docs = results.get("documents") or [[]]
            metas = results.get("metadatas") or [[]]
            dists = results.get("distances") or [[]]
            
            if not ids or not ids[0]:
                return []
            
            if not dists or not dists[0]:
                dists = [[None] * len(ids[0])]
            
            hits: List[Dict[str, Any]] = []
            for i, doc_id in enumerate(ids[0]):
                text_val = docs[0][i] if i < len(docs[0]) else ""
                meta_val = metas[0][i] if i < len(metas[0]) else {}
                dist_val = dists[0][i] if i < len(dists[0]) else None
                
                hits.append({
                    "id": doc_id,
                    "text": text_val,
                    "metadata": meta_val,
                    "distance": dist_val,
                })
            
            self.logger.debug(f"Found {len(hits)} similar documents for query")
            return hits
            
        except Exception as e:
            self.logger.error(f"Failed to search vector store: {e}")
            raise
    
    def index_hospital_data(self, hospital_data: Dict[str, Any]) -> None:
        """Index hospital data into the vector store."""
        try:
            docs: List[str] = []
            metas: List[Dict[str, Any]] = []
            
            def add_doc(content: str, meta: Dict[str, Any]):
                if content and content.strip():
                    docs.append(content.strip())
                    metas.append(meta)
            
            # Index doctors
            for doctor in hospital_data.get("doctors", []):
                text = (
                    f"Doctor: {doctor.get('name')} | Dept: {doctor.get('department')} | "
                    f"Specialization: {doctor.get('specialization')} | "
                    f"Slots: {doctor.get('available_slots')}"
                )
                add_doc(text, {"type": "doctor", "name": doctor.get("name")})
            
            # Index departments
            for dept in hospital_data.get("departments", []):
                text = f"Department: {dept.get('name')} | Services: {dept.get('services')}"
                add_doc(text, {"type": "department", "name": dept.get("name")})
            
            # Index policies and general info
            for key, value in hospital_data.items():
                if key not in ("doctors", "departments"):
                    add_doc(f"{key}: {value}", {"type": "policy", "key": key})
            
            if docs:
                self.upsert_documents(documents=docs, metadatas=metas)
                self.logger.info("Hospital data indexed successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to index hospital data: {e}")
            raise
