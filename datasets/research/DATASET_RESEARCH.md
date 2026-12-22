# Dataset Research & Validation Notes

## 1. Scope

AgriForge's vision model is a closed-set **13-class** leaf disease classifier covering **tomato** (10 classes) and **potato** (3 classes).

Because the model is trained exclusively on these 13 classes, images of unsupported crops or non-leaf scenes are outside the training distribution. At runtime, `CropValidationLayer` (`backend/app/ml/crop_validation.py`) surfaces conservative uncertainty warnings whenever top-1 confidence is below `0.60` or the top-1/top-2 margin is below `0.15`.

---

## 2. Current Validation Status

- **Held-out split sanity check:** `195/195` top-1 agreement across 15 images per class (`checkpoints/agriforge_crop_health_v1.pth`).
- **Important caveat:** The validation split may contain augmented duplicates derived from the source dataset. Treat the `195/195` result as an end-to-end pipeline sanity check rather than an independent field accuracy benchmark.
- **Evaluation artifacts:** Summary metrics and confusion matrix from training/evaluation are stored at the repository root in [`classification_report.txt`](../../classification_report.txt) and [`confusion_matrix.png`](../../confusion_matrix.png).

---

## 3. Recommendations for Field-Grade Generalization

1. **Deduplicate before splitting:** Group augmented variants by original source image ID prior to train/val/test splitting to prevent data leakage.
2. **Collect in-field imagery:** Benchmark on unseen field photos with varied lighting, soil/hand backgrounds, and partial occlusion.
3. **Add dedicated OOD detection:** Train a binary leaf/crop gate or energy/Mahalanobis OOD detector before expanding beyond tomato and potato.
