import os
import re
from pathlib import Path
from fastapi import FastAPI, Depends, Header, HTTPException, UploadFile, File
from fastapi.responses import FileResponse

STORAGE_DIR = Path(os.getenv("CLOUD_STORAGE_DIR", "./storage")).resolve()
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
API_KEY = os.getenv("CLOUD_API_KEY", "cambia-esta-clave-larga")
CHUNK_SIZE = 1024 * 1024  # 1 MB

STORAGE_DIR.mkdir(parents=True, exist_ok=True)
app = FastAPI(title="Nube Personal Realme")


@app.get("/", include_in_schema=False)
def web_ui():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Interfaz no encontrada")
    return FileResponse(index_file)


def verify_auth(x_api_key: str = Header(default="")):
    if not API_KEY or x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="No autorizado")


def safe_path(filename: str) -> Path:
    clean_name = re.sub(r'[\\/:*?"<>|]', "_", Path(filename).name)
    target = (STORAGE_DIR / clean_name).resolve()
    if STORAGE_DIR not in target.parents and target != STORAGE_DIR:
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido")
    return target


@app.get("/files", dependencies=[Depends(verify_auth)])
def list_files():
    items = []
    for p in sorted(STORAGE_DIR.iterdir()):
        if p.is_file():
            stat = p.stat()
            items.append({"name": p.name, "size_bytes": stat.st_size})
    return {"files": items}


@app.post("/upload", dependencies=[Depends(verify_auth)])
async def upload_file(file: UploadFile = File(...)):
    dest = safe_path(file.filename or "archivo.bin")
    tmp = dest.with_suffix(dest.suffix + ".part")
    total = 0

    try:
        with tmp.open("wb") as out:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
        tmp.replace(dest)
    finally:
        await file.close()
        if tmp.exists():
            tmp.unlink(missing_ok=True)

    return {"saved": dest.name, "size_bytes": total}


@app.get("/download/{filename}", dependencies=[Depends(verify_auth)])
def download_file(filename: str):
    target = safe_path(filename)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="No encontrado")
    return FileResponse(path=target, filename=target.name, media_type="application/octet-stream")


@app.delete("/files/{filename}", dependencies=[Depends(verify_auth)])
def delete_file(filename: str):
    target = safe_path(filename)
    if not target.exists():
        raise HTTPException(status_code=404, detail="No encontrado")
    target.unlink()
    return {"deleted": target.name}