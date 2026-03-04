import os, tqdm, json
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import config
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient, models
from FlagEmbedding import BGEM3FlagModel

model_1 = SentenceTransformer('AITeamVN/Vietnamese_Embedding', device="cuda:0")
model_bge = BGEM3FlagModel('BAAI/bge-m3', device="cuda:0", use_fp16=True)


class IndexSetup:
    def __init__(
        self,
        collection_name: str = 'law_new',
        data_path: str = None
    ):
        self.collection_name = collection_name
        self.client = QdrantClient(    
            url=config.QDRANT_URL,
            api_key=config.QDRANT_API_KEY,
            timeout=60
        )
        
        if not self.client.collection_exists(self.collection_name):
            print(f'No collection yet')
            if not data_path or not os.path.exists(data_path):
                raise ValueError('data_path error')
            
            check = self._init_collection(file_path=data_path)
            print(check)
        else:
            print('Collection ready')   

            
    def _init_collection(
        self,
        file_path: str,
        batch_size: int = 32
    ):
        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config={
                'dense_1': models.VectorParams(
                    size=1024,
                    distance=models.Distance.COSINE
                ),
                'dense_bge': models.VectorParams(
                    size=1024,
                    distance=models.Distance.COSINE
                ),
            },
            sparse_vectors_config={
                'sparse_bge': models.SparseVectorParams(
                    index=models.SparseIndexParams(
                        on_disk=False,
                    ),
                    # modifier=models.Modifier.IDF # inverse doc freq (in law repeated stuff is good ?)
                )
            },
            hnsw_config=models.HnswConfigDiff(
                m=16,
                ef_construct=100,
                full_scan_threshold=10000
            )
        )
        
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        for i in tqdm.tqdm(range(0, len(data), batch_size), desc="Upserting batches"):
            batch_data = data[i:i + batch_size]
            contents = [doc.get('text', '') for doc in batch_data]
            
            embeddings_1 = model_1.encode(contents).tolist()
            embeddings_bge = model_bge.encode(contents, return_dense=True, return_sparse=True)
            
            points = []
            for j, doc in enumerate(batch_data):
                
                # Convert BGE Lexical Weights (dict) to Qdrant SparseVector (indices/values)
                bge_weight_dict = embeddings_bge['lexical_weights'][j] # sparse
                sparse_vector_obj = models.SparseVector(
                    indices=[int(k) for k in bge_weight_dict.keys()],
                    values=list(bge_weight_dict.values())
                )
                
                points.append(
                    models.PointStruct(
                        id=i + j,  # Unique ID for each point (required)
                        vector={
                            'dense_1': embeddings_1[j],          # Dense 1
                            'dense_bge': embeddings_bge['dense_vecs'][j].tolist(), # Dense 2
                            'sparse_bge': sparse_vector_obj               # Sparse
                        },
                        payload={
                            'text': doc.get('text', ''),
                            'metadata': doc.get('metadata', {}),
                            # 'doc': doc.get('metadata', {}).get('doc', ''),
                            # 'chapter': doc.get('metadata', {}).get('chapter', ''),
                            # 'section': doc.get('metadata', {}).get('section'),
                            # 'article_ids': doc.get('metadata', {}).get('article_ids'),
                            # 'is_merged': doc.get('metadata', {}).get('is_merged', False)
                        }
                    )
                )
            
            self.client.upsert(
                collection_name=self.collection_name,
                points=points
            )
        
        return 'Indexing completed.'