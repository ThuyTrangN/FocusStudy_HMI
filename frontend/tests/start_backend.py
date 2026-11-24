"""Isolated backend for browser tests; never uses the normal data directory DB."""
import os,sys,subprocess
from pathlib import Path
from datetime import datetime
root=Path(__file__).resolve().parents[2]
os.chdir(root)
out=root/'data'/'study-flow-tests'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
out.mkdir(parents=True)
os.environ.update(FOCUSSTUDY_DB=str(out/'browser.sqlite3'),FOCUSSTUDY_DOCS=str(out/'documents'),FOCUSSTUDY_MODELS=str(out/'models'),FOCUSSTUDY_ALLOWED_ORIGINS='http://127.0.0.1:8083')
from alembic.config import Config
from alembic import command
command.upgrade(Config('backend/alembic.ini'),'head')
from pypdf import PdfWriter
for i in (1,2):
    w=PdfWriter();w.add_blank_page(width=300+i,height=400);w.write(out/f'fixture-{i}.pdf')
from pdf_fixture import write_text_pdf
write_text_pdf(out/'fixture-text.pdf')
print('Isolated browser data: '+str(out),flush=True)
import uvicorn
uvicorn.run('backend.app.main:app',host='127.0.0.1',port=8001)
