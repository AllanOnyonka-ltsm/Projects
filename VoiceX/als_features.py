import pandas as pd

# Order matches als_scaler.pkl feature_names_in_; the vowel follows the dataset column naming.
FEATURES = [
    ("PVI_a", "a", "Pitch Variability Index (/a/)"),
    ("PFR_a", "a", "Pitch Fluctuation Rate (/a/)"),
    ("CCi_3", "i", "Cepstral Coefficient 3 (/i/)"),
    ("PVI_i", "i", "Pitch Variability Index (/i/)"),
    ("PPE_a", "a", "Pitch Period Entropy (/a/)"),
    ("CCi_2", "i", "Cepstral Coefficient 2 (/i/)"),
    ("Hi_8_sd", "i", "Eighth Harmonic Deviation (/i/)"),
    ("CCi_6", "i", "Cepstral Coefficient 6 (/i/)"),
    ("Ha_8_rel", "a", "Eighth Harmonic Relative Amplitude (/a/)"),
    ("dCCi_6", "i", "Differential Cepstral Coefficient 6 (/i/)"),
]
FEATURE_NAMES = [name for name, _, _ in FEATURES]

SCALER_COLUMNS = {
    "CCi_3": "CCi(3)",
    "CCi_2": "CCi(2)",
    "Hi_8_sd": "Hi(8)_{sd}",
    "CCi_6": "CCi(6)",
    "Ha_8_rel": "Ha(8)_{rel}",
    "dCCi_6": "dCCi(6)",
}

HIGH_RISK_THRESHOLD = 0.8
MEDIUM_RISK_THRESHOLD = 0.6


def combine_features(features_a, features_i):
    sources = {"a": features_a, "i": features_i}
    return {name: sources[vowel][name] for name, vowel, _ in FEATURES}


def build_feature_frame(combined):
    # Named columns make scikit-learn raise if the order drifts from the fitted scaler.
    return pd.DataFrame([{SCALER_COLUMNS.get(n, n): combined[n] for n in FEATURE_NAMES}])


def risk_level(als_probability):
    if als_probability > HIGH_RISK_THRESHOLD:
        return "High"
    if als_probability > MEDIUM_RISK_THRESHOLD:
        return "Medium"
    return "Low"
