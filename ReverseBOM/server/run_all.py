import subprocess

processes = [
    subprocess.Popen(["uvicorn", "app:app", "--port", "8001", "--reload"]),
    subprocess.Popen(["uvicorn", "disassemblyApp:app", "--port", "8000", "--reload"]),
    subprocess.Popen(["uvicorn", "ProdApp:app", "--port", "8002", "--reload"]),
]

try:
    for p in processes:
        p.wait()
except KeyboardInterrupt:
    for p in processes:
        p.terminate()