import hashlib
import json
import logging
import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional

import tiktoken
from openai import OpenAI
from pinecone import Pinecone, ServerlessSpec

from utils.config_manager import config_manager


class VectorStoreService:
    """Service for Pinecone vector operations and OpenAI embeddings."""

    EMBEDDING_BATCH_SIZE = 100
    UPSERT_BATCH_SIZE = 100
    DELETE_BATCH_SIZE = 1000

    def __init__(self, openai_client: OpenAI):
        self.config = config_manager.get_config()
        self.logger = logging.getLogger(__name__)
        self.openai_client = openai_client
        self._vector_config = self.config.vector_store
        self._embedding_model = self._vector_config.embedding_model
        self._chunk_size = self._vector_config.chunk_size
        self._chunk_overlap = self._vector_config.chunk_overlap

        if self._chunk_size <= 0 or not 0 <= self._chunk_overlap < self._chunk_size:
            raise ValueError("Vector chunk size and overlap configuration is invalid")
        if self._vector_config.embedding_dimension <= 0:
            raise ValueError("Pinecone embedding dimension must be positive")
        if not self._vector_config.pinecone_api_key:
            raise ValueError("PINECONE_API_KEY must be configured")

        try:
            self._encoding = tiktoken.encoding_for_model(self._embedding_model)
        except KeyError:
            self._encoding = tiktoken.get_encoding("cl100k_base")

        self._pinecone = Pinecone(api_key=self._vector_config.pinecone_api_key)
        index_name = self._vector_config.index_name
        index_names = self._get_index_names(self._pinecone.list_indexes())
        if index_name not in index_names:
            self._pinecone.create_index(
                name=index_name,
                dimension=self._vector_config.embedding_dimension,
                metric="cosine",
                spec=ServerlessSpec(
                    cloud=self._vector_config.cloud,
                    region=self._vector_config.region,
                ),
            )

        index_description = self._pinecone.describe_index(name=index_name)
        actual_dimension = self._value(index_description, "dimension")
        if actual_dimension != self._vector_config.embedding_dimension:
            raise ValueError(
                f"Pinecone index '{index_name}' has dimension {actual_dimension}; "
                f"the configured embedding dimension is {self._vector_config.embedding_dimension}"
            )

        index_factory = getattr(self._pinecone, "index", None) or self._pinecone.Index
        index_host = self._value(index_description, "host")
        self._index = index_factory(host=index_host) if index_host else index_factory(index_name)

    @staticmethod
    def _value(value: Any, key: str, default: Any = None) -> Any:
        if isinstance(value, dict):
            return value.get(key, default)
        return getattr(value, key, default)

    @classmethod
    def _get_index_names(cls, response: Any) -> List[str]:
        names = cls._value(response, "names")
        if callable(names):
            names = names()
        if names is not None:
            return list(names)

        indexes = cls._value(response, "indexes", response)
        return [cls._value(index, "name") for index in indexes]

    def _get_collection(self, collection_name: str):
        """Map the existing collection names to Pinecone namespaces."""
        namespaces = {"hospital_knowledge", "chat_history", "appointments"}
        return collection_name if collection_name in namespaces else "hospital_knowledge"

    def _chunk_text(self, text: str) -> List[str]:
        """Split text into bounded token windows with a small retrieval overlap."""
        tokens = self._encoding.encode(text.strip())
        if not tokens:
            return []

        step = self._chunk_size - self._chunk_overlap
        chunks = []
        for start in range(0, len(tokens), step):
            chunk = self._encoding.decode(tokens[start:start + self._chunk_size]).strip()
            if chunk:
                chunks.append(chunk)
            if start + self._chunk_size >= len(tokens):
                break
        return chunks

    @staticmethod
    def _stable_document_id(document: str, metadata: Dict[str, Any], collection_name: str) -> str:
        """Create a deterministic ID so re-indexing updates rather than duplicates records."""
        data_type = str(metadata.get("type", ""))
        identity_fields = {
            "user": ("username", "name"),
            "doctor": ("id", "name"),
            "chat_message": ("message_id",),
            "appointment": ("appointment_id",),
        }
        identity = next(
            (metadata[field] for field in identity_fields.get(data_type, ()) if metadata.get(field)),
            None,
        )
        payload = (
            f"{collection_name}:{data_type}:{identity}"
            if identity is not None
            else f"{collection_name}:{document}:{json.dumps(metadata, sort_keys=True, default=str)}"
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _clean_metadata(self, metadata: Dict[str, Any]) -> Dict[str, str]:
        """Clean metadata to ensure all values are hashable strings."""
        cleaned_meta = {}

        for key, value in metadata.items():
            str_key = str(key)

            if value is None:
                cleaned_meta[str_key] = ""
            elif isinstance(value, (list, dict, tuple, set)):
                try:
                    cleaned_meta[str_key] = json.dumps(value, default=str)
                except (TypeError, ValueError):
                    cleaned_meta[str_key] = str(value)
            elif isinstance(value, (int, float, bool)):
                cleaned_meta[str_key] = str(value)
            else:
                cleaned_meta[str_key] = str(value)

        return cleaned_meta

    @staticmethod
    def _restore_metadata(metadata: Any) -> Dict[str, Any]:
        """Restore JSON-encoded values from Pinecone metadata."""
        if not isinstance(metadata, dict):
            return {}

        restored = {}
        for key, value in metadata.items():
            if isinstance(value, str) and value.startswith(("[", "{")):
                try:
                    restored[key] = json.loads(value)
                    continue
                except json.JSONDecodeError:
                    pass
            restored[key] = value
        return restored

    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Create OpenAI embeddings in bounded batches."""
        embeddings: List[List[float]] = []
        for start in range(0, len(texts), self.EMBEDDING_BATCH_SIZE):
            batch = texts[start:start + self.EMBEDDING_BATCH_SIZE]
            request = {"model": self._embedding_model, "input": batch}
            if self._embedding_model.startswith("text-embedding-3-"):
                request["dimensions"] = self._vector_config.embedding_dimension
            response = self.openai_client.embeddings.create(**request)
            batch_embeddings = sorted(response.data, key=lambda item: item.index)
            if len(batch_embeddings) != len(batch):
                raise ValueError("Embedding response count did not match the input batch")
            for item in batch_embeddings:
                if len(item.embedding) != self._vector_config.embedding_dimension:
                    raise ValueError("Embedding dimension does not match the Pinecone index")
                embeddings.append(item.embedding)
        return embeddings

    def _get_records(
        self,
        collection_name: str,
        where: Dict[str, Any],
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch records matching a Pinecone metadata filter, following all result pages."""
        if limit is not None and limit <= 0:
            return []

        namespace = self._get_collection(collection_name)
        records: List[Dict[str, Any]] = []
        pagination_token = None
        while True:
            response = self._index.fetch_by_metadata(
                namespace=namespace,
                filter=where,
                limit=min(limit, 1000) if limit is not None else 1000,
                pagination_token=pagination_token,
            )
            vectors = self._value(response, "vectors", {}) or {}
            for record_id, vector in vectors.items():
                metadata = self._restore_metadata(self._value(vector, "metadata", {}))
                records.append({
                    "id": record_id,
                    "metadata": metadata,
                    "document": metadata.get("text", ""),
                })
                if limit is not None and len(records) >= limit:
                    return records

            pagination = self._value(response, "pagination")
            pagination_token = self._value(pagination, "next") or self._value(response, "pagination_token")
            if not pagination_token:
                return records

    def upsert_documents(
            self,
            documents: List[str],
            metadatas: List[Dict[str, Any]],
            ids: Optional[List[str]] = None,
            collection_name: str = "hospital_knowledge"
    ) -> List[str]:
        """Chunk, embed, and upsert documents into a Pinecone namespace."""
        try:
            if not documents:
                self.logger.warning("No documents provided for upsert")
                return []
            if len(metadatas) != len(documents):
                raise ValueError("Each document must have exactly one metadata record")
            if ids is not None and len(ids) != len(documents):
                raise ValueError("Each document must have exactly one ID")

            chunk_texts: List[str] = []
            chunk_ids: List[str] = []
            chunk_metadatas: List[Dict[str, str]] = []
            for index, document in enumerate(documents):
                metadata = metadatas[index] or {}
                base_id = ids[index] if ids is not None else self._stable_document_id(
                    document, metadata, collection_name
                )
                chunks = self._chunk_text(document)
                if metadata.get("type") in {"user", "appointment"} and len(chunks) > 1:
                    raise ValueError(
                        f"A {metadata['type']} record must fit within the {self._chunk_size}-token chunk limit"
                    )
                cleaned_metadata = self._clean_metadata(metadata)
                for chunk_index, chunk in enumerate(chunks):
                    record_id = base_id if len(chunks) == 1 else f"{base_id}#chunk-{chunk_index:05d}"
                    chunk_texts.append(chunk)
                    chunk_ids.append(record_id)
                    chunk_metadata = dict(cleaned_metadata)
                    chunk_metadata.update({
                        "text": chunk,
                        "chunk_index": str(chunk_index),
                        "chunk_count": str(len(chunks)),
                    })
                    chunk_metadatas.append(chunk_metadata)

            if not chunk_texts:
                return []

            embeddings = self._embed_texts(chunk_texts)
            vectors = [
                {"id": record_id, "values": embedding, "metadata": metadata}
                for record_id, embedding, metadata in zip(chunk_ids, embeddings, chunk_metadatas)
            ]
            namespace = self._get_collection(collection_name)
            for start in range(0, len(vectors), self.UPSERT_BATCH_SIZE):
                self._index.upsert(
                    vectors=vectors[start:start + self.UPSERT_BATCH_SIZE],
                    namespace=namespace,
                )
            self.logger.info("Vector records upserted", extra={"record_count": len(vectors), "namespace": namespace})
            return chunk_ids

        except Exception as e:
            self.logger.error("Failed to upsert documents", extra={"error_type": type(e).__name__})
            raise

    def search(self, query: str, top_k: int = 5, collection_name: str = "hospital_knowledge") -> List[Dict[str, Any]]:
        """Search for similar documents in specified collection."""
        try:
            if not query or not isinstance(query, str) or not query.strip():
                return []

            query_embedding = self._embed_texts([query])[0]
            results = self._index.query(
                namespace=self._get_collection(collection_name),
                vector=query_embedding,
                top_k=max(1, min(top_k, 20)),
                include_metadata=True,
            )
            matches = self._value(results, "matches", []) or []
            hits: List[Dict[str, Any]] = []
            for match in matches:
                metadata = self._restore_metadata(self._value(match, "metadata", {}))
                score = self._value(match, "score")
                hits.append({
                    "id": self._value(match, "id"),
                    "text": metadata.get("text", ""),
                    "metadata": metadata,
                    "distance": 1 - score if score is not None else None,
                })

            self.logger.debug(
                "Vector search completed",
                extra={"result_count": len(hits), "namespace": collection_name},
            )
            return hits

        except Exception as e:
            self.logger.error("Failed to search vector store", extra={"error_type": type(e).__name__})
            return []

    def index_hospital_data(self, hospital_data: Dict[str, Any]) -> None:
        """Index hospital data into the vector store according to hospital_data.json structure."""
        try:
            if not hospital_data:
                self.logger.warning("No hospital data provided for indexing")
                return

            record_types = [
                "user", "doctor", "validation_rule", "process_rule", "formatting_rule",
                "reference_response", "hospital_info",
            ]
            existing_records = self._get_records(
                "hospital_knowledge",
                {"type": {"$in": record_types}},
            )

            docs: List[str] = []
            metas: List[Dict[str, Any]] = []

            def add_doc(content: str, meta: Dict[str, Any]):
                if content and content.strip():
                    docs.append(content.strip())
                    metas.append(meta)

            # Index users data according to hospital_data.json structure
            users = hospital_data.get("users", [])
            if isinstance(users, list):
                for user in users:
                    if isinstance(user, dict):
                        text = (
                            f"User: {user.get('name', '')} | Username: {user.get('username', '')} | "
                            f"Role: {user.get('role', '')} | Email: {user.get('email', '')} | "
                            f"Phone: {user.get('phone', '')} | Department: {user.get('department', '')} | "
                            f"Employee ID: {user.get('employee_id', '')} | Position: {user.get('position', '')}"
                        )
                        add_doc(text, {
                            "type": "user",
                            "username": user.get("username", ""),
                            "name": user.get("name", ""),
                            "role": user.get("role", ""),
                            "data": user
                        })

            # Index doctors according to hospital_data.json structure
            doctors = hospital_data.get("doctors", [])
            if isinstance(doctors, list):
                for doctor in doctors:
                    if isinstance(doctor, dict):
                        text = (
                            f"Doctor: {doctor.get('name', '')} | Specialty: {doctor.get('specialty', '')} | "
                            f"Shift: {doctor.get('shift', '')} | "
                            f"Available Slots: {doctor.get('slots', [])} | "
                            f"ID: {doctor.get('id', '')}"
                        )
                        add_doc(text, {
                            "type": "doctor",
                            "id": doctor.get("id", ""),
                            "name": doctor.get("name", ""),
                            "shift": doctor.get("shift", ""),
                            "specialty": doctor.get("specialty", ""),
                            "data": doctor
                        })

            # Index request validation rules
            request_validation = hospital_data.get("request_validation", {})
            if request_validation:
                for key, rules in request_validation.items():
                    if isinstance(rules, list):
                        for rule in rules:
                            add_doc(f"Request Validation - {key}: {rule}", {
                                "type": "validation_rule",
                                "category": key,
                                "data": rule
                            })

            # Index process logic rules
            process_logic = hospital_data.get("process_logic", {})
            if process_logic:
                for key, rules in process_logic.items():
                    if isinstance(rules, list):
                        for rule in rules:
                            add_doc(f"Process Logic - {key}: {rule}", {
                                "type": "process_rule",
                                "category": key,
                                "data": rule
                            })

            # Index response formatting rules
            response_formatting = hospital_data.get("response_formatting", {})
            if response_formatting:
                for key, rules in response_formatting.items():
                    if isinstance(rules, list):
                        for rule in rules:
                            add_doc(f"Response Formatting - {key}: {rule}", {
                                "type": "formatting_rule",
                                "category": key,
                                "data": rule
                            })

            # Index reference response structure
            reference_response = hospital_data.get("reference_response", {})
            if reference_response:
                add_doc(f"Reference Response Structure: {json.dumps(reference_response)}", {
                    "type": "reference_response",
                    "data": reference_response
                })

            # Index general hospital information
            hospital_name = hospital_data.get("hospital", "")
            if hospital_name:
                add_doc(f"Hospital Name: {hospital_name}", {
                    "type": "hospital_info",
                    "key": "hospital_name",
                    "data": hospital_name
                })

            indexed_ids = self.upsert_documents(
                documents=docs,
                metadatas=metas,
                collection_name="hospital_knowledge",
            ) if docs else []
            stale_ids = [record["id"] for record in existing_records if record["id"] not in indexed_ids]
            for start in range(0, len(stale_ids), self.DELETE_BATCH_SIZE):
                self._index.delete(
                    ids=stale_ids[start:start + self.DELETE_BATCH_SIZE],
                    namespace="hospital_knowledge",
                )
            if docs:
                self.logger.info("Hospital data indexed successfully", extra={"document_count": len(docs)})

        except Exception as e:
            self.logger.error("Failed to index hospital data", extra={"error_type": type(e).__name__})
            raise

    def create_chat_message(self, user: str, role: str, content: str) -> Dict[str, Any]:
        """Store chat message in vector database."""
        try:
            if not user or not role or not content:
                return {"success": False, "error": "Missing required fields"}

            message_id = str(uuid.uuid4())
            timestamp = datetime.now().isoformat()

            text = f"User: {user} | Role: {role} | Content: {content}"
            metadata = {
                "type": "chat_message",
                "user": user,
                "role": role,
                "content": content,
                "timestamp": timestamp,
                "message_id": message_id
            }

            self.upsert_documents(
                documents=[text],
                metadatas=[metadata],
                ids=[message_id],
                collection_name="chat_history"
            )

            self.logger.info("Chat message persisted")
            return {"success": True, "id": message_id, "message": "Chat message created successfully"}

        except Exception as e:
            self.logger.error("Failed to create chat message", extra={"error_type": type(e).__name__})
            return {"success": False, "error": str(e)}

    def get_last_n_chat_messages(self, user: str, n: int = 5) -> Dict[str, Any]:
        """Get last N chat messages for a user from vector database."""
        try:
            if not user or n <= 0:
                return {"success": True, "data": []}

            results = self._get_records("chat_history", {"user": user})
            if not results:
                return {"success": True, "data": []}

            messages = []
            seen_message_ids = set()
            for record in results:
                metadata = record["metadata"]
                if metadata and metadata.get("user") == user:
                    message_id = metadata.get("message_id") or record.get("id")
                    if message_id in seen_message_ids:
                        continue
                    seen_message_ids.add(message_id)
                    messages.append({
                        "id": message_id,
                        "user": metadata.get("user"),
                        "role": metadata.get("role"),
                        "content": metadata.get("content"),
                        "timestamp": metadata.get("timestamp")
                    })

            messages.sort(key=lambda x: x.get("timestamp", ""))
            messages = messages[-n:] if len(messages) > n else messages

            return {"success": True, "data": messages}

        except Exception as e:
            self.logger.error("Failed to get chat messages", extra={"error_type": type(e).__name__})
            return {"success": False, "error": str(e)}

    def create_appointment(self, appointment_data: Dict[str, Any]) -> Dict[str, Any]:
        """Store appointment in vector database."""
        try:
            if not appointment_data or not isinstance(appointment_data, dict):
                return {"success": False, "error": "Invalid appointment data"}

            appointment_id = str(uuid.uuid4())
            timestamp = datetime.now().isoformat()

            text = (
                f"Appointment: {appointment_data.get('patient_name', '')} with "
                f"{appointment_data.get('doctor_name', '')} | "
                f"Specialty: {appointment_data.get('specialty', '')} | "
                f"Date: {appointment_data.get('appointment_date', '')} | "
                f"Time: {appointment_data.get('appointment_time', '')} | "
                f"Status: {appointment_data.get('status', 'confirmed')}"
            )

            metadata = {
                "type": "appointment",
                "appointment_id": appointment_id,
                "patient_name": appointment_data.get("patient_name", ""),
                "doctor_name": appointment_data.get("doctor_name", ""),
                "specialty": appointment_data.get("specialty", ""),
                "appointment_time": appointment_data.get("appointment_time", ""),
                "appointment_date": appointment_data.get("appointment_date", ""),
                "requested_time": appointment_data.get("requested_time", ""),
                "requested_date": appointment_data.get("requested_date", ""),
                "duration": appointment_data.get("duration", "30 minutes"),
                "status": appointment_data.get("status", "confirmed"),
                "created_at": timestamp
            }

            self.upsert_documents(
                documents=[text],
                metadatas=[metadata],
                ids=[appointment_id],
                collection_name="appointments"
            )

            self.logger.info("Appointment created")
            return {"success": True, "id": appointment_id, "message": "Appointment created successfully"}

        except Exception as e:
            self.logger.error("Failed to create appointment", extra={"error_type": type(e).__name__})
            return {"success": False, "error": str(e)}

    def cancel_appointment(self, appointment_id: str, user_role: str, requesting_user: str, reason: str = "") -> Dict[str, Any]:
        """Cancel an appointment with role-based authorization."""
        try:
            if not appointment_id or not user_role or not requesting_user:
                return {"success": False, "error": "Missing required fields"}

            # Get the appointment
            results = self._get_records("appointments", {"appointment_id": appointment_id}, limit=1)
            if not results:
                return {"success": False, "error": "Appointment not found"}

            appointment_metadata = results[0]["metadata"]

            # Check if already cancelled
            if appointment_metadata.get("status") == "cancelled":
                return {"success": False, "error": "Appointment is already cancelled"}

            # Role-based authorization according to hospital_data.json access control
            patient_name = appointment_metadata.get("patient_name", "")
            doctor_name = appointment_metadata.get("doctor_name", "")

            if user_role == "user":
                # Users can only cancel their own appointments
                if requesting_user.lower() != patient_name.lower():
                    return {"success": False, "error": "You are not authorized to cancel this appointment"}
            elif user_role == "doctor":
                # Doctors can cancel their own appointments
                if requesting_user.lower() not in doctor_name.lower():
                    return {"success": False, "error": "You can only cancel your own appointments"}
            elif user_role in ["employee", "admin", "system"]:
                # Employees, admins and systems can cancel any appointment
                pass
            else:
                return {"success": False, "error": "Invalid user role"}

            # Update appointment status to cancelled
            updated_metadata = appointment_metadata.copy()
            updated_metadata["status"] = "cancelled"
            updated_metadata["cancelled_at"] = datetime.now().isoformat()
            updated_metadata["cancelled_by"] = requesting_user
            updated_metadata["cancellation_reason"] = reason

            # Update the document text
            updated_text = (
                f"Appointment: {updated_metadata.get('patient_name', '')} with "
                f"{updated_metadata.get('doctor_name', '')} | "
                f"Specialty: {updated_metadata.get('specialty', '')} | "
                f"Date: {updated_metadata.get('appointment_date', '')} | "
                f"Time: {updated_metadata.get('appointment_time', '')} | "
                f"Status: cancelled"
            )

            # Update in vector store
            self.upsert_documents(
                documents=[updated_text],
                metadatas=[updated_metadata],
                ids=[appointment_id],
                collection_name="appointments"
            )

            self.logger.info("Appointment cancelled")
            return {
                "success": True,
                "message": "Appointment cancelled successfully",
                "appointment_id": appointment_id,
                "cancelled_by": requesting_user,
                "cancelled_at": updated_metadata["cancelled_at"]
            }

        except Exception as e:
            self.logger.error("Failed to cancel appointment", extra={"error_type": type(e).__name__})
            return {"success": False, "error": str(e)}

    def get_all_appointments(self) -> Dict[str, Any]:
        """Get all appointments from vector database."""
        try:
            results = self._get_records("appointments", {"type": "appointment"})
            if not results:
                return {"success": True, "data": []}

            appointments = []
            for record in results:
                metadata = record["metadata"]
                if metadata:
                    appointments.append({
                        "id": metadata.get("appointment_id"),
                        "patient_name": metadata.get("patient_name"),
                        "doctor_name": metadata.get("doctor_name"),
                        "specialty": metadata.get("specialty"),
                        "appointment_time": metadata.get("appointment_time"),
                        "appointment_date": metadata.get("appointment_date"),
                        "requested_time": metadata.get("requested_time"),
                        "requested_date": metadata.get("requested_date"),
                        "duration": metadata.get("duration"),
                        "status": metadata.get("status"),
                        "created_at": metadata.get("created_at"),
                        "cancelled_at": metadata.get("cancelled_at"),
                        "cancelled_by": metadata.get("cancelled_by"),
                        "cancellation_reason": metadata.get("cancellation_reason")
                    })

            return {"success": True, "data": appointments}

        except Exception as e:
            self.logger.error("Failed to get appointments", extra={"error_type": type(e).__name__})
            return {"success": False, "error": str(e)}

    def get_hospital_data(self) -> Dict[str, Any]:
        """Get hospital data from vector database."""
        try:
            results = self._get_records(
                "hospital_knowledge",
                {"type": {"$in": ["user", "doctor", "validation_rule", "process_rule", "formatting_rule",
                                   "reference_response", "hospital_info"]}},
            )
            if not results:
                return {"success": True, "data": {}}

            hospital_data = {
                "users": [],
                "doctors": [],
                "request_validation": {},
                "process_logic": {},
                "response_formatting": {},
                "reference_response": {},
                "hospital": ""
            }

            seen_entities = set()
            for record in results:
                metadata = record["metadata"]
                if not metadata:
                    continue

                data_type = metadata.get("type")
                raw_data = metadata.get("data")

                if raw_data:
                    try:
                        if isinstance(raw_data, str):
                            try:
                                parsed_data = json.loads(raw_data)
                            except json.JSONDecodeError:
                                parsed_data = raw_data
                        else:
                            parsed_data = raw_data

                        if data_type == "user" and isinstance(hospital_data["users"], list):
                            entity_id = metadata.get("username") or metadata.get("name") or record["id"]
                            if entity_id in seen_entities:
                                continue
                            seen_entities.add(entity_id)
                            hospital_data["users"].append(parsed_data)
                        elif data_type == "doctor" and isinstance(hospital_data["doctors"], list):
                            entity_id = metadata.get("id") or metadata.get("name") or record["id"]
                            if entity_id in seen_entities:
                                continue
                            seen_entities.add(entity_id)
                            hospital_data["doctors"].append(parsed_data)
                        elif data_type == "validation_rule":
                            category = metadata.get("category", "")
                            if category not in hospital_data["request_validation"]:
                                hospital_data["request_validation"][category] = []
                            hospital_data["request_validation"][category].append(parsed_data)
                        elif data_type == "process_rule":
                            category = metadata.get("category", "")
                            if category not in hospital_data["process_logic"]:
                                hospital_data["process_logic"][category] = []
                            hospital_data["process_logic"][category].append(parsed_data)
                        elif data_type == "formatting_rule":
                            category = metadata.get("category", "")
                            if category not in hospital_data["response_formatting"]:
                                hospital_data["response_formatting"][category] = []
                            hospital_data["response_formatting"][category].append(parsed_data)
                        elif data_type == "reference_response":
                            hospital_data["reference_response"] = parsed_data
                        elif data_type == "hospital_info":
                            key = metadata.get("key", "")
                            if key == "hospital_name":
                                hospital_data["hospital"] = parsed_data
                    except (json.JSONDecodeError, TypeError) as e:
                        self.logger.warning(
                            "Failed to parse indexed data",
                            extra={"error_type": type(e).__name__, "record_type": data_type},
                        )

            return {"success": True, "data": hospital_data}

        except Exception as e:
            self.logger.error("Failed to get hospital data", extra={"error_type": type(e).__name__})
            return {"success": False, "error": str(e)}
