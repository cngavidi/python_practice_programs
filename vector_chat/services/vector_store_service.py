import json
import logging
import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional

import chromadb
import numpy as np
from chromadb.api.types import EmbeddingFunction, Documents, Embeddings
from openai import OpenAI

from utils.config_manager import config_manager


class OpenAIEmbeddingFunction(EmbeddingFunction[Documents]):
    """OpenAI embedding function for ChromaDB."""

    def __init__(self, openai_client: OpenAI, model: str = "text-embedding-3-small"):
        super().__init__()
        self._client = openai_client
        self._model = model
        self.logger = logging.getLogger(__name__)

    def __call__(self, input_data: Documents) -> Embeddings:
        """Generate embeddings for documents."""
        try:
            texts: List[str]
            if isinstance(input_data, str):
                texts = [input_data]
            else:
                texts = list(input_data) if input_data else []

            if not texts:
                return []

            resp = self._client.embeddings.create(model=self._model, input=texts)
            embeddings = [np.array(d.embedding, dtype=np.float32) for d in resp.data]
            return embeddings

        except Exception as e:
            self.logger.error(f"Failed to generate embeddings: {e}")
            raise


class VectorStoreService:
    """Service for vector store operations with complete data persistence."""

    def __init__(self, openai_client: OpenAI):
        self.config = config_manager.get_config()
        self.logger = logging.getLogger(__name__)

        # Initialize OpenAI embedding function
        self._embed = OpenAIEmbeddingFunction(
            openai_client,
            model=self.config.vector_store.embedding_model
        )

        # Initialize ChromaDB with PersistentClient for proper file system persistence
        self._db = chromadb.PersistentClient(path=self.config.vector_store.persist_dir)

        # Create separate collections for different data types
        self._hospital_collection = self._db.get_or_create_collection(
            name="hospital_knowledge",
            embedding_function=self._embed,
            metadata={"hnsw:space": "cosine"},
        )

        self._chat_collection = self._db.get_or_create_collection(
            name="chat_history",
            embedding_function=self._embed,
            metadata={"hnsw:space": "cosine"},
        )

        self._appointment_collection = self._db.get_or_create_collection(
            name="appointments",
            embedding_function=self._embed,
            metadata={"hnsw:space": "cosine"},
        )

    def _get_collection(self, collection_name: str):
        """Get collection by name."""
        collections = {
            "hospital_knowledge": self._hospital_collection,
            "chat_history": self._chat_collection,
            "appointments": self._appointment_collection
        }
        return collections.get(collection_name, self._hospital_collection)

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

    def upsert_documents(
            self,
            documents: List[str],
            metadatas: List[Dict[str, Any]],
            ids: Optional[List[str]] = None,
            collection_name: str = "hospital_knowledge"
    ) -> None:
        """Upsert documents into the specified vector store collection."""
        try:
            if not documents:
                self.logger.warning("No documents provided for upsert")
                return

            if not ids:
                ids = [str(uuid.uuid4()) for _ in documents]

            cleaned_metadatas = []
            for metadata in metadatas:
                if metadata is None:
                    cleaned_metadatas.append({})
                else:
                    cleaned_metadatas.append(self._clean_metadata(metadata))

            collection = self._get_collection(collection_name)
            collection.upsert(
                documents=documents,
                metadatas=cleaned_metadatas,
                ids=ids
            )
            self.logger.info(f"Upserted {len(documents)} documents to {collection_name}")

        except Exception as e:
            self.logger.error(f"Failed to upsert documents: {e}")
            raise

    def search(self, query: str, top_k: int = 5, collection_name: str = "hospital_knowledge") -> List[Dict[str, Any]]:
        """Search for similar documents in specified collection."""
        try:
            if not query or not isinstance(query, str) or not query.strip():
                return []

            collection = self._get_collection(collection_name)
            results = collection.query(
                query_texts=[query],
                n_results=max(1, min(top_k, 20))
            )

            ids = results.get("ids") if results else None
            docs = results.get("documents") if results else None
            metas = results.get("metadatas") if results else None
            dists = results.get("distances") if results else None

            if not ids or not ids[0]:
                return []

            if not dists or not dists[0]:
                dists = [[None] * len(ids[0])]

            hits: List[Dict[str, Any]] = []
            for i, doc_id in enumerate(ids[0]):
                text_val = docs[0][i] if docs and len(docs[0]) > i else ""
                meta_val = metas[0][i] if metas and len(metas[0]) > i else {}
                dist_val = dists[0][i] if dists and len(dists[0]) > i else None

                parsed_meta = {}
                if isinstance(meta_val, dict):
                    for k, v in meta_val.items():
                        try:
                            if isinstance(v, str) and (v.startswith('[') or v.startswith('{')):
                                parsed_meta[k] = json.loads(v)
                            else:
                                parsed_meta[k] = v
                        except (json.JSONDecodeError, TypeError):
                            parsed_meta[k] = v

                hits.append({
                    "id": doc_id,
                    "text": text_val,
                    "metadata": parsed_meta,
                    "distance": dist_val,
                })

            self.logger.debug(f"Found {len(hits)} similar documents for query in {collection_name}")
            return hits

        except Exception as e:
            self.logger.error(f"Failed to search vector store: {e}")
            return []

    def index_hospital_data(self, hospital_data: Dict[str, Any]) -> None:
        """Index hospital data into the vector store according to hospital_data.json structure."""
        try:
            if not hospital_data:
                self.logger.warning("No hospital data provided for indexing")
                return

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

            if docs:
                self.upsert_documents(documents=docs, metadatas=metas, collection_name="hospital_knowledge")
                self.logger.info(f"Hospital data indexed successfully - {len(docs)} documents")

        except Exception as e:
            self.logger.error(f"Failed to index hospital data: {e}")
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

            self.logger.info(f"Chat message created with ID: {message_id}")
            return {"success": True, "id": message_id, "message": "Chat message created successfully"}

        except Exception as e:
            self.logger.error(f"Failed to create chat message: {e}")
            return {"success": False, "error": str(e)}

    def get_last_n_chat_messages(self, user: str, n: int = 5) -> Dict[str, Any]:
        """Get last N chat messages for a user from vector database."""
        try:
            if not user or n <= 0:
                return {"success": True, "data": []}

            results = self._chat_collection.get(
                where={"user": user},
                limit=n * 2
            )

            if not results or not results.get("metadatas"):
                return {"success": True, "data": []}

            messages = []
            metadatas = results.get("metadatas", [])
            ids = results.get("ids", [])

            for i, metadata in enumerate(metadatas):
                if metadata and metadata.get("user") == user:
                    messages.append({
                        "id": ids[i] if i < len(ids) else None,
                        "user": metadata.get("user"),
                        "role": metadata.get("role"),
                        "content": metadata.get("content"),
                        "timestamp": metadata.get("timestamp")
                    })

            messages.sort(key=lambda x: x.get("timestamp", ""))
            messages = messages[-n:] if len(messages) > n else messages

            return {"success": True, "data": messages}

        except Exception as e:
            self.logger.error(f"Failed to get chat messages: {e}")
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

            self.logger.info(f"Appointment created with ID: {appointment_id}")
            return {"success": True, "id": appointment_id, "message": "Appointment created successfully"}

        except Exception as e:
            self.logger.error(f"Failed to create appointment: {e}")
            return {"success": False, "error": str(e)}

    def cancel_appointment(self, appointment_id: str, user_role: str, requesting_user: str, reason: str = "") -> Dict[str, Any]:
        """Cancel an appointment with role-based authorization."""
        try:
            if not appointment_id or not user_role or not requesting_user:
                return {"success": False, "error": "Missing required fields"}

            # Get the appointment
            results = self._appointment_collection.get(
                where={"appointment_id": appointment_id}
            )

            if not results or not results.get("metadatas") or not results["metadatas"]:
                return {"success": False, "error": "Appointment not found"}

            appointment_metadata = results["metadatas"][0]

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

            self.logger.info(f"Appointment {appointment_id} cancelled by {requesting_user}")
            return {
                "success": True,
                "message": "Appointment cancelled successfully",
                "appointment_id": appointment_id,
                "cancelled_by": requesting_user,
                "cancelled_at": updated_metadata["cancelled_at"]
            }

        except Exception as e:
            self.logger.error(f"Failed to cancel appointment: {e}")
            return {"success": False, "error": str(e)}

    def get_all_appointments(self) -> Dict[str, Any]:
        """Get all appointments from vector database."""
        try:
            results = self._appointment_collection.get(
                where={"type": "appointment"}
            )

            if not results or not results.get("metadatas"):
                return {"success": True, "data": []}

            appointments = []
            metadatas = results.get("metadatas", [])

            for metadata in metadatas:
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
            self.logger.error(f"Failed to get appointments: {e}")
            return {"success": False, "error": str(e)}

    def get_hospital_data(self) -> Dict[str, Any]:
        """Get hospital data from vector database."""
        try:
            results = self._hospital_collection.get(
                where={"type": {"$in": ["user", "doctor", "validation_rule", "process_rule", "formatting_rule",
                                        "reference_response", "hospital_info"]}}
            )

            if not results or not results.get("metadatas"):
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

            metadatas = results.get("metadatas", [])
            for metadata in metadatas:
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
                            hospital_data["users"].append(parsed_data)
                        elif data_type == "doctor" and isinstance(hospital_data["doctors"], list):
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
                        self.logger.warning(f"Failed to parse data for {data_type}: {e}")

            return {"success": True, "data": hospital_data}

        except Exception as e:
            self.logger.error(f"Failed to get hospital data: {e}")
            return {"success": False, "error": str(e)}
