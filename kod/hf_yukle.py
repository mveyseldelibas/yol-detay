"""hf/ klasorunu Hugging Face veri setine GIZLI olarak yukler. Depo herkese acik bulunursa hicbir sey yuklemeden durur.
Kullanim: python hf_yukle.py [depo]   (varsayilan mvdelibas/tr-yol-detay)"""
import sys
from pathlib import Path

from huggingface_hub import HfApi

K = Path(__file__).resolve().parents[1]
DEPO = sys.argv[1] if len(sys.argv) > 1 else "mvdelibas/tr-yol-detay"
api = HfApi()
api.create_repo(DEPO, repo_type="dataset", private=True, exist_ok=True)
bilgi = api.dataset_info(DEPO)
if not bilgi.private:
    raise SystemExit(f"{DEPO} herkese acik; gizli yukleme kurali geregi durduruldu")
api.upload_folder(repo_id=DEPO, repo_type="dataset", folder_path=K / "hf",
                  allow_patterns=["README.md", "ozet.json", "ozet_il.csv", "yol-detay.gif", "yollar/*.parquet", "noktalar/*.parquet"],
                  commit_message="Yol Detay: il dosyalari ve kart")
api.upload_folder(repo_id=DEPO, repo_type="dataset", folder_path=K / "model", path_in_repo="model",
                  allow_patterns=["serit_model.joblib", "olcum.json", "sinif_secim.json"], commit_message="Serit modeli ve sinama")
print(DEPO, "gizli:", api.dataset_info(DEPO).private, "dosya:", len(api.list_repo_files(DEPO, repo_type="dataset")))
