import streamlit as st

st.set_page_config(page_title="Parkinson's Voice Analysis", layout="wide")
st.title("Parkinson's Disease Voice Analysis")
st.error(
    "Analysis is unavailable. The bundled model was trained on 14 features whose "
    "names and order are not recorded in this repository, so no prediction can be made."
)
st.info("Consult a neurologist for any concern about Parkinson's disease.")
