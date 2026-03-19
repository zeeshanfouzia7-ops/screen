import streamlit as st
import openai
import pandas as pd
import re
from io import StringIO

# -------------- Set your OpenAI key ----------------
openai.api_key = st.secrets["OPENAI_API_KEY"]  # or openai.api_key = "YOUR_KEY"

# ---------------- Helper functions ----------------
def flag_non_includable_study(title, abstract):
    text = (title + " " + abstract).lower()
    return {
        "flagged_review": bool(re.search(r"\b(systematic review|meta[- ]analysis|review article)\b", text)),
        "flagged_editorial": bool(re.search(r"\b(editorial|letter|commentary|opinion)\b", text)),
        "flagged_animal_study": bool(re.search(r"\b(rat|mouse|mice|animal study|preclinical)\b", text)),
        "flagged_protocol": bool(re.search(r"\b(protocol|study protocol|trial protocol)\b", text))
    }

def generate_ai_prompt(title, abstract, population, intervention, comparison, outcome, flags):
    prompt = f"""
You are a medical research assistant performing title and abstract screening for a systematic review.
Rules:
- Only use title and abstract.
- Population (P) and Intervention (I) are mandatory; Comparison (C) and Outcome (O) optional.
- Use flags: {flags}

PICO:
Population: {population}
Intervention: {intervention}
Comparison: {comparison}
Outcome: {outcome}

STUDY:
Title: {title}
Abstract: {abstract}

STEP 1: Eligibility
- Human study? Yes/No/Unclear
- Original research? Yes/No/Unclear
- Study design: RCT / cohort / case-control / review / other

STEP 2: PICO Matching
- Population match: Yes / Partial / No
- Intervention match: Yes / Partial / No
- Comparison match: Yes / Partial / No
- Outcome match: Yes / Partial / No

STEP 3: Reasoning
- Explain in 1–2 sentences why each PICO element matches or not.

STEP 4: Decision
- Include / Exclude / Maybe
- Confidence 0–100%

STEP 5: Justification
- Explain clearly why included/excluded
- Mention which P/I element caused exclusion, C/O optional

STRICT JSON OUTPUT:
{{
  "human_study": "",
  "original_research": "",
  "study_design": "",
  "population_match": "",
  "intervention_match": "",
  "comparison_match": "",
  "outcome_match": "",
  "decision": "",
  "confidence": "",
  "reasoning": "",
  "justification": ""
}}
"""
    return prompt

def screen_single_paper(title, abstract, population, intervention, comparison, outcome):
    flags = flag_non_includable_study(title, abstract)
    prompt = generate_ai_prompt(title, abstract, population, intervention, comparison, outcome, flags)
    response = openai.ChatCompletion.create(
        model="gpt-4",
        messages=[{"role":"user","content":prompt}],
        temperature=0
    )
    ai_output = response.choices[0].message['content']
    return ai_output, flags

def screen_csv(file):
    df = pd.read_csv(file)
    results = []
    for _, row in df.iterrows():
        ai_output, flags = screen_single_paper(
            row['Title'], row['Abstract'], row['Population'], row['Intervention'],
            row.get('Comparison',''), row.get('Outcome','')
        )
        results.append({"Title": row['Title'], "AI_Output": ai_output, "Flags": flags})
    return results

# ---------------- Streamlit UI ----------------
st.title("AI Meta-analysis Screening Tool")

tab1, tab2 = st.tabs(["Single Paper", "Batch CSV"])

with tab1:
    st.subheader("Screen Single Paper")
    title = st.text_input("Title")
    abstract = st.text_area("Abstract")
    population = st.text_input("Population (mandatory)")
    intervention = st.text_input("Intervention (mandatory)")
    comparison = st.text_input("Comparison (optional)")
    outcome = st.text_input("Outcome (optional)")
    if st.button("Screen Paper"):
        if not population or not intervention:
            st.warning("Population and Intervention are mandatory!")
        else:
            ai_output, flags = screen_single_paper(title, abstract, population, intervention, comparison, outcome)
            # Display output
            if '"Include"' in ai_output:
                st.success(ai_output)
            elif '"Maybe"' in ai_output:
                st.warning(ai_output)
            else:
                st.error(ai_output)
            if any(flags.values()):
                st.info("Flags: " + ", ".join([k+" ⚠️" for k,v in flags.items() if v]))

with tab2:
    st.subheader("Batch CSV Screening")
    uploaded_file = st.file_uploader("Upload CSV", type=["csv"])
    if uploaded_file is not None:
        results = screen_csv(uploaded_file)
        st.write("Screening complete!")
        for r in results:
            st.write(f"Title: {r['Title']}")
            decision = 'Include' if '"Include"' in r['AI_Output'] else 'Maybe' if '"Maybe"' in r['AI_Output'] else 'Exclude'
            st.write(f"Decision: {decision}")
            if any(r['Flags'].values()):
                st.write("Flags: " + ", ".join([k+" ⚠️" for k,v in r['Flags'].items() if v]))
        # Download CSV
        df_results = pd.DataFrame(results)
        csv = df_results.to_csv(index=False).encode('utf-8')
        st.download_button("Download Results as CSV", csv, "screened_results.csv", "text/csv")