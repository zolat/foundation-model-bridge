# Release Checklist

## 0.1.0 pre-release

1. Ensure clean working tree and current branch state.
2. Run Swift tests:
```bash
cd bridge-swift
swift test
cd ..
```
3. Run Python tests in a clean virtualenv:
```bash
cd python-sdk
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,litellm]"
python -m pytest -q
cd ..
```
4. Run TypeScript tests/build:
```bash
cd typescript-sdk
npm install
npm test
npm run build
cd ..
```
5. Run real-worker smoke tests:
```bash
cd bridge-swift
swift build -c release
export AFMB_WORKER_PATH="$(find .build -type f -name afmb-worker -perm -111 | grep -v '.dSYM/' | head -n 1)"
cd ..
python examples/python/real_model_probe.py
node examples/typescript/realModelProbe.mjs
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py --mode native
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py --schema --mode native
```
6. Confirm docs are current:
- `README.md`
- `docs/quickstart.md`
- `python-sdk/README.md`
- `CHANGELOG.md`
7. Tag and publish:
```bash
git tag -a v0.1.0 -m "AFMB 0.1.0"
git push origin main --tags
```

