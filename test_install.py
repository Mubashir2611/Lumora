import sys

packages = [
    ("langchain", "langchain"),
    ("chromadb", "chromadb"),
    ("fastapi", "fastapi"),
    ("sqlalchemy", "sqlalchemy"),
    ("pdfplumber", "pdfplumber"),
    ("openai", "openai"),
    ("anthropic", "anthropic"),
    ("streamlit", "streamlit"),
    ("langchain_community", "langchain-community"),
    ("langchain_openai", "langchain-openai"),
    ("uvicorn", "uvicorn"),
    ("pydantic", "pydantic"),
    ("dotenv", "python-dotenv"),
    ("tiktoken", "tiktoken"),
]

print("Python version:", sys.version)
print("-" * 40)

all_ok = True
for import_name, display_name in packages:
    try:
        mod = __import__(import_name)
        version = getattr(mod, "__version__", "OK")
        print(f" [OK] {display_name:30s} {version}")
    except ImportError:
        print(f" [MISSING] {display_name}")
        all_ok = False

print("-" * 40)
if all_ok:
    print("All packages installed successfully!")
else:
    print("Some packages are missing — check above.")