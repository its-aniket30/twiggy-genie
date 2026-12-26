"""VS Code/Windows one-command launch: python run.py."""
import argparse
import os
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/".env")
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=int(os.getenv("PORT","8000")))
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    os.environ["PORT"]=str(args.port)
    if not os.getenv("PUBLIC_URL"):os.environ["PUBLIC_URL"]=f"http://127.0.0.1:{args.port}"
    url=f"http://127.0.0.1:{args.port}"
    if not args.no_browser:
        def open_when_ready():
            for _ in range(100):
                try:
                    with urllib.request.urlopen(url+"/health",timeout=1) as r:
                        if r.status==200:
                            webbrowser.open(url);return
                except OSError:time.sleep(.2)
        threading.Thread(target=open_when_ready,daemon=True).start()
    import uvicorn
    uvicorn.run("app.main:app",host="127.0.0.1",port=args.port)
if __name__=="__main__":main()
