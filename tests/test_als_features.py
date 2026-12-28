import pickle
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "VoiceX"))

from als_features import FEATURE_NAMES, build_feature_frame, combine_features, risk_level
from paths import MODELS_DIR


def test_feature_frame_matches_fitted_scaler():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with open(MODELS_DIR / "als_scaler.pkl", "rb") as handle:
            scaler = pickle.load(handle)
    frame = build_feature_frame(dict.fromkeys(FEATURE_NAMES, 0.0))
    assert list(frame.columns) == list(scaler.feature_names_in_)


def test_i_vowel_features_come_from_i_recording():
    combined = combine_features(dict.fromkeys(FEATURE_NAMES, "a"), dict.fromkeys(FEATURE_NAMES, "i"))
    assert {n for n, v in combined.items() if v == "a"} == {"PVI_a", "PFR_a", "PPE_a", "Ha_8_rel"}


def test_risk_level_follows_als_probability():
    assert risk_level(0.1) == "Low"
    assert risk_level(0.7) == "Medium"
    assert risk_level(0.9) == "High"
