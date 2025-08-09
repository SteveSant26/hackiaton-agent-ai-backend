## Feeds the vector store with Supercias data preloaded in jsons stores in data/supercias_results

`python -m infrastructure.vectorstore.ingest_supercias --path data/supercias_results`

## BUILD IMAGE FOR CLOUD

gcloud builds submit --tag gcr.io/modelado-agil/hackiathon-agentes-ai-backend .

## DEPLOY IMAGE TO CLOUD RUN

gcloud run deploy hackiathon-agentes-ai-backend --image gcr.io/modelado-agil/hackiathon-agentes-ai-backend --platform managed --region us-central1 --allow-unauthenticated