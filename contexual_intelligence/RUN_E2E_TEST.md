# Running End-to-End Test

## Prerequisites

1. **Install Dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Ensure Neo4j is Running:**
   ```bash
   cd ../qlaws-graph
   docker-compose up -d
   ```

3. **Place Test Documents:**
   - Create `test_docs` folder in `contexual_intelligence` directory
   - Place `Zephyr LOI.pdf` (or similar name) in `test_docs/`
   - Place `Zephyr SPA.pdf` (or similar name) in `test_docs/` (for comparison)

## Run Test

```bash
cd contexual_intelligence
python test_zephyr_e2e_complete.py
```

## Output

The test will create:
- `output/zephyr_e2e_analysis_YYYYMMDD_HHMMSS.md` - Complete analysis with Neo4j queries
- `output/zephyr_generated_draft_YYYYMMDD_HHMMSS.docx` - Generated SPA draft

## If Documents Not Found

The script will search in:
- `test_docs/` folder
- `documents/` folder  
- Current directory
- Parent directory

You can also manually specify paths by editing the script.

