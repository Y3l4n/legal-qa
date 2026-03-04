from .index_setup import IndexSetup, model_1, model_bge # test local nho bo dau cham, outside thi them vao
from qdrant_client import models
from FlagEmbedding import FlagReranker

COLLECTION_NAME = 'law_new_aiteam'
index_setup_instance = IndexSetup(
    collection_name=COLLECTION_NAME,
    data_path='C:/Users/Admin/Downloads/water/preprocess/merged_all.json'
)

# Define vector names to match index_setup.py
vec_dense_1 = 'dense_1'
vec_dense_bge = 'dense_bge'
vec_sparse_bge = 'sparse_bge'

# Load reranker ONCE at module level (not per request!)
reranker = FlagReranker('namdp-ptit/ViRanker', use_fp16=True, device="cuda:0")

class QdrantSearch:
    def __init__(self, collection_name: str):
        self.client = index_setup_instance.client
        self.collection_name = collection_name
        
    def search(self, query: str, top_k: int = 20, hnsw_ef: int = 128):
    
        query_emb_1 = model_1.encode(query).tolist()
        query_emb_bge = model_bge.encode(query, return_dense=True, return_sparse=True)
        
        bge_dense_query = query_emb_bge['dense_vecs'].tolist()
        bge_sparse_weight_dict = query_emb_bge['lexical_weights']
        bge_sparse_query = models.SparseVector(
            indices=[int(k) for k in bge_sparse_weight_dict.keys()],
            values=list(bge_sparse_weight_dict.values())
        )
        
        search_params = models.SearchParams(
            hnsw_ef=hnsw_ef
        )
        
        results = self.client.query_points(
            collection_name=self.collection_name,
            prefetch=[
                models.Prefetch(query=query_emb_1, using=vec_dense_1, limit=top_k),
                models.Prefetch(query=bge_dense_query, using=vec_dense_bge, limit=top_k),
                models.Prefetch(query=bge_sparse_query, using=vec_sparse_bge, limit=top_k),
            ],
            query=models.RrfQuery(rrf=models.Rrf(k=60)),
            search_params=search_params,
            with_payload=True,
            limit=top_k
        )
        return results.points
    
    def search_with_rerank(self, query: str, top_k: int = 20, rerank: bool = True):
        
        limit = top_k * 2 if rerank else top_k
        points = self.search(query, top_k=limit)
        
        results = []
        for point in points:
            results.append({
                'score': point.score,
                'text': point.payload['text'],
                'metadata': point.payload['metadata']
            })
        
        if rerank:
            pairs = [[query, res['text']] for res in results]
            scores = reranker.compute_score(pairs, normalize=True)
            
            for doc, score in zip(results, scores):
                doc['rerank_score'] = score
            
            results = sorted(results, key=lambda x: x['rerank_score'], reverse=True)[:top_k]
            
        return results[:top_k]


# Create a singleton instance for import by other modules
qdrant_search = QdrantSearch(collection_name=COLLECTION_NAME)
    
if __name__ == "__main__":
    search_instance = QdrantSearch(collection_name=COLLECTION_NAME)
    query_text = "thu tuc lam giay chung nhan su dung dat"
    
    results = search_instance.search_with_rerank(query_text)
    
    for idx, res in enumerate(results):
        print(f"Result {idx+1}:")
        print(f"Rerank score: {res['rerank_score']} | Original score: {res['score']}")
        print(f"Text: {res['text']}")
        print(f"Metadata: {res['metadata']}")
        print("-" * 50)