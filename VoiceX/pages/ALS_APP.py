import io
import logging
import pickle
import time
import warnings
from datetime import datetime

import librosa
import noisereduce as nr
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import sklearn
import soundfile as sf
import streamlit as st
from audio_recorder_streamlit import audio_recorder
from sklearn.exceptions import InconsistentVersionWarning

from als_features import FEATURE_NAMES, FEATURES, build_feature_frame, combine_features, risk_level
from paths import MODELS_DIR

# Suppress warnings for cleaner UI (after handling critical ones)
warnings.filterwarnings('ignore', category=UserWarning)
warnings.filterwarnings('ignore', category=FutureWarning)

# Page configuration
st.set_page_config(
    page_title="ALS Audio Detection",
    layout="wide"
)

# Constants
SAMPLE_RATE = 16000
MIN_DURATION = 3.0
MAX_DURATION = 5.0
PITCH_FEATURES = ("PVI_a", "PFR_a", "PVI_i")
RISK_COLORS = {"High": "#e74c3c", "Medium": "#f39c12", "Low": "#2ecc71"}

@st.cache_resource
def load_model_and_scaler():
    loaded = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", InconsistentVersionWarning)
        for filename in ("als_model.pkl", "als_scaler.pkl"):
            with open(MODELS_DIR / filename, "rb") as handle:
                loaded.append(pickle.load(handle))
    training_versions = sorted({
        w.message.original_sklearn_version
        for w in caught
        if issubclass(w.category, InconsistentVersionWarning)
    })
    return loaded[0], loaded[1], training_versions

def denoise_audio(audio_data, sr=SAMPLE_RATE):
    """Apply noise reduction to improve signal quality"""
    try:
        # Simple noise reduction - only process first 500ms for noise profile
        noise = audio_data[:int(sr * 0.5)]
        reduced = nr.reduce_noise(y=audio_data, y_noise=noise, sr=sr, stationary=True)
        return reduced
    except Exception as e:
        st.warning(f"Noise reduction failed: {e}. Continuing with original audio.")
        return audio_data

def validate_audio(audio_data, sr=SAMPLE_RATE):
    """Validate audio quality and duration"""
    duration = len(audio_data) / sr
    
    # Check duration
    if duration < MIN_DURATION:
        return False, f"Audio too short ({duration:.1f}s). Please record for {MIN_DURATION}-{MAX_DURATION} seconds."
    if duration > MAX_DURATION + 1:  # Allow 1s buffer
        # Trim to MAX_DURATION
        audio_data = audio_data[:int(MAX_DURATION * sr)]
        duration = MAX_DURATION
    
    # Check for silence
    rms = np.sqrt(np.mean(audio_data**2))
    if rms < 0.001:
        return False, "Audio too quiet. Please speak louder and closer to the microphone."
    
    return True, audio_data

def extract_minsk_features(audio_data, sr=SAMPLE_RATE):
    """
    Extract MINSK dataset features from audio data with optimized performance
    Returns features in the order expected by your model
    """
    features = {}
    
    try:
        # Basic audio properties
        duration = len(audio_data) / sr
        if duration < MIN_DURATION:  # Too short
            return None
            
        # Denoise audio before analysis
        audio_data = denoise_audio(audio_data, sr)
        
        # Pitch-based features using more efficient method than pyin
        f0 = librosa.yin(
            audio_data, 
            fmin=80, 
            fmax=300, 
            sr=sr, 
            frame_length=int(sr * 0.04)
        )
        
        # Create voiced/unvoiced mask
        voiced_flag = (f0 < 300) & (f0 > 80)
        f0_clean = f0[voiced_flag]
        
        if len(f0_clean) < 10:  # Not enough voiced segments
            return None
        
        # PVI_a (Pairwise Variability Index for vowel /a/)
        if len(f0_clean) > 1:
            pvi_a = np.mean(np.abs(np.diff(f0_clean)) / (f0_clean[:-1] + f0_clean[1:] + 1e-8)) * 200
        else:
            pvi_a = 0
        features['PVI_a'] = pvi_a
        
        # PFR_a (Pitch Feature for /a/) - pitch variation
        pfr_a = np.std(f0_clean) / (np.mean(f0_clean) + 1e-8)
        features['PFR_a'] = pfr_a
        
        # PPE_a (Pitch Period Entropy for /a/)
        pitch_periods = 1.0 / (f0_clean + 1e-8)
        hist, _ = np.histogram(pitch_periods, bins=20, density=True)
        hist = hist + 1e-10  # Avoid log(0)
        ppe_a = -np.sum(hist * np.log2(hist))
        features['PPE_a'] = ppe_a
        
        
        # CCi features (Cross-correlation indices) - approximated using spectral correlation
        mel_spec = librosa.feature.melspectrogram(y=audio_data, sr=sr, n_mels=13)
        mfcc = librosa.feature.mfcc(S=librosa.power_to_db(mel_spec), n_mfcc=13)
        
        # Cross-correlation approximations
        if mfcc.shape[1] > 10:
            cc_3 = np.corrcoef(mfcc[2], mfcc[3])[0, 1] if mfcc.shape[0] > 3 else 0
            cc_2 = np.corrcoef(mfcc[1], mfcc[2])[0, 1] if mfcc.shape[0] > 2 else 0
            cc_6 = np.corrcoef(mfcc[5], mfcc[6])[0, 1] if mfcc.shape[0] > 6 else 0
            
            # Differential cross-correlation
            mfcc_diff = np.diff(mfcc, axis=1)
            if mfcc_diff.shape[1] > 5 and mfcc_diff.shape[0] > 6:
                dcc_6 = np.corrcoef(mfcc_diff[5], mfcc_diff[6])[0, 1]
            else:
                dcc_6 = 0
        else:
            cc_3 = cc_2 = cc_6 = dcc_6 = 0
            
        features['CCi_3'] = cc_3
        features['CCi_2'] = cc_2  
        features['CCi_6'] = cc_6
        features['dCCi_6'] = dcc_6
        
        # PVI_i (for vowel /i/ - using higher frequency analysis)
        f0_high = librosa.yin(audio_data, fmin=150, fmax=500, sr=sr, frame_length=int(sr * 0.04))
        voiced_high = (f0_high < 500) & (f0_high > 150)
        f0_high_clean = f0_high[voiced_high]
        
        if len(f0_high_clean) > 1:
            pvi_i = np.mean(np.abs(np.diff(f0_high_clean)) / (f0_high_clean[:-1] + f0_high_clean[1:] + 1e-8)) * 200
        else:
            pvi_i = pvi_a  # Fallback
        features['PVI_i'] = pvi_i
        
        # Harmonic features Hi(8)_sd and Ha(8)_rel
        harmonics = librosa.effects.harmonic(audio_data)
        harmonic_spec = np.abs(librosa.stft(harmonics))
        
        # Hi(8)_sd - 8th harmonic standard deviation approximation
        if harmonic_spec.shape[0] > 8:
            hi_8_sd = np.std(harmonic_spec[7])  # 8th row (0-indexed)
        else:
            hi_8_sd = np.std(harmonic_spec[-1])  # Use last available
        features['Hi_8_sd'] = hi_8_sd
        
        # Ha(8)_rel - 8th harmonic relative energy
        total_harmonic_energy = np.sum(harmonic_spec**2)
        if harmonic_spec.shape[0] > 8 and total_harmonic_energy > 0:
            ha_8_rel = np.sum(harmonic_spec[7]**2) / total_harmonic_energy
        else:
            ha_8_rel = 0.1  # Default value
        features['Ha_8_rel'] = ha_8_rel
        
        return features
        
    except Exception as e:
        st.error(f"Feature extraction error: {e}")
        return None

def process_audio_bytes(audio_bytes, progress_bar, status_text):
    """Convert audio bytes to numpy array with progress tracking"""
    try:
        # Update progress
        status_text.text("Preparing audio for analysis...")
        progress_bar.progress(10)
        
        status_text.text("Loading audio data...")
        progress_bar.progress(20)
        audio_data, sr = sf.read(io.BytesIO(audio_bytes))
        if audio_data.ndim > 1:
            audio_data = np.mean(audio_data, axis=1)
        if sr != SAMPLE_RATE:
            audio_data = librosa.resample(audio_data, orig_sr=sr, target_sr=SAMPLE_RATE, res_type="soxr_hq")
            sr = SAMPLE_RATE

        # Validate audio
        status_text.text("Validating audio quality...")
        progress_bar.progress(30)
        is_valid, result = validate_audio(audio_data, sr)
        if not is_valid:
            st.error(result)
            return None, None
        
        return result, sr  # Return validated audio
        
    except sf.LibsndfileError as e:
        logging.exception("Could not decode the recording")
        st.error(f"Audio processing error: {e}")
        return None, None

def create_waveform_plot(audio_data, sr):
    """Create interactive waveform visualization"""
    time = np.arange(len(audio_data)) / sr
    
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=time, 
        y=audio_data,
        mode='lines',
        name='Waveform',
        line=dict(color='#1f77b4', width=1)
    ))
    
    fig.update_layout(
        title="Audio Waveform",
        xaxis_title="Time (seconds)",
        yaxis_title="Amplitude",
        height=300,
        showlegend=False
    )
    
    return fig

def create_feature_importance_plot(model):
    if hasattr(model, "feature_importances_"):
        values, title = model.feature_importances_, "Feature Importance"
    elif hasattr(model, "coef_"):
        values, title = np.abs(model.coef_[0]), "Coefficient Magnitude"
    else:
        return None
    colors = ["#e74c3c" if name in PITCH_FEATURES else "#1f77b4" for name in FEATURE_NAMES]
    fig = go.Figure(data=[go.Bar(x=FEATURE_NAMES, y=values, marker_color=colors)])
    fig.update_layout(title=title, xaxis_title="Features", yaxis_title=title, height=300)
    return fig

def render_results(model, analysis):
    st.warning(
        "Unvalidated research output. The feature extraction has not been checked against "
        "the training dataset definitions, so this is not a medical result."
    )
    probabilities = analysis["probabilities"]
    level = analysis["risk_level"]
    col1, col2, col3 = st.columns(3)
    with col1:
        if analysis["prediction"] == 1:
            st.error("Model class: ALS")
        else:
            st.success("Model class: not ALS")
    with col2:
        st.metric("ALS class probability", f"{probabilities[1]:.1%}")
    with col3:
        st.markdown(
            f'<p style="color:{RISK_COLORS[level]};font-size:24px;font-weight:bold;text-align:center;">{level}</p>',
            unsafe_allow_html=True,
        )
        st.caption("Risk Level")

    importance_plot = create_feature_importance_plot(model)
    if importance_plot:
        st.plotly_chart(importance_plot, use_container_width=True)

    st.subheader("Feature Analysis")
    feature_df = pd.DataFrame({
        "Feature": FEATURE_NAMES,
        "Description": [description for _, _, description in FEATURES],
        "Value": [analysis["features"][name] for name in FEATURE_NAMES],
    })
    st.dataframe(feature_df.style.format({"Value": "{:.4f}"}), use_container_width=True)

    st.download_button(
        label="Download Analysis Report (JSON)",
        data=pd.Series(analysis).to_json(),
        file_name=f"als_analysis_{analysis['timestamp']}.json",
        mime="application/json",
        use_container_width=True,
    )

def main():
    st.title("ALS Audio Detection System")
    st.markdown("Research demonstration of voice feature analysis. Not a diagnostic tool.")
    st.markdown("---")
    
    try:
        model, scaler, training_versions = load_model_and_scaler()
    except FileNotFoundError as e:
        st.error(f"Model file not found: {e.filename}")
        st.stop()

    if training_versions:
        st.warning(
            f"Model files were saved with scikit-learn {', '.join(training_versions)}; "
            f"{sklearn.__version__} is installed. Predictions may be invalid."
        )

    # Initialize session state
    if 'vowel_a_audio' not in st.session_state:
        st.session_state.vowel_a_audio = None
    if 'vowel_i_audio' not in st.session_state:
        st.session_state.vowel_i_audio = None
    if 'recorder_generation' not in st.session_state:
        st.session_state.recorder_generation = 0
    if 'analysis' not in st.session_state:
        st.session_state.analysis = None

    # Sidebar instructions
    with st.sidebar:
        st.header("Instructions")
        st.markdown("""
        **Recording Guidelines:**
        
        1. **Vowel /a/**: Record 5 seconds of sustained "ahhhhh"
        2. **Vowel /i/**: Record 5 seconds of sustained "eeeeee"
        3. **Quality**: Speak clearly in a quiet environment
        4. **Distance**: Stay 6-12 inches from microphone
        
        **Analysis Process:**
        - Extract MINSK dataset features
        - Normalize using trained scaler  
        - Predict ALS likelihood
        - Display class probabilities
        """)
        
        st.markdown("---")
        st.subheader("System Status")
        st.info(f"• Model loaded: {type(model).__name__}\n"
                f"• Audio sample rate: {SAMPLE_RATE} Hz\n"
                f"• Required duration: {MIN_DURATION}-{MAX_DURATION} seconds\n"
                f"• scikit-learn: {sklearn.__version__}")
        
        st.markdown("---")
        st.subheader("System Requirements")
        st.markdown("""
        - Python 3.8+
        - FFmpeg installed (`sudo apt-get install ffmpeg` on Linux)
        - SoundFile library (`pip install soundfile`)
        - libsndfile system dependency (`sudo apt-get install libsndfile1`)
        - noisereduce (`pip install noisereduce`)
        """)

    # Main interface
    col1, col2 = st.columns(2)
    
    # Function to handle recording with duration feedback
    def handle_recording(column, vowel, color, key):
        with column:
            st.subheader(f"Vowel /{vowel}/ Recording")
            st.info(f"Say '{'ahhhhh' if vowel == 'a' else 'eeeeee'}' for {MIN_DURATION}-{MAX_DURATION} seconds")
            
            # Start recording
            audio_bytes = audio_recorder(
                text=f"Record /{vowel}/",
                recording_color=color,
                neutral_color="#95a5a6",
                icon_name="microphone",
                icon_size="2x",
                key=f"{key}_{st.session_state.recorder_generation}"
            )
            
            # Process recording
            if audio_bytes:
                # Save to session state
                st.session_state[f"vowel_{vowel}_audio"] = audio_bytes
                st.success(f"/{vowel}/ recording captured!")
                
                # Process and visualize
                audio_data, sr = process_audio_bytes(audio_bytes, st.empty(), st.empty())
                if audio_data is not None:
                    duration = len(audio_data) / sr
                    st.metric("Duration", f"{duration:.1f} seconds")
                    
                    # Waveform visualization
                    fig = create_waveform_plot(audio_data, sr)
                    st.plotly_chart(fig, use_container_width=True)
                    
                    # Audio playback
                    st.audio(audio_bytes, format='audio/wav')
                    
                    # Quality assessment
                    rms = np.sqrt(np.mean(audio_data**2))
                    if rms < 0.01:
                        st.warning("Low audio volume detected. Results may be less accurate.")
                    if duration < MIN_DURATION:
                        st.warning(f"Recording too short ({duration:.1f}s). Aim for {MIN_DURATION}-{MAX_DURATION} seconds.")
                    elif duration > MAX_DURATION:
                        st.warning(f"Recording trimmed to {MAX_DURATION} seconds.")
    
    # Handle both recordings with proper status feedback
    handle_recording(col1, "a", "#e74c3c", "vowel_a")
    handle_recording(col2, "i", "#3498db", "vowel_i")
    
    # Clear recordings button
    if st.button("Clear All Recordings", type="secondary"):
        st.session_state.vowel_a_audio = None
        st.session_state.vowel_i_audio = None
        st.session_state.analysis = None
        st.session_state.recorder_generation += 1
        st.rerun()
    
    # Analysis section
    st.markdown("---")
    st.header("ALS Analysis")
    
    if st.session_state.vowel_a_audio and st.session_state.vowel_i_audio:
        
        acknowledged = st.checkbox(
            "Show unvalidated research output. I understand it is not a medical result."
        )
        if st.button("Analyze Audio", type="primary", use_container_width=True, disabled=not acknowledged):
            st.session_state.analysis = None
            # Create progress tracking elements
            progress_bar = st.progress(0)
            status_text = st.empty()
            time_display = st.empty()
            start_time = time.time()
            
            try:
                # Step 1: Process audio files
                status_text.text("Step 1/6: Processing audio files...")
                time_display.text("Estimated time: 3-5 seconds")
                progress_bar.progress(10)
                
                audio_a, sr_a = process_audio_bytes(
                    st.session_state.vowel_a_audio, 
                    progress_bar, 
                    status_text
                )
                audio_i, sr_i = process_audio_bytes(
                    st.session_state.vowel_i_audio, 
                    progress_bar, 
                    status_text
                )
                
                if audio_a is None or audio_i is None:
                    st.error("Failed to process audio recordings")
                    return
                
                # Step 2: Extract features from /a/
                status_text.text("Step 2/6: Extracting features from /a/ sound...")
                progress_bar.progress(25)
                features_a = extract_minsk_features(audio_a, sr_a)
                
                if features_a is None:
                    st.error("Failed to extract features from /a/ recording")
                    return
                
                # Step 3: Extract features from /i/
                status_text.text("Step 3/6: Extracting features from /i/ sound...")
                progress_bar.progress(40)
                features_i = extract_minsk_features(audio_i, sr_i)
                
                if features_i is None:
                    st.error("Failed to extract features from /i/ recording")
                    return
                
                # Step 4: Combine features
                status_text.text("Step 4/6: Combining and validating features...")
                progress_bar.progress(60)
                
                combined_features = combine_features(features_a, features_i)

                status_text.text("Step 5/6: Normalizing feature values...")
                progress_bar.progress(80)
                feature_vector_scaled = scaler.transform(build_feature_frame(combined_features))

                status_text.text("Step 6/6: Running ALS prediction model...")
                progress_bar.progress(90)
                prediction = model.predict(feature_vector_scaled)[0]
                probabilities = model.predict_proba(feature_vector_scaled)[0]

                progress_bar.progress(100)
                elapsed_time = time.time() - start_time
                time_display.text(f"Analysis completed in {elapsed_time:.1f} seconds")
                st.session_state.analysis = {
                    "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
                    "prediction": int(prediction),
                    "risk_level": risk_level(probabilities[1]),
                    "features": combined_features,
                    "probabilities": probabilities.tolist(),
                    "analysis_time": elapsed_time,
                    "validated": False,
                }

            except ValueError as e:
                logging.exception("ALS analysis failed")
                st.error(f"Analysis failed: {e}")
                progress_bar.progress(0)
                status_text.empty()
                time_display.empty()

        if acknowledged and st.session_state.analysis:
            render_results(model, st.session_state.analysis)

    else:
        st.info("Please record both vowel sounds (/a/ and /i/) to proceed with analysis")
        
        missing = []
        if not st.session_state.vowel_a_audio:
            missing.append("Vowel /a/")
        if not st.session_state.vowel_i_audio:
            missing.append("Vowel /i/")
        
        st.warning(f"Missing: {', '.join(missing)}")
        
        # Add visual indicator of what's missing
        col1, col2 = st.columns(2)
        with col1:
            if not st.session_state.vowel_a_audio:
                st.markdown("**/a/ recording not completed**")
            else:
                st.markdown("/a/ recording completed")
        with col2:
            if not st.session_state.vowel_i_audio:
                st.markdown("**/i/ recording not completed**")
            else:
                st.markdown("/i/ recording completed")

if __name__ == "__main__":
    main()