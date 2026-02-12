from fastapi import FastAPI

app = FastAPI(title="LOTTY A/B Platform")

@app.get("/health")
async def health_check():
    """
    Health check: app works
    """
    return {"status": "ok", "service": "lotty"}

@app.get("/")
async def root():
    return {"message": "Welcome to LOTTY A/B Platform"}