#!/usr/bin/env python
# coding: utf-8

# In[ ]:

import os
import streamlit as st

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain.chains import RetrievalQA
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import PromptTemplate
from langchain_huggingface import HuggingFaceEndpoint

from transformers import pipeline

DB_FAISS_PATH = "vectorstore/db_faiss"

@st.cache_resource
def get_vectorstore():
    embedding_model = HuggingFaceEmbeddings(model_name='sentence-transformers/all-MiniLM-L6-v2')
    db = FAISS.load_local(DB_FAISS_PATH, embedding_model, allow_dangerous_deserialization=True)
    return db

def set_custom_prompt(custom_prompt_template):
    prompt = PromptTemplate(template=custom_prompt_template, input_variables=["context", "question"])
    return prompt

@st.cache_resource
def load_llm(huggingface_repo_id, HF_TOKEN):
    llm = HuggingFaceEndpoint(
        repo_id=huggingface_repo_id,
        temperature=0.5,
        model_kwargs={"token": HF_TOKEN, "max_length": "512"}
    )
    return llm

@st.cache_resource
def load_ner_model():
    return pipeline("ner", model="d4data/biomedical-ner-all", aggregation_strategy="simple")

def highlight_entities(text, ner_pipeline):
    entities = ner_pipeline(text)
    
    # Sort entities by start position
    entities = sorted(entities, key=lambda x: x['start'])

    # Define color codes for entity labels
    label_colors = {
        "PERSON": "#b3e5fc",
        "DISEASE": "#ffcccb",
        "CHEMICAL": "#c8e6c9",
        "DRUG": "#f8bbd0",
        "GENE": "#d1c4e9",
        "BODY": "#ffe0b2",
        "TREATMENT": "#dcedc8",
        "OCCUPATION": "#ffecb3",
        "ANATOMICAL_SYSTEM": "#e1bee7",
        "CELL_LINE": "#b2dfdb",
        "SYMPTOM": "#ffcdd2",
        "OTHER": "#e0e0e0"
    }

    highlighted_text = ""
    prev_end = 0

    for ent in entities:
        start = ent['start']
        end = ent['end']
        label = ent['entity_group']
        entity_text = text[start:end]

        color = label_colors.get(label.upper(), "#dddddd")

        highlighted_entity = f"""<span style='background-color:{color}; padding:2px 6px; border-radius:6px; margin:2px; display:inline-block;'>
            {entity_text} <span style='font-size:10px; color:#555;'>({label})</span></span>"""

        # Append non-entity text, then the highlighted entity
        highlighted_text += text[prev_end:start] + highlighted_entity
        prev_end = end

    highlighted_text += text[prev_end:]
    return highlighted_text


def main():
    st.title("Ask Chatbot!")

    if 'messages' not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        st.chat_message(message['role']).markdown(message['content'], unsafe_allow_html=True)

    prompt = st.chat_input("Pass your prompt here")

    if prompt:
        st.chat_message('user').markdown(prompt)
        st.session_state.messages.append({'role': 'user', 'content': prompt})

        CUSTOM_PROMPT_TEMPLATE = """
                Use the pieces of information provided in the context to answer user's question.
                If you dont know the answer, just say that you dont know, dont try to make up an answer. 
                Dont provide anything out of the given context

                Context: {context}
                Question: {question}

                Start the answer directly. No small talk please.
                """
        
        HUGGINGFACE_REPO_ID = "mistralai/Mistral-7B-Instruct-v0.3"
        HF_TOKEN = os.environ.get("HF_TOKEN")

        try:
            vectorstore = get_vectorstore()
            if vectorstore is None:
                st.error("Failed to load the vector store")

            qa_chain = RetrievalQA.from_chain_type(
                llm=load_llm(huggingface_repo_id=HUGGINGFACE_REPO_ID, HF_TOKEN=HF_TOKEN),
                chain_type="stuff",
                retriever=vectorstore.as_retriever(search_kwargs={'k': 3}),
                return_source_documents=True,
                chain_type_kwargs={'prompt': set_custom_prompt(CUSTOM_PROMPT_TEMPLATE)}
            )

            response = qa_chain.invoke({'query': prompt})
            result = response["result"]
            source_documents = response["source_documents"]

            ner_pipeline = load_ner_model()
            highlighted_result = highlight_entities(result, ner_pipeline)
            result_to_show = highlighted_result + "<br><br><b>Source Docs:</b><br>" + str(source_documents)

            st.chat_message('assistant').markdown(result_to_show, unsafe_allow_html=True)
            st.session_state.messages.append({'role': 'assistant', 'content': result_to_show})

        except Exception as e:
            st.error(f"Error: {str(e)}")

if __name__ == "__main__":
    import sys
    if "ipykernel" in sys.modules:
        print("Streamlit cannot run inside Jupyter Notebook! Run this script from the terminal.")
    else:
        main()
