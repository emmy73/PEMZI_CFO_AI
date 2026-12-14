"""PEMZI CFO AI unified local pilot, version 1.0.0-rc1."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
# Only fixed, packaged source directories; no external .env or user paths.
FOLDERS=('PEMZI_STEP_6_10_Benchmark_Workbench','PEMZI_STEP7_Complete_Prompt_Lab','PEMZI_STEP8_RAG_Workbench','PEMZI_STEP9_Tool_Workbench','PEMZI_STEP10_Memory_Workbench','PEMZI_STEP11_Agent_Workbench','PEMZI_STEP12_Security_Workbench')
for folder in FOLDERS:
    p=ROOT/'vendor'/folder
    if not p.is_dir(): raise RuntimeError('Packaged dependency missing')
    sys.path.insert(0,str(p))
