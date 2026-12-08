import torch
from PIL import Image
import numpy as np
import os
import config
from model import build_model
from transforms import get_inference_transforms

# Short, non-chemical first-step guidance for the prediction summary.
# IMPORTANT SAFETY RULE: never name specific pesticide products, active
# ingredients, dosage, or application rates here. Verified chemical treatment,
# if any, comes only from the treatment knowledge base (TreatmentService).
# Anything product-specific must be confirmed with a local agricultural officer.
REMEDIES = {
    "early_blight": "Remove heavily affected leaves, improve airflow, and reduce leaf wetness. Confirm the diagnosis; for any chemical control, consult your local agricultural officer.",
    "late_blight": "Act quickly: inspect surrounding plants, remove infected foliage where practical, and avoid moving plant material between fields. Confirm the diagnosis; for any chemical control, consult your local agricultural officer.",
    "bacterial_spot": "Practice good sanitation, avoid overhead irrigation, and manage crop debris. Confirm the diagnosis; for any chemical control, consult your local agricultural officer.",
    "leaf_mold": "Improve ventilation and reduce humidity. Confirm the diagnosis; for any chemical control, consult your local agricultural officer.",
    "mosaic_virus": "No cure. Remove infected plants, control insect vectors, and disinfect tools.",
    "septoria_leaf_spot": "Remove lower infected leaves and manage crop residue. Confirm the diagnosis; for any chemical control, consult your local agricultural officer.",
    "spider_mites": "Manage mites through sanitation and beneficial insects, and avoid stressing plants. Confirm the diagnosis; for any chemical control, consult your local agricultural officer.",
    "target_spot": "Improve airflow and manage crop residue. Confirm the diagnosis; for any chemical control, consult your local agricultural officer.",
    "yellow_leaf_curl_virus": "No cure. Control whiteflies and remove infected plants.",
    "healthy": "No action needed. Maintain watering & nutrition.",
}

class AgriForgePredictor:
    def __init__(self, checkpoint_path=None):
        self.device = torch.device(config.DEVICE)
        if checkpoint_path is None:
            checkpoint_path = os.path.join(config.CHECKPOINT_DIR, config.CHECKPOINT_NAME)
            
        self.checkpoint = torch.load(checkpoint_path, map_location=self.device)
        self.classes = self.checkpoint['classes']

        # Build the architecture without ImageNet weights: every parameter is
        # overwritten by the checkpoint below, and requesting pretrained weights
        # makes inference depend on a Hugging Face download at cold start (which
        # fails in offline/air-gapped deployments and silently degrades the app
        # to mock predictions).
        self.model = build_model(pretrained=False).to(self.device)
        self.model.load_state_dict(self.checkpoint['model_state_dict'])
        self.model.eval()
        
        self.transform = get_inference_transforms()

    def predict(self, image_path):
        image = Image.open(image_path).convert("RGB")
        image_np = np.array(image)
        input_tensor = self.transform(image=image_np)["image"].unsqueeze(0).to(self.device)

        with torch.no_grad():
            outputs = self.model(input_tensor)
            probs = torch.nn.functional.softmax(outputs, dim=1)[0]
            top3_conf, top3_idx = torch.topk(probs, k=3)

        predictions = []
        for i in range(3):
            class_name = self.classes[top3_idx[i]]
            plant, disease = class_name.split("_", 1)
            
            predictions.append({
                "plant": plant,
                "disease": disease,
                "confidence": top3_conf[i].item(),
                "remedy": REMEDIES.get(disease, "Consult local agronomist.")
            })
            
        return predictions

if __name__ == "__main__":
    predictor = AgriForgePredictor()
    test_img = r"need to change with the user dataimage.jpg" # Change to your test image path

    results = predictor.predict(test_img)
    primary_pred = results[0]
    
    print(f"\n🌿 Prediction for: {test_img}")
    print(f"Plant: {primary_pred['plant']}")
    print(f"Disease: {primary_pred['disease']}")
    print(f"Confidence: {primary_pred['confidence']*100:.2f}%")
    print(f"💡 Recommended Action: {primary_pred['remedy']}")
    
    print("\nOther possibilities:")
    for pred in results[1:]:
        print(f"- {pred['disease']} ({pred['confidence']*100:.2f}%)")
