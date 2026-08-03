import torch
import sys
from pathlib import Path

def inspect_checkpoint(path):
    print("=" * 50)
    print("Checkpoint:", path)
    if not Path(path).exists():
        print("Does not exist!")
        return
    try:
        chk = torch.load(path, map_location="cpu")
        print("Keys:", list(chk.keys()))
        if "classes" in chk:
            print("Classes:", chk["classes"])
        if "model_state_dict" in chk:
            state_dict = chk["model_state_dict"]
            print("State dict keys sample:", list(state_dict.keys())[:10])
    except Exception as e:
        print("Error:", e)

inspect_checkpoint("checkpoints/agriforge_crop_health_v1.pth")
inspect_checkpoint("checkpoints/agriforge_crop_health_resnet18_v1.pth")
