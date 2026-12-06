"""
Focused tests for the crop_disease_cnn.joblib model variant integration.

These run against the software-only backend and do not require MongoDB.
They verify that:
- crop_disease_cnn.joblib is loadable through the new loader
- the crop_health service can use it as an advisory signal
- the public /api/crop-health/analyze result shape is unchanged
- the model_variant field appears only when it agrees with the public result
"""

import io
import os
import unittest

os.environ["MONGO_URI"] = "mongomock://"

from PIL import Image
from services._cnn_loader import load_cnn_variant
from ml.predictor import MODEL_DIR
from services.crop_health import analyze_leaf_image, extract_features


def _brown_spot_leaf():
    img = Image.new("RGB", (300, 300), (120, 85, 40))
    px = img.load()
    for x in range(40, 260, 30):
        for y in range(40, 260, 30):
            for dx in range(14):
                for dy in range(14):
                    px[x + dx, y + dy] = (70, 40, 25)
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    buf.seek(0)
    return buf.read()


def _healthy_leaf():
    img = Image.new("RGB", (300, 300), (60, 140, 60))
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    buf.seek(0)
    return buf.read()


class CropHealthModelVariantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.variant = load_cnn_variant(MODEL_DIR)

    def test_model_variant_loads_when_present(self):
        # The PDF requested the ability to plug a crop_disease_cnn.joblib model
        # into the crop-health pipeline; the loader must find it when present.
        self.assertIsNotNone(self.variant, "crop_disease_cnn.joblib should be loadable")
        self.assertIn("model", self.variant)
        self.assertIn("classes", self.variant)

    def test_model_variant_classes_are_expected(self):
        self.assertTrue(set(self.variant["classes"]).issubset({"healthy", "disease", "pest"}))
        self.assertIn("healthy", self.variant["classes"])

    def test_model_variant_can_infer(self):
        model = self.variant["model"]
        feat = extract_features(Image.open(io.BytesIO(_brown_spot_leaf())))
        from services.crop_health import FEATURE_ORDER

        pred = model.predict([[feat[name] for name in FEATURE_ORDER]])[0]
        self.assertIn(str(pred), self.variant["classes"])

    def test_analyze_leaf_image_keeps_authoritative_public_result(self):
        data = _brown_spot_leaf()
        result = analyze_leaf_image(data, crop="tomato")
        # Public API must remain authoritative and complete
        self.assertIn(result["category"], ("disease", "pest"))
        self.assertIn("disease", result)
        self.assertIn("prevention", result)
        self.assertIn("candidates", result)
        self.assertIn("features", result)
        self.assertIn("image", result)

    def test_analyze_diseased_leaf_exposes_agreeing_variant(self):
        result = analyze_leaf_image(_brown_spot_leaf(), crop="tomato")
        variant = result.get("model_variant")
        self.assertIsNotNone(variant, "the variant should confirm a non-healthy rule result")
        self.assertEqual(variant["model"], "crop_disease_cnn.joblib")
        self.assertNotIn("error", variant)
        self.assertEqual(variant["predicted_class"], result["category"])

    def test_analyze_healthy_leaf_not_flagged_by_variant(self):
        data = _healthy_leaf()
        result = analyze_leaf_image(data, crop="tomato")
        self.assertEqual(result["category"], "healthy")
        # Model variant must not inject a non-healthy advisory on a healthy result
        mv = result.get("model_variant")
        self.assertIsNone(mv, "model_variant must stay out of the authoritative result for healthy leaves")


if __name__ == "__main__":
    unittest.main(verbosity=2)
