# AgriForge Datasets

This directory holds dataset documentation, metadata, and helper scripts. Raw training/validation images are intentionally excluded from Git via `.gitignore` (`datasets/raw/`, `datasets/processed/`).

---

## Supported Classes (13)

The disease classifier (`EfficientNet-B0`) is trained on **13 leaf classes** across two crops:

### Tomato (10 classes)
- `tomato_bacterial_spot`
- `tomato_early_blight`
- `tomato_healthy`
- `tomato_late_blight`
- `tomato_leaf_mold`
- `tomato_mosaic_virus`
- `tomato_septoria_leaf_spot`
- `tomato_spider_mites`
- `tomato_target_spot`
- `tomato_yellow_leaf_curl_virus`

### Potato (3 classes)
- `potato_early_blight`
- `potato_healthy`
- `potato_late_blight`

---

## Directory Layout

```text
datasets/
├── README.md                  This file
├── metadata/                  Dataset manifests / class mappings (gitkeep)
├── research/
│   └── DATASET_RESEARCH.md    Dataset notes, split caveats, and collection guidance
└── scripts/                   Preprocessing / validation helpers (gitkeep)
```

---

## Training & Evaluation

Model training and evaluation scripts live in `backend/disease_detection/`:

```bash
# Train / fine-tune EfficientNet-B0
python -m backend.disease_detection.train

# Evaluate checkpoint
python -m backend.disease_detection.evaluate
```

The trained checkpoint (`checkpoints/agriforge_crop_health_v1.pth`) embeds its class list directly, so runtime inference does not require raw dataset files on disk.
