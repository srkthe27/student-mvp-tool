import os
from huggingface_hub import snapshot_download

HUGGINGFACEHUB_API_TOKEN = os.getenv("HUGGINGFACEHUB_API_TOKEN")

snapshot_download(
    repo_id="google/embeddinggemma-300m", 
    local_dir="./sentence-transformers/all-mpnet-base-v2",
    token=HUGGINGFACEHUB_API_TOKEN
    )