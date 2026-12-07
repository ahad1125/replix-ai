from sqlalchemy.ext.asyncio import create_async_engine , async_sessionmaker , AsyncSession
from app.core.config import settings
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

def _prepare_async_db(url: str) -> tuple[str, dict]:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    connect_args: dict = {}
    
    if "sslmode" in qs:
        mode = qs.pop("sslmode")[0]
        if mode in ("require", "verify-ca", "verify-full"):
            connect_args["ssl"] = "require"
        
    qs.pop("channel_binding", None)
    
    clean_query = urlencode(qs, doseq=True)
    clean_url = urlunparse(parsed._replace(query=clean_query))
    return clean_url, connect_args

_db_url, _connect_args = _prepare_async_db(settings.database_url)



engine = create_async_engine(
    _db_url,
    echo=False,
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args=_connect_args
    )

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)