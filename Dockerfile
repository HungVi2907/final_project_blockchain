FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STREAMLIT_SERVER_PORT=7860 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_HEADLESS=true

RUN useradd -m -u 1000 user
WORKDIR /app

RUN pip install --no-cache-dir \
    "pandas>=2.2,<3" \
    "scikit-learn>=1.5,<2" \
    "xgboost>=2.1,<4" \
    "scipy>=1.11,<2" \
    "joblib>=1.4,<2" \
    "web3>=7,<8" \
    "vyper==0.4.3" \
    "streamlit>=1.40,<2" \
    "psycopg[binary]>=3.2,<4" \
    "python-dotenv>=1.0,<2"

COPY --chown=user:user src/ ./src/
COPY --chown=user:user contracts/PreCommittedDecisionRegistry.vy ./contracts/PreCommittedDecisionRegistry.vy
COPY --chown=user:user config.yaml ./config.yaml
COPY --chown=user:user data/cards/ ./data/cards/
COPY --chown=user:user deployments/ ./deployments/
COPY --chown=user:user final_prediction_results/datasets/fico_heloc_standard_v1/ ./final_prediction_results/datasets/fico_heloc_standard_v1/
COPY --chown=user:user .streamlit/ ./.streamlit/

ENV PYTHONPATH=/app/src

USER user
EXPOSE 7860

CMD ["streamlit", "run", "src/credit_audit/app.py", "--server.port=7860", "--server.address=0.0.0.0"]
