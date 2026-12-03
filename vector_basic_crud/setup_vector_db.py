import json

import chromadb
from chromadb.utils import embedding_functions


def setup_vector_database():
    print("🚀 Setting up vector database...")

    chroma_dir = ".chroma"

    client = chromadb.PersistentClient(path=chroma_dir)
    print("✅ PersistentClient initialized")

    embedding_function = embedding_functions.DefaultEmbeddingFunction()
    print("✅ Using default embedding function")

    for collection in client.list_collections():
        #client.delete_collection(name="json_docs3")
        print(f"All collections: {collection}")

    collection = client.get_or_create_collection(
        name="json_docs3",
        embedding_function=embedding_function
    )
    print("✅ Collection ready")

    docs = [
        {"id": "1", "name": "Alice", "role": "engineer"},
        {"id": "2", "product": "iPhone", "price": 999},
        {"id": "3", "event": "cricket match", "location": "India"},
        {"id": "4", "message": "hello world"},
        {"id": "5", "title": "secret doc", "access": "restricted"},
        {"id": "6", "technology": "Python", "category": "programming"},
        {"id": "7", "sport": "football", "location": "stadium"},
        {"id": "8", "food": "pizza", "type": "Italian"}
    ]

    ids = []
    documents = []
    metadatas = []

    for d in docs:
        ids.append(d["id"])
        documents.append(json.dumps(d))
        metadatas.append({k: v for k, v in d.items() if k != "id"})

    collection.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadatas
    )

    print(f"📊 Count after insert: {collection.count()}")
    return True


def verify():
    print("\n🔍 Verifying persistence...")

    client = chromadb.PersistentClient(path=".chroma")

    for collection in client.list_collections():
        print(f"Collection: {collection}")

    collection = client.get_collection(
        name="json_docs3",
        embedding_function=embedding_functions.DefaultEmbeddingFunction()
    )

    count = collection.count()
    print(f"📊 Loaded count: {count}")

    results = collection.query(
        query_texts=["engineer"],
        n_results=count
    )

    print("\n🎯 Query results:")
    for i, doc in enumerate(results["documents"][0]):
        print(f"{i + 1}. {doc}")

    collection.delete(ids=["8"])

    results1 = collection.query(
        query_texts=["engineer"],
        n_results=count
    )

    print("\n🎯 Query results:")
    for i, doc in enumerate(results1["documents"][0]):
        print(f"{i + 1}. {doc}")

    update_doc = json.dumps({"id": "7", "sport": "football", "location": "stadium"})
    collection.update(
        ids=["7"],
        documents=[update_doc])

    results2 = collection.query(
        query_texts=["engineer"],
        n_results=count
    )

    print("\n🎯 Query results:")
    for i, doc in enumerate(results2["documents"][0]):
        print(f"{i + 1}. {doc}")


if __name__ == "__main__":
    #setup_vector_database()
    verify()
