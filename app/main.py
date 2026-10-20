from fastapi import FastAPI

app = FastAPI(
    title="CareerPath AI",
    description="Backend foundation for the CareerPath AI roadmap milestone.",
    version="0.1.0",
)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
