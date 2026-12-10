import json
import sys
import hashlib
from pathlib import Path
import voyageai
import numpy as np
from dotenv import load_dotenv

load_dotenv()
vo = voyageai.Client()

MODEL = "voyage-4"
# 以這個檔案所在的目錄為基準, 不受啟動目錄影響(例如從別的資料夾啟動 API 伺服器)
BASE_DIR = Path(__file__).resolve().parent
FOOD_DB_PATH = BASE_DIR / "data" / "food_db.json"
EMB_PATH = BASE_DIR / "data" / "food_db_embds.npz"
BATCH_SIZE = 1000

def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def to_text(food :dict) -> str:
    return f"{food['name']} {' '.join(food['aliases'])}"

def save_embeddings(ids: list[str], texts: list[str], embds: list[list[float]]) -> None:
    assert len(ids) == len(texts) == len(embds), "ids、texts、embds 筆數不一致"
    assert len(set(ids)) == len(ids), "id 有重複"
    np.savez(
        EMB_PATH,
        ids=np.array(ids),
        hashes=np.array([text_hash(t) for t in texts]),
        embds=np.array(embds, dtype=np.float32),
        model=np.array(MODEL),
    )

def build_embeddings(vo, foods: list[dict], to_text, batch_size: int = BATCH_SIZE) -> None:
    ids = [f["id"] for f in foods]
    texts = [to_text(f) for f in foods]   # to_text 就是現在組 documents 的方式

    # 讀取舊檔，能重用的就重用
    cache: dict[str, np.ndarray] = {}
    try:
        with np.load(EMB_PATH) as old:
            if str(old["model"]) == MODEL:
                for i, h, e in zip(old["ids"], old["hashes"], old["embds"]):
                    cache[f"{i}:{h}"] = e
    except FileNotFoundError:
        pass

    keys = [f"{i}:{text_hash(t)}" for i, t in zip(ids, texts)]
    todo = [n for n, k in enumerate(keys) if k not in cache]
    print(f"重用 {len(foods) - len(todo)} 筆，需要重新計算 {len(todo)} 筆")

    for start in range(0, len(todo), batch_size):
        batch = todo[start:start + batch_size]
        print(f"  Embedding batch {start} to {start + len(batch)}...")
        result = vo.embed([texts[n] for n in batch], model=MODEL, input_type="document")
        for n, e in zip(batch, result.embeddings):
            cache[keys[n]] = np.asarray(e, dtype=np.float32)

    save_embeddings(ids, texts, [cache[k] for k in keys])

def load_embeddings(foods: list[dict], to_text) -> np.ndarray:
    """回傳的矩陣第 i 列一定對應 foods[i]，對不上就直接報錯。"""
    try:
        data = np.load(EMB_PATH)
    except FileNotFoundError:
        raise ValueError(f"{EMB_PATH} 不存在，請先執行 build_embeddings")

    if str(data["model"]) != MODEL:
        raise ValueError(f"embedding 是用 {data['model']} 產生的，目前設定是 {MODEL}")

    ids = data["ids"]
    hashes = data["hashes"]
    index = {i: n for n, i in enumerate(ids)}
    rows, missing, stale = [], [], []
    for f in foods:
        n = index.get(f["id"])
        if n is None:
            missing.append(f["id"])
        elif hashes[n] != text_hash(to_text(f)):
            stale.append(f["id"])
        else:
            rows.append(n)

    if missing or stale:
        raise ValueError(f"embedding 已過期：缺少 {len(missing)} 筆、內容變動 {len(stale)} 筆，"
                         f"請重新執行 build_embeddings")
    return data["embds"][rows]

if __name__ == "__main__":
    # python build_food_index.py build
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        # build_food_index()
        with open(FOOD_DB_PATH, "r", encoding="utf-8") as f:
            food_db = json.load(f)
        build_embeddings(vo, food_db, to_text, batch_size=BATCH_SIZE)

    # python build_food_index.py load
    elif len(sys.argv) > 1 and sys.argv[1] == "load":
        with open(FOOD_DB_PATH, "r", encoding="utf-8") as f:
            food_db = json.load(f)
        doc_embds = load_embeddings(food_db, to_text)
        print(f"Loaded {len(doc_embds)} embeddings.")
        print(f"Embedding dimension: {len(doc_embds[0])}")