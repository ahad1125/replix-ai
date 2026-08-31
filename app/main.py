from fastapi import FastAPI
from app.core.config import settings

app=FastAPI(title='Replix AI',version='0.1.0')

@app.get('/health')
async def health():
    return {'status':'healthy','environment':settings.environment}

