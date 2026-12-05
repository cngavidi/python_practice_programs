import logging
from types import SimpleNamespace
from unittest.mock import Mock

import tiktoken
import pytest

from services.vector_store_service import VectorStoreService


def make_service():
    service = VectorStoreService.__new__(VectorStoreService)
    service.logger = logging.getLogger(__name__)
    service._encoding = tiktoken.get_encoding("cl100k_base")
    service._chunk_size = 400
    service._chunk_overlap = 40
    service._embedding_model = "text-embedding-3-small"
    service._vector_config = SimpleNamespace(embedding_dimension=4)
    service.openai_client = Mock()
    service._index = Mock()
    return service


def test_chunk_text_never_exceeds_configured_token_limit():
    service = make_service()

    chunks = service._chunk_text(" ".join(["appointment"] * 1000))

    assert len(chunks) > 1
    assert all(len(service._encoding.encode(chunk)) <= service._chunk_size for chunk in chunks)


def test_upsert_keeps_short_user_and_appointment_records_individual():
    service = make_service()
    service.openai_client.embeddings.create.return_value.data = [
        SimpleNamespace(index=index, embedding=[0.1, 0.2, 0.3, 0.4])
        for index in range(2)
    ]

    stored_ids = service.upsert_documents(
        documents=["User: Alice | Username: alice", "Appointment: Alice with Dr. Smith"],
        metadatas=[
            {"type": "user", "username": "alice"},
            {"type": "appointment", "appointment_id": "appointment-1"},
        ],
        collection_name="hospital_knowledge",
    )

    assert len(stored_ids) == 2
    vectors = service._index.upsert.call_args.kwargs["vectors"]
    assert len(vectors) == 2
    assert {vector["metadata"]["type"] for vector in vectors} == {"user", "appointment"}


def test_oversized_appointment_is_rejected_instead_of_split_across_chunks():
    service = make_service()
    document = "appointment"
    while len(service._encoding.encode(document)) <= service._chunk_size:
        document += " appointment"

    with pytest.raises(ValueError, match="appointment record must fit"):
        service.upsert_documents(
            documents=[document],
            metadatas=[{"type": "appointment", "appointment_id": "appointment-1"}],
            collection_name="appointments",
        )


def test_hospital_index_builds_one_document_per_user():
    service = make_service()
    service._get_records = Mock(return_value=[])
    service.upsert_documents = Mock(return_value=["user-1", "user-2"])

    service.index_hospital_data({
        "users": [
            {"username": "alice", "name": "Alice"},
            {"username": "bob", "name": "Bob"},
        ]
    })

    documents = service.upsert_documents.call_args.kwargs["documents"]
    user_documents = [document for document in documents if document.startswith("User:")]
    assert len(user_documents) == 2


def test_appointment_creation_passes_one_record_to_vector_store():
    service = make_service()
    service.upsert_documents = Mock(return_value=["appointment-1"])

    result = service.create_appointment({"patient_name": "Alice", "doctor_name": "Dr. Smith"})

    assert result["success"]
    assert len(service.upsert_documents.call_args.kwargs["documents"]) == 1