from fastapi import FastAPI

app = FastAPI(
    title="PEMZI CFO AI API",
    version="0.1.0"
)


@app.get("/")
def home():
    return {
        "application": "PEMZI CFO AI",
        "version": "0.1.0",
        "status": "running"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}