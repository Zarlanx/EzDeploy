from fastapi import FastAPI
app = FastAPI()

@app.get("/")
def root():
    return {"message": "Backend API running!", "status": "healthy"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/api/health")
def api_health():
    return {"status": "ok"}
