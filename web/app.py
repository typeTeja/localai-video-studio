import os
import secrets
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

WORKER_URL = os.environ.get("WORKER_URL", "http://192.168.200.246:8900").rstrip("/")
STUDIO_USER = os.environ.get("STUDIO_USER", "")
STUDIO_PASS = os.environ.get("STUDIO_PASS", "")
STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Video Studio Web UI", version="1.0.0")
security = HTTPBasic(auto_error=False)


def require_auth(credentials: HTTPBasicCredentials = Depends(security)):
    if not STUDIO_PASS:
        return True
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": 'Basic realm="Video Studio"'},
        )
    user_ok = secrets.compare_digest(credentials.username, STUDIO_USER or "admin")
    pass_ok = secrets.compare_digest(credentials.password, STUDIO_PASS)
    if not (user_ok and pass_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": 'Basic realm="Video Studio"'},
        )
    return True


@app.get("/", dependencies=[Depends(require_auth)])
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "worker_url": WORKER_URL}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "DELETE"], dependencies=[Depends(require_auth)])
async def proxy_api(path: str, request: Request):
    url = f"{WORKER_URL}/{path}"
    body = await request.body()
    headers = {}
    ct = request.headers.get("content-type")
    if ct:
        headers["content-type"] = ct
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.request(
                method=request.method,
                url=url,
                params=request.query_params,
                content=body if body else None,
                headers=headers,
            )
            return Response(
                content=resp.content,
                status_code=resp.status_code,
                media_type=resp.headers.get("content-type", "application/json"),
            )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Worker unreachable at {WORKER_URL}: {exc}")


@app.get("/outputs/{filename}", dependencies=[Depends(require_auth)])
async def proxy_output(filename: str):
    safe = Path(filename).name
    url = f"{WORKER_URL}/outputs/{safe}"
    client = httpx.AsyncClient(timeout=120.0)
    try:
        req = client.build_request("GET", url)
        resp = await client.send(req, stream=True)
        if resp.status_code != 200:
            await resp.aclose()
            await client.aclose()
            raise HTTPException(status_code=resp.status_code, detail="Video not found")

        async def stream():
            try:
                async for chunk in resp.aiter_bytes(chunk_size=65536):
                    yield chunk
            finally:
                await resp.aclose()
                await client.aclose()

        headers = {"Accept-Ranges": "bytes"}
        cl = resp.headers.get("content-length")
        if cl:
            headers["Content-Length"] = cl
        return StreamingResponse(stream(), media_type="video/mp4", headers=headers)
    except HTTPException:
        raise
    except Exception as exc:
        await client.aclose()
        raise HTTPException(status_code=502, detail=f"Failed to stream video: {exc}")
